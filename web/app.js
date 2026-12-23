const THEMES = {
  Midnight: {bg:'#0a0c10', side:'#0d1016', panel:'#12151c', light:'#141821', border:'#1f2430'},
  Graphite: {bg:'#0f0f11', side:'#131315', panel:'#19191c', light:'#1c1c20', border:'#2a2a30'},
  Ocean: {bg:'#06101a', side:'#08141f', panel:'#0d1b2a', light:'#10202f', border:'#1b3045'},
  Forest: {bg:'#080f0b', side:'#0a130e', panel:'#101c15', light:'#12211a', border:'#1d3326'},
  Plum: {bg:'#0f0a14', side:'#120c18', panel:'#191122', light:'#1c1326', border:'#2c1f3a'},
  Pitch: {bg:'#000000', side:'#050505', panel:'#0b0b0b', light:'#101010', border:'#222222'}
};
const ACCENTS = ['#33B5E5', '#3DDC84', '#A78BFA', '#FF9F43', '#FF5C5C', '#FF7EB6', '#FFD84D', '#2DD4BF'];
const RADII = {Sharp: 6, Rounded: 14, Pill: 22};
const CARD_W = {Small: 170, Medium: 230, Large: 300};
const SCALES = {'90%': 0.9, '100%': 1, '110%': 1.1, '125%': 1.25};
const SECTIONS = [
  ['general', 'cog', '#6aa8ff'], ['minecraft', 'cube', '#4cd68a'], ['appearance', 'palette', '#b388ff'], ['behavior', 'bolt', '#ffa94d'],
  ['library', 'library', '#4cd68a'], ['discord', 'chat', '#7c8cff'], ['updates', 'download', '#33b5e5'], ['about', 'info', '#9aa4b5']
];

const S = {
  settings: {}, games: [], rev: -1, view: 'home', filter: 'all', search: '', sort: 'name', section: 'general',
  running: [], launching: [], stopping: [], scan: {busy: false, msg: ''}, update: null, current: null, detail: null,
  prev: 'home', info: {}, libs: null, discord: {}, scanWas: false, cacheSize: 0
};
const $ = (s, r) => (r || document).querySelector(s);
const $$ = (s, r) => Array.from((r || document).querySelectorAll(s));
const esc = s => String(s == null ? '' : s).replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
const api = (name, ...args) => {
  try { return Promise.resolve(window.pywebview.api[name](...args)); }
  catch (e) { console.error(name, e); return Promise.resolve(null); }
};
const sleep = ms => new Promise(r => setTimeout(r, ms));
const gameById = id => S.games.find(g => g.id === id);
const isRunning = id => S.running.includes(id);

function toast(text, kind) {
  const el = document.createElement('div');
  el.className = 'toast ' + (kind || 'info');
  el.textContent = text;
  $('#toasts').appendChild(el);
  setTimeout(() => el.remove(), 4200);
}

function modal(title, bodyHTML, buttons, wide) {
  return new Promise(resolve => {
    const back = document.createElement('div');
    back.className = 'modal-back';
    back.innerHTML = '<div class="modal"' + (wide ? ' style="width:min(560px,92vw)"' : '') + '><h3>' + esc(title) + '</h3><div class="mbody">' + bodyHTML + '</div>' +
      '<div class="foot">' + buttons.map((b, i) => '<button class="btn ' + (b.cls || '') + '" data-i="' + i + '">' + esc(b.text) + '</button>').join('') + '</div></div>';
    $('#modal-root').appendChild(back);
    setTimeout(() => LG.now(), 20);
    const close = v => { back.remove(); resolve(v); };
    back.addEventListener('mousedown', e => { if (e.target === back) close(null); });
    back.addEventListener('click', async e => {
      const b = e.target.closest('button[data-i]');
      if (!b) return;
      const spec = buttons[+b.dataset.i];
      if (spec.onClick) { const r = await spec.onClick(back); if (r === false) return; close(r === undefined ? spec.value : r); }
      else close(spec.value);
    });
    const first = $('input', back);
    if (first) first.focus();
  });
}
const confirmBox = (title, text, ok, danger) => modal(title, '<p>' + esc(text) + '</p>',
  [{text: t('cancel'), value: false}, {text: ok || t('ok'), value: true, cls: danger ? 'danger' : 'primary'}]);
const alertBox = (title, text) => modal(title, '<p>' + esc(text) + '</p>', [{text: t('ok'), value: true, cls: 'primary'}]);

function hash(s) { let h = 0; for (let i = 0; i < s.length; i++) h = (h * 31 + s.charCodeAt(i)) | 0; return Math.abs(h); }
function phStyle(name) {
  const h = hash(name) % 360;
  return 'background:linear-gradient(135deg,hsl(' + h + ',55%,32%),hsl(' + ((h + 50) % 360) + ',60%,20%))';
}
function initial(name) { const m = String(name).match(/[A-Za-z0-9一-鿿]/); return m ? m[0].toUpperCase() : '?'; }

const artCache = new Map();
const artQueue = [];
let artActive = 0;
function pumpArt() {
  while (artActive < 4 && artQueue.length) {
    const job = artQueue.shift();
    artActive++;
    job().finally(() => { artActive--; pumpArt(); });
  }
}
async function getArt(id, kind) {
  const key = id + '|' + kind;
  if (artCache.has(key)) return artCache.get(key);
  let res = await api('art', id, kind);
  if (!res) {
    const fetched = await api('fetch_art', id);
    if (fetched) res = await api('art', id, kind);
  }
  if (res) artCache.set(key, res);
  return res;
}
function hydrateArt(root) {
  $$('[data-art]', root).forEach(el => {
    const cut = el.dataset.art.lastIndexOf('|');
    const id = el.dataset.art.slice(0, cut), kind = el.dataset.art.slice(cut + 1);
    el.removeAttribute('data-art');
    const key = id + '|' + kind;
    if (artCache.has(key)) { paintArt(el, artCache.get(key), kind); return; }
    artQueue.push(async () => { const res = await getArt(id, kind); if (res && el.isConnected) paintArt(el, res, kind); });
  });
  pumpArt();
}
function paintArt(el, src, kind) {
  if (el.tagName === 'IMG') { el.src = src; return; }
  if (kind === 'icon') {
    const img = document.createElement('img');
    img.className = el.className.replace('ph', '').trim();
    img.src = src;
    el.replaceWith(img);
    return;
  }
  el.classList.remove('ph');
  el.style.background = 'url(' + src + ') center/cover';
  Array.from(el.childNodes).forEach(n => { if (n.nodeType === 3) n.remove(); });
}
function artBox(cls, g, kind) {
  return '<div class="' + cls + ' ph" style="' + phStyle(g.name) + '" data-art="' + esc(g.id) + '|' + kind + '">' + (kind === 'icon' ? esc(initial(g.name)) : esc(initial(g.name))) + '</div>';
}

function applyTheme() {
  queueMicrotask(nySync);
  const s = S.settings, r = document.documentElement.style;
  const th = THEMES[s.theme] || THEMES.Midnight;
  r.setProperty('--bg', th.bg); r.setProperty('--side', th.side); r.setProperty('--panel', th.panel);
  r.setProperty('--light', th.light); r.setProperty('--border', th.border);
  r.setProperty('--tint', [1, 3, 5].map(i => parseInt(th.panel.substr(i, 2), 16)).join(','));
  let fx = ['liquid', 'lens', 'blur', 'flat'].includes(s.glass) ? s.glass : 'liquid';
  if (S.suspended) fx = 'flat';
  document.body.classList.remove('fx-liquid', 'fx-lens', 'fx-blur', 'fx-flat'); document.body.classList.add('fx-' + fx);
  r.setProperty('--mb-blur', (s.modal_blur == null ? 10 : s.modal_blur) + 'px');
  r.setProperty('--mb-bright', ((s.modal_bright == null ? 75 : s.modal_bright) / 100).toFixed(2));
  r.setProperty('--lens-tint', ((s.lens_tint == null ? 14 : s.lens_tint) / 100).toFixed(2));
  r.setProperty('--press', ((s.lens_press == null ? 112 : s.lens_press) / 100).toFixed(2));
  if (typeof LG !== 'undefined') {
    LG.params({bezel: s.lens_bezel, depth: s.lens_depth, rainbow: s.lens_rainbow, blur: s.lens_blur, saturate: s.lens_saturate, bright: s.lens_bright, light: s.lens_light, shine: s.lens_shine});
    LG.set(fx === 'lens');
  }
  const acc = /^#[0-9a-fA-F]{6}$/.test(s.accent_hex) ? s.accent_hex : ACCENTS[0];
  const [R, G, B] = [1, 3, 5].map(i => parseInt(acc.substr(i, 2), 16));
  const lum = (0.299 * R + 0.587 * G + 0.114 * B) / 255;
  r.setProperty('--accent', acc);
  r.setProperty('--accent-ink', lum > 0.55 ? '#06121a' : '#ffffff');
  r.setProperty('--accent-soft', 'rgba(' + R + ',' + G + ',' + B + ',.15)');
  r.setProperty('--radius', (RADII[s.radius] || 14) + 'px');
  r.setProperty('--card-w', (CARD_W[s.card_size] || 230) + 'px');
  r.setProperty('--scale', SCALES[s.ui_scale] || 1);
  document.body.classList.toggle('no-anim', s.animations === false);
  $('#app').classList.toggle('compact', !!s.compact_sidebar);
  const app = $('#app');
  ['left', 'right', 'top', 'bottom'].forEach(p => app.classList.toggle('pos-' + p, (s.sidebar_pos || 'left') === p));
  r.setProperty('--amb', (0.35 + 0.65 * ((s.wallpaper_opacity == null ? 50 : s.wallpaper_opacity) / 100)).toFixed(2));
}
async function setAmbient(id) {
  const amb = $('#ambient');
  if (!amb) return;
  let src = S.wall || null;
  if (!src && id) src = await getArt(id, 'hero');
  if (src) { amb.style.backgroundImage = 'url(' + src + ')'; amb.classList.add('on'); }
  else amb.classList.remove('on');
}
async function loadWallpaper() {
  S.wall = await api('wallpaper');
  applyTheme();
  ambientForView();
}
function ambientForView() {
  if (S.view === 'game') return setAmbient(S.current);
  const f = featured(visibleGames());
  return setAmbient(f ? f.id : null);
}

async function setSetting(key, val, rerender) {
  S.settings[key] = val;
  await api('set_setting', key, val);
  applyTheme();
  if (key === 'language') { LANG = val; renderSidebar(); }
  if (['sidebar_pos', 'compact_sidebar', 'ui_scale'].includes(key)) setTimeout(qsRebuild, 350);
  if (key === 'show_studio' || key === 'hide_missing_launchers') await refreshGames();
  if (rerender !== false) render();
}

async function refreshGames() {
  const r = await api('games');
  if (!r) return;
  S.games = r.games; S.rev = r.rev;
}
function visibleGames() {
  return S.games.filter(g => !(S.settings.hide_missing_launchers && !g.installed && ['roblox', 'studio', 'minecraft'].includes(g.kind)));
}
function sortGames(list, mode) {
  const l = list.slice();
  if (mode === 'recent') l.sort((a, b) => b.last_played - a.last_played || a.name.localeCompare(b.name));
  else if (mode === 'size') l.sort((a, b) => b.size - a.size || a.name.localeCompare(b.name));
  else l.sort((a, b) => a.name.localeCompare(b.name));
  return l;
}

function playBtn(g, big) {
  const cls = 'btn ' + (big ? 'big ' : '');
  if (S.stopping.includes(g.id)) return '<button class="' + cls + 'launching" disabled>' + t('closing') + '</button>';
  if (isRunning(g.id)) return '<button class="' + cls + 'stopbtn" data-act="stop" data-id="' + esc(g.id) + '">' + icon('stop', 16) + t('close_game') + '</button>';
  if (S.launching.includes(g.id)) return '<button class="' + cls + 'launching" disabled>' + t('launching') + '</button>';
  return '<button class="' + cls + 'primary" data-act="play" data-id="' + esc(g.id) + '">' + icon('play', 16) + t('play') + '</button>';
}
function qplay(g) {
  if (S.stopping.includes(g.id)) return '';
  if (isRunning(g.id)) return '<button class="qplay stop" data-act="stop" data-id="' + esc(g.id) + '" title="' + t('close_game') + '">' + icon('stop', 16) + '</button>';
  if (S.launching.includes(g.id)) return '';
  return '<button class="qplay" data-act="play" data-id="' + esc(g.id) + '" title="' + t('play') + '">' + icon('play', 18) + '</button>';
}
function cardHTML(g) {
  const live = isRunning(g.id);
  return '<div class="card' + (g.installed ? '' : ' missing') + '" data-act="open" data-id="' + esc(g.id) + '">' +
    artBox('art', g, 'card') +
    '<span class="live" data-live="' + esc(g.id) + '"' + (live ? '' : ' hidden') + '><i class="dot"></i>LIVE</span>' +
    '<button class="fav' + (g.favorite ? ' on' : '') + '" data-act="fav" data-id="' + esc(g.id) + '">' + icon(g.favorite ? 'starfill' : 'star', 16) + '</button>' +
    '<div class="meta">' + artBox('', g, 'icon') + '<div class="t"><b>' + esc(g.name) + '</b><small>' + esc(g.subtitle) + '</small></div>' +
    '<span class="qwrap" data-qid="' + esc(g.id) + '">' + qplay(g) + '</span></div></div>';
}
function gridHTML(list) { return '<div class="grid">' + list.map(cardHTML).join('') + '</div>'; }

function syncState() {
  renderSidebar();
  $$('.card').forEach(c => {
    const id = c.dataset.id, g = gameById(id);
    if (!g) return;
    const live = $('[data-live]', c);
    if (live) live.hidden = !isRunning(id);
    const q = $('[data-qid]', c);
    if (q) q.innerHTML = qplay(g);
  });
  $$('[data-playwrap]').forEach(w => { const g = gameById(w.dataset.playwrap); if (g) w.innerHTML = playBtn(g, w.dataset.big === '1'); });
}

const NAVS = [['home', 'home', 'home'], ['library', 'library', 'library'], ['mc', 'cube', null], ['settings', 'settings', 'settings']];
function renderSidebar() {
  const sb = $('#sidebar');
  if (!sb.dataset.built) {
    sb.dataset.built = '1';
    sb.innerHTML = '<div class="brand"><img src="logo.png" alt=""><div><b>JEMPER</b><small></small></div></div><div class="spacer"></div><nav class="navtabs" role="tablist">' +
      NAVS.map(n => '<button class="nav" role="tab" data-act="nav" data-view="' + n[0] + '">' + icon(n[1], 22) + '<span></span></button>').join('') +
      '</nav><div class="qs">' + qsHTML() + '</div><div class="spacer"></div><div id="np-slot"></div><button class="add-btn" data-act="addgame">' + icon('plus', 24) + '<span></span></button>';
  }
  $('.brand small', sb).textContent = S.info.version || '';
  $$('.navtabs > .nav', sb).forEach((b, i) => {
    const n = NAVS[i], label = n[2] ? t(n[2]) : 'Minecraft', on = S.view === n[0] || (S.view === 'game' && S.prev === n[0]);
    $(':scope > span', b).textContent = label; b.title = label;
    b.classList.toggle('active', on); b.setAttribute('aria-selected', on ? 'true' : 'false');
  });
  setupQuick();
  syncQS();
  const ab = $('.add-btn', sb); $('span', ab).textContent = t('add_game'); ab.title = t('add_game');
  const g = S.running.map(gameById).filter(Boolean)[0];
  const np = g ? '<div class="np"><div class="np-top" data-act="open" data-id="' + esc(g.id) + '">' + artBox('', g, 'icon') +
    '<div class="np-text"><small><i class="dot"></i>' + t('now_playing') + '</small><b>' + esc(g.name) + '</b></div></div>' +
    (S.stopping.includes(g.id) ? '' : '<button class="btn-close-game" data-act="stop" data-id="' + esc(g.id) + '">' + icon('stop', 14) + '<span class="np-text">' + t('close_game') + '</span></button>') + '</div>' : '';
  const slot = $('#np-slot', sb);
  if (slot.dataset.v !== np) { slot.dataset.v = np; slot.innerHTML = np; hydrateArt(slot); }
}

function rowHeader(title, count, target) {
  return '<div class="row-head"><h2>' + esc(title) + (count != null ? ' <span class="count">' + count + '</span>' : '') + '</h2>' +
    (target ? '<button class="link" data-act="nav" data-view="library" data-filter="' + target + '">' + t('see_all') + ' ' + icon('back', 14).replace('<svg ', '<svg style="transform:rotate(180deg)" ') + '</button>' : '') + '</div>';
}

function featured(list) {
  const live = list.find(g => isRunning(g.id));
  if (live) return live;
  const played = list.filter(g => g.last_played > 0).sort((a, b) => b.last_played - a.last_played)[0];
  if (played) return played;
  return list.find(g => g.favorite) || list.find(g => g.installed) || list[0];
}

function tile(ic, color, num, label, attrs) {
  return '<button class="tile" ' + attrs + '><span class="tico" style="--c:' + color + '">' + icon(ic, 22) + '</span><span><b>' + esc(num) + '</b><small>' + esc(label) + '</small></span></button>';
}
function renderHome() {
  const list = visibleGames();
  const page = $('#page');
  if (!list.length) { page.innerHTML = emptyHTML(); return; }
  let html = '';
  const f = S.settings.show_hero !== false ? featured(list) : null;
  if (f) {
    html += '<div class="hero ph" style="' + phStyle(f.name) + '" data-art="' + esc(f.id) + '|hero"><div class="hero-inner"><div class="hero-text">' +
      '<span class="badge">' + (isRunning(f.id) ? t('now_playing') : (f.last_played ? t('continue_playing') : t('your_library'))) + '</span>' +
      '<h1>' + esc(f.name) + '</h1><p>' + esc(f.subtitle) + '</p></div>' +
      '<div class="hero-actions"><span class="playwrap" data-playwrap="' + esc(f.id) + '" data-big="1">' + playBtn(f, true) + '</span>' +
      '<button class="btn big" data-act="open" data-id="' + esc(f.id) + '" style="min-width:0">' + t('details') + '</button></div></div></div>';
  }
  const favs = list.filter(g => g.favorite);
  html += '<div class="tiles">' +
    tile('library', '#6aa8ff', list.length, t('your_library'), 'data-act="nav" data-view="library" data-filter="all"') +
    tile('star', '#ffcf5c', favs.length, t('favorites'), 'data-act="nav" data-view="library" data-filter="fav"') +
    tile('controller', '#3ddc84', S.running.length, t('now_playing'), S.running.length ? 'data-act="open" data-id="' + esc(S.running[0]) + '"' : 'data-act="nav" data-view="library" data-filter="all"') +
    tile('cube', '#b388ff', 'Minecraft', t('launchers'), 'data-act="nav" data-view="mc"') +
    (nyActive() ? tile('sparkle', '#ff5c5c', nyDays() > 0 ? nyDays() : '2027', nyDays() > 0 ? t('ny_days') : t('ny_happy'), 'data-act="nav" data-view="home"') : '') + '</div>';
  const recent = list.filter(g => g.last_played > 0).sort((a, b) => b.last_played - a.last_played).slice(0, 10);
  if (recent.length) html += rowHeader(t('recently')) + '<div class="rail">' + recent.map(cardHTML).join('') + '</div>';
  if (favs.length) html += rowHeader(t('favorites'), favs.length, 'fav') + '<div class="rail">' + sortGames(favs, S.settings.sort).slice(0, 10).map(cardHTML).join('') + '</div>';
  html += rowHeader(t('your_library'), list.length, 'all') + gridHTML(sortGames(list, S.settings.sort).slice(0, 12));
  page.innerHTML = html;
  hydrateArt(page);
  fixHero();
}
function fixHero() { $$('.hero').forEach(h => { h.style.backgroundSize = 'cover'; }); }

function emptyHTML() {
  return '<div class="empty">' + icon('controller', 54) + '<h3>' + t('empty_title') + '</h3><p>' + t('empty_text') + '</p>' +
    '<div class="btnrow" style="justify-content:center;margin-top:18px"><button class="btn primary" data-act="addlib">' + icon('drive', 16) + t('add_library') + '</button>' +
    '<button class="btn" data-act="addgame">' + icon('plus', 16) + t('add_game') + '</button></div></div>';
}

function renderLibrary() {
  let list = visibleGames();
  const f = S.filter;
  if (f === 'fav') list = list.filter(g => g.favorite);
  else if (f === 'launchers') list = list.filter(g => ['roblox', 'studio', 'minecraft'].includes(g.kind));
  else if (f === 'steam') list = list.filter(g => g.kind === 'steam');
  else if (f === 'custom') list = list.filter(g => g.kind === 'custom');
  const q = S.search.trim().toLowerCase();
  if (q) list = list.filter(g => g.name.toLowerCase().includes(q));
  list = sortGames(list, S.sort);
  const chips = [['all', t('all')], ['fav', t('favorites')], ['launchers', t('launchers')], ['steam', t('steam')], ['custom', t('my_games')]];
  const page = $('#page');
  page.innerHTML = '<div class="toolbar"><h1>' + t('library') + ' <span class="count" style="font-size:.9rem;color:var(--faint);font-weight:500">' + t('games_n', {n: list.length}) + '</span></h1>' +
    '<div class="searchbox">' + icon('search', 16) + '<input class="input" id="lib-search" placeholder="' + esc(t('search')) + '" value="' + esc(S.search) + '"></div>' +
    '<select class="input" data-change="sort">' + [['name', t('sort_name')], ['recent', t('sort_recent')], ['size', t('sort_size')]].map(o => '<option value="' + o[0] + '"' + (S.sort === o[0] ? ' selected' : '') + '>' + o[1] + '</option>').join('') + '</select></div>' +
    '<div class="chips" style="margin-bottom:18px">' + chips.map(c => '<button class="chip' + (f === c[0] ? ' active' : '') + '" data-act="filter" data-filter="' + c[0] + '">' + esc(c[1]) + '</button>').join('') + '</div>' +
    (list.length ? gridHTML(list) : (S.games.length ? '<div class="empty"><h3>' + t('empty_title') + '</h3></div>' : emptyHTML()));
  hydrateArt(page);
}

function kv(k, v) { return '<div class="kv"><span>' + esc(k) + '</span><span>' + esc(v) + '</span></div>'; }
function btn(label, act, extra, cls, ic) {
  return '<button class="btn ' + (cls || '') + '" data-act="' + act + '" ' + (extra || '') + '>' + (ic ? icon(ic, 16) : '') + esc(label) + '</button>';
}

async function openGame(id, from) {
  const g = gameById(id);
  if (!g) return;
  if (S.view !== 'game') S.prev = S.view;
  S.view = 'game'; S.current = id;
  S.detail = await api('game_detail', id);
  render();
}

function renderGame() {
  const d = S.detail, g = gameById(S.current);
  const page = $('#page');
  if (!d || !g) { page.innerHTML = ''; return; }
  let html = '<div class="game-hero ph" style="' + phStyle(d.name) + '" data-art="' + esc(d.id) + '|hero">' + btn(t('back'), 'back', '', '', 'back') + '</div>' +
    '<div class="game-head">' + artBox('ico', d, 'icon') + '<div class="tt"><h1>' + esc(d.name) + '</h1><div class="sub' + (d.installed ? '' : ' warn') + '">' + esc(d.subtitle) + '</div></div>' +
    '<div class="acts"><button class="btn" data-act="fav" data-id="' + esc(d.id) + '">' + icon(g.favorite ? 'starfill' : 'star', 16) + (g.favorite ? t('favorite') : t('add_fav')) + '</button>' +
    '<span class="playwrap" data-playwrap="' + esc(d.id) + '" data-big="1">' + playBtn(g, true) + '</span></div></div>';
  if (d.kind === 'steam') html += steamPanels(d);
  else if (d.kind === 'roblox' || d.kind === 'studio') html += robloxPanels(d);
  else if (d.kind === 'minecraft') html += minecraftPanels(d);
  else html += customPanels(d);
  html += appearancePanel(d);
  page.innerHTML = html;
  hydrateArt(page);
  const sl = $('#ram-range');
  if (sl) { sl.addEventListener('input', () => { $('#ram-val').textContent = sl.value + ' GB'; }); }
  const sel = $('#ram-profile');
  if (sel) sel.addEventListener('change', () => { const p = d.minecraft.profiles.find(x => x.id === sel.value); if (p) { sl.value = Math.min(Math.max(p.gb, 1), +sl.max); $('#ram-val').textContent = sl.value + ' GB'; } });
}

function steamPanels(d) {
  return '<div class="panel"><h3>' + icon('info', 17) + t('info') + '</h3>' + kv(t('source'), 'Steam') + kv(t('appid'), d.appid) + kv(t('install_folder'), d.path) +
    kv(t('library_folder'), d.steam.library) + kv(t('size_on_disk'), d.steam.size) + kv(t('last_updated'), d.steam.updated) + '</div>' +
    '<div class="panel"><div class="btnrow">' + btn(t('install_folder'), 'openpath', 'data-path="' + esc(d.path) + '"', '', 'folder') +
    btn(t('steam_store'), 'steamact', 'data-sa="store"', '', 'ext') + btn(t('steam_props'), 'steamact', 'data-sa="props"', '', 'cog') +
    btn(t('uninstall'), 'uninstall', '', 'danger', 'trash') + '</div></div>';
}
function robloxPanels(d) {
  const r = d.roblox;
  return '<div class="panel"><h3>' + icon('info', 17) + t('info') + '</h3>' + kv(r.studio ? t('studio_path') : t('player'), d.path || t('not_found')) +
    kv(t('bloxstrap'), r.bloxstrap || t('not_found')) + '</div><div class="panel"><div class="btnrow">' +
    btn(t('install_folder'), 'openpath', 'data-path="' + esc(d.path ? d.path.replace(/[\\/][^\\/]*$/, '') : '') + '"' + (d.path ? '' : ' disabled'), '', 'folder') +
    (r.studio ? '' : btn(t('bloxstrap_settings'), 'bloxsettings', r.bloxstrap ? '' : 'disabled', '', 'cog')) +
    btn(t('locate'), 'locate', 'data-what="' + (r.studio ? 'studio' : 'roblox') + '"', '', 'search') + btn(t('scan_drives'), 'deepscan', '', '', 'drive') + '</div></div>';
}
function minecraftPanels(d) {
  const m = d.minecraft;
  const quick = [['mods', t('mods')], ['saves', t('worlds')], ['screenshots', t('screenshots')], ['resourcepacks', t('packs')]];
  const cnt = k => { const f = m.folders.find(x => x.key === k); return f && f.count ? ' (' + f.count + ')' : ''; };
  let ram = '';
  if (!m.profiles.length) ram = '<p class="hint">' + t('no_profiles') + '</p>';
  else {
    const p0 = m.profiles[0];
    ram = '<div class="range-row"><select class="input" id="ram-profile">' + m.profiles.map(p => '<option value="' + esc(p.id) + '">' + esc(p.label) + '</option>').join('') + '</select>' +
      '<input type="range" id="ram-range" min="1" max="' + m.max_gb + '" step="1" value="' + Math.min(Math.max(p0.gb, 1), m.max_gb) + '" style="width:220px"><b id="ram-val">' + Math.min(Math.max(p0.gb, 1), m.max_gb) + ' GB</b>' +
      btn(t('apply'), 'setram', '', 'primary') + '</div>';
  }
  return '<div class="panel"><h3>' + icon('folder', 17) + t('folders') + '</h3><div class="btnrow">' +
    '<select class="input" data-change="mcfolder"><option value="">' + t('open_folder_menu') + '...</option>' + m.folders.map(f => '<option value="' + f.key + '">' + esc(f.label) + (f.count ? ' (' + f.count + ')' : '') + '</option>').join('') + '</select>' +
    quick.map(q => btn(q[1] + cnt(q[0]), 'mcfolder', 'data-key="' + q[0] + '"', '', 'folder')).join('') + '</div></div>' +
    '<div class="panel"><h3>' + icon('cog', 17) + t('mc_settings') + '</h3>' + kv(t('mc_dir'), m.dir + (m.dir_exists ? '' : '  (' + t('not_found') + ')')) +
    '<div class="btnrow" style="margin:8px 0">' + btn(t('browse'), 'locate', 'data-what="minecraft_dir"') + btn(t('reset'), 'resetpath', 'data-what="minecraft_dir"', 'ghost') + '</div>' +
    kv(t('launcher_path'), d.path || t('not_found')) + '<div class="btnrow" style="margin:8px 0">' + btn(t('browse'), 'locate', 'data-what="minecraft_launcher"') +
    btn(t('reset'), 'resetpath', 'data-what="minecraft_launcher"', 'ghost') + btn(t('scan_drives'), 'deepscan', '', '', 'drive') + '</div>' +
    '<div class="kv"><span>' + t('memory') + '</span><span></span></div>' + ram + '</div>' +
    '<div class="panel"><h3>' + icon('info', 17) + t('info') + '</h3>' + kv(t('versions'), m.versions.length ? m.versions.join(', ') + (m.versions_total > m.versions.length ? ' (+' + (m.versions_total - m.versions.length) + ')' : '') : t('none_found')) +
    kv(t('mods'), (m.folders.find(f => f.key === 'mods') || {}).count || 0) + kv(t('worlds'), (m.folders.find(f => f.key === 'saves') || {}).count || 0) + '</div>';
}
function customPanels(d) {
  const c = d.custom;
  const st = c.appid || (c.appid_state === 'none' ? t('not_in_steam') : t('searching'));
  return '<div class="panel"><h3>' + icon('info', 17) + t('info') + '</h3>' + kv(t('type'), c.type) + kv(t('target'), c.target) + kv(t('art_appid'), st) + '</div>' +
    '<div class="panel"><div class="btnrow">' + btn(t('open_folder'), 'openpath', 'data-custom="1"' + (c.has_folder ? '' : ' disabled'), '', 'folder') +
    btn(t('edit'), 'editgame', '', '', 'edit') + btn(t('remove'), 'removegame', '', 'danger', 'trash') + '</div></div>';
}
function appearancePanel(d) {
  const rows = ['banner', 'logo'].map(k => {
    const st = d.art[k];
    return '<div class="art-row"><span class="lbl">' + t(k) + '</span><span class="st ' + (st === 'custom' ? 'custom' : '') + '">' +
      (st === 'custom' ? t('custom_image') : st === 'steam' ? t('steam_image') : t('default_image')) + '</span>' +
      btn(t('choose_image'), 'pickart', 'data-kind="' + k + '"', '', 'image') + btn(t('reset'), 'clearart', 'data-kind="' + k + '"' + (st === 'custom' ? '' : ' disabled'), 'ghost') + '</div>';
  }).join('');
  return '<div class="panel"><h3>' + icon('image', 17) + t('appearance') + '</h3>' + rows + '<p class="hint">' + t('appearance_hint') + '</p></div>';
}

function srow(ic, color, title, desc, ctl, cls) {
  return '<div class="srow ' + (cls || '') + '"><span class="schip" style="--c:' + color + '">' + icon(ic, 20) + '</span><div class="txt"><b>' + esc(title) + '</b><small>' + esc(desc || '') + '</small></div><div class="ctl">' + (ctl || '') + '</div></div>';
}
const sw = key => '<button class="switch' + (S.settings[key] ? ' on' : '') + '" data-act="toggle" data-key="' + key + '" role="switch"></button>';
const seg = (key, opts) => '<div class="seg">' + opts.map(o => '<button class="' + (S.settings[key] === o[0] ? 'on' : '') + '" data-act="set" data-key="' + key + '" data-val="' + esc(o[0]) + '">' + esc(o[1]) + '</button>').join('') + '</div>';
const rng = (key, min, max, step, unit, scale) => '<input type="range" min="' + min + '" max="' + max + '" step="' + step + '" value="' + S.settings[key] + '" data-range="' + key + '" data-unit="' + (unit || '') + '" style="width:170px"><b class="rv">' + S.settings[key] + (unit || '') + '</b>';
const fmtMB = n => (n / 1048576).toFixed(n > 1e8 ? 0 : 1) + ' MB';

function groupRows(html) {
  const tpl = document.createElement('div');
  tpl.innerHTML = html;
  const out = document.createElement('div');
  let g = null;
  Array.from(tpl.children).forEach(n => {
    if (n.classList.contains('srow') || (g && n.classList.contains('hint'))) {
      if (!g) { g = document.createElement('div'); g.className = 'group'; out.appendChild(g); }
      g.appendChild(n);
    } else { g = null; out.appendChild(n); }
  });
  return out.innerHTML;
}
function settingsSection(sec) {
  return groupRows(settingsSectionRaw(sec));
}
function settingsSectionRaw(sec) {
  const s = S.settings;
  const scan = S.scan.busy ? '<div class="scan-line"><i class="spin"></i>' + esc(S.scan.msg || t('scanning')) + '</div>' : '';
  if (sec === 'general') {
    return srow('globe', '#6aa8ff', t('language'), t('language_d'), '<select class="input" data-change="language">' + Object.keys(LANGS).map(k => '<option value="' + k + '"' + (s.language === k ? ' selected' : '') + '>' + LANGS[k] + '</option>').join('') + '</select>') +
      srow('pin', '#ff7eb6', t('on_top'), t('on_top_d'), sw('always_on_top')) +
      srow('controller', '#4cd68a', t('show_studio'), t('show_studio_d'), sw('show_studio')) +
      srow('eye', '#ffa94d', t('hide_missing'), t('hide_missing_d'), sw('hide_missing_launchers'));
  }
  if (sec === 'appearance') {
    const themes = '<div class="themes">' + Object.keys(THEMES).map(k => {
      const th = THEMES[k];
      return '<button class="theme' + (s.theme === k ? ' on' : '') + '" data-act="set" data-key="theme" data-val="' + k + '"><div class="pv"><i style="background:' + th.side + '"></i><i style="background:' + th.bg + '"></i><i style="background:' + th.panel + '"></i></div>' + k + '</button>';
    }).join('') + '</div>';
    const acc = '<div class="swatches">' + ACCENTS.map(c => '<button class="sw' + (s.accent_hex.toLowerCase() === c.toLowerCase() ? ' on' : '') + '" style="background:' + c + '" data-act="set" data-key="accent_hex" data-val="' + c + '">' + (s.accent_hex.toLowerCase() === c.toLowerCase() ? icon('check', 14) : '') + '</button>').join('') +
      '<input type="color" value="' + esc(/^#[0-9a-fA-F]{6}$/.test(s.accent_hex) ? s.accent_hex : '#33b5e5') + '" data-change="accent_color" title="' + t('custom_color') + '"></div>';
    return srow('palette', '#b388ff', t('theme'), t('theme_d'), '', 'col').replace('<div class="ctl"></div>', '<div class="ctl" style="flex-basis:100%;justify-content:flex-start">' + themes + '</div>') +
      srow('sparkle', '#33b5e5', t('accent'), t('accent_d'), acc) +
      srow('cards', '#a78bfa', t('card_size'), t('card_size_d'), seg('card_size', [['Small', t('small')], ['Medium', t('medium')], ['Large', t('large')]])) +
      srow('corner', '#a78bfa', t('corners'), t('corners_d'), seg('radius', [['Sharp', t('sharp')], ['Rounded', t('rounded')], ['Pill', t('pill')]])) +
      srow('scale', '#a78bfa', t('ui_scale'), t('ui_scale_d'), seg('ui_scale', Object.keys(SCALES).map(k => [k, k]))) +
      srow('sparkle', '#ff5c5c', t('newyear'), t('newyear_d'), seg('newyear', [['auto', t('ny_auto')], ['on', t('ny_on')], ['off', t('ny_off')]])) +
      srow('banner', '#a78bfa', t('show_hero'), t('show_hero_d'), sw('show_hero')) +
      srow('sidebar', '#a78bfa', t('sidebar_pos'), t('sidebar_pos_d'), seg('sidebar_pos', [['left', t('pos_left')], ['top', t('pos_top')], ['bottom', t('pos_bottom')], ['right', t('pos_right')]])) +
      srow('sidebar', '#a78bfa', t('compact_sidebar'), t('compact_sidebar_d'), sw('compact_sidebar')) +
      srow('sparkle', '#a78bfa', t('animations'), t('animations_d'), sw('animations')) +
      srow('sparkle', '#a78bfa', t('glass'), t('glass_d'), seg('glass', [['liquid', t('glass_liquid')], ['lens', t('glass_lens')], ['blur', t('glass_blur')], ['flat', t('glass_flat')]])) +
      (s.glass === 'lens' ? '<h3 class="sub-title">' + t('lens_title') + '</h3>' +
        srow('corner', '#6aa8ff', t('lens_bezel'), t('lens_bezel_d'), rng('lens_bezel', 6, 44, 1, ' px')) +
        srow('scale', '#6aa8ff', t('lens_depth'), t('lens_depth_d'), rng('lens_depth', 0.4, 3, 0.1, '×')) +
        srow('sparkle', '#ff7eb6', t('lens_rainbow'), t('lens_rainbow_d'), rng('lens_rainbow', 0, 8, 0.2, ' px')) +
        srow('eye', '#4cd68a', t('lens_blur'), t('lens_blur_d'), rng('lens_blur', 0, 14, 0.5, ' px')) +
        srow('palette', '#ffa94d', t('lens_saturate'), t('lens_saturate_d'), rng('lens_saturate', 100, 240, 5, '%')) +
        srow('sparkle', '#ffd84d', t('lens_bright'), t('lens_bright_d'), rng('lens_bright', 70, 150, 2, '%')) +
        srow('pin', '#ffd84d', t('lens_light'), t('lens_light_d'), rng('lens_light', 0, 360, 5, '°')) +
        srow('bolt', '#ffd84d', t('lens_shine'), t('lens_shine_d'), rng('lens_shine', 0, 100, 5, '%')) +
        srow('cards', '#a78bfa', t('lens_tint'), t('lens_tint_d'), rng('lens_tint', 0, 60, 2, '%')) +
        srow('play', '#33b5e5', t('lens_press'), t('lens_press_d'), rng('lens_press', 100, 135, 1, '%')) +
        '<div style="margin:6px 0 14px">' + btn(t('lens_reset'), 'lensreset', '', 'sm', 'refresh') + '</div>' : '') +
      srow('window', '#a78bfa', t('modal_blur'), t('modal_blur_d'), rng('modal_blur', 0, 30, 1, ' px')) +
      srow('eye', '#a78bfa', t('modal_bright'), t('modal_bright_d'), rng('modal_bright', 20, 120, 5, '%')) +
      srow('image', '#a78bfa', t('wallpaper'), t('wallpaper_d'), btn(t('choose'), 'pickwall', '', 'sm') + btn(t('reset'), 'resetwall', '', 'sm ghost')) +
      srow('eye', '#a78bfa', t('wallpaper_dim'), t('wallpaper_dim_d'), '<input type="range" min="0" max="100" value="' + (s.wallpaper_opacity || 0) + '" data-range="wallpaper_opacity" style="width:160px">');
  }
  if (sec === 'behavior') {
    return srow('window', '#ffa94d', t('tray_min'), t('tray_min_d'), sw('tray_on_minimize')) +
      srow('window', '#ffa94d', t('tray_launch'), t('tray_launch_d'), sw('tray_on_launch')) +
      srow('window', '#ffa94d', t('restore_game'), t('restore_game_d'), sw('restore_after_game')) +
      srow('window', '#ffa94d', t('close_tray'), t('close_tray_d'), sw('close_to_tray')) +
      srow('window', '#ffa94d', t('native_tb'), t('native_tb_d'), sw('native_titlebar')) +
      (S.info.tray ? '' : '<p class="hint">' + t('no_tray') + '</p>') +
      srow('bolt', '#ffa94d', t('glass_pause'), t('glass_pause_d'), sw('glass_pause')) +
      srow('window', '#ffa94d', t('minimize_launch'), t('minimize_launch_d'), sw('minimize_on_launch')) +
      srow('stop', '#ff5c5c', t('confirm_close'), t('confirm_close_d'), sw('confirm_close_game')) +
      srow('clock', '#ffa94d', t('default_sort'), t('default_sort_d'), seg('sort', [['name', t('sort_name')], ['recent', t('sort_recent')], ['size', t('sort_size')]]));
  }
  if (sec === 'minecraft') return MC.settingsHTML();
  if (sec === 'library') {
    const L = S.libs || {libraries: [], steam_path: ''};
    const items = L.libraries.map(l => '<div class="lib-item' + (l.exists ? '' : ' bad') + '">' + icon('drive', 20) + '<div class="p">' + esc(l.path) + '<small>' +
      (l.exists ? t('lib_games', {n: l.games}) : t('lib_missing')) + ' · ' + (l.manual ? t('lib_manual') : t('lib_auto')) + '</small></div>' +
      (l.manual ? '<button class="btn sm danger" data-act="rmlib" data-path="' + esc(l.path) + '">' + t('remove_lib') + '</button>' : '') + '</div>').join('');
    return scan + '<div class="srow col"><span class="schip" style="--c:#4cd68a">' + icon('drive', 20) + '</span><div class="txt"><b>' + t('steam_libs') + '</b><small>' + t('steam_libs_d') + '</small></div>' +
      '<div class="ctl">' + btn(t('add_library'), 'addlib', '', 'primary sm', 'plus') + '</div><div class="sub-list">' + (items || '') + '</div></div>' +
      srow('search', '#4cd68a', t('find_libs'), t('find_libs_d'), btn(t('find_libs'), 'findlibs', S.scan.busy ? 'disabled' : '', 'sm')) +
      srow('refresh', '#4cd68a', t('rescan'), t('rescan_d'), btn(t('rescan'), 'rescan', S.scan.busy ? 'disabled' : '', 'sm')) +
      srow('drive', '#4cd68a', t('deep_scan'), t('deep_scan_d'), btn(t('deep_scan'), 'deepscan', S.scan.busy ? 'disabled' : '', 'sm')) +
      srow('broom', '#4cd68a', t('clear_cache'), t('clear_cache_d', {size: fmtMB(S.cacheSize)}), btn(t('clear'), 'clearcache', '', 'sm'));
  }
  if (sec === 'discord') {
    const d = S.discord || {};
    const st = !s.discord_activity ? t('discord_off') : d.connected ? t('discord_connected') : t('discord_waiting');
    return srow('chat', '#7c8cff', t('discord_on'), t('discord_on_d'), sw('discord_activity')) +
      srow('info', '#7c8cff', t('discord_status'), st, '') + srow('tag', '#7c8cff', t('discord_app'), S.info.client_id || '', '');
  }
  if (sec === 'updates') {
    return srow('download', '#33b5e5', t('check_start'), t('check_start_d'), sw('check_updates')) +
      srow('refresh', '#33b5e5', t('check_now'), t('check_now_d'), btn(t('check_now'), 'checkupd', '', 'sm')) +
      srow('tag', '#33b5e5', t('version'), S.info.version || '', '') + srow('github', '#33b5e5', t('repository'), S.info.repo || '', S.info.repo ? btn(t('open'), 'openurl', 'data-url="https://github.com/' + esc(S.info.repo) + '"', 'sm', 'ext') : '');
  }
  return '<div class="srow"><img src="logo.png" style="width:56px;height:56px;border-radius:14px"><div class="txt"><b style="font-size:1.1rem">JEMPER ' + esc(S.info.version) + '</b><small>' + t('about_text') + '</small></div></div>' +
    srow('github', '#9aa4b5', t('repository'), S.info.repo || '', S.info.repo ? btn(t('open'), 'openurl', 'data-url="https://github.com/' + esc(S.info.repo) + '"', 'sm', 'ext') : '') +
    srow('folder', '#9aa4b5', t('data_folder'), S.info.app_dir || t('data_folder_d'), btn(t('open_folder'), 'openpath', 'data-path="' + esc(S.info.app_dir || '') + '"', 'sm'));
}
async function fillSettings() {
  if (S.section === 'library') { S.libs = await api('libraries'); S.cacheSize = (await api('cache_size')) || 0; }
  const c = $('.scontent');
  if (!c) return;
  c.innerHTML = '<h2>' + t('cat_' + S.section) + '</h2><p>' + t('d_' + S.section) + '</p>' + settingsSection(S.section);
  c.classList.remove('swap'); void c.offsetWidth; c.classList.add('swap');
  LG.scan();
}
async function renderSettings() {
  if (S.section === 'library') { S.libs = await api('libraries'); S.cacheSize = (await api('cache_size')) || 0; }
  const nav = SECTIONS.map(x => '<button class="' + (S.section === x[0] ? 'active' : '') + '" data-act="section" data-sec="' + x[0] + '"><span class="schip" style="--c:' + x[2] + '">' + icon(x[1], 19) + '</span>' + t('cat_' + x[0]) + '</button>').join('');
  const keep = $('#page').scrollTop;
  $('#page').innerHTML = '<div class="settings"><div class="snav"><h1>' + t('settings') + '</h1>' + nav + '</div><div class="scontent"><h2>' + t('cat_' + S.section) + '</h2><p>' + t('d_' + S.section) + '</p>' + settingsSection(S.section) + '</div></div>';
  $('#page').scrollTop = keep;
}

function render(quiet) {
  setTimeout(() => LG.scan(), 30);
  clearTimeout(S.searchT);
  renderSidebar();
  const page = $('#page');
  if (!quiet) { page.style.animation = 'none'; void page.offsetWidth; page.style.animation = ''; }
  ambientForView();
  if (S.view === 'home') renderHome();
  else if (S.view === 'library') renderLibrary();
  else if (S.view === 'game') renderGame();
  else if (S.view === 'settings') renderSettings();
  else if (S.view === 'mc') MC.render();
}
function renderUpdateBar() {
  setTimeout(() => LG.scan(), 30);
  const bar = $('#update-bar'), u = S.update;
  if (!u) { bar.hidden = true; return; }
  bar.hidden = false;
  bar.innerHTML = icon('download', 18) + '<b>' + (u.kind === 'revised' ? t('update_revised') : t('update_found')) + ': ' + esc(u.version) + '</b><span class="grow">(' + t('version') + ' ' + esc(S.info.version) + ')</span>' +
    btn(t('update_notes'), 'updnotes', '', 'sm') + btn(t('update_later'), 'updskip', '', 'sm ghost') + btn(t('update_download'), 'upddl', '', 'sm primary', 'download') + '<button class="btn sm ghost icon" data-act="upddismiss">' + icon('close', 14) + '</button>';
}

async function addGameDialog(existing) {
  const c = existing ? existing.custom : {name: '', target: '', appid: ''};
  const body = '<div class="field"><label>' + t('name') + '</label><input class="input" id="g-name" placeholder="' + esc(t('display_name')) + '" value="' + esc(c.name) + '"></div>' +
    '<div class="field"><label>' + t('target') + '</label><input class="input" id="g-target" placeholder="' + esc(t('path_hint')) + '" value="' + esc(c.target) + '">' +
    '<div class="row" style="margin-top:6px"><button class="btn sm" id="g-exe">' + t('browse_exe') + '</button><button class="btn sm" id="g-folder">' + t('browse_folder') + '</button></div></div>' +
    '<div class="field"><label>' + t('art_appid') + '</label><input class="input" id="g-appid" placeholder="' + esc(t('appid_hint')) + '" value="' + esc(c.appid) + '"></div>';
  const p = modal(existing ? t('edit') : t('add_game'), body, [
    {text: t('cancel'), value: null},
    {text: t('save'), cls: 'primary', onClick: async root => {
      const r = await api('save_custom', existing ? existing.id : '', $('#g-name', root).value, $('#g-target', root).value, $('#g-appid', root).value);
      if (!r || !r.ok) { toast((r && r.error) || t('error'), 'error'); return false; }
      return r;
    }}
  ]);
  setTimeout(() => {
    const pick = async mode => {
      const path = await api('pick_path', mode);
      if (!path) return;
      $('#g-target').value = path;
      if (!$('#g-name').value) $('#g-name').value = path.replace(/[\\/]+$/, '').split(/[\\/]/).pop().replace(/\.[^.]+$/, '');
    };
    const e = $('#g-exe'), f = $('#g-folder');
    if (e) e.onclick = () => pick('file');
    if (f) f.onclick = () => pick('folder');
  }, 0);
  const res = await p;
  if (res && res.ok) {
    await refreshGames();
    S.view = 'library'; S.prev = 'library';
    await openGame(res.id);
  }
}

async function doPlay(id) {
  const r = await api('play', id);
  if (r && r.ok) { S.launching.push(id); syncState(); return; }
  if (r && r.not_found) {
    const g = gameById(id);
    const go = await confirmBox(t('not_found_title', {name: g ? g.name : ''}), t('not_found_text'), t('scan_drives'));
    if (go) { await api('deep_scan'); }
  } else await alertBox(t('launch_failed'), (r && r.error) || '');
}
async function doStop(id) {
  const g = gameById(id);
  if (S.settings.confirm_close_game) { if (!(await confirmBox(g ? g.name : '', t('close_game_q'), t('close_game'), true))) return; }
  S.stopping.push(id); syncState();
  await api('stop', id);
}

document.addEventListener('click', async e => {
  const el = e.target.closest('[data-act]');
  if (!el || el.disabled) return;
  const d = el.dataset, act = d.act;
  if (['fav', 'play', 'stop'].includes(act)) e.stopPropagation();
  switch (act) {
    case 'nav':
      S.view = d.view; if (d.filter) S.filter = d.filter; else if (d.view === 'library' && S.view !== 'library') S.filter = S.filter || 'all';
      render(); break;
    case 'open': openGame(d.id); break;
    case 'back': S.view = S.prev || 'home'; render(); break;
    case 'filter': S.filter = d.filter; renderLibrary(); break;
    case 'fav': {
      const on = await api('toggle_favorite', d.id);
      const g = gameById(d.id); if (g) g.favorite = on;
      if (S.view === 'game') renderGame(); else if (S.view === 'library') renderLibrary(); else renderHome();
      break;
    }
    case 'play': doPlay(d.id); break;
    case 'stop': doStop(d.id); break;
    case 'addgame': addGameDialog(null); break;
    case 'editgame': addGameDialog(S.detail); break;
    case 'removegame': {
      if (await confirmBox(t('remove'), t('remove_q', {name: S.detail.name}), t('remove'), true)) {
        await api('remove_custom', S.detail.id); await refreshGames(); S.view = 'library'; S.prev = 'library'; render();
      }
      break;
    }
    case 'openpath': {
      const path = d.custom ? (S.detail && S.detail.path ? await (async () => { const r = await api('game_folder', S.detail.id); return r; })() : '') : d.path;
      const r = await api('open_folder', path);
      if (r && !r.ok) toast(t('folder_missing') + ': ' + r.error, 'error');
      break;
    }
    case 'mcfolder': { const r = await api('open_mc_folder', d.key); if (r && !r.ok) toast(r.error, 'error'); break; }
    case 'steamact': api('steam_action', S.current, d.sa); break;
    case 'uninstall':
      if (await confirmBox(t('uninstall'), t('uninstall_q', {name: S.detail.name}), t('uninstall'), true)) api('steam_action', S.current, 'uninstall');
      break;
    case 'bloxsettings': { const r = await api('bloxstrap_settings'); if (r && !r.ok) toast(r.error, 'error'); break; }
    case 'locate': if (await api('locate', d.what)) { await refreshGames(); S.detail = await api('game_detail', S.current); render(); } break;
    case 'resetpath': await api('reset_path', d.what); await refreshGames(); S.detail = await api('game_detail', S.current); render(); break;
    case 'setram': {
      const r = await api('set_ram', $('#ram-profile').value, +$('#ram-range').value);
      if (r && r.ok) await alertBox(t('apply_done'), t('mem_saved', {gb: $('#ram-range').value})); else toast((r && r.error) || t('error'), 'error');
      break;
    }
    case 'pickart': {
      const r = await api('pick_art', S.current, d.kind);
      if (!r) toast(t('error') + ': see jemper.log', 'error');
      if (r && r.error) toast(r.error, 'error');
      if (r && r.ok) { artCache.clear(); S.detail = await api('game_detail', S.current); render(); }
      break;
    }
    case 'clearart': await api('clear_art', S.current, d.kind); artCache.clear(); S.detail = await api('game_detail', S.current); render(); break;
    case 'section':
      S.section = d.sec;
      if ($('.scontent')) { $$('.snav button').forEach(b => b.classList.toggle('active', b.dataset.sec === d.sec)); await fillSettings(); } else render();
      break;
    case 'set': await setSetting(d.key, d.val); break;
    case 'toggle': await setSetting(d.key, !S.settings[d.key]); break;
    case 'pickwall': if (await api('pick_wallpaper')) { await loadWallpaper(); } break;
    case 'resetwall': await api('reset_wallpaper'); await loadWallpaper(); break;
    case 'addlib': {
      const r = await api('add_library');
      if (r && r.ok) toast(t('lib_added'), 'ok'); else if (r && r.error) toast(t('lib_bad'), 'error');
      S.view = S.view === 'home' || S.view === 'library' ? S.view : 'settings';
      if (S.view === 'settings') render();
      break;
    }
    case 'rmlib': await api('remove_library', d.path); setTimeout(() => S.view === 'settings' && render(), 300); break;
    case 'findlibs': await api('find_libraries'); render(); break;
    case 'rescan': await api('rescan'); render(); break;
    case 'deepscan': await api('deep_scan'); if (S.view === 'settings') render(); break;
    case 'clearcache': await api('reset_cache'); artCache.clear(); toast(t('cleared'), 'ok'); render(); break;
    case 'lensreset': {
      const defs = {lens_bezel: 26, lens_depth: 1.5, lens_rainbow: 2, lens_blur: 2.5, lens_saturate: 155, lens_bright: 106, lens_light: 325, lens_shine: 90, lens_tint: 14, lens_press: 112};
      for (const k in defs) { S.settings[k] = defs[k]; api('set_setting', k, defs[k]); }
      applyTheme(); render(true); break;
    }
    case 'checkupd': await api('check_updates', true); break;
    case 'openurl': api('open_url', d.url); break;
    case 'upddl': await api('update_download'); S.update = null; renderUpdateBar(); break;
    case 'updnotes': alertBox(S.update.name || S.update.version, (S.update.notes || t('no_notes')).slice(0, 900)); break;
    case 'updskip': await api('skip_update'); S.update = null; renderUpdateBar(); break;
    case 'upddismiss': await api('dismiss_update'); S.update = null; renderUpdateBar(); break;
  }
});
document.addEventListener('change', async e => {
  const el = e.target.closest('[data-change]');
  if (!el) return;
  const k = el.dataset.change;
  if (k === 'sort') { S.sort = el.value; renderLibrary(); }
  else if (k === 'language') await setSetting('language', el.value);
  else if (k === 'accent_color') await setSetting('accent_hex', el.value);
  else if (k === 'mcfolder') { if (el.value) { const r = await api('open_mc_folder', el.value); if (r && !r.ok) toast(r.error, 'error'); el.value = ''; } }
});
document.addEventListener('input', e => {
  if (e.target.id === 'lib-search') {
    S.search = e.target.value;
    clearTimeout(S.searchT);
    S.searchT = setTimeout(() => { if (S.view !== 'library') return; const pos = e.target.selectionStart; renderLibrary(); const inp = $('#lib-search'); inp.focus(); inp.setSelectionRange(pos, pos); }, 140);
  } else if (e.target.dataset && e.target.dataset.range) {
    S.settings[e.target.dataset.range] = +e.target.value;
    const rv = e.target.parentNode.querySelector('.rv'); if (rv) rv.textContent = e.target.value + (e.target.dataset.unit || '');
    applyTheme();
    clearTimeout(S.rangeT); S.rangeT = setTimeout(() => api('set_setting', e.target.dataset.range, +e.target.value), 250);
  }
});
document.addEventListener('keydown', e => { if (e.key === 'Escape') { const m = $('.modal-back'); if (m) m.dispatchEvent(new MouseEvent('mousedown', {bubbles: true})); } });
document.addEventListener('contextmenu', e => e.preventDefault());

function nyActive() {
  const m = S.settings.newyear || 'auto';
  if (m === 'on') return true;
  if (m === 'off') return false;
  const d = new Date(), mo = d.getMonth(), day = d.getDate();
  return (mo === 11 && day >= 15) || (mo === 0 && day <= 10);
}
function nyDays() {
  const now = new Date();
  if (now.getMonth() === 0 && S.settings.newyear !== 'on') return 0;
  const y = now.getMonth() === 11 ? now.getFullYear() + 1 : now.getFullYear();
  return Math.max(0, Math.ceil((new Date(y, 0, 1) - now) / 864e5));
}
const NY = { el: null, cv: null, ctx: null, flakes: [], raf: 0, last: 0, w: 0, h: 0 };
const TREE_SVG = '<svg viewBox="0 0 120 170" width="120" height="170"><defs><linearGradient id="tg" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#3fcf7a"/><stop offset="1" stop-color="#127a46"/></linearGradient></defs><rect x="52" y="146" width="16" height="20" rx="3" fill="#8a5a33"/><path d="M60 52 L100 100 H20 Z" fill="url(#tg)"/><path d="M60 28 L96 74 H24 Z" fill="url(#tg)"/><path d="M60 82 L108 144 H12 Z" fill="url(#tg)"/><path d="M60 6 l5 12 13 1-10 9 3 13-11-7-11 7 3-13-10-9 13-1z" fill="#ffd84d"/>' +
  [[60, 40, '#ff5c5c'], [44, 62, '#5cc8ff'], [76, 66, '#ffd84d'], [34, 100, '#ff5c9d'], [62, 96, '#ffd84d'], [88, 104, '#5cc8ff'], [26, 132, '#ffd84d'], [56, 126, '#ff5c5c'], [90, 132, '#c58bff']].map((o, i) => '<circle class="bulb" style="animation-delay:' + (i * .35) + 's" cx="' + o[0] + '" cy="' + o[1] + '" r="4.5" fill="' + o[2] + '"/>').join('') + '</svg>';
function nyBuild() {
  if (NY.el) return;
  const el = document.createElement('div');
  el.id = 'ny';
  el.innerHTML = '<canvas id="snow"></canvas><div id="garland"></div><div id="tree">' + TREE_SVG + '</div>';
  document.body.appendChild(el);
  NY.el = el; NY.cv = $('#snow', el); NY.ctx = NY.cv.getContext('2d');
  addEventListener('resize', nyResize);
}
function nyResize() {
  if (!NY.el) return;
  const dpr = Math.min(2, devicePixelRatio || 1);
  NY.w = innerWidth; NY.h = innerHeight;
  NY.cv.width = NY.w * dpr; NY.cv.height = NY.h * dpr;
  NY.ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  const n = Math.round(Math.min(160, Math.max(70, NY.w * NY.h / 9000)));
  while (NY.flakes.length < n) NY.flakes.push(nyFlake(true));
  NY.flakes.length = n;
  const g = $('#garland', NY.el);
  const count = Math.ceil(NY.w / 44), cols = ['#ff5c5c', '#ffd84d', '#5cc8ff', '#3ddc84', '#ff5c9d', '#c58bff'];
  let pts = [], bulbs = '';
  for (let i = 0; i <= count; i++) {
    const x = i * 44 + 10, ph = (x % 220) / 220, y = 8 + 20 * Math.sin(Math.PI * ph);
    pts.push(x + ',' + y.toFixed(1));
    if (i % 1 === 0) bulbs += '<i style="left:' + x + 'px;top:' + (y + 2).toFixed(1) + 'px;--c:' + cols[i % cols.length] + ';animation-delay:' + ((i % 6) * .3) + 's"></i>';
  }
  g.innerHTML = '<svg width="' + NY.w + '" height="44"><polyline points="' + pts.join(' ') + '" fill="none" stroke="rgba(255,255,255,.3)" stroke-width="1.5"/></svg>' + bulbs;
}
function nyFlake(init) {
  const r = Math.random();
  return { x: Math.random() * (NY.w || innerWidth), y: init ? Math.random() * (NY.h || innerHeight) : -10, r: 1 + r * r * 3.6, v: 28 + r * 60, s: Math.random() * 6.28, a: .45 + r * .5 };
}
function nyFrame(ts) {
  if (!NY.raf) return;
  const dt = Math.min(.05, (ts - NY.last) / 1000 || .016); NY.last = ts;
  const c = NY.ctx; c.clearRect(0, 0, NY.w, NY.h); c.fillStyle = '#fff';
  const wind = Math.sin(ts / 4000) * 18;
  for (const f of NY.flakes) {
    f.y += f.v * dt; f.s += dt * 1.4; f.x += (Math.sin(f.s) * 14 + wind) * dt;
    if (f.y > NY.h + 8 || f.x < -20 || f.x > NY.w + 20) Object.assign(f, nyFlake(false), { x: Math.random() * NY.w });
    c.globalAlpha = f.a; c.beginPath(); c.arc(f.x, f.y, f.r, 0, 6.2832); c.fill();
  }
  c.globalAlpha = 1;
  NY.raf = requestAnimationFrame(nyFrame);
}
function nySync() {
  const on = nyActive();
  document.body.classList.toggle('ny', on);
  if (on) { nyBuild(); NY.el.hidden = false; nyResize(); NY.el.className = 'ny-pos-' + (S.settings.sidebar_pos || 'left'); }
  else if (NY.el) NY.el.hidden = true;
  const run = on && !S.suspended && !document.hidden && !document.body.classList.contains('no-anim');
  if (run && !NY.raf) { NY.last = performance.now(); NY.raf = requestAnimationFrame(nyFrame); }
  else if (!run && NY.raf) { cancelAnimationFrame(NY.raf); NY.raf = 0; if (NY.ctx) NY.ctx.clearRect(0, 0, NY.w, NY.h); }
}
function updateSuspend() {
  const busy = (S.running && S.running.length) || (S.mcRunning && S.mcRunning.length);
  const want = S.settings.glass_pause !== false && !!(document.hidden || (busy && !document.hasFocus()));
  if (want !== !!S.suspended) { S.suspended = want; applyTheme(); }
  nySync();
}
document.addEventListener('visibilitychange', updateSuspend);
window.addEventListener('blur', () => setTimeout(updateSuspend, 50));
window.addEventListener('focus', () => setTimeout(updateSuspend, 50));
async function poll() {
  const p = await api('poll');
  if (!p) return;
  for (const x of p.toasts || []) toast(x.text.startsWith('t:') ? t(x.text.slice(2)) : x.text, x.kind);
  if (p.mc && typeof MC !== 'undefined') MC.onPoll(p.mc);
  const runChanged = JSON.stringify([p.running, p.launching, p.stopping]) !== JSON.stringify([S.running, S.launching, S.stopping]);
  S.mcRunning = (p.mc && p.mc.running) || []; S.running = p.running; S.launching = p.launching; S.stopping = p.stopping; updateSuspend();
  const upd = JSON.stringify(p.update) !== JSON.stringify(S.update);
  S.update = p.update;
  if (upd) renderUpdateBar();
  const dc = JSON.stringify(p.discord) !== JSON.stringify(S.discord);
  S.discord = p.discord;
  const scanChanged = p.scan.busy !== S.scan.busy || (p.scan.busy && p.scan.msg !== S.scan.msg);
  S.scan = p.scan;
  if (p.rev !== S.rev) {
    await refreshGames();
    if (S.view === 'game') S.detail = await api('game_detail', S.current);
    render(true);
  } else {
    if (runChanged) syncState();
    if ((scanChanged || dc) && S.view === 'settings') render(true);
  }
}

async function main() {
  await new Promise(r => { if (window.pywebview && window.pywebview.api) r(); else window.addEventListener('pywebviewready', () => r()); });
  api('boot');
  for (;;) {
    const b = await api('boot_status');
    if (b) { $('#splash-fill').style.width = b.pct + '%'; $('#splash-msg').textContent = b.msg; if (b.done) break; }
    await sleep(150);
  }
  S.info = (await api('info')) || {};
  const st = await api('get_settings');
  S.settings = Object.assign({}, st);
  S.sort = S.settings.sort || 'name';
  LANG = LANGS[S.settings.language] ? S.settings.language : 'en';
  await refreshGames();
  setupTopbar();
  $('#tb-title').textContent = 'Jemper ' + (S.info.version || '');
  $('#app').hidden = false;
  await loadWallpaper();
  applyTheme();
  render();
  $('#splash').classList.add('hide');
  setTimeout(() => $('#splash').remove(), 500);
  poll();
  setInterval(poll, 1500);
}
function ddLabel(sel) { const o = sel.options[sel.selectedIndex]; return o ? o.text : ''; }
function closeDD() { $$('.dd-menu').forEach(m => m.remove()); $$('.dd-btn.open').forEach(b => b.classList.remove('open')); }
function enhanceSelects() {
  $$('select.input:not([data-dd])').forEach(sel => {
    sel.dataset.dd = '1'; sel.style.display = 'none';
    const b = document.createElement('button');
    b.type = 'button'; b.className = 'input dd-btn';
    b.innerHTML = '<span>' + esc(ddLabel(sel)) + '</span>' + icon('back', 14).replace('<svg ', '<svg style="transform:rotate(-90deg)" ');
    sel.after(b);
    b.addEventListener('click', e => {
      e.stopPropagation();
      if (b.classList.contains('open')) { closeDD(); return; }
      closeDD();
      b.classList.add('open');
      const m = document.createElement('div');
      m.className = 'dd-menu';
      m.innerHTML = Array.from(sel.options).map((o, i) => '<button type="button" class="dd-item' + (i === sel.selectedIndex ? ' on' : '') + '" data-i="' + i + '">' + esc(o.text) + (i === sel.selectedIndex ? icon('check', 14) : '') + '</button>').join('');
      document.body.appendChild(m);
      const r = b.getBoundingClientRect();
      m.style.minWidth = Math.max(r.width, 160) + 'px';
      const mh = m.offsetHeight, below = innerHeight - r.bottom;
      m.style.left = Math.min(r.left, innerWidth - m.offsetWidth - 10) + 'px';
      m.style.top = (below > mh + 12 || below > r.top ? r.bottom + 6 : r.top - mh - 6) + 'px';
      const avail = Math.max(160, Math.max(below, r.top) - 20);
      if (mh > avail) { m.style.maxHeight = avail + 'px'; m.classList.add('scroll'); }
      m.addEventListener('click', ev => {
        const it = ev.target.closest('.dd-item');
        if (!it) return;
        sel.selectedIndex = +it.dataset.i;
        sel.dispatchEvent(new Event('change', {bubbles: true}));
        b.firstChild.textContent = sel.dataset.change === 'mcfolder' ? sel.options[0].text : ddLabel(sel);
        closeDD();
      });
      LG.now();
    });
  });
}
document.addEventListener('mousedown', e => { if (!e.target.closest('.dd-menu, .dd-btn')) closeDD(); });
document.addEventListener('keydown', e => { if (e.key === 'Escape') closeDD(); });
window.addEventListener('blur', closeDD);
(function () {
  let q = null;
  const run = () => { q = null; enhanceSelects(); LG.scan(); };
  const mo = new MutationObserver(() => { if (!q) q = setTimeout(run, 30); });
  ['#page', '#modal-root'].forEach(sel => { const el = $(sel); if (el) mo.observe(el, {childList: true, subtree: true}); });
})();
const WIN_ICONS = {min: '<svg viewBox="0 0 12 12"><path d="M1 6h10"/></svg>', max: '<svg viewBox="0 0 12 12"><rect x="1.5" y="1.5" width="9" height="9"/></svg>', close: '<svg viewBox="0 0 12 12"><path d="M1 1l10 10M11 1L1 11"/></svg>'};
function setupTopbar() {
  if (!S.info.frameless) return;
  document.body.classList.add('has-tb');
  $('#topbar').hidden = false; $('#edges').hidden = false;
  $$('#topbar [data-win]').forEach(b => b.innerHTML = WIN_ICONS[b.dataset.win]);
  $('#topbar').addEventListener('click', async e => {
    const b = e.target.closest('[data-win]'); if (!b) return;
    await api('window_op', b.dataset.win);
  });
  $('#topbar .tb-drag').addEventListener('dblclick', () => api('window_op', 'max'));
  let drag = null, busy = false;
  $('#edges').addEventListener('pointerdown', async e => {
    const el = e.target.closest('[data-edge]'); if (!el) return;
    const r = await api('window_rect'); if (!r) return;
    drag = {edge: el.dataset.edge, sx: e.screenX, sy: e.screenY, r, k: window.devicePixelRatio || 1};
    el.setPointerCapture(e.pointerId);
  });
  window.addEventListener('pointermove', async e => {
    if (!drag || busy) return;
    busy = true;
    const d = drag, dx = e.screenX - d.sx, dy = e.screenY - d.sy, r = d.r;
    let x = r.x, y = r.y, w = r.w, h = r.h;
    if (d.edge.includes('e')) w += dx;
    if (d.edge.includes('s')) h += dy;
    if (d.edge.includes('w')) { w -= dx; x += dx; }
    if (d.edge.includes('n')) { h -= dy; y += dy; }
    w = Math.max(980, w); h = Math.max(620, h);
    await api('window_set', x, y, w, h);
    busy = false;
  });
  window.addEventListener('pointerup', () => { drag = null; });
}
const QS_ITEMS = [
  ['cycle', 'glass', 'sparkle', 'glass'], ['cycle', 'sidebar_pos', 'sidebar', 'sidebar_pos'],
  ['toggle', 'tray_on_minimize', 'window', 'tray_min'], ['toggle', 'tray_on_launch', 'window', 'tray_launch'],
  ['toggle', 'glass_pause', 'bolt', 'glass_pause'], ['toggle', 'always_on_top', 'pin', 'on_top'],
  ['toggle', 'compact_sidebar', 'sidebar', 'compact_sidebar'], ['toggle', 'animations', 'sparkle', 'animations'],
  ['all', '', 'settings', 'all_settings']
];
const QS_VALUES = {
  glass: [['liquid', 'glass_liquid'], ['lens', 'glass_lens'], ['blur', 'glass_blur'], ['flat', 'glass_flat']],
  sidebar_pos: [['left', 'pos_left'], ['top', 'pos_top'], ['bottom', 'pos_bottom'], ['right', 'pos_right']]
};
function qsHTML() {
  return '<button type="button" aria-label="' + esc(t('quick_settings')) + '"><svg class="ic" width="6" height="22" viewBox="0 0 6 22" fill="currentColor"><circle cx="3" cy="3" r="2.4"/><circle cx="3" cy="11" r="2.4"/><circle cx="3" cy="19" r="2.4"/></svg></button><div class="qs-list">' +
    QS_ITEMS.map((x, i) => '<button type="button" class="qs-item" data-qs="' + x[0] + '" data-key="' + x[1] + '" data-i="' + i + '">' + icon(x[2], 18) + '<span class="lbl"></span><span class="val"></span><span class="chk">' + icon('check', 15) + '</span></button>').join('') + '</div>';
}
function syncQS() {
  const root = $('.qs');
  if (!root) return;
  const btn = $('.qs > button', root); if (btn) btn.setAttribute('aria-label', t('quick_settings'));
  $$('.qs-item', root).forEach(el => {
    const x = QS_ITEMS[+el.dataset.i], key = x[1];
    $('.lbl', el).textContent = t(x[3]);
    if (x[0] === 'cycle') { const v = QS_VALUES[key].find(o => o[0] === S.settings[key]); $('.val', el).textContent = v ? t(v[1]) : ''; }
    else if (x[0] === 'toggle') el.classList.toggle('on', !!S.settings[key]);
  });
}
function qsPlace(root) {
  const list = $('.qs-list', root), r = $('.qs > button, button', root).getBoundingClientRect();
  const pos = S.settings.sidebar_pos || 'left';
  list.style.display = 'flex';
  const w = list.offsetWidth, h = list.offsetHeight;
  let x, y;
  if (pos === 'left') { x = r.right + 12; y = r.bottom - h; }
  else if (pos === 'right') { x = r.left - w - 12; y = r.bottom - h; }
  else if (pos === 'top') { x = r.right - w; y = r.bottom + 12; }
  else { x = r.right - w; y = r.top - h - 12; }
  list.style.left = Math.max(10, Math.min(innerWidth - w - 10, x)) + 'px';
  list.style.top = Math.max(10, Math.min(innerHeight - h - 10, y)) + 'px';
}
function qsClose(root) {
  try { const c = window.LiquidGlass && LiquidGlass.get(root); if (c && c.opened) c.close(); } catch (e) {}
  root.classList.remove('open');
  const l = $('.qs-list', root);
  if (l && !root.hasAttribute('data-glass')) { l.style.display = ''; l.style.left = ''; l.style.top = ''; }
}
function qsRebuild() {
  const root = $('.qs');
  if (!root || !root.hasAttribute('data-glass')) return;
  qsClose(root);
  root.removeAttribute('data-glass');
  setTimeout(() => LG.now(), 120);
}
function setupQuick() {
  const root = $('.qs');
  if (!root || root.dataset.ready) return;
  root.dataset.ready = '1';
  const closeFallback = () => { root.classList.remove('open'); const l = $('.qs-list', root); if (l && !root.hasAttribute('data-glass')) { l.style.display = ''; l.style.left = ''; l.style.top = ''; } };
  root.addEventListener('click', e => {
    if (root.hasAttribute('data-glass')) return;
    const b = e.target.closest('.qs > button');
    if (b) { e.stopPropagation(); if (root.classList.contains('open')) closeFallback(); else { root.classList.add('open'); qsPlace(root); LG.now(); } }
  });
  document.addEventListener('mousedown', e => { if (!root.hasAttribute('data-glass') && !e.target.closest('.qs')) closeFallback(); });
  document.addEventListener('keydown', e => { if (e.key === 'Escape') closeFallback(); });
  $$('.qs-item', root).forEach(el => el.addEventListener('click', async e => {
    const x = QS_ITEMS[+el.dataset.i];
    if (x[0] === 'all') { closeFallback(); S.view = 'settings'; render(); return; }
    e.preventDefault();
    const key = x[1];
    if (key === 'glass') { qsClose(root); await sleep(450); }
    let val;
    if (x[0] === 'toggle') val = !S.settings[key];
    else { const opts = QS_VALUES[key], i = opts.findIndex(o => o[0] === S.settings[key]); val = opts[(i + 1) % opts.length][0]; }
    await setSetting(key, val, false);
    if (key === 'sidebar_pos' || key === 'compact_sidebar') { renderSidebar(); qsClose(root); }
    syncQS();
    if (S.view === 'settings') fillSettings();
    if (!root.hasAttribute('data-glass') && root.classList.contains('open')) qsPlace(root);
  }));
  syncQS();
}
function cmdItems(q) {
  const ql = q.trim().toLowerCase();
  const views = NAVS.map(n => ({ k: 'view:' + n[0], label: n[2] ? t(n[2]) : 'Minecraft', ic: n[1], run: () => { S.view = n[0]; render(); } }));
  const acts = [{ k: 'add', label: t('add_game'), ic: 'plus', run: () => { const b = $('.add-btn'); if (b) b.click(); } }];
  const games = (S.games || []).map(g => ({ k: 'game:' + g.id, label: g.name, sub: g.subtitle, ic: 'controller', run: () => openGame(g.id) }));
  const all = [...games, ...views, ...acts];
  return (ql ? all.filter(x => x.label.toLowerCase().includes(ql) || (x.sub || '').toLowerCase().includes(ql)) : all).slice(0, 9);
}
function closeCmd() { const c = $('#cmdk'); if (c) c.remove(); }
function openCmd() {
  if ($('#cmdk')) { closeCmd(); return; }
  const w = document.createElement('div');
  w.id = 'cmdk'; w.className = 'modal-back';
  w.innerHTML = '<div class="modal cmdk"><div class="searchbox">' + icon('search', 18) + '<input class="input" id="cmd-in" placeholder="' + esc(t('cmd_ph')) + '" autocomplete="off"></div><div class="cmd-list"></div></div>';
  $('#modal-root').appendChild(w);
  let sel = 0, items = [];
  const list = $('.cmd-list', w), inp = $('#cmd-in', w);
  const draw = () => {
    items = cmdItems(inp.value); sel = Math.min(sel, Math.max(0, items.length - 1));
    list.innerHTML = items.map((x, i) => '<button class="cmd-item' + (i === sel ? ' on' : '') + '" data-i="' + i + '">' + icon(x.ic, 18) + '<span>' + esc(x.label) + '</span><small>' + esc(x.sub || '') + '</small></button>').join('') || '<div class="hint" style="padding:14px">' + t('no_results') + '</div>';
  };
  const go = i => { const x = items[i]; if (!x) return; closeCmd(); x.run(); };
  inp.addEventListener('input', () => { sel = 0; draw(); });
  inp.addEventListener('keydown', e => {
    if (e.key === 'ArrowDown') { sel = Math.min(items.length - 1, sel + 1); draw(); e.preventDefault(); }
    else if (e.key === 'ArrowUp') { sel = Math.max(0, sel - 1); draw(); e.preventDefault(); }
    else if (e.key === 'Enter') go(sel);
    else if (e.key === 'Escape') closeCmd();
  });
  list.addEventListener('click', e => { const b = e.target.closest('.cmd-item'); if (b) go(+b.dataset.i); });
  w.addEventListener('mousedown', e => { if (e.target === w) closeCmd(); });
  draw(); inp.focus();
}
document.addEventListener('keydown', e => { if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') { e.preventDefault(); openCmd(); } });
main();

(function () {
  const PRESS = '.btn, .chip, .add-btn, .nav, .seg button, .snav button';
  let held = null, ox = 0, oy = 0;
  const lens = () => false;
  document.addEventListener('pointerdown', e => {
    if (!lens() || e.button) return;
    const b = e.target.closest(PRESS);
    if (!b || b.disabled) return;
    held = b; const r = b.getBoundingClientRect(); ox = r.left + r.width / 2; oy = r.top + r.height / 2;
    b.classList.add('pressed');
  });
  document.addEventListener('pointermove', e => {
    if (!held) return;
    const dx = Math.max(-7, Math.min(7, (e.clientX - ox) * 0.12)), dy = Math.max(-5, Math.min(5, (e.clientY - oy) * 0.12));
    held.style.setProperty('--px', dx.toFixed(1) + 'px'); held.style.setProperty('--py', dy.toFixed(1) + 'px');
  });
  const up = () => { if (!held) return; held.classList.remove('pressed'); held.style.removeProperty('--px'); held.style.removeProperty('--py'); held = null; };
  window.addEventListener('pointerup', up); window.addEventListener('pointercancel', up); window.addEventListener('blur', up);
})();
