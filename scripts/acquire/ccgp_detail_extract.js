// ccgp 详情页金额提取函数（在页面上下文执行，MCP evaluate_script sourcePath 加载）
// 合规要点：纯 DOM 读取（innerText），无 fetch/XHR；末尾 sleep ~10.5s 保证相邻导航间隔 ≥10s
async () => {
  const out = { t: new Date().toISOString() };
  try {
    const title = document.title || '';
    out.title = title;
    const body = document.body ? (document.body.innerText || '') : '';
    out.len = body.length;
    out.blocked = title.indexOf('频繁访问') >= 0;
    if (!out.blocked) {
      const txt = body.replace(/\s+/g, ' ');
      out.sample = txt.slice(0, 300);
      const num = '[0-9,]+(?:\\.[0-9]+)?';
      const sep = '(?:[（(][^）)]{0,6}[）)])?[:：]?\\s*(?:人民币)?\\s*[￥¥]?\\s*';
      const unit = '\\s*[（(]?(万?元|万)[）)]?';
      const pats = [
        ['中标（成交）金额', new RegExp('中标[（(]?成交[）)]?金额' + sep + '(' + num + ')\\s*' + unit)],
        ['中标（成交金额）', new RegExp('中标[（(]?成交金额[）)]?' + sep + '(' + num + ')\\s*' + unit)],
        ['中标金额', new RegExp('(?:总)?中标金额' + sep + '(' + num + ')\\s*' + unit)],
        ['成交金额', new RegExp('(?:总)?成交金额' + sep + '(' + num + ')\\s*' + unit)],
        ['中标价', new RegExp('中标价' + sep + '(' + num + ')\\s*' + unit)],
        ['成交价', new RegExp('成交价' + sep + '(' + num + ')\\s*' + unit)],
        ['预算金额', new RegExp('(?:采购)?预算金额' + sep + '(' + num + ')\\s*' + unit)],
        ['采购预算', new RegExp('采购预算' + sep + '(' + num + ')\\s*' + unit)],
        ['预算', new RegExp('预算' + sep + '(' + num + ')\\s*' + unit)]
      ];
      out.found = [];
      for (const [label, re] of pats) {
        const m = txt.match(re);
        if (m) out.found.push({ type: label, value: m[1].replace(/,/g, ''), unit: m[2] });
      }
      if (!out.found.length) {
        const mb = txt.match(/预算金额[（(]?(万?元|万)[）)]?[:：]?\s*([0-9,]+(?:\.[0-9]+)?)\s*(?:[（(]?(万?元|万)[）)]?|[（(]\s*[）)])?/);
        if (mb && (mb[3] || mb[1])) {
          out.found.push({ type: '预算金额', value: mb[2].replace(/,/g, ''), unit: mb[3] || mb[1] });
        }
      }
      if (!out.found.length) {
        const m = txt.match(/中标（成交）信息([\s\S]*?)(?:四、主要标的信息|$)/);
        if (m) {
          const nums = m[1].match(/[0-9,]+(?:\.[0-9]+)?\s*[（(]?(?:万?元|万)[）)]?/g) || [];
          const parsed = [];
          for (const s of nums) {
            const mm = s.match(/([0-9,]+(?:\.[0-9]+)?)\s*[（(]?(万?元|万)[）)]?/);
            if (mm) parsed.push({ value: mm[1].replace(/,/g, ''), unit: mm[2] });
          }
          if (parsed.length === 1) {
            out.found.push({ type: '中标（成交金额）', value: parsed[0].value, unit: parsed[0].unit });
          } else if (parsed.length > 1 && new Set(parsed.map(x => x.unit)).size === 1) {
            const s = parsed.reduce((a, x) => a + parseFloat(x.value), 0);
            out.found.push({ type: '中标（成交金额）合计', value: String(s), unit: parsed[0].unit });
          }
        }
      }
      if (!out.found.length) {
        out.body_full = txt.slice(0, 1800);
      }
    }
  } catch (err) { out.err = String(err); }
  await new Promise(r => setTimeout(r, 10500));
  return out;
}
