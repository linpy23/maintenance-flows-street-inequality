# -*- coding: utf-8 -*-
"""Paper 18 第二波：英国版 beta（当局级维护投资强度）构造 + "投资决定动态"检验

构造：
  beta_la,t = 年维护投资 / 重置价值
  分子 = RO2 结构维修线 31+32+33（net current expenditure，£k）
       + COR Structural Maintenance（principal + other，£k）
  分母 = 当局自管道路长度（英里）x 2 车道 x 单位成本
  单位成本（两个口径，见 uc 定义处注释）：
    UC_REPL = 1.0M £/车道英里（重置价值口径：DfT/AtkinsRealis 2024《Economic
      Appraisal for Investing in Local Highways Maintenance》英格兰地方路网
      资产价值 ~£400bn / ~17.5 万英里；AIA ALARM 2025 引述"名义资产价值超
      £400bn"。£400bn / (17.5万英里 x 2 车道) ~ £1.14M/车道英里，取整 1.0M）
    UC_RESURF = 0.2M £/车道英里（重铺单价口径：Walsall HAMS 路面重铺
      £20-50/m²、CIPFA Infrastructure Assets Code 工作示例与 Hertfordshire
      2013 单价清单（plane+inlay ~£13/m²、全幅重建 ~£100/m²），
      1 车道英里 ~5,950 m² -> £120-300k，取 200k，标注为量级假设）
  beta 为英格兰口径（RO2/COR 仅英格兰；RDL 取 E 码当局，2024 路长插值）。

数据源（全部已下载）：
  RO2 收入：2009/10-2016/17 逐文件解析（xls 三块结构，块(3)=NCE；
            2015-16/16-17 xlsx 单块，每线 7 列，第 7 列=NCE）；
            2017/18-2025/26 用 RO 多年时间序列 v4（net_cur_exp 列）
  COR 资本：2009/10-2024/25（2008/09 无独立道路表，跳过并注明）
  RDL 路长：2009-2023 + 2025（2024 = (2023+2025)/2 插值）
  状况：data/processed/uk_ruc_v2_panel.csv（%red A 路，FYE2008-2026）
  IMD：data/raw/uk/imd/File_7（LSOA 收入得分 -> LA 均值，同 uk_panel_v1.py）

输出：data/processed/uk_beta_out.txt（全部表）、uk_beta_panel.csv、
      uk_beta_la_summary.csv
"""
import csv
import glob
import os
import re
import site
import sys

# python -I 下用户 site-packages 不在 sys.path，手动补回（与 uk_funding_download.py 同法）
sys.path.append(site.getusersitepackages())
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:  # noqa: BLE001
    pass

import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy.stats import pearsonr, spearmanr

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from uk_funding_download import parse_ods  # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..'))

FUND = os.path.join(ROOT, "data", "raw", "uk", "funding")
UK = os.path.join(ROOT, "data", "raw", "uk")
PROC = os.path.join(ROOT, "data", "processed")

LANES = 2.0
UC_REPL = 1.0e6      # £/车道英里，重置价值口径（基准）
UC_RESURF = 0.2e6    # £/车道英里，重铺单价口径（替代）
EXCL_ONS = {"E92000001", "E61000001"}  # England 汇总 / GLA
ONS_RE = re.compile(r"^E\d{8}$")
ECODE_RE = re.compile(r"^E\d{4}$")

out = []


def p(*args):
    line = " ".join(str(a) for a in args)
    out.append(line)
    print(line, flush=True)


def num(x):
    if isinstance(x, str):
        x = x.strip().replace("�", "")
        if x in ("", "-", "..") or re.search(r"\[[a-z]\]", x, re.I):
            return np.nan
        x = x.replace(",", "")
    return pd.to_numeric(x, errors="coerce")


def find_row(rows, pred):
    for i, r in enumerate(rows):
        if pred(r):
            return i, r
    return None, None


def norm(c):
    return re.sub(r"[^a-z]", "", str(c).lower())


def parse_ro2_xls(yearly_files, year_label):
    """xls 时代三块解析。返回 {块: {ecode: {l11,l31,l32,l33}}}（£k）。

    yearly_files: {块: (路径, 组内列偏移)}；块 exp/inc 取组内第 3 列
    （Total Expenditure / Total Income），块 nce 取组内第 1 列（NCE）。
    """
    res = {}
    for blk, (path, off) in yearly_files.items():
        with open(path, encoding="utf-8-sig", errors="replace") as fh:
            rows = list(csv.reader(fh))
        i_name, name_row = find_row(rows, lambda r: any(
            "Highways maintenance p" in str(c) for c in r))
        i_hdr, _ = find_row(rows, lambda r: str(r[0]).strip() == "E-code")
        if i_name is None or i_hdr is None:
            raise ValueError(f"{year_label} {blk}: name/hdr row not found in {os.path.basename(path)}")
        cats = []
        for j, c in enumerate(name_row):
            s = str(c).strip()
            if j >= 4 and s:
                cats.append((s, j))
        sm_cats = [c for c in cats if c[0].lower().startswith("structural maintenance")]
        if len(sm_cats) < 3:
            raise ValueError(f"{year_label} {blk}: {len(sm_cats)} structural cats")
        line_col = {
            "l11": next((c[1] for c in cats if "highways maintenance p" in c[0].lower()), None),
            "l31": sm_cats[0][1], "l32": sm_cats[1][1], "l33": sm_cats[2][1],
        }
        d = {}
        for r in rows[i_hdr + 1:]:
            if not r or not ECODE_RE.match(str(r[0]).strip()):
                continue
            d[str(r[0]).strip()] = {k: num(r[c + off]) if c is not None else np.nan
                                    for k, c in line_col.items()}
        res[blk] = d
    return res


def cor_parse(path, hdr_pred, id_cols, sm_cols, br_col, fy, ecode2ons):
    with open(path, encoding="utf-8-sig", errors="replace") as fh:
        rows = list(csv.reader(fh))
    i_hdr, _ = find_row(rows, hdr_pred)
    if i_hdr is None:
        raise ValueError(f"{fy}: COR header not found in {os.path.basename(path)}")
    d_sm, d_br = {}, {}
    for r in rows[i_hdr + 1:]:
        if len(r) < 3:
            continue
        ons = str(r[id_cols["ons"]]).strip() if id_cols["ons"] is not None else ""
        ec = str(r[id_cols["ec"]]).strip() if id_cols["ec"] is not None else ""
        if not ONS_RE.match(ons):
            if ECODE_RE.match(ec) and ec in ecode2ons:
                ons = ecode2ons[ec]
            else:
                continue
        if ons in EXCL_ONS:
            continue
        v = num(r[sm_cols[0]]) + num(r[sm_cols[1]])
        d_sm[ons] = d_sm.get(ons, 0.0) + (v if not np.isnan(v) else 0.0)
        vb = num(r[br_col])
        d_br[ons] = d_br.get(ons, 0.0) + (vb if not np.isnan(vb) else 0.0)
    return d_sm, d_br


def rdl_extract(rows):
    """RDL0102a 行 -> {ONS: LA 自管英里}（principal A + B + C/U，rural+urban）。"""
    i_hdr = next((i for i, r in enumerate(rows)
                  if norm(r[0]) in ("onsareacode", "onscode")), None)
    if i_hdr is None:
        raise ValueError("RDL header not found")
    hdr = [norm(c) for c in rows[i_hdr]]

    def col(prefix):
        for j, h in enumerate(hdr):
            if h.startswith(prefix):
                return j
        return None

    c_pr = col("principalrurala") or col("locallymanagedrurala")
    c_pu = col("principalurbana") or col("locallymanagedurbana")
    c_br = col("ruralb")
    c_bu = col("urbanb")
    c_cr = col("ruralc")
    c_cu = col("urbanc")
    c_ur = col("ruralu")
    c_uu = col("urbanu")
    d = {}
    for r in rows[i_hdr + 1:]:
        ons = str(r[0]).strip()
        if not ONS_RE.match(ons):
            continue
        tot = 0.0
        for c in (c_pr, c_pu, c_br, c_bu, c_cr, c_cu, c_ur, c_uu):
            if c is not None:
                v = num(r[c])
                tot += v if not np.isnan(v) else 0.0
        d[ons] = tot
    return d


def main():
    p("#" * 78)
    p("# 英国版 beta 构造 + 投资决定动态检验（uk_beta.py，2026-10-25）")
    p("#" * 78)

    # ============ 1. RO2 收入（NCE，£k） ============
    ro2_rev = {}   # fy_end -> {ons: NCE(31+32+33)}
    ro2_wide = {}  # fy_end -> {ons: NCE(11)}
    ro2_br = {}    # fy_end -> {ons: NCE(33)}
    ecode2ons = {}

    # ---- 1a. xls 时代 2009/10-2014/15（2008/09 无块(3)=NCE，跳过） ----
    p("\n[RO2-xls] 2009/10-2014/15 逐文件解析（块(1)=TE, 块(2)=TI, 块(3)=NCE）")
    ro2_dir = os.path.join(FUND, "ro2")
    xls_years = {
        2010: ("RO2__RO2_LA_Data_2009-10_(1).csv",
               "RO2__RO2_LA_Data_2009-10_(2).csv",
               "RO2__RO2_LA_Data_2009-10_(3).csv"),
        2011: ("Revenue_Outturn__RO2__data_2010-11_by_LA_-_27-Nov-2012-v2__RO2_LA_Data_2010-11_(1).csv",
               "Revenue_Outturn__RO2__data_2010-11_by_LA_-_27-Nov-2012-v2__RO2_LA_Data_2010-11_(2).csv",
               "Revenue_Outturn__RO2__data_2010-11_by_LA_-_27-Nov-2012-v2__RO2_LA_Data_2010-11_(3).csv"),
        2012: ("Revenue_Outturn__RO2__data_2011-12_by_LA_-_Revised_28-Nov-2013__RO2_LA_Data_2011-12_(1).csv",
               "Revenue_Outturn__RO2__data_2011-12_by_LA_-_Revised_28-Nov-2013__RO2_LA_Data_2011-12_(2).csv",
               "Revenue_Outturn__RO2__data_2011-12_by_LA_-_Revised_28-Nov-2013__RO2_LA_Data_2011-12_(3).csv"),
        2013: ("Revenue_Outturn__RO2__data_2012-13_by_LA__Revised__-_18-Feb-2014__RO2_LA_Data_2012-13_(1).csv",
               "Revenue_Outturn__RO2__data_2012-13_by_LA__Revised__-_18-Feb-2014__RO2_LA_Data_2012-13_(2).csv",
               "Revenue_Outturn__RO2__data_2012-13_by_LA__Revised__-_18-Feb-2014__RO2_LA_Data_2012-13_(3).csv"),
        2014: ("Revenue_Outturn__RO2__data_2013-14_by_LA__RO2_LA_Data_2013-14_(1).csv",
               "Revenue_Outturn__RO2__data_2013-14_by_LA__RO2_LA_Data_2013-14_(2).csv",
               "Revenue_Outturn__RO2__data_2013-14_by_LA__RO2_LA_Data_2013-14_(3).csv"),
        2015: ("Revenue_Outturn__RO2__data_2014-15_by_LA_-_02-Feb-2016__RO2_LA_Data_2014-15_(1).csv",
               "Revenue_Outturn__RO2__data_2014-15_by_LA_-_02-Feb-2016__RO2_LA_Data_2014-15_(2).csv",
               "Revenue_Outturn__RO2__data_2014-15_by_LA_-_02-Feb-2016__RO2_LA_Data_2014-15_(3).csv"),
    }
    for fy in sorted(xls_years):
        f1, f2, f3 = (os.path.join(ro2_dir, f) for f in xls_years[fy])
        res = parse_ro2_xls(
            {"exp": (f1, 2), "inc": (f2, 2), "nce": (f3, 0)}, f"FYE{fy}")
        ident = {}
        for k in ("l11", "l31", "l32", "l33"):
            for ec in res["nce"]:
                if ec in res["exp"] and ec in res["inc"]:
                    diff = res["nce"][ec][k] - (res["exp"][ec][k] - res["inc"][ec][k])
                    if not np.isnan(diff):
                        ident.setdefault(k, []).append(abs(diff))
        nce = res["nce"]
        ro2_rev[fy] = {ec: nce[ec]["l31"] + nce[ec]["l32"] + nce[ec]["l33"]
                       for ec in nce}
        ro2_wide[fy] = {ec: nce[ec]["l11"] for ec in nce}
        ro2_br[fy] = {ec: nce[ec]["l33"] for ec in nce}
        maxdiff = max((max(v) for v in ident.values()), default=np.nan)
        p(f"  FYE{fy}: {len(nce)} 当局; England NCE(31+32+33) = "
          f"{np.nansum(list(ro2_rev[fy].values()))/1e6:.3f} £bn; "
          f"恒等式 |NCE-(TE-TI)| 最大偏差 = {maxdiff:.1f} £k")

    # ---- 1b. xlsx 时代 2015-16 / 2016-17 ----
    p("\n[RO2-xlsx] 2015-16 / 2016-17（每线 7 列，第 7 列 = NCE）")
    for fy, fname in {
        2016: "RO2_2015-16_data_by_LA_-_Revision__RO2_LA_Data_2015-16.csv",
        2017: "RO2_2016-17_data_by_LA__RO2_LA_Data_2016-17.csv",
    }.items():
        with open(os.path.join(ro2_dir, fname), encoding="utf-8-sig", errors="replace") as fh:
            rows = list(csv.reader(fh))
        i_line, line_row = find_row(rows, lambda r: any(
            str(c).strip() == "31" for c in r[5:]))
        i_hdr, _ = find_row(rows, lambda r: str(r[0]).strip() == "E-code")
        line_cols = {}
        for j in range(5, len(line_row)):
            s = str(line_row[j]).strip()
            if s.isdigit() and int(s) in (11, 31, 32, 33) and int(s) not in line_cols:
                line_cols[int(s)] = j
        d = {}
        for r in rows[i_hdr + 1:]:
            if not r or not ECODE_RE.match(str(r[0]).strip()):
                continue
            ec = str(r[0]).strip()
            ons = str(r[1]).strip() if len(r) > 1 else ""
            if ONS_RE.match(ons):
                ecode2ons[ec] = ons
            d[ec] = {k: num(r[line_cols[k] + 6]) for k in line_cols}
        ro2_rev[fy] = {ec: d[ec][31] + d[ec][32] + d[ec][33] for ec in d}
        ro2_wide[fy] = {ec: d[ec][11] for ec in d}
        ro2_br[fy] = {ec: d[ec][33] for ec in d}
        p(f"  FYE{fy}: {len(d)} 当局; England NCE(31+32+33) = "
          f"{np.nansum(list(ro2_rev[fy].values()))/1e6:.3f} £bn; E->ONS 映射 {len(ecode2ons)} 条")

    # E-code -> ONS 重映射（xls/xlsx 时代 RO2 只有 E-code）
    p("\n[RO2] E-code -> ONS 重映射（用 2015-16/16-17 文件的 E+ONS 对照表）")
    unmapped = sorted({ec for fy in range(2010, 2018)
                       for ec in set(ro2_rev[fy]) | set(ro2_wide[fy]) | set(ro2_br[fy])
                       if ec not in ecode2ons})
    for fy in range(2010, 2018):
        for dct in (ro2_rev, ro2_wide, ro2_br):
            dct[fy] = {ecode2ons[ec]: v for ec, v in dct[fy].items() if ec in ecode2ons}
    p(f"  未映射 E-code 数: {len(unmapped)} {unmapped[:12]}")
    for fy in (2010, 2015, 2017):
        p(f"  FYE{fy} (重映射后): {len(ro2_rev[fy])} 当局, England NCE(31+32+33) = "
          f"{np.nansum(list(ro2_rev[fy].values()))/1e6:.3f} £bn")

    # ---- 1c. 2017/18-2025/26：RO 多年时间序列 ----
    p("\n[RO2-multi] 2017/18-2025/26（Revenue_Outturn_time_series_data_v4.csv）")
    mcols = ["year_ending", "ONS_code", "LA_name", "status",
             "RO2_transpln_hghwys_mnt_net_cur_exp",
             "RO2_transrdsmnt_prn_rds_net_cur_exp",
             "RO2_transrdsmnt_oth_rds_net_cur_exp",
             "RO2_transrdsmnt_brd_net_cur_exp"]
    multi = pd.read_csv(os.path.join(FUND, "ro_multiyear",
                                     "Revenue_Outturn_time_series_data_v4.csv"),
                        usecols=mcols, low_memory=False)
    multi = multi[multi["status"] == "submitted"].copy()
    multi = multi[multi["ONS_code"].astype(str).str.match(ONS_RE)]
    multi = multi[~multi["ONS_code"].isin(EXCL_ONS)].copy()
    for c in mcols[4:]:
        multi[c] = pd.to_numeric(multi[c], errors="coerce")
    multi["fy"] = (multi["year_ending"] // 100).astype(int)
    total_rows = pd.read_csv(os.path.join(FUND, "ro_multiyear",
                                          "Revenue_Outturn_time_series_data_v4.csv"),
                             usecols=mcols, low_memory=False)
    total_rows = total_rows[(total_rows["status"] == "total")
                            & (total_rows["ONS_code"] == "E92000001")].copy()
    total_rows["fy"] = (total_rows["year_ending"] // 100).astype(int)
    for fy in sorted(multi["fy"].unique()):
        sub = multi[multi["fy"] == fy]
        d = dict(zip(sub["ONS_code"],
                     sub["RO2_transrdsmnt_prn_rds_net_cur_exp"]
                     + sub["RO2_transrdsmnt_oth_rds_net_cur_exp"]
                     + sub["RO2_transrdsmnt_brd_net_cur_exp"]))
        ro2_rev[fy] = {k: v for k, v in d.items() if not np.isnan(v)}
        ro2_wide[fy] = dict(zip(sub["ONS_code"], sub["RO2_transpln_hghwys_mnt_net_cur_exp"]))
        ro2_br[fy] = dict(zip(sub["ONS_code"], sub["RO2_transrdsmnt_brd_net_cur_exp"]))
        tr = total_rows[total_rows["fy"] == fy]
        mine = np.nansum(list(ro2_rev[fy].values()))
        if len(tr) and not pd.isna(tr.iloc[0]["RO2_transrdsmnt_prn_rds_net_cur_exp"]):
            off = (tr.iloc[0]["RO2_transrdsmnt_prn_rds_net_cur_exp"]
                   + tr.iloc[0]["RO2_transrdsmnt_oth_rds_net_cur_exp"]
                   + tr.iloc[0]["RO2_transrdsmnt_brd_net_cur_exp"])
            p(f"  FYE{fy}: {len(ro2_rev[fy])} 当局; my sum = {mine/1e6:.3f} £bn; "
              f"official England row = {off/1e6:.3f} £bn; ratio = {mine/off:.4f} "
              f"（差=GLA/TfL，我方剔除、官方含）")
        else:
            p(f"  FYE{fy}: {len(ro2_rev[fy])} 当局; my sum = {mine/1e6:.3f} £bn")

    # ============ 2. COR 资本（£k） ============
    p("\n[COR] 2009/10-2024/25（2008/09 无独立道路表，跳过）")
    cor_dir = os.path.join(FUND, "cor")
    cor_sm = {}   # fy_end -> {ons: SM principal + other}
    cor_br = {}   # fy_end -> {ons: Bridges}

    # 2009/10-2011/12: Ecode,LA,Region,Class,New,SMpr,SMoth,Br,RoadS,StreetL,Total,GLA
    for fy, fname in {
        2010: "2009-10_1821122__09-10_expenditure_on_roads.csv",
        2011: "2010-11_2016380__10-11_expenditure_on_roads.csv",
        2012: "2011-12_Capital_Expenditure_on_Roads__Street_Lighting_and_Flood_Safety_by_local_authorities_2011-12__11-12_expenditure_on_roads.csv",
    }.items():
        d_sm, d_br = cor_parse(os.path.join(cor_dir, fname),
                               lambda r: any("Structural maintenance" in str(c) for c in r),
                               {"ec": 0, "ons": None}, (5, 6), 7, fy, ecode2ons)
        cor_sm[fy], cor_br[fy] = d_sm, d_br
        # 文件自带 England 行校验
        with open(os.path.join(cor_dir, fname), encoding="utf-8-sig",
                  errors="replace") as fh:
            rows = list(csv.reader(fh))
        i_hdr, _ = find_row(rows, lambda r: any("Structural maintenance" in str(c) for c in r))
        eng = next((r for r in rows[i_hdr + 1:] if "England" in str(r[1])), None)
        if eng is not None:
            eng_sm = num(eng[5]) + num(eng[6])
            p(f"  FYE{fy}: SM(p+o) England = {sum(d_sm.values())/1e6:.3f} £bn, "
              f"{len(d_sm)} 当局; 文件 England 行 = {eng_sm/1e6:.3f} £bn "
              f"(偏差 {abs(sum(d_sm.values())-eng_sm)/1e3:.0f} £k)")
        else:
            p(f"  FYE{fy}: SM(p+o) England = {sum(d_sm.values())/1e6:.3f} £bn, {len(d_sm)} 当局")

    # 2012/13-2014/15: 多行头（Ecode 行）；Ecode,LA,Class,New,SMpr,SMoth,Br,...
    for fy, fname in {
        2013: "2012-13_LA_drop-down_capital_expenditure_on_roads__street_lighting_2012-13__Data.csv",
        2014: "2013-14_LA_drop-down_capital_expenditure_on_roads__street_lighting_2013-14__LA_data.csv",
        2015: "2014-15_LA_drop-down_capital_expenditure_on_roads__street_lighting_2014-15__roads_street_lighting_data.csv",
    }.items():
        d_sm, d_br = cor_parse(os.path.join(cor_dir, fname),
                               lambda r: str(r[0]).strip() == "Ecode",
                               {"ec": 0, "ons": None}, (4, 5), 6, fy, ecode2ons)
        cor_sm[fy], cor_br[fy] = d_sm, d_br
        p(f"  FYE{fy}: SM(p+o) England = {sum(d_sm.values())/1e6:.3f} £bn, {len(d_sm)} 当局")

    # 2015/16: ONS,Ecode,LA,Class,New,SMpr,SMoth,Br,...
    d_sm, d_br = cor_parse(
        os.path.join(cor_dir, "2015-16_LA_drop-down_capital_expenditure_on_roads__street_lighting_2015-16__Roads_street_lighting_data.csv"),
        lambda r: str(r[0]).strip() == "ONS Code",
        {"ec": 1, "ons": 0}, (5, 6), 7, 2016, ecode2ons)
    cor_sm[2016], cor_br[2016] = d_sm, d_br
    p(f"  FYE2016: SM(p+o) England = {sum(d_sm.values())/1e6:.3f} £bn, {len(d_sm)} 当局")

    # 2016/17: Ecode,ONS,LA,Class,New,SMpr,SMoth,Br,...
    d_sm, d_br = cor_parse(
        os.path.join(cor_dir, "2016-17_CORSUPP_Gross_expenditure_Roads_Lighting___Safety__Roads_Lighting_&_Safety.csv"),
        lambda r: str(r[0]).strip() == "Ecode",
        {"ec": 0, "ons": 1}, (5, 6), 7, 2017, ecode2ons)
    cor_sm[2017], cor_br[2017] = d_sm, d_br
    p(f"  FYE2017: SM(p+o) England = {sum(d_sm.values())/1e6:.3f} £bn, {len(d_sm)} 当局")

    # 2017/18-2024/25: COR_A2 roads_sup（LGF,ONS,LA,Class,Subclass,New,SMpr,SMoth,Br,...）
    a2_files = {
        2018: "2017-18_201803_COR_A2_REVISED__Roads_sup.csv",
        2019: "2018-19_COR_2018-19_outputs_COR_A2__Roads_sup.csv",
        2020: "2019-20_COR_2019-20_outputs_COR_A2__roads_sup.csv",
        2021: "2020-21_2_COR_2020-21_outputs_COR_A2__roads_sup.csv",
        2022: "2021-22_COR_2021-22_outputs_COR_A2__roads_sup.csv",
        2023: "2022-23_COR_A2__roads_sup.csv",
        2024: "2023-24_COR_A2__roads_sup.csv",
        2025: "2024-25_COR_A2__roads_sup.csv",
    }
    for fy, fname in sorted(a2_files.items()):
        with open(os.path.join(cor_dir, fname), encoding="utf-8-sig", errors="replace") as fh:
            rows = list(csv.reader(fh))
        i_hdr, _ = find_row(rows, lambda r: str(r[0]).strip() in ("LGF Code", "la_lgf_code"))
        hdr = rows[i_hdr]  # 列名随年份漂移（2024-25 多一列 Certification），按名定位
        def a2_col(pats):
            for j, c in enumerate(hdr):
                cl = str(c).lower()
                if any(pat in cl for pat in pats):
                    return j
            return None
        c_prn = a2_col(("mntprn", "maintenance (pr"))
        c_oth = a2_col(("mntoth", "maintenance (ot"))
        c_brd = a2_col(("transrdsbrd", "bridges"))
        if c_prn is None or c_oth is None or c_brd is None:
            raise ValueError(f"FYE{fy}: COR A2 SM/bridge columns not found in {fname}")
        d_sm, d_br = {}, {}
        for r in rows[i_hdr + 1:]:
            ons = str(r[1]).strip() if len(r) > 1 else ""
            if not ONS_RE.match(ons) or ons in EXCL_ONS:
                continue
            v = num(r[c_prn]) + num(r[c_oth])
            d_sm[ons] = d_sm.get(ons, 0.0) + (v if not np.isnan(v) else 0.0)
            vb = num(r[c_brd])
            d_br[ons] = d_br.get(ons, 0.0) + (vb if not np.isnan(vb) else 0.0)
        cor_sm[fy], cor_br[fy] = d_sm, d_br
        p(f"  FYE{fy}: SM(p+o) England = {sum(d_sm.values())/1e6:.3f} £bn, {len(d_sm)} 当局 (cols {c_prn}/{c_oth}/{c_brd})")

    # ============ 3. RDL 路长（英里） ============
    p("\n[RDL] 路长 2009-2023 + 2025（2024 插值；口径 = principal A + B + C/U）")
    rdl_dir = os.path.join(FUND, "rdl")
    length = {}
    pre = os.path.join(rdl_dir, "pre-2021-tables_extracted", "Pre-2021 tables", "rdl0102.ods")
    pre_sheets = parse_ods(pre)
    for yr in range(2009, 2021):
        sheet = f"RDL0102a_({yr})"
        if sheet in pre_sheets:
            length[yr] = rdl_extract(pre_sheets[sheet])
    for yr in (2021, 2022, 2023):
        path = os.path.join(rdl_dir, f"{yr}_extracted", str(yr), "RDL0102.ods")
        length[yr] = rdl_extract(parse_ods(path)["RDL0102a"])
    with open(os.path.join(rdl_dir, "rdl0102__RDL0102a.csv"), encoding="utf-8-sig",
              errors="replace") as fh:
        length[2025] = rdl_extract(list(csv.reader(fh)))
    both = set(length[2023]) & set(length[2025])
    length[2024] = {k: (length[2023][k] + length[2025][k]) / 2 for k in both}
    eng = {yr: sum(v for k, v in length[yr].items()) for yr in sorted(length)}
    p("  England LA 路长（千英里）：" + ", ".join(
        f"{yr}={eng[yr]/1e3:.0f}" for yr in (2010, 2015, 2020, 2023, 2024, 2025)))
    p(f"  >> 单位成本锚定校验：£400bn / ({eng[2025]/1e3:.0f}k 英里 x 2 车道) = "
      f"£{4e11/(eng[2025]*LANES)/1e6:.2f}M/车道英里")

    # ============ 4. beta 面板 ============
    p("\n[BETA] beta = (NCE 31+32+33 + COR SM p+o) / (英里 x 2 x UC)；UC 基准 £1.0M/车道英里")
    beta_rows = []
    for fy in range(2010, 2027):  # FYE 2010..2026
        yr_len = min(fy - 1, 2025)
        cap = cor_sm.get(fy, {})
        br = cor_br.get(fy, {})
        rev = ro2_rev.get(fy, {})
        miles = length.get(yr_len, {})
        for ons in set(rev) | set(cap):
            m = miles.get(ons, np.nan)
            if np.isnan(m) or m <= 0:
                continue
            n_rev = rev.get(ons, np.nan)
            n_cap = cap.get(ons, np.nan)
            beta_rows.append({
                "ONS": ons, "FYE": fy, "miles": m,
                "rev313233_k": n_rev,
                "rev11_k": ro2_wide.get(fy, {}).get(ons, np.nan),
                "rev33_k": ro2_br.get(fy, {}).get(ons, np.nan),
                "cap_sm_k": n_cap,
                "cap_br_k": br.get(ons, np.nan),
            })
    bdf = pd.DataFrame(beta_rows)
    bdf["rv_GBP"] = bdf["miles"] * LANES * UC_REPL
    bdf["beta"] = (bdf["rev313233_k"] + bdf["cap_sm_k"]) * 1e3 / bdf["rv_GBP"]
    bdf["beta_wide"] = (bdf["rev313233_k"] + bdf["rev11_k"]
                        + bdf["cap_sm_k"] + bdf["cap_br_k"]) * 1e3 / bdf["rv_GBP"]
    bdf["beta_cap"] = bdf["cap_sm_k"] * 1e3 / bdf["rv_GBP"]
    bdf["beta_rev"] = bdf["rev313233_k"] * 1e3 / bdf["rv_GBP"]
    p(f"  panel: {len(bdf)} 行, {bdf['ONS'].nunique()} 当局, FYE {bdf['FYE'].min()}-{bdf['FYE'].max()}")

    # ============ 5. 校验：England 总量 vs RDC0310 ============
    p("\n[VALIDATE] England 总量：我方组合 vs RDC0310（官方汇编，GDP 平减）")
    rdc_rows = [r for r in csv.reader(open(os.path.join(FUND, "docs", "rdc0310__RDC0310.csv"),
                                           encoding="utf-8-sig", errors="replace"))]
    rdc = {}
    for r in rdc_rows:
        c0 = str(r[0]).strip()
        c1 = str(r[1]).strip() if len(r) > 1 else ""
        if not c0 or not c1:
            continue
        m = re.match(r"(\d{4})", c1)
        if not m or len(r) < 6:
            continue
        yr = int(m.group(1))
        if 2010 <= yr <= 2025:
            rdc.setdefault(yr, {})[c0] = {
                "structural": num(r[2]) * 1e6, "routine": num(r[3]) * 1e6}
    classes = sorted({c for d in rdc.values() for c in d})
    p("  RDC0310 road classes: " + " | ".join(classes))
    p("  FYE | mine (rev313233+capSM+capBr) £bn | RDC0310 'Local authority roads' "
      "structural £bn (deflated)")
    for fy in range(2010, 2026):
        mine = (np.nansum(list(ro2_rev.get(fy, {}).values()))
                + np.nansum(list(cor_sm.get(fy, {}).values()))
                + np.nansum(list(cor_br.get(fy, {}).values()))) * 1e3
        off = np.nan
        if fy in rdc and "Local authority roads" in rdc[fy]:
            off = rdc[fy]["Local authority roads"]["structural"]
        if np.isnan(off):
            p(f"   {fy} | {mine/1e9:7.3f} |  -")
        else:
            p(f"   {fy} | {mine/1e9:7.3f} | {off/1e9:7.3f}")

    # ============ 6. 分布与趋势 ============
    p("\n[DIST] beta 分布与时间趋势")
    ann = bdf.groupby("FYE")["beta"].agg(["mean", "median", "count"])
    wmean = {}
    for fy, g in bdf.groupby("FYE"):
        m = ~np.isnan(g["beta"].values) & ~np.isnan(g["miles"].values)
        if m.sum():
            wmean[fy] = np.average(g["beta"].values[m], weights=g["miles"].values[m])
    ann["wmean"] = pd.Series(wmean)
    p("  FYE | unweighted mean beta (%) | length-weighted (%) | n")
    for fy, r in ann.iterrows():
        p(f"   {fy} | {r['mean']*100:7.3f} | {r['wmean']*100:7.3f} | {int(r['count'])}")
    gini_rows = []
    for fy, g in bdf.groupby("FYE"):
        x = np.sort(g["beta"].values)
        x = x[~np.isnan(x)]
        if len(x) < 2:
            continue
        gini_rows.append((fy, (2 * np.sum(np.arange(1, len(x) + 1) * x)
                              / (len(x) * np.sum(x))) - (len(x) + 1) / len(x)))
    gs = np.array([g[1] for g in gini_rows])
    k, b = np.polyfit(np.arange(len(gs), dtype=float), gs, 1)
    p(f"  跨当局 beta Gini: {gini_rows[0][1]:.3f} ({gini_rows[0][0]}) -> "
      f"{gini_rows[-1][1]:.3f} ({gini_rows[-1][0]}), 趋势 {k*1000:+.2f}e-3/yr "
      f"（比例量纲，Gini 不受单位成本影响）")

    las = bdf.groupby("ONS").agg(
        beta_mean=("beta", "mean"),
        beta_wide_mean=("beta_wide", "mean"),
        beta_cap_mean=("beta_cap", "mean"),
        beta_rev_mean=("beta_rev", "mean"),
        miles2023=("miles", "mean"),
        n_years=("FYE", "count"),
    ).reset_index()

    # 条件面板（%red A 路）
    cond = pd.read_csv(os.path.join(PROC, "uk_ruc_v2_panel.csv"))
    condw = cond.pivot_table(index="ONS Area Code", columns="FYE",
                             values="pct_red_A", aggfunc="first")
    condw.columns = [int(c.split()[-1]) for c in condw.columns]
    las["pct_red_2008"] = las["ONS"].map(condw[2008])
    las["pct_red_2009"] = las["ONS"].map(condw[2009])
    las["pct_red_2026"] = las["ONS"].map(condw[2026])
    las["d_09_26"] = las["pct_red_2026"] - las["pct_red_2009"]
    las["d_08_26"] = las["pct_red_2026"] - las["pct_red_2008"]
    p(f"  条件面板 FYE2009->2026 双端点齐备: {las['d_09_26'].notna().sum()} 当局")

    # IMD（同 uk_panel_v1.py 口径）
    imd = pd.read_csv(glob.glob(os.path.join(UK, "imd", "*.csv"))[0], low_memory=False)
    la_imd = imd.groupby("Local Authority District code (2019)").agg(
        inc_mean=("Income Score (rate)", "mean"),
        imd_mean=("Index of Multiple Deprivation (IMD) Score", "mean")).reset_index()
    las = las.merge(la_imd, left_on="ONS", right_on="Local Authority District code (2019)",
                    how="left")
    p(f"  [IMD] 匹配 {las['inc_mean'].notna().sum()}/{len(las)} 当局（2019 口径，2023 重组区缺）")

    q = las.dropna(subset=["beta_mean", "inc_mean"])
    rho, pv = spearmanr(q["beta_mean"], q["inc_mean"])
    p(f"  [beta x income] Spearman(beta_mean, 收入剥夺得分) rho={rho:+.3f} p={pv:.3f} n={len(q)}")
    q["inc_decile"] = pd.qcut(q["inc_mean"], 10, labels=False, duplicates="drop") + 1
    dd = q.groupby("inc_decile")["beta_mean"].agg(n="size", mean=lambda s: s.mean() * 100)
    p("  [beta x income] 十分位表（1=最不穷；mean beta %）:")
    p(dd.round(3).to_string())
    q2 = las.dropna(subset=["beta_mean", "pct_red_2009"])
    rho2, pv2 = spearmanr(q2["beta_mean"], q2["pct_red_2009"])
    p(f"  [beta x initial condition] Spearman(beta_mean, %red FYE2009) rho={rho2:+.3f} "
      f"p={pv2:.3f} n={len(q2)}")

    # ============ 7. 投资决定动态（核心） ============
    p("\n[DYNAMICS] 核心检验：投资是否预测动态改善")
    d = las.dropna(subset=["d_09_26", "pct_red_2009", "beta_mean"]).copy()
    p(f"  长差分样本：n={len(d)}（Δ%red FYE2009->2026, A 路; mean beta FYE2010-2025）")

    def ols(y, X, w=None, name=""):
        X = sm.add_constant(X)
        if w is None:
            m = sm.OLS(y, X).fit(cov_type="HC1")
        else:
            m = sm.WLS(y, X, weights=w).fit(cov_type="HC1")
        coefs = [f"{v}={m.params[v]:+.4g}(p={m.pvalues[v]:.3g})" for v in m.params.index]
        p(f"   {name}: n={int(m.nobs)} R2={m.rsquared:.3f}; " + ", ".join(coefs))
        return m

    p("  -- 长差分模型（A 路 Δ%red FYE2009->2026；beta=mean FYE2010-2025）--")
    ols(d["d_09_26"], d[["beta_mean"]], name="M1: d ~ beta")
    ols(d["d_09_26"], d[["pct_red_2009"]], name="M2: d ~ %red0 (beta 收敛复现)")
    m3 = ols(d["d_09_26"], d[["beta_mean", "pct_red_2009"]],
             name="M3: d ~ beta + %red0  <== 核心")
    ols(d["d_09_26"], d[["beta_mean", "pct_red_2009"]], w=d["miles2023"],
        name="M3w: 路长加权")
    d3 = d.copy()
    d3["pct0_3"] = (las.set_index("ONS")["pct_red_2008"].reindex(d3["ONS"]).values
                    + las.set_index("ONS")["pct_red_2009"].reindex(d3["ONS"]).values
                    + d3["ONS"].map(condw[2010]).values) / 3
    d3["pct1_3"] = (d3["ONS"].map(condw[2024]).values + d3["ONS"].map(condw[2025]).values
                    + d3["ONS"].map(condw[2026]).values) / 3
    d3["d3"] = d3["pct1_3"] - d3["pct0_3"]
    d3 = d3.dropna(subset=["d3", "pct0_3"])
    ols(d3["d3"], d3[["beta_mean", "pct0_3"]], name="M4: 三年端点均值")
    d4 = d[d["ONS"] != "E10000007"]
    ols(d4["d_09_26"], d4[["beta_mean", "pct_red_2009"]], name="M5: 剔除 Derbyshire")

    p("  -- beta 解释收敛残差（谁收敛谁不收敛）--")
    resid = m3.resid
    d["converge_resid"] = resid
    r_r, p_r = spearmanr(d["converge_resid"], d["beta_mean"])
    rp_r, pp_r = pearsonr(d["converge_resid"], d["beta_mean"])
    p(f"   Spearman(残差, beta) = {r_r:+.3f} p={p_r:.3g}; Pearson = {rp_r:+.3f} p={pp_r:.3g}")
    ols(d["converge_resid"], d[["beta_mean"]], name="残差 ~ beta")
    iqr = d["beta_mean"].quantile(0.75) - d["beta_mean"].quantile(0.25)
    b_eff = m3.params["beta_mean"]
    p(f"   效应量：beta +1 个百分点 -> Δ%red {b_eff*0.01:+.3f} pp；+1 IQR({iqr*100:.2f} pp) "
      f"-> {b_eff*iqr:+.3f} pp")
    p(f"   均值：mean beta = {d['beta_mean'].mean()*100:.3f}%/yr "
      f"(UC={UC_REPL/1e6:.0f}M/车道英里)；UC={UC_RESURF/1e6:.1f}M 时 "
      f"= {d['beta_mean'].mean()*UC_REPL/UC_RESURF*100:.3f}%/yr")
    p(f"   Paper-16 模型阈值对照（0.98-2.44%/yr）：UC=£1.0M 口径 UK mean beta "
      f"{d['beta_mean'].mean()*100:.2f}% 低于阈值；UC=£0.2M 口径 "
      f"{d['beta_mean'].mean()*UC_REPL/UC_RESURF*100:.2f}% 高于阈值——"
      f"阈值对照对单位成本假设敏感，如实标注")
    p("  -- beta 三分位 x 收敛（组内斜率）--")
    d["b_terc"] = pd.qcut(d["beta_mean"], 3, labels=["low", "mid", "high"])
    for t in ["low", "mid", "high"]:
        s = d[d["b_terc"] == t]
        if len(s) < 10:
            continue
        m = sm.OLS(s["d_09_26"], sm.add_constant(s[["pct_red_2009"]])).fit(cov_type="HC1")
        p(f"   beta {t:>4}: n={len(s)}, mean beta={s['beta_mean'].mean()*100:.2f}%, "
          f"mean Δ%red={s['d_09_26'].mean():+.2f} pp, 组内收敛斜率 "
          f"{m.params['pct_red_2009']:+.3f} (p={m.pvalues['pct_red_2009']:.3g})")

    p("  -- 面板 AR(1)：%red_t ~ %red_{t-1} + beta_{t-1} + 年 FE --")
    long = condw.stack().reset_index()
    long.columns = ["ONS", "FYE", "pct_red"]
    long = long.merge(bdf[["ONS", "FYE", "beta"]], on=["ONS", "FYE"], how="left")
    long = long.sort_values(["ONS", "FYE"])
    long["lag_red"] = long.groupby("ONS")["pct_red"].shift(1)
    long["lag_beta"] = long.groupby("ONS")["beta"].shift(1)
    pa = long.dropna(subset=["lag_red", "lag_beta", "pct_red"]).copy()
    yr_dum = pd.get_dummies(pa["FYE"], drop_first=True, dtype=float)
    Xp = pd.DataFrame(np.column_stack([pa["lag_red"], pa["lag_beta"], yr_dum.values]),
                      index=pa.index,
                      columns=["lag_red", "lag_beta"] + list(yr_dum.columns))
    mp = sm.OLS(pa["pct_red"], sm.add_constant(Xp)).fit(
        cov_type="cluster", cov_kwds={"groups": pa["ONS"]})
    p(f"   AR(1): lag_red={mp.params['lag_red']:+.3f} (p={mp.pvalues['lag_red']:.3g}), "
      f"lag_beta={mp.params['lag_beta']:+.3f} (p={mp.pvalues['lag_beta']:.3g}), "
      f"n={int(mp.nobs)}, R2={mp.rsquared:.3f}")
    p(f"   效应量：lag_beta +1 个百分点 -> 次年 %red {mp.params['lag_beta']*0.01:+.3f} pp")

    p("  -- 面板水平：%red_t ~ cum_beta_{t-1} + t x %red0 + LA FE + 年 FE --")
    long["cum_beta"] = long.groupby("ONS")["beta"].transform(
        lambda s: s.shift(1).cumsum())
    long["t"] = long["FYE"] - 2008
    long["pct0"] = long.groupby("ONS")["pct_red"].transform(
        lambda s: s.iloc[0] if len(s) else np.nan)
    pc = long.dropna(subset=["cum_beta", "pct_red", "pct0"]).copy()
    la_dum = pd.get_dummies(pc["ONS"], drop_first=True, dtype=float)
    yr_dum2 = pd.get_dummies(pc["FYE"], drop_first=True, dtype=float)
    Xc = pd.DataFrame(np.column_stack([pc["cum_beta"], pc["t"] * pc["pct0"],
                                       la_dum.values, yr_dum2.values]),
                      index=pc.index,
                      columns=["cum_beta", "t_x_pct0"]
                      + list(la_dum.columns) + list(yr_dum2.columns))
    mc = sm.OLS(pc["pct_red"], sm.add_constant(Xc)).fit(
        cov_type="cluster", cov_kwds={"groups": pc["ONS"]})
    p(f"   level: cum_beta={mc.params['cum_beta']:+.4g} (p={mc.pvalues['cum_beta']:.3g}), "
      f"t_x_pct0={mc.params['t_x_pct0']:+.3f} (p={mc.pvalues['t_x_pct0']:.3g}), "
      f"n={int(mc.nobs)}, R2={mc.rsquared:.3f}")
    Xc2 = pd.DataFrame(np.column_stack([pc["cum_beta"], la_dum.values, yr_dum2.values]),
                       index=pc.index,
                       columns=["cum_beta"] + list(la_dum.columns) + list(yr_dum2.columns))
    mc2 = sm.OLS(pc["pct_red"], sm.add_constant(Xc2)).fit(
        cov_type="cluster", cov_kwds={"groups": pc["ONS"]})
    p(f"   level(无 t x %red0 项): cum_beta={mc2.params['cum_beta']:+.4g} "
      f"(p={mc2.pvalues['cum_beta']:.3g}), n={int(mc2.nobs)}")

    # ============ 8. 敏感性 ============
    p("\n[SENS] 敏感性（均控制 %red FYE2009；变体均值统一 FYE2010-2025 窗口）")
    b25 = bdf[bdf["FYE"] <= 2025].groupby("ONS").agg(
        beta_mean=("beta", "mean"), beta_wide_mean=("beta_wide", "mean"),
        beta_cap_mean=("beta_cap", "mean"), beta_rev_mean=("beta_rev", "mean")).reset_index()
    sens = las.dropna(subset=["d_09_26", "pct_red_2009"]).drop(
        columns=["beta_mean", "beta_wide_mean", "beta_cap_mean", "beta_rev_mean"],
        errors="ignore").merge(b25, on="ONS", how="left")
    for v, lab in [("beta_wide_mean", "宽口径（+线11+桥）"),
                   ("beta_cap_mean", "仅资本"),
                   ("beta_rev_mean", "仅收入")]:
        s = sens.dropna(subset=[v])
        m = sm.OLS(s["d_09_26"], sm.add_constant(s[[v, "pct_red_2009"]])).fit(cov_type="HC1")
        p(f"   {lab}: beta 系数 {m.params[v]:+.4g} (p={m.pvalues[v]:.3g}), n={int(m.nobs)}")
    b_no24 = bdf[bdf["FYE"] <= 2024].groupby("ONS")["beta"].mean().reset_index()
    b_no24.columns = ["ONS", "beta_no24"]
    s24 = sens.merge(b_no24, on="ONS", how="left").dropna(subset=["beta_no24"])
    m24 = sm.OLS(s24["d_09_26"], sm.add_constant(s24[["beta_no24", "pct_red_2009"]])).fit(
        cov_type="HC1")
    p(f"   2024 插值敏感性（beta 窗口 FYE2010-2024，不含插值年）: "
      f"系数 {m24.params['beta_no24']:+.4g} (p={m24.pvalues['beta_no24']:.3g}), "
      f"n={int(m24.nobs)}")
    p(f"   单位成本敏感性：单一 UC 为纯比例因子，跨局比较与回归系数不变；"
      f"仅均值/阈值对照随 UC 缩放（£1.0M -> £0.2M 即 x5）")

    # A 路网络 beta（principal）：分子 = 线31 NCE + COR SM principal，分母 = A 路英里
    p("   principal-network beta（线31+COR SM principal / principal A 英里，"
      "FYE2018-2025 均值）:")
    multi31 = pd.read_csv(os.path.join(FUND, "ro_multiyear",
                                       "Revenue_Outturn_time_series_data_v4.csv"),
                          usecols=["year_ending", "ONS_code", "status",
                                   "RO2_transrdsmnt_prn_rds_net_cur_exp"],
                          low_memory=False)
    multi31 = multi31[multi31["status"] == "submitted"]
    multi31["fy"] = (multi31["year_ending"] // 100).astype(int)
    p2023 = parse_ods(os.path.join(rdl_dir, "2023_extracted", "2023", "RDL0102.ods"))["RDL0102a"]
    ih = next(i for i, r in enumerate(p2023) if norm(r[0]) == "onsareacode")
    hdr = [norm(c) for c in p2023[ih]]
    miles_a = {}
    for r in p2023[ih + 1:]:
        if ONS_RE.match(str(r[0]).strip()):
            miles_a[str(r[0]).strip()] = num(r[hdr.index("principalruralaroads")]) \
                + num(r[hdr.index("principalurbanaroads")])
    cor_pr = {}
    for fy in (2018, 2019, 2020, 2021, 2022, 2023, 2024, 2025):
        with open(os.path.join(cor_dir, a2_files[fy]), encoding="utf-8-sig",
                  errors="replace") as fh:
            rows = list(csv.reader(fh))
        i_hdr, _ = find_row(rows, lambda r: str(r[0]).strip() in ("LGF Code", "la_lgf_code"))
        hdr = rows[i_hdr]  # SM principal 列位随年份漂移，按名定位（与主解析一致）
        c_prn = next(j for j, c in enumerate(hdr)
                     if "mntprn" in str(c).lower() or "maintenance (pr" in str(c).lower())
        for r in rows[i_hdr + 1:]:
            ons = str(r[1]).strip() if len(r) > 1 else ""
            if ONS_RE.match(ons) and ons not in EXCL_ONS:
                cor_pr.setdefault(ons, {})[fy] = num(r[c_prn])
    pbeta = []
    for fy in sorted(multi31["fy"].unique()):
        if fy < 2018 or fy > 2025:
            continue
        for _, row in multi31[multi31["fy"] == fy].iterrows():
            ons = row["ONS_code"]
            ma = miles_a.get(ons, np.nan)
            if np.isnan(ma) or ma <= 0:
                continue
            n = row["RO2_transrdsmnt_prn_rds_net_cur_exp"] + cor_pr.get(ons, {}).get(fy, 0.0)
            if np.isnan(n):
                continue
            pbeta.append({"ONS": ons, "FYE": fy,
                          "beta_pr": n * 1e3 / (ma * LANES * UC_REPL)})
    pb = pd.DataFrame(pbeta).groupby("ONS")["beta_pr"].mean().reset_index()
    ps = sens.merge(pb, on="ONS", how="inner").dropna(
        subset=["beta_pr", "pct_red_2009", "d_09_26"])
    mp2 = sm.OLS(ps["d_09_26"], sm.add_constant(ps[["beta_pr", "pct_red_2009"]])).fit(
        cov_type="HC1")
    p(f"   A 路网络 beta: 系数 {mp2.params['beta_pr']:+.4g} "
      f"(p={mp2.pvalues['beta_pr']:.3g}), n={int(mp2.nobs)}, "
      f"mean beta_pr={ps['beta_pr'].mean()*100:.3f}%/yr")

    # ============ 9. 输出 ============
    bdf.to_csv(os.path.join(PROC, "uk_beta_panel.csv"), index=False)
    las.to_csv(os.path.join(PROC, "uk_beta_la_summary.csv"), index=False)
    with open(os.path.join(PROC, "uk_beta_out.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(out))
    p(f"\n[DONE] 输出：uk_beta_out.txt、uk_beta_panel.csv、uk_beta_la_summary.csv")


if __name__ == "__main__":
    main()
