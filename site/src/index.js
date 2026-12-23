// Worker of the web: it only answers hispania.dev/municipio/<name>, the address of its own that some municipalities have (web/simple/direcciones.js, trial of
// 23-12-2026). Every file of web/ is served by the static assets without running this (wrangler.jsonc). It takes municipio.html and the figures of the province from
// those same assets and writes in the page what tells it apart: title, description, canonical, figures. The script of the page then draws the card as always.
// If anything fails it answers 503, so a search engine comes back later instead of taking the error for the page, and the reader goes to the card at its usual address.
import { DIR } from '../../web/simple/direcciones.js';
import { pageOf } from './ficha.js';

const BY_SLUG = Object.fromEntries(Object.entries(DIR).map(([code, slug]) => [slug, code]));

export default {
  async fetch(request, env) {
    const url = new URL(request.url), m = /^\/municipio\/([a-z0-9-]+)(\/?)$/.exec(url.pathname), code = m && Object.hasOwn(BY_SLUG, m[1]) ? BY_SLUG[m[1]] : null;
    if (!code) return env.ASSETS.fetch(request); // not one of ours: the 404 of the assets
    if (m[2]) return Response.redirect(`${url.origin}/municipio/${m[1]}${url.search}`, 301);
    if (request.method !== 'GET' && request.method !== 'HEAD') return new Response('Method not allowed', { status: 405, headers: { allow: 'GET, HEAD' } });
    try {
      const [page, data] = await Promise.all([env.ASSETS.fetch(new URL('/municipio.html', url)), env.ASSETS.fetch(new URL(`/data/ficha/${code.slice(0, 2)}.json`, url))]);
      const t = page.ok && data.ok ? pageOf(code, await data.json()) : null;
      if (!t) throw new Error(`municipio.html ${page.status}, province ${data.status}`);
      const body = await write(page, code, t, url).text(); // whole before the 200: a failure half way would send a page cut short
      return new Response(body, { status: 200, headers: headersOf(page) });
    } catch (e) {
      console.error('municipio', code, e.message);
      const card = `/municipio.html#m=${code}`;
      return new Response(`<!doctype html><html lang="es"><meta charset="utf-8"><title>hispania.dev</title><script>location.replace('${card}')</script><p><a href="${card}">Abrir la ficha</a></p>`,
        { status: 503, headers: { 'content-type': 'text/html; charset=utf-8', 'cache-control': 'no-store', 'retry-after': '600' } });
    }
  },
};

function headersOf(page) {
  const headers = new Headers(page.headers);
  for (const h of ['etag', 'last-modified', 'content-length']) headers.delete(h); // they are those of municipio.html
  return headers;
}

function write(page, code, t, url) {
  const attr = (name, value) => ({ element(e) { e.setAttribute(name, value); } });
  return new HTMLRewriter()
    .on('html', attr('data-m', code)) // what simple.js reads when the hash carries no municipality
    .on('head', { element(e) { e.prepend('<base href="/">', { html: true }); } }) // the page uses relative addresses
    .on('title', { element(e) { e.setInnerContent(t.title); } })
    .on('meta[name="description"],meta[property="og:description"],meta[name="twitter:description"]', attr('content', t.description))
    .on('meta[property="og:title"],meta[name="twitter:title"]', attr('content', t.title))
    .on('meta[property="og:url"]', attr('content', t.url))
    .on('link[rel="canonical"]', attr('href', t.url))
    .on('script[type="application/ld+json"]', { element(e) { e.setInnerContent(t.ld, { html: true }); } })
    .on('a.skip', attr('href', url.pathname + url.search + '#app')) // with <base>, a bare #app would go to the front page
    .on('a[data-mhref]', { element(e) { e.setAttribute('href', e.getAttribute('data-mhref').replace('{m}', code)); } })
    .on('.seo-intro', { element(e) { e.setInnerContent(t.html, { html: true }); } })
    .transform(page);
}
