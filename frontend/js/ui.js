// Reusable UI helpers: formatting, modals, forms, toasts, tables, charts.
const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];

const esc = (v) => String(v ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const inr = new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR', maximumFractionDigits: 2 });
const inr0 = new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR', maximumFractionDigits: 0 });
const nf = new Intl.NumberFormat('en-IN');
const money = (v) => inr.format(Number(v) || 0);
const money0 = (v) => inr0.format(Number(v) || 0);
const num = (v) => nf.format(Number(v) || 0);
const compactMoney = (v) => {
  v = Number(v) || 0;
  if (v >= 1e7) return '₹' + (v / 1e7).toFixed(2) + ' Cr';
  if (v >= 1e5) return '₹' + (v / 1e5).toFixed(2) + ' L';
  return money0(v);
};
const fmtDate = (s) => {
  if (!s) return '';
  const d = new Date(String(s).replace(' ', 'T'));
  return isNaN(d) ? s : d.toLocaleDateString('en-IN', { day: '2-digit', month: 'short', year: 'numeric' });
};
const fmtDateTime = (s) => {
  if (!s) return '';
  const d = new Date(String(s).replace(' ', 'T'));
  return isNaN(d) ? s : d.toLocaleString('en-IN', { day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit' });
};
const badge = (s, label) => `<span class="badge b-${esc(s)}">${esc(label || s)}</span>`;
const pct = (v) => (v === null || v === undefined ? '—' : `${v}%`);

// ------------------------------------------------ toast
function toast(msg, isErr = false) {
  const el = document.createElement('div');
  el.className = 'toast' + (isErr ? ' err' : '');
  el.textContent = msg;
  $('#toasts').appendChild(el);
  setTimeout(() => el.remove(), isErr ? 5000 : 3200);
}

// ------------------------------------------------ modal
const modal = {
  open(title, html, wide = false) {
    $('#modalTitle').textContent = title;
    $('#modalBody').innerHTML = html;
    $('.modal').classList.toggle('wide', wide);
    $('#modal').hidden = false;
    const first = $('#modalBody input, #modalBody select');
    if (first) setTimeout(() => first.focus(), 30);
    return $('#modalBody');
  },
  close() { $('#modal').hidden = true; $('#modalBody').innerHTML = ''; },
};
document.addEventListener('click', (e) => {
  if (e.target.matches('[data-close]') || e.target.id === 'modal') modal.close();
});
document.addEventListener('keydown', (e) => { if (e.key === 'Escape' && !$('#modal').hidden) modal.close(); });

function confirmBox(message, okLabel = 'Delete') {
  return new Promise((resolve) => {
    const body = modal.open('Please confirm', `
      <p style="margin-top:0">${message}</p>
      <div class="form-actions">
        <button class="btn" data-no>Cancel</button>
        <button class="btn primary" data-yes>${esc(okLabel)}</button>
      </div>`);
    $('[data-yes]', body).onclick = () => { modal.close(); resolve(true); };
    $('[data-no]', body).onclick = () => { modal.close(); resolve(false); };
  });
}

// ------------------------------------------------ forms
function fieldHtml(f) {
  const v = f.value ?? '';
  let input;
  if (f.type === 'select') {
    const opts = (f.options || []).map((o) =>
      `<option value="${esc(o.value)}" ${String(o.value) === String(v) ? 'selected' : ''}>${esc(o.label)}</option>`).join('');
    input = `<select name="${f.name}" ${f.required === false ? '' : 'required'}>${f.placeholder ? `<option value="">${esc(f.placeholder)}</option>` : ''}${opts}</select>`;
  } else {
    input = `<input name="${f.name}" type="${f.type || 'text'}" value="${esc(v)}" ${f.step ? `step="${f.step}"` : ''}
      ${f.min !== undefined ? `min="${f.min}"` : ''} ${f.placeholder ? `placeholder="${esc(f.placeholder)}"` : ''} ${f.required === false ? '' : 'required'}>`;
  }
  return `<div class="field" data-field="${f.name}"><label>${esc(f.label)}</label>${input}
    ${f.hint ? `<div class="hint">${f.hint}</div>` : ''}${f.extra ? `<div data-extra="${f.name}"></div>` : ''}</div>`;
}

function openForm({ title, fields, submitLabel = 'Save', onSubmit, intro = '', layout, wide = false, afterRender }) {
  const inner = layout ? layout.map((row) => Array.isArray(row)
    ? `<div class="row2">${row.map((n) => fieldHtml(fields.find((f) => f.name === n))).join('')}</div>`
    : fieldHtml(fields.find((f) => f.name === row))).join('') : fields.map(fieldHtml).join('');
  const body = modal.open(title, `
    <form novalidate>
      <div class="form-error" hidden></div>
      ${intro}${inner}
      <div class="form-actions">
        <button type="button" class="btn" data-close>Cancel</button>
        <button type="submit" class="btn primary">${esc(submitLabel)}</button>
      </div>
    </form>`, wide);
  const form = $('form', body);
  const errBox = $('.form-error', form);
  if (afterRender) afterRender(form);
  form.onsubmit = async (e) => {
    e.preventDefault();
    const data = Object.fromEntries(new FormData(form).entries());
    const missing = fields.find((f) => f.required !== false && String(data[f.name] ?? '').trim() === '');
    if (missing) { errBox.hidden = false; errBox.textContent = `${missing.label} is required`; return; }
    const btn = $('button[type=submit]', form);
    btn.disabled = true;
    try {
      await onSubmit(data);
      modal.close();
    } catch (err) {
      errBox.hidden = false;
      errBox.textContent = err.message;
    } finally {
      btn.disabled = false;
    }
  };
  return form;
}

// ------------------------------------------------ data table (search + sort)
class DataTable {
  constructor(el, { columns, rows, actions, empty = 'No records found', searchKeys, filter }) {
    Object.assign(this, { el, columns, rows, actions, empty, searchKeys, filter });
    this.sortKey = null; this.sortDir = 1; this.query = '';
    this.render();
  }
  setRows(rows) { this.rows = rows; this.render(); }
  setQuery(q) { this.query = q.toLowerCase(); this.render(); }
  visibleRows() {
    let rows = this.rows;
    if (this.filter) rows = rows.filter(this.filter);
    if (this.query) {
      const keys = this.searchKeys || this.columns.map((c) => c.key);
      rows = rows.filter((r) => keys.some((k) => String(r[k] ?? '').toLowerCase().includes(this.query)));
    }
    if (this.sortKey) {
      const k = this.sortKey, d = this.sortDir;
      rows = [...rows].sort((a, b) => {
        const x = a[k], y = b[k];
        if (typeof x === 'number' && typeof y === 'number') return (x - y) * d;
        return String(x ?? '').localeCompare(String(y ?? ''), undefined, { numeric: true }) * d;
      });
    }
    return rows;
  }
  render() {
    const rows = this.visibleRows();
    const head = this.columns.map((c) =>
      `<th class="${c.num ? 'num' : ''} ${c.key ? 'sortable' : ''}" data-sort="${c.key || ''}">${esc(c.label)}${this.sortKey === c.key ? (this.sortDir > 0 ? ' ▲' : ' ▼') : ''}</th>`).join('')
      + (this.actions ? '<th></th>' : '');
    const body = rows.length ? rows.map((r, i) => `<tr>${this.columns.map((c) =>
      `<td class="${c.num ? 'num' : ''}">${c.render ? c.render(r) : esc(r[c.key])}</td>`).join('')}
      ${this.actions ? `<td class="actions">${this.actions(r)}</td>` : ''}</tr>`).join('')
      : `<tr><td colspan="${this.columns.length + 1}" class="empty">${esc(this.empty)}</td></tr>`;
    this.el.innerHTML = `<div class="table-wrap"><table><thead><tr>${head}</tr></thead><tbody>${body}</tbody></table></div>`;
    $$('th.sortable', this.el).forEach((th) => th.onclick = () => {
      const k = th.dataset.sort;
      if (this.sortKey === k) this.sortDir *= -1; else { this.sortKey = k; this.sortDir = 1; }
      this.render();
    });
  }
}

// ------------------------------------------------ charts (pure SVG/CSS, no libraries)
function barList(items, { label, value, fmt = num, color } = {}) {
  if (!items.length) return '<div class="empty">No data yet</div>';
  const max = Math.max(...items.map(value), 1);
  return `<div class="bars">${items.map((it) => `
    <div class="bar-row"><div class="bl" title="${esc(label(it))}">${esc(label(it))}</div>
      <div class="bar-track"><div class="bar-fill" style="width:${(value(it) / max) * 100}%;${color ? `background:${color(it)}` : ''}"></div></div>
      <div class="bv">${fmt(value(it))}</div></div>`).join('')}</div>`;
}

function columnChart(points, { value, label, fmt = num, height = 190 }) {
  if (!points.length) return '<div class="empty">No data yet</div>';
  const W = 720, H = height, pad = { l: 46, r: 8, t: 10, b: 24 };
  const max = Math.max(...points.map(value), 1);
  const nice = Math.pow(10, Math.floor(Math.log10(max)));
  const top = Math.ceil(max / nice) * nice;
  const iw = W - pad.l - pad.r, ih = H - pad.t - pad.b;
  const bw = iw / points.length;
  const ticks = [0, .25, .5, .75, 1].map((t) => top * t);
  const grid = ticks.map((t) => {
    const y = pad.t + ih - (t / top) * ih;
    return `<line x1="${pad.l}" x2="${W - pad.r}" y1="${y}" y2="${y}" stroke="#e8edf3"/>
      <text class="axis" x="${pad.l - 6}" y="${y + 3}" text-anchor="end">${fmt(t)}</text>`;
  }).join('');
  const bars = points.map((p, i) => {
    const h = (value(p) / top) * ih, x = pad.l + i * bw + bw * 0.15, y = pad.t + ih - h;
    const showLabel = points.length <= 12 || i % Math.ceil(points.length / 10) === 0;
    return `<rect class="colbar" x="${x}" y="${y}" width="${bw * 0.7}" height="${Math.max(h, 0)}" rx="2">
      <title>${esc(label(p))}: ${fmt(value(p))}</title></rect>
      ${showLabel ? `<text class="axis" x="${x + bw * 0.35}" y="${H - 8}" text-anchor="middle">${esc(label(p))}</text>` : ''}`;
  }).join('');
  return `<div class="chart"><svg viewBox="0 0 ${W} ${H}">${grid}${bars}</svg></div>`;
}

const STATUS_COLORS = { PLACED: '#2563eb', SHIPPED: '#d97706', DELIVERED: '#15803d', CANCELLED: '#a3adbd', PENDING: '#2563eb', COMPLETED: '#15803d' };
function stackBar(counts) {
  const total = counts.reduce((s, c) => s + c.n, 0) || 1;
  return `<div class="stack">${counts.map((c) => `<div title="${c.status}: ${c.n}" style="width:${(c.n / total) * 100}%;background:${STATUS_COLORS[c.status] || '#999'}"></div>`).join('')}</div>
    <div class="legend">${counts.map((c) => `<span><i style="background:${STATUS_COLORS[c.status] || '#999'}"></i>${c.status} · ${c.n}</span>`).join('')}</div>`;
}

// ------------------------------------------------ CSV export
function downloadCSV(filename, rows, columns) {
  const head = columns.map((c) => `"${c.label}"`).join(',');
  const lines = rows.map((r) => columns.map((c) => `"${String(c.csv ? c.csv(r) : r[c.key] ?? '').replace(/"/g, '""')}"`).join(','));
  const blob = new Blob([[head, ...lines].join('\n')], { type: 'text/csv' });
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = filename;
  a.click();
  URL.revokeObjectURL(a.href);
}

// History (grey) + AI forecast (dashed violet) line chart
function forecastChart(history, prediction, { height = 220 } = {}) {
  const pts = [...history.map((h) => ({ ...h, kind: 'h' })), ...prediction.map((p) => ({ ...p, kind: 'f' }))];
  if (!pts.length) return '<div class="empty">No data</div>';
  const W = 760, H = height, pad = { l: 36, r: 10, t: 12, b: 24 };
  const max = Math.max(...pts.map((p) => p.units), 1);
  const top = Math.ceil(max * 1.1);
  const iw = W - pad.l - pad.r, ih = H - pad.t - pad.b;
  const x = (i) => pad.l + (i / (pts.length - 1)) * iw;
  const y = (v) => pad.t + ih - (v / top) * ih;
  const line = (arr, off) => arr.map((p, i) => `${i ? 'L' : 'M'}${x(i + off).toFixed(1)},${y(p.units).toFixed(1)}`).join(' ');
  const h = history.length;
  const fcPts = [history[h - 1] || prediction[0], ...prediction];
  const area = `${line(fcPts, h - 1)} L${x(pts.length - 1)},${y(0)} L${x(h - 1)},${y(0)} Z`;
  const grid = [0, .5, 1].map((t) => `<line x1="${pad.l}" x2="${W - pad.r}" y1="${y(top * t)}" y2="${y(top * t)}" stroke="#eef1f5"/>
     <text class="axis" x="${pad.l - 6}" y="${y(top * t) + 3}" text-anchor="end">${Math.round(top * t)}</text>`).join('');
  const step = Math.ceil(pts.length / 9);
  const labels = pts.map((p, i) => (i % step === 0 ? `<text class="axis" x="${x(i)}" y="${H - 6}" text-anchor="middle">${p.date.slice(8)}/${p.date.slice(5, 7)}</text>` : '')).join('');
  return `<div class="chart"><svg viewBox="0 0 ${W} ${H}">${grid}
    <path class="fc-area" d="${area}"/><path class="hist" d="${line(history, 0)}"/><path class="fc" d="${line(fcPts, h - 1)}"/>
    <line class="today" x1="${x(h - 1)}" x2="${x(h - 1)}" y1="${pad.t}" y2="${pad.t + ih}"/>
    <text class="axis" x="${x(h - 1) + 4}" y="${pad.t + 10}">today</text>${labels}</svg></div>
    <div class="legend"><span><i style="background:#94a3b8"></i>Actual units sold per day</span><span><i style="background:#6d28d9"></i>AI forecast</span></div>`;
}
const RISK_LABEL = { OUT: 'Out of stock', CRITICAL: '≤ 7 days', WARNING: '≤ 14 days', HEALTHY: 'Healthy', NO_DEMAND: 'No demand' };
const riskBadge = (r) => badge(r, RISK_LABEL[r] || r);
const daysText = (d) => (d === null || d === undefined ? '—' : d >= 365 ? '365+ days' : `${Math.round(d)} days`);
const aiChip = (t = 'AI') => `<span class="ai-chip">✦ ${esc(t)}</span>`;
