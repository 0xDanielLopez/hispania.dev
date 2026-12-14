// buzon v1: receptor comun de sugerencias de lectores (POST /api/sugerencias, mismo origen).
// Copia canonica: ~/claude-sync/scripts/buzon/worker.js (se copia tal cual a cada web; no editar la copia de la web).
// Puerto del Worker de WikiTitanic (08-12): limite por IP sin guardarla, Turnstile en servidor (hostname + accion),
// honeypot, cuerpo maximo 32 KB, idempotencia por idem, interruptor SUGERENCIAS_ABIERTAS. Sin IP, cabeceras ni email.
// Uso: import { buzon } from './buzon.js';  (cfg.origen admite 'https://a,https://b'; el CORS, si hace falta, lo pone quien llama)
//      if (url.pathname === '/api/sugerencias') return buzon(request, env, { origen: 'https://web.tld', idiomas: ['es'], conFuente: true });

const MAX_CUERPO = 32 * 1024;
const LIM = { texto: 4000, fuente: 1000, token: 2048 };
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const PAGINA = /^\/[A-Za-z0-9\/._~-]{0,199}$/; // solo la ruta, con caracteres de URL: nada de texto libre
const TIPOS = ['idea', 'error', 'otro'];

function json(obj, status = 200, extra = {}) {
  return new Response(JSON.stringify(obj), {
    status,
    headers: { 'content-type': 'application/json; charset=utf-8', 'cache-control': 'no-store', 'x-content-type-options': 'nosniff', ...extra },
  });
}
const error = (status, codigo, extra) => json({ ok: false, error: codigo }, status, extra);

function origenesPermitidos(env, cfg) {
  const v = typeof env.ALLOWED_ORIGINS === 'string' && env.ALLOWED_ORIGINS.trim() ? env.ALLOWED_ORIGINS : cfg.origen;
  return v.split(',').map(s => s.trim()).filter(Boolean);
}

// Lee el cuerpo con tope real: corta en cuanto se pasa, sin fiarse de Content-Length.
async function leerCuerpo(request) {
  const cl = request.headers.get('content-length');
  if (cl && Number(cl) > MAX_CUERPO) return null;
  if (!request.body) return '';
  const lector = request.body.getReader();
  const trozos = [];
  let total = 0;
  for (;;) {
    const { done, value } = await lector.read();
    if (done) break;
    total += value.byteLength;
    if (total > MAX_CUERPO) { try { await lector.cancel(); } catch (e) { /* nada */ } return null; }
    trozos.push(value);
  }
  const todo = new Uint8Array(total);
  let o = 0;
  for (const t of trozos) { todo.set(t, o); o += t.byteLength; }
  return new TextDecoder('utf-8', { fatal: false }).decode(todo);
}

const texto = (v, min, max) => typeof v === 'string' && v.trim().length >= min && v.length <= max;

async function turnstile(env, cfg, token, request) {
  try {
    if (!env.TURNSTILE_SECRET) return false; // sin secreto, falla cerrado
    const fd = new FormData();
    fd.append('secret', env.TURNSTILE_SECRET);
    fd.append('response', token);
    const ip = request.headers.get('CF-Connecting-IP');
    if (ip) fd.append('remoteip', ip); // solo viaja a Cloudflare para validar; no se guarda
    const r = await fetch('https://challenges.cloudflare.com/turnstile/v0/siteverify', { method: 'POST', body: fd });
    if (!r.ok) return false;
    const d = await r.json();
    if (!d.success) return false;
    // Atajo SOLO de desarrollo (las claves de prueba devuelven hostname example.com): exige las dos variables, que solo
    // existen en .dev.vars. En produccion no hay ninguna de las dos.
    if (env.TURNSTILE_SALTAR_RECLAMOS === '1' && env.ENTORNO === 'desarrollo') return true;
    // cfg.origen puede ser una lista separada por comas (web publicada en dos direcciones): vale cualquiera de sus hosts.
    const hosts = String(cfg.origen).split(',').map(s => new URL(s.trim()).hostname);
    return hosts.includes(d.hostname) && d.action === 'sugerencia';
  } catch (e) {
    return false;
  }
}

async function recibir(request, env, cfg) {
  if (request.method !== 'POST') return error(405, 'metodo', { allow: 'POST' });
  if (env.SUGERENCIAS_ABIERTAS !== '1') return error(503, 'cerrado');
  if (!env.DB) return error(503, 'cerrado');
  const origen = request.headers.get('Origin');
  if (!origen || !origenesPermitidos(env, cfg).includes(origen)) return error(403, 'origen');
  const tipoCt = (request.headers.get('content-type') || '').split(';')[0].trim().toLowerCase();
  if (tipoCt !== 'application/json') return error(415, 'tipo');

  if (env.LIMITADOR) { // la clave solo vive en el binding, no se guarda
    const { success } = await env.LIMITADOR.limit({ key: request.headers.get('CF-Connecting-IP') || 'sin-ip' });
    if (!success) return error(429, 'limite', { 'retry-after': '60' });
  } else if (env.ENTORNO !== 'desarrollo') {
    return error(503, 'cerrado'); // sin limitador no hay tope por IP: fuera de desarrollo se cierra, nunca sin limite
  }

  const crudo = await leerCuerpo(request);
  if (crudo === null) return error(413, 'cuerpo_grande');
  let b;
  try { b = JSON.parse(crudo); } catch (e) { return error(400, 'json'); }
  if (!b || typeof b !== 'object' || Array.isArray(b)) return error(400, 'json');

  if (b.web !== undefined && b.web !== '') return json({ ok: true, id: 0 }); // honeypot: responde bien y no guarda

  if (typeof b.pagina !== 'string' || !PAGINA.test(b.pagina)) return error(400, 'pagina');
  if (!TIPOS.includes(b.tipo)) return error(400, 'tipo_sugerencia');
  if (!(cfg.idiomas || []).includes(b.idioma)) return error(400, 'idioma');
  if (!texto(b.texto, 1, LIM.texto)) return error(400, 'texto');
  const fuente = typeof b.fuente === 'string' ? b.fuente.trim() : '';
  if (b.fuente !== undefined && b.fuente !== null && typeof b.fuente !== 'string') return error(400, 'fuente');
  if (fuente.length > LIM.fuente || (fuente && !cfg.conFuente)) return error(400, 'fuente');
  if (typeof b.idem !== 'string' || !UUID.test(b.idem)) return error(400, 'idem');
  if (typeof b.token !== 'string' || !b.token || b.token.length > LIM.token) return error(400, 'token');

  const idem = b.idem.toLowerCase();
  // Reintento del mismo formulario: mismo id, sin gastar otro token (el de Turnstile es de un solo uso).
  const previa = await env.DB.prepare('SELECT id FROM sugerencias WHERE idem = ?1').bind(idem).first();
  if (previa) return json({ ok: true, id: previa.id });

  if (!(await turnstile(env, cfg, b.token, request))) return error(403, 'turnstile');

  const ahora = new Date().toISOString();
  await env.DB.prepare(
    'INSERT INTO sugerencias (idem, pagina, tipo, idioma, texto, fuente, creada) VALUES (?1, ?2, ?3, ?4, ?5, ?6, ?7) ON CONFLICT(idem) DO NOTHING'
  ).bind(idem, b.pagina, b.tipo, b.idioma, b.texto.trim(), fuente || null, ahora).run();
  const fila = await env.DB.prepare('SELECT id FROM sugerencias WHERE idem = ?1').bind(idem).first();
  if (!fila) return error(500, 'interno');
  return json({ ok: true, id: fila.id });
}

export async function buzon(request, env, cfg) {
  try { return await recibir(request, env, cfg); } catch (e) { return error(500, 'interno'); }
}
export const API_NO_EXISTE = () => error(404, 'no_existe');

// Borrado por antiguedad (privacidad: las sugerencias se guardan N dias). 'creada' es ISO UTC (toISOString): comparar el
// texto ordena igual que las fechas. Lo llama el cron del Worker (scheduled). Devuelve cuantas filas borro.
export async function purgar(env, dias) {
  const n = Number(dias);
  if (!Number.isInteger(n) || n < 1) throw new Error('dias');
  const corte = new Date(Date.now() - n * 864e5).toISOString();
  const r = await env.DB.prepare('DELETE FROM sugerencias WHERE creada < ?1').bind(corte).run();
  if (!r || r.success === false) throw new Error('purga'); // el cron queda como fallido, no como hecho
  const borradas = (r.meta && r.meta.changes) || 0;
  console.log(JSON.stringify({ buzon_purga: borradas, dias: n })); // solo la cifra, nunca el contenido
  return borradas;
}
