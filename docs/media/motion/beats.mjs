// Tempo, beat phase, downbeat and an energy map of an audio file, used to fit a music track
// to the films' 120 BPM grid.
//
//   node beats.mjs track.mp3 [--from 100 --to 140]
//
// Prints the best tempo, the time of the first beat, which beat of each bar carries the kick
// accent (the downbeat), and the loudness of every half second in the full mix and below 150 Hz.
import ffmpegPath from 'ffmpeg-static';
import { spawnSync } from 'node:child_process';

const argv = process.argv.slice(2);
const opt = (n, d) => { const i = argv.indexOf(`--${n}`); return i >= 0 ? Number(argv[i + 1]) : d; };
const file = argv[0];
const SR = 22050, HOP = 110; // about 5 ms per onset frame
const FR = SR / HOP;

function decode(af) {
  const args = ['-v', 'error', '-i', file, ...(af ? ['-af', af] : []), '-ac', '1', '-ar', String(SR), '-f', 'f32le', '-'];
  const r = spawnSync(ffmpegPath, args, { maxBuffer: 1 << 30 });
  if (r.status !== 0) throw new Error(String(r.stderr));
  const b = r.stdout;
  return new Float32Array(b.buffer.slice(b.byteOffset, b.byteOffset + b.byteLength));
}
function env(x) {
  const n = Math.floor(x.length / HOP), e = new Float32Array(n);
  for (let i = 0; i < n; i++) { let s = 0; for (let j = 0; j < HOP; j++) { const v = x[i * HOP + j]; s += v * v; } e[i] = Math.sqrt(s / HOP); }
  return e;
}
function onset(e) {
  const o = new Float32Array(e.length);
  for (let i = 1; i < e.length; i++) o[i] = Math.max(0, Math.log1p(200 * e[i]) - Math.log1p(200 * e[i - 1]));
  return o;
}
const at = (o, t) => { const f = t * FR, i = Math.floor(f), p = f - i; return i + 1 < o.length && i >= 0 ? o[i] * (1 - p) + o[i + 1] * p : 0; };

const full = decode(), low = decode('lowpass=f=150,lowpass=f=150');
const dur = full.length / SR;
const eF = env(full), eL = env(low);
const oF = onset(eF), oL = onset(eL);
const o = oF.map((v, i) => v + 2 * oL[i]);

// Comb search: tempo from --from to --to BPM in 0.05 steps, phase in 5 ms steps.
let best = { score: -1 };
for (let bpm = opt('from', 100); bpm <= opt('to', 140); bpm += 0.05) {
  const P = 60 / bpm;
  for (let ph = 0; ph < P; ph += 0.005) {
    let s = 0, n = 0;
    for (let t = ph; t < dur - 0.05; t += P) {
      // a little window so a beat a few ms off still counts
      s += Math.max(at(o, t - 0.01), at(o, t), at(o, t + 0.01));
      n++;
    }
    s /= n;
    if (s > best.score) best = { score: s, bpm, ph };
  }
}
const P = 60 / best.bpm;
// Downbeat: which of the four beat positions has the strongest low-end onsets.
const bars = [0, 1, 2, 3].map(m => {
  let s = 0;
  for (let k = 0, t = best.ph; t < dur; k++, t += P) if (k % 4 === m) s += Math.max(at(oL, t - 0.01), at(oL, t), at(oL, t + 0.01));
  return s;
});
const m = bars.indexOf(Math.max(...bars));
console.log(`file      ${file}`);
console.log(`duration  ${dur.toFixed(2)} s`);
console.log(`tempo     ${best.bpm.toFixed(2)} BPM (beat ${(P * 1000).toFixed(1)} ms)`);
console.log(`1st beat  ${best.ph.toFixed(3)} s`);
console.log(`downbeat  beat index ${m} of each bar → first downbeat at ${(best.ph + m * P).toFixed(3)} s`);
console.log(`accents   ${bars.map(b => b.toFixed(1)).join(' / ')}`);

// Energy map, one row per half second.
const rms = (e, a, b) => { let s = 0, n = 0; for (let i = Math.floor(a * FR); i < Math.min(e.length, b * FR); i++) { s += e[i] * e[i]; n++; } return Math.sqrt(s / Math.max(1, n)); };
const db = v => 20 * Math.log10(v + 1e-9);
console.log('\n   t    full dB            low dB');
for (let t = 0; t < dur; t += 0.5) {
  const f = db(rms(eF, t, t + 0.5)), l = db(rms(eL, t, t + 0.5));
  const bar = (v) => '#'.repeat(Math.max(0, Math.round((v + 50) / 2)));
  console.log(`${t.toFixed(1).padStart(5)}  ${f.toFixed(1).padStart(6)} ${bar(f).padEnd(22)} ${l.toFixed(1).padStart(6)} ${bar(l)}`);
}
