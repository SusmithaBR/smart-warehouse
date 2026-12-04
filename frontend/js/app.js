// Hash router + app bootstrap.
const App = {
  threshold: 20,
  params: {},
  meta: { payment_methods: ['UPI', 'Credit Card', 'Debit Card', 'Net Banking', 'Cash'] },

  async refreshBadge() {
    try {
      const low = await api.get(`/inventory/low-stock?threshold=${App.threshold}`);
      $('#lowBadge').textContent = low.length || '';
      $('#lowBadge').title = `${low.length} items below ${App.threshold} units`;
    } catch (_) { /* ignore */ }
    try {
      const s = await api.get('/ai/summary');
      $('#aiBadge').textContent = s.critical || '';
      $('#aiBadge').title = `${s.critical} items predicted to run out within 7 days`;
    } catch (_) { /* ignore */ }
  },

  setHeader(title, sub = '', actions = '') {
    $('#pageTitle').textContent = title;
    $('#pageSub').textContent = sub;
    $('#pageActions').innerHTML = actions;
    document.title = `${title} · Smart Warehouse`;
  },

  async route() {
    const [path, query = ''] = (location.hash.replace(/^#\/?/, '') || 'dashboard').split('?');
    const name = Views[path] ? path : 'dashboard';
    App.params = Object.fromEntries(new URLSearchParams(query));
    $$('#nav a').forEach((a) => a.classList.toggle('active', a.dataset.view === name));
    $('#sidebar').classList.remove('open');
    modal.close();
    const el = $('#view');
    el.onclick = null;
    el.innerHTML = '<div class="loading">Loading…</div>';
    try {
      await Views[name](el, App.setHeader);
    } catch (e) {
      el.innerHTML = `<div class="panel empty"><b>Could not load this page.</b><br>${esc(e.message)}</div>`;
    }
  },

  async init() {
    try {
      App.meta = await api.get('/meta');
      App.threshold = App.meta.low_stock_threshold;
      $('#dbEngine').textContent = App.meta.database;
    } catch (e) {
      $('#dbEngine').textContent = 'offline';
      toast(e.message, true);
    }
    $('#menuBtn').onclick = () => $('#sidebar').classList.toggle('open');
    window.addEventListener('hashchange', App.route);
    App.route();
    App.refreshBadge();
  },
};

App.init();
