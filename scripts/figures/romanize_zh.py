# -*- coding: utf-8 -*-
"""Curated Chinese -> English romanization for figure text (Paper 18).

Convention (consistent with the SI tables): concatenated pinyin syllables
with the first letter capitalized, plus an English generic term:
    水杨红街 -> Shuiyanghong Street
    云西四路 -> Yunxisi Road
    密兴路  -> Mixing Road
District: 东城区 -> Dongcheng District. Cities: 北京 -> Beijing, 上海 -> Shanghai.
All 13 figures must contain zero CJK glyphs (asserted in fig_common.save_all).
"""
from pypinyin import lazy_pinyin

# Generic suffix -> English generic (longest first so 大街 matches before 街).
# Note: 环路 is NOT a suffix — 环 stays in the proper name (东四环 -> Dongsihuan).
GENERIC_SUFFIXES = [
    ("大街", "Avenue"),
    ("大道", "Avenue"),
    ("胡同", "Hutong"),
    ("街", "Street"),
    ("巷", "Lane"),
    ("路", "Road"),
]


def romanize_road(name):
    """水杨红街 -> Shuiyanghong Street (proper part pinyin-concatenated)."""
    for suffix, generic in GENERIC_SUFFIXES:
        if name.endswith(suffix):
            proper = name[: -len(suffix)]
            pinyin = "".join(lazy_pinyin(proper)).capitalize()
            return f"{pinyin} {generic}"
    return "".join(lazy_pinyin(name)).capitalize()


def romanize_district(name):
    """东城区 -> Dongcheng District."""
    assert name.endswith("区"), name
    return "".join(lazy_pinyin(name[:-1])).capitalize() + " District"


CITY_EN = {"北京": "Beijing", "上海": "Shanghai"}

# Top-15 strict road names of figM8 (kept in the figure's display order)
ROADS = {
    "水杨红街": "Shuiyanghong Street",
    "云西四路": "Yunxisi Road",
    "密兴路": "Mixing Road",
    "新南路": "Xinnan Road",
    "京密路": "Jingmi Road",
    "亮马河北路": "Liangmahebei Road",
    "云西三路": "Yunxisan Road",
    "云西一路": "Yunxiyi Road",
    "春明路": "Chunming Road",
    "统军庄街": "Tongjunzhuang Street",
    "通济路": "Tongji Road",
    "运河东大街": "Yunhedong Avenue",
    "东四环路": "Dongsihuan Road",
    "水泉街": "Shuiquan Street",
    "潞苑北大街": "Luyuanbeida Street",
    "杨泰路": "Yangtai Road",
    "顺潮街": "Shunchao Street",
}

# Known reading overrides (pypinyin's default reading can differ from the
# place-name reading: 朝 in 朝阳区 is chao, not zhao)
_DISTRICT_OVERRIDES = {"朝阳区": "Chaoyang District"}

DISTRICTS = {d: _DISTRICT_OVERRIDES.get(d, romanize_district(d)) for d in [
    "东城区", "西城区", "朝阳区", "海淀区", "丰台区", "石景山区", "通州区",
    "房山区", "昌平区", "大兴区", "门头沟区", "密云区", "怀柔区", "平谷区",
    "延庆区",
]}

if __name__ == "__main__":
    # canonical checks against the SI table
    assert ROADS["水杨红街"] == "Shuiyanghong Street", ROADS["水杨红街"]
    assert ROADS["云西四路"] == "Yunxisi Road", ROADS["云西四路"]
    assert ROADS["密兴路"] == "Mixing Road", ROADS["密兴路"]
    for k in sorted(ROADS):
        assert ROADS[k] == romanize_road(k), (k, ROADS[k], romanize_road(k))
    print("romanize_zh.py OK:", len(ROADS), "roads,", len(DISTRICTS), "districts")
