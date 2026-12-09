# -*- coding: utf-8 -*-
"""
hk_roads.py — Hong Kong footnote case: HyD resurfacing works vs 2021 Census income
Paper 18 (NC equity trap), M-series footnote case.

Inputs (data/raw/hk/, downloaded 2026-10-25, all direct connection, no proxy):
  works_completed.xlsx  Highways Dept "Road Resurfacing Works Completed in Past 3 Years"
                        https://www.hyd.gov.hk/en/our_services/road_resurfacing_works/works_completed.xlsx
                        (page: .../works_completed.html)
  LTPUG_21C.xlsx        2021 Population Census, Statistics by Large Tertiary Planning Unit Group
                        https://www.census2021.gov.hk/doc/LTPUG_21C.xlsx
                        (dataset: data.gov.hk hk-censtatd-census_geo-2021-population-census-by-ltpu)
  DC_21C.xlsx           2021 Population Census, Statistics by District Council District (18 districts)
                        https://www.census2021.gov.hk/doc/DC_21C.xlsx
                        (dataset: data.gov.hk hk-censtatd-census_geo-2021-population-census-by-dcd)

Outputs:
  data/processed/hk_works_by_district.csv
  data/processed/hk_precheck_out.txt
"""
import csv
import os
import re
import sys

import openpyxl

BASE = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))

RAW = os.path.join(BASE, "data", "raw", "hk")
PROC = os.path.join(BASE, "data", "processed")
os.makedirs(PROC, exist_ok=True)

OUT = []  # report lines


def log(s=""):
    OUT.append(s)


# ---------------------------------------------------------------- extraction
def extract_works():
    wb = openpyxl.load_workbook(os.path.join(RAW, "works_completed.xlsx"), data_only=True)
    ws = wb["Works Completed in Past 3 Yrs"]
    rows = list(ws.iter_rows(values_only=True))
    title = rows[0][0]
    hdr = [re.sub(r"\s+", " ", str(x)).strip() for x in rows[1][:7]]
    data = []
    for r in rows[2:]:
        if r[0] is None:
            continue
        if str(r[0]).strip().startswith("Notes"):
            continue  # footer legend row
        data.append(list(r[:7]) + [r[8]])  # English cols + Chinese location col (index 8)
    return title, hdr, data


def extract_ltpug():
    """Rows start at Excel row 6 (index 5); stop at footer 'Source:'."""
    wb = openpyxl.load_workbook(os.path.join(RAW, "LTPUG_21C.xlsx"), data_only=True)
    ws = wb["LTPUG"]
    rows = list(ws.iter_rows(values_only=True))
    out = []
    for r in rows[5:]:
        if r[0] is None or str(r[0]).strip() in ("Source:", "資料來源："):
            continue
        out.append((r[0], r[1], r[3], r[86], r[96], r[148], r[156]))
    return out


def extract_dcd():
    wb = openpyxl.load_workbook(os.path.join(RAW, "DC_21C.xlsx"), data_only=True)
    ws = wb["DCD"]
    rows = list(ws.iter_rows(values_only=True))
    out = []
    for r in rows[5:]:
        if r[1] is None:
            continue
        code = str(r[1]).strip()
        if not re.fullmatch(r"\d{2}", code):
            continue
        out.append((code, r[2], r[4], r[149], r[157]))  # dc, dc_eng, t_pop, ma_hh, ma_econhh
    return out


# --------------------------------------------------- street -> district map
# Ordered keyword rules (English). First match wins; keys matched case-insensitively
# as whole words where possible. Boundary/ambiguous assignments carry a flag.
DIST = [
    "Central and Western", "Wan Chai", "Eastern", "Southern",
    "Yau Tsim Mong", "Sham Shui Po", "Kowloon City", "Wong Tai Sin",
    "Kwun Tong", "Tsuen Wan", "Tuen Mun", "Yuen Long",
    "North", "Tai Po", "Sha Tin", "Sai Kung", "Kwai Tsing", "Islands",
]

RULES_EN = [
    # (keyword list, district, flag)
    # early boundary rules (checked before district groups)
    (["tuen mun road"], "Tuen Mun", "boundary: Tuen Mun/Tsuen Wan"),
    (["hing wah street"], "Sham Shui Po", ""),  # 興華街(西), Cheung Sha Wan (rows in this list are all SSP)
    (["harcourt", "chater", "murray road", "bonham", "mount austin", "tim wa avenue",
      "western fire services street"], "Central and Western", ""),
    (["eastern hospital", "expo drive", "hing fat street", "hung hing road", "wan chai",
      "causeway", "happy valley", "tai hang", "stubbs", "mount nicholson"], "Wan Chai", ""),
    (["a kung ngam", "braemar hill", "chai wan", "kut shing street", "shau kei wan",
      "siu sai wan", "quarry bay", "north point", "pak fuk road", "tin hau temple",
      "cloud view", "yee king", "island eastern corridor",
      "wing tai road"], "Eastern", ""),
    (["aberdeen", "ap lei chau", "pok fu lam", "wong chuk hang", "cyberport",
      "repulse bay", "stanley", "shouson", "tai tam", "island road", "shum wan",
      "nam fung", "cape d'aguilar", "beach road", "pui man street", "shek pai wan",
      "tin wan"], "Southern", ""),
    (["mong kok", "yau ma tei", "tsim sha tsui", "jordan", "canton road", "cherry street",
      "hoi fai", "hoi wang", "nga cheung", "salisbury", "west kowloon corridor",
      "austin road"], "Yau Tsim Mong", ""),
    (["sham shui po", "cheung sha wan", "lai chi kok", "shek kip mei", "sham mong road",
      "lung yuet road", "lai po road"], "Sham Shui Po", ""),
    (["hung hom", "to kwa wan", "ho man tin", "kai tak", "ma tau", "kowloon city",
      "cross-harbour tunnel", "cross harbour tunnel", "kam wing"], "Kowloon City", ""),
    (["wong tai sin", "tsz wan shan", "diamond hill", "choi hung", "lok fu",
      "fung tak", "wang tau hom", "ma chai hang", "fung shing street",
      "sheung fung street"], "Wong Tai Sin", ""),
    (["kwun tong", "lam tin", "yau tong", "kowloon bay", "ngau tau kok", "sau mau ping",
      "lei yue mun", "wai yip street", "lam hing street", "ko chiu road", "hong yip street",
      "shun lee tsuen", "shun on road", "cheung wing road", "kai shun", "kai shing street",
      "kai wah street", "skyline tower"], "Kwun Tong", ""),
    (["tsuen wan", "kwan mun hau", "siu wo road", "texaco road", "wai tsuen",
      "yeung uk", "tsuen nam road", "hoi hing road", "sham tseng", "ting kau",
      "chai wan kok", "tam kon shan", "tsing tsuen road"], "Tsuen Wan", ""),
    (["tuen mun", "siu hong", "lung kwu", "lung fu road", "wu chui", "nim wan",
      "pui to road", "yau oi road", "lam tei", "lingnan", "san hui", "tuen hi road",
      "tuen hing road", "tseng choi street", "tai lam chung", "wong chu road",
      "siu yip street", "tai yip street", "hong tak road", "shun long road",
      "lai hong street"], "Tuen Mun", ""),
    (["yuen long", "tin shui wai", "kam tin", "ping shan", "san tin", "shap pat heung",
      "ma tin road", "tai tong road", "tai kei leng", "ping ha road", "tsing long highway",
      "kong sham western", "tin ha road", "tai lee street", "tai hang street",
      "tai cheung street", "wang lok street", "wang lee street", "wang yip street",
      "fung cheung road", "shenzhen bay", "tai loong street"], "Yuen Long", ""),
    (["fanling", "sheung shui", "po shek wu", "sha tau kok", "ta kwu ling",
      "wu kau tang", "san wan road", "tsung tau ha", "yat ming road"], "North", ""),
    (["tai po", "fung shue wo"], "Tai Po", ""),
    (["sha tin", "ma on shan", "fo tan", "tai wai", "siu lek yuen", "shek mun",
      "che kung miu", "hung mui kok", "tai chung kiu", "mei tin road", "wo che",
      "wo shing", "chik chuen", "chik fai", "chik fu", "chik fuk", "dai cheong street",
      "dai fuk street", "dai kwai street", "wong chuk yeung", "tolo highway",
      "tsing sha highway", "chui tin street", "on ming street"], "Sha Tin", ""),
    (["sai kung", "tseung kwan o", "po lam", "hang hau", "clear water bay",
      "hiram's highway", "hiram's", "hong nin path", "hong tat path", "hong ting road",
      "wan po road", "tong chun street", "tong ming street", "tong tak street",
      "nga ying chau", "lee on road", "lohas", "sheung ning road", "wa po road"], "Sai Kung", ""),
    (["kwai chung", "kwai fong", "kwai foo", "kwai hing", "kwai hei", "kwai shing", "kwai yip",
      "kwai tai", "kwai tsing", "tsing yi", "cheung tsing", "lai king", "sai tso wan",
      "tsing king", "tsing luk", "wo yi hop", "ching hong road", "ching shing road",
      "ching cheung road", "liu to road", "kin hong street", "shek pai street",
      "tsing keung street", "chun wang street", "chung mei road", "sheung ko tan",
      "shing fuk street", "wo tong tsui"], "Kwai Tsing", ""),
    (["lantau", "chek lap kok", "tung chung", "penny's bay", "discovery bay", "mui wo",
      "cheung chau", "lamma", "peng chau", "hzmb", "tung hei road"], "Islands", ""),
    # boundary flags
    (["eastern harbour crossing"], "Eastern", "boundary: Kwun Tong/Eastern"),
    (["lung cheung road"], "Wong Tai Sin", "boundary: Wong Tai Sin/Sham Shui Po"),
    (["tate's cairn"], "Sha Tin", "boundary: Sha Tin/Wong Tai Sin"),
    (["waterloo road"], "Kowloon City", "boundary: Kowloon City/Yau Tsim Mong"),
    (["tung chau street"], "Sham Shui Po", "boundary: Sham Shui Po/Yau Tsim Mong"),
    (["west kowloon highway"], "Yau Tsim Mong", "boundary: Yau Tsim Mong/Sham Shui Po"),
    (["tuen mun chek lap kok tunnel"], "Tuen Mun", "boundary: Tuen Mun/Islands"),
    (["tuen mun road"], "Tuen Mun", "boundary: Tuen Mun/Tsuen Wan"),
    (["shing mun tunnel"], "Sha Tin", "boundary: Sha Tin/Tsuen Wan"),
    (["lion rock tunnel"], "Kowloon City", ""),
    (["castle peak road"], "Tuen Mun", "Castle Peak Road spans Tsuen Wan/Tuen Mun/Yuen Long"),
    (["shun hang road"], "Tuen Mun", "assigned by lamp-post prefix GC (Tuen Mun region), verify"),
]

# Chinese keyword fallback (checked only when English rules fail)
RULES_ZH = [
    (["中西", "中環", "上環", "西營盤", "堅尼地城", "山頂", "半山", "摩星嶺", "薄扶林道"], "Central and Western", ""),
    (["灣仔", "銅鑼灣", "大坑", "跑馬地", "渣甸山", "司徒拔"], "Wan Chai", ""),
    (["東區", "柴灣", "筲箕灣", "北角", "鰂魚涌", "西灣河", "小西灣", "寶馬山", "百福", "吉勝", "杏花"], "Eastern", ""),
    (["南區", "香港仔", "鴨脷洲", "薄扶林", "黃竹坑", "數碼港", "淺水灣", "赤柱", "石澳", "大潭", "壽臣", "深水灣"], "Southern", ""),
    (["油尖旺", "旺角", "油麻地", "尖沙咀", "佐敦", "大角咀", "柯士甸"], "Yau Tsim Mong", ""),
    (["深水埗", "長沙灣", "荔枝角", "石硤尾", "又一村", "通州街"], "Sham Shui Po", ""),
    (["九龍城", "紅磡", "土瓜灣", "何文田", "啟德", "馬頭圍"], "Kowloon City", ""),
    (["黃大仙", "慈雲山", "鑽石山", "彩虹", "樂富", "牛池灣", "新蒲崗"], "Wong Tai Sin", ""),
    (["觀塘", "藍田", "油塘", "牛頭角", "秀茂坪", "九龍灣", "順利", "順安", "高超道"], "Kwun Tong", ""),
    (["荃灣", "深井", "青龍頭", "汀九", "馬灣", "楊屋道", "曹公潭", "川龍"], "Tsuen Wan", ""),
    (["屯門", "青山灣", "龍鼓灘", "掃管笏", "小欖", "大欖", "順朗", "友愛", "藍地", "嶺南", "虎地", "良景"], "Tuen Mun", ""),
    (["元朗", "天水圍", "錦田", "屏山", "新田", "十八鄉", "大棠", "廈村", "洪水橋"], "Yuen Long", ""),
    (["北區", "粉嶺", "上水", "沙頭角", "打鼓嶺", "烏蛟騰", "松頭下", "聯和墟"], "North", ""),
    (["大埔", "太和", "富善", "鳳園", "豐樹窩"], "Tai Po", ""),
    (["沙田", "馬鞍山", "火炭", "大圍", "石門", "小瀝源", "顯徑", "美田"], "Sha Tin", ""),
    (["西貢", "將軍澳", "寶琳", "坑口", "清水灣", "康城", "調景嶺", "翠林"], "Sai Kung", ""),
    (["葵青", "葵涌", "青衣", "荔景", "石籬", "石蔭", "和宜合", "大隴", "青康"], "Kwai Tsing", ""),
    (["離島", "大嶼山", "東涌", "赤鱲角", "梅窩", "長洲", "南丫島", "坪洲", "愉景灣", "竹篙灣", "東喜道"], "Islands", ""),
]


def match_district(text_en, text_zh):
    en = (text_en or "").lower()
    zh = (text_zh or "")
    for kws, dist, flag in RULES_EN:
        for kw in kws:
            if re.search(r"(?<![a-z])" + re.escape(kw.lower()) + r"(?![a-z])", en):
                return dist, flag
    for kws, dist, flag in RULES_ZH:
        for kw in kws:
            if kw in zh:
                return dist, flag
    return None, ""


def to_num(x):
    try:
        return float(str(x).replace(",", ""))
    except (TypeError, ValueError):
        return None


# ------------------------------------------------------------------ analysis
def main():
    title, hdr, works = extract_works()
    ltpug = extract_ltpug()
    dcd = extract_dcd()

    with open(os.path.join(PROC, "hk_works_completed_en.csv"), "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(hdr)
        for r in works:
            w.writerow(r[:7])

    log("=" * 72)
    log("HK FOOTNOTE CASE — PRECHECK OUTPUT (generated by scripts/hk_roads.py)")
    log("=" * 72)

    # ---- 1. works list
    log("[1] HyD resurfacing works list")
    log(f"  source: https://www.hyd.gov.hk/en/our_services/road_resurfacing_works/works_completed.xlsx")
    log(f"  sheet title: {title}")
    log(f"  fields: {hdr}")
    log(f"  rows (works entries): {len(works)}")
    years = {}
    for r in works:
        v = str(r[5]).strip()
        m = re.search(r"(\d{4})", v)
        if m:
            years[m.group(1)] = years.get(m.group(1), 0) + 1
    log(f"  rows by completion year: {dict(sorted(years.items()))}")
    costs = [to_num(r[3]) for r in works]
    areas = [to_num(r[1]) for r in works]
    lens = [to_num(r[2]) for r in works]
    log(f"  total actual cost: {sum(c for c in costs if c):.2f} $M (HK$M) over {sum(1 for c in costs if c)} priced rows")
    log(f"  total area: {sum(a for a in areas if a):,.0f} m2 over {sum(1 for a in areas if a)} rows")
    log(f"  total length: {sum(l for l in lens if l):,.0f} m over {sum(1 for l in lens if l)} rows")

    # ---- 2. income data availability
    log("")
    log("[2] 2021 Census income data")
    log(f"  Large TPU Group (LTPUG) rows extracted: {len(ltpug)}")
    log(f"    source: https://www.census2021.gov.hk/doc/LTPUG_21C.xlsx")
    mhi = [to_num(x[5]) for x in ltpug]
    mhi = [m for m in mhi if m]
    log(f"    median monthly domestic household income: min {min(mhi):,.0f}, max {max(mhi):,.0f}, mean {sum(mhi)/len(mhi):,.0f} HK$")
    log(f"  District Council District (18 districts) rows: {len(dcd)}")
    log(f"    source: https://www.census2021.gov.hk/doc/DC_21C.xlsx")

    with open(os.path.join(PROC, "hk_ltpug_2021_income.csv"), "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["ltpug", "ltpug_eng", "total_population",
                    "median_income_main_employment_both", "median_income_main_employment_excl_FDH",
                    "median_monthly_household_income_HKD", "median_household_income_econ_active_HKD"])
        w.writerows(ltpug)
    with open(os.path.join(PROC, "hk_dcd_2021_income.csv"), "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["dc_code", "district_eng", "total_population",
                    "median_monthly_household_income_HKD", "median_household_income_econ_active_HKD"])
        w.writerows(dcd)

    # ---- 3. spatial mapping
    log("")
    log("[3] Works -> district mapping (keyword rules; see script)")
    ass = []
    for r in works:
        d, flag = match_district(r[0], r[7] if len(r) > 7 else "")
        ass.append((r, d, flag))
    n_ass = sum(1 for a in ass if a[1])
    n_flag = sum(1 for a in ass if a[2])
    n_un = sum(1 for a in ass if a[1] is None)
    log(f"  assigned: {n_ass}/{len(works)} ({n_ass/len(works)*100:.1f}%); boundary-flagged: {n_flag}; unmatched: {n_un}")
    log("  unmatched entries:")
    for r, d, flag in ass:
        if d is None:
            log(f"    - {str(r[0])[:70]}")

    # ---- 4. district aggregation + income comparison
    log("")
    log("[4] District-level comparison (n=18 districts)")
    dcd_map = {d[1]: d for d in dcd}  # key: district English name
    agg = {d: {"n": 0, "m2": 0.0, "cost": 0.0} for d in DIST}
    for r, d, flag in ass:
        if d is None:
            continue
        a = to_num(r[1]) or 0.0
        c = to_num(r[3]) or 0.0
        agg[d]["n"] += 1
        agg[d]["m2"] += a
        agg[d]["cost"] += c

    rows_out = []
    for d in DIST:
        pop = to_num(dcd_map[d][2]) if d in dcd_map else None
        mhhi = to_num(dcd_map[d][3]) if d in dcd_map else None
        n = agg[d]["n"]
        m2 = agg[d]["m2"]
        cost = agg[d]["cost"]
        rows_out.append((d, pop, mhhi, n, m2, cost))
        log(f"  {d:<18} pop {pop:>9,.0f} | medHHinc {mhhi:>7,.0f} | works {n:>3} | {m2:>10,.0f} m2 | {cost:>7.2f} $M")

    with open(os.path.join(PROC, "hk_works_by_district.csv"), "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["district", "population_2021", "median_monthly_household_income_HKD",
                    "n_works", "total_m2", "total_cost_HKD_M"])
        w.writerows(rows_out)

    try:
        from scipy import stats
        have_scipy = True
    except Exception:
        have_scipy = False

    def corr(a, b, label):
        if not have_scipy:
            log(f"  {label}: scipy unavailable")
            return
        rho, p = stats.spearmanr(a, b)
        log(f"  {label}: Spearman rho = {rho:+.3f} (p = {p:.3f}), n = {len(a)}")

    inc = [x[2] for x in rows_out if x[2] is not None]
    nw = [x[3] for x in rows_out if x[2] is not None]
    m2pc = [x[4] / x[1] for x in rows_out if x[2] is not None and x[1]]
    costpc = [x[5] / x[1] for x in rows_out if x[2] is not None and x[1]]
    log("")
    corr(inc, nw, "works count vs median household income")
    corr(inc, m2pc, "resurfaced m2 per capita vs median household income")
    corr(inc, costpc, "resurfacing cost per capita vs median household income")

    # concentration
    tot_m2 = sum(x[5] for x in rows_out)
    top = sorted(rows_out, key=lambda x: -x[5])[:3]
    log("")
    log(f"  concentration: top-3 districts hold {sum(x[5] for x in top)/tot_m2*100:.1f}% of all resurfaced m2 "
        f"({', '.join(f'{x[0]} {x[5]/tot_m2*100:.1f}%' for x in top)})")

    # LTPU-level income spread for reference
    log("")
    log("[5] Notes")
    log("  - Fine-grained small-TPU (211-214 units) income for 2021 is published via the CSDI")
    log("    interactive Area Profiles / API only (no static xlsx located); Large TPU Group (160 groups)")
    log("    and 18 District Council Districts are the static public tables used here.")
    log("  - Street->district mapping is keyword-based; boundary-flagged roads straddle districts.")
    log("  - Works list 'as at 30 June 2026', downloaded 2026-10-25.")

    with open(os.path.join(PROC, "hk_precheck_out.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(OUT) + "\n")
    print("\n".join(OUT))


if __name__ == "__main__":
    main()
