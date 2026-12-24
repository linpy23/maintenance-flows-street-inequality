# -*- coding: utf-8 -*-
"""ccgp 严格道路专名提取：专名前缀>=2 字 + 泛称停用表 + 多路名保留"""
import os
import pandas as pd
import re

BASE = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
D = os.path.join(BASE, 'data', 'raw', 'cn', 'ccgp')
out_path = D + r"\ccgp_road_names_strict.csv"

STOP = {
    "道路", "公路", "市政道路", "村内道路", "城市道路", "乡村道路", "农村道路", "县道",
    "乡道", "村道", "国道", "省道", "道路工程", "道路养护", "道路维修", "路面",
    "街道", "桥梁", "隧道", "市政公路", "公路养护", "公路维修", "道路设施",
    "高速公路", "快速路", "主干道", "次干道", "支路", "街路", "道路改造",
}

d = pd.read_csv(D + r"\ccgp_full_collection.csv")
t = d["标题"].astype(str)

pat = re.compile(r"([\u4e00-\u9fa5A-Za-z0-9]{2,8}(?:大道|胡同|巷|街|路|桥))")
def extract(title):
    ms = pat.findall(title)
    kept = []
    for m in ms:
        if m in STOP:
            continue
        stem = re.sub(r"(大道|胡同|巷|街|路|桥)$", "", m)
        if len(stem) < 2:
            continue
        if stem in {"道", "公", "市政", "村内", "城市", "乡村", "农村", "高速"}:
            continue
        if m not in kept:
            kept.append(m)
    return "|".join(kept) if kept else ""

d["严格道路名"] = t.apply(extract)
d["严格道路数"] = d["严格道路名"].str.count(r"\|") + d["严格道路名"].ne("").astype(int)
has = d["严格道路名"] != ""
print(f"严格道路名命中: {has.sum()}/{len(d)} ({has.mean()*100:.1f}%)")
print("按城市:", d.loc[has, "城市"].value_counts().to_dict())
print("样例:", d.loc[has, "严格道路名"].head(12).tolist())
d.to_csv(out_path, index=False, encoding="utf-8-sig")
print("saved:", out_path)
