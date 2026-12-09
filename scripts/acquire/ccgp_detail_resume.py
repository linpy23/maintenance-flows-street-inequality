# -*- coding: utf-8 -*-
"""
ccgp_detail_resume.py — ccgp 政府采购合同详情页续采（金额补采）

合规姿势（命门，务必遵守）：
- 真实浏览器导航（Chrome DevTools MCP navigate_page，或 web-access CDP Proxy /navigate）
- 相邻导航间隔 >= 10s（由 scripts/ccgp_detail_extract.js 末尾 10.5s sleep 保证）
- 严禁页面内 fetch/XHR 循环；只做 DOM innerText 读取
- 封禁判定：HTTP 200 + title 含「频繁访问」+ 体积 ~2.9KB（本脚本按 title 判）
  命中后停 >= 25 分钟再继续（用 detail_results/_block_log.jsonl 记录）
- 每 10 条 flush 一次：把 detail_results/r_*.json 合并进 CSV（apply_results 幂等）

运行流程（人工/Agent 驱动）：
1. python ccgp_detail_resume.py build   # 重建队列 ccgp_detail_queue.json（含重试）
2. python ccgp_detail_resume.py queue   # 打印队列摘要（控制台 GBK 乱码时看 JSON）
3. 逐条：MCP navigate_page(url, timeout=25000) →
        MCP evaluate_script(sourcePath=ccgp_detail_extract.js,
                            filePath=detail_results/r_{idx}.json)
4. 每 10 条：python ccgp_detail_resume.py apply  # 合并进 CSV（utf-8-sig）
5. 结束：python ccgp_detail_resume.py report     # 汇总完成率
"""
import csv, json, os, re, shutil, sys

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(BASE, 'data', 'raw', 'cn', 'ccgp')
CSV_PATH = os.path.join(DATA, 'ccgp_full_collection.csv')
QUEUE_PATH = os.path.join(DATA, 'ccgp_detail_queue.json')
RESULTS_DIR = os.path.join(DATA, 'detail_results')
DONE_DIR = os.path.join(RESULTS_DIR, 'done')
BLOCK_LOG = os.path.join(RESULTS_DIR, '_block_log.jsonl')

COLS = ['标题','链接','公告类型','地区','采购人','代理机构','发布时间','品目',
        '项目编号','金额','摘要','城市','年份','关键词','道路名提取','详情页补采标记','采集时间']

PROMISING_RE = re.compile(r'中标|成交|结果|招标|磋商|谈判|询价|合同|比选|遴选')


def read_rows():
    with open(CSV_PATH, encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))


def write_rows(rows):
    with open(CSV_PATH, 'w', encoding='utf-8-sig', newline='') as f:
        w = csv.DictWriter(f, fieldnames=COLS)
        w.writeheader()
        w.writerows(rows)


def is_empty(v):
    return (v or '').strip() == ''


def build_queue():
    """道路名提取非空 且 金额缺失 且（未补采 / 补采失败 / 曾无金额但公告类型可能有金额）"""
    rows = read_rows()
    queue = []
    for i, r in enumerate(rows):
        if is_empty(r['道路名提取']) or not is_empty(r['金额']):
            continue
        marker = r['详情页补采标记'] or ''
        if marker.startswith('已补采(无金额)') and not PROMISING_RE.search(r['公告类型'] or ''):
            continue  # 更正/废标/终止等确认无金额，不再查
        queue.append({'idx': i, 'url': r['链接'].strip(), 'type': r['公告类型'],
                      'city': r['城市'], 'year': r['年份'], 'kw': r['关键词'],
                      'title': r['标题'], 'marker': marker})
    # 未访问的排前面，recheck（已补采(无金额)但类型可能有金额）排后面；
    # recheck 内部按类型价值排序：中标/成交公告 > 招标 > 磋商/谈判 > 其他
    def _tcls(m):
        t = m or ''
        if '中标' in t or '成交' in t or '结果' in t:
            return 0
        if '招标' in t:
            return 1
        if '磋商' in t or '谈判' in t or '询价' in t:
            return 2
        return 3
    queue.sort(key=lambda it: (0 if not it['marker'] else 1, _tcls(it['type']), it['idx']))
    with open(QUEUE_PATH, 'w', encoding='utf-8') as f:
        json.dump(queue, f, ensure_ascii=False, indent=1)
    print(f'queue: {len(queue)} (csv rows: {len(rows)})')


def norm_value(v):
    v = (v or '').strip().replace(',', '')
    if re.fullmatch(r'\d+\.\d+', v):
        v = v.rstrip('0').rstrip('.')
    return v


def pick_amount(found):
    """按优先级选金额：中标（成交） > 中标 > 成交 > 中标价 > 成交价 > 预算（金额/采购预算）"""
    if not found:
        return None
    prio = ['中标（成交）金额', '中标（成交金额）', '中标（成交金额）合计', '中标金额', '成交金额', '中标价', '成交价', '预算金额', '采购预算', '预算']
    order = {p: i for i, p in enumerate(prio)}
    best = sorted(found, key=lambda x: (order.get(x['type'], 99), -len(x['value'])))[0]
    if best['type'] in ('预算金额', '采购预算', '预算'):
        marker = '已补采(预算)'
    elif best['type'] in ('中标（成交）金额', '中标（成交金额）', '中标（成交金额）合计'):
        marker = '已补采(中标（成交）)'
    elif best['type'] in ('成交金额', '成交价'):
        marker = '已补采(成交)'
    else:
        marker = '已补采(中标)'
    unit = best.get('unit') or '万元'
    if unit == '万':
        unit = '万元'
    return f"{norm_value(best['value'])} {unit}", marker


def apply_results():
    """把 detail_results/r_*.json 合并进 CSV；先写 CSV 成功后再把已应用的移到 done/（崩溃安全、幂等）。"""
    if not os.path.isdir(RESULTS_DIR):
        print('no results dir'); return
    rows = read_rows()
    applied, noamt, failed, skipped = 0, 0, 0, 0
    moves, removes = [], []
    for fn in sorted(os.listdir(RESULTS_DIR)):
        if not fn.startswith('r_') or not fn.endswith('.json'):
            continue
        p = os.path.join(RESULTS_DIR, fn)
        try:
            with open(p, encoding='utf-8') as f:
                res = json.load(f)
        except Exception as ex:
            print('bad json', fn, ex); continue
        idx = int(fn[2:-5])
        if idx >= len(rows):
            print('idx out of range', fn); continue
        r = rows[idx]
        if not is_empty(r['金额']):
            moves.append(fn); skipped += 1; continue
        if res.get('blocked'):
            print(f'BLOCKED result for {fn} (idx={idx}) — do not apply; cooldown needed')
            removes.append(fn)
            failed += 1
            with open(BLOCK_LOG, 'a', encoding='utf-8') as bl:
                bl.write(json.dumps({'t': res.get('t'), 'idx': idx, 'url': r['链接']}, ensure_ascii=False) + '\n')
            continue
        if res.get('err') or (res.get('len') or 0) < 150:
            r['详情页补采标记'] = '已补采(失败)'
            moves.append(fn); failed += 1; continue
        amt = pick_amount(res.get('found') or [])
        if amt:
            r['金额'], r['详情页补采标记'] = amt
            applied += 1
            print(f'  {fn} -> {amt[0]} {amt[1]}')
        else:
            r['详情页补采标记'] = '已补采(无金额)'
            noamt += 1
            print(f'  {fn} -> noamt (len={res.get("len")})')
        moves.append(fn)
    write_rows(rows)  # 先落盘 CSV，再移动文件 → 崩溃时最坏情况是重复处理（幂等）
    for fn in moves:
        shutil.move(os.path.join(RESULTS_DIR, fn), os.path.join(DONE_DIR, fn))
    for fn in removes:
        try:
            os.remove(os.path.join(RESULTS_DIR, fn))
        except OSError:
            pass
    print(f'applied={applied} noamt={noamt} failed={failed} skipped={skipped}')


def report():
    rows = read_rows()
    total = len(rows)
    amt = sum(1 for r in rows if not is_empty(r['金额']))
    pend = sum(1 for r in rows if not is_empty(r['道路名提取']) and is_empty(r['金额'])
               and not (r['详情页补采标记'] or '').startswith('已补采(无金额)'))
    fails = sum(1 for r in rows if (r['详情页补采标记'] or '') == '已补采(失败)')
    print(f'total={total} amount_filled={amt} rate={amt/total:.1%} pending={pend} failed_marker={fails}')


def reconcile():
    """把 done/ 下全部结果移回 detail_results/ 并 apply —— 幂等重放本脚本采集的结果（对方进程覆盖 CSV 后恢复用）。"""
    if os.path.isdir(DONE_DIR):
        for fn in os.listdir(DONE_DIR):
            if fn.startswith('r_') and fn.endswith('.json'):
                src = os.path.join(DONE_DIR, fn)
                dst = os.path.join(RESULTS_DIR, fn)
                if not os.path.exists(dst):
                    shutil.move(src, dst)
    apply_results()


def reparse_offline():
    """对 done/ 里带 body_full 且无金额的结果做离线重解析（修复后的模式），命中则直接回写 CSV。"""
    rows = read_rows()
    num = r'[0-9,]+(?:\.[0-9]+)?'
    sep = r'(?:[（(][^）)]{0,6}[）)])?[:：]?\s*(?:人民币)?\s*[￥¥]?\s*'
    unit = r'\s*[（(]?(万?元|万)[）)]?'
    pats = [
        ('中标（成交）金额', re.compile('中标[（(]?成交[）)]?金额' + sep + '(' + num + ')' + unit)),
        ('中标（成交金额）', re.compile('中标[（(]?成交金额[）)]?' + sep + '(' + num + ')' + unit)),
        ('中标金额', re.compile('(?:总)?中标金额' + sep + '(' + num + ')' + unit)),
        ('成交金额', re.compile('(?:总)?成交金额' + sep + '(' + num + ')' + unit)),
        ('中标价', re.compile('中标价' + sep + '(' + num + ')' + unit)),
        ('成交价', re.compile('成交价' + sep + '(' + num + ')' + unit)),
        ('预算金额', re.compile('(?:采购)?预算金额' + sep + '(' + num + ')' + unit)),
        ('采购预算', re.compile('采购预算' + sep + '(' + num + ')' + unit)),
        ('预算', re.compile('预算' + sep + '(' + num + ')' + unit)),
    ]
    hit = 0
    for fn in sorted(os.listdir(DONE_DIR)):
        if not fn.startswith('r_') or not fn.endswith('.json'):
            continue
        p = os.path.join(DONE_DIR, fn)
        try:
            with open(p, encoding='utf-8') as f:
                d = json.load(f)
        except Exception:
            continue
        if d.get('found'):
            continue
        txt = (d.get('body_full') or '').replace('\n', ' ')
        if not txt:
            continue
        found = []
        for label, rex in pats:
            m = rex.search(txt)
            if m:
                found.append({'type': label, 'value': m.group(1).replace(',', ''), 'unit': m.group(2)})
        if not found:
            # 上海「预算金额（元）： 1258900（）」型：单位在标签内、数字后无单位
            m = re.search(r'预算金额[（(]?(万?元|万)[）)]?[:：]?\s*([0-9,]+(?:\.[0-9]+)?)\s*(?:[（(]?(万?元|万)[）)]?|[（(]\s*[）)])?', txt)
            if m:
                unit = m.group(3) or m.group(1)
                if unit:
                    found.append({'type': '预算金额', 'value': m.group(2).replace(',', ''), 'unit': unit})
        if not found:
            # 上海表格型：中标（成交）信息 区块内恰好一个「数字+元」→ 作为中标（成交）金额
            m = re.search(r'中标（成交）信息(.*?)四、主要标的信息', txt, re.S)
            if not m:
                m = re.search(r'中标（成交）信息(.*?)$', txt, re.S)
            if m:
                nums = re.findall(r'([0-9,]+(?:\.[0-9]+)?)\s*[（(]?(万?元|万)[）)]?', m.group(1))
                nums = [n for n in nums if n[1]]  # 只要带单位的（排除评审得分等无单位数字）
                if len(nums) == 1:
                    found.append({'type': '中标（成交金额）', 'value': nums[0][0].replace(',', ''), 'unit': nums[0][1]})
                elif len(nums) > 1 and len({n[1] for n in nums}) == 1:
                    # 多包合计：单位一致则求和（代理费在第六节，不在此区块）
                    s = sum(float(n[0].replace(',', '')) for n in nums)
                    v = f'{s:.6f}'.rstrip('0').rstrip('.')
                    found.append({'type': '中标（成交金额）合计', 'value': v, 'unit': nums[0][1]})
        if not found:
            continue
        idx = int(fn[2:-5])
        if idx >= len(rows):
            continue
        r = rows[idx]
        if not is_empty(r['金额']):
            continue
        amt = pick_amount(found)
        if amt:
            r['金额'], r['详情页补采标记'] = amt
            hit += 1
            print(f'  {fn} REPARSED -> {amt[0]} {amt[1]}')
    if hit:
        write_rows(rows)
    print(f'reparse hits={hit}')


def next_batch(n):
    """打印接下来 n 条未处理队列项：idx|url（纯 ASCII，避免 GBK 控制台乱码）"""
    rows = read_rows()
    with open(QUEUE_PATH, encoding='utf-8') as f:
        q = json.load(f)
    out = []
    for it in q:
        idx = it['idx']
        if idx >= len(rows):
            continue
        r = rows[idx]
        if not is_empty(r['金额']):
            continue
        if os.path.exists(os.path.join(RESULTS_DIR, f'r_{idx}.json')) or \
           os.path.exists(os.path.join(DONE_DIR, f'r_{idx}.json')):
            continue
        out.append(f"{idx}|{it['url']}")
        if len(out) >= n:
            break
    print('\n'.join(out))


if __name__ == '__main__':
    cmd = sys.argv[1] if len(sys.argv) > 1 else 'report'
    if cmd == 'build':
        build_queue()
    elif cmd == 'queue':
        with open(QUEUE_PATH, encoding='utf-8') as f:
            q = json.load(f)
        print(f'queue len={len(q)}; first={q[0]["idx"]} {q[0]["url"][:70]}')
    elif cmd == 'apply':
        apply_results()
    elif cmd == 'reconcile':
        reconcile()
    elif cmd == 'reparse':
        reparse_offline()
    elif cmd == 'next':
        next_batch(int(sys.argv[2]) if len(sys.argv) > 2 else 10)
    elif cmd == 'report':
        report()
