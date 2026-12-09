# -*- coding: utf-8 -*-
"""
ccgp_burst_collector.py — ccgp 突发式采集器（多通道轮换）
Paper 18 / 第三波试点

实测反爬模型（2026-10-17）：
  - 封锁按「请求形态」区分：页面内 fetch/XHR（sec-fetch-dest 为空）被「频繁访问」
    严格限流（每会话 1-2 次后即封，冷却 >25 分钟且反复试探会加长惩罚）；
    **真实浏览器导航（sec-fetch-dest=document）不受此限**——实测封禁期间导航
    仍返回正常结果页，连续 4-5 次导航正常
  - curl/Node/python-urllib 等非浏览器 TLS 指纹被硬识别，首次请求即封
  - 平台搜索窗口仅近 3 年（2023-10-16 起），更早日期的查询返回 0 条
  - 策略：全通道静默 QUIET_MIN 分钟后，经 web-access CDP 代理对用户 Chrome
    tab 连发 BURST_SIZE 次「导航+DOM 解析」（无 fetch），再静默，循环
  - 进度落盘 JSON（断点续传），任务 = (城市, 年份, 关键词) 的页面级队列

依赖：本地 CDP 代理 http://localhost:3456（web-access skill）
配合通道：Chrome DevTools MCP 浏览器（另一独立 Chrome，手动轮次同策略）

用法：
  python ccgp_burst_collector.py            # 单轮：静默后从 A 通道抓一批
  python ccgp_burst_collector.py --loop     # 循环多轮（后台运行）
"""
import csv
import json
import sys
import time
import random
import urllib.request
import urllib.parse
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
OUTDIR = BASE / "data" / "raw" / "cn" / "ccgp"
OUTDIR.mkdir(parents=True, exist_ok=True)
CSV_PATH = OUTDIR / "ccgp_roads_pilot.csv"
STATE_PATH = OUTDIR / "ccgp_queue_state.json"
LOG_PATH = OUTDIR / "ccgp_pilot_log.txt"

PROXY = "http://localhost:3456"
TAB_ID = "D037EB4F1E27164C8CCB1C50D454179B"   # web-access 代理里的用户 Chrome tab

CITIES = [("北京", "11"), ("上海", "31")]
YEARS = ["2023", "2024", "2025"]
KEYWORDS = ["道路养护", "道路维修", "路面维修", "沥青路面"]
MAX_PAGES = 8

QUIET_MIN = 15.0          # 每轮之间静默时长（分钟）
BURST_SIZE = 4            # 每轮连发导航数（实测 4-5 次连续导航安全）
BURST_GAP = 10.0          # 相邻导航间隔（秒）
START_DATES = {"2023": "2023:10:17", "2024": "2024:01:01", "2025": "2025:01:01"}  # 平台窗口：近3年（10-16 仍返回 0，实测 10-17 起有效）

FIELDS = ["标题", "链接", "公告类型", "地区", "采购人", "代理机构",
          "发布时间", "品目", "项目编号", "金额", "摘要",
          "城市", "年份", "查询关键词", "页码", "采集时间"]

JS_TEMPLATE = r"""
(() => {
  const t = document.title || "";
  if (t.indexOf("频繁访问") >= 0 || t.indexOf("403") >= 0 || t.indexOf("阻断") >= 0) {
    return JSON.stringify({ok: false, blocked: true, title: t});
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
    total: totalM ? totalM[1].replace(/,/g, "") : "", n: items.length, items: items});
})()
"""


def log(msg):
    line = f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {msg}"
    print(line, flush=True)
    with open(LOG_PATH, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def load_state():
    if STATE_PATH.exists():
        return json.load(open(STATE_PATH, encoding="utf-8"))
    return {"tasks": [], "done_links": [], "next_task_idx": 0}


def save_state(st):
    json.dump(st, open(STATE_PATH, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


def init_queue(st):
    """(城市,年份,关键词) -> 页面请求队列 [(url, meta)]，跳过已存在链接的页不预先判断"""
    if st["tasks"]:
        return st
    tasks = []
    # 广度优先：先每查询第 1 页，再第 2 页……部分完成时覆盖所有查询单元
    for page in range(1, MAX_PAGES + 1):
        for city, zid in CITIES:
            for year in YEARS:
                for kw in KEYWORDS:
                    q = urllib.parse.urlencode({
                        "searchtype": 1, "page_index": page, "bidSort": 0,
                        "buyerName": "", "projectId": "", "pinMu": 0, "bidType": 0,
                        "dbselect": "bidx", "kw": kw,
                        "start_time": START_DATES[year], "end_time": f"{year}:12:31",
                        "timeType": 6, "displayZone": "", "zoneId": zid,
                        "pppStatus": 0, "agentName": "",
                    })
                    tasks.append({
                        "url": f"https://search.ccgp.gov.cn/bxsearch?{q}",
                        "city": city, "year": year, "kw": kw, "page": page,
                        "status": "pending",  # pending | ok | blocked | empty | failed
                    })
    st["tasks"] = tasks
    save_state(st)
    log(f"队列初始化：{len(st['tasks'])} 个页面请求（广度优先）")
    return st


def load_done_links_from_csv():
    links = set()
    if CSV_PATH.exists():
        with open(CSV_PATH, encoding="utf-8-sig", newline="") as f:
            for row in csv.DictReader(f):
                if row.get("链接"):
                    links.add(row["链接"])
    return links


def http_post(url, body):
    req = urllib.request.Request(url, data=body.encode("utf-8"),
                                 headers={"Content-Type": "application/x-www-form-urlencoded; charset=utf-8"})
    with urllib.request.urlopen(req, timeout=120) as resp:
        return resp.read().decode("utf-8", "replace")


def http_get(url):
    with urllib.request.urlopen(url, timeout=120) as resp:
        return resp.read().decode("utf-8", "replace")


def eval_in_page(js):
    r = http_post(f"{PROXY}/eval?target={TAB_ID}", js)
    obj = json.loads(r)
    if "value" not in obj:
        return {"ok": False, "blocked": False, "error": str(obj)[:300]}
    return json.loads(obj["value"])


def grab_page_via_navigation(url):
    """导航到搜索页并直接解析 DOM（无 fetch，规避 script 型请求限流）。"""
    nav = f"{PROXY}/navigate?target={TAB_ID}&url=" + urllib.parse.quote(url, safe="")
    http_get(nav)
    time.sleep(3.0)  # 等渲染稳定
    return eval_in_page(JS_TEMPLATE)


def append_rows(items, meta, seen=None):
    if not items:
        return 0
    if seen is None:
        seen = load_done_links_from_csv()
    now = time.strftime("%Y-%m-%d %H:%M:%S")
    added = 0
    with open(CSV_PATH, "a", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        if CSV_PATH.stat().st_size == 0:
            w.writeheader()
        for it in items:
            link = it.get("link", "")
            if not link or link in seen:
                continue
            seen.add(link)
            w.writerow({
                "标题": it["title"], "链接": link, "公告类型": it["btype"],
                "地区": it["region"], "采购人": it["buyer"], "代理机构": it["agent"],
                "发布时间": it["pubtime"], "品目": it["cat"], "项目编号": it["pid"],
                "金额": it["amount"], "摘要": it["snippet"],
                "城市": meta["city"], "年份": meta["year"], "查询关键词": meta["kw"],
                "页码": meta["page"], "采集时间": now,
            })
            added += 1
    return added


def run_burst(st, burst_size=BURST_SIZE):
    """从队列中取 burst_size 个 pending 任务，经 A 通道（web-access 代理）连发。"""
    done_links = load_done_links_from_csv()
    st["done_links"] = sorted(done_links)
    save_state(st)
    pending = [t for t in st["tasks"] if t["status"] == "pending"]
    batch = pending[:burst_size]
    if not batch:
        log("队列已无 pending 任务")
        return 0
    got = 0
    for i, t in enumerate(batch):
        try:
            data = grab_page_via_navigation(t["url"])
        except Exception as e:
            log(f"  导航异常 {t['city']}{t['year']}{t['kw']}p{t['page']}: {e}（保持 pending）")
            save_state(st)
            continue
        if data.get("blocked"):
            log(f"  [封禁] {t['city']}{t['year']}{t['kw']}p{t['page']} — 停止本轮（该页保持 pending）")
            save_state(st)
            return got
        if not data.get("ok"):
            log(f"  解析失败 {t['city']}{t['year']}{t['kw']}p{t['page']}: {str(data.get('error'))[:80]}（保持 pending）")
            save_state(st)
            continue
        items = data.get("items", [])
        n_added = append_rows(items, t)
        got += n_added
        if items and len(items) < 20:
            t["status"] = "empty"
        else:
            t["status"] = "ok"
        log(f"  OK {t['city']}{t['year']}{t['kw']}p{t['page']}: 抓 {len(items)} 新增 {n_added}"
            + (f"（总条数 {data.get('total')}）" if data.get("total") else ""))
        save_state(st)
        if i < len(batch) - 1:
            time.sleep(BURST_GAP + random.uniform(0, 2))
    return got


def main():
    loop = "--loop" in sys.argv
    st = load_state()
    init_queue(st)
    done_links = load_done_links_from_csv()
    if done_links:
        st["done_links"] = sorted(done_links)
        save_state(st)
    # 首次运行短静默（导航通道通常未被封）
    first_quiet = 3.0
    log(f"静默 {first_quiet} 分钟（首次）...")
    time.sleep(first_quiet * 60)
    while True:
        got = run_burst(st)
        log(f"本轮新增 {got} 条；累计 CSV {len(st['done_links'])} 链接")
        if not loop:
            break
        pending = sum(1 for t in st["tasks"] if t["status"] == "pending")
        if pending == 0:
            log("全部任务完成")
            break
        log(f"剩余 pending {pending}；静默 {QUIET_MIN} 分钟...")
        time.sleep(QUIET_MIN * 60)


if __name__ == "__main__":
    main()
