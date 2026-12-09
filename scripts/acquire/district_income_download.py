# -*- coding: utf-8 -*-
"""
district_income_download.py — 北京/上海区县级居民人均可支配收入采集脚本（Paper 18 第三波）

数据来源：两城 32 区的《国民经济和社会发展统计公报》（区政府门户/区统计局官网）。
收集会话：2026-10-18（VPN 关、国内直连、无代理；部分页面经真实浏览器 CDP 采集）。
本脚本可复现性：重新下载各来源页面 → 正则提取可支配收入原句 → 与登记值核对 → 写 CSV。

产出：
  data/raw/cn/income/beijing_shanghai_district_income.csv
  data/raw/cn/income/manifest.md
"""
import csv
import datetime
import json
import re
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
OUT_DIR = BASE / "data" / "raw" / "cn" / "income"
CSV_PATH = OUT_DIR / "beijing_shanghai_district_income.csv"

# ---------------------------------------------------------------------------
# 来源注册表（2026-10-18 采集会话核定）
# income_yuan: 登记值（来自官方页面原文，null=缺失）
# caliber: 口径（居民人均可支配收入 / 全体居民 / 城镇居民 / 农村居民 …）
# quote: 页面中提取到的原句（核对用）
# ---------------------------------------------------------------------------
REGISTRY = []  # 由采集会话填充：{city, district, year, income_yuan, caliber, source, url, quote}

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")

# 提取正则：可支配收入……数字（元），容忍"达到/为/元"等间隔词
PATTERNS = [
    re.compile(r"居民人均可支配收入[^0-9]{0,30}?(\d{4,6})"),
    re.compile(r"全体居民[^\d]{0,10}人均可支配收入[^0-9]{0,30}?(\d{4,6})"),
    re.compile(r"城镇[^，。\d]{0,6}居民[^\d]{0,10}人均可支配收入[^0-9]{0,30}?(\d{4,6})"),
    re.compile(r"农村[^，。\d]{0,6}居民[^\d]{0,10}人均可支配收入[^0-9]{0,30}?(\d{4,6})"),
]


def try_download(url: str) -> str | None:
    """无代理直连下载页面文本；失败返回 None。"""
    try:
        import requests
        r = requests.get(url, headers={"User-Agent": UA}, timeout=30, proxies={"http": None, "https": None})
        r.raise_for_status()
        r.encoding = r.apparent_encoding
        return r.text
    except Exception:
        try:
            import urllib.request
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=30) as resp:
                raw = resp.read()
            for enc in ("utf-8", "gbk", "gb18030"):
                try:
                    return raw.decode(enc)
                except UnicodeDecodeError:
                    continue
            return raw.decode("utf-8", errors="ignore")
        except Exception:
            return None


def extract_from_html(html: str):
    """返回 (匹配到的数字, 原句片段, 命中模式名)。"""
    text = re.sub(r"<[^>]+>", "", html)
    text = re.sub(r"\s+", "", text)
    for name, pat in (("pattern1", PATTERNS[0]), ("pattern2", PATTERNS[1]),
                      ("pattern3", PATTERNS[2]), ("pattern4", PATTERNS[3])):
        m = pat.search(text)
        if m:
            val = int(m.group(1))
            s = max(0, m.start() - 15)
            return val, text[s:m.end() + 20], name
    return None, "", None


def main():
    rows = []
    issues = []
    for rec in REGISTRY:
        rec = dict(rec)
        html = try_download(rec.get("url", ""))
        extracted, snippet, pat = (None, "", None) if not html else extract_from_html(html)
        recorded = rec.get("income_yuan")
        if extracted is not None and recorded is not None and extracted != recorded:
            issues.append(
                f"{rec['city']}{rec['district']}{rec['year']}: 页面再提取 {extracted} != 登记 {recorded}（{pat}）")
        if extracted is None:
            extracted = recorded  # 页面可能反爬，保留登记值
        rows.append({
            "城市": rec["city"],
            "区": rec["district"],
            "年份": rec["year"],
            "人均可支配收入_元": extracted,
            "口径": rec.get("caliber", ""),
            "来源": rec.get("source", ""),
            "来源URL": rec.get("url", ""),
            "原句": rec.get("quote", ""),
        })

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    fieldnames = ["城市", "区", "年份", "人均可支配收入_元", "口径", "来源", "来源URL", "原句"]
    with open(CSV_PATH, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(rows)

    print(f"written {len(rows)} rows -> {CSV_PATH}")
    if issues:
        print("核对差异：")
        for it in issues:
            print(" -", it)
    sys.exit(0 if not issues else 1)


if __name__ == "__main__":
    main()
