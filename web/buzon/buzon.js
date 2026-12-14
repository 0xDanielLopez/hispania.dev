// Buzon de sugerencias comun (pentaquiz, hackstories, quehagoahora). Envia a /api/sugerencias del MISMO origen.
// Configuracion en el propio <script>: data-web, data-variante (a|b|c), data-sitekey, data-fuente="si",
// data-ancla (selector: tras el va el boton de A o la tarjeta de C), data-pie (selector del pie), data-api (URL), data-demo="1" (maqueta).
// Sin datos personales: ni email, ni ficheros, ni cookies. Turnstile se carga solo al abrir el formulario.
(() => {
  'use strict';
  const S = document.currentScript;
  const C = (S && S.dataset) || {};
  const WEB = C.web || '';
  const VAR = (C.variante || 'a').toLowerCase();
  const DEMO = C.demo === '1';
  const CON_FUENTE = C.fuente === 'si';
  const API = C.api || '/api/sugerencias'; // data-api: otra direccion (web estatica sin Worker propio, con CORS)
  const TS_URL = 'https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit';
  const SITEKEY = /^(localhost|127\.0\.0\.1)$/.test(location.hostname) ? '1x00000000000000000000AA' : (C.sitekey || '');
  const LANG = (document.documentElement.lang || 'es').slice(0, 2).toLowerCase();

  const T = {
    es: {
      buzon: 'Buzón de sugerencias', fab: 'Sugerencias', titulo: 'Sugerencias',
      tipos: [['idea', 'Idea'], ['error', 'Algo está mal'], ['otro', 'Otra cosa']],
      tipoL: '¿Qué es?', textoL: '¿Qué mejorarías?', fuenteL: 'Enlace o fuente (opcional)',
      fuenteA: 'Si corriges un dato, dinos dónde lo has visto.', pagina: 'Página',
      aviso: 'No escribas datos personales. Lo leemos a mano, con ayuda de una IA.',
      enviar: 'Enviar', enviando: 'Enviando...', cerrar: 'Cerrar',
      okH: 'Recibida, gracias', okP: n => 'Es la sugerencia número ' + n + '. Las leemos todas; si encaja, la web cambia.',
      falta: 'Cuéntanos qué mejorarías.', espera: 'Espera un momento a que termine la comprobación antirrobots y pulsa de nuevo.',
      tsKo: 'No se pudo hacer la comprobación antirrobots. Recarga la página e inténtalo de nuevo.',
      tsRed: 'No se pudo cargar la comprobación antirrobots. Revisa tu conexión.',
      e429: 'Has enviado muchas seguidas. Espera un minuto.', e413: 'El texto es demasiado largo.',
      e503: 'El buzón está cerrado ahora mismo.', e403: 'No pasó la comprobación antirrobots. Inténtalo de nuevo.',
      e400: 'Falta algo o algo no es válido.', eX: 'No se pudo enviar. Inténtalo de nuevo en un rato.',
      eRed: 'No hay conexión con el servidor.', sigue: ' Tu texto sigue aquí.',
      demoTs: 'Comprobación antirrobots de Cloudflare',
    },
    en: {
      buzon: 'Suggestion box', fab: 'Suggestions', titulo: 'Suggestions',
      tipos: [['idea', 'Idea'], ['error', 'Something is wrong'], ['otro', 'Other']],
      tipoL: 'What is it?', textoL: 'What would you improve?', fuenteL: 'Link or source (optional)',
      fuenteA: 'If you correct a fact, tell us where you saw it.', pagina: 'Page',
      aviso: 'Do not write personal data. We read every message by hand, with help from an AI.',
      enviar: 'Send', enviando: 'Sending...', cerrar: 'Close',
      okH: 'Received, thank you', okP: n => 'It is suggestion number ' + n + '. We read all of them; if it fits, the site changes.',
      falta: 'Tell us what you would improve.', espera: 'Wait a moment for the bot check to finish, then send again.',
      tsKo: 'The bot check failed. Reload the page and try again.',
      tsRed: 'The bot check did not load. Check your connection.',
      e429: 'You sent many in a row. Wait one minute.', e413: 'The text is too long.',
      e503: 'The suggestion box is closed right now.', e403: 'The bot check did not pass. Try again.',
      e400: 'Something is missing or not valid.', eX: 'It was not sent. Try again later.',
      eRed: 'No connection to the server.', sigue: ' Your text is still here.',
      demoTs: 'Cloudflare bot check',
    },
    ko: {
      buzon: '제안함', fab: '제안', titulo: '제안',
      tipos: [['idea', '아이디어'], ['error', '오류'], ['otro', '기타']],
      tipoL: '종류', textoL: '무엇을 개선하면 좋을까요?', fuenteL: '링크 또는 출처 (선택)',
      fuenteA: '정보를 바로잡는 경우 어디에서 봤는지 알려 주세요.', pagina: '페이지',
      aviso: '개인정보는 적지 마세요. 모든 메시지는 AI의 도움을 받아 사람이 직접 읽습니다.',
      enviar: '보내기', enviando: '보내는 중...', cerrar: '닫기',
      okH: '받았습니다. 감사합니다', okP: n => n + '번째 제안입니다. 모두 읽고, 적합하면 사이트에 반영합니다.',
      falta: '개선할 점을 적어 주세요.', espera: '봇 확인이 끝날 때까지 잠시 기다린 후 다시 보내 주세요.',
      tsKo: '봇 확인에 실패했습니다. 페이지를 새로고침한 후 다시 시도하세요.',
      tsRed: '봇 확인을 불러오지 못했습니다. 연결을 확인하세요.',
      e429: '너무 많이 보냈습니다. 1분 기다려 주세요.', e413: '글이 너무 깁니다.',
      e503: '지금은 제안함이 닫혀 있습니다.', e403: '봇 확인을 통과하지 못했습니다. 다시 시도하세요.',
      e400: '빠진 항목이 있거나 올바르지 않습니다.', eX: '보내지 못했습니다. 잠시 후 다시 시도하세요.',
      eRed: '서버에 연결할 수 없습니다.', sigue: ' 작성한 글은 그대로 있습니다.',
      demoTs: 'Cloudflare 봇 확인',
    },
    zh: {
      buzon: '建议箱', fab: '建议', titulo: '建议',
      tipos: [['idea', '想法'], ['error', '有错误'], ['otro', '其他']],
      tipoL: '类型', textoL: '你想改进什么？', fuenteL: '链接或来源（可选）',
      fuenteA: '如果你更正某个信息，请告诉我们出处。', pagina: '页面',
      aviso: '请勿填写个人信息。每条留言都由人工在 AI 协助下阅读。',
      enviar: '发送', enviando: '正在发送...', cerrar: '关闭',
      okH: '已收到，谢谢', okP: n => '这是第 ' + n + ' 条建议。我们会逐条阅读，合适的会更新到网站上。',
      falta: '请写下你想改进的地方。', espera: '请等待人机验证完成后再发送。',
      tsKo: '人机验证失败。请刷新页面后重试。',
      tsRed: '人机验证无法加载。请检查网络连接。',
      e429: '发送太频繁了，请等一分钟。', e413: '内容太长。',
      e503: '建议箱暂时关闭。', e403: '未通过人机验证，请重试。',
      e400: '有内容缺失或无效。', eX: '发送失败，请稍后再试。',
      eRed: '无法连接服务器。', sigue: '你写的内容还在。',
      demoTs: 'Cloudflare 人机验证',
    },
  };
  const L = T[LANG] || T.en;

  // Texto propio de cada web: boton junto al contenido (A), cabecera de la tarjeta (C), ejemplo y aviso extra.
  const PROPIO = {
    pentaquiz: {
      es: { ctx: '¿Una idea para Pentaquiz?', cardH: '¿Qué le falta a Pentaquiz?', cardP: 'Un modo nuevo, un sonido que falla, una pregunta mal. Lo leemos todo.', ej: 'Por ejemplo: un modo nuevo, un sonido que falla o una respuesta que no cuadra' },
      en: { ctx: 'Got an idea for Pentaquiz?', cardH: 'What is Pentaquiz missing?', cardP: 'A new mode, a broken sound, a wrong answer. We read everything.', ej: 'For example: a new mode, a sound that fails or an answer that looks wrong' },
      ko: { ctx: 'Pentaquiz에 대한 아이디어가 있나요?', cardH: 'Pentaquiz에 무엇이 더 필요할까요?', cardP: '새 모드, 소리 오류, 잘못된 정답. 모두 읽습니다.', ej: '예: 새 모드, 재생되지 않는 소리, 틀린 정답' },
      zh: { ctx: '对 Pentaquiz 有想法？', cardH: 'Pentaquiz 还缺什么？', cardP: '新模式、声音出错、答案不对，我们都会看。', ej: '例如：新模式、无法播放的声音或不对的答案' },
    },
    hackstories: {
      en: { ctx: 'Suggest an improvement to this story', cardH: 'What would make this story better?', cardP: 'A step that is unclear, a wrong date, an attack you want told. We read everything.', ej: 'For example: a step that is unclear, a wrong date or an attack you want us to tell' },
    },
    spainmap: {
      es: { ctx: '¿Algo que mejorar en esta página?', cardH: '¿Qué mejorarías del mapa?', cardP: 'Un dato que no cuadra, una fuente mejor, algo que echas en falta.', ej: 'Por ejemplo: un dato que no cuadra, una fuente mejor o algo que echas en falta',
        ayuda: 'No escribas nombres ni datos de personas: aquí solo hay datos agregados y de organismos públicos.' },
    },
    quehagoahora: {
      es: { ctx: '¿Algo que mejorar en esta ficha?', cardH: '¿Te ha servido? ¿Qué mejorarías?', cardP: 'Un paso que no se entiende, un dato que ha cambiado, una estafa que falta.', ej: 'Por ejemplo: un paso que no se entiende, un dato que ha cambiado o una estafa que falta',
        ayuda: 'Este buzón no es un canal de ayuda y no podemos contestarte. Si te están estafando ahora, llama gratis al 017 (INCIBE); si hay peligro, al 112.' },
    },
  };
  const P = (PROPIO[WEB] && (PROPIO[WEB][LANG] || PROPIO[WEB].en || PROPIO[WEB].es)) || { ctx: L.buzon, cardH: L.textoL, cardP: '', ej: '' };

  const el = (tag, cls, txt) => { const e = document.createElement(tag); if (cls) e.className = cls; if (txt != null) e.textContent = txt; return e; };
  const svg = '<svg class="buz-ic" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="M4 5.5A2.5 2.5 0 0 1 6.5 3h11A2.5 2.5 0 0 1 20 5.5v8a2.5 2.5 0 0 1-2.5 2.5H10l-4.2 3.6c-.5.4-1.3.1-1.3-.6V16A2.5 2.5 0 0 1 4 13.5z"/><path d="M8.5 8h7M8.5 11.5h4.5"/></svg>';
  const conIcono = (b, txt) => { b.innerHTML = svg; b.appendChild(el('span', null, txt)); return b; };
  const uuid = () => (crypto.randomUUID && crypto.randomUUID()) ||
    ([1e7] + -1e3 + -4e3 + -8e3 + -1e11).replace(/[018]/g, c => (c ^ (crypto.getRandomValues(new Uint8Array(1))[0] & (15 >> (c / 4)))).toString(16));
  const titulo = () => { const h = document.querySelector('h1'); return (h ? h.textContent : document.title).trim().replace(/\s+/g, ' ').slice(0, 120); };

  let cargaTs = null;
  function cargarTurnstile() {
    if (window.turnstile) return Promise.resolve(window.turnstile);
    if (cargaTs) return cargaTs;
    cargaTs = new Promise((ok, ko) => {
      const s = document.createElement('script');
      s.src = TS_URL; s.async = true; s.defer = true;
      s.onload = () => (window.turnstile ? ok(window.turnstile) : ko(new Error('turnstile')));
      s.onerror = () => { cargaTs = null; ko(new Error('red')); };
      document.head.appendChild(s);
    });
    return cargaTs;
  }

  // Un formulario. opts.alCerrar (si existe) pinta el boton Cerrar en el mensaje de recibida.
  function formulario(opts) {
    // idem: el mismo en los reintentos de LO MISMO (el Worker no guarda dos veces); si el visitante cambia el tipo, el texto
    // o la fuente tras un envio incierto, es otra sugerencia y lleva otro idem (si no, solo quedaria la primera version).
    let idem = uuid();
    let enviado = null;
    const f = el('form', 'buz-form'); f.noValidate = true;
    const ctx = el('p', 'buz-ctx-linea'); ctx.append(el('span', null, L.pagina + ': '), el('b', null, titulo())); f.appendChild(ctx);

    const grupo = el('fieldset', 'buz-tipos'); grupo.appendChild(el('legend', null, L.tipoL));
    let tipo = 'idea';
    L.tipos.forEach(([v, txt], i) => {
      const lab = el('label', 'buz-chip'); const r = el('input'); r.type = 'radio'; r.name = 'tipo'; r.value = v; r.checked = i === 0;
      r.addEventListener('change', () => { tipo = v; });
      lab.append(r, el('span', null, txt)); grupo.appendChild(lab);
    });
    f.appendChild(grupo);

    const lt = el('label', 'buz-campo'); lt.appendChild(el('span', null, L.textoL));
    const texto = el('textarea'); texto.name = 'texto'; texto.rows = 4; texto.maxLength = 4000; texto.required = true; texto.placeholder = P.ej;
    lt.appendChild(texto); f.appendChild(lt);

    let fuente = null;
    if (CON_FUENTE) {
      const lf = el('label', 'buz-campo'); lf.appendChild(el('span', null, L.fuenteL));
      fuente = el('input'); fuente.type = 'text'; fuente.name = 'fuente'; fuente.maxLength = 1000; fuente.placeholder = 'https://...';
      lf.append(fuente, el('small', null, L.fuenteA)); f.appendChild(lf);
    }
    // Honeypot: invisible para personas; si llega lleno, el servidor responde bien y no guarda.
    const trampa = el('div', 'buz-trampa'); trampa.setAttribute('aria-hidden', 'true');
    const web = el('input'); web.type = 'text'; web.name = 'web'; web.tabIndex = -1; web.autocomplete = 'off';
    trampa.appendChild(web); f.appendChild(trampa);

    const ts = el('div', 'buz-ts'); f.appendChild(ts);
    const err = el('p', 'buz-error'); err.hidden = true; err.setAttribute('role', 'alert'); f.appendChild(err);
    const env = el('button', 'buz-enviar', L.enviar); env.type = 'submit'; f.appendChild(env);
    f.appendChild(el('p', 'buz-aviso', L.aviso));
    if (P.ayuda) f.appendChild(el('p', 'buz-aviso buz-ayuda', P.ayuda));

    let token = '', widget = null, tsPedido = false;
    const fallo = m => { err.textContent = m; err.hidden = false; };
    function pedirTs() {
      if (tsPedido) return; tsPedido = true;
      if (DEMO) { const d = el('div', 'buz-ts-demo'); d.append(el('span', 'buz-ts-ok', '✓'), el('span', null, L.demoTs)); ts.appendChild(d); token = 'demo'; return; }
      cargarTurnstile().then(t => {
        if (!f.isConnected) return;
        widget = t.render(ts, {
          sitekey: SITEKEY, action: 'sugerencia', appearance: 'interaction-only', language: LANG,
          callback: v => { token = v; }, 'expired-callback': () => { token = ''; },
          'error-callback': () => { token = ''; fallo(L.tsKo); },
        });
      }).catch(() => fallo(L.tsRed));
    }
    f.pedirTs = pedirTs;
    f.quitar = () => { try { if (widget != null && window.turnstile) window.turnstile.remove(widget); } catch (e) { /* nada */ } };

    f.addEventListener('submit', async e => {
      e.preventDefault();
      if (env.disabled) return;
      pedirTs();
      if (!texto.value.trim()) { fallo(L.falta); texto.focus(); return; }
      if (!token) { fallo(L.espera); return; }
      err.hidden = true; env.disabled = true; env.textContent = L.enviando;
      const firma = JSON.stringify([tipo, texto.value.trim(), fuente ? fuente.value.trim() : '']);
      if (enviado !== null && enviado !== firma) idem = uuid();
      enviado = firma;
      const cuerpo = { pagina: location.pathname.slice(0, 200), tipo, texto: texto.value.trim(), fuente: fuente ? fuente.value.trim() : '', idioma: LANG, idem, token, web: web.value };
      let msg = '';
      try {
        let r, d = null;
        if (DEMO) { await new Promise(ok => setTimeout(ok, 700)); r = { status: 200 }; d = { ok: true, id: 7 }; }
        else {
          r = await fetch(API, { method: 'POST', headers: { 'content-type': 'application/json' }, credentials: 'omit', body: JSON.stringify(cuerpo) });
          try { d = await r.json(); } catch (x) { /* nada */ }
        }
        if (r.status === 200 && d && d.ok === true && Number.isInteger(d.id) && d.id >= 0) {
          const ok = el('div', 'buz-recibida'); ok.setAttribute('role', 'status');
          ok.append(el('p', 'buz-ok-h', L.okH), el('p', null, L.okP(d.id || '-')));
          if (opts.alCerrar) { const c = el('button', 'buz-enviar', L.cerrar); c.type = 'button'; c.addEventListener('click', opts.alCerrar); ok.appendChild(c); }
          f.quitar(); f.replaceWith(ok); ok.tabIndex = -1; ok.focus({ preventScroll: true });
          return;
        }
        msg = ({ 429: L.e429, 413: L.e413, 503: L.e503, 403: L.e403, 400: L.e400 })[r.status] || L.eX;
        token = ''; try { if (window.turnstile && widget != null) window.turnstile.reset(widget); } catch (x) { /* nada */ }
      } catch (x) { msg = L.eRed; }
      fallo(msg + L.sigue); env.disabled = false; env.textContent = L.enviar;
    });
    f.enfocar = () => texto.focus({ preventScroll: true });
    return f;
  }

  // Ventana: modal centrado (A) o panel abajo a la derecha (B; en movil, hoja inferior).
  let abierto = null;
  function cerrar() {
    if (!abierto) return;
    const { nodo, volver, form } = abierto; abierto = null;
    form.quitar(); nodo.remove(); document.documentElement.classList.remove('buz-bloq');
    if (volver && volver.isConnected) try { volver.focus({ preventScroll: true }); } catch (e) { /* nada */ }
  }
  function abrir(volver, panel) {
    cerrar();
    const vel = el('div', panel ? 'buz-vel buz-vel-panel' : 'buz-vel');
    const caja = el('div', panel ? 'buz-caja buz-panel' : 'buz-caja');
    caja.setAttribute('role', 'dialog'); caja.setAttribute('aria-modal', 'true'); caja.setAttribute('aria-label', L.titulo);
    const h = el('div', 'buz-cab'); h.innerHTML = svg; h.appendChild(el('h2', null, L.buzon));
    const x = el('button', 'buz-x', '×'); x.type = 'button'; x.setAttribute('aria-label', L.cerrar); x.addEventListener('click', cerrar); h.appendChild(x);
    const form = formulario({ alCerrar: cerrar });
    caja.append(h, form); vel.appendChild(caja);
    vel.addEventListener('mousedown', e => { if (e.target === vel) cerrar(); });
    abierto = { nodo: vel, volver, form };
    document.body.appendChild(vel); document.documentElement.classList.add('buz-bloq');
    form.pedirTs(); form.enfocar();
  }
  document.addEventListener('keydown', e => {
    if (!abierto) return;
    if (e.key === 'Escape') { e.stopPropagation(); cerrar(); return; }
    if (e.key === 'Tab') {
      const l = [...abierto.nodo.querySelectorAll('button, input, textarea, iframe, a[href]')].filter(n => !n.disabled && n.tabIndex >= 0 && n.offsetParent !== null);
      if (!l.length) return;
      const i = l.indexOf(document.activeElement);
      if (e.shiftKey && i <= 0) { e.preventDefault(); l[l.length - 1].focus(); }
      else if (!e.shiftKey && i === l.length - 1) { e.preventDefault(); l[0].focus(); }
    }
  });

  // Monta los nodos y los vuelve a poner si la web los borra al repintar (webs de una sola pagina: pentaquiz reescribe
  // el pie con textContent al cambiar de idioma o de vista). Si el ancla aun no existe, se coloca cuando aparezca.
  function montar() {
    let ctxNodo = null, tarjeta = null;
    if (VAR === 'c' && C.ancla) { // tarjeta con el formulario a la vista, al final del contenido
      tarjeta = el('section', 'buz-tarjeta'); tarjeta.id = 'buzon'; tarjeta.setAttribute('aria-labelledby', 'buz-th');
      const h = el('div', 'buz-cab'); h.innerHTML = svg; const h2 = el('h2', null, P.cardH); h2.id = 'buz-th'; h.appendChild(h2);
      tarjeta.appendChild(h); if (P.cardP) tarjeta.appendChild(el('p', 'buz-sub', P.cardP));
      const form = formulario({});
      form.addEventListener('focusin', () => form.pedirTs(), { once: true });
      tarjeta.appendChild(form); ctxNodo = tarjeta;
    }
    if (VAR === 'a' && C.ancla) { // boton discreto junto al contenido
      ctxNodo = el('div', 'buz-ctx'); const b = conIcono(el('button', 'buz-btn2'), P.ctx); b.type = 'button';
      b.addEventListener('click', () => abrir(b, false)); ctxNodo.appendChild(b);
    }
    if (VAR === 'b') { // boton flotante en todas las paginas
      const b = conIcono(el('button', 'buz-fab'), L.fab); b.type = 'button'; b.setAttribute('aria-haspopup', 'dialog');
      b.addEventListener('click', () => abrir(b, true)); document.body.appendChild(b);
    }
    const pieNodo = el('p', 'buz-pie'); // enlace en el pie, en las tres variantes
    const lb = conIcono(el('button', 'buz-link'), L.buzon); lb.type = 'button';
    lb.addEventListener('click', () => {
      if (tarjeta && tarjeta.isConnected) { tarjeta.scrollIntoView({ behavior: 'smooth', block: 'center' }); const t = tarjeta.querySelector('textarea'); if (t) t.focus({ preventScroll: true }); }
      else abrir(lb, VAR === 'b');
    });
    pieNodo.appendChild(lb);

    function asegurar() {
      if (ctxNodo && !ctxNodo.isConnected) { const a = document.querySelector(C.ancla); if (a) a.after(ctxNodo); }
      if (!pieNodo.isConnected) { const f = document.querySelector(C.pie || 'footer'); if (f) f.appendChild(pieNodo); }
    }
    asegurar();
    let pendiente = false;
    new MutationObserver(() => {
      if (pendiente) return;
      pendiente = true;
      requestAnimationFrame(() => { pendiente = false; asegurar(); });
    }).observe(document.body, { childList: true, subtree: true, characterData: true });

    if (DEMO && C.abrir === '1') { // maqueta: ensena el formulario abierto al cargar
      if (VAR === 'c' && tarjeta && tarjeta.isConnected) window.scrollTo(0, tarjeta.getBoundingClientRect().top + window.scrollY - 80); // sin mover la pagina que la contiene
      else abrir(null, VAR === 'b');
    }
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', montar); else montar();
})();
