// Presentation tier -> Application tier: every call goes through the REST API.
const api = {
  async request(method, path, data) {
    const opts = { method, headers: {} };
    if (data !== undefined) {
      opts.headers['Content-Type'] = 'application/json';
      opts.body = JSON.stringify(data);
    }
    let res;
    try {
      res = await fetch(`${window.API_BASE}/api${path}`, opts);
    } catch (e) {
      throw new Error('Cannot reach the backend server. Is `python app.py` running?');
    }
    const json = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(json.error || `Request failed (${res.status})`);
    return json;
  },
  get: (p) => api.request('GET', p),
  post: (p, d = {}) => api.request('POST', p, d),
  put: (p, d = {}) => api.request('PUT', p, d),
  del: (p) => api.request('DELETE', p),
};
