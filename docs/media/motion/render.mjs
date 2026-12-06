// Render a seek(t) film to MP4, or save stills for checking.
//
//   node render.mjs film-a.html ../Reklara-film-dm.mp4 [--fps 60] [--sub 2] [--hisub 16 --hi 12-12.8]
//   node render.mjs film-a.html --stills 0.5,2,4.25 [--sheet probe/a-sheet.jpg]
//
// --sub N renders N subframes per output frame and blends them (ffmpeg tmix) for real
// motion blur. Output is silent H.264, 1920x1080, yuv420p. The films sit on a 120 BPM
// grid, so a 120 BPM track can be muxed in later without re-rendering.
import { chromium } from 'playwright';
import ffmpegPath from 'ffmpeg-static';
import { spawn } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';
import { pathToFileURL } from 'node:url';

const argv = process.argv.slice(2);
const opt = (name, def) => {
  const i = argv.indexOf(`--${name}`);
  return i >= 0 ? argv[i + 1] : def;
};
const html = argv[0];
const out = argv[1] && !argv[1].startsWith('--') ? argv[1] : null;
const fps = Number(opt('fps', 60));
const sub = Number(opt('sub', 2));
const stills = opt('stills', null);
const sheet = opt('sheet', null);
const from = Number(opt('from', 0));

const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: 1920, height: 1080 }, deviceScaleFactor: 1 });
page.on('console', m => {
  if (m.type() === 'error' || m.type() === 'warning') console.log('[page]', m.type(), m.text());
});
page.on('pageerror', e => console.log('[pageerror]', e.message));
await page.goto(pathToFileURL(path.resolve(html)).href);
await page.waitForFunction(() => window.__ready === true, null, { timeout: 60000 });
const dur = Number(opt('to', await page.evaluate(() => window.DURATION)));

const seek = t => page.evaluate(async tt => window.seek(tt), t);

function run(args, input) {
  return new Promise((res, rej) => {
    const p = spawn(ffmpegPath, args, { stdio: [input ? 'pipe' : 'ignore', 'ignore', 'pipe'] });
    let err = '';
    p.stderr.on('data', d => (err += d));
    p.on('close', c => (c === 0 ? res() : rej(new Error(err.slice(-2000)))));
    if (input) input(p);
  });
}

if (stills) {
  const base = path.basename(html, '.html');
  fs.mkdirSync('probe', { recursive: true });
  const ts = stills.split(',').map(Number);
  const files = [];
  for (const t of ts) {
    await seek(t);
    const f = `probe/${base}-${t.toFixed(2)}.jpg`;
    await page.screenshot({ path: f, type: 'jpeg', quality: 90 });
    files.push(f);
  }
  console.log(files.join('\n'));
  if (sheet) {
    const cols = Math.min(3, files.length);
    const rows = Math.ceil(files.length / cols);
    const w = 640, h = 360;
    const inputs = files.flatMap(f => ['-i', f]);
    let filt = files.map((_, i) => `[${i}:v]scale=${w}:${h},drawtext=text='${ts[i].toFixed(2)}':x=8:y=8:fontsize=24:fontcolor=white:box=1:boxcolor=black@0.6[v${i}]`).join(';');
    const layout = files.map((_, i) => `${(i % cols) * w}_${Math.floor(i / cols) * h}`).join('|');
    filt += ';' + files.map((_, i) => `[v${i}]`).join('') + `xstack=inputs=${files.length}:layout=${layout}:fill=black`;
    if (files.length === 1) filt = `[0:v]scale=${w}:${h}`;
    await run(['-y', '-v', 'error', ...inputs, '-filter_complex', filt, sheet]);
    console.log('sheet', sheet, `${cols}x${rows}`);
  }
  await browser.close();
  process.exit(0);
}

if (!out) throw new Error('give an output path or --stills');

// --hisub N --hi a-b,c-d renders the frames inside those time ranges with N subframes instead
// of --sub, for moves too fast for a few samples to blur smoothly. Each stretch with one
// subframe count is encoded on its own, then the parts are joined without re-encoding.
const hisub = Number(opt('hisub', sub));
const hi = (opt('hi', '') || '').split(',').filter(Boolean).map(r => r.split('-').map(Number));
const subAt = t => (hi.some(([a, b]) => t >= a && t < b) ? hisub : sub);
const k0 = Math.round(from * fps), k1 = Math.round(dur * fps);
const parts = [];
for (let k = k0; k < k1; k++) {
  const s = subAt(k / fps);
  if (parts.length && parts[parts.length - 1].sub === s) parts[parts.length - 1].k1 = k + 1;
  else parts.push({ k0: k, k1: k + 1, sub: s });
}

async function encode(file, { k0, k1, sub }) {
  const vf = sub > 1 ? `tmix=frames=${sub},select='eq(mod(n\\,${sub})\\,${sub - 1})',setpts=N/(${fps}*TB)` : 'null';
  await run(
    [
      '-y', '-v', 'error',
      '-f', 'image2pipe', '-vcodec', 'mjpeg', '-framerate', String(fps * sub), '-i', '-',
      '-vf', vf,
      '-c:v', 'libx264', '-preset', 'slow', '-crf', '16', '-pix_fmt', 'yuv420p',
      '-r', String(fps), '-movflags', '+faststart', file,
    ],
    async p => {
      for (let k = k0; k < k1; k++) {
        for (let j = 0; j < sub; j++) {
          // Subframes spread over half the frame interval (a 180 degree shutter).
          const off = sub > 1 ? ((j - (sub - 1) / 2) / sub) * (0.5 / fps) * 2 : 0;
          await seek(Math.max(0, k / fps + off));
          const buf = await page.screenshot({ type: 'jpeg', quality: 95 });
          if (!p.stdin.write(buf)) await new Promise(r => p.stdin.once('drain', r));
        }
        if (k % fps === 0) process.stdout.write(`\r${(k / fps).toFixed(0)}s / ${dur.toFixed(1)}s`);
      }
      p.stdin.end();
    }
  );
}

const t0 = Date.now();
if (parts.length === 1) await encode(out, parts[0]);
else {
  const files = [];
  for (let i = 0; i < parts.length; i++) {
    const f = `${out}.part${i}.mp4`;
    await encode(f, parts[i]);
    files.push(f);
  }
  const list = `${out}.parts.txt`;
  fs.writeFileSync(list, files.map(f => `file '${path.resolve(f).replace(/\\/g, '/')}'`).join('\n'));
  await run(['-y', '-v', 'error', '-f', 'concat', '-safe', '0', '-i', list, '-c', 'copy', '-movflags', '+faststart', out]);
  for (const f of [...files, list]) fs.unlinkSync(f);
}
console.log(`\nwrote ${out} (${k1 - k0} frames in ${parts.length} part(s), ${((Date.now() - t0) / 1000).toFixed(0)}s)`);
await browser.close();
