# -*- coding: utf-8 -*-
"""
ccgp_guangzhou_post.py — 广州 ccgp 采集后处理（2026-10-25）
严格道路名 v2 提取（复用 strict_road_v2.strict_names，与京沪深对比口径一致）
+ 采购人 → 区 流量分布 + manifest 补充章节。

运行时机：ccgp_guangzhou.py 全量采集完成之后（写入 3 个新列，不改动采集器 17 列）。
"""
import re
import sys
from pathlib import Path

import pandas as pd

BASE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(BASE / "scripts"))
from strict_road_v2 import strict_names  # noqa: E402

OUTDIR = BASE / "data" / "raw" / "cn" / "guangzhou"
CSV_PATH = OUTDIR / "ccgp_guangzhou.csv"
FLOW_PATH = OUTDIR / "ccgp_guangzhou_district_flow.csv"
MANIFEST_PATH = OUTDIR / "manifest.md"

DISTRICT_RE = re.compile(r"(越秀|荔湾|海珠|天河|白云|黄埔|番禺|花都|南沙|从化|增城)区")
NANSHA_BARE_RE = re.compile(r"南沙(?!区)")


def buyer_district(buyer):
    """采购人 → 区（11 区 / 市级 / 省级 / 未识别）。"""
    b = str(buyer)
    m = DISTRICT_RE.search(b)
    if m:
        return m.group(1)
    if NANSHA_BARE_RE.search(b):
        return "南沙"
    if "广州市" in b:
        return "市级"
    if "广东省" in b:
        return "省级"
    return "未识别"


def main():
    d = pd.read_csv(CSV_PATH, encoding="utf-8-sig")
    n = len(d)
    titles = d["标题"].fillna("").astype(str)
    snips = d["摘要"].fillna("").astype(str)

    d["严格道路名_v2"] = titles.map(lambda t: "|".join(strict_names(t)))
    d["严格道路名_v2_含摘要"] = (titles + " " + snips).map(
        lambda t: "|".join(strict_names(t)))
    d["采购人区"] = d["采购人"].map(buyer_district)

    n_title = int((d["严格道路名_v2"] != "").sum())
    n_full = int((d["严格道路名_v2_含摘要"] != "").sum())
    uniq = sorted({x for s in d["严格道路名_v2"] for x in s.split("|") if x})
    uniq_full = sorted({x for s in d["严格道路名_v2_含摘要"] for x in s.split("|") if x})
    n_amt = int(d["金额"].fillna("").astype(str).ne("").sum())
    n_detail = int(d["详情页补采标记"].astype(str).str.startswith("已补采").sum())

    d.to_csv(CSV_PATH, index=False, encoding="utf-8-sig")

    # 区流量表
    flow = (d.groupby("采购人区")
            .agg(合同公告数=("标题", "size"),
                 金额有值=("金额", lambda s: int(s.fillna("").astype(str).ne("").sum())))
            .reset_index())
    flow["金额万元"] = d.groupby("采购人区")["金额"].apply(
        lambda s: s.dropna().astype(str).str.extract(r"([0-9][0-9,\.]*)")[0]
        .str.replace(",", "", regex=False).astype(float)
        .map(lambda v: v / 1e4 if v < 1e5 else v).sum() if s.notna().any() else 0.0
    ).reset_index(drop=True)
    flow = flow.sort_values("合同公告数", ascending=False)
    flow.to_csv(FLOW_PATH, index=False, encoding="utf-8-sig")

    # manifest 补充章节
    lines = []
    lines += ["", "## 3. 严格道路名提取 × 采购人区流量（后处理，scripts/acquire/ccgp_guangzhou_post.py）", ""]
    lines += [f"- **严格道路名 v2 命中（仅标题，京沪终口径 strict_road_v2.strict_names）**："
              f"{n_title}/{n} = {n_title/n*100:.1f}%"
              f"（对照：北京 37.2% / 上海 13.4% / 深圳 1.3%）",
              f"- 标题∪摘要通道：{n_full}/{n} = {n_full/n*100:.1f}%（深圳 8.0%）",
              f"- 唯一路名：标题通道 {len(uniq)} 个；标题∪摘要通道 {len(uniq_full)} 个",
              f"- 金额非空率：{n_amt}/{n} = {n_amt/n*100:.1f}%；详情页补采完成 {n_detail} 行",
              ""]
    lines += ["| 采购人区 | 合同公告数 | 金额有值 |", "|---|---|---|"]
    for _, r in flow.iterrows():
        lines.append(f"| {r['采购人区']} | {int(r['合同公告数'])} | {int(r['金额有值'])} |")
    lines += ["", f"- 区流量落盘：`ccgp_guangzhou_district_flow.csv`", ""]
    with open(MANIFEST_PATH, "a", encoding="utf-8") as f:
        f.write("\n".join(lines))

    print(f"总行数: {n}")
    print(f"年份: {d['年份'].value_counts().sort_index().to_dict()}")
    print(f"严格v2标题命中: {n_title}/{n} ({n_title/n*100:.1f}%)")
    print(f"严格v2标题+摘要命中: {n_full}/{n} ({n_full/n*100:.1f}%)")
    print(f"唯一路名(标题): {len(uniq)} | (标题+摘要): {len(uniq_full)}")
    print(f"金额非空: {n_amt}/{n} ({n_amt/n*100:.1f}%)")
    print(f"详情补采完成: {n_detail} 行")
    print("采购人区流量:")
    print(flow.to_string(index=False))
    if uniq:
        print("路名样例:", uniq[:15])
    print(f"后处理完成：{CSV_PATH.name} 新列已写回；{FLOW_PATH.name}；manifest 已追加第 3 节")


if __name__ == "__main__":
    main()
