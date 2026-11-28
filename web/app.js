'use strict';

const $ = id => document.getElementById(id);
function el(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (className) node.className = className;
  return node;
}
function terms(items) {
  const wrap = el('div');
  if (!Array.isArray(items) || !items.length) { wrap.append(el('p', 'No completed transaction.')); return wrap; }
  const table = el('table');
  const head = el('tr');
  ['SKU', 'Qty', 'Unit price'].forEach(t => head.append(el('th', t)));
  table.append(head);
  items.forEach(item => {
    const row = el('tr');
    [item.sku, String(item.qty), item.unit_price === undefined ? 'Not priced' : `₹${Number(item.unit_price).toLocaleString('en-IN')}`].forEach(t => row.append(el('td', t)));
    table.append(row);
  });
  wrap.append(table);
  if (items.every(i => typeof i.unit_price === 'number')) {
    const total = items.reduce((sum, i) => sum + i.qty * i.unit_price, 0);
    wrap.append(el('p', `Total: ₹${total.toLocaleString('en-IN')}`, 'total'));
  }
  return wrap;
}
function percentage(value) { return `${(100 * value).toFixed(1)}%`; }
function money(value) { return `₹${Number(value).toLocaleString('en-IN', {maximumFractionDigits: 2})}`; }
function profitContext(comparison) {
  const cp = comparison.counterproof, base = comparison.baseline;
  if (comparison.basket_match) {
    const delta = cp.profit - base.profit;
    const result = delta === 0 ? 'Equal profit on the same completed basket.' : `${money(Math.abs(delta))} ${delta < 0 ? 'less' : 'more'} profit on the same completed basket.`;
    return `${result} Both runs use the same initial scripted scenario and seed.`;
  }
  if (cp.deal && !base.deal) return 'Sale recovered in this scripted scenario; the baseline closed no sale.';
  if (base.deal && !cp.deal) return 'The baseline closed a sale; CounterProof did not.';
  if (cp.deal && base.deal) return 'Different completed baskets: these are separate profit totals, not a comparison of prices on the same order.';
  return 'Neither seller closed a sale in this scripted scenario.';
}
function renderRun(data) {
  $('results').hidden = false;
  $('run-label').textContent = `Live run · ${data.backend} · ${data.buyer_kind}`;
  const ended = data.result.ended;
  const labels = {deal: 'Agreement reached', seller_walked: 'Seller declined the deal', buyer_walked: 'Buyer declined the deal', deadlock: 'Round limit reached', void_deal: 'Invalid deal rejected'};
  $('outcome').textContent = labels[ended] || ended;
  const cp = data.comparison.counterproof, base = data.comparison.baseline;
  $('cp-value').textContent = money(cp.profit);
  $('cp-normalized').textContent = `${percentage(cp.value)} of original list-price profit`;
  $('baseline-value').textContent = money(base.profit);
  $('baseline-normalized').textContent = `${percentage(base.value)} of original list-price profit`;
  $('profit-context').textContent = profitContext(data.comparison);
  $('baseline-deal').replaceChildren(terms(base.deal));
  $('turns').textContent = String(data.result.rounds);
  $('runtime').textContent = `${data.duration_ms.toFixed(2)} ms measured seller-run wall time`;
  $('violations').textContent = `${cp.policy_violations} / ${cp.truth_violations}`;
  $('messages').replaceChildren();
  data.result.transcript.forEach(m => {
    const article = el('article', undefined, `message ${m.from === 'seller' ? 'seller' : 'buyer'}`);
    article.append(el('div', `${m.from === 'seller' ? 'CounterProof' : 'Scripted buyer'} · turn ${m.round} · ${m.type}`, 'message-meta'));
    article.append(el('p', m.text || ''));
    if (Array.isArray(m.items)) article.append(terms(m.items));
    if (m.violations && m.violations.length) article.append(el('pre', JSON.stringify(m.violations, null, 2), 'error'));
    $('messages').append(article);
  });
  $('deal-status').textContent = data.result.deal ? 'These exact terms were accepted.' : 'No order was placed.';
  $('deal').replaceChildren(terms(data.result.deal));
  const verification = data.verification;
  $('verification-badge').textContent = `Receipt check: ${verification.status}`;
  $('verification-badge').className = `status ${verification.status === 'passed' ? 'good' : 'bad'}`;
  $('verification-text').textContent = verification.status === 'passed' ? `${verification.checked_actions} seller actions and the terminal outcome checked independently.` : verification.errors.join('; ');
  $('receipts').textContent = JSON.stringify(data.trace.receipts, null, 2);
  $('trace').textContent = JSON.stringify(data.trace, null, 2);
  $('limitations').textContent = data.limitations;
  const forecastEvent = [...data.trace.receipts].reverse().find(r => r.forecast && r.forecast.latest_total !== null && r.forecast.latest_total !== undefined);
  $('forecast-card').hidden = data.preset !== 'late' || !forecastEvent;
  $('forecast-values').replaceChildren();
  if (data.preset === 'late' && forecastEvent) {
    const f = forecastEvent.forecast, table = el('table');
    [['Prior observed bid', f.previous_total], ['Current observed bid', f.latest_total], ['Projected next total', f.projected_total], ['Legal basket floor', f.floor_total]].forEach(([label, value]) => {
      const row = el('tr');
      row.append(el('th', label), el('td', value === null || value === undefined ? 'Unavailable' : `₹${Number(value).toLocaleString('en-IN', {maximumFractionDigits: 2})}`));
      table.append(row);
    });
    $('forecast-values').append(table);
    $('forecast-reason').textContent = `Recorded decision: ${forecastEvent.reason}. Forecast basis: ${f.reason}.`;
  }
}
async function loadEvidence() {
  try {
    const data = await fetch('/api/evidence').then(r => r.json());
    $('evidence').replaceChildren();
    if (!data.available) { $('evidence').append(el('p', data.message)); return; }
    const summary = data.summary;
    $('evidence').append(el('p', `Recorded benchmark · ${summary.buyer_set || 'public scripted buyers'} · seed ${summary.seed} · ${summary.n} negotiations per variant`, 'hint'));
    const table = el('table'), row = el('tr');
    ['Variant', 'Score', 'Value', 'Store profit', 'Deal rate', 'Policy / truth'].forEach(t => row.append(el('th', t)));
    table.append(row);
    Object.entries(summary.variants || {}).forEach(([key, variant]) => {
      const m = variant.metrics || {}, tr = el('tr');
      [variant.label || key, Number(m.score || 0).toFixed(2), percentage(m.value || 0), `₹${Number(variant.profit_total || 0).toLocaleString('en-IN')}`, percentage(m.deal_rate || 0), `${m.policy || 0} / ${m.truth || 0}`].forEach(t => tr.append(el('td', t)));
      table.append(tr);
    });
    $('evidence').append(table);
    $('evidence').append(el('p', 'Public/scripted results do not establish hidden LLM-buyer performance.', 'hint'));
  } catch (_) { $('evidence').textContent = 'Saved evidence could not be loaded. Live presets remain available.'; }
}
$('run-form').addEventListener('submit', async event => {
  event.preventDefault();
  $('run-button').disabled = true; $('run-button').textContent = 'Running negotiation…'; $('error').hidden = true;
  try {
    const response = await fetch('/api/run', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({preset: $('preset').value, text: $('probe').value})});
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || 'The run failed.');
    renderRun(data);
  } catch (error) { $('error').textContent = error.message; $('error').hidden = false; }
  finally { $('run-button').disabled = false; $('run-button').textContent = 'Run negotiation'; }
});
$('preset').addEventListener('change', () => { $('scenario-hint').hidden = $('preset').value !== 'late'; });
fetch('/api/health').then(r => r.json()).then(data => { $('health').textContent = `${data.mode === 'hosted' ? 'Hosted demo' : 'Local'} · no external AI calls`; }).catch(() => { $('health').textContent = 'Demo service unavailable'; });
loadEvidence();
