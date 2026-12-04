// Address of the backend (application tier).
// - Served by the backend itself, on any port (localhost:5000, PORT=8080, Render, Vercel…)
//                                                                     -> same server, so '' is used.
// - Opened by double-clicking index.html (file://) or from VS Code Live Server
//   (localhost:5500 / 5501), which only serve files                    -> talks to http://localhost:5000.
// Set window.API_BASE before this script to override (an empty string is respected).
(function () {
  const DEFAULT_BACKEND = 'http://localhost:5000';
  const isLocalHost = ['localhost', '127.0.0.1'].includes(location.hostname);
  const staticDevServer = isLocalHost && ['5500', '5501'].includes(location.port);
  window.API_BASE = window.API_BASE ?? (location.protocol === 'file:' || staticDevServer ? DEFAULT_BACKEND : '');
})();
