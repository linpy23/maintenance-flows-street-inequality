# -*- coding: utf-8 -*-
"""
strict_road_v2.py — 严格道路专名重提取与重算（Paper 18 第三波，2026-10-19）

任务 D（阻断项 A1 另一半，替代 ccgp_road_extract.py 的旧"严格"规则）：
  D1 严格提取：读 data/raw/cn/ccgp/ccgp_full_collection.csv 的「标题」列，
     用严格规则重提道路专名，新列 严格道路名_v2 / 严格道路数_v2 写回原文件（保留原列）；
     清单 data/processed/ccgp_strict_roads_v2.csv（原行号/标题/城市/严格道路名_v2/金额万元）
  D2 区县 Spearman 重算（v2 区县补全口径，读 ccgp_district_contracts.csv），
     与 china_v2_out.txt 的 v2 值逐项对比（应一致——严格提取不影响区县归属）
  D3 热点重算：仅严格道路名（跳过泛称），对 ccgp_geocoded.csv 按「道路名」列
     重算 top 20（合同数、金额）与重复率；与 v2 热点表对比并标注泛称清除效果

严格规则（口径，与 analysis/15 任务 D 一致）：
  标准：专名 >=2 汉字 + 后缀 路/街/大道/胡同/巷/桥
  排除泛称：道路/公路/市政道路/村内道路/道路工程/道路养护/道路维修/路面/街道/桥梁/隧道，
    以及任何以"道路/公路"结尾而无实义专名的组合（实义判定=专名非泛称词、
    不含活动词/功能词、或专名本身以路/街等后缀结尾）
  排除机构名：道路养护中心/道路运输局/城市管理委员会/人民政府/办事处等前缀
  一条记录可有 0 或多个路名，用 | 分隔

输出：data/processed/strict_road_v2_out.txt
依赖：pandas、scipy；纯本地，无网络。
"""
import re
from pathlib import Path

import pandas as pd
from scipy import stats

BASE = Path(__file__).resolve().parent.parent
RAW_CCGP = BASE / "data" / "raw" / "cn" / "ccgp" / "ccgp_full_collection.csv"
RAW_INCOME = BASE / "data" / "raw" / "cn" / "income" / "beijing_shanghai_district_income.csv"
PROC_DISTRICT = BASE / "data" / "processed" / "ccgp_district_contracts.csv"
PROC_INCOME_MERGED = BASE / "data" / "processed" / "ccgp_district_income_merged.csv"
PROC_CCGP_GEO = BASE / "data" / "processed" / "ccgp_geocoded.csv"
OUT_TXT = BASE / "data" / "processed" / "strict_road_v2_out.txt"
OUT_LIST = BASE / "data" / "processed" / "ccgp_strict_roads_v2.csv"

# ---------------- 规则常量 ----------------
SUFFIX = "大道|胡同|巷|街|路|桥"
SUFFIX_RE = re.compile(r"(?:大道|胡同|巷|街|路|桥)$")
SPAN_RE = re.compile(r"[一-龥]{2,12}(?:大道|胡同|巷|街|路|桥)")
# 中文连接词（把贪婪匹配吞掉的多路名拆开；"和"不拆——和平路/和硕路是真实路名）
CONN_RE = re.compile(r"至|及|与|到|东侧|西侧|南侧|北侧|周边|沿线")
# "路一X"连接（源数据中破折号被录成"一"的形态；只在后缀后出现才拆，
# 保护 云西一路/规划一路/御桥一体化）
CONN_DASH_RE = re.compile(r"(?<=[路街巷桥])一(?=[一-龥]{2,})(?!体化)")
# 段内第二个路名（"普育西路徽宁路"→两个路名；尾段为 辅路/支路/连接线 类不拆）
SECOND_NAME_RE = re.compile(r"(?<=[路街巷])(?!道|公|面)(?=[一-龥]{2,4}(?:大道|胡同|巷|街|路|桥)$)")
SECOND_NAME_STOP = {"辅路", "北辅路", "南辅路", "东辅路", "西辅路", "支路", "连接线",
                    "联络线", "延伸段", "南延", "北延"}

# 泛称专名（相等即排除）
GENERIC_EQ = {
    "市政", "村内", "城市", "乡村", "农村", "村级", "镇域", "区属", "田间", "出京线",
    "机非", "混行", "新建", "规划", "配套", "管线", "单位", "立交", "高架", "天桥",
    "跨线", "跨河", "跨路", "人行", "上行", "下行", "公共", "零星", "各条",
    "网红", "无名",
}
# 泛称片段（专名包含即排除）
GENERIC_IN = ["市政", "村内", "城市", "乡村", "农村", "村级", "镇域", "区属", "田间",
              "出京线", "机非", "混行", "道路", "公路", "街道", "街坊", "园区",
              "校区", "校园", "地块", "区域", "新城", "临时"]
# 活动词（专名包含即排除；只用于"…道路/…公路"结尾的真专名判定）
ACTIVITY_IN = ["加固", "养护", "维修", "修建", "改建", "扩建", "修复", "改造", "提升",
               "整治", "建设", "施工", "工程", "管理", "运输", "清扫", "保洁", "绿化",
               "硬化", "照明", "排水", "边坡", "路基", "标线", "护栏", "大修", "中修",
               "小修", "应急", "抢险", "拆迁", "征收", "移栽", "补植", "喷淋", "洗扫",
               "新建", "规划", "配套", "一体化", "掘路", "保养", "管养", "挖掘",
               "铺装", "翻建", "整修", "场地", "平整", "管线", "项目", "采购", "服务",
               "检测", "勘察", "设计", "测绘", "评估", "审计", "监理", "年度", "完善",
               "较差", "连接", "板块", "高架"]
# 功能词（专名包含即排除；"各"不列——梁各庄西路等真实名含"各"）
FUNC_IN = ["及", "与", "至", "到", "的", "之", "等", "其", "相关", "段", "侧",
           "线", "内", "外", "单位", "管线", "东侧", "西侧", "南侧", "北侧", "两侧",
           "沿线", "周边", "项目", "在", "治理", "工程"]
# 真专名额外单字泛称（只用于"…道路/…公路"结尾判定）
TP_SINGLE = ["市", "区", "县", "镇", "乡", "村", "级", "南", "北", "东", "西"]
# "…道路/…公路"真专名前导活动词（剥掉后剩余>=3字才剥，保护"规划五路道路"→规划五路）
LEAD_ACT_RE = re.compile(
    r"^(?:连接|新建|规划|改建|扩建|大修|中修|小修|改造|整治|维修|养护)(?=[一-龥]{3,})")

# 整名黑名单
BLACKLIST = {
    "市政路", "市政街", "市政道路", "城市道路", "村内道路", "乡村道路", "农村道路",
    "区属道路", "镇域道路", "田间道路", "出京线道路", "机非混行道路", "新建道路",
    "规划道路", "配套道路", "支路", "主干路", "次干路", "快速路", "高速公路",
    "市政公路", "乡村公路", "农村公路", "道路", "公路", "路面", "街道", "桥梁", "隧道",
    "环路", "内环", "外环",
}

# 前缀剥离模式（循环使用，每次至多剥一层；lookahead 保证剥后仍有>=2字）
STRIP_PATS = [
    re.compile(r"^(?:北京市|上海市|北京|上海)(?=[一-龥]{2,})"),
    re.compile(r"^[一-龥]{1,8}(?:经济开发区|开发区)(?=[一-龥]{2,})"),
    re.compile(r"^[一-龥]{1,8}(?:区|新区|县)(?=[一-龥]{2,})"),
    re.compile(r"^[一-龥]{1,8}新城(?=[一-龥]{2,})"),
    re.compile(r"^[一-龥]{1,6}科学城(?=[一-龥]{2,})"),
    re.compile(r"^[一-龥]{0,8}(?:管理委员会|委员会)(?=[一-龥]{2,})"),
    re.compile(r"^[一-龥]{0,8}(?:管理中心|服务中心|发展中心|中心)(?=[一-龥]{2,})"),
    re.compile(r"^[一-龥]{0,8}(?:人民政府|政府)(?=[一-龥]{2,})"),
    re.compile(r"^[一-龥]{0,8}(?:办事处|事务所)(?=[一-龥]{2,})"),
    re.compile(r"^[一-龥]{0,8}(?:养护中心|运输局|运输中心|管理站|养护站)(?=[一-龥]{2,})"),
    re.compile(r"^[一-龥]{0,8}分局(?=[一-龥]{2,})"),
    re.compile(r"^[一-龥]{0,8}(?:经济合作社|合作社)(?=[一-龥]{2,})"),
    re.compile(r"^[一-龥]{1,8}镇(?=[一-龥]{3,})"),
    re.compile(r"^[一-龥]{1,6}公园(?=[一-龥]{3,})"),
    re.compile(r"^(?:本级|配合)(?=[一-龥]{2,})"),
    re.compile(r"^年(?=[一-龥]{2,})"),
    re.compile(r"^[一-龥]{1,8}街道(?=[一-龥]{2,})"),
    # 活动描述前缀（剥"新建/规划"，但保护 规划五路/新建村路 类真实名）
    re.compile(r"^(?:新建|规划)(?=[一-龥]{3,})(?![村镇乡])"),
]


def read_csv(path):
    return pd.read_csv(path, encoding="utf-8-sig")


def amount_wan(s):
    """金额字符串 → 万元数值；缺失/不可解析返回 None（与 china_v2.py 同口径）。"""
    if s is None or (isinstance(s, float) and pd.isna(s)) or str(s).strip() == "":
        return None
    t = str(s).strip()
    m = re.search(r"([0-9][0-9,\.]*)", t)
    if not m:
        return None
    v = float(m.group(1).replace(",", ""))
    if "万元" in t:
        return v
    if "元" in t:
        return v / 1e4
    return v


def _strip_suffix(s):
    m = SUFFIX_RE.search(s)
    return (s[:m.start()], m.group(0)) if m else (s, "")


def _strip_prefixes(s):
    """循环剥离行政区划/机构前缀，每次至多一层。"""
    for _ in range(8):
        changed = False
        for pat in STRIP_PATS:
            m = pat.match(s)
            if m:
                s = s[m.end():]
                changed = True
                break
        if not changed:
            break
    return s


def _second_split(frag):
    """段内第二路名拆分（保护 北辅路/支路 类尾段）。"""
    parts = SECOND_NAME_RE.split(frag)
    if len(parts) <= 1:
        return [frag]
    if parts[-1] in SECOND_NAME_STOP:
        return [frag]
    return [p for p in parts if p]


def _clean_fragment(frag):
    """对单个候选片段做清洗：前缀剥离 + 道路/公路结尾判定 + 泛称/活动/功能词过滤。
    返回合法道路名或 None。"""
    f = frag
    stem, suf = _strip_suffix(f)
    if not suf or len(stem) < 2:
        return None
    # --- "…道路 / …公路" 结尾分支 ---
    if stem.endswith("道") or stem.endswith("公"):
        suf_full = "公路" if stem.endswith("公") else "道路"
        tp = stem[:-1]                      # 真专名
        # 前导活动词（"连接沪青平公路"→沪青平公路；"规划西安路道路"→西安路；
        # 剩余<3字不剥，保护"规划五路道路"→规划五路）
        m_lead = LEAD_ACT_RE.match(tp)
        if m_lead:
            tp = tp[m_lead.end():]
        tp = _strip_prefixes(tp)
        # 真专名本身以路/街等后缀结尾 → 取真专名（"水杨红街道路"→水杨红街）
        m_suf = SUFFIX_RE.search(tp)
        if m_suf and len(tp) - len(m_suf.group(0)) >= 2:
            return None if ("主路" in tp or "临时路" in tp) else tp
        # 真专名带"段/侧/沿线/南延…"尾巴但剥掉后是合法路名（"立汤路段道路"→立汤路）
        tp2 = re.sub(r"(?:段|侧|沿线|南延|北延|东延|西延)+$", "", tp)
        m_suf2 = SUFFIX_RE.search(tp2) if tp2 else None
        if tp2 and tp2 != tp and m_suf2 and len(tp2) - len(m_suf2.group(0)) >= 2:
            return tp2
        # 否则按"无实义专名"判定
        if (len(tp) < 2 or tp in GENERIC_EQ
                or any(g in tp for g in GENERIC_IN)
                or any(a in tp for a in ACTIVITY_IN)
                or any(x in tp for x in FUNC_IN)
                or any(s in tp for s in TP_SINGLE)):
            return None
        return tp + suf_full                # 有实义专名（京津公路/沪南公路）
    # --- 普通分支：前缀剥离 ---
    f = _strip_prefixes(f)
    stem2, suf2 = _strip_suffix(f)
    if not suf2 or len(stem2) < 2:
        return None
    if f in BLACKLIST or stem2 in GENERIC_EQ:
        return None
    if any(g in stem2 for g in GENERIC_IN) or any(x in stem2 for x in FUNC_IN):
        return None
    if "主路" in f or "临时路" in f:
        return None
    return f


def strict_names(title):
    """标题 → 严格道路专名列表（有序去重）。"""
    title = str(title)
    out = []
    for m in SPAN_RE.finditer(title):
        span = m.group(0)
        nxt = title[m.end():m.end() + 2]
        # 整段上下文过滤：桥梁/街道(行政)/路面
        if span.endswith("桥") and nxt.startswith("梁"):
            continue
        if span.endswith("街") and nxt.startswith("道") and not nxt.startswith("道路"):
            continue
        if span.endswith("路") and nxt.startswith("面") and not nxt.startswith("面层"):
            continue
        for frag0 in CONN_RE.split(span):
            for frag1 in CONN_DASH_RE.split(frag0):
                for frag in _second_split(frag1):
                    name = _clean_fragment(frag)
                    if name and name not in out:
                        out.append(name)
    return out


def spearman_table(df, xcol, ycol, label):
    rho, p = stats.spearmanr(df[xcol], df[ycol])
    return f"{label}: n={len(df)}, rho={rho:+.3f}, p={p:.3f}"


def spearman_group(merged, group_city=None):
    sub = merged if group_city is None else merged[merged["城市"] == group_city]
    if len(sub) < 3:
        return None
    return (spearman_table(sub, "合同数", "人均可支配收入_元", "合同数×收入"),
            spearman_table(sub, "金额万元", "人均可支配收入_元", "金额×收入"))


def main():
    lines = []
    lines.append("=" * 78)
    lines.append("中国层 严格道路名 v2 重提取与重算（2026-10-19）strict_road_v2.py")
    lines.append("=" * 78)

    # ============================ D1 严格提取 ============================
    lines.append("\n" + "#" * 78)
    lines.append("# D1 严格道路专名重提取（规则见脚本头部；替代旧 ccgp_road_extract.py）")
    lines.append("#" * 78)

    raw = read_csv(RAW_CCGP)
    n_all = len(raw)
    titles = raw["标题"].fillna("").astype(str)
    names_list = titles.map(strict_names)
    raw["严格道路名_v2"] = ["|".join(ns) for ns in names_list]
    raw["严格道路数_v2"] = [len(ns) for ns in names_list]
    has = raw["严格道路数_v2"] > 0
    simple_has = raw["道路名提取"].fillna("").astype(str).ne("")

    n_simple = int(simple_has.sum())
    n_strict = int(has.sum())
    lines.append(f"全量行数: {n_all}（北京 {(raw['城市']=='北京').sum()} / 上海 {(raw['城市']=='上海').sum()}）")
    lines.append(f"简单规则（道路名提取列）命中: {n_simple} 行（{n_simple/n_all:.1%}）——对照基线")
    lines.append(f"旧'严格'规则（严格道路名列）命中: {int(raw['严格道路名'].fillna('').astype(str).ne('').sum())} 行"
                 f"（{raw['严格道路名'].fillna('').astype(str).ne('').mean():.1%}，含泛称，作废）")
    lines.append(f"严格规则 v2 命中: {n_strict} 行（{n_strict/n_all:.1%}）")
    for city in ["北京", "上海"]:
        sub = has & (raw["城市"] == city)
        lines.append(f"  按城市: {city} {int(sub.sum())}/{int((raw['城市']==city).sum())}"
                     f"（{sub.sum()/(raw['城市']==city).sum():.1%}）")
    n_names = int(raw["严格道路数_v2"].sum())
    lines.append(f"提取路名总条次: {n_names}；每行平均 {n_names/n_all:.2f} 个")

    # 写回 collection（保留原列，新增两列）
    raw.to_csv(RAW_CCGP, index=False, encoding="utf-8-sig")
    lines.append("已写回新列 严格道路名_v2 / 严格道路数_v2 → ccgp_full_collection.csv（原列保留）")

    # 清单落盘（仅命中行）
    raw["金额万元"] = raw["金额"].apply(amount_wan)
    list_out = raw.loc[has, ["标题", "城市", "严格道路名_v2", "金额万元"]].copy()
    list_out.insert(0, "原行号", raw.index[has] + 1)
    list_out.to_csv(OUT_LIST, index=False, encoding="utf-8-sig")
    lines.append(f"清单落盘: {OUT_LIST.name}（{len(list_out)} 行，含 原行号/标题/城市/严格道路名_v2/金额万元）")

    lines.append("\n[严格提取路名 top 40（按条次）]")
    flat = [n for ns in names_list for n in ns]
    for name, cnt in pd.Series(flat).value_counts().head(40).items():
        lines.append(f"  {name:<16} {cnt}")

    lines.append("\n[被旧规则提取、被严格规则丢弃的 span top 25（泛称清除审计）]")
    old_names = raw["严格道路名"].fillna("").astype(str)
    old_flat = [n for ns in old_names for n in ns.split("|") if n]
    old_counts = pd.Series(old_flat).value_counts()
    new_set = set(flat)
    dropped = old_counts[~old_counts.index.isin(new_set)].head(25)
    for name, cnt in dropped.items():
        lines.append(f"  {name:<24} {cnt}")

    # ============================ D2 区县 Spearman ============================
    lines.append("\n" + "#" * 78)
    lines.append("# D2 区县 Spearman 重算（v2 区县补全口径）+ 与 china_v2_out.txt 对比")
    lines.append("#" * 78)

    income = read_csv(RAW_INCOME)
    income["区县"] = income["区县"].str.replace(r"(区|新区)$", "", regex=True)

    v1_merged = read_csv(PROC_INCOME_MERGED)
    dist = read_csv(PROC_DISTRICT)
    v2 = dist[(dist["区县_补全"].notna()) & (dist["区县_补全"].astype(str) != "未识别")]
    v2 = v2[["城市", "区县_补全", "合同数_补全", "金额万元_补全"]].rename(
        columns={"区县_补全": "区县", "合同数_补全": "合同数", "金额万元_补全": "金额万元"})
    v2_merged = v2.merge(income, on=["城市", "区县"], how="inner")
    v1_pairs = set(zip(v1_merged["城市"], v1_merged["区县"]))
    v2_same = v2_merged[v2_merged.apply(lambda r: (r["城市"], r["区县"]) in v1_pairs, axis=1)]

    # china_v2_out.txt 期望值（rho, p）——S1/S2/S3 × 双城/北京/上海 × 合同数/金额
    EXPECT = {
        "S1": {"双城": [(-0.188, 0.380), (-0.023, 0.916)],
               "北京": [(-0.017, 0.957), (+0.071, 0.817)],
               "上海": [(-0.360, 0.277), (-0.082, 0.811)]},
        "S2": {"双城": [(-0.234, 0.271), (+0.239, 0.260)],
               "北京": [(-0.022, 0.943), (+0.253, 0.405)],
               "上海": [(-0.334, 0.315), (+0.082, 0.811)]},
        "S3": {"双城": [(-0.480, 0.008), (-0.135, 0.484)],
               "北京": [(-0.328, 0.232), (-0.132, 0.639)],
               "上海": [(-0.467, 0.092), (-0.204, 0.483)]},
    }
    EXPECT_N = {"S1": {"双城": 24, "北京": 13, "上海": 11},
                "S2": {"双城": 24, "北京": 13, "上海": 11},
                "S3": {"双城": 29, "北京": 15, "上海": 14}}

    all_match = True
    for spec, df in [("S1", v1_merged), ("S2", v2_same), ("S3", v2_merged)]:
        lines.append(f"\n{spec}（{'补全前 v1 表口径' if spec=='S1' else '补全后·同24区' if spec=='S2' else '补全后·全样本'}）:")
        for city in ["双城", "北京", "上海"]:
            c = None if city == "双城" else city
            sub = df if c is None else df[df["城市"] == c]
            r_c, p_c = stats.spearmanr(sub["合同数"], sub["人均可支配收入_元"])
            r_a, p_a = stats.spearmanr(sub["金额万元"], sub["人均可支配收入_元"])
            exp_c, exp_a = EXPECT[spec][city]
            ok = (len(sub) == EXPECT_N[spec][city]
                  and abs(r_c - exp_c[0]) < 0.0005 and abs(p_c - exp_c[1]) < 0.0005
                  and abs(r_a - exp_a[0]) < 0.0005 and abs(p_a - exp_a[1]) < 0.0005)
            all_match &= ok
            lines.append(f"  [{city:<3}] 合同数×收入: n={len(sub)}, rho={r_c:+.3f}, p={p_c:.3f}"
                         f"（期望 {exp_c[0]:+.3f}/{exp_c[1]:.3f}）| "
                         f"金额×收入: n={len(sub)}, rho={r_a:+.3f}, p={p_a:.3f}"
                         f"（期望 {exp_a[0]:+.3f}/{exp_a[1]:.3f}）| {'MATCH' if ok else 'DIFF'}")
    lines.append(f"\n对比结论: {'全部 9 组 18 项与 china_v2_out.txt 一致（严格提取不影响区县归属，v2 补全口径即终口径）'
                 if all_match else '存在差异——见上表 DIFF 行'}")

    # ============================ D3 热点重算 ============================
    lines.append("\n" + "#" * 78)
    lines.append("# D3 热点重算：仅严格道路名（跳过泛称），按 ccgp_geocoded.csv 道路名列")
    lines.append("#" * 78)

    geo = read_csv(PROC_CCGP_GEO)
    geo["金额万元"] = geo["金额"].apply(amount_wan)
    rows = []
    kept_rows, dropped_rows = [], []
    for _, r in geo.iterrows():
        key_names = strict_names(r.get("道路名", ""))
        if key_names:
            kept_rows.append(r)
            for n in key_names:
                rows.append({"原行号": r["原行号"], "道路名_严格": n,
                             "道路名_原": r["道路名"], "formatted_address": r["formatted_address"],
                             "location": r["location"], "金额万元": r["金额万元"],
                             "城市": r["城市"], "标题": r["标题"]})
        else:
            dropped_rows.append(r)
    kept = pd.DataFrame(rows)
    geo_kept = pd.DataFrame(kept_rows)
    n_geo = len(geo)

    lines.append(f"地理编码行: {n_geo} → 严格保留 {len(geo_kept)} 行（{len(geo_kept)/n_geo:.1%}）"
                 f" / 跳过 {len(dropped_rows)} 行（{len(dropped_rows)/n_geo:.1%}，泛称或无实义专名）")
    lines.append(f"严格路名键（多路名行拆分后）: {len(kept)} 条；唯一路名键 {kept['道路名_严格'].nunique()} 个")

    lines.append("\n[被跳过的 道路名 值 top 20（泛称清除清单）]")
    for name, cnt in pd.Series([str(r["道路名"]) for r in dropped_rows]).value_counts().head(20).items():
        lines.append(f"  {name:<24} {cnt}")

    # 重复率（严格子集）
    n_addr = geo_kept["formatted_address"].nunique()
    rep = geo_kept.groupby("formatted_address").size()
    n_rep = int((rep >= 2).sum())
    n_in_rep = int(rep[rep >= 2].sum())
    n_contract = int(geo_kept["原行号"].nunique())
    lines.append("\n[严格子集重复率（与 v2 全口径对照）]")
    lines.append(f"  v2 全口径（对照）: 944 行 → 222 唯一地址，重复地址 202（91.0%），覆盖 924 行（97.9%），"
                 f"单地址最大 56；去重合同口径 91.0%，单地址最大合同 56")
    lines.append(f"  严格子集: {len(geo_kept)} 行 → {n_addr} 唯一地址；重复地址（>=2 行）{n_rep} 个"
                 f"（{n_rep/n_addr:.1%}），覆盖 {n_in_rep} 行（{n_in_rep/len(geo_kept):.1%}）；"
                 f"单地址最大 {int(rep.max()) if len(rep) else 0}")
    rep_contracts = geo_kept.groupby("formatted_address")["原行号"].nunique()
    n_rep_c = int((rep_contracts >= 2).sum())
    lines.append(f"  去重合同口径: 同地址承接 >=2 个不同合同公告的地址 {n_rep_c} 个（{n_rep_c/n_addr:.1%}）；"
                 f"单地址最大合同 {int(rep_contracts.max()) if len(rep_contracts) else 0}")
    lines.append(f"  涉及合同公告（原行号）: {n_contract} 个（v2 全口径 493）")

    # 热点表（按严格路名键；金额按 (原行号, 键) 去重，与 v2 地址级去重同约定）
    amt = kept.drop_duplicates(["原行号", "道路名_严格"]).groupby("道路名_严格")["金额万元"].apply(
        lambda s: s.fillna(0).sum())
    hot = (kept.groupby("道路名_严格")
           .agg(条目数=("原行号", "size"),
                合同数=("原行号", "nunique"),
                城市=("城市", lambda s: s.mode().iloc[0] if not s.mode().empty else ""))
           .reset_index())
    hot["总金额万元_去重合同"] = hot["道路名_严格"].map(amt)

    lines.append("\n[Top 20 热点道路（严格口径，按去重合同数）]")
    lines.append(f"  {'#':<3}{'道路名':<16}{'合同数':>5}{'条目数':>5}{'总金额万元(去重合同)':>18}  城市")
    for i, (_, r) in enumerate(hot.sort_values("合同数", ascending=False).head(20).iterrows(), 1):
        lines.append(f"  {i:<3}{r['道路名_严格']:<16}{int(r['合同数']):>5}{int(r['条目数']):>5}"
                     f"{r['总金额万元_去重合同']:>18.2f}  {r['城市']}")
    lines.append("\n[Top 20 热点道路（严格口径，按去重合同金额）]")
    for i, (_, r) in enumerate(hot.sort_values("总金额万元_去重合同", ascending=False).head(20).iterrows(), 1):
        lines.append(f"  {i:<3}{r['道路名_严格']:<16}{int(r['合同数']):>5}{int(r['条目数']):>5}"
                     f"{r['总金额万元_去重合同']:>18.2f}  {r['城市']}")

    # 与 v2 热点表对比：旧 top20 地址的归宿
    old_top = [
        ("北京市密云区水杨红街", 56), ("北京市密云区云西四路", 52), ("北京市昌平区市政道路", 40),
        ("北京市密云区新南路", 31), ("北京市密云区密兴路", 31), ("北京市朝阳区京密路", 30),
        ("北京市朝阳区亮马河北街", 27), ("北京市密云区云西三街", 22), ("北京市密云区云西一街", 20),
        ("北京市通州区春明西路", 19), ("北京市密云区统军庄", 16), ("上海市金山区新建", 11),
        ("北京市通州区通济路", 10), ("北京市通州区运河东大街", 10), ("北京市朝阳区东四环中路", 9),
        ("北京市延庆区张家湾", 9), ("北京市密云区顺潮街", 8), ("上海市宝山区镇新路", 8),
        ("北京市丰台区北京市城市道路", 8), ("上海市宝山区杨泰路", 8),
    ]
    lines.append("\n[旧 v2 top20 地址在严格口径下的归宿（泛称清除效果）]")
    for addr, cnt in old_top:
        sub = geo[geo["formatted_address"] == addr]
        if sub.empty:
            lines.append(f"  {addr:<24} 旧合同数 {cnt:>2} | 无对应行")
            continue
        modes = sub["道路名"].mode()
        rname = str(modes.iloc[0]) if not modes.empty else ""
        ns = strict_names(rname)
        if ns:
            key = "|".join(ns)
            new_cnt = int(hot.loc[hot["道路名_严格"].isin(ns), "合同数"].sum()) if False else None
            per_key = "; ".join(
                f"{n}={int(hot.loc[hot['道路名_严格']==n,'合同数'].iloc[0])}"
                for n in ns if (hot["道路名_严格"] == n).any())
            lines.append(f"  {addr:<24} 旧合同数 {cnt:>2} | 保留 → {key}（{per_key}）")
        else:
            lines.append(f"  {addr:<24} 旧合同数 {cnt:>2} | 清除（泛称/非道路名: {rname}）")

    OUT_TXT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    print("\n[完成] 输出: %s / %s" % (OUT_TXT, OUT_LIST))


if __name__ == "__main__":
    main()
