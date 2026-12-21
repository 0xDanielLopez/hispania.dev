// Download relay of the weekly data refresh (.github/workflows/datos.yml, tools/fuentes_semanal.py).
// Four official servers refuse GitHub's runners (checked 20-12-2026: they answer from other networks in Spain,
// Germany and the United States), so on the runner the pipeline asks them through this Worker
// (pipeline/core/fetch.py, RELAY_HOSTS): GET or HEAD /api/descarga?url=<https address> with
// "Authorization: Bearer <DESCARGA_TOKEN>". Only the hosts in HOSTS and only https; a redirect is followed only while
// it stays inside HOSTS. Anything else: 401, 403, 400 or 405, and nothing is fetched. Not for browsers: no CORS.

export const HOSTS = ['sede.sepe.gob.es', 'datos.juntadeandalucia.es', 'www.dgt.es', 'www.catastro.hacienda.gob.es'];
const MAX_HOPS = 5;
const PASS_UP = ['Accept', 'Range', 'User-Agent'];
const PASS_DOWN = ['Content-Type', 'Last-Modified', 'ETag', 'Content-Range', 'Accept-Ranges'];

const plain = (status, text, extra = {}) =>
  new Response(text + '\n', { status, headers: { 'Content-Type': 'text/plain; charset=utf-8', 'Cache-Control': 'no-store', ...extra } });

// Same length and same bytes, in a time that does not depend on where they differ.
export function sameSecret(a, b) {
  const x = new TextEncoder().encode(a), y = new TextEncoder().encode(b);
  let diff = x.length ^ y.length;
  for (let i = 0; i < Math.max(x.length, y.length); i++) diff |= (x[i] ?? 0) ^ (y[i] ?? 0);
  return diff === 0;
}

export function allowed(target) {
  return target.protocol === 'https:' && HOSTS.includes(target.hostname) && !target.username && !target.password && !target.port;
}

export async function relay(request, env, fetcher = fetch) {
  const url = new URL(request.url);
  if (url.pathname !== '/api/descarga') return plain(404, 'not found');
  if (request.method !== 'GET' && request.method !== 'HEAD') return plain(405, 'method not allowed', { Allow: 'GET, HEAD' });
  const token = typeof env.DESCARGA_TOKEN === 'string' ? env.DESCARGA_TOKEN : '';
  if (token.length < 32 || !sameSecret(request.headers.get('Authorization') || '', 'Bearer ' + token)) return plain(401, 'unauthorized');
  let target;
  try { target = new URL(url.searchParams.get('url') || ''); } catch { return plain(400, 'bad url'); }
  const headers = {};
  for (const h of PASS_UP) if (request.headers.get(h)) headers[h] = request.headers.get(h);
  for (let hop = 0; hop <= MAX_HOPS; hop++) {
    if (!allowed(target)) return plain(403, 'host not allowed');
    let r;
    try {
      // cache: 'no-store': never an edge copy of last week's file
      r = await fetcher(target.toString(), { method: request.method, headers, redirect: 'manual', cache: 'no-store' });
    } catch (e) {
      return plain(502, 'upstream unreachable');
    }
    const loc = r.headers.get('Location');
    if ([301, 302, 303, 307, 308].includes(r.status) && loc) {
      try { target = new URL(loc, target); } catch { return plain(502, 'bad redirect'); }
      continue;
    }
    const out = new Headers({ 'Cache-Control': 'no-store' });
    for (const h of PASS_DOWN) if (r.headers.get(h)) out.set(h, r.headers.get(h));
    // Content-Length is not copied (the body may arrive decompressed); the runtime sets it when it knows the length
    const empty = request.method === 'HEAD' || [204, 205, 304].includes(r.status);
    return new Response(empty ? null : r.body, { status: r.status, headers: out });
  }
  return plain(508, 'too many redirects');
}

export default { fetch: (request, env) => relay(request, env) };
