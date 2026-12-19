const LG = (() => {
  const SELECTOR = '#sidebar, .hero-inner, .game-head, .modal, #update-bar, .btn:not(.primary):not(.stopbtn):not(.danger):not(.ghost):not(.launching), .chip:not(.active), .seg';
  const NS = 'http://www.w3.org/2000/svg';
  const IOR = 1.5;
  const P = {bezel: 26, depth: 1.5, rainbow: 2, blur: 2.5, saturate: 155, bright: 106, light: 325, shine: 90};
  const LIGHT = {light: 325, shine: 0.9, glow: 0.38, rim: 1.15, shade: 0.34, back: 0.42, side: 0.3};
  const cache = new Map();
  const state = new Map();
  let svg = null, counter = 0, enabled = false;

  function defs() {
    if (!svg) {
      svg = document.createElementNS(NS, 'svg');
      svg.setAttribute('width', '0'); svg.setAttribute('height', '0');
      svg.style.cssText = 'position:absolute;width:0;height:0;overflow:hidden;pointer-events:none';
      svg.appendChild(document.createElementNS(NS, 'defs'));
      document.body.appendChild(svg);
    }
    return svg.firstChild;
  }

  const soft = t => Math.pow(1 - Math.pow(1 - t, 4), 0.25);
  function bendTable(bezel, depth, most) {
    const n = Math.ceil(bezel * 2) + 1, table = new Float32Array(n);
    const e = 1e-3;
    let max = 0;
    for (let i = 0; i < n; i++) {
      const d = i / 2;
      let v = 0;
      if (d < bezel) {
        const t = Math.min(1 - e, Math.max(e, d / bezel));
        const slope = (soft(t + e) - soft(t - e)) / (2 * e) * (depth / bezel);
        const a = Math.atan(slope), b = Math.asin(Math.sin(a) / IOR);
        v = soft(Math.max(0, d) / bezel) * depth * Math.tan(a - b);
      }
      v = Math.max(-most, Math.min(most, v));
      table[i] = v; max = Math.max(max, Math.abs(v));
    }
    return {max: max || 1, at: d => { const x = d * 2; if (x <= 0) return table[0]; const i = Math.floor(x); if (i >= n - 1) return 0; return table[i] + (table[i + 1] - table[i]) * (x - i); }};
  }

  function boxField(x, y, w, h, r, q) {
    const dx = x - w / 2, dy = y - h / 2, qx = Math.abs(dx) - (w / 2 - r), qy = Math.abs(dy) - (h / 2 - r);
    let d, nx, ny;
    if (qx > 0 && qy > 0) { const l = Math.hypot(qx, qy) || 1; d = r - l; nx = Math.sign(dx) * qx / l; ny = Math.sign(dy) * qy / l; }
    else if (qx > qy) { d = r - qx; nx = Math.sign(dx); ny = 0; }
    else { d = r - qy; nx = 0; ny = Math.sign(dy); }
    q.x = -nx; q.y = -ny;
    return d;
  }
  const grain = (x, y) => { const v = 52.9829189 * ((0.06711056 * x + 0.00583715 * y) % 1); return v - Math.floor(v); };
  const fade = (d, band) => { const t = Math.max(0, Math.min(1, (d / band - 0.68) / 0.32)); return 1 - t * t * (3 - 2 * t); };

  function lightAt(d, nx, ny, o) {
    if (d < -0.5) return 0;
    const a = o.light * Math.PI / 180, f = ny * Math.cos(a) - nx * Math.sin(a);
    const lit = (f > 0 ? 1 : o.back) * Math.pow(Math.abs(f), 1.6), cover = Math.min(1, d + 0.5);
    const line = Math.min(1, o.shine) * Math.exp(-Math.pow((d / o.rim - 0.75) / 0.62, 2)) * (o.side + (1 - o.side) * lit);
    const glow = Math.min(1, o.glow) * Math.exp(-Math.pow(Math.max(0, d - 0.8) / 2.8, 2)) * lit;
    return (line + glow - line * glow) * cover;
  }

  function build(w, h, radius, dpr) {
    const bezel = Math.max(6, Math.min(P.bezel, Math.min(w, h) * 0.42));
    const depth = bezel * P.depth, most = bezel * Math.max(1.2, P.depth * 1.1);
    LIGHT.light = P.light; LIGHT.shine = P.shine / 100;
    const bend = bendTable(bezel, depth, most);
    const r = Math.min(radius, w / 2, h / 2), r2 = Math.min(Math.max(r, bezel), w / 2, h / 2);
    const band = Math.min(bezel * 0.5, w / 2, h / 2);
    const mk = (W, H) => { const c = document.createElement('canvas'); c.width = W; c.height = H; return c; };
    const cb = mk(w, h), ct = mk(w, h);
    const xb = cb.getContext('2d', {willReadFrequently: true}), xt = ct.getContext('2d', {willReadFrequently: true});
    const ib = xb.createImageData(w, h), it = xt.createImageData(w, h);
    const pb = ib.data, pt = it.data;
    for (let i = 0; i < w * h; i++) { pb[i * 4] = pb[i * 4 + 1] = pt[i * 4] = pt[i * 4 + 1] = 128; pb[i * 4 + 3] = pt[i * 4 + 3] = 255; }
    const q = {x: 0, y: 0}, n = {x: 0, y: 0};
    for (let y = 0; y < h; y++) {
      const flatRow = y > bezel + 1 && y < h - bezel - 1;
      for (let x = 0; x < w; x++) {
        if (flatRow && x > bezel + 1 && x < w - bezel - 1) { x = Math.max(x, w - Math.ceil(bezel) - 3); continue; }
        const d = boxField(x + 0.5, y + 0.5, w, h, r, n);
        boxField(x + 0.5, y + 0.5, w, h, r2, q);
        if (d < 0 || d >= bezel) continue;
        const s = bend.at(d), i = (y * w + x) * 4;
        pb[i] = Math.floor(127.5 + 127.5 * q.x * s / bend.max + grain(x, y));
        pb[i + 1] = Math.floor(127.5 + 127.5 * q.y * s / bend.max + grain(x + 47, y + 17));
        if (d < band) {
          const f = fade(d, band);
          pt[i] = Math.floor(127.5 + 127.5 * q.y * f); pt[i + 1] = Math.floor(127.5 - 127.5 * q.x * f);
        }
      }
    }
    xb.putImageData(ib, 0, 0); xt.putImageData(it, 0, 0);

    const k = Math.min(2, Math.max(1, dpr)), LW = Math.round((w + 2) * k), LH = Math.round((h + 2) * k);
    const cl = mk(LW, LH), xl = cl.getContext('2d', {willReadFrequently: true}), il = xl.createImageData(LW, LH), pl = il.data;
    for (let y = 0; y < LH; y++) {
      for (let x = 0; x < LW; x++) {
        const px = (x + 0.5) / k - 1, py = (y + 0.5) / k - 1;
        const d = boxField(px, py, w, h, r, n);
        if (d < -1.2 || d > 9) continue;
        boxField(px, py, w, h, r2, q);
        const white = lightAt(d, q.x, q.y, LIGHT), black = LIGHT.shade * Math.exp(-Math.pow((d + 0.2) / 0.55, 2));
        const a = white + black * (1 - white), i = (y * LW + x) * 4;
        pl[i] = pl[i + 1] = pl[i + 2] = a > 1e-4 ? Math.round(255 * white / a) : 255;
        pl[i + 3] = Math.round(a * 255);
      }
    }
    xl.putImageData(il, 0, 0);
    return {bend: cb.toDataURL(), turn: ct.toDataURL(), light: cl.toDataURL(), scale: 2 * bend.max};
  }

  function filterHTML(m) {
    const only = (from, r, g, b, res) => '<feColorMatrix in="' + from + '" type="matrix" values="' + r + ' 0 0 0 0 0 ' + g + ' 0 0 0 0 0 ' + b + ' 0 0 0 0 0 1 0" result="' + res + '"/>';
    const push = (from, by, scale, res) => '<feDisplacementMap in="' + from + '" in2="' + by + '" scale="' + scale.toFixed(2) + '" xChannelSelector="R" yChannelSelector="G" result="' + res + '"/>';
    return '<feImage href="' + m.bend + '" preserveAspectRatio="none" result="map"/>' +
      '<feImage href="' + m.turn + '" preserveAspectRatio="none" result="turn"/>' +
      push('SourceGraphic', 'map', m.scale, 'bent') +
      push('bent', 'turn', -2 * P.rainbow, 't0') + push('bent', 'turn', 2 * P.rainbow, 't2') +
      only('t0', 1, 0, 0, 'c0') + only('bent', 0, 1, 0, 'c1') + only('t2', 0, 0, 1, 'c2') +
      '<feComposite in="c0" in2="c1" operator="arithmetic" k1="0" k2="1" k3="1" k4="0" result="s1"/>' +
      '<feComposite in="s1" in2="c2" operator="arithmetic" k1="0" k2="1" k3="1" k4="0" result="s2"/>' +
      '<feGaussianBlur in="s2" stdDeviation="0.4"/>';
  }

  function apply(el) {
    const rect = el.getBoundingClientRect();
    const w = Math.round(rect.width), h = Math.round(rect.height);
    if (w < 24 || h < 20 || w * h > 1400000) return;
    let st = state.get(el);
    if (st && st.w === w && st.h === h) return;
    const radius = parseFloat(getComputedStyle(el).borderTopLeftRadius) || 18;
    const key = [w, h, Math.round(radius), window.devicePixelRatio || 1].join();
    let c = cache.get(key);
    if (!c) {
      if (cache.size > 120) dropCache();
      const m = build(w, h, radius, window.devicePixelRatio || 1);
      const id = 'lg' + (++counter);
      const f = document.createElementNS(NS, 'filter');
      f.id = id;
      f.setAttribute('x', '0'); f.setAttribute('y', '0'); f.setAttribute('width', '1'); f.setAttribute('height', '1');
      f.setAttribute('color-interpolation-filters', 'sRGB');
      f.innerHTML = filterHTML(m);
      defs().appendChild(f);
      c = {id, light: m.light};
      cache.set(key, c);
    }
    if (!st) { st = {}; state.set(el, st); }
    st.w = w; st.h = h;
    el.classList.add('lens');
    el.style.setProperty('--lens-light', 'url(' + c.light + ')');
    const v = 'blur(' + P.blur + 'px) saturate(' + (P.saturate / 100) + ') brightness(' + (P.bright / 100) + ') url(#' + c.id + ')';
    el.style.backdropFilter = v; el.style.webkitBackdropFilter = v;
  }

  function dropCache() {
    cache.forEach(c => { const f = document.getElementById(c.id); if (f) f.remove(); });
    cache.clear();
  }

  function clearAll() {
    state.forEach((st, el) => {
      el.classList.remove('lens'); el.style.backdropFilter = ''; el.style.webkitBackdropFilter = ''; el.style.removeProperty('--lens-light');
    });
    state.clear();
    dropCache();
  }
  function scan() {
    if (!enabled) return;
    state.forEach((st, el) => { if (!el.isConnected) state.delete(el); });
    document.querySelectorAll(SELECTOR).forEach(el => { try { apply(el); } catch (e) { console.error('lens', e); } });
  }
  let t = null;
  const later = () => { clearTimeout(t); t = setTimeout(scan, 80); };
  window.addEventListener('resize', later);
  return {
    set(on) { if (on === enabled) return; enabled = on; if (on) scan(); else clearAll(); },
    scan: later, now: scan,
    params(p) {
      let changed = false;
      for (const k in P) if (p[k] != null && P[k] !== +p[k]) { P[k] = +p[k]; changed = true; }
      if (changed && enabled) { clearAll(); later(); }
    }
  };
})();
