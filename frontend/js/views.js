// One render function per page. Each receives the view container and a header setter.
const LOW = () => App.threshold;

const opt = (rows, idKey, label) => rows.map((r) => ({ value: r[idKey], label: label(r) }));
const qtyCell = (q) => `<span class="qty ${q === 0 ? 'out' : q < LOW() ? 'low' : ''}">${num(q)}</span>`;
const searchBox = (ph) => `<input class="search" type="search" placeholder="${ph}" data-search>`;
function wireSearch(el, table) { const s = $('[data-search]', el); if (s) s.oninput = () => table.setQuery(s.value); }
function onAction(el, handlers) {
  el.onclick = (e) => {
    const b = e.target.closest('[data-act]');
    if (b && handlers[b.dataset.act]) handlers[b.dataset.act](Number(b.dataset.id), b);
  };
}
async function run(promise, okMsg) {
  try { const r = await promise; if (okMsg) toast(typeof okMsg === 'function' ? okMsg(r) : okMsg); App.refreshBadge(); return r; }
  catch (e) { toast(e.message, true); throw e; }
}

const Views = {};

// ============================================================ DASHBOARD
Views.dashboard = async (el, header) => {
  header('Dashboard', 'Real-time overview of stock, orders and suppliers across all warehouses',
    `<button class="btn primary" onclick="location.hash='#/orders?new=1'">+ Place Order</button>
     <button class="btn" onclick="location.hash='#/purchase-orders?new=1'">+ Purchase Order</button>`);
  const [d, ai] = await Promise.all([api.get(`/reports/dashboard?threshold=${LOW()}`), api.get('/ai/summary').catch(() => null)]);
  const k = d.kpis;
  const kpi = (label, value, foot = '', cls = '') => `<div class="panel kpi ${cls}"><div class="k-label">${label}</div><div class="k-value">${value}</div><div class="k-foot">${foot}</div></div>`;
  el.innerHTML = `
    <div class="kpis">
      ${kpi('Sales revenue', compactMoney(k.revenue), `${money0(k.payments_received)} collected`)}
      ${kpi('Inventory value', compactMoney(k.stock_value), `${num(k.total_units)} units on hand`)}
      ${kpi('Open customer orders', num(k.open_orders), 'Placed or shipped')}
      ${kpi('Low-stock alerts', num(k.low_stock), `Items below ${d.threshold} units`, k.low_stock ? 'warn' : '')}
      ${kpi('Products', num(k.products), 'In catalogue')}
      ${kpi('Warehouses', num(k.warehouses), 'Active locations')}
      ${kpi('Suppliers', num(k.suppliers), `${num(k.pending_pos)} purchase orders pending`)}
      ${kpi('Customers', num(k.customers), 'Registered')}
    </div>
    ${ai ? `<div class="panel ai-panel" style="margin-bottom:16px"><div class="panel-head"><h3>AI predictions</h3>${aiChip('Machine learning')}<a class="muted" href="#/ai" style="margin-left:auto">Open AI Insights →</a></div>
      <div class="panel-body"><div class="grid g2e">
        <div><div class="mini-stats" style="margin-top:0;grid-template-columns:repeat(2,1fr)">
          <div><b>${num(ai.forecast_units_7)}</b><span>Units forecast · next 7 days</span></div>
          <div><b>${compactMoney(ai.forecast_revenue_30)}</b><span>Revenue forecast · next 30 days</span></div>
          <div><b style="color:var(--red)">${num(ai.critical)}</b><span>Stockouts predicted ≤ 7 days</span></div>
          <div><b>${num(ai.reorder_count)}</b><span><a href="#/ai?tab=reorder">Reorder suggestions →</a></span></div></div>
          ${ai.trending_up.length ? `<div class="sub" style="margin:14px 0 6px">Trending up</div>${ai.trending_up.map((t) => `<span class="badge b-UP" style="margin:0 6px 6px 0">▲ ${esc(t.name)} +${t.trend_pct}%</span>`).join('')}` : ''}
          ${ai.anomalies ? `<div class="sub" style="margin-top:10px"><a href="#/ai?tab=anomalies">⚠ ${ai.anomalies} unusual order(s) detected in the last 30 days</a></div>` : ''}</div>
        <div><div class="sub" style="margin-bottom:4px">Predicted to run out first</div>${ai.at_risk.length ? ai.at_risk.map((r) => `
          <div class="alert-item"><span class="dot ${r.risk === 'OUT' || r.risk === 'CRITICAL' ? 'out' : ''}"></span>
            <div class="ai-main"><div class="strong">${esc(r.product_name)}</div><div class="sub">${esc(r.warehouse_name)} · ${num(r.quantity)} left · ~${r.daily_rate}/day</div></div>
            <b>${daysText(r.days_left)}</b></div>`).join('') : '<div class="empty">No stockouts predicted ✓</div>'}</div>
      </div></div></div>` : ''}
    <div class="grid g2">
      <div class="panel"><div class="panel-head"><h3>Sales trend</h3><span class="muted">Revenue per day · last 30 days</span></div>
        <div class="panel-body">${columnChart(d.sales_trend, { value: (p) => p.revenue, label: (p) => p.date.slice(8) + '/' + p.date.slice(5, 7), fmt: compactMoney })}
        ${(() => { const t = d.sales_trend.reduce((a, p) => ({ o: a.o + p.orders, u: a.u + p.units, r: a.r + p.revenue }), { o: 0, u: 0, r: 0 });
          const best = [...d.sales_trend].sort((a, b) => b.revenue - a.revenue)[0];
          return `<div class="mini-stats"><div><b>${num(t.o)}</b><span>Orders (30 days)</span></div><div><b>${num(t.u)}</b><span>Units sold</span></div>
            <div><b>${money0(t.o ? t.r / t.o : 0)}</b><span>Avg. order value</span></div><div><b>${best && best.revenue ? fmtDate(best.date) : '—'}</b><span>Best day</span></div></div>`; })()}</div></div>
      <div class="panel"><div class="panel-head"><h3>Low-stock alerts</h3><a class="muted" href="#/inventory?low=1" style="margin-left:auto">View all →</a></div>
        <div class="panel-body">${d.low_stock.length ? d.low_stock.map((r) => `
          <div class="alert-item"><span class="dot ${r.quantity === 0 ? 'out' : ''}"></span>
            <div class="ai-main"><div class="strong">${esc(r.product_name)}</div><div class="sub">${esc(r.warehouse_name)} · ${esc(r.city)}</div></div>
            ${qtyCell(r.quantity)}</div>`).join('') : '<div class="empty">All stock levels are healthy ✓</div>'}</div></div>
    </div>
    <div class="grid g2e mt">
      <div class="panel"><div class="panel-head"><h3>Top-selling products</h3><span class="muted">Units sold</span></div>
        <div class="panel-body">${barList(d.top_products, { label: (r) => r.name, value: (r) => r.units_sold })}</div></div>
      <div class="panel"><div class="panel-head"><h3>Stock by warehouse</h3><span class="muted">Units on hand</span></div>
        <div class="panel-body">${barList(d.warehouses, { label: (r) => `${r.name} (${r.city})`, value: (r) => r.stock_on_hand })}</div></div>
    </div>
    <div class="grid g2 mt">
      <div class="panel"><div class="panel-head"><h3>Recent customer orders</h3><a class="muted" href="#/orders" style="margin-left:auto">All orders →</a></div><div id="recent"></div></div>
      <div class="panel"><div class="panel-head"><h3>Order pipeline</h3></div>
        <div class="panel-body"><div class="sub" style="margin-bottom:6px">Customer orders</div>${stackBar(d.order_status)}
        <div class="sub" style="margin:18px 0 6px">Purchase orders</div>${stackBar(d.po_status)}
        <div class="sub" style="margin:18px 0 8px">Payments by method</div>
        ${barList(d.payment_methods, { label: (r) => r.method, value: (r) => r.total, fmt: compactMoney })}</div></div>
    </div>`;
  new DataTable($('#recent', el), {
    rows: d.recent_orders, columns: [
      { key: 'order_id', label: '#', render: (r) => `<a href="#/orders?track=${r.order_id}">#${r.order_id}</a>` },
      { key: 'customer_name', label: 'Customer' },
      { key: 'product_name', label: 'Product' },
      { key: 'quantity', label: 'Qty', num: true },
      { key: 'warehouse_name', label: 'Warehouse' },
      { key: 'status', label: 'Status', render: (r) => badge(r.status) },
    ],
  });
};

// ============================================================ PRODUCTS
Views.products = async (el, header) => {
  header('Products', 'Add, edit, delete and view products (name, SKU, price)',
    `<button class="btn primary" data-new>+ Add Product</button>`);
  el.innerHTML = `<div class="panel"><div class="panel-head"><h3>Product catalogue</h3><div class="toolbar">${searchBox('Search name or SKU…')}</div></div><div data-t></div></div>`;
  const load = () => api.get('/products');
  const table = new DataTable($('[data-t]', el), {
    rows: await load(), searchKeys: ['name', 'sku'],
    columns: [
      { key: 'product_id', label: 'ID' },
      { key: 'name', label: 'Product', render: (r) => `<span class="strong">${esc(r.name)}</span>` },
      { key: 'sku', label: 'SKU', render: (r) => `<span class="sku">${esc(r.sku)}</span>` },
      { key: 'price', label: 'Price', num: true, render: (r) => money(r.price) },
      { key: 'total_stock', label: 'Total stock', num: true, render: (r) => qtyCell(r.total_stock) },
      { key: 'warehouse_count', label: 'Warehouses', num: true },
    ],
    actions: (r) => `<button class="btn sm" data-act="stock" data-id="${r.product_id}">Stock</button>
      <button class="btn sm" data-act="edit" data-id="${r.product_id}">Edit</button>
      <button class="btn sm danger" data-act="del" data-id="${r.product_id}">Delete</button>`,
  });
  wireSearch(el, table);
  const reload = async () => table.setRows(await load());
  const form = (p = {}) => openForm({
    title: p.product_id ? `Edit product #${p.product_id}` : 'Add product',
    fields: [
      { name: 'name', label: 'Product name', value: p.name },
      { name: 'sku', label: 'SKU (unique code)', value: p.sku, placeholder: 'e.g. ELE-MOU-001' },
      { name: 'price', label: 'Price (₹)', type: 'number', step: '0.01', min: 0, value: p.price },
    ],
    onSubmit: async (data) => {
      await run(p.product_id ? api.put(`/products/${p.product_id}`, data) : api.post('/products', data),
        p.product_id ? 'Product updated' : 'Product added');
      reload();
    },
  });
  $('[data-new]').onclick = () => form();
  onAction(el, {
    edit: (id) => form(table.rows.find((r) => r.product_id === id)),
    del: async (id) => {
      const p = table.rows.find((r) => r.product_id === id);
      if (await confirmBox(`Delete <b>${esc(p.name)}</b>? Its inventory records will also be removed.`)) {
        await run(api.del(`/products/${id}`), 'Product deleted'); reload();
      }
    },
    stock: async (id) => {
      const p = await api.get(`/products/${id}`);
      const total = p.stock.reduce((s, r) => s + r.quantity, 0);
      modal.open(`${p.name} — stock by warehouse`, `
        <dl class="kv"><dt>SKU</dt><dd class="sku">${esc(p.sku)}</dd><dt>Price</dt><dd>${money(p.price)}</dd>
          <dt>Total stock</dt><dd>${num(total)} units</dd></dl>
        <div class="stock-list" style="margin-top:14px">${p.stock.length ? p.stock.map((s) =>
          `<div><span>${esc(s.warehouse_name)} <span class="muted">· ${esc(s.city)}</span></span>${qtyCell(s.quantity)}</div>`).join('')
          : '<div class="muted">Not stocked in any warehouse yet</div>'}</div>`);
    },
  });
  if (App.params.new) form();
};

// ============================================================ WAREHOUSES
Views.warehouses = async (el, header) => {
  header('Warehouses', 'Manage warehouse locations and see the stock held in each',
    `<button class="btn primary" data-new>+ Add Warehouse</button>
     <button class="btn" onclick="location.hash='#/inventory?transfer=1'">⇄ Transfer Stock</button>`);
  const draw = async () => {
    const rows = await api.get('/warehouses');
    el.innerHTML = rows.length ? `<div class="cards">${rows.map((w) => `
      <div class="panel wcard">
        <div class="w-city">📍 ${esc(w.city)}</div>
        <h3>${esc(w.name)} <span class="muted" style="font-weight:400;font-size:13px">#${w.warehouse_id}</span></h3>
        <div class="wstats"><div><b>${num(w.total_units)}</b><span>Units</span></div>
          <div><b>${num(w.product_lines)}</b><span>Products</span></div>
          <div><b>${compactMoney(w.stock_value)}</b><span>Value</span></div></div>
        <div class="w-actions">
          <button class="btn sm" data-act="view" data-id="${w.warehouse_id}">View stock</button>
          <button class="btn sm" data-act="edit" data-id="${w.warehouse_id}">Edit</button>
          <button class="btn sm danger" data-act="del" data-id="${w.warehouse_id}">Delete</button>
        </div></div>`).join('')}</div>` : '<div class="panel empty">No warehouses yet. Add your first one.</div>';
    return rows;
  };
  let rows = await draw();
  const form = (w = {}) => openForm({
    title: w.warehouse_id ? `Edit warehouse #${w.warehouse_id}` : 'Add warehouse',
    fields: [{ name: 'name', label: 'Warehouse name', value: w.name }, { name: 'city', label: 'City', value: w.city }],
    onSubmit: async (data) => {
      await run(w.warehouse_id ? api.put(`/warehouses/${w.warehouse_id}`, data) : api.post('/warehouses', data),
        w.warehouse_id ? 'Warehouse updated' : 'Warehouse added');
      rows = await draw();
    },
  });
  $('[data-new]').onclick = () => form();
  onAction(el, {
    edit: (id) => form(rows.find((r) => r.warehouse_id === id)),
    del: async (id) => {
      const w = rows.find((r) => r.warehouse_id === id);
      if (await confirmBox(`Delete warehouse <b>${esc(w.name)}</b>? Its inventory records will be removed.`)) {
        await run(api.del(`/warehouses/${id}`), 'Warehouse deleted'); rows = await draw();
      }
    },
    view: async (id) => {
      const w = await api.get(`/warehouses/${id}`);
      const body = modal.open(`${w.name} · ${w.city}`, `<div data-t></div>`, true);
      new DataTable($('[data-t]', body), {
        rows: w.stock, empty: 'No stock in this warehouse',
        columns: [
          { key: 'product_name', label: 'Product' }, { key: 'sku', label: 'SKU', render: (r) => `<span class="sku">${esc(r.sku)}</span>` },
          { key: 'quantity', label: 'Quantity', num: true, render: (r) => qtyCell(r.quantity) },
          { key: 'price', label: 'Value', num: true, render: (r) => money0(r.price * r.quantity) },
        ],
      });
    },
  });
};

// ============================================================ INVENTORY
Views.inventory = async (el, header) => {
  header('Inventory', 'Real-time stock across all warehouses · update quantities, transfer stock, low-stock alerts',
    `<button class="btn primary" data-transfer>⇄ Transfer Stock</button><button class="btn" data-new>+ Add / Set Stock</button>`);
  const [products, warehouses] = await Promise.all([api.get('/products'), api.get('/warehouses')]);
  el.innerHTML = `
    <div class="tabs"><button class="tab active" data-tab="list">Stock records</button><button class="tab" data-tab="matrix">Stock matrix</button></div>
    <div class="panel"><div class="panel-head">
      <div class="toolbar" style="margin-left:0">
        ${searchBox('Search product, SKU, warehouse…')}
        <select data-wh><option value="">All warehouses</option>${warehouses.map((w) => `<option value="${w.warehouse_id}">${esc(w.name)} (${esc(w.city)})</option>`).join('')}</select>
        <label class="muted" style="display:flex;gap:6px;align-items:center;white-space:nowrap"><input type="checkbox" data-low style="width:auto"> Low stock only</label>
        <label class="muted" style="display:flex;gap:6px;align-items:center;white-space:nowrap"><input type="checkbox" data-airisk style="width:auto"> ✦ AI: runs out ≤ 14 days</label>
        <label class="muted" style="display:flex;gap:6px;align-items:center;white-space:nowrap">Alert below <input type="number" min="1" value="${LOW()}" data-thr style="width:70px;min-width:0"></label>
      </div></div><div data-t></div></div>`;
  let rows = await api.get('/inventory');
  let risk = {};
  const loadRisk = async () => { try { risk = Object.fromEntries((await api.get('/ai/stockout-risk')).map((r) => [r.inventory_id, r])); } catch (_) { risk = {}; } };
  await loadRisk();
  let mode = 'list';
  const whSel = $('[data-wh]', el), lowChk = $('[data-low]', el), aiChk = $('[data-airisk]', el);
  if (App.params.low) lowChk.checked = true;
  const table = new DataTable($('[data-t]', el), {
    rows, searchKeys: ['product_name', 'sku', 'warehouse_name', 'city'],
    filter: (r) => (!whSel.value || r.warehouse_id === Number(whSel.value)) && (!lowChk.checked || r.quantity < LOW())
      && (!aiChk.checked || ['OUT', 'CRITICAL', 'WARNING'].includes((risk[r.inventory_id] || {}).risk)),
    columns: [
      { key: 'product_name', label: 'Product', render: (r) => `<span class="strong">${esc(r.product_name)}</span>` },
      { key: 'sku', label: 'SKU', render: (r) => `<span class="sku">${esc(r.sku)}</span>` },
      { key: 'warehouse_name', label: 'Warehouse', render: (r) => `${esc(r.warehouse_name)} <span class="sub">${esc(r.city)}</span>` },
      { key: 'quantity', label: 'Quantity', num: true, render: (r) => qtyCell(r.quantity) },
      { key: 'level', label: 'Level', render: (r) => badge(r.quantity === 0 ? 'OUT' : r.quantity < LOW() ? 'LOW' : 'OK', r.quantity === 0 ? 'Out of stock' : r.quantity < LOW() ? 'Low' : 'OK') },
      { key: 'price', label: 'Stock value', num: true, render: (r) => money0(r.quantity * r.price) },
      { key: 'inventory_id', label: '✦ AI sales/day', num: true, render: (r) => (risk[r.inventory_id] ? risk[r.inventory_id].daily_rate : '—') },
      { key: 'ai_days', label: '✦ AI days left', num: true, render: (r) => { const x = risk[r.inventory_id]; return x ? `<span title="${esc(RISK_LABEL[x.risk])}">${riskBadge(x.risk)} <b>${daysText(x.days_left)}</b></span>` : '—'; } },
    ],
    actions: (r) => `<button class="btn sm" data-act="edit" data-id="${r.inventory_id}">Update qty</button>
      <button class="btn sm" data-act="reorder" data-id="${r.inventory_id}">Reorder</button>
      <button class="btn sm danger" data-act="del" data-id="${r.inventory_id}">Remove</button>`,
  });
  const matrix = () => {
    const whs = whSel.value ? warehouses.filter((w) => w.warehouse_id === Number(whSel.value)) : warehouses;
    const map = {}; rows.forEach((r) => { map[`${r.product_id}-${r.warehouse_id}`] = r.quantity; });
    const q = ($('[data-search]', el).value || '').toLowerCase();
    const prods = products.filter((p) => !q || p.name.toLowerCase().includes(q) || p.sku.toLowerCase().includes(q))
      .filter((p) => !lowChk.checked || whs.some((w) => (map[`${p.product_id}-${w.warehouse_id}`] ?? Infinity) < LOW()));
    $('[data-t]', el).innerHTML = `<div class="table-wrap matrix"><table><thead><tr><th>Product</th>${whs.map((w) => `<th class="num">${esc(w.name)}<div class="sub" style="text-transform:none">${esc(w.city)}</div></th>`).join('')}<th class="num">Total</th></tr></thead>
      <tbody>${prods.map((p) => { let t = 0; return `<tr><td><span class="strong">${esc(p.name)}</span> <span class="sku">${esc(p.sku)}</span></td>${whs.map((w) => {
        const v = map[`${p.product_id}-${w.warehouse_id}`]; if (v !== undefined) t += v;
        return `<td class="num">${v === undefined ? '<span class="muted">—</span>' : qtyCell(v)}</td>`; }).join('')}<td class="num strong">${num(t)}</td></tr>`; }).join('')}</tbody></table></div>`;
  };
  const refresh = () => (mode === 'list' ? table.render() : matrix());
  const reload = async () => { rows = await api.get('/inventory'); await loadRisk(); table.rows = rows; refresh(); };
  $('[data-search]', el).oninput = (e) => (mode === 'list' ? table.setQuery(e.target.value) : matrix());
  whSel.onchange = lowChk.onchange = aiChk.onchange = refresh;
  if (App.params.airisk) { aiChk.checked = true; refresh(); }
  $('[data-thr]', el).onchange = (e) => { App.threshold = Math.max(1, Number(e.target.value) || 20); refresh(); App.refreshBadge(); };
  $$('[data-tab]', el).forEach((t) => t.onclick = () => {
    $$('[data-tab]', el).forEach((x) => x.classList.toggle('active', x === t)); mode = t.dataset.tab; refresh();
  });

  const prodOpts = opt(products, 'product_id', (p) => `${p.name} (${p.sku})`);
  const whOpts = opt(warehouses, 'warehouse_id', (w) => `${w.name} — ${w.city}`);
  const setForm = (pre = {}) => openForm({
    title: 'Add / set stock', submitLabel: 'Save stock',
    intro: '<div class="info">Sets the quantity of a product in a warehouse. Creates the record if the product is not stocked there yet.</div>',
    fields: [
      { name: 'product_id', label: 'Product', type: 'select', options: prodOpts, placeholder: 'Select product', value: pre.product_id },
      { name: 'warehouse_id', label: 'Warehouse', type: 'select', options: whOpts, placeholder: 'Select warehouse', value: pre.warehouse_id },
      { name: 'quantity', label: 'Quantity', type: 'number', min: 0, value: pre.quantity },
    ],
    onSubmit: async (d) => { await run(api.post('/inventory', d), 'Inventory updated'); reload(); },
  });
  const transferForm = () => openForm({
    title: 'Transfer stock between warehouses', submitLabel: 'Transfer',
    fields: [
      { name: 'product_id', label: 'Product', type: 'select', options: prodOpts, placeholder: 'Select product', extra: true },
      { name: 'from_warehouse_id', label: 'From warehouse', type: 'select', options: whOpts, placeholder: 'Source' },
      { name: 'to_warehouse_id', label: 'To warehouse', type: 'select', options: whOpts, placeholder: 'Destination' },
      { name: 'quantity', label: 'Quantity to move', type: 'number', min: 1 },
    ],
    layout: ['product_id', ['from_warehouse_id', 'to_warehouse_id'], 'quantity'],
    afterRender: (f) => {
      const show = () => {
        const pid = Number(f.product_id.value), box = $('[data-extra=product_id]', f);
        const st = rows.filter((r) => r.product_id === pid).sort((a, b) => b.quantity - a.quantity);
        box.innerHTML = pid ? `<div class="stock-list">${st.length ? st.map((s) => `<div><span>${esc(s.warehouse_name)} · ${esc(s.city)}</span>${qtyCell(s.quantity)}</div>`).join('') : '<div class="muted">Not in stock anywhere</div>'}</div>` : '';
      };
      f.product_id.onchange = show;
    },
    onSubmit: async (d) => { await run(api.post('/inventory/transfer', d), (r) => r.message); reload(); },
  });
  $('[data-new]').onclick = () => setForm();
  $('[data-transfer]').onclick = transferForm;
  onAction(el, {
    edit: (id) => {
      const r = rows.find((x) => x.inventory_id === id);
      openForm({
        title: `Update quantity`, submitLabel: 'Update',
        intro: `<dl class="kv" style="margin-bottom:14px"><dt>Product</dt><dd>${esc(r.product_name)}</dd><dt>Warehouse</dt><dd>${esc(r.warehouse_name)} · ${esc(r.city)}</dd></dl>`,
        fields: [{ name: 'quantity', label: 'New quantity', type: 'number', min: 0, value: r.quantity }],
        onSubmit: async (d) => { await run(api.put(`/inventory/${id}`, d), 'Quantity updated'); reload(); },
      });
    },
    reorder: (id) => { const r = rows.find((x) => x.inventory_id === id); location.hash = `#/purchase-orders?new=1&product=${r.product_id}&warehouse=${r.warehouse_id}&ai=1`; },
    del: async (id) => {
      const r = rows.find((x) => x.inventory_id === id);
      if (await confirmBox(`Remove <b>${esc(r.product_name)}</b> from <b>${esc(r.warehouse_name)}</b>?`, 'Remove')) {
        await run(api.del(`/inventory/${id}`), 'Inventory record removed'); reload();
      }
    },
  });
  if (App.params.transfer) transferForm();
};

// ============================================================ SUPPLIERS / CUSTOMERS (shared CRUD page)
function contactPage({ key, idKey, title, sub, singular, extraCols = [], extraActions }) {
  return async (el, header) => {
    header(title, sub, `<button class="btn primary" data-new>+ Add ${singular}</button>`);
    el.innerHTML = `<div class="panel"><div class="panel-head"><h3>${title}</h3><div class="toolbar">${searchBox('Search name or contact…')}</div></div><div data-t></div></div>`;
    const table = new DataTable($('[data-t]', el), {
      rows: await api.get(`/${key}`), searchKeys: ['name', 'contact'],
      columns: [{ key: idKey, label: 'ID' }, { key: 'name', label: 'Name', render: (r) => `<span class="strong">${esc(r.name)}</span>` },
        { key: 'contact', label: 'Contact (phone / email)' }, ...extraCols],
      actions: (r) => `${extraActions ? extraActions(r) : ''}<button class="btn sm" data-act="edit" data-id="${r[idKey]}">Edit</button>
        <button class="btn sm danger" data-act="del" data-id="${r[idKey]}">Delete</button>`,
    });
    wireSearch(el, table);
    const reload = async () => table.setRows(await api.get(`/${key}`));
    const form = (r = {}) => openForm({
      title: r[idKey] ? `Edit ${singular.toLowerCase()} #${r[idKey]}` : `Add ${singular.toLowerCase()}`,
      fields: [{ name: 'name', label: `${singular} name`, value: r.name },
        { name: 'contact', label: 'Contact (phone / email)', value: r.contact, placeholder: '+91 98xxx xxxxx · name@example.com' }],
      onSubmit: async (d) => { await run(r[idKey] ? api.put(`/${key}/${r[idKey]}`, d) : api.post(`/${key}`, d), `${singular} saved`); reload(); },
    });
    $('[data-new]').onclick = () => form();
    onAction(el, {
      edit: (id) => form(table.rows.find((r) => r[idKey] === id)),
      del: async (id) => {
        const r = table.rows.find((x) => x[idKey] === id);
        if (await confirmBox(`Delete ${singular.toLowerCase()} <b>${esc(r.name)}</b>?`)) { await run(api.del(`/${key}/${id}`), `${singular} deleted`); reload(); }
      },
      orders: (id) => { location.hash = `#/orders?customer=${id}`; },
      pos: (id) => { location.hash = `#/purchase-orders?new=1&supplier=${id}`; },
    });
  };
}
Views.suppliers = contactPage({ key: 'suppliers', idKey: 'supplier_id', title: 'Suppliers', singular: 'Supplier',
  sub: 'Supplier details used for purchase orders', extraActions: (r) => `<button class="btn sm" data-act="pos" data-id="${r.supplier_id}">+ PO</button>` });
Views.customers = contactPage({ key: 'customers', idKey: 'customer_id', title: 'Customers', singular: 'Customer',
  sub: 'Customer details for placing and tracking orders',
  extraCols: [{ key: 'order_count', label: 'Orders', num: true }, { key: 'total_spent', label: 'Total spent', num: true, render: (r) => money0(r.total_spent) }],
  extraActions: (r) => `<button class="btn sm" data-act="orders" data-id="${r.customer_id}">Orders</button>` });

// ============================================================ PURCHASE ORDERS
Views['purchase-orders'] = async (el, header) => {
  header('Purchase Orders', 'Create, update and track restocking orders with suppliers · receiving an order adds stock automatically',
    `<button class="btn primary" data-new>+ New Purchase Order</button>`);
  const [products, warehouses, suppliers] = await Promise.all([api.get('/products'), api.get('/warehouses'), api.get('/suppliers')]);
  el.innerHTML = `<div class="panel"><div class="panel-head"><h3>Purchase orders</h3><div class="toolbar">${searchBox('Search supplier, product…')}
    <select data-status><option value="">All statuses</option><option>PENDING</option><option>COMPLETED</option><option>CANCELLED</option></select></div></div><div data-t></div></div>`;
  const st = $('[data-status]', el);
  const table = new DataTable($('[data-t]', el), {
    rows: await api.get('/purchase-orders'), searchKeys: ['supplier_name', 'product_name', 'warehouse_name', 'sku', 'order_id'],
    filter: (r) => !st.value || r.status === st.value,
    columns: [
      { key: 'order_id', label: 'PO #', render: (r) => `PO-${r.order_id}` },
      { key: 'order_date', label: 'Date', render: (r) => fmtDate(r.order_date) },
      { key: 'supplier_name', label: 'Supplier' },
      { key: 'product_name', label: 'Product', render: (r) => `${esc(r.product_name)}<div class="sub sku">${esc(r.sku)}</div>` },
      { key: 'warehouse_name', label: 'Deliver to' },
      { key: 'quantity', label: 'Qty', num: true, render: (r) => num(r.quantity) },
      { key: 'total_cost', label: 'Value', num: true, render: (r) => money0(r.total_cost) },
      { key: 'status', label: 'Status', render: (r) => badge(r.status) },
    ],
    actions: (r) => r.status === 'PENDING'
      ? `<button class="btn sm primary" data-act="receive" data-id="${r.order_id}">✓ Receive</button>
         <button class="btn sm" data-act="edit" data-id="${r.order_id}">Edit</button>
         <button class="btn sm" data-act="cancel" data-id="${r.order_id}">Cancel</button>
         <button class="btn sm danger" data-act="del" data-id="${r.order_id}">Delete</button>`
      : r.status === 'CANCELLED' ? `<button class="btn sm danger" data-act="del" data-id="${r.order_id}">Delete</button>` : '<span class="sub">Stock received</span>',
  });
  wireSearch(el, table); st.onchange = () => table.render();
  const reload = async () => table.setRows(await api.get('/purchase-orders'));
  const form = (po = {}) => openForm({
    title: po.order_id ? `Edit PO-${po.order_id}` : 'New purchase order', submitLabel: po.order_id ? 'Update' : 'Create order',
    fields: [
      { name: 'supplier_id', label: 'Supplier', type: 'select', options: opt(suppliers, 'supplier_id', (s) => s.name), placeholder: 'Select supplier', value: po.supplier_id },
      { name: 'product_id', label: 'Product', type: 'select', options: opt(products, 'product_id', (p) => `${p.name} (${p.sku}) — stock ${p.total_stock}`), placeholder: 'Select product', value: po.product_id },
      { name: 'warehouse_id', label: 'Deliver to warehouse', type: 'select', options: opt(warehouses, 'warehouse_id', (w) => `${w.name} — ${w.city}`), placeholder: 'Select warehouse', value: po.warehouse_id },
      { name: 'quantity', label: 'Quantity', type: 'number', min: 1, value: po.quantity ?? 100, extra: true },
    ],
    layout: ['product_id', 'warehouse_id', 'supplier_id', 'quantity'],
    afterRender: (f) => {
      const box = $('[data-extra=quantity]', f);
      let applied = false;
      const suggest = async () => {
        if (!f.product_id.value || !f.warehouse_id.value) { box.innerHTML = ''; return; }
        try {
          const r = await api.get(`/ai/reorder-suggestions?product_id=${f.product_id.value}&warehouse_id=${f.warehouse_id.value}`);
          const qty = r.suggested_qty || Math.max(10, Math.ceil((r.daily_rate * 28) / 10) * 10);
          box.innerHTML = `<div class="ai-box">${aiChip('AI suggestion')}<div><b>Order ${num(qty)} units</b> from <b>${esc(r.supplier_name || '—')}</b>
            (reliability ${r.supplier_score ?? '—'}/100).</div><ul><li>Now ${num(r.quantity)} in stock${r.pending_po ? ` + ${num(r.pending_po)} on order` : ''},
            predicted ${r.daily_rate}/day → ${daysText(r.days_left)} left.</li><li>${esc(r.needs_reorder ? r.reason : r.reason + ' A reorder is not urgent yet.')}</li></ul>
            <button type="button" class="btn sm" data-apply-ai style="margin-top:8px">Use AI suggestion</button></div>`;
          const apply = () => { f.quantity.value = qty; if (r.supplier_id) f.supplier_id.value = r.supplier_id; };
          $('[data-apply-ai]', box).onclick = apply;
          if (App.params.ai && !applied && !po.order_id) { applied = true; apply(); }
        } catch (e) { box.innerHTML = ''; }
      };
      f.product_id.onchange = f.warehouse_id.onchange = suggest;
      suggest();
    },
    onSubmit: async (d) => {
      await run(po.order_id ? api.put(`/purchase-orders/${po.order_id}`, d) : api.post('/purchase-orders', d), po.order_id ? 'Purchase order updated' : 'Purchase order created');
      reload();
    },
  });
  $('[data-new]').onclick = () => form();
  const setStatus = async (id, status, msg) => { await run(api.put(`/purchase-orders/${id}/status`, { status }), msg); reload(); };
  onAction(el, {
    edit: (id) => form(table.rows.find((r) => r.order_id === id)),
    receive: async (id) => {
      const r = table.rows.find((x) => x.order_id === id);
      if (await confirmBox(`Mark PO-${id} as received? <b>${num(r.quantity)} × ${esc(r.product_name)}</b> will be added to <b>${esc(r.warehouse_name)}</b>.`, 'Receive stock'))
        setStatus(id, 'COMPLETED', `Stock received into ${r.warehouse_name}`);
    },
    cancel: async (id) => { if (await confirmBox(`Cancel PO-${id}?`, 'Cancel order')) setStatus(id, 'CANCELLED', 'Purchase order cancelled'); },
    del: async (id) => { if (await confirmBox(`Delete PO-${id}?`)) { await run(api.del(`/purchase-orders/${id}`), 'Purchase order deleted'); reload(); } },
  });
  if (App.params.new) form({ product_id: App.params.product, warehouse_id: App.params.warehouse, supplier_id: App.params.supplier });
};

// ============================================================ CUSTOMER ORDERS
Views.orders = async (el, header) => {
  header('Customer Orders', 'Place orders with automatic best-warehouse selection · update and track order status',
    `<button class="btn primary" data-new>+ Place Order</button>`);
  const [products, customers, inventory] = await Promise.all([api.get('/products'), api.get('/customers'), api.get('/inventory')]);
  el.innerHTML = `<div class="panel"><div class="panel-head"><h3>Orders</h3><div class="toolbar">${searchBox('Search order #, customer, product…')}
    <select data-cust><option value="">All customers</option>${customers.map((c) => `<option value="${c.customer_id}">${esc(c.name)}</option>`).join('')}</select>
    <select data-status><option value="">All statuses</option><option>PLACED</option><option>SHIPPED</option><option>DELIVERED</option><option>CANCELLED</option></select></div></div><div data-t></div></div>`;
  const st = $('[data-status]', el), cu = $('[data-cust]', el);
  if (App.params.customer) cu.value = App.params.customer;
  const payState = (r) => r.status === 'CANCELLED' ? '' : r.amount_paid >= r.total_amount - 0.01 ? 'PAID' : r.amount_paid > 0 ? 'PARTIAL' : 'UNPAID';
  const table = new DataTable($('[data-t]', el), {
    rows: await api.get('/orders'), searchKeys: ['order_id', 'customer_name', 'product_name', 'warehouse_name', 'sku'],
    filter: (r) => (!st.value || r.status === st.value) && (!cu.value || r.customer_id === Number(cu.value)),
    columns: [
      { key: 'order_id', label: 'Order #', render: (r) => `<a href="javascript:void 0" data-act="track" data-id="${r.order_id}">#${r.order_id}</a>` },
      { key: 'order_date', label: 'Date', render: (r) => fmtDateTime(r.order_date) },
      { key: 'customer_name', label: 'Customer' },
      { key: 'product_name', label: 'Product' },
      { key: 'quantity', label: 'Qty', num: true },
      { key: 'warehouse_name', label: 'Fulfilled from', render: (r) => `${esc(r.warehouse_name)} <span class="sub">${esc(r.warehouse_city)}</span>` },
      { key: 'total_amount', label: 'Amount', num: true, render: (r) => money(r.total_amount) },
      { key: 'amount_paid', label: 'Payment', render: (r) => payState(r) ? badge(payState(r)) : '' },
      { key: 'status', label: 'Status', render: (r) => badge(r.status) },
    ],
    actions: (r) => [
      r.status === 'PLACED' && `<button class="btn sm" data-act="ship" data-id="${r.order_id}">Ship</button>`,
      ['PLACED', 'SHIPPED'].includes(r.status) && `<button class="btn sm" data-act="deliver" data-id="${r.order_id}">Deliver</button>`,
      r.status !== 'CANCELLED' && payState(r) !== 'PAID' && `<button class="btn sm" data-act="pay" data-id="${r.order_id}">₹ Pay</button>`,
      r.status === 'PLACED' && `<button class="btn sm danger" data-act="cancel" data-id="${r.order_id}">Cancel</button>`,
    ].filter(Boolean).join(''),
  });
  wireSearch(el, table); st.onchange = cu.onchange = () => table.render();
  const reload = async () => table.setRows(await api.get('/orders'));

  const placeForm = () => {
    const stockOf = (pid) => inventory.filter((i) => i.product_id === pid).sort((a, b) => b.quantity - a.quantity);
    openForm({
      title: 'Place customer order', submitLabel: 'Place order',
      fields: [
        { name: 'customer_id', label: 'Customer', type: 'select', options: opt(customers, 'customer_id', (c) => c.name), placeholder: 'Select customer', value: App.params.customer },
        { name: 'product_id', label: 'Product', type: 'select', options: opt(products, 'product_id', (p) => `${p.name} — ${money(p.price)} (${num(p.total_stock)} in stock)`), placeholder: 'Select product' },
        { name: 'quantity', label: 'Quantity', type: 'number', min: 1, value: 1 },
        { name: 'warehouse_id', label: 'Fulfil from', type: 'select', required: false, options: [{ value: '', label: '✦ AI — best warehouse' }], extra: true },
      ],
      layout: ['customer_id', 'product_id', ['quantity', 'warehouse_id']],
      afterRender: (f) => {
        let timer, seq = 0;
        const box = () => $('[data-extra=warehouse_id]', f);
        const fillWarehouses = () => {
          const pid = Number(f.product_id.value), prev = f.warehouse_id.value;
          const stock = stockOf(pid).filter((s) => s.quantity > 0);
          f.warehouse_id.innerHTML = `<option value="">✦ AI — best warehouse</option>` + stock.map((s) => `<option value="${s.warehouse_id}">${esc(s.warehouse_name)} (${num(s.quantity)})</option>`).join('');
          if (stock.some((s) => String(s.warehouse_id) === prev)) f.warehouse_id.value = prev;
        };
        const preview = async () => {
          const pid = f.product_id.value, qty = Number(f.quantity.value) || 0;
          if (!pid || qty < 1) { box().innerHTML = ''; return; }
          const my = ++seq;
          let r;
          try { r = await api.post('/orders/preview', { product_id: pid, quantity: qty, warehouse_id: f.warehouse_id.value || null }); }
          catch (e) { box().innerHTML = `<div class="ai-box bad">${esc(e.message)}</div>`; return; }
          if (my !== seq) return;
          const picked = new Set(r.plan.map((p) => p.warehouse_id));
          const stockList = `<div class="stock-list">${r.options.length ? r.options.map((o) => `<div class="${picked.has(o.warehouse_id) ? 'pick' : ''}">
            <span>${esc(o.warehouse_name)} · ${esc(o.city || '')} <span class="sub">~${o.daily_rate}/day</span></span>${qtyCell(o.stock)}</div>`).join('') : '<div class="muted">Out of stock in all warehouses</div>'}</div>`;
          const after = r.plan.map((p) => `<li>${esc(p.warehouse_name)}: ships ${num(p.quantity)}, ${num(p.stock_after)} left → ${daysText(p.days_left_after)} of stock ${['OUT', 'CRITICAL', 'WARNING'].includes(p.risk_after) ? riskBadge(p.risk_after) : ''}</li>`).join('');
          const risky = r.plan.some((p) => ['OUT', 'CRITICAL'].includes(p.risk_after));
          box().innerHTML = `${stockList}
            ${r.ok ? `<div class="ai-box ${risky ? 'warn' : ''}">${aiChip(f.warehouse_id.value ? 'AI check' : 'AI warehouse choice')}<div>${esc(r.reason)}</div><ul>${after}</ul>
              ${risky ? '<div style="margin-top:6px">This order will leave the warehouse close to running out — consider a purchase order.</div>' : ''}</div>`
              : `<div class="ai-box bad">${esc(r.reason)}</div>`}
            ${r.anomaly.anomaly ? `<div class="ai-box warn">${aiChip('Unusual quantity')}<div>${esc(r.anomaly.message)}</div></div>` : ''}
            <div class="hint">Order total: <b>${money(r.total_amount)}</b></div>`;
        };
        const schedule = () => { clearTimeout(timer); timer = setTimeout(preview, 250); };
        f.product_id.onchange = () => { fillWarehouses(); schedule(); };
        f.quantity.oninput = schedule;
        f.warehouse_id.onchange = schedule;
      },
      onSubmit: async (d) => {
        const r = await run(api.post('/orders', d), (r) => `${r.message} · ${money(r.total_amount)}`);
        if (r.anomaly && r.anomaly.anomaly) toast(`✦ AI: ${r.anomaly.message}`, true);
        (r.auto_purchase_orders || []).forEach((po) => toast(`✦ AI auto-reorder: created PO-${po.order_id} for ${po.quantity} units from ${po.supplier_name} → ${po.warehouse_name}`));
        inventory.splice(0, inventory.length, ...(await api.get('/inventory')));
        reload();
        return r;
      },
    });
  };
  const track = async (id) => {
    const o = await api.get(`/orders/${id}`);
    const steps = ['PLACED', 'SHIPPED', 'DELIVERED'], idx = steps.indexOf(o.status);
    modal.open(`Track order #${o.order_id}`, `
      ${o.status === 'CANCELLED' ? `<div class="form-error">This order was cancelled and its stock returned to ${esc(o.warehouse_name)}.</div>`
        : `<div class="timeline">${steps.map((s, i) => `<div class="step ${i <= idx ? 'done' : ''}">${s}</div>`).join('')}</div>`}
      <dl class="kv" style="margin-top:16px">
        <dt>Customer</dt><dd>${esc(o.customer_name || '—')}</dd><dt>Product</dt><dd>${esc(o.product_name)} <span class="sku">${esc(o.sku)}</span></dd>
        <dt>Quantity</dt><dd>${num(o.quantity)} × ${money(o.price)}</dd><dt>Total</dt><dd>${money(o.total_amount)}</dd>
        <dt>Warehouse</dt><dd>${esc(o.warehouse_name)}, ${esc(o.warehouse_city)}</dd><dt>Ordered on</dt><dd>${fmtDateTime(o.order_date)}</dd>
        <dt>Status</dt><dd>${badge(o.status)}</dd><dt>Paid</dt><dd>${money(o.amount_paid)} of ${money(o.total_amount)}</dd></dl>
      ${o.payments.length ? `<h4 style="margin:18px 0 6px">Payments</h4><div class="stock-list">${o.payments.map((p) => `<div><span>${fmtDateTime(p.payment_date)} · ${esc(p.method)}</span><b>${money(p.amount)}</b></div>`).join('')}</div>` : ''}`);
  };
  const setStatus = async (id, status, msg) => { await run(api.put(`/orders/${id}/status`, { status }), msg); reload(); };
  $('[data-new]').onclick = placeForm;
  onAction(el, {
    track,
    ship: (id) => setStatus(id, 'SHIPPED', `Order #${id} shipped`),
    deliver: (id) => setStatus(id, 'DELIVERED', `Order #${id} delivered`),
    cancel: async (id) => {
      if (await confirmBox(`Cancel order #${id}? The stock will be returned to the warehouse.`, 'Cancel order')) {
        await run(api.post(`/orders/${id}/cancel`), `Order #${id} cancelled · stock restored`);
        inventory.splice(0, inventory.length, ...(await api.get('/inventory'))); reload();
      }
    },
    pay: (id) => paymentForm(table.rows.find((r) => r.order_id === id), reload),
  });
  if (App.params.new) placeForm();
  if (App.params.track) track(Number(App.params.track));
};

function paymentForm(order, after, orders) {
  const due = (o) => Math.max(0, Math.round((o.total_amount - o.amount_paid) * 100) / 100);
  const choices = order ? [order] : orders;
  openForm({
    title: order ? `Record payment · order #${order.order_id}` : 'Record payment', submitLabel: 'Record payment',
    fields: [
      { name: 'order_id', label: 'Order', type: 'select', value: order?.order_id, placeholder: order ? undefined : 'Select unpaid order',
        options: choices.map((o) => ({ value: o.order_id, label: `#${o.order_id} · ${o.customer_name} · ${o.product_name} — due ${money(due(o))}` })) },
      { name: 'amount', label: 'Amount (₹)', type: 'number', step: '0.01', min: 0.01, value: order ? due(order) : '' },
      { name: 'method', label: 'Payment method', type: 'select', options: App.meta.payment_methods.map((m) => ({ value: m, label: m })) },
    ],
    layout: ['order_id', ['amount', 'method']],
    afterRender: (f) => { f.order_id.onchange = () => { const o = choices.find((x) => x.order_id === Number(f.order_id.value)); if (o) f.amount.value = due(o); }; },
    onSubmit: async (d) => { await run(api.post('/payments', d), 'Payment recorded'); after && after(); },
  });
}

// ============================================================ PAYMENTS
Views.payments = async (el, header) => {
  header('Payments', 'Payments recorded against customer orders', `<button class="btn primary" data-new>+ Record Payment</button>`);
  el.innerHTML = `<div class="kpis" data-k></div><div class="panel"><div class="panel-head"><h3>Payment history</h3><div class="toolbar">${searchBox('Search customer, product, method…')}</div></div><div data-t></div></div>`;
  const table = new DataTable($('[data-t]', el), {
    rows: [], searchKeys: ['customer_name', 'product_name', 'method', 'order_id'],
    columns: [
      { key: 'payment_id', label: 'Payment #', render: (r) => `PAY-${r.payment_id}` },
      { key: 'payment_date', label: 'Date', render: (r) => fmtDateTime(r.payment_date) },
      { key: 'order_id', label: 'Order', render: (r) => `<a href="#/orders?track=${r.order_id}">#${r.order_id}</a>` },
      { key: 'customer_name', label: 'Customer' }, { key: 'product_name', label: 'Product' },
      { key: 'method', label: 'Method' }, { key: 'amount', label: 'Amount', num: true, render: (r) => `<b>${money(r.amount)}</b>` },
    ],
    actions: (r) => `<button class="btn sm danger" data-act="del" data-id="${r.payment_id}">Delete</button>`,
  });
  wireSearch(el, table);
  const reload = async () => {
    const rows = await api.get('/payments');
    table.setRows(rows);
    const sum = rows.reduce((s, r) => s + r.amount, 0), by = {};
    rows.forEach((r) => { by[r.method] = (by[r.method] || 0) + r.amount; });
    const topM = Object.entries(by).sort((a, b) => b[1] - a[1])[0];
    $('[data-k]', el).innerHTML = `<div class="panel kpi"><div class="k-label">Total collected</div><div class="k-value">${compactMoney(sum)}</div></div>
      <div class="panel kpi"><div class="k-label">Payments</div><div class="k-value">${num(rows.length)}</div></div>
      <div class="panel kpi"><div class="k-label">Average payment</div><div class="k-value">${money0(rows.length ? sum / rows.length : 0)}</div></div>
      <div class="panel kpi"><div class="k-label">Most used method</div><div class="k-value">${topM ? esc(topM[0]) : '—'}</div></div>`;
  };
  await reload();
  $('[data-new]').onclick = async () => {
    const orders = (await api.get('/orders')).filter((o) => o.status !== 'CANCELLED' && o.amount_paid < o.total_amount - 0.01);
    if (!orders.length) return toast('All orders are fully paid');
    paymentForm(null, reload, orders);
  };
  onAction(el, { del: async (id) => { if (await confirmBox(`Delete payment PAY-${id}?`)) { await run(api.del(`/payments/${id}`), 'Payment deleted'); reload(); } } });
};

// ============================================================ REPORTS
Views.reports = async (el, header) => {
  header('Reports & Analytics', 'Top-selling products, supplier performance, warehouse efficiency, stock summary and sales trends',
    `<button class="btn" data-csv>⭳ Export CSV</button><button class="btn" onclick="window.print()">⎙ Print</button>`);
  const tabs = {
    top: { label: 'Top-selling products', path: '/reports/top-products?limit=20', cols: [
      { key: 'name', label: 'Product', render: (r) => `<span class="strong">${esc(r.name)}</span>` }, { key: 'sku', label: 'SKU', render: (r) => `<span class="sku">${esc(r.sku)}</span>` },
      { key: 'orders', label: 'Orders', num: true }, { key: 'units_sold', label: 'Units sold', num: true, render: (r) => num(r.units_sold) },
      { key: 'revenue', label: 'Revenue', num: true, render: (r) => money0(r.revenue), csv: (r) => r.revenue }],
      chart: (rows) => barList(rows.slice(0, 10), { label: (r) => r.name, value: (r) => r.revenue, fmt: compactMoney }), chartTitle: 'Revenue by product (top 10)' },
    suppliers: { label: 'Supplier performance', path: '/reports/supplier-performance', cols: [
      { key: 'name', label: 'Supplier', render: (r) => `<span class="strong">${esc(r.name)}</span>` }, { key: 'total_orders', label: 'POs', num: true },
      { key: 'completed', label: 'Completed', num: true }, { key: 'pending', label: 'Pending', num: true }, { key: 'cancelled', label: 'Cancelled', num: true },
      { key: 'units_ordered', label: 'Units ordered', num: true, render: (r) => num(r.units_ordered) }, { key: 'units_received', label: 'Units received', num: true, render: (r) => num(r.units_received) },
      { key: 'completion_rate', label: 'Completion rate', num: true, render: (r) => pct(r.completion_rate) },
      { key: 'value_received', label: 'Value received', num: true, render: (r) => money0(r.value_received), csv: (r) => r.value_received }],
      chart: (rows) => barList(rows.filter((r) => r.completion_rate !== null), { label: (r) => r.name, value: (r) => r.completion_rate, fmt: (v) => v + '%',
        color: (r) => (r.completion_rate ?? 0) >= 85 ? '#15803d' : (r.completion_rate ?? 0) >= 60 ? '#d97706' : '#dc2626' }), chartTitle: 'Completion rate (completed ÷ closed POs)' },
    warehouses: { label: 'Warehouse efficiency', path: '/reports/warehouse-efficiency', cols: [
      { key: 'name', label: 'Warehouse', render: (r) => `<span class="strong">${esc(r.name)}</span> <span class="sub">${esc(r.city)}</span>` },
      { key: 'orders_handled', label: 'Orders handled', num: true }, { key: 'orders_delivered', label: 'Delivered', num: true },
      { key: 'delivery_rate', label: 'Delivery rate', num: true, render: (r) => pct(r.delivery_rate) },
      { key: 'units_shipped', label: 'Units shipped', num: true, render: (r) => num(r.units_shipped) }, { key: 'units_received', label: 'Units received', num: true, render: (r) => num(r.units_received) },
      { key: 'stock_on_hand', label: 'Stock on hand', num: true, render: (r) => num(r.stock_on_hand) },
      { key: 'turnover_pct', label: 'Turnover', num: true, render: (r) => pct(r.turnover_pct) },
      { key: 'revenue', label: 'Revenue', num: true, render: (r) => money0(r.revenue), csv: (r) => r.revenue }],
      chart: (rows) => barList(rows, { label: (r) => r.name, value: (r) => r.revenue, fmt: compactMoney }), chartTitle: 'Revenue fulfilled per warehouse' },
    stock: { label: 'Stock summary', path: () => `/reports/stock-summary?threshold=${LOW()}`, cols: [
      { key: 'name', label: 'Product', render: (r) => `<span class="strong">${esc(r.name)}</span>` }, { key: 'sku', label: 'SKU', render: (r) => `<span class="sku">${esc(r.sku)}</span>` },
      { key: 'warehouses', label: 'Warehouses', num: true }, { key: 'total_stock', label: 'Total stock', num: true, render: (r) => qtyCell(r.total_stock) },
      { key: 'price', label: 'Unit price', num: true, render: (r) => money(r.price) }, { key: 'stock_value', label: 'Stock value', num: true, render: (r) => money0(r.stock_value), csv: (r) => r.stock_value },
      { key: 'level', label: 'Level', render: (r) => badge(r.level) }],
      chart: (rows) => barList([...rows].sort((a, b) => b.stock_value - a.stock_value).slice(0, 10), { label: (r) => r.name, value: (r) => r.stock_value, fmt: compactMoney }), chartTitle: 'Highest stock value (top 10)' },
    trend: { label: 'Sales trend', path: '/reports/sales-trend?days=30', cols: [
      { key: 'date', label: 'Date', render: (r) => fmtDate(r.date) }, { key: 'orders', label: 'Orders', num: true },
      { key: 'units', label: 'Units', num: true }, { key: 'revenue', label: 'Revenue', num: true, render: (r) => money0(r.revenue), csv: (r) => r.revenue }],
      chart: (rows) => columnChart(rows, { value: (p) => p.units, label: (p) => p.date.slice(8) + '/' + p.date.slice(5, 7) }), chartTitle: 'Units sold per day · last 30 days' },
  };
  let current = App.params.tab && tabs[App.params.tab] ? App.params.tab : 'top', rows = [];
  el.innerHTML = `<div class="tabs">${Object.entries(tabs).map(([k, t]) => `<button class="tab" data-tab="${k}">${t.label}</button>`).join('')}</div><div data-r></div>`;
  const show = async (k) => {
    current = k; const t = tabs[k];
    $$('[data-tab]', el).forEach((b) => b.classList.toggle('active', b.dataset.tab === k));
    $('[data-r]', el).innerHTML = '<div class="loading">Loading…</div>';
    rows = await api.get(typeof t.path === 'function' ? t.path() : t.path);
    $('[data-r]', el).innerHTML = `<div class="panel"><div class="panel-head"><h3>${t.chartTitle}</h3></div><div class="panel-body">${t.chart(rows)}</div></div>
      <div class="panel mt"><div class="panel-head"><h3>${t.label}</h3><span class="muted">${rows.length} rows · generated ${new Date().toLocaleString('en-IN')}</span></div><div data-t></div></div>`;
    new DataTable($('[data-t]', el), { rows: k === 'trend' ? [...rows].reverse() : rows, columns: t.cols });
  };
  $$('[data-tab]', el).forEach((b) => b.onclick = () => show(b.dataset.tab));
  $('[data-csv]').onclick = () => downloadCSV(`${current}-report.csv`, rows, tabs[current].cols);
  await show(current);
};

// ============================================================ AI INSIGHTS
Views.ai = async (el, header) => {
  header('AI Insights', 'Machine-learning forecasts, stockout predictions, smart reordering, supplier scores and anomaly detection',
    `<button class="btn" data-settings>⚙ AI settings</button>`);
  const s = await api.get('/ai/summary');
  const kpi = (label, value, foot = '', cls = 'ai') => `<div class="panel kpi ${cls}"><div class="k-label">${label}</div><div class="k-value">${value}</div><div class="k-foot">${foot}</div></div>`;
  el.innerHTML = `
    <div class="kpis">
      ${kpi('Forecast demand · next 30 days', `${num(s.forecast_units_30)} units`, `${num(s.forecast_units_7)} units in the next 7 days`)}
      ${kpi('Forecast revenue · next 30 days', compactMoney(s.forecast_revenue_30), 'Predicted from sales trends')}
      ${kpi('Predicted stockouts ≤ 7 days', num(s.critical), `${num(s.warning)} more within 14 days`, s.critical ? 'warn' : 'ai')}
      ${kpi('Smart reorder suggestions', num(s.reorder_count), `${compactMoney(s.reorder_value)} to restock · auto-reorder ${s.settings.auto_reorder ? 'ON' : 'OFF'}`)}
    </div>
    <div class="tabs">
      <button class="tab" data-tab="risk">Stockout prediction</button>
      <button class="tab" data-tab="reorder">Smart reorder</button>
      <button class="tab" data-tab="forecast">Demand forecast</button>
      <button class="tab" data-tab="suppliers">Supplier reliability</button>
      <button class="tab" data-tab="anomalies">Unusual orders${s.anomalies ? ` (${s.anomalies})` : ''}</button>
      <button class="tab" data-tab="how">How the AI works</button>
    </div><div data-body></div>`;
  const body = $('[data-body]', el);
  const tabs = {};

  tabs.risk = async () => {
    const rows = await api.get('/ai/stockout-risk');
    body.innerHTML = `<div class="panel ai-panel"><div class="panel-head"><h3>When will each item run out?</h3>${aiChip('Forecast-based')}
      <div class="toolbar">${searchBox('Search product or warehouse…')}<select data-risk><option value="">All risk levels</option>
      <option value="OUT">Out of stock</option><option value="CRITICAL">Critical (≤ 7 days)</option><option value="WARNING">Warning (≤ 14 days)</option><option value="HEALTHY">Healthy</option></select></div></div><div data-t></div></div>`;
    const sel = $('[data-risk]', body);
    if (App.params.risk) sel.value = App.params.risk;
    const t = new DataTable($('[data-t]', body), {
      rows, searchKeys: ['product_name', 'warehouse_name', 'city', 'sku'], filter: (r) => !sel.value || r.risk === sel.value,
      columns: [
        { key: 'product_name', label: 'Product', render: (r) => `<span class="strong">${esc(r.product_name)}</span>` },
        { key: 'warehouse_name', label: 'Warehouse', render: (r) => `${esc(r.warehouse_name)} <span class="sub">${esc(r.city)}</span>` },
        { key: 'quantity', label: 'In stock', num: true, render: (r) => qtyCell(r.quantity) },
        { key: 'pending_po', label: 'Ordered', num: true, render: (r) => (r.pending_po ? num(r.pending_po) : '—') },
        { key: 'daily_rate', label: 'Sales/day (AI)', num: true },
        { key: 'days_left', label: 'Days left', num: true, render: (r) => `<b>${daysText(r.days_left)}</b>` },
        { key: 'stockout_date', label: 'Runs out on', render: (r) => (r.stockout_date && r.days_left < 365 ? fmtDate(r.stockout_date) : '—') },
        { key: 'risk', label: 'Risk', render: (r) => riskBadge(r.risk) },
      ],
      actions: (r) => (['OUT', 'CRITICAL', 'WARNING'].includes(r.risk)
        ? `<button class="btn sm" data-act="reorder" data-id="${r.inventory_id}">Reorder</button>` : ''),
    });
    wireSearch(body, t); sel.onchange = () => t.render();
    onAction(body, { reorder: (id) => { const r = rows.find((x) => x.inventory_id === id); location.hash = `#/purchase-orders?new=1&product=${r.product_id}&warehouse=${r.warehouse_id}&ai=1`; } });
  };

  tabs.reorder = async () => {
    const rows = await api.get('/ai/reorder-suggestions');
    const settings = await api.get('/ai/settings');
    body.innerHTML = `<div class="ai-box">${aiChip('How suggestions are made')}<div>For every product in every warehouse the AI predicts daily demand, then
      reorders when <b>stock + stock already on order</b> falls below the <b>reorder point</b> = demand during the ${settings.lead_time_days}-day supplier lead time + safety stock
      (${Math.round(settings.service_level * 100)}% service level). The quantity covers ${settings.lead_time_days + settings.cover_days} days, and the most reliable supplier for that product is picked.</div></div>
      <div class="panel ai-panel mt"><div class="panel-head"><h3>Suggested purchase orders</h3><span class="muted">${rows.length} suggestions</span>
      <div class="toolbar"><button class="btn primary" data-apply ${rows.length ? '' : 'disabled'}>Create selected purchase orders</button></div></div><div data-t></div></div>`;
    $('[data-t]', body).innerHTML = rows.length ? `<div class="table-wrap"><table><thead><tr><th><input type="checkbox" data-all checked style="width:auto"></th>
      <th>Product</th><th>Warehouse</th><th class="num">Stock</th><th class="num">Days left</th><th class="num">Reorder point</th><th class="num">Order qty</th><th>Supplier (AI pick)</th><th class="num">Est. cost</th></tr></thead>
      <tbody>${rows.map((r, i) => `<tr title="${esc(r.reason)}"><td><input type="checkbox" data-pick="${i}" checked style="width:auto"></td>
        <td><span class="strong">${esc(r.product_name)}</span><div class="sub" style="white-space:normal;max-width:300px">${esc(r.reason)}</div></td>
        <td>${esc(r.warehouse_name)} <span class="sub">${esc(r.city)}</span></td><td class="num">${qtyCell(r.quantity)}${r.pending_po ? `<div class="sub">+${num(r.pending_po)} on order</div>` : ''}</td>
        <td class="num"><b>${daysText(r.days_left)}</b></td><td class="num">${num(Math.round(r.reorder_point))}</td>
        <td class="num"><input type="number" min="1" value="${r.suggested_qty}" data-qty="${i}" style="width:80px;text-align:right"></td>
        <td>${esc(r.supplier_name || '—')}<div class="sub">score ${r.supplier_score ?? '—'}/100</div></td><td class="num">${money0(r.estimated_cost)}</td></tr>`).join('')}</tbody></table></div>`
      : '<div class="empty">✓ No reorders needed — every warehouse has enough predicted cover.</div>';
    const all = $('[data-all]', body);
    if (all) all.onchange = () => $$('[data-pick]', body).forEach((c) => { c.checked = all.checked; });
    const btn = $('[data-apply]', body);
    if (btn) btn.onclick = async () => {
      const items = $$('[data-pick]', body).filter((c) => c.checked).map((c) => {
        const r = rows[Number(c.dataset.pick)];
        return { product_id: r.product_id, warehouse_id: r.warehouse_id, supplier_id: r.supplier_id, quantity: Number($(`[data-qty="${c.dataset.pick}"]`, body).value) };
      });
      if (!items.length) return toast('Select at least one suggestion', true);
      if (await confirmBox(`Create <b>${items.length}</b> purchase order(s) from the AI suggestions?`, 'Create orders')) {
        await run(api.post('/ai/reorder-suggestions/apply', { items }), (r) => r.message);
        tabs.reorder();
      }
    };
  };

  tabs.forecast = async () => {
    const rows = await api.get('/ai/forecast');
    body.innerHTML = `<div class="panel ai-panel"><div class="panel-head"><h3>Demand forecast</h3>${aiChip('Ridge regression')}
      <div class="toolbar"><select data-prod>${rows.map((r) => `<option value="${r.product_id}">${esc(r.name)}</option>`).join('')}</select></div></div>
      <div class="panel-body" data-chart><div class="loading">Loading…</div></div></div>
      <div class="panel mt"><div class="panel-head"><h3>30-day forecast for every product</h3>${searchBox('Search product…')}</div><div data-t></div></div>`;
    const sel = $('[data-prod]', body);
    const draw = async () => {
      const d = await api.get(`/ai/forecast/${sel.value}`);
      const f = d.forecast;
      $('[data-chart]', body).innerHTML = `${forecastChart(d.history, d.prediction)}
        <div class="mini-stats"><div><b>${f.daily_rate}</b><span>Predicted units / day</span></div><div><b>${num(f.forecast_30)}</b><span>Next 30 days (last 30: ${num(f.last_30_actual)})</span></div>
          <div><b>${badge(f.trend)} ${f.trend_pct > 0 ? '+' : ''}${f.trend_pct}%</b><span>Trend vs last 30 days</span></div><div><b>${badge(f.confidence)}</b><span>Confidence · ${esc(f.method)}</span></div></div>
        <div class="sub" style="margin:14px 0 6px">Where the demand comes from (used to choose warehouses)</div>
        ${barList(d.warehouses, { label: (w) => w.warehouse_name, value: (w) => w.share_pct, fmt: (v) => v + '%', color: () => '#8b5cf6' })}`;
    };
    sel.onchange = draw;
    const t = new DataTable($('[data-t]', body), {
      rows, searchKeys: ['name', 'sku'],
      columns: [
        { key: 'name', label: 'Product', render: (r) => `<span class="strong">${esc(r.name)}</span>` },
        { key: 'daily_rate', label: 'Units/day', num: true },
        { key: 'last_30_actual', label: 'Last 30 days', num: true },
        { key: 'forecast_30', label: 'Next 30 days (AI)', num: true, render: (r) => `<b>${num(Math.round(r.forecast_30))}</b>` },
        { key: 'trend_pct', label: 'Trend', render: (r) => `${badge(r.trend)} <span class="sub">${r.trend_pct > 0 ? '+' : ''}${r.trend_pct}%</span>` },
        { key: 'forecast_revenue_30', label: 'Forecast revenue', num: true, render: (r) => money0(r.forecast_revenue_30) },
        { key: 'total_stock', label: 'Stock', num: true },
        { key: 'days_left', label: 'Stock lasts', num: true, render: (r) => daysText(r.days_left) },
        { key: 'confidence', label: 'Confidence', render: (r) => badge(r.confidence) },
      ],
      actions: (r) => `<button class="btn sm" data-act="chart" data-id="${r.product_id}">Chart</button>`,
    });
    wireSearch(body, t);
    onAction(body, { chart: (id) => { sel.value = id; draw(); window.scrollTo({ top: 0, behavior: 'smooth' }); } });
    await draw();
  };

  tabs.suppliers = async () => {
    const rows = await api.get('/ai/supplier-scores');
    body.innerHTML = `<div class="panel ai-panel"><div class="panel-head"><h3>Supplier reliability score</h3>${aiChip('0–100')}<span class="muted">60% completion rate · 25% fill rate · 15% volume, smoothed for suppliers with little history</span></div><div data-t></div></div>`;
    new DataTable($('[data-t]', body), {
      rows, columns: [
        { key: 'name', label: 'Supplier', render: (r) => `<span class="strong">${esc(r.name)}</span>` },
        { key: 'score', label: 'Score', render: (r) => `<span class="score"><b>${r.score}</b><span class="bar-track"><span class="bar-fill" style="display:block;width:${r.score}%;background:${r.score >= 85 ? '#15803d' : r.score >= 70 ? '#d97706' : '#dc2626'}"></span></span></span>` },
        { key: 'grade', label: 'Grade', render: (r) => badge(r.grade) },
        { key: 'completed', label: 'Completed', num: true }, { key: 'cancelled', label: 'Cancelled', num: true }, { key: 'pending', label: 'Pending', num: true },
        { key: 'completion_rate', label: 'Completion', num: true, render: (r) => pct(r.completion_rate) },
        { key: 'insight', label: 'AI insight', render: (r) => `<span class="sub" style="color:var(--ink-2)">${esc(r.insight)}</span>` },
      ],
    });
  };

  tabs.anomalies = async () => {
    const rows = await api.get('/ai/anomalies');
    body.innerHTML = `<div class="ai-box">${aiChip('Anomaly detection')}<div>Each order in the last 30 days is compared with that product's order history using a
      robust z-score (median and median absolute deviation). Orders scoring above 3.5 and larger than both twice the typical order and the 95th percentile are flagged.
      New orders are checked the same way before they are placed.</div></div>
      <div class="panel mt"><div class="panel-head"><h3>Unusual orders · last 30 days</h3></div><div data-t></div></div>`;
    new DataTable($('[data-t]', body), {
      rows, empty: 'No unusual orders detected',
      columns: [
        { key: 'order_id', label: 'Order', render: (r) => `<a href="#/orders?track=${r.order_id}">#${r.order_id}</a>` },
        { key: 'order_date', label: 'Date', render: (r) => fmtDateTime(r.order_date) },
        { key: 'product_name', label: 'Product' }, { key: 'warehouse_name', label: 'Warehouse' },
        { key: 'quantity', label: 'Qty', num: true, render: (r) => `<b style="color:var(--red)">${num(r.quantity)}</b>` },
        { key: 'typical', label: 'Typical qty', num: true },
        { key: 'score', label: 'Anomaly score', num: true },
        { key: 'status', label: 'Status', render: (r) => badge(r.status) },
      ],
    });
  };

  tabs.how = async () => {
    const card = (t, d) => `<div class="panel"><div class="panel-head"><h3>${t}</h3></div><div class="panel-body" style="line-height:1.55;color:var(--ink-2)">${d}</div></div>`;
    body.innerHTML = `<div class="grid g2e">
      ${card('1 · Demand forecasting', 'For each product, daily units sold over the last 120 days are fitted with a <b>Ridge regression</b> (scikit-learn) on a trend term and a weekly pattern (sin/cos of weekday). Recent days get more weight (0.98<sup>age</sup>). The prediction is blended 70/30 with the 4-week average so sparse products stay stable. Unusual spikes (such as one bulk order) are capped before training so they do not distort the forecast. Products with too little history fall back to their average.')}
      ${card('2 · Stockout prediction', 'Each warehouse’s share of a product’s demand is learned from where past orders were fulfilled (Laplace smoothed). <b>Days left = stock ÷ (forecast units/day × warehouse share)</b>. ≤ 7 days is critical, ≤ 14 days a warning.')}
      ${card('3 · Smart reorder & auto-reorder', '<b>Reorder point</b> = demand during the lead time + safety stock (z × σ × √lead time). When stock plus pending purchase orders falls below it, an order covering lead time + cover days is suggested. With auto-reorder ON, placing a customer order that crosses the reorder point automatically raises a PENDING purchase order.')}
      ${card('4 · Supplier reliability', 'Score = 60% completion rate + 25% fill rate + 15% order volume. Rates are smoothed (Bayesian / Laplace) so a supplier with one order is not scored 0 or 100. Reorders pick the best-scoring supplier that has supplied the product, or its category.')}
      ${card('5 · Anomaly detection', 'Robust z-score = 0.6745 × (qty − median) ÷ MAD of that product’s past order quantities. Unusual orders are flagged in the order form before saving and listed here.')}
      ${card('6 · AI warehouse selection', 'Instead of just “most stock”, the order ships from the warehouse that keeps the <b>most days of cover after shipping</b> (remaining stock ÷ that warehouse’s predicted demand). If none can ship alone, the order is split, starting with warehouses holding the most stock beyond next week’s predicted demand.')}
    </div>`;
  };

  const show = async (k) => {
    $$('[data-tab]', el).forEach((b) => b.classList.toggle('active', b.dataset.tab === k));
    body.innerHTML = '<div class="loading">Loading…</div>';
    body.onclick = null;
    await tabs[k]();
  };
  $$('[data-tab]', el).forEach((b) => b.onclick = () => show(b.dataset.tab));
  $('[data-settings]').onclick = async () => {
    const st = await api.get('/ai/settings');
    openForm({
      title: 'AI settings', submitLabel: 'Save settings',
      intro: `<label class="toggle" style="margin-bottom:14px"><input type="checkbox" name="auto_reorder" ${st.auto_reorder ? 'checked' : ''}> Auto-reorder — automatically create a PENDING purchase order when a customer order drops stock below the AI reorder point</label>`,
      fields: [
        { name: 'lead_time_days', label: 'Supplier lead time (days)', type: 'number', min: 1, value: st.lead_time_days },
        { name: 'cover_days', label: 'Extra days of stock to order', type: 'number', min: 7, value: st.cover_days },
        { name: 'service_level', label: 'Service level (safety stock)', type: 'select', value: st.service_level,
          options: [0.9, 0.95, 0.98, 0.99].map((v) => ({ value: v, label: `${v * 100}% — ${v >= 0.98 ? 'more safety stock' : v === 0.95 ? 'balanced' : 'less safety stock'}` })) },
      ],
      layout: [['lead_time_days', 'cover_days'], 'service_level'],
      onSubmit: async (d) => {
        d.auto_reorder = !!d.auto_reorder;
        await run(api.put('/ai/settings', d), 'AI settings saved');
        App.route();
      },
    });
  };
  await show(App.params.tab && tabs[App.params.tab] ? App.params.tab : 'risk');
};
