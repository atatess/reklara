// Reklara motion kit. Every style is a pure function of t (seconds): no CSS transitions,
// no timers, no state carried between frames. A film defines window.DURATION and
// window.seek(t), then sets window.__ready = true once fonts and images have loaded.
(function () {
  const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));
  const lerp = (a, b, p) => a + (b - a) * p;

  const E = {
    lin: p => p,
    inQuad: p => p * p,
    inCubic: p => p * p * p,
    outCubic: p => 1 - Math.pow(1 - p, 3),
    inOutCubic: p => (p < 0.5 ? 4 * p * p * p : 1 - Math.pow(-2 * p + 2, 3) / 2),
    outQuint: p => 1 - Math.pow(1 - p, 5),
    inOutQuint: p => (p < 0.5 ? 16 * p ** 5 : 1 - Math.pow(-2 * p + 2, 5) / 2),
    outExpo: p => (p >= 1 ? 1 : 1 - Math.pow(2, -10 * p)),
    inOutExpo: p =>
      p <= 0 ? 0 : p >= 1 ? 1 : p < 0.5 ? Math.pow(2, 20 * p - 10) / 2 : (2 - Math.pow(2, -20 * p + 10)) / 2,
  };

  // Progress 0..1 of a segment that starts at `start` and lasts `dur` seconds.
  const seg = (t, start, dur, ease = E.outCubic) => ease(clamp((t - start) / dur));

  // Closed-form spring step response, 0 -> 1. zeta < 1 overshoots a little.
  function spring(dt, zeta = 0.72, f = 2.4) {
    if (dt <= 0) return 0;
    const w = 2 * Math.PI * f;
    if (zeta < 1) {
      const wd = w * Math.sqrt(1 - zeta * zeta);
      return 1 - Math.exp(-zeta * w * dt) * (Math.cos(wd * dt) + ((zeta * w) / wd) * Math.sin(wd * dt));
    }
    return 1 - Math.exp(-w * dt) * (1 + w * dt);
  }

  // Keyframes: [[t, value, ease?], ...]. Values may be numbers or arrays of numbers.
  function kf(t, keys) {
    if (t <= keys[0][0]) return keys[0][1];
    for (let i = 1; i < keys.length; i++) {
      const [t1, v1, e] = keys[i];
      const [t0, v0] = keys[i - 1];
      if (t <= t1) {
        const p = (e || E.inOutCubic)(clamp((t - t0) / (t1 - t0 || 1e-9)));
        return Array.isArray(v0) ? v0.map((x, j) => lerp(x, v1[j], p)) : lerp(v0, v1, p);
      }
    }
    return keys[keys.length - 1][1];
  }

  const $ = s => document.querySelector(s);
  const $$ = s => Array.from(document.querySelectorAll(s));
  const css = (el, o) => {
    for (const k in o) el.style[k] = o[k];
  };
  const show = (el, on) => {
    el.style.visibility = on ? 'inherit' : 'hidden';
  };

  // A wavy red-pen underline from x0 to x1 at baseline y.
  function wavy(x0, x1, y, amp = 3.2, wl = 15) {
    const h = wl / 2;
    let d = `M ${x0.toFixed(1)} ${y.toFixed(1)}`;
    let up = true;
    for (let x = x0; x < x1 - 0.1; x += h) {
      const nx = Math.min(x + h, x1);
      d += ` Q ${((x + nx) / 2).toFixed(1)} ${(y + (up ? -2 * amp : 2 * amp)).toFixed(1)} ${nx.toFixed(1)} ${y.toFixed(1)}`;
      up = !up;
    }
    return d;
  }

  // A hand-drawn loop around a box, like a red pen circling a word.
  function loop(cx, cy, rx, ry, tilt = -6) {
    const pts = [];
    const n = 64;
    for (let i = 0; i <= n * 1.12; i++) {
      const a = (i / n) * Math.PI * 2 - Math.PI * 0.9;
      const wob = 1 + 0.035 * Math.sin(i * 0.45) + (i > n ? 0.06 * ((i - n) / (n * 0.12)) : 0);
      pts.push([rx * wob * Math.cos(a), ry * wob * Math.sin(a)]);
    }
    const r = (tilt * Math.PI) / 180;
    const c = Math.cos(r);
    const s = Math.sin(r);
    return (
      'M ' +
      pts
        .map(([x, y]) => `${(cx + x * c - y * s).toFixed(1)} ${(cy + x * s + y * c).toFixed(1)}`)
        .join(' L ')
    );
  }

  // Box of an element (or a sub-range of its client rects) relative to `root`, measured
  // while nothing in between is transformed.
  function boxIn(el, root) {
    const r = root.getBoundingClientRect();
    return Array.from(el.getClientRects()).map(q => ({
      x: q.left - r.left,
      y: q.top - r.top,
      w: q.width,
      h: q.height,
    }));
  }

  // Turkish thousands separator.
  const trNum = n => Math.round(n).toString().replace(/\B(?=(\d{3})+(?!\d))/g, '.');

  async function ready() {
    await document.fonts.ready;
    const fams = [
      '800 100px "Bricolage Grotesque"',
      '700 100px "Bricolage Grotesque"',
      '400 20px Figtree',
      '500 20px Figtree',
      '600 20px Figtree',
      '700 20px Figtree',
      '400 20px Newsreader',
      'italic 400 20px Newsreader',
      '600 20px Caveat',
    ];
    for (const f of fams) {
      for (const txt of ['Reklara', 'çğıİşöüÇĞŞÖÜ']) await document.fonts.load(f, txt);
    }
    await Promise.all(
      Array.from(document.images).map(img => (img.complete ? img.decode().catch(() => {}) : img.decode().catch(() => {})))
    );
  }

  window.K = { clamp, lerp, E, seg, spring, kf, $, $$, css, show, wavy, loop, boxIn, trNum, ready, BEAT: 0.5 };
})();
