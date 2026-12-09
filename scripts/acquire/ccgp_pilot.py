# -*- coding: utf-8 -*-
"""
ccgp_pilot.py — 中国政府采购网 (ccgp.gov.cn) 道路维修类合同数据 试点采集
Paper 18 / 第三波任务

原理（2026-10-17 实测侦察结论）：
  - www.ccgp.gov.cn 主站对 curl 直接 403（腾讯 EdgeOne WAF，TLS 指纹级）
  - 搜索端点 search.ccgp.gov.cn/bxsearch 服务器端渲染；curl 首请求可过，
    但第 2 次起触发站点自身「频繁访问」封禁页（IP+频率级，冷却 >3 分钟）
  - 真实 Chrome（经 CDP Proxy，localhost:3456）导航约 5-6 次/10 分钟内也触发
    同一封禁；因此本脚本经浏览器 tab 内同源 fetch 抓取，并内置保守延时与
    自适应退避（封禁页 title 含「频繁访问」即退避 120s，最多重试 5 次）
  - 每次查询时间范围上限 366 天（validateCode 前端校验，服务端同样生效）
  - 每页 20 条；单查询上限未观测到 400 封顶（2024 全国「道路养护」558 条
    可翻至 28 页），但为稳妥仍按任务切分（年×城市×关键词）
  - 响应编码：Content-Type 无 charset，实测 utf-8 fatal 解码成功（个别老页
    面可能 GBK，脚本做 utf-8→gbk 回退）

依赖：仅标准库；需 web-access skill 的 CDP Proxy 已运行（localhost:3456）。

用法：
  python ccgp_pilot.py            # 全部任务
  python ccgp_pilot.py --resume   # 断点续传（跳过已完成任务）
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

BASE = Path(__file__).resolve().parents[1]
OUTDIR = BASE / "data" / "raw" / "cn" / "ccgp"
OUTDIR.mkdir(parents=True, exist_ok=True)
CSV_PATH = OUTDIR / "ccgp_roads_pilot.csv"
LOG_PATH = OUTDIR / "ccgp_pilot_log.txt"
MANIFEST = OUTDIR / "manifest.md"

PROXY = "http://localhost:3456"

CITIES = [("北京", "11"), ("上海", "31")]
YEARS = ["2023", "2024", "2025"]
KEYWORDS = ["道路养护", "道路维修", "路面维修", "沥青路面"]

REQUEST_DELAY = 8.0          # 每次页面请求间隔（秒，含随机抖动 ±2s）
BACKOFF_S = 120.0            # 触发「频繁访问」后的退避
MAX_RETRY = 5                # 单任务封禁重试上限
MAX_PAGES = 8                # 单查询最多翻页数（160 条/查询，试点足够）
SEARCHTYPE = 1               # 采购公告板块（结果含中标/成交/废标等全部类型）
BIDTYPE = 0                  # 所有公告类型
DBSELECT = "bidx"            # 标题检索

FIELDS = ["标题", "链接", "公告类型", "地区", "采购人", "代理机构",
          "发布时间", "品目", "项目编号", "金额", "摘要",
          "城市", "年份", "查询关键词", "页码", "采集时间"]

# in-page 抓取+解析 JS 模板（占位符由 python 填充）
JS_TEMPLATE = r"""
(async () => {
  const url = {URL};
  try {
    const r = await fetch(url, {credentials: "include"});
    const buf = await r.arrayBuffer();
    let text;
    try { text = new TextDecoder("utf-8", {fatal: true}).decode(buf); }
    catch (e) { text = new TextDecoder("gbk").decode(buf); }
    const doc = new DOMParser().parseFromString(text, "text/html");
    const t = doc.title || "";
    if (t.indexOf("频繁访问") >= 0 || t.indexOf("403") >= 0 || t.indexOf("阻断") >= 0) {
      return JSON.stringify({ok: false, blocked: true, title: t, size: text.length});
    }
    const bodyText = doc.body ? doc.body.textContent : "";
    const totalM = bodyText.match(/共找到\s*([\d,]+)\s*条/) || null;
    const lis = [...doc.querySelectorAll("ul.vT-srch-result-list-bid li")];
    const items = lis.map(li => {
      const a = li.querySelector("a");
      const p = li.querySelector("p");
      const span = li.querySelector("span");
      const strongs = [...li.querySelectorAll("strong")].map(s => (s.textContent || "").trim());
      let st = "";
      if (span) {
        const clone = span.cloneNode(true);
        [...clone.querySelectorAll("strong")].forEach(s => s.remove());
        st = clone.textContent || "";
      }
      const mDate = st.match(/^([\d\.]+\s+\d\d:\d\d:\d\d)/);
      const mBuyer = st.match(/采购人：\s*([^|]*)/);
      const mAgent = st.match(/代理机构：\s*([^|]*)/);
      const parts = st.split("|").map(x => x.trim());
      const region = parts.length >= 4 ? parts[3] : "";
      const ptext = (p && p.textContent) || "";
      const mPid = ptext.match(/(?:采购项目编号|项目编号)[：:]\s*([A-Za-z0-9\-_\/]{4,40})/);
      const mAmt = ptext.match(/(?:中标（成交）金额|成交金额|中标金额|总中标金额|预算金额|合同金额|中标价|成交价)[：:]\s*([0-9][0-9,\.]{0,18}(?:\s*万元|\s*元)?)/);
      return {
        title: (a && a.textContent) ? a.textContent.trim() : "",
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
    return JSON.stringify({
      ok: true, blocked: false, title: t, size: text.length,
      total: totalM ? totalM[1].replace(/,/g, "") : "",
      n: items.length, items: items
    });
  } catch (err) {
    return JSON.stringify({ok: false, blocked: false, error: String(err)});
  }
})()
"""


def http_get(url):
    req = urllib.request.Request(url)
    with urllib.request.urlopen(req, timeout=60) as resp:
        return resp.read().decode("utf-8", "replace")


def http_post(url, body):
    req = urllib.request.Request(url, data=body.encode("utf-8"),
                                 headers={"Content-Type": "application/x-www-form-urlencoded; charset=utf-8"})
    with urllib.request.urlopen(req, timeout=120) as resp:
        return resp.read().decode("utf-8", "replace")


def log(msg):
    line = f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {msg}"
    print(line, flush=True)
    with open(LOG_PATH, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def build_url(kw, year, zone_id):
    q = urllib.parse.urlencode({
        "searchtype": SEARCHTYPE, "page_index": "{P}", "bidSort": 0,
        "buyerName": "", "projectId": "", "pinMu": 0, "bidType": BIDTYPE,
        "dbselect": DBSELECT, "kw": kw,
        "start_time": f"{year}:01:01", "end_time": f"{year}:12:31",
        "timeType": 6, "displayZone": "", "zoneId": zone_id,
        "pppStatus": 0, "agentName": "",
    })
    return f"https://search.ccgp.gov.cn/bxsearch?{q}"


def eval_in_page(target, js):
    """在浏览器 tab 内执行 JS，返回解析后的 dict。"""
    r = http_post(f"{PROXY}/eval?target={target}", js)
    obj = json.loads(r)
    if "value" not in obj:
        return {"ok": False, "blocked": False, "error": str(obj)[:300]}
    return json.loads(obj["value"])


def open_tab():
    r = http_get(f"{PROXY}/new?url=" + urllib.parse.quote(
        "https://search.ccgp.gov.cn/bxsearch?searchtype=1&page_index=1&kw=test", safe=""))
    return json.loads(r)["targetId"]


def close_tab(target):
    try:
        http_get(f"{PROXY}/close?target={target}")
    except Exception as e:
        log(f"关闭 tab 失败: {e}")


def load_done_links():
    if not CSV_PATH.exists():
        return set()
    links = set()
    with open(CSV_PATH, encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            if row.get("链接"):
                links.add(row["链接"])
    return links


def load_done_tasks():
    done = set()
    if not LOG_PATH.exists():
        return done
    for line in open(LOG_PATH, encoding="utf-8", errors="replace"):
        m = re.search(r"TASK DONE (\S+) (\d{4}) (.+)", line)
        if m:
            done.add((m.group(1), m.group(2), m.group(3)))
    return done


def main():
    resume = "--resume" in sys.argv
    target = open_tab()
    log(f"tab 已创建: {target}")
    done_links = load_done_links()
    done_tasks = load_done_tasks()
    if resume:
        log(f"断点续传：已有 {len(done_links)} 条记录，{len(done_tasks)} 个已完成任务")

    new_rows = 0
    try:
        for city, zid in CITIES:
            for year in YEARS:
                for kw in KEYWORDS:
                    task_key = (city, year, kw)
                    if task_key in done_tasks:
                        log(f"跳过已完成任务 {task_key}")
                        continue
                    log(f"TASK START {city} {year} {kw}")
                    got_total = None
                    for page in range(1, MAX_PAGES + 1):
                        url = build_url(kw, year, zid).replace("{P}", str(page))
                        js = JS_TEMPLATE.replace("{URL}", json.dumps(url))
                        data = None
                        for attempt in range(MAX_RETRY + 1):
                            try:
                                data = eval_in_page(target, js)
                            except Exception as e:
                                log(f"  请求异常: {e}")
                                data = {"ok": False, "blocked": False, "error": str(e)}
                            if data.get("blocked"):
                                log(f"  [封禁] {city} {year} {kw} p{page} 第{attempt+1}次退避 {BACKOFF_S}s")
                                time.sleep(BACKOFF_S)
                                continue
                            break
                        if data is None or not data.get("ok"):
                            log(f"  任务失败: {city} {year} {kw} p{page} -> {data}")
                            break
                        if got_total is None and data.get("total"):
                            got_total = data["total"]
                            log(f"  总条数: {got_total}")
                        items = data.get("items", [])
                        if not items:
                            break
                        page_added = 0
                        now = time.strftime("%Y-%m-%d %H:%M:%S")
                        with open(CSV_PATH, "a", encoding="utf-8-sig",
                                  newline="") as f:
                            w = csv.DictWriter(f, fieldnames=FIELDS)
                            if CSV_PATH.stat().st_size == 0 and not done_links:
                                w.writeheader()
                            for it in items:
                                link = it["link"]
                                if not link or link in done_links:
                                    continue
                                done_links.add(link)
                                w.writerow({
                                    "标题": it["title"], "链接": link,
                                    "公告类型": it["btype"], "地区": it["region"],
                                    "采购人": it["buyer"], "代理机构": it["agent"],
                                    "发布时间": it["pubtime"], "品目": it["cat"],
                                    "项目编号": it["pid"], "金额": it["amount"],
                                    "摘要": it["snippet"], "城市": city, "年份": year,
                                    "查询关键词": kw, "页码": page, "采集时间": now,
                                })
                                page_added += 1
                        new_rows += page_added
                        log(f"  {city} {year} {kw} p{page}: 抓 {len(items)} 新增 {page_added}")
                        if len(items) < 20:
                            break
                        time.sleep(REQUEST_DELAY + random.uniform(-2, 2))
                    log(f"TASK DONE {city} {year} {kw}")
                    time.sleep(REQUEST_DELAY + random.uniform(0, 3))
    finally:
        close_tab(target)
    log(f"全部结束：新增 {new_rows} 条，累计 {len(done_links)} 条")
    write_manifest(new_rows, len(done_links))


def write_manifest(new_rows, total_rows):
    with open(MANIFEST, "w", encoding="utf-8") as f:
        f.write(f"""# ccgp 中国政府采购网 道路维修类数据 — 试点采集 manifest

- **采集时间**：{time.strftime('%Y-%m-%d %H:%M:%S')}（本次会话新增 {new_rows} 行）
- **CSV 总行数**：{total_rows}（去重后，按「链接」去重）
- **字段**：{'、'.join(FIELDS)}
- **覆盖范围**：北京(zoneId=11)、上海(zoneId=31) × 2023/2024/2025 × 关键词[道路养护、道路维修、路面维修、沥青路面]，每查询最多翻 {MAX_PAGES} 页
- **来源端点**：https://search.ccgp.gov.cn/bxsearch （GET，服务器渲染，每页 20 条）
- **查询参数**：searchtype=1, bidType=0(所有公告类型), dbselect=bidx(标题检索), timeType=6(指定时间), start_time/end_time=YYYY:01:01~YYYY:12:31（单查询时间范围上限 366 天）
- **金额字段**：仅当列表页摘要含金额表述时非空（中标/成交/预算金额正则提取）；完整金额需进详情页（www.ccgp.gov.cn，curl 被 EdgeOne WAF 403，需浏览器）补采
- **反爬说明**：
  1. www.ccgp.gov.cn 主站对 curl 403（腾讯 EdgeOne WAF，TLS 指纹级拦截），浏览器正常
  2. search.ccgp.gov.cn 对 curl：首个请求可过，随后触发站点「频繁访问」封禁页（约 5-6 次请求/10 分钟内触发，冷却 >3 分钟，IP+频率级）
  3. 浏览器导航同样受限；采集经真实 Chrome 同源 fetch，间隔 {REQUEST_DELAY}s±2s，封禁自动退避 {BACKOFF_S}s、最多重试 {MAX_RETRY} 次
  4. 单查询未观测到 400 条上限（全国「道路养护」2024 年 558 条可翻 28 页）；仍按 年×城市×关键词 切分以保覆盖率
- **采集脚本**：scripts/ccgp_pilot.py（经 web-access CDP Proxy 驱动用户 Chrome 后台 tab）
- **已知局限**：列表页摘要截断，部分行金额/项目编号为空；更正/废标/终止公告含在 bidType=0 中，可用「公告类型」列过滤
""")
    log(f"manifest 已写入 {MANIFEST}")


if __name__ == "__main__":
    main()
