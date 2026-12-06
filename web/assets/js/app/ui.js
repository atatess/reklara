// Small shared pieces: icons, band chips, toast, dialog, and the router.
import { html, useEffect, useRef, useState } from '../vendor-preact-htm.js';
import { A11Y, BAND } from './copy.js';
import { cx } from './lib.js';

/* ---------- icons: 20 px grid, 1.7 stroke, round ---------- */
const PATHS = {
  plus: 'M10 4v12M4 10h12',
  history: 'M3.5 10a6.5 6.5 0 1 0 2-4.7M3.5 4v3.2h3.2M10 6.5V10l2.4 1.6',
  rules: 'M5 3.5h8.5a1.5 1.5 0 0 1 1.5 1.5v11.5H6.5A1.5 1.5 0 0 1 5 15V3.5ZM5 15a1.5 1.5 0 0 1 1.5-1.5H15M8 7h4M8 10h3',
  compare: 'M10 3.5v13M4 6.5h12M6.5 16.5h7M4 6.5 2.2 11a2 2 0 0 0 3.6 0L4 6.5ZM16 6.5 14.2 11a2 2 0 0 0 3.6 0L16 6.5Z',
  send: 'M10 16V4.5M5.2 9.2 10 4.4l4.8 4.8',
  image: 'M3.5 5.5a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2h-9a2 2 0 0 1-2-2v-9ZM3.8 13.4l3.5-3.5 3 3 2.2-2.2 3.7 3.7M12.6 7.4h.01',
  x: 'M5 5l10 10M15 5 5 15',
  copy: 'M7.5 7.5v-2a2 2 0 0 1 2-2h5a2 2 0 0 1 2 2v5a2 2 0 0 1-2 2h-2M5.5 7.5h5a2 2 0 0 1 2 2v5a2 2 0 0 1-2 2h-5a2 2 0 0 1-2-2v-5a2 2 0 0 1 2-2Z',
  check: 'M4.5 10.6 8.2 14.2 15.6 6.4',
  link: 'M8.4 11.6a3.2 3.2 0 0 0 4.5 0l2.6-2.6A3.2 3.2 0 0 0 11 4.5l-.9.9M11.6 8.4a3.2 3.2 0 0 0-4.5 0L4.5 11A3.2 3.2 0 0 0 9 15.5l.9-.9',
  more: 'M5 10h.01M10 10h.01M15 10h.01',
  chevron: 'M7.5 4.5 13 10l-5.5 5.5',
  down: 'M4.5 7.5 10 13l5.5-5.5',
  arrow: 'M4 10h12M11.5 5.5 16 10l-4.5 4.5',
  back: 'M16 10H4M8.5 5.5 4 10l4.5 4.5',
  trash: 'M4.5 6h11M8 6V4.2h4V6M6 6l.6 9.3a1.5 1.5 0 0 0 1.5 1.4h3.8a1.5 1.5 0 0 0 1.5-1.4L14 6M8.6 9v4.6M11.4 9v4.6',
  refresh: 'M16 10a6 6 0 1 1-1.8-4.3M16.3 3.6v3.2h-3.2',
  file: 'M6 3.5h5.5L15 7v8a1.5 1.5 0 0 1-1.5 1.5h-7A1.5 1.5 0 0 1 5 15V5a1.5 1.5 0 0 1 1-1.5ZM11.3 3.7V7H15M7.8 10.5h4.4M7.8 13h3',
  chat: 'M4 5.5A1.5 1.5 0 0 1 5.5 4h9A1.5 1.5 0 0 1 16 5.5v6a1.5 1.5 0 0 1-1.5 1.5H9l-3.5 3v-3A1.5 1.5 0 0 1 4 11.5v-6Z',
  flag: 'M5 17V4M5 4.5h8.6l-1.6 3 1.6 3H5',
  menu: 'M3.5 6h13M3.5 10h13M3.5 14h13',
  instagram: 'M6.5 3.5h7a3 3 0 0 1 3 3v7a3 3 0 0 1-3 3h-7a3 3 0 0 1-3-3v-7a3 3 0 0 1 3-3ZM10 7.2a2.8 2.8 0 1 0 0 5.6 2.8 2.8 0 0 0 0-5.6ZM14 5.9h.01',
  home: 'M3.5 9.2 10 3.8l6.5 5.4M5.3 8v7.7h9.4V8',
  wifi: 'M3 8.2a10 10 0 0 1 14 0M5.6 11a6.3 6.3 0 0 1 8.8 0M8.2 13.7a2.6 2.6 0 0 1 3.6 0M10 16.3h.01',
  clock: 'M10 3.5a6.5 6.5 0 1 0 0 13 6.5 6.5 0 0 0 0-13ZM10 6.4V10l2.5 1.6',
  shield: 'M10 3.2 15.5 5v4.6c0 3.3-2.2 5.9-5.5 7.2-3.3-1.3-5.5-3.9-5.5-7.2V5L10 3.2Z',
};

export function Icon({ name, size = 20, class: cls }) {
  return html`<svg class=${cx('icon', cls)} width=${size} height=${size} viewBox="0 0 20 20" fill="none" stroke="currentColor"
    stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d=${PATHS[name] || ''} /></svg>`;
}

/* ---------- the three bands ---------- */
const BAND_GLYPH = {
  fix: () => html`<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M1.5 9.5q2.2-4.4 4.3 0t4.3 0 4.4 0" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round"/></svg>`,
  ask: () => html`<svg viewBox="0 0 16 16" aria-hidden="true"><rect x="1.5" y="5" width="13" height="6.4" rx="1.6" fill="currentColor" opacity=".9"/></svg>`,
  ok: () => html`<svg viewBox="0 0 16 16" aria-hidden="true"><circle cx="8" cy="8" r="4.2" fill="none" stroke="currentColor" stroke-width="1.6"/></svg>`,
};

export function Band({ band, large, count }) {
  if (!band) return null;
  return html`<span class=${cx('band', `band--${band}`, large && 'band--lg')} title=${BAND[band].tip}>
    ${BAND_GLYPH[band]()}<span>${BAND[band].name}</span>${count > 1 ? html`<span class="band__n num">${count}</span>` : null}
  </span>`;
}

/** The band as a mark on paper: a red pen ring, a highlighter swipe, or nothing at all. */
export function Stamp({ band }) {
  if (!band) return null;
  return html`<span class=${cx('stamp', `stamp--${band}`)}>
    ${band === 'fix' ? html`<svg class="stamp__ring" viewBox="0 0 200 76" preserveAspectRatio="none" aria-hidden="true">
      <path pathLength="1" d="M22 40C14 20 62 6 108 7c50 1 82 14 80 33-2 20-46 31-96 30C46 69 10 60 15 38c3-13 30-24 62-27" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round"/></svg>` : null}
    <span class="stamp__word">${BAND[band].name}</span>
  </span>`;
}

/* ---------- toast ---------- */
let pushToast = () => {};
export const toast = (text) => pushToast(text);

export function Toasts() {
  const [items, setItems] = useState([]);
  useEffect(() => {
    pushToast = (text) => {
      const id = Math.random();
      setItems((list) => [...list.slice(-2), { id, text }]);
      setTimeout(() => setItems((list) => list.filter((t) => t.id !== id)), 2600);
    };
    return () => { pushToast = () => {}; };
  }, []);
  return html`<div class="toasts" role="status" aria-live="polite">
    ${items.map((t) => html`<div class="toast" key=${t.id}><${Icon} name="check" size=${16} />${t.text}</div>`)}
  </div>`;
}

/* ---------- dialog ---------- */
export function Dialog({ title, body, confirm, cancel, danger, onConfirm, onClose }) {
  const ref = useRef(null);
  const name = useRef(`d-${Math.random().toString(36).slice(2, 8)}`).current;
  useEffect(() => {
    const el = ref.current;
    if (el && !el.open) el.showModal();
    return () => { if (el?.open) el.close(); };
  }, []);
  return html`<dialog class="dialog" ref=${ref} aria-labelledby=${`${name}-t`} aria-describedby=${`${name}-b`}
    onClose=${onClose} onClick=${(e) => { if (e.target === ref.current) onClose(); }}>
    <div class="dialog__box">
      <h2 class="dialog__title" id=${`${name}-t`}>${title}</h2>
      <p class="dialog__body" id=${`${name}-b`}>${body}</p>
      <div class="dialog__actions">
        <button class="btn btn--ghost" type="button" onClick=${onClose}>${cancel}</button>
        <button class=${cx('btn', danger && 'btn--danger')} type="button" onClick=${onConfirm}>${confirm}</button>
      </div>
    </div>
  </dialog>`;
}

/* ---------- a menu behind "more" ---------- */
export function Menu({ items, label = A11Y.more }) {
  const [open, setOpen] = useState(false);
  const ref = useRef(null);
  const button = useRef(null);
  const entries = () => [...(ref.current?.querySelectorAll('[role="menuitem"]') || [])];
  const close = (refocus) => { setOpen(false); if (refocus) button.current?.focus(); };
  useEffect(() => {
    if (!open) return undefined;
    entries()[0]?.focus();
    const away = (e) => { if (!ref.current?.contains(e.target)) close(false); };
    const keys = (e) => {
      if (e.key === 'Escape') { e.preventDefault(); close(true); return; }
      if (e.key === 'Tab') { close(false); return; }
      const list = entries();
      const at = list.indexOf(document.activeElement);
      const to = { ArrowDown: (at + 1) % list.length, ArrowUp: (at - 1 + list.length) % list.length, Home: 0, End: list.length - 1 }[e.key];
      if (to === undefined) return;
      e.preventDefault();
      list[to]?.focus();
    };
    document.addEventListener('pointerdown', away);
    document.addEventListener('keydown', keys);
    return () => { document.removeEventListener('pointerdown', away); document.removeEventListener('keydown', keys); };
  }, [open]);
  return html`<div class="menu" ref=${ref}>
    <button class="iconbtn" type="button" ref=${button} aria-label=${label} aria-haspopup="menu" aria-expanded=${open} onClick=${() => setOpen(!open)}>
      <${Icon} name="more" />
    </button>
    ${open ? html`<div class="menu__list" role="menu" aria-label=${label}>
      ${items.map((it) => html`<button role="menuitem" type="button" tabindex="-1" class=${cx('menu__item', it.danger && 'is-danger')} key=${it.label}
        onClick=${() => { close(true); it.onClick(); }}><${Icon} name=${it.icon} size=${18} />${it.label}</button>`)}
    </div>` : null}
  </div>`;
}

/* ---------- view transitions ---------- */
// A named change of view: `:root[data-vt]` holds its name while it runs, and app.css gives the
// moving parts their `view-transition-name` and their motion. Without the View Transitions API,
// or for someone who asked for less motion, `update` runs at once and the page simply changes.
const nextTask = () => new Promise((resolve) => setTimeout(resolve, 0));
export function withTransition(kind, update, settled = nextTask) {
  const calm = matchMedia('(prefers-reduced-motion: reduce)').matches;
  if (!document.startViewTransition || calm) { update(); return; }
  const root = document.documentElement;
  root.dataset.vt = kind;
  const done = () => { if (root.dataset.vt === kind) delete root.dataset.vt; };
  const t = document.startViewTransition(async () => { update(); await settled(); });
  t.ready.catch(() => {});
  t.finished.then(done, done);
}

// The screen stays on the old view until the new one is ready to be captured. A page that loads
// its content (a check reads its record first) calls `viewReady()` once it is on screen.
let readyWaiters = [];
export function viewReady() {
  const waiting = readyWaiters;
  readyWaiters = [];
  waiting.forEach((fn) => fn());
}
const decoded = (ms) => Promise.race([
  Promise.all([...document.querySelectorAll('#icerik img')].map((img) => img.decode().catch(() => {}))),
  new Promise((resolve) => setTimeout(resolve, ms)),
]);
export const untilViewReady = (ms = 1200) => new Promise((resolve) => {
  const timer = setTimeout(resolve, ms);
  readyWaiters.push(() => { clearTimeout(timer); resolve(); });
}).then(() => decoded(400));

/* ---------- router: the History API, no hash ---------- */
const routeListeners = new Set();
export function navigate(to, { replace = false, transition = '', settled } = {}) {
  if (to === location.pathname + location.search) return;
  const go = () => {
    history[replace ? 'replaceState' : 'pushState'](null, '', to);
    // The new page starts at its top, for the keyboard too. A page that has a better place for
    // the focus (the open question of a check) takes it from here.
    document.getElementById('icerik')?.focus({ preventScroll: true });
    routeListeners.forEach((fn) => fn());
    window.scrollTo(0, 0);
  };
  if (transition) withTransition(transition, go, settled); else go();
}
export function useRoute() {
  const [, bump] = useState(0);
  useEffect(() => {
    const fn = () => bump((n) => n + 1);
    routeListeners.add(fn);
    window.addEventListener('popstate', fn);
    return () => { routeListeners.delete(fn); window.removeEventListener('popstate', fn); };
  }, []);
  return { path: location.pathname.replace(/\/+$/, '') || '/', query: new URLSearchParams(location.search) };
}
/** A link that stays inside the app. Links to the landing page and the static pages reload. */
export function Link({ to, class: cls, children, transition, ...rest }) {
  const onClick = (e) => {
    if (e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
    e.preventDefault();
    navigate(to, { transition });
  };
  return html`<a href=${to} class=${cls} onClick=${onClick} ...${rest}>${children}</a>`;
}

/** Runs an async loader and reports { value, error, loading }. Reloads when `key` changes. */
export function useAsync(load, key) {
  const [state, setState] = useState({ loading: true, value: null, error: null });
  useEffect(() => {
    let alive = true;
    setState({ loading: true, value: null, error: null });
    load().then(
      (value) => { if (alive) setState({ loading: false, value, error: null }); },
      (error) => { if (alive) setState({ loading: false, value: null, error }); },
    );
    return () => { alive = false; };
  }, [key]);
  return state;
}
