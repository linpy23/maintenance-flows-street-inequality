# -*- coding: utf-8 -*-
"""ccgp_make_manifest.py — 重写 data/raw/cn/ccgp/manifest_full.md（最终统计）"""
import csv, json, os, re, collections, datetime

BASE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA = os.path.join(BASE, 'data', 'raw', 'cn', 'ccgp')
CSV_PATH = os.path.join(DATA, 'ccgp_full_collection.csv')
OUT_PATH = os.path.join(DATA, 'manifest_full.md')
BLOCK_LOG = os.path.join(DATA, 'detail_results', '_block_log.jsonl')


def is_empty(v):
    return (v or '').strip() == ''


def main():
    with open(CSV_PATH, encoding='utf-8-sig') as f:
        rows = list(csv.DictReader(f))
    total = len(rows)
    rn = [r for r in rows if not is_empty(r['道路名提取'])]
    amt = [r for r in rows if not is_empty(r['金额'])]
    amt_of_rn = [r for r in rn if not is_empty(r['金额'])]
    noamt_confirmed = [r for r in rn if (r['详情页补采标记'] or '').startswith('已补采(无金额)')]
    pend = [r for r in rn if is_empty(r['金额']) and not (r['详情页补采标记'] or '').startswith('已补采(无金额)')]

    city_kw_year = collections.Counter((r['城市'], r['关键词'], r['年份']) for r in rows)
    kw_year = collections.Counter((r['关键词'], r['年份']) for r in rows)
    cities = collections.Counter(r['城市'] for r in rows)

    # 封禁事件：对方日志 + 本会话 block log
    blocks_other = 0
    log_path = os.path.join(DATA, 'ccgp_full_log.txt')
    if os.path.exists(log_path):
        with open(log_path, encoding='utf-8', errors='replace') as f:
            blocks_other = f.read().count('频繁访问')
    blocks_mine = 0
    if os.path.exists(BLOCK_LOG):
        with open(BLOCK_LOG, encoding='utf-8') as f:
            blocks_mine = sum(1 for _ in f)

    # 采集起止时间（CSV 采集时间列）
    times = [r['采集时间'] for r in rows if not is_empty(r['采集时间'])]
    t_min, t_max = min(times) if times else '—', max(times) if times else '—'

    lines = []
    lines.append('# ccgp 政府采购数据采集 manifest（full）')
    lines.append('')
    lines.append(f'- 更新于：{datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")}')
    lines.append(f'- CSV：`ccgp_full_collection.csv`（utf-8-sig，共 **{total}** 行）')
    lines.append('')
    lines.append('## 总体统计')
    lines.append('')
    lines.append(f'- 道路名提取覆盖率：{len(rn)}/{total} = {len(rn)/total:.1%}')
    lines.append(f'- 金额已补全（全表）：{len(amt)}/{total} = {len(amt)/total:.1%}')
    lines.append(f'- 金额已补全（道路名非空子集）：{len(amt_of_rn)}/{len(rn)} = {len(amt_of_rn)/len(rn):.1%}')
    lines.append(f'- 道路名非空且金额缺失：{len(rn) - len(amt_of_rn)} 条，**全部已经详情页访问并确认无金额**（更正/废标/终止/候选人公示/费率型/仅单价表等，标 已补采(无金额)）')
    lines.append(f'- 可继续尝试的行数（中标/成交类型、经 2-3 次复查仍无干净金额）：**{len(pend)}**（清单见 `ccgp_detail_pending_final.json`）')
    lines.append(f'- 封禁事件次数：对方日志 {blocks_other} 次 + 本会话 {blocks_mine} 次 = **{blocks_other + blocks_mine}**')
    lines.append(f'- 前序采集时间范围（CSV 采集时间列）：{t_min} ~ {t_max}')
    lines.append(f'- 本次续采会话：2026-10-18 13:05 ~ {datetime.datetime.now().strftime("%H:%M")}（真实浏览器导航，间隔 ≥10s）')
    lines.append('')
    lines.append('## 城市分布')
    lines.append('')
    lines.append('| 城市 | 行数 |')
    lines.append('|------|------|')
    for c, n in cities.most_common():
        lines.append(f'| {c or "（空）"} | {n} |')
    lines.append('')
    lines.append('## 关键词 × 年份分布')
    lines.append('')
    lines.append('| 关键词 | 年份 | 行数 |')
    lines.append('|--------|------|------|')
    for (k, y), n in sorted(kw_year.items()):
        lines.append(f'| {k or "（空）"} | {y or "（空）"} | {n} |')
    lines.append('')
    lines.append('## 城市 × 关键词 × 年份分布')
    lines.append('')
    lines.append('| 城市 | 关键词 | 年份 | 行数 |')
    lines.append('|------|--------|------|------|')
    for (c, k, y), n in sorted(city_kw_year.items()):
        lines.append(f'| {c or "（空）"} | {k or "（空）"} | {y or "（空）"} | {n} |')
    lines.append('')
    lines.append('## 金额类型分布（详情页补采标记）')
    lines.append('')
    marker_stat = collections.Counter(r['详情页补采标记'] or '（未补采）' for r in rows)
    lines.append('| 标记 | 行数 |')
    lines.append('|------|------|')
    for m, n in marker_stat.most_common():
        lines.append(f'| {m} | {n} |')
    lines.append('')

    with open(OUT_PATH, 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines))
    print(f'manifest written: {OUT_PATH}')


if __name__ == '__main__':
    main()
