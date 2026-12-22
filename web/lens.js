const LG = (() => {
  const RULES = [
    ['.navtabs', 'tabs'],
    ['.qs', 'menu'],
    ['.btn:not(.primary):not(.stopbtn):not(.danger):not(.ghost):not(.launching), .chip', 'button'],
    ['#update-bar, .hero-inner, .game-head, .modal, .card .meta, .np, .brand, .group, .tile, .snav, .panel, .toast, .mc-card, .mc-row, .dd-menu, .dd-btn, .seg', 'panel']
  ];
  const P = {bezel: 26, depth: 1.5, rainbow: 2, blur: 2.5, saturate: 155, bright: 106, light: 325, shine: 90};
  let enabled = false, started = false, timer = null;

  function vars() {
    const r = document.documentElement.style;
    r.setProperty('--glass-bezel', P.bezel);
    r.setProperty('--glass-depth', (P.bezel * P.depth).toFixed(1));
    r.setProperty('--glass-blur', P.blur);
    r.setProperty('--glass-saturate', (P.saturate / 100).toFixed(2));
    r.setProperty('--glass-bright', (P.bright / 100).toFixed(2));
    r.setProperty('--glass-rainbow', P.rainbow);
    r.setProperty('--glass-light', P.light);
    r.setProperty('--glass-shine', (P.shine / 100).toFixed(2));
  }
  function mark() {
    if (!enabled) return;
    for (const [sel, type] of RULES) {
      document.querySelectorAll(sel).forEach(el => { if (!el.hasAttribute('data-glass')) el.setAttribute('data-glass', type); });
    }
  }
  function unmark() {
    document.querySelectorAll('[data-glass]').forEach(el => el.removeAttribute('data-glass'));
  }
  function start() {
    if (started || !window.LiquidGlass) return;
    started = true;
    try { LiquidGlass.auto(); } catch (e) { console.error('liquid-glass', e); }
  }
  const later = () => { clearTimeout(timer); timer = setTimeout(mark, 40); };
  return {
    set(on) {
      if (on === enabled) return;
      enabled = on;
      if (on) { vars(); start(); mark(); } else unmark();
    },
    scan: later,
    now: mark,
    params(p) {
      let changed = false;
      for (const k in P) if (p[k] != null && P[k] !== +p[k]) { P[k] = +p[k]; changed = true; }
      if (changed) vars();
    }
  };
})();
