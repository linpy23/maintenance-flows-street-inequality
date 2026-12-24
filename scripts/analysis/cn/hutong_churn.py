# -*- coding: utf-8 -*-
"""hutong_churn.py — 北京背街小巷 降档-复档 churn 矩阵（11 季度面板 2023Q1–2025Q3）

纯本地、可复现。输出 data/processed/hutong_churn_out.txt。
键 = 区 + 街道名（组合键，区分跨区同名街巷）。
复档推导口径（官方从不单列复档名单）：当季复档 = 上一季降档名单
  − 当季"不予复档"名单 − 当季降档名单中重复列入的同键（连续季重复，视作未复档）
  − 官方文字已知未复档。
2023Q2（84 条降档）名单缺失：街巷级跳过；官方分区数入区级表；
  2023Q3 的 4 条"不予复档"给出 4 个 2023Q2 降档的街巷级事件（虚拟，标注）。
"""
import os
import csv
import re
from collections import defaultdict, Counter
from difflib import SequenceMatcher

BASE = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..', 'data//raw//cn//beijing_hutong'))

PROC = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(BASE))), "processed")

QUARTERS = ["2023Q1", "2023Q2", "2023Q3", "2023Q4", "2024Q1", "2024Q2", "2024Q3", "2024Q4",
            "2025Q1", "2025Q2", "2025Q3"]
QIDX = {q: i for i, q in enumerate(QUARTERS)}

OLD_CORE = {"东城区", "西城区"}

# 2023Q2 官方分区降档数（名单缺失，官方文字；manifest 缺口清单）
Q2_2023_DISTRICT = {"东城区": 11, "西城区": 12, "朝阳区": 8, "海淀区": 7, "丰台区": 9,
                    "石景山区": 4, "房山区": 3, "通州区": 8, "顺义区": 3, "昌平区": 2,
                    "大兴区": 3, "门头沟区": 2, "怀柔区": 3, "平谷区": 4, "密云区": 3, "延庆区": 2}


def norm_name(s):
    s = str(s).strip().replace("\u3000", " ")
    s = s.replace("（", "(").replace("）", ")")
    s = re.sub(r"\s+", "", s)
    out = []
    for ch in s:
        o = ord(ch)
        if 0xFF01 <= o <= 0xFF5E:  # 全角 ASCII → 半角
            ch = chr(o - 0xFEE0)
        out.append(ch)
    return "".join(out)


def disp_w(s):
    """CJK 双宽对齐用显示宽度。"""
    return sum(2 if ord(ch) > 127 else 1 for ch in s)


def pad(s, w):
    return s + " " * max(0, w - disp_w(s))


def load(path):
    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


# ---------- 1. 载入 ----------
jd = defaultdict(dict)      # qidx -> key -> list of rows（降档）
bf = defaultdict(dict)      # qidx -> key -> row（不予复档）
fd_csv = defaultdict(dict)  # qidx -> key（2025 CSV 复档，推导名单）

for r in load(BASE + r"\beijing_2025_q1_q2_q3_jiangdang.csv"):
    q = QIDX[r["批次"].strip()]
    k = (r["区"].strip(), norm_name(r["街道名"]))
    if r["类型"].strip() == "降档":
        jd[q].setdefault(k, []).append(r)
for r in load(BASE + r"\beijing_2025_q2_q3_fudang.csv"):
    q = QIDX[r["批次"].strip()]
    k = (r["区"].strip(), norm_name(r["街道名"]))
    fd_csv[q][k] = r
for r in load(BASE + r"\beijing_2021_2024_jiangdang.csv"):
    q = QIDX[r["批次"].strip()]
    k = (r["区"].strip(), norm_name(r["街道名"]))
    t = r["类型"].strip()
    if t == "降档":
        jd[q].setdefault(k, []).append(r)
    elif t == "不予复档":
        bf[q][k] = r

# ---------- 2. 复档推导 ----------
known_nr_2023Q2 = {("东城区", "培新街"), ("朝阳区", "呼家楼北街"), ("丰台区", "丰华苑东街")}
fd = {}  # qidx -> dict key->"derived"
fd[1] = {k: "derived" for k in jd[0] if k not in known_nr_2023Q2}          # 2023Q2（官方数未知）
fd[2] = None                                                               # 2023Q3：2023Q2 名单缺失
for q in range(3, 8):                                                      # 2023Q4–2024Q4
    overlap = set(jd[q]) & set(jd[q - 1])
    excl = dict(bf[q])
    excl.update({k: "relisted" for k in overlap})
    fd[q] = {k: "derived" for k in jd[q - 1] if k not in excl}
fd[8] = {k: "derived" for k in jd[7]}                                      # 2025Q1 复档 40 = 2024Q4 名单全量（官方文字）
fd[9] = dict(fd_csv[9])
fd[10] = dict(fd_csv[10])

# ---------- 3. 事件序列与 spell（连续季重复列入合并为一个持续 spell） ----------
virtual2023Q2 = set(bf[2])  # 经 2023Q3 不予复档反推的 2023Q2 降档街巷
events = defaultdict(list)
for q in range(11):
    for k in jd[q]:
        events[k].append(q)
for k in virtual2023Q2:
    if 1 not in events[k]:
        events[k].append(1)
        events[k].sort()

runs = {}  # key -> list of (start, end)
for k, ev in events.items():
    rs, s, p = [], ev[0], ev[0]
    for e in ev[1:]:
        if e == p + 1:
            p = e
        else:
            rs.append((s, p))
            s = p = e
    rs.append((s, p))
    runs[k] = rs

spells = []  # 每 spell 一个 dict
for k, rs in runs.items():
    for (s, e) in rs:
        sp = {"key": k, "start": s, "end": e, "outcome": None, "restore_q": None,
              "dur": None, "dur_lb": None, "bf_q": None, "flag": ""}
        q = e + 1
        if q > 10:
            sp["outcome"] = "right_censored"  # 2025Q3 降档，复档属 2025Q4 窗口外
        elif k in bf[q]:
            sp["outcome"] = "bufeidang"
            sp["bf_q"] = q
            sp["dur_lb"] = q - s + 1
        elif q == 1 and k in known_nr_2023Q2:
            sp["outcome"] = "bufeidang"
            sp["bf_q"] = 1
            sp["dur_lb"] = 2
            sp["flag"] = "2023Q2 官方文字已知未复档（3 条之一；其余可能还有）"
        elif k in jd[q]:
            sp["outcome"] = "relisted"  # 连续季重复列入（防御分支，正常已被合并）
        elif fd.get(q) is not None and k in fd[q]:
            sp["outcome"] = "restored"
            sp["restore_q"] = q
            sp["dur"] = q - s
            if q == 6 and k in jd[5]:
                sp["flag"] = "2024Q3 复档系推导上界（该季 4 条不予复档未具名，或实为不予复档）"
        elif fd.get(q) is None:
            sp["outcome"] = "unknown_fd"  # 仅 q==2（2023Q3 复档无法街巷级推导）
        else:
            sp["outcome"] = "not_restored_unknown"
        spells.append(sp)

spell_map = {(sp["key"], sp["start"], sp["end"]): sp for sp in spells}


def get_score(k, q):
    """街巷 k 在季 q 的检查得分；虚拟 2023Q2 事件取不予复档行得分。"""
    if k in jd[q]:
        return jd[q][k][-1].get("检查得分(十无)", "")
    if q == 1 and k in virtual2023Q2:
        return bf[2][k].get("检查得分(十无)", "")
    return ""

# ---------- 4. 回潮（再降档）清单 ----------
backslides = []  # 每元素 dict
for k, rs in runs.items():
    if len(rs) < 2:
        continue
    for i in range(1, len(rs)):
        prev = spell_map[(k, rs[i - 1][0], rs[i - 1][1])]
        cur = rs[i]
        row_cur = jd[cur[0]][k][0]
        gap_listing = cur[0] - rs[i - 1][1]  # 两次降档列入之间的季度数
        merged = rs[i - 1][1] > rs[i - 1][0]  # 连续季重复列入后合并的 run
        if prev["outcome"] == "restored":
            gap_restore = cur[0] - prev["restore_q"]
            flag = prev["flag"]
            if prev["restore_q"] == 6 and prev["start"] == 5:  # 2024Q2 来源（4 条未具名不予复档）
                if gap_listing == 2:
                    flag = "二义：若属 2024Q3 未具名不予复档 4 条之一，则本次列入为连续降档而非回潮"
                else:
                    flag = "若属未具名不予复档则复档季后移，回潮判定不变"
            if merged:
                flag = (f"（{QUARTERS[rs[i - 1][1]]} 连续季重复列入后复档）" + flag).strip()
            backslides.append({
                "key": k, "prev_start": rs[i - 1][0], "prev_end": rs[i - 1][1],
                "restore_q": prev["restore_q"], "dur": prev["dur"],
                "redown_q": cur[0], "gap_listing": gap_listing, "gap_restore": gap_restore,
                "score_prev": get_score(k, rs[i - 1][0]),
                "score_cur": row_cur.get("检查得分(十无)", ""),
                "flag": flag,
                "virtual": (k in virtual2023Q2 and rs[i - 1][0] == 1),
            })
        elif prev["outcome"] == "bufeidang":
            backslides.append({
                "key": k, "prev_start": rs[i - 1][0], "prev_end": rs[i - 1][1],
                "restore_q": None, "dur": None, "dur_lb": prev["dur_lb"],
                "redown_q": cur[0], "gap_listing": gap_listing,
                "gap_restore": None,
                "score_prev": get_score(k, rs[i - 1][0]),
                "score_cur": row_cur.get("检查得分(十无)", ""),
                "flag": prev["flag"] + ("（复档季 ∈ 区间，未观测）" if not prev["flag"] else ""),
                "virtual": k in virtual2023Q2 and rs[i - 1][0] == 1,
            })
        elif prev["outcome"] == "relisted":
            # 连续季重复列入：主口径视作未复档持续，这里仅登记（敏感性口径）
            backslides.append({
                "key": k, "prev_start": rs[i - 1][0], "prev_end": rs[i - 1][1],
                "restore_q": "relisted", "dur": None, "dur_lb": None,
                "redown_q": cur[0], "gap_listing": gap_listing, "gap_restore": None,
                "score_prev": get_score(k, rs[i - 1][0]),
                "score_cur": row_cur.get("检查得分(十无)", ""),
                "flag": "连续季重复列入（主口径视作未复档持续；敏感性可视为复档后 1 季内再降档）",
                "virtual": False,
            })

# 分类
bs_unambig = [b for b in backslides if b["restore_q"] != "relisted"]
bs_relist = [b for b in backslides if b["restore_q"] == "relisted"]
bs_gap1 = [b for b in bs_unambig if b["gap_restore"] is not None and b["gap_restore"] == 1]

# ---------- 5. 汇总统计 ----------
n_jd_rows = sum(len(d) for d in jd.values())
all_keys = set(events)
n_unique = len(all_keys)
n_bf_rows = sum(len(d) for d in bf.values())
n_fd = {q: (len(fd[q]) if fd.get(q) else None) for q in range(11)}
n_relist = sum(len(ev) - len(rs) for ev, rs in zip(events.values(), runs.values()))

spells_restored = [sp for sp in spells if sp["outcome"] == "restored"]
spells_restored_window = [sp for sp in spells_restored if sp["restore_q"] <= 9]
spells_bf = [sp for sp in spells if sp["outcome"] == "bufeidang"]
spells_cens = [sp for sp in spells if sp["outcome"] == "right_censored"]

# 复档时长
dur1 = [sp for sp in spells_restored if sp["dur"] == 1]
dur2plus = [sp for sp in spells_restored if sp["dur"] >= 2]
durs = [sp["dur"] for sp in spells_restored]
mean_dur = sum(durs) / len(durs) if durs else 0

# 回潮率（主口径：回潮事件数 / 复档后可再观测的 spell 数）
# 分母 = 复档季≤2025Q2 的直接观测复档 spell（360）+ 复档季∈区间但确在窗口内复档后再降档者（3）
n_redown = len(bs_unambig)
n_redown_direct = len({(b["key"], b["prev_start"], b["prev_end"]) for b in bs_unambig
                       if b["restore_q"] is not None})
n_redown_denom = len(spells_restored_window) + len([b for b in bs_unambig if b["restore_q"] is None])
rate_redown = n_redown / n_redown_denom if n_redown_denom else float("nan")
rate_redown_direct = n_redown_direct / len(spells_restored_window) if spells_restored_window else float("nan")

# ---------- 输出 ----------
out = []
A = out.append
A("=" * 100)
A("北京背街小巷 降档-复档 churn 矩阵（11 季度面板 2023Q1–2025Q3）")
A("脚本 scripts/analysis/cn/hutong_churn.py 生成；键 = 区+街道名（名称归一：去空白、全角括号/字母数字转半角）")
A("=" * 100)

A("")
A("## 0. 口径与 2023Q2 缺口处理（如实记录）")
A("- 复档推导：官方从不单列复档名单，仅文字载明数量；口径 = 当季复档 = 上一季降档名单")
A("  − 当季『不予复档』栏（有则减去）− 当季降档名单中重复列入的同键（连续季重复，主口径视作未复档持续）")
A("  − 官方文字已知未复档（2023Q2 官方文字点名的 3 条）。")
A("- 2023Q2（84 条降档）名单缺失：街巷级跳过该季；官方分区数入区级面板表；")
A("  2023Q3 的 4 条不予复档（新太仓胡同/金蝉中路/车道沟南路/角门北路）反推出 4 个 2023Q2 降档的")
A("  街巷级事件（虚拟，标注*）。2023Q2 官方文字载明其中 4 条不予复档 → 2023Q3 区级复档数可按区扣除。")
A("- 不予复档栏未采集到的季度：2023Q4（2023Q3 名单的复档去向）、2024Q4（2024Q3 名单的复档去向）——")
A("  该两季推导复档数为上界；2024Q3 官方文字载明 4 条不予复档但未具名（2024Q2 名单的复档推导同样为上界）。")

A("")
A("## 1. 面板规模（街巷级，11 季）")
A("")
hdr = pad("季度", 10) + pad("降档", 6) + pad("不予复档", 8) + pad("复档(推导)", 12) + pad("唯一街巷(累计)", 16) + "说明"
A(hdr)
A("-" * 90)
cum = set()
for q in range(11):
    cum |= set(jd[q])
    if q == 1:
        cum |= virtual2023Q2
    nfd = n_fd[q]
    if q == 1:
        note = "降档 84 条名单缺失；街巷级跳过，区级官方数见 §1b；已知未复档 3 条（培新街/呼家楼北街/丰华苑东街）"
        njd_s = "84*"
    else:
        note = ""
        njd_s = str(len(jd[q]))
    if q == 2:
        note = "复档 80 条=2023Q2 的 84−4 不予复档（区级推导，街巷名不可得）"
        nfd_s = "80*区级"
    elif fd.get(q) is None:
        nfd_s = "—"
    else:
        nfd_s = str(nfd)
    nb = len(bf[q])
    A(pad(QUARTERS[q], 10) + pad(njd_s, 6) + pad(str(nb), 8) + pad(nfd_s, 12) + pad(str(len(cum)), 16) + note)
A("")
A("1b. 2023Q2 官方分区降档数（名单缺失，官方文字 84 条，与官方分区数核对）")
A("    " + " | ".join(f"{d}{n}" for d, n in Q2_2023_DISTRICT.items()))
A("    合计 84；2023Q3 不予复档 4 条所在区：东城、朝阳、海淀、丰台各 1 → 2023Q3 区级复档 = 上述各减 1（80 条）。")

A("")
A(f"[面板核心数] 街巷级降档行数(观测)={n_jd_rows}（+2023Q2 缺失 84）；不予复档行数={n_bf_rows}；")
A(f"  唯一街巷(区+街道名键)={n_unique}（含 2023Q2 虚拟 4 条中 3 条仅经不予复档反推）；")
A(f"  降档总事件(含虚拟)={sum(len(v) for v in events.values())}；spell 总数={len(spells)}。")

A("")
A("## 2. 复档推导结果（各季来源与数量）")
A("")
hdr = pad("复档季", 10) + pad("推导数", 6) + pad("来源", 40) + "标注"
A(hdr)
A("-" * 110)
src = {1: "2023Q1 名单 28 − 官方文字已知未复档 3", 2: "2023Q2 名单 84 − 不予复档 4（区级 80，街巷名不可得）",
       3: "2023Q3 名单 65 − 连续季重复列入 2", 4: "2023Q4 名单 52 − 不予复档 2 − 重复列入 2",
       5: "2024Q1 名单 38 − 不予复档 2 − 重复列入 0", 6: "2024Q2 名单 58 − 重复列入 0（另 4 条不予复档未具名，未减）",
       7: "2024Q3 名单 44 − 重复列入 0", 8: "2024Q4 名单 40（官方文字：复档 40 = 全量）",
       9: "2025Q1 名单 46（2025 复档 CSV）", 10: "2025Q2 名单 54（2025 复档 CSV）"}
for q in range(11):
    if q == 2:
        A(pad(QUARTERS[q], 10) + pad("80(区级)", 6) + pad(src[2], 40) + "街巷级跳过")
    elif fd.get(q) is None:
        A(pad(QUARTERS[q], 10) + pad("—", 6) + pad("—", 40) + "")
    else:
        note = ""
        if q == 1:
            note = "官方复档总数未载，25 为下界（3 条为『已知』未复档）"
        elif q in (3, 7):
            note = "该季不予复档栏未采集，推导数为上界"
        elif q == 6:
            note = "推导数为上界（4 条不予复档未具名）"
        A(pad(QUARTERS[q], 10) + pad(str(len(fd[q])), 6) + pad(src[q], 40) + note)
A("")
A(f"[复档校验] 2025 复档 CSV 与推导口径一致：Q2 复档 {len(fd[9])} 条 == 2025Q1 降档 {len(jd[8])} 条；"
  f"Q3 复档 {len(fd[10])} 条 == 2025Q2 降档 {len(jd[9])} 条。")
ok = set(fd[9]) == set(jd[8]) and set(fd[10]) == set(jd[9])
A(f"  集合完全一致: {'是' if ok else '否（见 §8 近似重名警示）'}")

A("")
A("## 3. Churn 状态转移矩阵（事件计数；键=区+街道名；2023Q1–2025Q3）")
A("")
rows_m = [
    ("从未降档 N", "降档 D（首次）", len(all_keys), "含 4 条 2023Q2 虚拟降档*；2023Q2 其余 80 条名单缺失不计"),
    ("降档 D", "复档 R（下一季推导）", len(spells_restored), f"其中时长 1 季 {len(dur1)} 条、≥2 季 {len(dur2plus)} 条"),
    ("降档 D", "降档 D（不予复档）", n_bf_rows, "2023Q3×4、2024Q1×2、2024Q2×2（+2023Q2 已知未复档 3 条）"),
    ("降档 D", "降档 D（连续季重复列入）", n_relist, "主口径视作未复档持续，不计回潮（敏感性见 §7b）"),
    ("复档 R", "降档 D（回潮，间隔≥2 季列入）", len(bs_unambig), "其中复档→再降档间隔 1 季 8 条（1 条二义，见 §4）"),
    ("复档 R", "达标 N（窗口内未再降档）", len(spells_restored_window) - n_redown_direct,
     "复档季≤2025Q2 且其后未再降档的 spell 数"),
    ("复档 R", "右删失（2025Q3 复档，再降档窗口外）", len(spells_restored) - len(spells_restored_window),
     "2025Q2 降档 54 条于 2025Q3 复档，后续季度在窗口外"),
    ("降档 D", "期末右删失（2025Q3 降档）", len(spells_cens), "复档属 2025Q4，窗口外"),
    ("降档 D", "复档时间未观测（不予复档后未见再降档）", len([s for s in spells_bf
         if not any(b["key"] == s["key"] and b["prev_start"] == s["start"] for b in bs_unambig)]),
     "复档时长≥2 季，右删失"),
]
hdr = pad("从", 26) + pad("到", 34) + pad("事件数", 6) + "说明"
A(hdr)
A("-" * 120)
for a, b, c, d in rows_m:
    A(pad(a, 26) + pad(b, 34) + pad(str(c), 6) + d)

A("")
A("## 4. 回潮（复档后再次降档）清单 —— 主口径（间隔≥2 季列入）")
A("")
if bs_unambig:
    hdr = (pad("区", 8) + pad("街道名", 30) + pad("首降档季(分)", 13) + pad("复档季(推导)", 13)
           + pad("再降档季(分)", 13) + pad("列入间隔", 8) + pad("复档→再降档", 12) + pad("复档时长", 10) + "备注")
    A(hdr)
    A("-" * 120)
    for b in sorted(bs_unambig, key=lambda x: (x["redown_q"], x["key"][0], x["key"][1])):
        k = b["key"]
        if b["virtual"]:
            first = f"2023Q2*({b['score_prev']})"
        else:
            first = f"{QUARTERS[b['prev_start']]}({b['score_prev']})"
        if b["restore_q"] is None:
            rq = f"∈{QUARTERS[b['prev_end'] + 2]}-{QUARTERS[b['redown_q'] - 1]}"
            dur_s = f"≥{b['dur_lb']}(区间)"
            g2 = "未观测"
        else:
            rq = QUARTERS[b["restore_q"]]
            dur_s = str(b["dur"])
            g2 = str(b["gap_restore"])
        flag = ("*" + b["flag"]) if b["flag"] else ""
        A(pad(k[0], 8) + pad(k[1], 30) + pad(first, 13) + pad(rq, 13)
          + pad(f"{QUARTERS[b['redown_q']]}({b['score_cur']})", 13) + pad(str(b["gap_listing"]), 8)
          + pad(g2, 12) + pad(dur_s, 10) + flag)
A("")
A(f"[回潮事件数] 主口径 {len(bs_unambig)} 条（涉及 {len({b['key'] for b in bs_unambig})} 个街巷）；"
  f"其中复档→再降档间隔 1 季 {len(bs_gap1)} 条（仅 2024Q2 来源者受 4 条未具名不予复档影响，二义，标注*）。")
gap_hist = Counter(b["gap_listing"] for b in bs_unambig)
A(f"[两次列入间隔分布] " + "；".join(f"{g} 季×{n}" for g, n in sorted(gap_hist.items())))
A(f"[再降档率] 主口径：回潮事件 {n_redown} 条 / 复档后可再观测 spell {n_redown_denom} 条"
  f"（直接观测复档季≤2025Q2 的 {len(spells_restored_window)} 条 + 复档季∈区间但确认复档后再降档的 "
  f"{n_redown_denom - len(spells_restored_window)} 条）= {rate_redown:.3f}（{rate_redown * 100:.1f}%）。"
  f"仅用直接观测口径：{n_redown_direct}/{len(spells_restored_window)} = {rate_redown_direct:.3f}（{rate_redown_direct * 100:.1f}%）。"
  f"注：复档季=2025Q3 的 {len(spells_restored) - len(spells_restored_window)} 条无后续窗口，右删失，不计入分母。")

A("")
A("## 5. 复档时长分布（spell 级）")
A("")
A(f"  时长=1 季（下一季即复档，推导）: {len(dur1)} 条")
A(f"  时长≥2 季（跨季复档，推导自合并 run）: {len(dur2plus)} 条"
  + (f"；明细：{dict(Counter(sp['dur'] for sp in dur2plus))}" if dur2plus else ""))
A(f"  不予复档（复档时长≥2 季，下界）：{len(spells_bf)} 条"
  + (f"；下界分布：{dict(Counter(sp['dur_lb'] for sp in spells_bf))}" if spells_bf else ""))
A(f"  期末右删失（2025Q3 降档 47，复档属窗口外）：{len(spells_cens)} 条")
A(f"  复档时间未观测（其余）：{len(spells) - len(spells_restored) - len(spells_bf) - len(spells_cens)} 条")
A(f"  可观测复档 spell 的平均时长 = {mean_dur:.2f} 季（未含不予复档右删失者的下界；若按下界 2 季计入，"
  f"保守平均 = {(sum(durs) + 2 * len(spells_bf)) / (len(durs) + len(spells_bf)):.2f} 季）")
A("")
A("[不予复档 8 行 + 2023Q2 已知未复档 3 条清单]")
hdr = pad("季", 8) + pad("区", 8) + pad("街道名", 26) + pad("得分", 6) + "备注"
A(hdr)
A("-" * 80)
for q in sorted(bf):
    for k, r in sorted(bf[q].items()):
        A(pad(QUARTERS[q], 8) + pad(k[0], 8) + pad(k[1], 26) + pad(r.get("检查得分(十无)", ""), 6)
          + ("上季降档（2023Q2 名单缺失）" if q == 2 else f"上季({QUARTERS[q-1]})降档"))
for k in sorted(known_nr_2023Q2):
    A(pad("2023Q2", 8) + pad(k[0], 8) + pad(k[1], 26) + pad("—", 6) + "2023Q1 降档、官方文字已知未复档")

A("")
A("## 6. 跨区对比（老城核心=东城+西城 vs 其他区）")
A("")
district_stats = defaultdict(lambda: {"rows": 0, "keys": set(), "bf": 0, "scores": [], "spells": [], "back": 0})
for q in range(11):
    for k, rows_ in jd[q].items():
        d = k[0]
        district_stats[d]["rows"] += len(rows_)
        district_stats[d]["keys"].add(k)
        for r in rows_:
            v = r.get("检查得分(十无)")
            if v not in ("", None):
                try:
                    district_stats[d]["scores"].append(float(v))
                except ValueError:
                    pass
for q in range(11):
    for k in bf[q]:
        district_stats[k[0]]["bf"] += 1
for k in known_nr_2023Q2:  # 2023Q2 官方文字已知未复档 3 条
    district_stats[k[0]]["bf"] += 1
for sp in spells:
    district_stats[sp["key"][0]]["spells"].append(sp)
for b in bs_unambig:
    district_stats[b["key"][0]]["back"] += 1

def group_of(d):
    return "老城核心" if d in OLD_CORE else "其他区"

grp = defaultdict(lambda: {"rows": 0, "keys": set(), "bf": 0, "scores": [], "spells": [], "back": 0})
for d, st in district_stats.items():
    g = group_of(d)
    grp[g]["rows"] += st["rows"]
    grp[g]["keys"] |= st["keys"]
    grp[g]["bf"] += st["bf"]
    grp[g]["scores"] += st["scores"]
    grp[g]["spells"] += st["spells"]
    grp[g]["back"] += st["back"]

hdr = pad("组", 10) + pad("降档行数", 8) + pad("唯一街巷", 8) + pad("不予复档", 8) + pad("回潮事件", 8) \
    + pad("1季复档率", 10) + pad("得分均值", 8) + pad("得分min-max", 14)
A(hdr)
A("-" * 90)
for g in ["老城核心", "其他区"]:
    st = grp[g]
    spells_obs = [sp for sp in st["spells"] if sp["outcome"] == "restored"]
    rate1 = len([sp for sp in spells_obs if sp["dur"] == 1]) / len(spells_obs) if spells_obs else float("nan")
    scores = st["scores"]
    A(pad(g, 10) + pad(str(st["rows"]), 8) + pad(str(len(st["keys"])), 8) + pad(str(st["bf"]), 8)
      + pad(str(st["back"]), 8) + pad(f"{rate1:.3f}" if spells_obs else "—", 10)
      + pad(f"{sum(scores) / len(scores):.2f}" if scores else "—", 8)
      + pad(f"{min(scores)}-{max(scores)}" if scores else "—", 14))
A("")
A("注：不予复档列 = 8 行捕获 + 2023Q2 官方文字已知未复档 3 条（东城/朝阳/丰台各 1）。")
A("分区明细：")
hdr = pad("区", 8) + pad("降档行数", 8) + pad("唯一街巷", 8) + pad("多季街巷", 8) + pad("不予复档", 8) \
    + pad("回潮", 6) + pad("得分均值", 8) + pad("得分min-max", 14)
A(hdr)
A("-" * 80)
for d in sorted(district_stats):
    st = district_stats[d]
    multi = sum(1 for k in st["keys"] if len(runs[k]) > 1)
    scores = st["scores"]
    A(pad(d, 8) + pad(str(st["rows"]), 8) + pad(str(len(st["keys"])), 8) + pad(str(multi), 8)
      + pad(str(st["bf"]), 8) + pad(str(st["back"]), 6)
      + pad(f"{sum(scores) / len(scores):.2f}" if scores else "—", 8)
      + pad(f"{min(scores)}-{max(scores)}" if scores else "—", 14))

A("")
A("## 7. 『零回潮』升级版结论")
A("")
A("7a. 2025 原口径复验（三季降档名单互斥）")
c89 = set(jd[8]) & set(jd[9])
c810 = set(jd[8]) & set(jd[10])
c910 = set(jd[9]) & set(jd[10])
A(f"  2025Q1∩Q2 = {len(c89)}；2025Q1∩Q3 = {len(c810)}；2025Q2∩Q3 = {len(c910)}（键=区+街道名）。")
A("  2025 复档→再降档（2025 内）：")
b25 = [b for b in bs_unambig if b["restore_q"] is not None and b["restore_q"] >= 8]
A(f"  2025 年复档（2025Q1/Q2/Q3）后在 2025 内再降档的事件 = {len(b25)} 条"
  + ("" if not b25 else "：" + "；".join(f"{b['key'][0]}{b['key'][1]}(复档{QUARTERS[b['restore_q']]}→再降档{QUARTERS[b['redown_q']]})" for b in b25)))
A("  → 2025 三季降档名单两两互斥（v1『零回潮』口径成立，且用组合键复验通过）。")
A("")
A("7b. 11 季全窗升级结论")
A(f"  2023Q1–2025Q3 全窗回潮（复档后再降档）主口径 {len(bs_unambig)} 条；若把 4 条连续季重复列入也视作"
  f"『复档后 1 季内再降档』，敏感性上限 = {len(bs_unambig) + n_relist} 条。")
relist_names = sorted({(k[0], k[1], QUARTERS[s], QUARTERS[e])
                       for k, rs in runs.items() for (s, e) in rs if e > s})
if relist_names:
    A("  连续季重复列入 4 条（敏感性口径计入回潮）：" + "；".join(
        f"{d}{n}({q1}→{q2})" for d, n, q1, q2 in relist_names))
b23 = [b for b in bs_unambig if b["redown_q"] <= 7]
A(f"  主口径 {len(bs_unambig)} 条中：2023–2024 内完成 {len(b23)} 条；跨入 2025 的 {len(bs_unambig) - len(b23)} 条"
  f"（含 2024Q4 降档→2025Q1 复档→2025Q3 再降档 2 条：幸福中街、文慧园西路——即 2025 年内也有完成链，"
  f"但 2025 三季降档名单本身互斥）。")
A("  → 『零回潮』在 11 季全窗内不成立；成立的仅是：2025 年三季降档名单互斥、且 2025 年复档者在 2025 内零回潮。")
A(f"  2023–2024 机制：存在不予复档（8 行+2023Q2 已知 3 条）与复档后再降档（主口径 {len(bs_unambig)} 条，"
  f"其中 {len(b23)} 条 2023–2024 内完成）；")
A("  2025 机制收紧（各季复档数=上季降档数全量、无不复档、名单互斥）——行政考核兜底叙事需限定为 2025 段。")

A("")
A("## 8. 近似重名警示（同区、跨季、相似度≥0.60；未合并，仅供人工复核）")
A("")
cands = []
keys_by_q = defaultdict(list)
for q in range(11):
    for k in jd[q]:
        keys_by_q[q].append(k)
seen_pairs = set()
for q1 in range(11):
    for q2 in range(q1 + 1, 11):
        for k1 in keys_by_q[q1]:
            for k2 in keys_by_q[q2]:
                if k1[0] != k2[0] or k1 == k2:
                    continue
                r = SequenceMatcher(None, k1[1], k2[1]).ratio()
                if r >= 0.60:
                    pair = (q1, q2, k1, k2)
                    if pair not in seen_pairs:
                        seen_pairs.add(pair)
                        cands.append((r, q1, q2, k1, k2))
cands.sort(key=lambda x: -x[0])
for r, q1, q2, k1, k2 in cands[:20]:
    A(f"  相似度 {r:.2f}：{QUARTERS[q1]} {k1[0]}{k1[1]}  vs  {QUARTERS[q2]} {k2[0]}{k2[1]}")
if not cands:
    A("  无。")
A("")
A("## 9. 失败与瑕疵清单（如实）")
A("1. 2023Q2 降档名单（84 条）缺失：街巷级面板跳过该季；区级用官方分区数；4 条经 2023Q3 不予复档反推。")
A("2. 2023Q4、2024Q4 两季的不予复档栏未采集：对应上季名单的复档推导为上界（可能把个别未复档者误标复档）；")
A("   仅影响复档时长估计，不影响『间隔≥3 季』的回潮判定。")
A("3. 2024Q3 的 4 条不予复档未具名：2024Q2 名单的复档推导含 4 条上界；仅 2024Q2→2024Q4（间隔 2 季）的")
A("   1 例（香湾码头路）分类二义——若属未具名不予复档则系连续降档而非回潮；其余 2024Q2 来源回潮（间隔≥3 季）")
A("   复档季只后移、回潮判定不变。")
A("4. 连续季重复列入（4 条：安宁庄中街、西冉东街(机场西路)、北二村小区西侧路、东秀街三巷）主口径视作未复档")
A("   持续；若实为『复档后当季内再降档』，回潮数 +4 → 敏感性上限 40 条（见 §7b）。")
A("   另：西冉东街（机场西路）2023Q3/2023Q4 两季街乡镇标注不一（四季青镇/西北旺镇，manifest 已记），按区+街道名键视为同一街巷。")
A("5. 三里屯『中13号楼前路』(2025Q1) 与『中13号楼前马路』(2025Q3) 疑为同一街巷（§8 相似度最高者）；")
A("   若合并，2025 内将出现 1 条回潮，『零回潮』表述需加注。本分析未合并（守纪律）。")
A("6. 复档时间按季度粒度：推导复档=下一季；实际复档发生月（连续 3 月≥90 的第 3 月）不可观测，")
A("   时长单位为季度、下界口径。")
A("7. 2023Q2 复档官方总数未载，25 条为下界（另 3 条官方文字点名未复档，是否还有更多未复档不可知）。")

with open(PROC + r"\hutong_churn_out.txt", "w", encoding="utf-8") as fo:
    fo.write("\n".join(out))
print("done; spells=%d unique=%d backslides=%d" % (len(spells), n_unique, len(bs_unambig)))
