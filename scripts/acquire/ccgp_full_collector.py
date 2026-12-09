# -*- coding: utf-8 -*-
"""
ccgp_full_collector.py — 中国政府采购网（ccgp）京沪道路维修合同 全量采集器
Paper 18 / 第三波 M3 全量采集（2026-10-18）

合规采集姿势（2026-10-17 侦察 + 本脚本实测）：
  - 真实浏览器（专用 Chrome 实例，--remote-debugging-port=9222，--no-proxy-server
    国内直连）逐页**导航** + 在页面内仅做 DOM 解析（绝不 fetch/XHR 循环）
  - 每次导航间隔 >=10s（实际 10-14s + 页面加载时间），宁可慢不可封
  - 封禁页判定：HTTP 200 但 title 含「频繁访问」/「阻断」（~2.9KB）→ 立即停止
    >=26 分钟，期间不重试；全程记录封禁事件
  - 平台搜索窗口仅近 3 年；时间参数 timeType=6 + start_time/end_time=YYYY:MM:DD，
    单查询 <=366 天

数据链路：
  - 32 个查询 = 8 关键词 × 2 城市（北京 zoneId=11、上海 zoneId=31）× 2 年（2024、2025）
  - 每查询按 total 翻全页（每页 20 条），列表字段 11 个 + 元数据
  - 详情页仅对「道路名提取」非空的行补采（完整金额），间隔同样 >=10s
  - 增量写入：state JSON 为唯一事实源，CSV 每 5 页整表重写一次（断点可续）

依赖：仅标准库 + websocket-client（pip install websocket-client，国内镜像即可）
       Chrome 需带 --remote-debugging-port=9222 启动（本脚本不负责启动浏览器）

用法：
  python ccgp_full_collector.py             # 全量（断点续传）
  python ccgp_full_collector.py --probe     # 探测：列表页解析 + 详情页解析各一次
  python ccgp_full_collector.py --lists-only
  python ccgp_full_collector.py --details-only
  python ccgp_full_collector.py --limit-pages N   # 每查询最多翻 N 页（测试用）
"""
import csv
import json
import re
import sys
import time
import random
import urllib.request
import urllib.parse
from pathlib import Path

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

try:
    import websocket  # websocket-client
except ImportError:
    print("缺少 websocket-client：pip install websocket-client -i https://pypi.tuna.tsinghua.edu.cn/simple")
    sys.exit(2)

BASE = Path(__file__).resolve().parents[1]
OUTDIR = BASE / "data" / "raw" / "cn" / "ccgp"
OUTDIR.mkdir(parents=True, exist_ok=True)
CSV_PATH = OUTDIR / "ccgp_full_collection.csv"
STATE_PATH = OUTDIR / "ccgp_full_state.json"
LOG_PATH = OUTDIR / "ccgp_full_log.txt"
MANIFEST_PATH = OUTDIR / "manifest.md"

CDP_HTTP = "http://[::1]:9222"     # 专用 Chrome 的 DevTools HTTP 端点
NAV_GAP = 12.0                     # 相邻导航最小间隔基准（秒），+均匀抖动 -2..+2 → 10-14s
SETTLE_S = 1.5                     # readyState complete 后的额外等待
BAN_SLEEP_S = 26 * 60              # 封禁冷却（26 分钟）
MAX_BAN_RETRY = 1                  # 封禁后对该页的重试次数（冷却后）
MAX_OP_RETRY = 3                   # 单页操作（非封禁错误）重试次数
MAX_PAGES_PER_QUERY = 120          # 单查询翻页上限（2400 行/查询护栏）
FLUSH_EVERY = 5                    # 每 N 页 flush 一次

CITIES = [("北京", "11"), ("上海", "31")]
YEARS = ["2024", "2025"]
KEYWORDS = ["道路养护", "道路维修", "路面维修", "沥青路面",
            "市政道路", "公路维修", "路面改造", "道路工程"]

FIELDS = ["标题", "链接", "公告类型", "地区", "采购人", "代理机构",
          "发布时间", "品目", "项目编号", "金额", "摘要",
          "城市", "年份", "关键词", "道路名提取", "详情页补采标记", "采集时间"]

# 道路名提取：专名片段（含 路/街/大道/公路/胡同 的 2-9 字片段），排除泛称
ROAD_RE = re.compile(r"[\u4e00-\u9fa5A-Za-z0-9]{1,8}(?:大道|公路|胡同|街|路)")
ROAD_STOP = {"道路", "路面", "马路", "公路", "高速公路", "市政道路", "市政公路",
             "农村道路", "农村公路", "园区道路", "村内道路", "乡村道路",
             "城区道路", "城镇道路", "田间道路", "街道"}


def log(msg):
    line = f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {msg}"
    print(line, flush=True)
    try:
        with open(LOG_PATH, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except Exception:
        pass


def build_url(kw, year, zid, page):
    q = urllib.parse.urlencode({
        "searchtype": 1, "page_index": page, "bidSort": 0,
        "buyerName": "", "projectId": "", "pinMu": 0, "bidType": 0,
        "dbselect": "bidx", "kw": kw,
        "start_time": f"{year}:01:01", "end_time": f"{year}:12:31",
        "timeType": 6, "displayZone": "", "zoneId": zid,
        "pppStatus": 0, "agentName": "",
    })
    return f"https://search.ccgp.gov.cn/bxsearch?{q}"


# ---------------------------------------------------------------------------
# CDP 客户端（直连 websocket，不经 web-access 代理，规避其 /navigate 挂起问题）
# ---------------------------------------------------------------------------
class Cdp:
    def __init__(self):
        self.ws = None
        self.cmd_id = 0
        self.timeout = 45

    def _http_json(self, url, method="GET"):
        req = urllib.request.Request(url, method=method)
        with urllib.request.urlopen(req, timeout=10) as resp:
            return json.loads(resp.read().decode("utf-8"))

    def _pick_target(self):
        """选一个 page 类型 target；没有则创建。返回 webSocketDebuggerUrl。"""
        lst = self._http_json(f"{CDP_HTTP}/json/list")
        pages = [t for t in lst if t.get("type") == "page"]
        if pages:
            return pages[0]["webSocketDebuggerUrl"]
        try:
            new = self._http_json(f"{CDP_HTTP}/json/new?{urllib.parse.urlencode({'url': 'about:blank'})}",
                                  method="PUT")
        except Exception:
            new = self._http_json(f"{CDP_HTTP}/json/new?{urllib.parse.urlencode({'url': 'about:blank'})}",
                                  method="GET")
        return new["webSocketDebuggerUrl"]

    def connect(self):
        url = self._pick_target()
        self.ws = websocket.create_connection(url, timeout=60, suppress_origin=True)
        self.send("Page.enable")
        self.send("Runtime.enable")
        log(f"CDP 已连接：{url}")

    def close(self):
        try:
            if self.ws:
                self.ws.close()
        except Exception:
            pass
        self.ws = None

    def send(self, method, params=None, timeout=None):
        """发命令并等待对应 id 的响应（忽略事件消息）。"""
        self.cmd_id += 1
        mid = self.cmd_id
        msg = {"id": mid, "method": method}
        if params:
            msg["params"] = params
        self.ws.send(json.dumps(msg, ensure_ascii=False))
        deadline = time.time() + (timeout or self.timeout)
        while time.time() < deadline:
            self.ws.settimeout(max(1.0, deadline - time.time()))
            raw = self.ws.recv()
            if not raw:
                continue
            resp = json.loads(raw)
            if resp.get("id") == mid:
                if "error" in resp:
                    raise RuntimeError(f"CDP {method} 错误: {resp['error'].get('message', resp['error'])}")
                return resp.get("result", {})
        raise TimeoutError(f"CDP {method} 超时")

    def navigate(self, url, settle=SETTLE_S):
        """Page.navigate + 轮询 readyState 至 complete + 静置。"""
        self.send("Page.navigate", {"url": url})
        deadline = time.time() + 30
        while time.time() < deadline:
            r = self.send("Runtime.evaluate",
                          {"expression": "document.readyState", "returnByValue": True},
                          timeout=10)
            if r.get("result", {}).get("value") == "complete":
                time.sleep(settle)
                return
            time.sleep(0.7)
        log(f"  [warn] 页面加载超 30s（继续解析）: {url[:100]}")

    def evaluate(self, expr, timeout=20):
        r = self.send("Runtime.evaluate",
                      {"expression": expr, "returnByValue": True, "awaitPromise": True},
                      timeout=timeout)
        if "exceptionDetails" in r:
            raise RuntimeError(f"页面 JS 异常: {str(r['exceptionDetails'].get('text'))[:200]}")
        return r.get("result", {}).get("value")


# ---------------------------------------------------------------------------
# 页面内解析 JS（纯 DOM，无 fetch）
# ---------------------------------------------------------------------------
LIST_JS = r"""
(() => {
  const t = document.title || "";
  if (t.indexOf("频繁访问") >= 0 || t.indexOf("阻断") >= 0) {
    return JSON.stringify({ok: false, blocked: true, title: t, size: document.documentElement.outerHTML.length});
  }
  const bodyText = document.body ? document.body.innerText : "";
  const totalM = bodyText.match(/共找到\s*([\d,]+)\s*条/) || null;
  const lis = [...document.querySelectorAll("ul.vT-srch-result-list-bid li")];
  const items = lis.map(li => {
    const a = li.querySelector("a");
    const p = li.querySelector("p");
    const span = li.querySelector("span");
    const strongs = [...li.querySelectorAll("strong")].map(s => (s.textContent || "").trim());
    let st = "";
    if (span) {
      const clone = span.cloneNode(true);
      [...clone.querySelectorAll("strong")].forEach(s => s.remove());
      st = clone.innerText || "";
    }
    const mDate = st.match(/^([\d\.]+\s+\d\d:\d\d:\d\d)/);
    const mBuyer = st.match(/采购人：\s*([^|]*)/);
    const mAgent = st.match(/代理机构：\s*([^|]*)/);
    const parts = st.split("|").map(x => x.trim());
    const region = parts.length >= 4 ? parts[3] : "";
    const ptext = (p && p.innerText) || "";
    const mPid = ptext.match(/(?:采购项目编号|项目编号)[：:]\s*([A-Za-z0-9\-_\/]{4,40})/);
    const mAmt = ptext.match(/(?:中标（成交）金额|成交金额|中标金额|总中标金额|预算金额|合同金额|中标价|成交价)[：:]\s*([0-9][0-9,\.]{0,18}(?:\s*万元|\s*元)?)/);
    return {
      title: (a && a.innerText) ? a.innerText.trim() : "",
      link: (a && a.href) || "",
      btype: strongs[0] || "",
      region: region,
      buyer: mBuyer ? mBuyer[1].trim() : "",
      agent: mAgent ? mAgent[1].trim() : "",
      pubtime: mDate ? mDate[1] : "",
      cat: strongs[1] || "",
      pid: mPid ? mPid[1] : "",
      amount: mAmt ? mAmt[1].replace(/,/g, "") : "",
      snippet: ptext.slice(0, 500)
    };
  });
  return JSON.stringify({ok: true, blocked: false, title: t,
    size: document.documentElement.outerHTML.length,
    total: totalM ? totalM[1].replace(/,/g, "") : "", n: items.length, items: items});
})()
"""

DETAIL_JS = r"""
(() => {
  const t = document.title || "";
  if (t.indexOf("频繁访问") >= 0 || t.indexOf("阻断") >= 0) {
    return JSON.stringify({ok: false, blocked: true, title: t});
  }
  const text = document.body ? document.body.innerText : "";
  const pats = [
    ["中标（成交）金额", /中标（成交）金额[：:]\s*([0-9][0-9,\.]*\s*(?:万元|元)?)/],
    ["中标金额", /中标金额[：:]\s*([0-9][0-9,\.]*\s*(?:万元|元)?)/],
    ["成交金额", /成交金额[：:]\s*([0-9][0-9,\.]*\s*(?:万元|元)?)/],
    ["预算金额", /预算金额[：:]\s*([0-9][0-9,\.]*\s*(?:万元|元)?)/],
    ["合同金额", /合同金额[：:]\s*([0-9][0-9,\.]*\s*(?:万元|元)?)/],
    ["中标价", /中标价[：:]\s*([0-9][0-9,\.]*\s*(?:万元|元)?)/],
    ["成交价", /成交价[：:]\s*([0-9][0-9,\.]*\s*(?:万元|元)?)/]
  ];
  let amount = "", amtSrc = "";
  for (const [name, re] of pats) {
    const m = text.match(re);
    if (m) { amount = m[1].trim().replace(/,/g, ""); amtSrc = name; break; }
  }
  const mPid = text.match(/(?:采购项目编号|项目编号)[：:]\s*([A-Za-z0-9\-_\/]{4,40})/);
  return JSON.stringify({ok: true, blocked: false, title: t, len: text.length,
    amount: amount, amtSrc: amtSrc, pid: mPid ? mPid[1] : ""});
})()
"""


# ---------------------------------------------------------------------------
# 状态管理
# ---------------------------------------------------------------------------
def extract_road_names(title):
    """简单规则：标题中含 路/街/大道/公路/胡同 的专名片段；排除泛称；空则 ''。"""
    if not title:
        return ""
    hits = set()
    for m in ROAD_RE.finditer(title):
        frag = m.group(0)
        if len(frag) < 2 or frag in ROAD_STOP:
            continue
        hits.add(frag)
    # 去掉被更长片段包含的短片段（如「川沙公路」包含「道公路」误匹配）
    final = [h for h in hits if not any(h != o and h in o for o in hits)]
    return ",".join(sorted(final))


def load_state():
    if STATE_PATH.exists():
        try:
            with open(STATE_PATH, encoding="utf-8") as f:
                st = json.load(f)
            st.setdefault("order", list(st["rows"].keys()))
            return st
        except Exception as e:
            log(f"state 读取失败（重建）: {e}")
    return {"queries": {}, "rows": {}, "order": [], "detail_queue": [],
            "bans": [], "started": time.strftime("%Y-%m-%d %H:%M:%S"),
            "lists_done": False, "details_done": False, "pages_processed": 0}


def save_state(st):
    tmp = STATE_PATH.with_suffix(".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(st, f, ensure_ascii=False, indent=1)
    tmp.replace(STATE_PATH)


def flush_csv(st):
    with open(CSV_PATH, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        for link in st["order"]:
            if link in st["rows"]:
                w.writerow(st["rows"][link])


def flush(st):
    save_state(st)
    flush_csv(st)


# ---------------------------------------------------------------------------
# 采集动作
# ---------------------------------------------------------------------------
def gap_sleep():
    time.sleep(max(10.0, NAV_GAP + random.uniform(-2, 2)))


def wait_ban_cooldown(st, url, phase):
    st["bans"].append({"ts": time.strftime("%Y-%m-%d %H:%M:%S"),
                       "phase": phase, "url": url[:160]})
    flush(st)
    log(f"  [封禁 #{len(st['bans'])}] {phase} {url[:120]} — 冷却 {BAN_SLEEP_S//60} 分钟，期间不重试")
    time.sleep(BAN_SLEEP_S)


def eval_after_nav(cdp, url, js, phase, st, max_retry=MAX_OP_RETRY):
    """导航 + 解析；含封禁检测与冷却重试。返回 dict。"""
    for attempt in range(max_retry + 1):
        try:
            cdp.navigate(url)
        except Exception as e:
            log(f"  导航异常（第{attempt+1}次）: {e}（2 秒后重试）")
            time.sleep(2)
            if attempt >= max_retry:
                return {"ok": False, "blocked": False, "error": f"navigate: {e}"}
            continue
        try:
            raw = cdp.evaluate(js)
            data = json.loads(raw)
        except Exception as e:
            log(f"  解析异常（第{attempt+1}次）: {e}")
            time.sleep(2)
            if attempt >= max_retry:
                return {"ok": False, "blocked": False, "error": f"evaluate: {e}"}
            continue
        if data.get("blocked"):
            if attempt >= MAX_BAN_RETRY:
                return {"ok": False, "blocked": True, "error": "反复封禁，跳过"}
            wait_ban_cooldown(st, url, phase)
            continue
        return data
    return {"ok": False, "blocked": False, "error": "未知"}


def upsert_row(st, it, city, year, kw):
    link = it.get("link", "")
    if not link:
        return False
    now = time.strftime("%Y-%m-%d %H:%M:%S")
    if link in st["rows"]:
        row = st["rows"][link]
        kws = set(row["关键词"].split("、")) if row["关键词"] else set()
        if kw not in kws:
            kws.add(kw)
            row["关键词"] = "、".join(sorted(kws))
        return False
    road = extract_road_names(it.get("title", ""))
    row = {
        "标题": it.get("title", ""), "链接": link,
        "公告类型": it.get("btype", ""), "地区": it.get("region", ""),
        "采购人": it.get("buyer", ""), "代理机构": it.get("agent", ""),
        "发布时间": it.get("pubtime", ""), "品目": it.get("cat", ""),
        "项目编号": it.get("pid", ""), "金额": it.get("amount", ""),
        "摘要": it.get("snippet", ""),
        "城市": city, "年份": year, "关键词": kw,
        "道路名提取": road, "详情页补采标记": "",
        "采集时间": now,
    }
    st["rows"][link] = row
    st["order"].append(link)
    if road:
        st["detail_queue"].append(link)
    return True


def run_lists(cdp, st, limit_pages=None):
    """阶段 1：32 个查询全页列表采集。"""
    qorder = []
    for kw in KEYWORDS:
        for year in YEARS:
            for city, zid in CITIES:
                key = f"{kw}|{year}|{city}"
                qorder.append(key)
                st["queries"].setdefault(key, {
                    "kw": kw, "year": year, "city": city, "zid": zid,
                    "status": "pending", "total": None, "pages_done": [],
                    "fail_pages": [], "rows": 0,
                })
    flush(st)
    st["pages_processed"] = st.get("pages_processed", 0)

    for key in qorder:
        q = st["queries"][key]
        if q["status"] == "done":
            continue
        log(f"QUERY START {q['kw']} {q['year']} {q['city']}（已翻 {len(q['pages_done'])} 页）")
        page = 1
        page_max = None
        while True:
            if page in q["pages_done"] or page in q["fail_pages"]:
                page += 1
                continue
            if limit_pages and page > limit_pages:
                break
            if page_max and page > page_max:
                break
            gap_sleep()
            url = build_url(q["kw"], q["year"], q["zid"], page)
            data = eval_after_nav(cdp, url, LIST_JS, f"列表 {q['kw']}/{q['year']}/{q['city']} p{page}", st)
            if data.get("blocked") and not data.get("ok"):
                q["fail_pages"].append(page)
                log(f"  页失败（封禁跳过）: p{page}")
                flush(st)
                page += 1
                continue
            if not data.get("ok"):
                log(f"  页失败: {data}")
                flush(st)
                return  # 网络级故障，退出待续传
            if page_max is None:
                total = data.get("total") or ""
                q["total"] = int(total) if total else 0
                page_max = min((q["total"] + 19) // 20, MAX_PAGES_PER_QUERY) if q["total"] else 0
                log(f"  总条数 {q['total']}，计划翻 {page_max} 页")
            items = data.get("items", [])
            added = 0
            for it in items:
                if upsert_row(st, it, q["city"], q["year"], q["kw"]):
                    added += 1
            q["rows"] += added
            q["pages_done"].append(page)
            st["pages_processed"] += 1
            log(f"  {q['kw']} {q['year']} {q['city']} p{page}: 抓 {len(items)} 新增 {added}"
                f"（累计行 {len(st['rows'])}）")
            if st["pages_processed"] % FLUSH_EVERY == 0 or not items or len(items) < 20 or page >= page_max:
                flush(st)
            if not items or len(items) < 20 or (page_max and page >= page_max):
                break
            page += 1
        q["status"] = "done"
        log(f"QUERY DONE {q['kw']} {q['year']} {q['city']}（本查询累计 {q['rows']} 行）")
        flush(st)
    st["lists_done"] = True
    flush(st)
    log(f"阶段 1 完成：{len(st['rows'])} 行，待详情 {len(st['detail_queue'])} 行")


def run_details(cdp, st):
    """阶段 2：仅对道路名非空的行进详情页补采金额。"""
    pending = [link for link in st["detail_queue"]
               if st["rows"].get(link, {}).get("详情页补采标记") == ""]
    log(f"阶段 2 开始：详情页补采 {len(pending)} 行")
    done_since_flush = 0
    for i, link in enumerate(pending):
        gap_sleep()
        data = eval_after_nav(cdp, link, DETAIL_JS, f"详情 {link[:100]}", st)
        row = st["rows"].get(link)
        if row is None:
            continue
        if data.get("blocked") and not data.get("ok"):
            row["详情页补采标记"] = "失败:频繁访问(跳过)"
            log(f"  详情 {i+1}/{len(pending)} 封禁跳过: {link[:80]}")
        elif data.get("ok"):
            if data.get("amount"):
                row["金额"] = data["amount"]
                row["详情页补采标记"] = f"已补采({data.get('amtSrc', '')})"
            else:
                row["详情页补采标记"] = "已补采(无金额)"
            log(f"  详情 {i+1}/{len(pending)}: 金额={data.get('amount') or '无'} "
                f"({data.get('amtSrc', '-')}) {link[:60]}")
        else:
            row["详情页补采标记"] = f"失败:{str(data.get('error', ''))[:20]}"
            log(f"  详情 {i+1}/{len(pending)} 失败: {link[:80]}")
        done_since_flush += 1
        if done_since_flush % FLUSH_EVERY == 0:
            flush(st)
    st["details_done"] = True
    flush(st)
    log(f"阶段 2 完成")


def write_manifest(st):
    rows = list(st["rows"].values())
    n = len(rows)
    from collections import Counter
    c_city = Counter(r["城市"] for r in rows)
    c_kw = Counter(r["关键词"].split("、")[0] for r in rows)
    c_year = Counter(r["年份"] for r in rows)
    road_rows = [r for r in rows if r["道路名提取"]]
    detail_ok = sum(1 for r in rows if r["详情页补采标记"].startswith("已补采"))
    detail_amt = sum(1 for r in rows if r["金额"])
    lines = [f"# ccgp 中国政府采购网 道路维修类合同 — 全量采集 manifest（{time.strftime('%Y-%m-%d %H:%M')}）", ""]
    lines += ["## 概览", ""]
    lines += [f"- **总行数**：{n}（按详情链接去重）",
              f"- **采集起止**：{st.get('started')} ~ {time.strftime('%Y-%m-%d %H:%M:%S')}",
              f"- **封禁事件**：{len(st.get('bans', []))} 次"
              + ("（见下方记录）" if st.get("bans") else "（无）"),
              f"- **道路名覆盖率**：{len(road_rows)}/{n} = {len(road_rows)/n*100:.1f}%",
              f"- **详情页补采**：{detail_ok} 行成功（其中带金额 {detail_amt} 行）；"
              f"列表页自带金额+详情补采后全表金额非空率 {detail_amt}/{n} = {detail_amt/n*100:.1f}%",
              ""]
    lines += ["## 城市 × 关键词 × 年份分布（去重后，按首个命中关键词计）", ""]
    lines += ["| 关键词 | 北京 | 上海 | 2024 | 2025 | 合计 |", "|---|---|---|---|---|---|"]
    for kw in KEYWORDS:
        bj = sum(1 for r in rows if r["城市"] == "北京" and kw in r["关键词"].split("、"))
        sh = sum(1 for r in rows if r["城市"] == "上海" and kw in r["关键词"].split("、"))
        y24 = sum(1 for r in rows if r["年份"] == "2024" and kw in r["关键词"].split("、"))
        y25 = sum(1 for r in rows if r["年份"] == "2025" and kw in r["关键词"].split("、"))
        tot = sum(1 for r in rows if kw in r["关键词"].split("、"))
        lines.append(f"| {kw} | {bj} | {sh} | {y24} | {y25} | {tot} |")
    lines += ["", "## 封禁事件记录", ""]
    if st.get("bans"):
        for b in st["bans"]:
            lines.append(f"- {b['ts']}｜{b['phase']}｜{b['url']}")
    else:
        lines.append("- 全程无封禁事件")
    lines += ["", "## 来源 URL 模式", "",
              "- 搜索端点：`https://search.ccgp.gov.cn/bxsearch`（GET，服务器渲染，每页 20 条）",
              "- 参数：searchtype=1, bidType=0, dbselect=bidx, timeType=6, start_time/end_time=YYYY:MM:DD（单查询 ≤366 天）, zoneId（北京=11、上海=31）, page_index 翻页",
              "- 详情页：`https://www.ccgp.gov.cn/cggg/...`（真实浏览器导航可达；curl 被 EdgeOne WAF 403）",
              "", "## 合规采集姿势", "",
              "- 专用 Chrome 实例（--no-proxy-server 国内直连）真实浏览器导航 + 页面内纯 DOM 解析（无 fetch/XHR）",
              "- 相邻导航间隔 ≥10s（实际 10–14s + 加载时间）；封禁即停 ≥26 分钟，期间不重试",
              "- 详情页仅对「道路名提取」非空行补采",
              "", f"## 脚本", "",
              f"- `scripts/ccgp_full_collector.py`（CDP websocket 直连，断点续传）",
              ""]
    with open(MANIFEST_PATH, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    log(f"manifest 已写入 {MANIFEST_PATH}")


def probe(cdp):
    """探测模式：列表页 + 详情页各解析一次。"""
    log("PROBE 列表页")
    url = build_url("道路养护", "2025", "11", 1)
    cdp.navigate(url)
    data = json.loads(cdp.evaluate(LIST_JS))
    print(json.dumps({k: (v[:200] if isinstance(v, str) else v) for k, v in data.items()
                      if k != "items"}, ensure_ascii=False, indent=1))
    if data.get("items"):
        print("首条:", json.dumps(data["items"][0], ensure_ascii=False, indent=1))
    time.sleep(12)
    log("PROBE 详情页")
    pilot_csv = OUTDIR / "ccgp_roads_pilot.csv"
    with open(pilot_csv, encoding="utf-8-sig", newline="") as f:
        first = next(csv.DictReader(f))
    link = first["链接"]
    log(f"详情链接: {link}")
    cdp.navigate(link)
    d = json.loads(cdp.evaluate(DETAIL_JS))
    print(json.dumps(d, ensure_ascii=False, indent=1))


def main():
    args = sys.argv[1:]
    limit_pages = None
    if "--limit-pages" in args:
        limit_pages = int(args[args.index("--limit-pages") + 1])
    cdp = Cdp()
    try:
        cdp.connect()
        if "--probe" in args:
            probe(cdp)
            return
        st = load_state()
        if not ("--details-only" in args):
            run_lists(cdp, st, limit_pages=limit_pages)
        if not ("--lists-only" in args) and st.get("lists_done"):
            run_details(cdp, st)
        write_manifest(st)
    finally:
        cdp.close()


if __name__ == "__main__":
    main()
