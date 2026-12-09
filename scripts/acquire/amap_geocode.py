# -*- coding: utf-8 -*-
"""
amap_geocode.py — 高德 Web 服务地理编码（Paper 18 中国层）
任务 A：ccgp 道路名地理编码；任务 B：北京背街小巷地理编码。
断点续跑：已编码地址（含失败）存 state JSON，重跑不重复请求。
用法：
  python amap_geocode.py --task A          # 只跑任务 A
  python amap_geocode.py --task B          # 只跑任务 B
  python amap_geocode.py --limit 5         # 测试：最多新请求 5 个地址
  python amap_geocode.py --retry-failures  # 重新请求此前失败的地址
"""
import csv
import json
import re
import sys
import time
import argparse
import urllib.parse
import urllib.request
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent          # 项目根目录
DATA_RAW = BASE / "data" / "raw" / "cn"
DATA_PROC = BASE / "data" / "processed"
CONFIG = BASE / "config_local.json"
STATE = DATA_PROC / "amap_geocode_state.json"
LOG = DATA_PROC / "amap_geocode_log.txt"

OUT_CCGP = DATA_PROC / "ccgp_geocoded.csv"
OUT_CCGP_FAIL = DATA_PROC / "ccgp_geocode_failed.csv"
OUT_HUTONG = DATA_PROC / "beijing_hutong_geocoded.csv"
OUT_HUTONG_FAIL = DATA_PROC / "beijing_hutong_geocode_failed.csv"

API = "https://restapi.amap.com/v3/geocode/geo"
ALLOWED_LEVELS = {"道路", "乡镇", "村庄", "门牌号", "楼栋号", "单元号", "道路交叉路口"}
CITY_FULL = {"北京": "北京市", "上海": "上海市", "北京市": "北京市", "上海市": "上海市"}
DISTRICTS = (
    ["东城", "西城", "朝阳", "海淀", "丰台", "石景山", "门头沟", "房山", "通州", "顺义",
     "昌平", "大兴", "怀柔", "平谷", "密云", "延庆"]
    + ["黄浦", "徐汇", "长宁", "静安", "普陀", "虹口", "杨浦", "闵行", "宝山", "嘉定",
       "浦东", "金山", "松江", "青浦", "奉贤", "崇明"]
)
DIST_RE = re.compile("(" + "|".join(DISTRICTS) + ")(区|新区)")
OCR_SUSPECT_RE = re.compile("OCR|存疑|疑似|疑为|或为|不确定")

KEY = json.loads(CONFIG.read_text(encoding="utf-8"))["amap_web_key"]
# urllib 显式空 ProxyHandler：直连，不使用任何代理（忽略环境变量代理）
_opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def log(msg):
    line = f"[{time.strftime('%H:%M:%S')}] {msg}"
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(line + "\n")
    # 控制台 GBK 下避免乱码：仅输出 ASCII
    print(line.encode("ascii", "replace").decode("ascii"), flush=True)


def geocode_once(address):
    """返回 (ok, dict)。ok=True 时 dict 含 formatted_address/location/level/adcode。
    ok=False 时 dict 含 reason。"""
    url = API + "?" + urllib.parse.urlencode({"key": KEY, "address": address})
    try:
        with _opener.open(url, timeout=15) as resp:
            raw = resp.read().decode("utf-8", "replace")
    except Exception as e:
        return False, {"reason": f"网络异常:{type(e).__name__}"}
    try:
        data = json.loads(raw)
    except ValueError:
        return False, {"reason": "非JSON响应"}
    status = str(data.get("status", ""))
    if status != "1":
        info = str(data.get("info", ""))
        infocode = str(data.get("infocode", ""))
        if "QUOTA" in info.upper() or "LIMIT" in info.upper() or infocode == "10044":
            raise QuotaError(f"配额/限流: infocode={infocode} info={info}")
        return False, {"reason": f"status={status} infocode={infocode} info={info[:80]}"}
    gcs = data.get("geocodes") or []
    if not gcs:
        return False, {"reason": "无结果"}
    g = gcs[0]
    return True, {
        "formatted_address": g.get("formatted_address", ""),
        "location": g.get("location", ""),
        "level": g.get("level", ""),
        "adcode": g.get("adcode", ""),
    }


class QuotaError(Exception):
    pass


def geocode(address, interval):
    """含 0.6s 限频与一次重试。返回 (ok, dict)。"""
    t0 = time.monotonic()
    ok, res = geocode_once(address)
    if ok:
        sleep_rest(interval, t0)
        return ok, res
    sleep_rest(interval, t0)
    # 重试一次（间隔取 max(interval, 2s)）
    time.sleep(max(interval, 2.0))
    t0 = time.monotonic()
    ok2, res2 = geocode_once(address)
    sleep_rest(interval, t0)
    if ok2:
        return ok2, res2
    res2["reason"] = res["reason"] + " (重试后仍失败)" if res2.get("reason") == res.get("reason") else \
        f"{res['reason']}；重试:{res2['reason']}"
    return False, res2


def sleep_rest(interval, t_start):
    dt = interval - (time.monotonic() - t_start)
    if dt > 0:
        time.sleep(dt)


def load_state():
    if STATE.exists():
        return json.loads(STATE.read_text(encoding="utf-8"))
    return {}


def save_state(state):
    STATE.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")


def build_taskA_rows():
    """返回 [(行号1起, 标题, 城市原始, 道路名, 金额, 地区, 发布时间, 地址), ...]"""
    rows = []
    with open(DATA_RAW / "ccgp" / "ccgp_road_names_strict.csv", encoding="utf-8-sig") as f:
        for i, r in enumerate(csv.DictReader(f), start=1):
            title = (r.get("标题") or "").strip()
            city_raw = (r.get("城市") or "").strip()
            city = CITY_FULL.get(city_raw, city_raw)
            names = (r.get("严格道路名") or "").split("|")
            # 标题中的第一个 "X区/X新区" 作为区名
            m = DIST_RE.search(title)
            district = m.group(0) if m else ""
            for raw_name in names:
                name = raw_name.strip()
                if not name:
                    rows.append((i, title, city_raw, "", r.get("金额", "").strip(),
                                 r.get("地区", "").strip(), r.get("发布时间", "").strip(),
                                 "", "empty"))
                    continue
                # 避免重复前缀：道路名已含城市/区名前缀时不再重复拼接
                addr = ""
                if not name.startswith(city):
                    addr += city
                if district and district not in name:
                    addr += district
                addr += name
                rows.append((i, title, city_raw, name, r.get("金额", "").strip(),
                             r.get("地区", "").strip(), r.get("发布时间", "").strip(),
                             addr, None))
    return rows


def build_taskB_rows():
    rows = []
    for fname, is_jiangdang in [("beijing_2025_q1_q2_q3_jiangdang.csv", True),
                                ("beijing_2025_q2_q3_fudang.csv", False)]:
        with open(DATA_RAW / "beijing_hutong" / fname, encoding="utf-8-sig") as f:
            for r in csv.DictReader(f):
                batch = (r.get("批次") or "").strip()
                typ = (r.get("类型") or "").strip()
                dist = (r.get("区") or "").strip()
                town = (r.get("所属街乡镇") or "").strip()
                street = (r.get("街道名") or "").strip()
                score = (r.get("检查得分(十无)") or "").strip()
                remark = (r.get("备注") or "").strip()
                if not street:
                    continue
                addr = "北京市" + dist + town + street
                rows.append((batch, typ, dist, town, street, score, remark, addr))
    return rows


def run_taskA(state, args):
    rows = build_taskA_rows()
    successes, failures = [], []
    n_req = {"n": 0}
    for rec in rows:
        i, title, city_raw, name, amount, region, pubtime, addr, pre_err = rec
        if pre_err == "empty":
            failures.append({"原行号": i, "标题": title, "城市": city_raw, "道路名": name,
                             "地址": addr, "原因": "严格道路名为空"})
            continue
        if addr in state:
            res = state[addr]
        else:
            if args.limit and n_req["n"] >= args.limit:
                break
            ok, res = geocode(addr, args.interval)
            n_req["n"] += 1
            state[addr] = res
            if n_req["n"] % 50 == 0:
                save_state(state)
                log(f"A: {n_req['n']} 新请求; 缓存成功 {sum(1 for v in state.values() if 'formatted_address' in v)}")
        if "formatted_address" in res:
            if res["level"] in ALLOWED_LEVELS:
                successes.append({"原行号": i, "标题": title, "城市": city_raw, "道路名": name,
                                  "地址": addr, "formatted_address": res["formatted_address"],
                                  "location": res["location"], "level": res["level"],
                                  "adcode": res["adcode"], "金额": amount, "地区": region,
                                  "发布时间": pubtime})
            else:
                failures.append({"原行号": i, "标题": title, "城市": city_raw, "道路名": name,
                                 "地址": addr, "原因": f"level={res['level'] or '空'}（未达道路级）"})
        else:
            failures.append({"原行号": i, "标题": title, "城市": city_raw, "道路名": name,
                             "地址": addr, "原因": res.get("reason", "未知")})
    save_state(state)
    write_csv(OUT_CCGP, successes,
              ["原行号", "标题", "城市", "道路名", "地址", "formatted_address", "location",
               "level", "adcode", "金额", "地区", "发布时间"])
    write_csv(OUT_CCGP_FAIL, failures,
              ["原行号", "标题", "城市", "道路名", "地址", "原因"])
    log(f"任务A完成: 成功 {len(successes)} 行, 失败 {len(failures)} 行, 本次新请求 {n_req['n']}")


def run_taskB(state, args):
    rows = build_taskB_rows()
    successes, failures = [], []
    n_req = {"n": 0}
    for batch, typ, dist, town, street, score, remark, addr in rows:
        if addr in state:
            res = state[addr]
        else:
            if args.limit and n_req["n"] >= args.limit:
                break
            ok, res = geocode(addr, args.interval)
            n_req["n"] += 1
            state[addr] = res
            if n_req["n"] % 50 == 0:
                save_state(state)
                log(f"B: {n_req['n']} 新请求; 缓存成功 {sum(1 for v in state.values() if 'formatted_address' in v)}")
        # OCR 存疑标记
        remark_out = remark
        if OCR_SUSPECT_RE.search(remark):
            remark_out = (remark + "；OCR存疑").strip("；")
        base = {"批次": batch, "类型": typ, "区": dist, "街乡镇": town, "街道名": street,
                "地址": addr, "得分": score, "备注": remark_out}
        if "formatted_address" in res:
            if res["level"] in ALLOWED_LEVELS:
                successes.append({**base,
                                  "formatted_address": res["formatted_address"],
                                  "location": res["location"], "level": res["level"],
                                  "adcode": res["adcode"]})
            else:
                failures.append({**base, "原因": f"level={res['level'] or '空'}（未达道路级）"})
        else:
            failures.append({**base, "原因": res.get("reason", "未知")})
    save_state(state)
    write_csv(OUT_HUTONG, successes,
              ["批次", "类型", "区", "街乡镇", "街道名", "地址", "formatted_address",
               "location", "level", "adcode", "得分", "备注"])
    write_csv(OUT_HUTONG_FAIL, failures,
              ["批次", "类型", "区", "街乡镇", "街道名", "地址", "得分", "备注", "原因"])
    log(f"任务B完成: 成功 {len(successes)} 行, 失败 {len(failures)} 行, 本次新请求 {n_req['n']}")


def write_csv(path, rows, cols):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in cols})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--task", choices=["A", "B", "all"], default="all")
    ap.add_argument("--limit", type=int, default=0, help="测试：最多 N 个新请求")
    ap.add_argument("--interval", type=float, default=0.65, help="请求间隔秒（>=0.6）")
    ap.add_argument("--retry-failures", action="store_true",
                    help="清除 state 中失败项后重跑")
    args = ap.parse_args()
    args.interval = max(args.interval, 0.6)
    DATA_PROC.mkdir(parents=True, exist_ok=True)

    state = load_state()
    if args.retry_failures:
        before = len(state)
        state = {a: v for a, v in state.items() if "formatted_address" in v}
        log(f"清除失败缓存 {before - len(state)} 项")
    log(f"开始: task={args.task} limit={args.limit or '无'} interval={args.interval}s "
        f"state已有 {len(state)} 个地址")
    t_start = time.monotonic()
    try:
        if args.task in ("A", "all"):
            run_taskA(state, args)
        if args.task in ("B", "all"):
            run_taskB(state, args)
    except QuotaError as e:
        log(f"配额耗尽，中断（进度已保存）: {e}")
        sys.exit(3)
    except Exception as e:
        log(f"异常中断（进度已保存）: {type(e).__name__}: {e}")
        raise
    log(f"全部完成，耗时 {time.monotonic() - t_start:.0f}s")


if __name__ == "__main__":
    main()
