// Storage, the API client, and the logic that turns a check result into marks on the caption.
import { DECISION_BAND, RULE_NAME, plain } from './copy.js';

/* ---------- small helpers ---------- */
export const cx = (...parts) => parts.filter(Boolean).join(' ');
// A check id is 8 base36 time characters and 5 random ones. A random number whose base36 form ends
// early (0.5 gives "0.i") would make the id short, so both parts are padded to their full length.
const rand5 = () => Math.random().toString(36).slice(2, 7).padEnd(5, '0');
export const uid = () => Date.now().toString(36).padStart(8, '0') + rand5();
export const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
export const params = () => new URLSearchParams(location.search);

export async function copyText(text) {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    const area = Object.assign(document.createElement('textarea'), { value: text });
    area.setAttribute('readonly', '');
    area.style.cssText = 'position:fixed;opacity:0;top:0;left:0';
    document.body.append(area);
    area.select();
    let ok = false;
    try { ok = document.execCommand('copy'); } catch { ok = false; }
    area.remove();
    return ok;
  }
}

const urls = new WeakMap();
/** A URL for an image of a check: recorded examples carry a path, uploads carry a Blob. */
export function imageUrl(image) {
  if (!image) return '';
  if (image.url) return image.url;
  if (!image.blob) return '';
  if (!urls.has(image.blob)) urls.set(image.blob, URL.createObjectURL(image.blob));
  return urls.get(image.blob);
}

function loadImage(blob) {
  return new Promise((resolve, reject) => {
    const img = new Image();
    const url = URL.createObjectURL(blob);
    img.onload = () => { URL.revokeObjectURL(url); resolve(img); };
    img.onerror = () => { URL.revokeObjectURL(url); reject(new Error('invalid_image')); };
    img.src = url;
  });
}

async function resized(blob, max, quality) {
  const img = await loadImage(blob);
  const scale = Math.min(1, max / Math.max(img.naturalWidth, img.naturalHeight));
  const canvas = document.createElement('canvas');
  canvas.width = Math.max(1, Math.round(img.naturalWidth * scale));
  canvas.height = Math.max(1, Math.round(img.naturalHeight * scale));
  const ctx = canvas.getContext('2d');
  ctx.fillStyle = '#fff';
  ctx.fillRect(0, 0, canvas.width, canvas.height);
  ctx.drawImage(img, 0, 0, canvas.width, canvas.height);
  return canvas.toDataURL('image/jpeg', quality);
}
/** A small JPEG data URL for the history list. Rejects when the browser cannot decode the file. */
export const makeThumb = (blob) => resized(blob, 360, 0.8);
/** The image as the server gets it: at most 1600 px on the long side, so a phone photo stays small. */
export const toUpload = (blob) => resized(blob, 1600, 0.9);

/* ---------- storage: checks live in this browser only ---------- */
const DB = 'reklara', STORE = 'checks';
let dbPromise = null;
const memory = new Map();
const listeners = new Set();
export const storage = { persistent: true };

// "?bellek" keeps everything in memory for one page load. Headless screenshot runs need it:
// IndexedDB does not answer while the browser fast-forwards time.
const MEMORY_ONLY = new URLSearchParams(location.search).has('bellek');

function open() {
  if (!dbPromise) {
    dbPromise = MEMORY_ONLY ? Promise.resolve(null) : new Promise((resolve) => {
      try {
        const req = indexedDB.open(DB, 1);
        req.onupgradeneeded = () => req.result.createObjectStore(STORE, { keyPath: 'id' });
        req.onsuccess = () => resolve(req.result);
        req.onerror = () => { storage.persistent = false; resolve(null); };
        req.onblocked = () => { storage.persistent = false; resolve(null); };
      } catch {
        storage.persistent = false;
        resolve(null);
      }
    });
  }
  return dbPromise;
}

function tx(mode, run) {
  return open().then((db) => {
    if (!db) {
      const out = run(null);
      return out && typeof out === 'object' && 'result' in out ? out.result : undefined;
    }
    return new Promise((resolve, reject) => {
      const t = db.transaction(STORE, mode);
      const out = run(t.objectStore(STORE));
      t.oncomplete = () => resolve(out && 'result' in out ? out.result : undefined);
      t.onerror = t.onabort = () => reject(t.error);
    });
  });
}

const changed = () => listeners.forEach((fn) => fn());
// A read hands back a copy, as a read from IndexedDB does. A check marks its own round in flight on
// the record it holds: if a read gave that very object back, the check would find its own round
// saved and send its first request as a resume, which the server answers with 409 `round_unknown`.
const copy = (row) => structuredClone(row);

export const store = {
  subscribe(fn) { listeners.add(fn); return () => listeners.delete(fn); },
  async all() {
    let rows = [];
    try { rows = (await tx('readonly', (s) => (s ? s.getAll() : { result: [] }))) || []; }
    catch { storage.persistent = false; }
    // A record that could not be written to the database lives in memory: show both, newest copy wins.
    const byId = new Map(rows.map((r) => [r.id, r]));
    for (const [id, row] of memory) if (!byId.has(id) || row.updated >= byId.get(id).updated) byId.set(id, copy(row));
    return [...byId.values()].sort((a, b) => b.updated - a.updated);
  },
  async get(id) {
    if (memory.has(id)) return copy(memory.get(id));
    try { return (await tx('readonly', (s) => (s ? s.get(id) : { result: undefined }))) || null; }
    catch { return null; }
  },
  async put(check) {
    // Transient fields (a running timer, a progress pointer) are not stored.
    const { live, ...row } = check;
    try {
      await tx('readwrite', (s) => { if (s) { s.put(row); memory.delete(row.id); } else memory.set(row.id, row); });
    } catch {
      storage.persistent = false;
      memory.set(row.id, row);
    }
    changed();
  },
  /** Resolves to false when the browser refused: the record is still there. */
  async remove(id) {
    let ok = true;
    memory.delete(id);
    try { await tx('readwrite', (s) => { if (s) s.delete(id); }); } catch { ok = false; }
    changed();
    return ok;
  },
  async clear() {
    let ok = true;
    memory.clear();
    try { await tx('readwrite', (s) => { if (s) s.clear(); }); } catch { ok = false; }
    changed();
    return ok;
  },
};

/* ---------- the API ---------- */
export class ApiError extends Error {
  constructor(code, extra = {}) { super(code); this.code = code; Object.assign(this, extra); }
}

async function request(path, { method = 'GET', body, timeout = 75000 } = {}) {
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), timeout);
  let res;
  try {
    res = await fetch(path, {
      method, signal: ctrl.signal,
      headers: body ? { 'Content-Type': 'application/json' } : undefined,
      body: body ? JSON.stringify(body) : undefined,
    });
  } catch (err) {
    if (err.name === 'AbortError') throw new ApiError('timeout');
    throw new ApiError(navigator.onLine === false ? 'offline' : 'server');
  } finally {
    clearTimeout(timer);
  }
  if (res.ok) return res.json();
  let detail = '';
  try { detail = (await res.json()).detail || ''; } catch { /* an HTML error page */ }
  if (res.status === 429) {
    const header = res.headers.get('Retry-After')?.trim() || '';
    const seconds = /^\d+$/.test(header) ? Number(header) : Math.ceil((Date.parse(header) - Date.now()) / 1000);
    throw new ApiError(detail === 'daily_limit' ? 'daily_limit' : 'rate_limited', {
      retryAfter: Number.isFinite(seconds) ? Math.max(0, seconds) : 0,
    });
  }
  if (res.status === 413) throw new ApiError('too_large_total');
  if (res.status === 409 && ['round_unknown', 'round_failed'].includes(detail)) throw new ApiError(detail);
  if (res.status === 404) throw new ApiError(path.startsWith('/api/results/') ? 'gone' : 'server');
  if (res.status === 400 && ['too_many_images', 'invalid_image', 'too_long'].includes(detail)) throw new ApiError(detail);
  throw new ApiError(res.status >= 500 ? 'server' : 'bad_request');
}

export const api = {
  chat: (payload) => request('/api/chat', { method: 'POST', body: payload }),
  result: (token) => request(`/api/results/${encodeURIComponent(token)}`, { timeout: 20000 }),
  feedback: (payload) => request('/api/feedback', { method: 'POST', body: payload, timeout: 15000 }),
};

let dataCache = {};
/** The JSON files of scripts/web_build_data.py: 'examples', 'rules', 'compare'. */
export function data(name) {
  if (!dataCache[name]) {
    dataCache[name] = fetch(`/assets/data/${name}.json`).then((r) => {
      if (!r.ok) throw new ApiError('server');
      return r.json();
    }).catch((err) => { delete dataCache[name]; throw err; });
  }
  return dataCache[name];
}
export async function example(id) {
  const { examples } = await data('examples');
  return examples.find((e) => e.id === id) || null;
}

/* ---------- reading a result ---------- */
export const bandOf = (decision) => DECISION_BAND[decision] || 'ask';
export const ruleName = (rule) => RULE_NAME[rule.rule] || rule.title || rule.rule;

export function countBands(result) {
  const c = { fix: 0, ask: 0, ok: 0 };
  for (const r of result?.rules || []) c[bandOf(r.decision)] += 1;
  return c;
}
export function overallBand(result) {
  const c = countBands(result);
  if (c.fix) return 'fix';
  if (c.ask) return 'ask';
  // No rule was evaluated: "Bulgu yok" would be a claim the check did not make.
  return c.ok ? 'ok' : 'ask';
}
/** The rule whose corrected caption the page shows: the first fix that carries one. */
export function fixOf(result) {
  return (result?.rules || []).find((r) => r.decision === 'fix' && r.fix?.caption) || null;
}
export function meetingOf(decision) {
  if (decision.meeting) return decision.meeting;
  const m = /^rk(\d+)-/.exec(decision.case_id || '');
  return m ? Number(m[1]) : null;
}

// The discount checks come back as sentences to the seller in the formal "siz". Failed ones are
// restated here as what the caption lacks.
const CHECK_FAIL = {
  price_before_stated: 'İndirimden önceki fiyat açıklamada yazmıyor.',
  dates_stated: 'Kampanyanın başlangıç ve bitiş tarihleri yazmıyor.',
  dates_order: 'Bitiş tarihi başlangıç tarihinden önce görünüyor.',
  stock_quantity_stated: 'Stok sınırlı deniyor ama kaç adet olduğu yazmıyor.',
  reference_price: 'İndirimden önceki fiyat, son 10 günün en düşük fiyatından yüksek.',
  percent_not_overstated: 'Açıklamadaki indirim oranı, verdiğin fiyatlardan çıkan orandan yüksek.',
  up_to_supported: '“…’e varan” indirimde en yüksek oranın hangi ürünlerde geçerli olduğu belli değil.',
  exclusions_disclosed: 'İndirime girmeyen ürünler açıklamada belirtilmemiş.',
};
const CHECK_PASS = {
  price_before_stated: 'İndirimden önceki fiyat açıklamada yazıyor.',
  dates_stated: 'Kampanyanın başlangıç ve bitiş tarihleri açıklamada yazıyor.',
  stock_quantity_stated: 'Sınırlı stok miktarı açıklamada yazıyor.',
  reference_price: 'İndirimden önceki fiyat, son 10 günün en düşük fiyatını aşmıyor.',
  percent_not_overstated: 'Açıklamadaki indirim oranı, verdiğin fiyatlarla uyumlu.',
  exclusions_disclosed: 'İndirime girmeyen ürünler açıklamada belirtilmiş.',
};
export const checkText = (c) => (c.ok === false ? CHECK_FAIL[c.id] : CHECK_PASS[c.id]) || c.message;

/** One sentence on why a rule got its band. */
export function ruleReason(rule) {
  if (rule.discount) {
    const failed = rule.discount.checks.filter((c) => c.ok === false).map(checkText);
    if (failed.length) return failed.join(' ');
    if (rule.decision === 'publish') return 'İndirim bilgileri açıklamada yazıyor ve verdiğin bilgilerle uyuşuyor.';
  }
  return plain(rule.explanation || rule.reason || rule.review_reason || '');
}
/** What Reklara asks about a rule, if it asks anything: a sentence that ends with a question mark. */
export function ruleQuestion(rule) {
  // `??`: an empty question is a decision ("ask nothing"), so it must not fall back to the explanation.
  const text = plain(rule.question ?? rule.review_reason ?? '').trim();
  return text.endsWith('?') ? text : '';
}

// "… var mı?" asks yes or no. "Ne zaman …?", "Kaç …?" and requests such as "paylaşır mısın?" want an answer typed.
const ASKS_WHAT = /(^|[^\p{L}])(ne|neden|niye|nasıl|kaç|kaça|hangisi|hangileri|hangi|nedir|nerede|nereden|nereye|kimler|kim|kimin)(?![\p{L}])/iu;
const REQUEST = /[\p{L}][ıiuüae]r\s+m[ıiuü]s[ıiuü]n([ıiuü]z)?(?![\p{L}])/iu;
// The particle takes a copula: "mi", "misin", "miyim", "miyiz", "midir", and the past "miydi", "muydun", "muyduk".
const YES_NO = /\sm[ıiuü](s[ıiuü]n([ıiuü]z)?|y[ıiuü]m|y[ıiuü]z|d[ıiuü]r|yd[ıiuü]([nmk]([ıiuü]z)?)?)?(?![\p{L}])/iu;
// "yoksa", or a second question particle, weighs two options: no single Evet or Hayır answers it.
const ALTERNATIVE = /(^|[^\p{L}])yoksa(?![\p{L}])/iu;
// The same whole particle YES_NO accepts, so "müşteriye" or "mümkün" never counts as one.
const PARTICLES = new RegExp(YES_NO.source, 'giu');

/** Whether a question from the reviewer can be answered with Evet or Hayır. Only its last sentence counts. */
export function isYesNo(text) {
  const last = (text || '').trim().replace(/\?+$/, '').split(/[.!?]\s+/).pop().toLocaleLowerCase('tr');
  const alternative = ALTERNATIVE.test(last) || (last.match(PARTICLES) || []).length > 1;
  return YES_NO.test(last) && !alternative && !ASKS_WHAT.test(last) && !REQUEST.test(last);
}

/** An example answer for an open question, from what it asks for. */
export function answerHint(text) {
  const t = (text || '').toLocaleLowerCase('tr');
  if (/fiyat|tutar|kaça|ücret/.test(t)) return 'Örneğin 400 TL';
  if (/tarih|ne zaman/.test(t)) return 'Örneğin 5–12 Aralık';
  return '';
}

/* ---------- marks ---------- */
const tokens = (text) => text.match(/\s+|[^\s]+/g) || [];

/** Word diff of two captions: [{op: 'eq' | 'del' | 'add', text}]. */
export function diffWords(before, after) {
  const a = tokens(before), b = tokens(after);
  const n = a.length, m = b.length;
  const lcs = Array.from({ length: n + 1 }, () => new Uint16Array(m + 1));
  for (let i = n - 1; i >= 0; i--) {
    for (let j = m - 1; j >= 0; j--) {
      lcs[i][j] = a[i] === b[j] ? lcs[i + 1][j + 1] + 1 : Math.max(lcs[i + 1][j], lcs[i][j + 1]);
    }
  }
  const out = [];
  const push = (op, text) => {
    const last = out[out.length - 1];
    if (last && last.op === op) last.text += text; else out.push({ op, text });
  };
  let i = 0, j = 0;
  while (i < n && j < m) {
    if (a[i] === b[j]) { push('eq', a[i]); i++; j++; }
    else if (lcs[i + 1][j] >= lcs[i][j + 1]) { push('del', a[i]); i++; }
    else { push('add', b[j]); j++; }
  }
  while (i < n) push('del', a[i++]);
  while (j < m) push('add', b[j++]);
  // Whitespace between two changes of the same kind belongs to the change.
  for (let k = 1; k < out.length - 1; k++) {
    if (out[k].op === 'eq' && /^\s+$/.test(out[k].text) && out[k - 1].op === out[k + 1].op && out[k - 1].op !== 'eq') {
      out[k - 1].text += out[k].text + out[k + 1].text;
      out.splice(k, 2);
      k--;
    }
  }
  return out;
}

const PATTERNS = {
  indirim_fiyat: [/%\s?\d+(?:['’]?[aeıiuü]\s+varan)?(?:\s+(?:ek\s+)?indirim\w*)?/iu, /\d+\s?%\s*(?:indirim\w*)?/iu, /yarı\s+fiyat\w*/iu, /indirim\w*/iu],
  ortulu_reklam: [/#(?:iş\s?birliği|isbirligi|ad|sponsored|sponsor|collab|partner|gifted|hediye)\w*/iu, /@[\w.]*\w(?:['’]\p{L}+)?/u],
  sunum: [/stok\w*\s+sınırlı\w*/iu, /sınırlı\s+(?:sayıda|stok\w*|adet)/iu, /tükenene\s+kadar/iu, /tükenmeden/iu, /\S+\s+hariç/iu],
  ispat: [/en\s+(?:iyi|uzun|hızlı|ucuz|kaliteli|sağlam|doğal)\w*/iu, /%\s?100\s*\w*/u, /1\s+numara/iu, /klinik\w*\s+\w+/iu, /garanti\w*/iu],
};

function quoted(text) {
  const out = [];
  for (const m of (text || '').matchAll(/["“”'‘’«]([^"“”'‘’«»]{3,60})["“”'‘’»]/g)) out.push(m[1].trim());
  return out;
}

function locate(caption, rule) {
  const lower = caption.toLocaleLowerCase('tr-TR');
  for (const phrase of quoted(`${rule.explanation || ''} ${rule.reason || ''}`)) {
    const at = lower.indexOf(phrase.toLocaleLowerCase('tr-TR'));
    if (at >= 0) return [at, at + phrase.length];
  }
  for (const re of PATTERNS[rule.rule] || []) {
    const m = re.exec(caption);
    if (m && m[0].trim()) return [m.index, m.index + m[0].trimEnd().length];
  }
  return null;
}

/**
 * Where the result touches the caption.
 * Returns { parts: [{text, band?, n?}], notes: [{n, band, rule, name, text, articles, placed}] }.
 * A note without a place in the text (`placed: false`) is still listed under the caption.
 */
export function markCaption(caption, result) {
  const notes = [], ranges = [];
  let n = 0;
  for (const rule of result?.rules || []) {
    const band = bandOf(rule.decision);
    if (band === 'ok') continue;
    n += 1;
    let range = null;
    if (band === 'fix' && rule.fix?.caption) {
      // A word the fix removed is the clearest place to point at.
      let at = 0;
      for (const d of diffWords(caption, rule.fix.caption)) {
        if (d.op === 'del' && d.text.trim()) { range = [at + (d.text.length - d.text.trimStart().length), at + d.text.trimEnd().length]; break; }
        if (d.op !== 'add') at += d.text.length;
      }
    }
    range = range || locate(caption, rule);
    if (range && ranges.some((r) => range[0] < r.end && r.start < range[1])) range = null;
    if (range) ranges.push({ start: range[0], end: range[1], band, n });
    notes.push({
      n, band, rule: rule.rule, name: ruleName(rule), text: ruleReason(rule),
      question: band === 'ask' ? ruleQuestion(rule) : '',
      articles: ruleArticles(rule),
      placed: Boolean(range),
    });
  }
  ranges.sort((a, b) => a.start - b.start);
  const parts = [];
  let at = 0;
  for (const r of ranges) {
    if (r.start > at) parts.push({ text: caption.slice(at, r.start) });
    parts.push({ text: caption.slice(r.start, r.end), band: r.band, n: r.n });
    at = r.end;
  }
  if (at < caption.length) parts.push({ text: caption.slice(at) });
  return { parts, notes };
}

/** "Madde 14/1" -> "14", "23/A-2-a" -> "23/A": the key of the article in rules.json. */
export function articleKey(ref) {
  const m = /(\d+(?:\/[A-Z])?)/.exec(String(ref).replace(/^Madde\s+/i, ''));
  return m ? m[1] : '';
}
export const articleLabel = (ref) => (/^Madde/i.test(ref) ? ref : `Madde ${ref}`);
export const ruleArticles = (rule) => rule.articles?.length ? rule.articles : (rule.card_articles || []);

/** A brand handle in the caption, if the post looks like it could be a collaboration. */
export function sponsorCue(caption) {
  const handle = /@[\w.]{2,}/u.exec(caption);
  const word = /iş\s?birliği|isbirligi|sponsor|#ad\b|collab|hediye\s+olarak|marka\w*\s+gönder/iu.test(caption);
  if (!handle && !word) return null;
  return { brand: handle ? handle[0].replace(/[.'’]+$/, '') : '' };
}
