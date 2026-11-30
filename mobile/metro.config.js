const { getDefaultConfig } = require('expo/metro-config');
const https = require('https');

const config = getDefaultConfig(__dirname);

// Dev only: the browser blocks calls from localhost to compass.codeonto.com (no CORS headers), so the web preview calls
// /api on this dev server, which forwards it to the real backend. Phones (Expo Go) call the backend directly.
const TARGET = process.env.DEV_PROXY_TARGET || 'compass.codeonto.com';
config.server = {
  ...config.server,
  enhanceMiddleware: (metroMiddleware) => (req, res, next) => {
    if (!req.url.startsWith('/api/')) return metroMiddleware(req, res, next);
    const headers = { ...req.headers, host: TARGET };
    delete headers.origin;
    delete headers.referer;
    const up = https.request({ host: TARGET, path: req.url, method: req.method, headers }, (r) => {
      res.writeHead(r.statusCode || 502, r.headers);
      r.pipe(res);
    });
    up.on('error', () => { res.statusCode = 502; res.end('proxy error'); });
    req.pipe(up);
  },
};

module.exports = config;
