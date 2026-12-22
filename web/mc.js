const MC = (() => {
  const L = k => t('mc_' + k);
  const M = {tab: 'instances', iid: null, itab: 'overview', ov: null, tasks: [], running: [], exits: {}, seen: {}, ver: null, log: {since: 0, lines: []}, bsearch: {kind: 'mod', q: '', res: null, target: ''}, ms: null, det: null, javas: null, upd: {}};
  const fmtT = s => s >= 3600 ? Math.floor(s / 3600) + 'h ' + Math.floor(s % 3600 / 60) + 'm' : Math.floor(s / 60) + 'm';
  const fmtD = s => s ? new Date(s * 1000).toLocaleDateString() : L('never');
  const cur = () => M.ov && M.ov.instances.find(i => i.id === M.iid);
  const color = n => { let h = 0; for (const c of n) h = (h * 31 + c.charCodeAt(0)) % 360; return 'linear-gradient(135deg,hsl(' + h + ',55%,42%),hsl(' + ((h + 50) % 360) + ',60%,28%))'; };
  const isRun = id => M.running.includes(id);
  async function load() { M.ov = await api('mc_overview'); }
  function chips() {
    return '<div class="chips">' + [['instances', L('instances')], ['browse', L('browse')], ['accounts', L('accounts')], ['data', L('data')]].map(x => '<button class="chip' + (M.tab === x[0] && !M.iid ? ' active' : '') + '" data-mc="tab" data-v="' + x[0] + '">' + x[1] + '</button>').join('') + '</div>';
  }
  function taskHTML() {
    if (!M.tasks.length) return '';
    return '<div class="panel mc-tasks">' + M.tasks.map(k => '<div class="mc-task"><div class="tt"><b>' + esc(k.title) + '</b><small>' + esc(k.error ? (k.error === 'no_account' ? L('no_acc') : k.error) : k.done ? L('done') : k.msg || '') + '</small></div>' +
      '<div class="bar"><i style="width:' + k.pct + '%"' + (k.error ? ' class="err"' : '') + '></i></div>' +
      (k.done ? '<button class="btn sm ghost" data-mc="dismiss" data-v="' + k.id + '">' + icon('close', 14) + '</button>' : '<button class="btn sm ghost" data-mc="cancel" data-v="' + k.id + '">' + L('cancel') + '</button>') + '</div>').join('') + '</div>';
  }
  function accChip() {
    const a = M.ov.accounts, s = a.list.find(x => x.id === a.selected);
    return '<button class="btn sm" data-mc="tab" data-v="accounts">' + icon('user', 15) + esc(s ? s.name : L('no_acc')) + '</button>';
  }
  function head(sub) {
    return '<div class="mc-head"><div><h1>Minecraft</h1><p>' + esc(sub || '') + '</p></div><div class="btnrow">' + accChip() + '</div></div>' + chips() + '<div id="mc-tasks">' + taskHTML() + '</div>';
  }
  function instCard(i) {
    const run = isRun(i.id);
    return '<div class="mc-card" data-mc="open" data-v="' + esc(i.id) + '"><div class="mc-ico" style="background:' + color(i.name) + '">' + esc(i.name.slice(0, 1).toUpperCase()) + '</div><div class="tt"><b>' + esc(i.name) + '</b><small>' + esc(i.mc || i.version_id) + ' · ' + esc(i.loader) + (i.loader_version ? ' ' + esc(i.loader_version) : '') + '</small><small>' + L('played') + ' ' + fmtT(i.play_seconds || 0) + ' · ' + fmtD(i.last_played) + '</small></div>' +
      (run ? '<button class="btn sm stopbtn" data-mc="kill" data-v="' + esc(i.id) + '">' + icon('stop', 14) + L('stop') + '</button>' : '<button class="btn sm primary" data-mc="play" data-v="' + esc(i.id) + '">' + icon('play', 14) + L('play') + '</button>') + '</div>';
  }
  function renderInstances() {
    const list = M.ov.instances;
    return head(M.ov.root) + '<div class="btnrow" style="margin:14px 0">' + btn(L('new'), 'noop', 'data-mc="new"', 'primary', 'plus') + btn(L('import'), 'noop', 'data-mc="import"', '', 'download') + '</div>' +
      (list.length ? '<div class="mc-grid">' + list.map(instCard).join('') + '</div>' : '<div class="empty"><h2>' + L('empty') + '</h2><p>' + L('empty_d') + '</p></div>');
  }
  function tabsBar() {
    return '<div class="chips" style="margin:12px 0">' + [['overview', 'cube'], ['mods', 'puzzle'], ['packs', 'image'], ['shaders', 'sparkle'], ['worlds', 'shield'], ['shots', 'camera'], ['console', 'terminal'], ['settings', 'cog']].filter(x => x[0] !== 'console' || isRun(M.iid) || M.exits[M.iid] || M.itab === 'console').map(x => '<button class="chip' + (M.itab === x[0] ? ' active' : '') + '" data-mc="itab" data-v="' + x[0] + '">' + L(x[0]) + '</button>').join('') + '</div>';
  }
  function renderInstance() {
    const i = cur();
    if (!i) { M.iid = null; return renderInstances(); }
    const run = isRun(i.id);
    return '<div class="mc-head"><div class="row"><button class="btn sm ghost" data-mc="close">' + icon('back', 16) + t('back') + '</button><div><h1>' + esc(i.name) + '</h1><p>' + esc(i.mc || i.version_id) + ' · ' + esc(i.loader) + '</p></div></div>' +
      '<div class="btnrow">' + (run ? '<button class="btn stopbtn" data-mc="kill" data-v="' + esc(i.id) + '">' + icon('stop', 16) + L('stop') + '</button>' : '<button class="btn primary big" data-mc="play" data-v="' + esc(i.id) + '">' + icon('play', 16) + L('play') + '</button>') + '</div></div>' +
      '<div id="mc-tasks">' + taskHTML() + '</div>' + tabsBar() + '<div id="mc-body"></div>';
  }
  async function fillBody() {
    const body = $('#mc-body'), i = cur();
    if (!body || !i) return;
    const tab = M.itab;
    if (tab === 'overview') {
      const ex = M.exits[i.id];
      body.innerHTML = (ex ? '<div class="panel crash"><h3>' + icon('info', 17) + L('crash') + ' · ' + L('exit_code').replace('{code}', ex.code) + '</h3>' + (ex.analysis.length ? ex.analysis.map(a => '<p>' + esc(L('c_' + a.code)) + '<small>' + esc(a.line) + '</small></p>').join('') : '<p>' + L('console') + '</p>') + '</div>' : '') +
        '<div class="panel"><h3>' + icon('folder', 17) + L('folder') + '</h3><p class="hint" style="user-select:text">' + esc(i.resolved_dir) + '</p><div class="btnrow">' +
        [['', L('open')], ['saves', L('worlds_t')], ['mods', L('mods')], ['resourcepacks', L('packs')], ['screenshots', L('shots')], ['logs', 'Logs']].map(x => btn(x[1], 'noop', 'data-mc="folder" data-v="' + x[0] + '"', 'sm')).join('') + '</div></div>' +
        '<div class="panel"><h3>' + icon('tag', 17) + L('notes') + '</h3><textarea class="input" data-mf="notes" rows="3" style="width:100%">' + esc(i.notes) + '</textarea></div>';
    } else if (tab === 'mods') {
      await renderMods(body, i);
    } else if (tab === 'packs' || tab === 'shaders') {
      const kind = {mods: 'mods', packs: 'resourcepacks', shaders: 'shaderpacks'}[tab];
      body.innerHTML = '<div class="loading">' + L('loading') + '</div>';
      const items = await api('mc_items', i.id, kind);
      if (M.itab !== tab) return;
      const up = M.upd[i.id] || {};
      body.innerHTML = '<div class="btnrow" style="margin-bottom:12px">' + btn(L('open_browse'), 'noop', 'data-mc="find" data-v="' + ({mods: 'mod', packs: 'resourcepack', shaders: 'shader'}[tab]) + '"', 'primary sm', 'search') + btn(L('add_file'), 'noop', 'data-mc="addfile" data-v="' + kind + '"', 'sm', 'plus') +
        (tab === 'mods' ? btn(L('check_up'), 'noop', 'data-mc="checkup"', 'sm', 'refresh') + (up.list && up.list.length ? btn(L('update_all'), 'noop', 'data-mc="applyup"', 'sm', 'download') : '') : '') + '</div>' +
        (up.list ? '<p class="hint">' + (up.list.length ? L('updates_found').replace('{n}', up.list.length) : L('up_to_date')) + '</p>' : '') +
        (items.length ? '<div class="mc-list">' + items.map(x => '<div class="mc-row"><button class="switch' + (x.enabled ? ' on' : '') + '" data-mc="toggle" data-kind="' + kind + '" data-v="' + esc(x.file) + '"></button><div class="tt"><b>' + esc(x.name) + '</b><small>' + esc(x.version) + ' ' + esc(x.file) + '</small></div>' +
          ((up.list || []).some(u => u.file === x.file) ? '<span class="tag">update</span>' : '') + '<button class="btn sm ghost danger" data-mc="rmitem" data-kind="' + kind + '" data-v="' + esc(x.file) + '">' + icon('trash', 15) + '</button></div>').join('') + '</div>' : '<div class="empty"><p>' + L('none') + '</p></div>');
    } else if (tab === 'worlds') {
      const [w, b] = await Promise.all([api('mc_worlds', i.id), api('mc_backups', i.id)]);
      if (M.itab !== tab) return;
      body.innerHTML = '<div class="panel"><h3>' + icon('folder', 17) + L('worlds_t') + '</h3>' + (w.length ? w.map(x => '<div class="mc-row"><div class="tt"><b>' + esc(x.name) + '</b><small>' + new Date(x.modified * 1000).toLocaleString() + '</small></div><button class="btn sm" data-mc="backup" data-v="' + esc(x.name) + '">' + L('backup_now') + '</button></div>').join('') + '<div class="btnrow" style="margin-top:10px">' + btn(L('backup_now') + ' (all)', 'noop', 'data-mc="backup" data-v=""', 'sm primary') + '</div>' : '<p class="hint">' + L('none') + '</p>') + '</div>' +
        '<div class="panel"><h3>' + icon('shield', 17) + L('backups') + '</h3>' + (b.length ? b.map(x => '<div class="mc-row"><div class="tt"><b>' + esc(x.world) + '</b><small>' + new Date(x.time * 1000).toLocaleString() + ' · ' + (x.size / 1048576).toFixed(1) + ' MB</small></div><button class="btn sm" data-mc="restore" data-v="' + esc(x.file) + '">' + L('restore') + '</button><button class="btn sm ghost danger" data-mc="delbackup" data-v="' + esc(x.file) + '">' + icon('trash', 15) + '</button></div>').join('') : '<p class="hint">' + L('none') + '</p>') + '</div>';
    } else if (tab === 'shots') {
      const s = await api('mc_screens', i.id);
      if (M.itab !== tab) return;
      body.innerHTML = s.length ? '<div class="mc-shots">' + s.map(x => '<div class="shot" data-shot="' + esc(x.file) + '"></div>').join('') + '</div>' : '<div class="empty"><p>' + L('none') + '</p></div>';
      $$('.shot', body).forEach(async el => { const u = await api('mc_screen', i.id, el.dataset.shot); if (u && !u.error) el.style.backgroundImage = 'url(' + u + ')'; });
    } else if (tab === 'console') {
      M.log = {since: 0, lines: []};
      body.innerHTML = '<div class="btnrow" style="margin-bottom:10px">' + btn(L('log_copy'), 'noop', 'data-mc="copylog"', 'sm') + btn(L('open'), 'noop', 'data-mc="folder" data-v="logs"', 'sm') + '</div><pre id="mc-log" class="mc-log"></pre>';
      pollLog();
    } else if (tab === 'settings') {
      if (!M.javas && !M.javasLoading) {
        M.javasLoading = true;
        api('mc_javas').then(j => { M.javas = Array.isArray(j) ? j : []; M.javasLoading = false; if (S.view === 'mc' && M.itab === 'settings' && !(document.activeElement && document.activeElement.matches('input,textarea'))) fillBody(); });
      }
      const o = M.ov, ram = M.ram || (M.ram = await api('mc_ram_info'));
      const f = (lbl, ctl) => '<div class="srow"><div class="txt"><b>' + lbl + '</b></div><div class="ctl">' + ctl + '</div></div>';
      const inp = (k, ph, w) => '<input class="input" data-mf="' + k + '" value="' + esc(i[k]) + '" placeholder="' + esc(ph || '') + '" style="width:' + (w || 260) + 'px">';
      const presets = ['default', 'aikar', 'zgc', 'lowend'];
      const rec = Math.max(2048, Math.min(8192, Math.floor(ram.total / 2 / 512) * 512));
      const basic = f(L('name'), inp('name')) +
        f(L('ram') + ' <small>' + L('ram_rec').replace('{n}', rec) + '</small>', '<input type="range" min="0" max="' + Math.max(2048, Math.floor(ram.total * .75 / 512) * 512) + '" step="512" value="' + (i.ram_max || 0) + '" data-mfr="ram_max" style="width:200px"><b class="rv">' + (i.ram_max ? i.ram_max + ' MB' : L('ram_auto')) + '</b>') +
        f(L('account'), '<select class="input" data-mf="account"><option value="">' + L('account_def') + '</option>' + o.accounts.list.map(a => '<option value="' + esc(a.id) + '"' + (i.account === a.id ? ' selected' : '') + '>' + esc(a.name) + ' (' + a.type + ')</option>').join('') + '</select>') +
        f(L('backup_launch'), '<button class="switch' + (i.backup_on_launch ? ' on' : '') + '" data-mc="flag" data-v="backup_on_launch"></button>');
      const javas = M.javas || [];
      const adv = f(L('java'), '<select class="input" data-mf="java"><option value="">' + L('java_auto') + '</option>' + javas.map(j => '<option value="' + esc(j.path) + '"' + (i.java === j.path ? ' selected' : '') + '>Java ' + j.major + ' (' + esc(j.version) + ')</option>').join('') + (i.java && !javas.some(j => j.path === i.java) ? '<option value="' + esc(i.java) + '" selected>' + esc(i.java) + '</option>' : '') + '</select>' + btn(L('pick_java'), 'noop', 'data-mc="pickjava"', 'sm')) +
        f(L('preset'), '<select class="input" data-mf="jvm_preset">' + ['default', 'aikar', 'zgc', 'lowend'].map(p => '<option value="' + p + '"' + (i.jvm_preset === p ? ' selected' : '') + '>' + p + '</option>').join('') + '</select>') +
        f(L('jvm'), inp('jvm_args', '', 360)) + f(L('gargs'), inp('game_args', '', 360)) +
        f(L('res'), '<input class="input" type="number" data-mf="width" value="' + (i.width || '') + '" placeholder="W" style="width:90px"> × <input class="input" type="number" data-mf="height" value="' + (i.height || '') + '" placeholder="H" style="width:90px">') +
        f(L('fs'), '<button class="switch' + (i.fullscreen ? ' on' : '') + '" data-mc="flag" data-v="fullscreen"></button>') + f(L('server'), inp('server', 'host:port')) + f(L('env'), inp('env', 'A=1;B=2'));
      body.innerHTML = basic + '<details class="adv"' + (M.advOpen ? ' open' : '') + '><summary>' + L('advanced') + '</summary>' + adv + '</details>' +
        '<div class="btnrow" style="margin-top:14px">' + btn(L('dup'), 'noop', 'data-mc="dup"', 'sm') + btn(L('export'), 'noop', 'data-mc="export"', 'sm', 'download') + btn(L('delete'), 'noop', 'data-mc="del"', 'sm danger', 'trash') + '</div>';
      const d = $('details.adv', body); if (d) d.ontoggle = () => { M.advOpen = d.open; };
    }
    LG.scan();
  }
  const LOADER = {fabric: 'Fabric', forge: 'Forge', quilt: 'Quilt', neoforge: 'NeoForge'};
  async function ask(title, label, value) {
    return modal(title, '<div class="field"><label>' + esc(label) + '</label><input class="input" id="ask-v" value="' + esc(value || '') + '"></div>', [{text: t('cancel'), value: null}, {text: t('ok'), cls: 'primary', onClick: root => $('#ask-v', root).value.trim() || false}]);
  }
  function modRow(x, folders) {
    const opts = '<option value="__">' + L('move_to') + '</option>' + (x.enabled ? '' : '<option value="">' + L('no_folder') + '</option>') + folders.map(f => '<option value="' + esc(f) + '"' + (f === x.folder ? ' disabled' : '') + '>' + esc(f) + '</option>').join('') + '<option value="__new">' + L('new_folder') + '</option>';
    const up = ((M.upd[M.iid] || {}).list || []).some(u => u.file === x.file);
    return '<div class="mc-row mod" data-name="' + esc((x.name + ' ' + x.file).toLowerCase()) + '"><div class="mimg" data-rel="' + esc(x.rel) + '" data-has="' + (x.hasIcon ? 1 : 0) + '">' + (x.hasIcon ? '' : esc((x.name[0] || '?').toUpperCase())) + '</div>' +
      '<div class="tt"><b>' + esc(x.name) + (x.loader ? ' <span class="lb lb-' + x.loader + '">' + LOADER[x.loader] + '</span>' : '') + (up ? ' <span class="tag">' + L('update') + '</span>' : '') + '</b><small>' + esc(x.version) + (x.version ? ' · ' : '') + esc(x.file) + '</small>' + (x.desc ? '<small>' + esc(x.desc) + '</small>' : '') + '</div>' +
      '<select class="input" data-mmove="' + esc(x.rel) + '" data-en="' + (x.enabled ? 1 : 0) + '">' + opts + '</select>' +
      '<button class="switch' + (x.enabled ? ' on' : '') + '" data-mc="modtoggle" data-v="' + esc(x.rel) + '" data-en="' + (x.enabled ? 1 : 0) + '" title="' + (x.enabled ? L('disable') : L('enable')) + '"></button>' +
      '<button class="btn sm ghost danger" data-mc="modrm" data-v="' + esc(x.rel) + '">' + icon('trash', 15) + '</button></div>';
  }
  async function renderMods(body, i) {
    body.innerHTML = '<div class="loading">' + L('loading') + '</div>';
    const d = await api('mc_mods', i.id);
    if (M.itab !== 'mods') return;
    if (!d || d.error) { body.innerHTML = '<div class="empty"><p>' + esc((d && d.error) || '?') + '</p></div>'; return; }
    const up = M.upd[i.id] || {};
    const byFolder = {};
    d.disabled.forEach(x => (byFolder[x.folder] = byFolder[x.folder] || []).push(x));
    const folderBlock = f => '<details class="adv fold" open><summary>' + icon('folder', 15) + ' ' + esc(f || L('no_folder')) + ' <small>(' + (byFolder[f] || []).length + ')</small>' +
      (f ? '<span class="fbtn"><button class="btn sm ghost" data-mc="rnfolder" data-v="' + esc(f) + '">' + icon('edit', 14) + '</button><button class="btn sm ghost danger" data-mc="delfolder" data-v="' + esc(f) + '">' + icon('trash', 14) + '</button></span>' : '') + '</summary>' +
      ((byFolder[f] || []).map(x => modRow(x, d.folders)).join('') || '<p class="hint">' + L('none') + '</p>') + '</details>';
    body.innerHTML = '<div class="btnrow" style="margin-bottom:12px">' + btn(L('open_browse'), 'noop', 'data-mc="find" data-v="mod"', 'primary sm', 'search') + btn(L('add_file'), 'noop', 'data-mc="addfile" data-v="mods"', 'sm', 'plus') +
      btn(L('check_up'), 'noop', 'data-mc="checkup"', 'sm', 'refresh') + (up.list && up.list.length ? btn(L('update_all'), 'noop', 'data-mc="applyup"', 'sm', 'download') : '') + btn(L('new_folder'), 'noop', 'data-mc="mkfolder"', 'sm', 'folder') +
      '<input class="input" id="mod-filter" placeholder="' + esc(L('filter')) + '" style="margin-left:auto;width:200px"></div>' +
      (up.list ? '<p class="hint">' + (up.list.length ? L('updates_found').replace('{n}', up.list.length) : L('up_to_date')) + '</p>' : '') +
      '<h3 class="sec">' + L('enabled') + ' <small>(' + d.enabled.length + ')</small></h3>' + (d.enabled.map(x => modRow(x, d.folders)).join('') || '<p class="hint">' + L('none') + '</p>') +
      '<h3 class="sec">' + L('disabled') + ' <small>(' + d.disabled.length + ')</small></h3>' + [''].concat(d.folders).map(folderBlock).join('');
    LG.scan();
    const imgs = $$('.mimg[data-has="1"]', body);
    for (const el of imgs) {
      if (M.itab !== 'mods' || !el.isConnected) break;
      const u = await api('mc_mod_icon', i.id, el.dataset.rel);
      if (u && typeof u === 'string') el.style.backgroundImage = 'url(' + u + ')';
    }
  }
  async function pollLog() {
    const i = cur();
    if (!i || M.itab !== 'console') return;
    const r = await api('mc_log', i.id, M.log.since);
    const el = $('#mc-log');
    if (r && el) {
      if (r.lines.length) { M.log.lines.push(...r.lines); M.log.since = r.next; const stick = el.scrollTop + el.clientHeight >= el.scrollHeight - 40; el.textContent = M.log.lines.slice(-1500).join('\n'); if (stick) el.scrollTop = el.scrollHeight; }
    }
    setTimeout(pollLog, 1000);
  }
  async function renderBrowse() {
    const b = M.bsearch, list = M.ov.instances;
    if (!b.target || !list.some(x => x.id === b.target)) b.target = list.length ? list[0].id : '';
    const target = list.find(x => x.id === b.target);
    const kinds = [['mod', L('mods')], ['modpack', L('modpacks')], ['resourcepack', L('packs')], ['shader', L('shaders')]];
    return head('Modrinth') + '<div class="mc-bar"><div class="seg">' + kinds.map(k => '<button class="' + (b.kind === k[0] ? 'on' : '') + '" data-mc="bkind" data-v="' + k[0] + '">' + k[1] + '</button>').join('') + '</div>' +
      '<input class="input" id="mc-q" placeholder="' + esc(L('search')) + '" value="' + esc(b.q) + '" style="flex:1;min-width:200px">' +
      (b.kind !== 'modpack' && list.length ? '<select class="input" data-mc-target>' + list.map(x => '<option value="' + esc(x.id) + '"' + (x.id === b.target ? ' selected' : '') + '>' + esc(x.name) + '</option>').join('') + '</select>' : '') + '</div>' +
      (b.kind !== 'modpack' && target ? '<p class="hint">' + L('filter_for').replace('{v}', esc(target.mc || '?') + (b.kind === 'mod' && (target.mod_loader || target.loader) !== 'vanilla' ? ' · ' + esc(target.mod_loader || target.loader) : '')) + '</p>' : '') +
      '<div id="mc-res">' + resHTML(target) + '</div>';
  }
  function resHTML(target) {
    const b = M.bsearch;
    if (b.res === 'loading') return '<div class="loading">' + L('loading') + '</div>';
    if (!b.res) return '<div class="empty"><p>' + L('search') + '</p></div>';
    if (b.res.error) return '<div class="empty"><p>' + L('network_err') + ': ' + esc(b.res.error) + '</p></div>';
    if (b.kind !== 'modpack' && !target) return '<div class="empty"><p>' + L('empty') + '</p></div>';
    return '<div class="mc-list">' + b.res.hits.map(h => '<div class="mc-row"><div class="pimg" style="background-image:url(' + esc(h.icon || '') + ')"></div><div class="tt"><b>' + esc(h.title) + '</b><small>' + esc(h.desc) + '</small><small>' + esc(h.author) + ' · ' + (h.downloads || 0).toLocaleString() + '</small></div><button class="btn sm primary" data-mc="inst" data-v="' + esc(h.id) + '" data-title="' + esc(h.title) + '">' + L('install') + '</button></div>').join('') + '</div>';
  }
  let sT = null;
  async function doSearch() {
    const b = M.bsearch, t0 = M.ov.instances.find(x => x.id === b.target);
    b.res = 'loading'; const box = $('#mc-res'); if (box) box.innerHTML = resHTML(t0);
    const r = await api('mc_search', b.q, b.kind, b.kind === 'modpack' || !t0 ? '' : t0.mc, b.kind === 'modpack' || !t0 ? '' : (t0.mod_loader || t0.loader), 0);
    b.res = r || {error: '?'};
    const box2 = $('#mc-res'); if (box2) { box2.innerHTML = resHTML(t0); LG.scan(); }
  }
  async function renderAccounts() {
    const a = M.ov.accounts;
    return head(L('offline_note')) + '<div class="panel"><h3>' + icon('user', 17) + L('accounts') + '</h3>' + (a.list.length ? a.list.map(x => '<div class="mc-row"><div class="mc-ico sm" style="background:' + color(x.name) + '">' + esc(x.name[0]) + '</div><div class="tt"><b>' + esc(x.name) + '</b><small>' + x.type + ' · ' + esc(x.uuid) + '</small></div>' +
      (a.selected === x.id ? '<span class="tag">' + L('in_use') + '</span>' : '<button class="btn sm" data-mc="selacc" data-v="' + esc(x.id) + '">' + L('use') + '</button>') + '<button class="btn sm ghost danger" data-mc="rmacc" data-v="' + esc(x.id) + '">' + icon('trash', 15) + '</button></div>').join('') : '<p class="hint">' + L('no_acc') + '</p>') + '</div>' +
      '<div class="panel"><h3>' + icon('plus', 17) + L('add_offline') + '</h3><div class="btnrow"><input class="input" id="mc-nick" placeholder="' + L('nick') + '" maxlength="16">' + btn(L('add_offline'), 'noop', 'data-mc="addoff"', 'primary sm') + '</div></div>' +
      '<div class="panel"><h3>' + icon('shield', 17) + 'Ely.by</h3><p class="hint">' + L('ely_d') + '</p><div class="btnrow"><input class="input" id="ely-u" placeholder="' + L('ely_user') + '" style="width:200px"><input class="input" id="ely-p" type="password" placeholder="' + L('ely_pass') + '" style="width:200px"><input class="input" id="ely-t" placeholder="' + L('ely_totp') + '" style="width:130px">' + btn(L('ely_login'), 'noop', 'data-mc="elylogin"', 'primary sm') + '</div></div>' +
      '<div class="panel"><h3>' + icon('globe', 17) + 'Microsoft</h3><p class="hint">' + L('client_id_d') + '</p><div class="btnrow"><input class="input" id="mc-cid" placeholder="' + L('client_id') + '" value="' + esc(S.settings.mc_client_id || '') + '" style="width:340px">' + btn(L('ms_login'), 'noop', 'data-mc="mslogin"', 'primary sm') + '</div><div id="mc-ms" class="hint">' + msHTML() + '</div></div>';
  }
  const msHTML = () => !M.ms ? '' : M.ms.error ? esc(M.ms.error) : M.ms.state === 'ok' ? icon('check', 14) : '<b style="font-size:1.4rem;letter-spacing:.2em">' + esc(M.ms.code) + '</b><br>' + L('ms_code').replace('{url}', esc(M.ms.url)) + '<br>' + L('ms_wait');
  async function renderData() {
    if (!M.det) M.det = await api('mc_detect');
    if (!M.javas) { const jr = await api('mc_javas'); M.javas = Array.isArray(jr) ? jr : []; }
    const d = M.det || {sources: []};
    return head(L('sources')) + '<div class="btnrow" style="margin:14px 0">' + btn(L('add_src'), 'noop', 'data-mc="addsrc"', 'primary sm', 'plus') + btn(t('rescan'), 'noop', 'data-mc="redetect"', 'sm', 'refresh') + '</div>' +
      (d.sources.length ? d.sources.map(s => '<div class="panel"><h3>' + icon('folder', 17) + esc(s.label) + '</h3><p class="hint" style="user-select:text">' + esc(s.dir) + '</p><p class="hint">' + L('versions_n').replace('{n}', s.versions.length) + ' · ' + L('saves_n').replace('{n}', s.saves) + ' · ' + L('mods_n').replace('{n}', s.mods) + '</p><div class="btnrow">' +
        btn(L('open'), 'openpath', 'data-path="' + esc(s.dir) + '"', 'sm') + '<span class="row" style="gap:8px">' + '<button class="switch' + (s.reuse ? ' on' : '') + '" data-mc="reuse" data-v="' + esc(s.dir) + '"></button><small>' + L('reuse') + '</small></span>' + btn(L('make_inst'), 'noop', 'data-mc="newhere" data-v="' + esc(s.dir) + '"', 'sm primary') + btn(L('import_acc'), 'noop', 'data-mc="impacc" data-v="' + esc(s.dir) + '"', 'sm', 'user') + (s.legacy ? btn(L('import_set'), 'noop', 'data-mc="impset" data-v="' + esc(s.dir) + '"', 'sm', 'download') : '') +
        (s.key === 'manual' ? btn(L('remove'), 'noop', 'data-mc="rmsrc" data-v="' + esc(s.dir) + '"', 'sm danger') : '') + '</div></div>').join('') : '<div class="empty"><p>' + L('none') + '</p></div>') +
      '<div class="panel"><h3>' + icon('cpu', 17) + L('javas') + '</h3>' + (M.javas.length ? M.javas.map(j => '<div class="mc-row"><div class="tt"><b>Java ' + j.major + ' <small>' + esc(j.version) + '</small></b><small style="user-select:text">' + esc(j.path) + '</small></div></div>').join('') : '<p class="hint">' + L('java_auto') + '</p>') + '</div>';
  }
  async function render() {
    if (!M.ov) await load();
    const page = $('#page');
    let html;
    if (M.iid) html = renderInstance();
    else if (M.tab === 'instances') html = renderInstances();
    else if (M.tab === 'browse') html = await renderBrowse();
    else if (M.tab === 'accounts') html = await renderAccounts();
    else html = await renderData();
    if (S.view !== 'mc') return;
    page.innerHTML = '<div class="mc">' + html + '</div>';
    if (M.iid) fillBody();
    LG.scan();
  }
  function parseLocal(id) {
    const v = id.match(/\d+\.\d+(?:\.\d+)?/), l = id.toLowerCase();
    const loader = l.includes('neoforge') ? 'neoforge' : l.includes('forge') ? 'forge' : l.includes('quilt') ? 'quilt' : l.includes('fabric') ? 'fabric' : '';
    return {mc: v ? v[0] : '', loader};
  }
  function openNew(preDir) {
    const st = {snap: false, loader: 'vanilla', src: 'dl'};
    let sources = (M.det && M.det.sources) || [];
    const body = '<div class="field"><label>' + L('name') + '</label><input class="input" id="n-name" value="New instance"></div>' +
      '<div class="field"><label>' + L('version') + '</label><div class="row"><select class="input" id="n-ver"><option value="">' + L('loading') + '</option></select></div><div class="row" style="margin-top:6px"><small><input type="checkbox" id="n-snap"> ' + L('snapshots') + '</small></div></div>' +
      '<div class="field"><label>' + L('loader') + '</label><div class="seg" id="n-loader">' + ['vanilla', 'fabric', 'quilt', 'forge', 'neoforge'].map(x => '<button data-l="' + x + '" class="' + (x === 'vanilla' ? 'on' : '') + '">' + x + '</button>').join('') + '</div></div>' +
      '<div class="field" id="n-lv-w" hidden><label>' + L('loader_ver') + '</label><select class="input" id="n-lv"></select></div>' +
      '<details class="adv"' + (preDir ? ' open' : '') + '><summary>' + L('advanced') + '</summary><div class="field"><label>' + L('folder') + '</label><select class="input" id="n-dir"><option value="">' + L('isolated') + '</option>' + sources.map(s => '<option value="' + esc(s.dir) + '"' + (s.dir === preDir ? ' selected' : '') + '>' + L('use_folder') + ': ' + esc(s.dir) + '</option>').join('') + '</select></div>' +
      '<div class="field"><label>' + L('from_installed') + '</label><select class="input" id="n-local"><option value="">' + L('dl') + '</option></select></div>';
    modal(L('new'), body, [{text: t('cancel'), value: null}, {text: L('create'), cls: 'primary', onClick: async root => {
      const loc = $('#n-local', root).value, loader = loc ? 'custom' : st.loader;
      const parsed = loc ? parseLocal(loc) : {};
      const data = {name: $('#n-name', root).value, mc: loc ? (parsed.mc || loc) : $('#n-ver', root).value, mod_loader: parsed.loader || '', loader, loader_version: loader !== 'vanilla' && loader !== 'custom' ? $('#n-lv', root).value : '', version_id: loc, game_dir: $('#n-dir', root).value};
      if (!loc && !data.mc) { toast(L('pick_version'), 'error'); return false; }
      const inst = await api('mc_create', data);
      if (!inst || inst.error) { toast((inst && inst.error) || t('error'), 'error'); return false; }
      return inst;
    }}], true).then(async inst => {
      if (!inst) return;
      await load(); M.iid = inst.id; M.itab = 'overview'; render();
      if (!inst.installed) api('mc_install', inst.id);
    });
    setTimeout(async () => {
      const verSel = $('#n-ver'), snapEl = $('#n-snap');
      const loadVers = async () => {
        const r = await api('mc_versions', snapEl.checked);
        if (!verSel) return;
        verSel.innerHTML = r && r.versions ? r.versions.map(v => '<option value="' + esc(v.id) + '">' + esc(v.id) + (v.type !== 'release' ? ' (' + v.type + ')' : '') + '</option>').join('') : '<option value="">' + L('network_err') + '</option>';
        loadLV();
      };
      const loadLV = async () => {
        $('#n-lv-w').hidden = st.loader === 'vanilla';
        if (st.loader === 'vanilla') return;
        $('#n-lv').innerHTML = '<option value="">' + L('loading') + '</option>';
        const r = await api('mc_loader_versions', st.loader, verSel.value);
        $('#n-lv').innerHTML = Array.isArray(r) && r.length ? r.map((v, i) => '<option value="' + esc(v) + '">' + esc(v) + (i === 0 ? ' (' + L('latest') + ')' : '') + '</option>').join('') : '<option value="">-</option>';
      };
      snapEl.onchange = loadVers; verSel.onchange = loadLV;
      $('#n-local').onchange = e => {
        const v = e.target.value, p = v ? parseLocal(v) : null;
        if (p) {
          const want = p.mc || v;
          if (![...verSel.options].some(o => o.value === want)) verSel.insertAdjacentHTML('afterbegin', '<option value="' + esc(want) + '">' + esc(want) + '</option>');
          verSel.value = want; verSel.dispatchEvent(new Event('change'));
          $('#n-name').value = v;
          if (p.loader) { st.loader = p.loader; $$('#n-loader button').forEach(x => x.classList.toggle('on', x.dataset.l === p.loader)); $('#n-lv-w').hidden = true; }
        }
        $('#n-loader').style.opacity = v ? .45 : 1; $('#n-loader').style.pointerEvents = v ? 'none' : '';
        verSel.disabled = !!v; const bt = verSel.nextElementSibling; if (bt && bt.classList.contains('dd-btn')) bt.style.opacity = v ? .45 : 1;
      };
      $('#n-loader').onclick = e => { const b = e.target.closest('button[data-l]'); if (!b) return; st.loader = b.dataset.l; $$('#n-loader button').forEach(x => x.classList.toggle('on', x === b)); loadLV(); };
      const locals = await api('mc_local_versions');
      const ls = $('#n-local');
      if (ls && Array.isArray(locals)) ls.innerHTML += locals.map(v => '<option value="' + esc(v.id) + '">' + esc(v.id) + '</option>').join('');
      loadVers();
    }, 50);
  }
  function friendly(e) {
    if (e === 'no_account') return L('no_acc');
    if (e === 'ely_2fa') return L('ely_2fa');
    if (e === 'ely_relogin') return L('ely_relogin');
    if (e === 'ely_empty') return L('ely_empty');
    if (/Invalid credentials|Invalid username or password/i.test(e)) return L('ely_bad');
    if (e === 'no_launcher_settings') return L('no_launcher_settings');
    if (/urlopen|timed out|Tunnel|getaddrinfo|Name or service|Connection/i.test(e)) return L('e_net');
    if (/sha1 mismatch|sha512 mismatch/.test(e)) return L('e_hash');
    if (/Microsoft Client ID/.test(e)) return L('e_cid');
    if (/Permission|Access is denied/i.test(e)) return L('e_perm');
    return e;
  }
  async function askNick() {
    const r = await modal(L('nick_title'), '<p>' + L('nick_text') + '</p><div class="field"><input class="input" id="q-nick" placeholder="' + L('nick') + '" maxlength="16"></div>', [{text: t('cancel'), value: false}, {text: L('nick_go'), cls: 'primary', onClick: async root => {
      const a = await api('mc_add_offline', $('#q-nick', root).value);
      if (!a || a.error) { toast(friendly((a && a.error) || '?'), 'error'); return false; }
      M.ov.accounts = a; return true;
    }}]);
    return r;
  }
  async function taskDone(k) {
    if (k.error) { if (k.error !== 'cancelled') toast(friendly(k.error), 'error'); return; }
    await load();
    if (M.iid || M.tab === 'instances') render();
  }
  async function update(patch) { const i = cur(); if (!i) return; const r = await api('mc_update', i.id, patch); if (r && !r.error) { Object.assign(i, r); } }
  document.addEventListener('click', async e => {
    const el = e.target.closest('[data-mc]'); if (!el || S.view !== 'mc') return;
    e.stopPropagation();
    const d = el.dataset, i = cur(), v = d.v;
    if (d.mc === 'rnfolder' || d.mc === 'delfolder') e.preventDefault();
    switch (d.mc) {
      case 'tab': M.tab = v; M.iid = null; render(); break;
      case 'open': M.iid = v; M.itab = 'overview'; M.javas = null; render(); break;
      case 'close': M.iid = null; await load(); render(); break;
      case 'itab': M.itab = v; $$('#page [data-mc=itab]').forEach(b => b.classList.toggle('active', b.dataset.v === v)); fillBody(); break;
      case 'new': if (!M.det) M.det = await api('mc_detect'); openNew(''); break;
      case 'newhere': if (!M.det) M.det = await api('mc_detect'); openNew(v); break;
      case 'import': { const r = await api('mc_import_pack'); if (r && r.task) toast(L('installing'), 'ok'); break; }
      case 'play': {
        if (!M.ov.accounts.list.length) { const ok = await askNick(); if (!ok) break; }
        const r = await api('mc_launch', v); if (r && r.error) toast(friendly(r.error), 'error'); break;
      }
      case 'kill': await api('mc_kill', v); break;
      case 'dismiss': await api('mc_dismiss', v); M.tasks = M.tasks.filter(k => k.id !== v); $('#mc-tasks').innerHTML = taskHTML(); break;
      case 'cancel': await api('mc_cancel', v); break;
      case 'folder': await api('mc_open', i.id, v); break;
      case 'addfile': { const r = await api('mc_add_item', i.id, v); if (r && r.ok) fillBody(); break; }
      case 'modtoggle': await api('mc_mod_enable', i.id, v, d.en !== '1', ''); fillBody(); break;
      case 'modrm': if (await confirmBox(v.split('/').pop(), L('delete') + '?', L('delete'), true)) { await api('mc_mod_remove', i.id, v); fillBody(); } break;
      case 'mkfolder': { const n = await ask(L('new_folder'), L('name'), ''); if (n) { const r = await api('mc_mod_folder', i.id, 'create', n, ''); if (r && r.error) toast(r.error, 'error'); fillBody(); } break; }
      case 'rnfolder': { const n = await ask(L('rename'), L('name'), v.split('/').pop()); if (n) { await api('mc_mod_folder', i.id, 'rename', v, n); fillBody(); } break; }
      case 'delfolder': await api('mc_mod_folder', i.id, 'delete', v, ''); fillBody(); break;
      case 'toggle': await api('mc_toggle_item', i.id, d.kind, v); fillBody(); break;
      case 'rmitem': if (await confirmBox(v, L('delete') + '?', L('delete'), true)) { await api('mc_remove_item', i.id, d.kind, v); fillBody(); } break;
      case 'find': M.bsearch.kind = v; M.bsearch.target = i.id; M.bsearch.res = null; M.iid = null; M.tab = 'browse'; render(); break;
      case 'checkup': { const tid = await api('mc_check_updates', i.id); M.upd[i.id] = {tid, list: null}; break; }
      case 'applyup': { const u = M.upd[i.id]; await api('mc_apply_updates', i.id, u.list); M.upd[i.id] = {}; break; }
      case 'backup': await api('mc_backup_now', i.id, v); toast(L('done'), 'ok'); fillBody(); break;
      case 'restore': if (await confirmBox(L('restore'), v, L('restore'))) { const r = await api('mc_restore', i.id, v); toast(r && r.error ? r.error : L('done'), r && r.error ? 'error' : 'ok'); fillBody(); } break;
      case 'delbackup': await api('mc_delete_backup', i.id, v); fillBody(); break;
      case 'copylog': try { await navigator.clipboard.writeText(M.log.lines.join('\n')); toast(L('done'), 'ok'); } catch (x) {} break;
      case 'pickjava': { const p = await api('mc_pick_java'); if (p && typeof p === 'string') { await update({java: p}); M.javas = null; fillBody(); } else if (p && p.error) toast(p.error, 'error'); break; }
      case 'flag': await update({[v]: !i[v]}); fillBody(); break;
      case 'dup': { const r = await api('mc_duplicate', i.id); await load(); M.iid = r ? r.id : null; render(); break; }
      case 'export': { const r = await api('mc_export_pack', i.id); if (r && r.ok) toast(L('done') + ': ' + r.path, 'ok'); else if (r && r.error) toast(r.error, 'error'); break; }
      case 'del': if (await confirmBox(i.name, L('delete_q'), L('delete'), true)) { await api('mc_delete', i.id); await load(); M.iid = null; render(); } break;
      case 'bkind': M.bsearch.kind = v; M.bsearch.res = null; render(); break;
      case 'inst': {
        const b = M.bsearch;
        if (b.kind === 'modpack') {
          const vs = await api('mc_project_versions', v, '', '');
          if (!vs || !vs.length || vs.error) { toast(L('network_err'), 'error'); break; }
          await api('mc_install_modpack', v, vs[0].id, d.title);
        } else if (b.target) await api('mc_install_project', b.target, v, b.kind);
        toast(L('installing') + ': ' + d.title, 'ok'); break;
      }
      case 'selacc': M.ov.accounts = await api('mc_select_account', v); render(); break;
      case 'rmacc': M.ov.accounts = await api('mc_remove_account', v); render(); break;
      case 'elylogin': {
        const r = await api('mc_add_ely', $('#ely-u').value, $('#ely-p').value, $('#ely-t').value);
        if (r && r.error) toast(friendly(r.error), 'error'); else { M.ov.accounts = r; toast(L('ely_ok'), 'success'); render(); }
        break;
      }
      case 'impacc': {
        const r = await api('mc_import_accounts', v);
        if (!r || r.error) { toast(friendly((r && r.error) || '?'), 'error'); break; }
        M.ov.accounts = r.accounts;
        toast(L('acc_imported').replace('{n}', r.added.length) + (r.relogin.length ? ' · ' + L('acc_relogin') + ': ' + r.relogin.join(', ') : '') + (r.skipped.length ? ' · ' + L('acc_ms') + ': ' + r.skipped.join(', ') : ''), r.added.length ? 'success' : 'info');
        break;
      }
      case 'addoff': { const r = await api('mc_add_offline', $('#mc-nick').value); if (r && r.error) toast(r.error, 'error'); else { M.ov.accounts = r; render(); } break; }
      case 'mslogin': {
        const cid = $('#mc-cid').value.trim();
        await setSetting('mc_client_id', cid, false);
        const r = await api('mc_ms_start');
        if (!r || !r.ok) { M.ms = {error: (r && r.error) || '?'}; } else { M.ms = {state: 'pending', code: r.code, url: r.url}; api('open_url', r.url); msPoll(); }
        $('#mc-ms').innerHTML = msHTML(); break;
      }
      case 'addsrc': { const r = await api('mc_add_source'); if (r && r.ok) { M.det = null; render(); } break; }
      case 'rmsrc': await api('mc_remove_source', v); M.det = null; render(); break;
      case 'reuse': await api('mc_set_reuse', v, !el.classList.contains('on')); M.det = null; render(); break;
      case 'impset': {
        const r = await api('mc_import_settings', v);
        if (!r || r.error) toast(friendly((r && r.error) || '?'), 'error');
        else { toast(L('import_ok').replace('{n}', r.applied.length), 'success'); S.settings = Object.assign({}, await api('get_settings')); M.ov = null; }
        break;
      }
      case 'redetect': M.det = null; M.javas = null; render(); break;
    }
  }, true);
  async function msPoll() {
    while (M.ms && M.ms.state === 'pending') {
      await sleep(2500);
      const r = await api('mc_ms_poll');
      if (!r || r.state === 'pending') continue;
      if (r.state === 'ok') { M.ms = {state: 'ok'}; await load(); } else M.ms = {error: r.error};
      if (S.view === 'mc') render();
    }
  }
  document.addEventListener('change', async e => {
    const el = e.target.closest('[data-mf]'); if (el && S.view === 'mc') {
      let val = el.value; if (el.type === 'number') val = +val || 0;
      await update({[el.dataset.mf]: val});
      if (el.dataset.mf === 'name') { const h = $('.mc-head h1'); if (h) h.textContent = val; }
    }
    const mv = e.target.closest('[data-mmove]');
    if (mv && S.view === 'mc') {
      const i = cur(); let f = mv.value;
      if (f === '__') return;
      if (f === '__new') { f = await ask(L('new_folder'), L('name'), ''); if (!f) { fillBody(); return; } await api('mc_mod_folder', i.id, 'create', f, ''); }
      await api('mc_mod_move', i.id, mv.dataset.mmove, f);
      fillBody();
    }
    if (e.target.matches('[data-mc-target]')) { M.bsearch.target = e.target.value; if (M.bsearch.res && M.bsearch.res !== 'loading') doSearch(); }
  });
  document.addEventListener('input', e => {
    if (e.target.id === 'mod-filter') { const q = e.target.value.toLowerCase(); $$('.mc-row.mod').forEach(r => { r.hidden = q && !r.dataset.name.includes(q); }); return; }
    if (e.target.id === 'mc-q') { M.bsearch.q = e.target.value; clearTimeout(sT); sT = setTimeout(doSearch, 450); }
    else if (e.target.dataset && e.target.dataset.mfr) {
      const rv = e.target.parentNode.querySelector('.rv'); const v = +e.target.value; rv.textContent = v ? v + ' MB' : L('ram_auto');
      clearTimeout(M.rT); M.rT = setTimeout(() => update({[e.target.dataset.mfr]: v}), 300);
    }
  });
  function onPoll(p) {
    const runChanged = JSON.stringify(p.running) !== JSON.stringify(M.running);
    M.running = p.running;
    const prev = M.tasks.map(k => k.id + k.done);
    const nowKey = p.tasks.map(k => k.id + k.done);
    for (const k of p.tasks) {
      if (k.done && !M.seen[k.id]) {
        M.seen[k.id] = 1;
        taskDone(k);
        const u = M.upd[M.iid];
        if (u && u.tid === k.id) api('mc_task', k.id).then(r => { if (r && r.result) { u.list = r.result.updates; if (S.view === 'mc') fillBody(); } });
      }
    }
    M.tasks = p.tasks;
    for (const id in p.exits) { if (!M.exits[id]) { M.exits[id] = p.exits[id]; api('mc_exit_seen', id); if (S.view === 'mc' && M.iid === id && M.itab === 'overview') fillBody(); } }
    if (S.view === 'mc') {
      const box = $('#mc-tasks'); if (box) { box.innerHTML = taskHTML(); }
      if (runChanged) { load().then(() => { if (S.view === 'mc' && !$('.modal-back') && !(document.activeElement && document.activeElement.matches('input,textarea'))) render(); }); }
    }
  }
  function settingsHTML() {
    const s = S.settings;
    return srow('folder', '#4cd68a', L('root'), (M.ov && M.ov.root) || '', '') +
      srow('globe', '#4cd68a', L('client_id'), L('client_id_d'), '<input class="input" data-gset="mc_client_id" value="' + esc(s.mc_client_id || '') + '" style="width:260px">') +
      srow('cpu', '#4cd68a', L('def_ram'), '', '<input class="input" type="number" data-gset="mc_ram_max" value="' + (s.mc_ram_max || 0) + '" style="width:110px">') +
      srow('shield', '#4cd68a', L('backup_launch'), '', sw('mc_backup_on_launch')) +
      srow('shield', '#4cd68a', L('keep'), '', '<input class="input" type="number" min="1" max="50" data-gset="mc_keep_backups" value="' + (s.mc_keep_backups || 5) + '" style="width:90px">') +
      srow('cpu', '#4cd68a', L('default_java'), (typeof s.mc_default_java === 'string' && s.mc_default_java) || L('java_auto'), btn(L('pick_java'), 'noop', 'data-mcs="java"', 'sm') + btn(t('reset'), 'noop', 'data-mcs="javareset"', 'sm ghost'));
  }
  document.addEventListener('change', async e => {
    const el = e.target.closest('[data-gset]'); if (!el) return;
    await setSetting(el.dataset.gset, el.type === 'number' ? +el.value || 0 : el.value, false);
  });
  document.addEventListener('click', async e => {
    const el = e.target.closest('[data-mcs]'); if (!el) return;
    if (el.dataset.mcs === 'java') { const p = await api('mc_pick_java'); if (p && typeof p === 'string') { await setSetting('mc_default_java', p); } else if (p && p.error) toast(p.error, 'error'); }
    else { await setSetting('mc_default_java', ''); }
  });
  return {render, onPoll, settingsHTML, state: M};
})();
