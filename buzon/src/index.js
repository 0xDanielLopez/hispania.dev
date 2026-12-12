// Entry of the suggestion-box Worker. The web is static (GitHub Pages and the assets Worker), so the API lives here
// and answers with CORS for the two addresses of the site. buzon.js is the canonical module, copied as is.
import { buzon, API_NO_EXISTE } from './buzon.js';

const ORIGENES = 'https://0xdaniellopez.github.io,https://spain-strategy-map-web.daniel-l-pez.workers.dev';

function lista(env) {
  const v = typeof env.ALLOWED_ORIGINS === 'string' && env.ALLOWED_ORIGINS.trim() ? env.ALLOWED_ORIGINS : ORIGENES;
  return v.split(',').map(s => s.trim()).filter(Boolean);
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (url.pathname !== '/api/sugerencias') return API_NO_EXISTE();
    const permitidos = lista(env);
    const origen = request.headers.get('Origin');
    const ok = origen && permitidos.includes(origen);
    if (request.method === 'OPTIONS') {
      const h = new Headers({
        'Access-Control-Allow-Methods': 'POST, OPTIONS',
        'Access-Control-Allow-Headers': 'content-type',
        'Access-Control-Max-Age': '86400',
        'Vary': 'Origin',
      });
      if (ok) h.set('Access-Control-Allow-Origin', origen);
      return new Response(null, { status: 204, headers: h });
    }
    const r = await buzon(request, env, { origen: permitidos.join(','), idiomas: ['es'], conFuente: true });
    const h = new Headers(r.headers);
    if (ok) h.set('Access-Control-Allow-Origin', origen);
    h.append('Vary', 'Origin');
    return new Response(r.body, { status: r.status, headers: h });
  },
};
