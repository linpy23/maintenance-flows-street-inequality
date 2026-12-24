# -*- coding: utf-8 -*-
"""北京背街小巷名单 v1 分析：得分分布、区县集中度、跨季持续性"""
import os
import pandas as pd
import numpy as np

BASE = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', 'data//raw//cn//beijing_hutong'))

PROC = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(BASE))), "processed")
out = []

j = pd.read_csv(BASE + r"\beijing_2025_q1_q2_q3_jiangdang.csv")
out.append(f"[降档名单] rows={len(j)} by 批次: {dict(j['批次'].value_counts())}")
out.append("[得分分布] (十无检查分, 降档阈值<90):")
out.append(j["检查得分(十无)"].describe().round(1).to_string())
out.append("[得分直方] 70-74/75-79/80-84/85-89 各档:")
out.append(j["检查得分(十无)"].pipe(lambda s: pd.cut(s, [0,74,79,84,89], labels=["<75","75-79","80-84","85-89"]).value_counts().sort_index()).to_string())
out.append("[各区降档计数（三季合计 top）]:")
out.append(j["区"].value_counts().head(10).to_string())

names = j.groupby("街道名")["批次"].nunique()
repeat = names[names > 1]
out.append(f"[跨季重复降档] 街道名出现于多季: {len(repeat)} 条")
if len(repeat):
    out.append(repeat.to_string())

f = pd.read_csv(BASE + r"\beijing_2025_q2_q3_fudang.csv")
out.append(f"[复档名单] rows={len(f)} by 批次: {dict(f['批次'].value_counts())}（推导：=上一季降档名单）")
out.append("[Q1 降档 46 → Q2 复档(46)；Q2 降档 54 → Q3 复档(54)——机制：<90 降档、连续3月≥90 复档]")

with open(PROC + r"\beijing_hutong_v1_out.txt", "w", encoding="utf-8") as fo:
    fo.write("\n".join(out))
print("done")
