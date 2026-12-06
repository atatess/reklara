// Score film A: fit the music to the 120 BPM grid, shape it around the story, add sound
// effects on the film's own event times, and mux the result with the silent render.
//
//   node sound.mjs --music audio/music.mp3 [--video ../Reklara-film-dm.mp4] [--out ../Reklara-film-dm-sound.mp4]
//
// The event times come from the T object in film-a.html, so if the film's timing changes, run
// this again. Everything here is deterministic: the noise comes from a seeded generator.
//
// Shape of the score:
//   0-8 s      the track's intro (plucks only); clicks and pops on the UI
//   8 s        the groove enters as the DM opens
//   16-18.5 s  low-pass breakdown while the finished Dosya holds on screen
//   18.5-20 s  build from the copy click: the filter opens, a noise riser, a quarter-beat gap
//   20 s       the drop on "Yayında ✓", with an impact and a chime in the track's key
//   22 s       final downbeat, the band cuts and the reverb rings out to the end
import ffmpegPath from 'ffmpeg-static';
import { spawnSync } from 'node:child_process';
import fs from 'node:fs';

const argv = process.argv.slice(2);
const opt = (n, d) => { const i = argv.indexOf(`--${n}`); return i >= 0 ? argv[i + 1] : d; };
const MUSIC = opt('music', 'audio/music.mp3');
const VIDEO = opt('video', '../Reklara-film-dm.mp4');
const OUT = opt('out', '../Reklara-film-dm-sound.mp4');
const MUSIC_OFFSET = Number(opt('offset', 0.03)); // the track's beats sit 30-35 ms late
const SR = 48000;

// ---- timeline from the film ---------------------------------------------------------------
const html = fs.readFileSync('film-a.html', 'utf8');
const T = new Function('return ' + html.match(/const T = (\{[\s\S]*?\});/)[1])();
const DUR = Number(html.match(/window\.DURATION = ([\d.]+)/)[1]);
const N = Math.round(DUR * SR);
const BREAK = 16.0, BUILD = T.click5, GAP = 19.875, DROP = 20.0, END = 22.0;

// ---- helpers ------------------------------------------------------------------------------
const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));
const db = g => Math.pow(10, g / 20);
const expLerp = (a, b, p) => a * Math.pow(b / a, clamp(p));
let seed = 0x5eed;
const rnd = () => { seed |= 0; seed = (seed + 0x6d2b79f5) | 0; let t = Math.imul(seed ^ (seed >>> 15), 1 | seed); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
const noise = () => rnd() * 2 - 1;

class Biquad {
  constructor() { this.z1 = 0; this.z2 = 0; this.set('lp', 20000, 0.707); }
  set(type, f, Q) {
    const w = (2 * Math.PI * Math.min(f, SR * 0.45)) / SR, c = Math.cos(w), s = Math.sin(w), al = s / (2 * Q);
    let b0, b1, b2;
    if (type === 'lp') { b0 = (1 - c) / 2; b1 = 1 - c; b2 = (1 - c) / 2; }
    else if (type === 'hp') { b0 = (1 + c) / 2; b1 = -(1 + c); b2 = (1 + c) / 2; }
    else { b0 = al; b1 = 0; b2 = -al; } // band-pass, 0 dB peak
    const a0 = 1 + al;
    this.b0 = b0 / a0; this.b1 = b1 / a0; this.b2 = b2 / a0; this.a1 = (-2 * c) / a0; this.a2 = (1 - al) / a0;
    return this;
  }
  run(x) { const y = this.b0 * x + this.z1; this.z1 = this.b1 * x - this.a1 * y + this.z2; this.z2 = this.b2 * x - this.a2 * y; return y; }
}

// Freeverb, for the ending and a little space on the effects.
class Comb { constructor(n) { this.b = new Float32Array(n); this.i = 0; this.s = 0; } run(x, fb, d) { const y = this.b[this.i]; this.s = y * (1 - d) + this.s * d; this.b[this.i] = x + this.s * fb; if (++this.i >= this.b.length) this.i = 0; return y; } }
class Allpass { constructor(n) { this.b = new Float32Array(n); this.i = 0; } run(x) { const b = this.b[this.i]; this.b[this.i] = x + b * 0.5; if (++this.i >= this.b.length) this.i = 0; return b - x; } }
function reverb(inL, inR, room = 0.88, damp = 0.25) {
  const k = SR / 44100, mk = (n, sp) => Math.round((n + sp) * k);
  const CL = [1116, 1188, 1277, 1356, 1422, 1491, 1557, 1617];
  const AL = [556, 441, 341, 225];
  const ch = sp => ({ c: CL.map(n => new Comb(mk(n, sp))), a: AL.map(n => new Allpass(mk(n, sp))) });
  const L = ch(0), R = ch(23), fb = room * 0.28 + 0.7, d = damp * 0.4;
  const oL = new Float32Array(inL.length), oR = new Float32Array(inL.length);
  for (let i = 0; i < inL.length; i++) {
    const x = (inL[i] + inR[i]) * 0.015;
    let l = 0, r = 0;
    for (const c of L.c) l += c.run(x, fb, d);
    for (const c of R.c) r += c.run(x, fb, d);
    for (const a of L.a) l = a.run(l);
    for (const a of R.a) r = a.run(r);
    oL[i] = l; oR[i] = r;
  }
  return [oL, oR];
}

// ---- music --------------------------------------------------------------------------------
function decode(file, ch) {
  const r = spawnSync(ffmpegPath, ['-v', 'error', '-i', file, '-ac', String(ch), '-ar', String(SR), '-f', 'f32le', '-'], { maxBuffer: 1 << 30 });
  if (r.status !== 0) throw new Error(String(r.stderr));
  const b = r.stdout;
  return new Float32Array(b.buffer.slice(b.byteOffset, b.byteOffset + b.byteLength));
}
const raw = decode(MUSIC, 2);
const off = Math.round(MUSIC_OFFSET * SR);
const mL = new Float32Array(N), mR = new Float32Array(N);
for (let i = 0; i < N; i++) { const j = i + off; if (j * 2 + 1 < raw.length) { mL[i] = raw[j * 2]; mR[i] = raw[j * 2 + 1]; } }

// Key of the track (Krumhansl-Kessler profiles over a Goertzel chroma of the groove), so the
// chimes sit in key.
function key(x, t0, t1) {
  const W = 16384, pcs = new Float64Array(12);
  const mono = i => (x[0][i] + x[1][i]) / 2;
  for (let s = Math.floor(t0 * SR); s + W < t1 * SR; s += W) {
    for (let m = 48; m <= 95; m++) {
      const f = 440 * Math.pow(2, (m - 69) / 12), w = (2 * Math.PI * f) / SR, cw = 2 * Math.cos(w);
      let s1 = 0, s2 = 0;
      for (let n = 0; n < W; n++) { const s0 = mono(s + n) * (0.5 - 0.5 * Math.cos((2 * Math.PI * n) / W)) + cw * s1 - s2; s2 = s1; s1 = s0; }
      pcs[m % 12] += Math.sqrt(Math.max(0, s1 * s1 + s2 * s2 - cw * s1 * s2));
    }
  }
  const MAJ = [6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88];
  const MIN = [6.33, 2.68, 3.52, 5.38, 2.6, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17];
  const corr = (p, r) => { const a = [...pcs], b = p.map((_, i) => p[(i - r + 12) % 12]); const ma = a.reduce((s, v) => s + v) / 12, mb = b.reduce((s, v) => s + v) / 12; let n = 0, da = 0, dbb = 0; for (let i = 0; i < 12; i++) { n += (a[i] - ma) * (b[i] - mb); da += (a[i] - ma) ** 2; dbb += (b[i] - mb) ** 2; } return n / Math.sqrt(da * dbb); };
  let best = { r: -2 };
  for (let t = 0; t < 12; t++) for (const [mode, p] of [['major', MAJ], ['minor', MIN]]) { const r = corr(p, t); if (r > best.r) best = { r, tonic: t, mode }; }
  return { ...best, pcs: [...pcs].map(v => v / Math.max(...pcs)) };
}
const K = key([mL, mR], 8, 16);
const NAMES = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B'];
const hz = m => 440 * Math.pow(2, (m - 69) / 12);
const TON = 60 + K.tonic, THIRD = TON + (K.mode === 'major' ? 4 : 3), FIFTH = TON + 7;

// Filters and level over time.
const lpAt = t =>
  t < BREAK - 0.05 ? 20000
  : t < BREAK + 0.1 ? expLerp(20000, 650, (t - BREAK + 0.05) / 0.15)
  : t < BUILD ? 650
  : t < GAP ? expLerp(650, 16000, Math.pow((t - BUILD) / (GAP - BUILD), 1.6))
  : 20000;
// The bass leaves with the breakdown and only comes back on the drop.
const hpAt = t =>
  t < BREAK - 0.05 ? 20
  : t < BREAK + 0.1 ? expLerp(20, 150, (t - BREAK + 0.05) / 0.15)
  : t < BUILD ? 150
  : t < GAP ? expLerp(150, 320, (t - BUILD) / (GAP - BUILD))
  : 20;
const gainAt = t => {
  let g = t >= BREAK && t < BUILD ? db(-2) : 1;
  if (t >= GAP) g *= 1 - clamp((t - GAP) / 0.006);            // quarter-beat gap before the drop
  if (t >= DROP - 0.004) g = clamp((t - DROP + 0.004) / 0.004);  // back in, kick intact
  if (t >= END + 0.13) g *= 1 - clamp((t - END - 0.13) / 0.05);  // band cuts after the last downbeat
  return g;
};
const sendAt = t => (t < END - 0.5 ? 0 : t < END + 0.18 ? 0.7 : 0);
{
  const lp = [0, 1].map(() => [new Biquad(), new Biquad()]), hp = [0, 1].map(() => new Biquad());
  const sL = new Float32Array(N), sR = new Float32Array(N);
  for (let i = 0; i < N; i++) {
    const t = i / SR;
    if (i % 32 === 0) {
      const f = lpAt(t), h = hpAt(t);
      for (const c of lp) { c[0].set('lp', f, 0.54); c[1].set('lp', f, 1.31); }
      for (const c of hp) c.set('hp', h, 0.707);
    }
    const g = gainAt(t);
    let l = hp[0].run(lp[0][1].run(lp[0][0].run(mL[i]))) * g;
    let r = hp[1].run(lp[1][1].run(lp[1][0].run(mR[i]))) * g;
    mL[i] = l; mR[i] = r;
    const s = sendAt(t); sL[i] = l * s; sR[i] = r * s;
  }
  const [wL, wR] = reverb(sL, sR, 0.9, 0.3);
  for (let i = 0; i < N; i++) { mL[i] += wL[i] * 0.9; mR[i] += wR[i] * 0.9; }
}

// ---- sound effects ------------------------------------------------------------------------
const fL = new Float32Array(N), fR = new Float32Array(N);   // effects, dry
const vL = new Float32Array(N), vR = new Float32Array(N);   // effects send to reverb
function place(t0, dur, gen, { gain = 1, pan = 0, send = 0.15 } = {}) {
  const a = Math.round(t0 * SR), n = Math.round(dur * SR);
  const gl = gain * Math.cos(((pan + 1) * Math.PI) / 4) * Math.SQRT2, gr = gain * Math.sin(((pan + 1) * Math.PI) / 4) * Math.SQRT2;
  for (let k = 0; k < n; k++) {
    const i = a + k; if (i < 0 || i >= N) continue;
    const x = gen(k / SR, k);
    const p = typeof pan === 'function' ? pan(k / n) : null;
    const L = p == null ? gl : gain * Math.cos(((p + 1) * Math.PI) / 4) * Math.SQRT2, R = p == null ? gr : gain * Math.sin(((p + 1) * Math.PI) / 4) * Math.SQRT2;
    fL[i] += x * L; fR[i] += x * R; vL[i] += x * L * send; vR[i] += x * R * send;
  }
}
// A trackpad click: a bright tick and a small body.
const click = t => place(t - 0.015, 0.06, (s) => {
  const bp = click.bp || (click.bp = new Biquad().set('bp', 4200, 1.2));
  return 0.7 * Math.sin(2 * Math.PI * 3100 * s) * Math.exp(-s / 0.0035) + 0.6 * bp.run(noise()) * Math.exp(-s / 0.005) + 0.35 * Math.sin(2 * Math.PI * 190 * s) * Math.exp(-s / 0.018);
}, { gain: 0.32, send: 0.05 });
// A soft pop that glides up, for things that spring into place.
const pop = (t, f0 = 420, f1 = 900, g = 0.22, len = 0.12) => { let ph = 0; place(t, len, s => { const f = expLerp(f0, f1, s / 0.035); ph += (2 * Math.PI * f) / SR; return Math.sin(ph) * clamp(s / 0.002) * Math.exp(-s / 0.03); }, { gain: g, send: 0.12 }); };
// A short bell-like note.
const bell = (t, m, g = 0.12, dec = 0.35, pan = 0) => place(t, dec * 5, s => { const f = hz(m); return (Math.sin(2 * Math.PI * f * s) + 0.22 * Math.sin(4 * Math.PI * f * s) * Math.exp(-s / (dec * 0.4)) + 0.06 * Math.sin(2 * Math.PI * f * 3.01 * s) * Math.exp(-s / (dec * 0.2))) * clamp(s / 0.002) * Math.exp(-s / dec); }, { gain: g, pan, send: 0.35 });
// Filtered noise whose band sweeps from f0 to f1, shaped like a breath.
function whoosh(t, dur, f0, f1, g = 0.2, { peak = 0.6, pan = 0, q = 1.1, send = 0.2 } = {}) {
  const bp1 = new Biquad(), bp2 = new Biquad();
  place(t, dur, (s, k) => {
    const p = s / dur;
    if (k % 16 === 0) { const f = expLerp(f0, f1, p); bp1.set('bp', f, q); bp2.set('bp', f * 1.5, q); }
    const e = p < peak ? Math.pow(p / peak, 2) : Math.pow(1 - (p - peak) / (1 - peak), 1.5);
    const n = noise();
    return (bp1.run(n) + 0.5 * bp2.run(n)) * e;
  }, { gain: g, pan, send });
}
// A felt-tip stroke: band-passed noise, fluttering at the speed of the pen.
function scratch(t, dur, g = 0.16, rate = 26) {
  const bp = new Biquad().set('bp', 3400, 1.4), hp = new Biquad().set('hp', 1800, 0.7);
  place(t, dur, s => {
    const p = s / dur, e = Math.sin(Math.PI * clamp(p)) ** 0.6;
    const am = 0.45 + 0.55 * Math.abs(Math.sin(2 * Math.PI * rate * s + 2 * Math.sin(9 * s)));
    return (bp.run(noise()) + 0.25 * hp.run(noise())) * e * am;
  }, { gain: g, send: 0.08 });
}
// Paper sliding.
function swish(t, dur, g = 0.12) {
  const lp = new Biquad().set('lp', 2600, 0.6), hp = new Biquad().set('hp', 500, 0.6);
  place(t, dur, s => { const p = s / dur; return hp.run(lp.run(noise())) * clamp(p / 0.15) * Math.pow(1 - p, 1.4); }, { gain: g, send: 0.1 });
}
// Key ticks while the blue line is typed.
function typing(t, dur, rate = 17, g = 0.09) {
  for (let s = 0; s < dur; s += 1 / rate) {
    const bp = new Biquad().set('bp', 3600 + rnd() * 1600, 2.5), jitter = (rnd() - 0.5) * 0.012;
    place(t + s + jitter, 0.02, u => bp.run(noise()) * Math.exp(-u / 0.003), { gain: g * (0.7 + 0.3 * rnd()), pan: (rnd() - 0.5) * 0.3, send: 0.05 });
  }
}
// Rising noise into the drop.
function riser(t0, t1, g = 0.2) {
  const bp = new Biquad();
  place(t0, t1 - t0, (s, k) => {
    const p = s / (t1 - t0);
    if (k % 16 === 0) bp.set('bp', expLerp(500, 9000, p), 0.9);
    return bp.run(noise()) * Math.pow(p, 2.2) * (1 - clamp((p - 0.997) / 0.003));
  }, { gain: g, send: 0.25 });
}
// The drop: a sub thump, a body and a long airy wash.
function impact(t, g = 0.55) {
  let ph = 0;
  const lp = new Biquad().set('lp', 1400, 0.7), hp = new Biquad().set('hp', 5200, 0.7);
  place(t, 1.6, s => {
    const f = expLerp(62, 38, s / 0.35); ph += (2 * Math.PI * f) / SR;
    return 0.9 * Math.sin(ph) * Math.exp(-s / 0.42) + 0.5 * lp.run(noise()) * Math.exp(-s / 0.09) + 0.22 * hp.run(noise()) * Math.exp(-s / 0.65);
  }, { gain: g, send: 0.3 });
}
// A deep wooden knock.
const knock = (t, g = 0.22) => { let ph = 0; place(t, 0.25, s => { const f = expLerp(160, 90, s / 0.05); ph += (2 * Math.PI * f) / SR; return Math.sin(ph) * clamp(s / 0.001) * Math.exp(-s / 0.06); }, { gain: g, send: 0.15 }); };

// Opening: highlighter stroke, squeeze into a dot, the pill.
scratch(T.hl + 0.02, 0.42, 0.07, 14);
whoosh(T.squeeze, 0.5, 3500, 700, 0.1, { peak: 0.75 });
pop(T.pill + 0.02, 260, 620, 0.26, 0.16);
// Drafts and the post.
click(T.click1);
whoosh(T.click1 + 0.02, 0.4, 600, 2800, 0.08, { peak: 0.35 });
pop(T.unfoldPlus + 0.02, 700, 1100, 0.07, 0.08);
pop(T.unfoldCorners + 0.02, 760, 1200, 0.06, 0.08);
click(T.click2);
whoosh(T.grow, 0.9, 400, 2200, 0.14, { peak: 0.45, pan: p => -0.3 + 0.6 * p });
click(T.click3);
pop(T.chip + 0.03, 500, 1000, 0.16);
click(T.click4);
whoosh(T.phone, 0.8, 1800, 500, 0.1, { peak: 0.4 });
// The chat: incoming notes in key, outgoing pops.
pop(T.typing1 + 0.02, 600, 900, 0.07, 0.08);
bell(T.q1, TON + 12, 0.09, 0.18, -0.15);
scratch(T.q1 + 0.3, 0.26, 0.05, 18);                 // highlighter on "önceki fiyat"
pop(T.a1, 380, 820, 0.13, 0.1);
bell(T.q2, TON + 12, 0.09, 0.18, -0.15);
pop(T.a2, 380, 820, 0.13, 0.1);
pop(T.typing2 + 0.02, 600, 900, 0.06, 0.08);
bell(T.res, THIRD + 12, 0.08, 0.22, -0.15); bell(T.res + 0.09, FIFTH + 12, 0.08, 0.3, -0.15);
// The Dosya.
whoosh(T.dos, 0.62, 350, 2400, 0.2, { peak: 0.5, pan: p => 0.4 - 0.8 * p });
scratch(T.underline, 0.34, 0.15, 30);
pop(T.underline + 0.28, 700, 1300, 0.08, 0.08);
scratch(T.stamp, 0.45, 0.15, 24);
knock(T.stamp + 0.12, 0.24);
pop(T.finding, 600, 1000, 0.06, 0.08);
swish(T.prec, 0.42, 0.13);
swish(T.sugg, 0.45, 0.11);
typing(T.type, 0.55);
bell(T.check + 0.05, FIFTH + 12, 0.05, 0.2);
// Copy, share, live.
click(T.click5);
whoosh(T.click5 + 0.02, 0.42, 1500, 300, 0.08, { peak: 0.6 });
pop(T.s2 + 0.07, 700, 1100, 0.07, 0.08);
riser(BUILD, GAP, 0.22);
impact(DROP, 0.6);
bell(DROP + 0.01, FIFTH + 12, 0.11, 0.45, 0.1); bell(DROP + 0.13, TON + 24, 0.11, 0.6, 0.1);
// Flood, contract, logo, last downbeat.
whoosh(T.flood - 0.05, 0.42, 300, 5000, 0.3, { peak: 0.75, q: 0.8 });
whoosh(T.contract, 0.38, 6000, 600, 0.18, { peak: 0.85, q: 0.9 });
pop(T.logo2 + 0.04, 300, 700, 0.18, 0.18);
bell(T.logo2 + 0.05, TON + 12, 0.07, 0.8); bell(T.logo2 + 0.05, THIRD + 12, 0.05, 0.8); bell(T.logo2 + 0.05, FIFTH + 12, 0.05, 0.8);
impact(END, 0.32);

// ---- mix ----------------------------------------------------------------------------------
const [rL, rR] = reverb(vL, vR, 0.8, 0.35);
const L = new Float32Array(N), R = new Float32Array(N);
for (let i = 0; i < N; i++) {
  const t = i / SR, fade = 1 - clamp((t - (DUR - 0.35)) / 0.35);
  L[i] = (mL[i] * 0.8 + fL[i] + rL[i] * 0.8) * fade;
  R[i] = (mR[i] * 0.8 + fR[i] + rR[i] * 0.8) * fade;
}
fs.mkdirSync('audio', { recursive: true });
const wav = 'audio/film-a-mix.wav';
function writeWav(file) {
  const data = Buffer.alloc(N * 8);
  for (let i = 0; i < N; i++) { data.writeFloatLE(L[i], i * 8); data.writeFloatLE(R[i], i * 8 + 4); }
  const h = Buffer.alloc(44);
  h.write('RIFF', 0); h.writeUInt32LE(36 + data.length, 4); h.write('WAVE', 8); h.write('fmt ', 12);
  h.writeUInt32LE(16, 16); h.writeUInt16LE(3, 20); h.writeUInt16LE(2, 22); h.writeUInt32LE(SR, 24);
  h.writeUInt32LE(SR * 8, 28); h.writeUInt16LE(8, 32); h.writeUInt16LE(32, 34); h.write('data', 36); h.writeUInt32LE(data.length, 40);
  fs.writeFileSync(file, Buffer.concat([h, data]));
}
const measure = file => {
  const r = spawnSync(ffmpegPath, ['-hide_banner', '-nostats', '-i', file, '-af', 'loudnorm=I=-14:TP=-1.5:print_format=json', '-f', 'null', '-'], { encoding: 'utf8' });
  return JSON.parse(r.stderr.slice(r.stderr.lastIndexOf('{'), r.stderr.lastIndexOf('}') + 1));
};
const peakDb = () => 20 * Math.log10(Math.max(...[L, R].map(a => a.reduce((m, v) => Math.max(m, Math.abs(v)), 0))));

// Loudness: one gain to -14 LUFS for the whole film, then a look-ahead limiter catches the
// few peaks above -2 dBFS (the drop, the clicks). No dynamic normalisation, so no pumping.
writeWav(wav);
const before = measure(wav);
const L0 = L.slice(), R0 = R.slice();
let target = -14, after;
for (let pass = 0; pass < 3; pass++) {
const gain = db(target - Number(before.input_i));
for (let i = 0; i < N; i++) { L[i] = L0[i] * gain; R[i] = R0[i] * gain; }
{
  const ceil = db(-2.3), la = Math.round(0.004 * SR), rel = 1 - Math.exp(-1 / (0.08 * SR));
  const req = new Float32Array(N);
  for (let i = 0; i < N; i++) { const p = Math.max(Math.abs(L[i]), Math.abs(R[i])); req[i] = p > ceil ? ceil / p : 1; }
  const w = new Float32Array(N);              // min of req over the next `la` samples
  const dq = [];
  for (let i = N - 1; i >= 0; i--) {
    while (dq.length && req[dq[dq.length - 1]] >= req[i]) dq.pop();
    dq.push(i);
    while (dq[0] > i + la) dq.shift();
    w[i] = req[dq[0]];
  }
  let acc = 0, g = 1;
  for (let i = 0; i < N; i++) {             // box-average the minimum into a ramp, then release slowly
    acc += w[i] - (i >= la ? w[i - la] : 1);
    const box = (acc + la) / la;              // acc holds the window sum minus la

    g = Math.min(box, g + (1 - g) * rel);
    L[i] *= g; R[i] *= g;
  }
}
writeWav(wav);
after = measure(wav);
// The limiter takes a little loudness off; aim higher by that much and run it again.
if (Math.abs(Number(after.input_i) + 14) < 0.15) break;
target += -14 - Number(after.input_i);
}
console.log(`key       ${NAMES[K.tonic]} ${K.mode} (r ${K.r.toFixed(2)})  chroma ${K.pcs.map((v, i) => `${NAMES[i]} ${v.toFixed(2)}`).join(' ')}`);
console.log(`loudness  ${before.input_i} LUFS → ${after.input_i} LUFS, true peak ${after.input_tp} dBTP, sample peak ${peakDb().toFixed(1)} dBFS, LRA ${after.input_lra}`);

// ---- mux ----------------------------------------------------------------------------------
const p2 = spawnSync(ffmpegPath, ['-y', '-v', 'error', '-i', VIDEO, '-i', wav, '-map', '0:v', '-map', '1:a', '-c:v', 'copy', '-c:a', 'aac', '-b:a', '192k', '-shortest', '-movflags', '+faststart', OUT], { encoding: 'utf8' });
if (p2.status !== 0) throw new Error(p2.stderr.slice(-2000));
console.log(`wrote     ${OUT}`);
