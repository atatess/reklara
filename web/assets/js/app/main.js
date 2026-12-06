// The app shell: the rail, the phone tab bar, and which page a URL shows.
import { html, render, useEffect, useErrorBoundary, useState } from '../vendor-preact-htm.js';
import { FOOTER, HISTORY } from './copy.js';
import { cx, store } from './lib.js';
import { CheckPage, StateBlock } from './check.js';
import { ComparePage, HistoryPage, NewPage, RulesPage, SharedPage } from './pages.js';
import { Icon, Link, Toasts, useRoute } from './ui.js';

const NAV = [
  { to: '/kontrol', icon: 'plus', label: 'Yeni kontrol', short: 'Kontrol' },
  { to: '/gecmis', icon: 'history', label: 'Geçmiş', short: 'Geçmiş' },
  { to: '/kurallar', icon: 'rules', label: 'Kurallar', short: 'Kurallar' },
  { to: '/karsilastir', icon: 'compare', label: 'Karşılaştırma', short: 'Jüri', tag: 'jüri' },
];

function useRecent() {
  const [rows, setRows] = useState([]);
  useEffect(() => {
    let alive = true;
    const load = () => store.all().then((list) => alive && setRows(list.slice(0, 6)));
    load();
    const off = store.subscribe(load);
    return () => { alive = false; off(); };
  }, []);
  return rows;
}

function Rail({ path }) {
  const recent = useRecent();
  const active = (to) => (to === '/kontrol' ? path === '/kontrol' : path.startsWith(to));
  return html`<aside class="rail">
    <a class="logo rail__logo" href="/" aria-label="Reklara ana sayfa">Reklara</a>
    <${Link} to="/kontrol" transition="fresh" class="btn rail__new"><${Icon} name="plus" />${HISTORY.new}<//>
    <nav class="rail__nav" aria-label="Uygulama">
      ${NAV.slice(1).map((n) => html`<${Link} key=${n.to} to=${n.to} class=${cx('rail__link', active(n.to) && 'is-on')} aria-current=${active(n.to) ? 'page' : null}>
        <${Icon} name=${n.icon} /><span>${n.label}</span>${n.tag ? html`<span class="tag">${n.tag}</span>` : null}
      <//>`)}
    </nav>
    ${recent.length ? html`<div class="rail__recent">
      <p class="rail__label">Son kontroller</p>
      <ul>
        ${recent.map((c) => html`<li key=${c.id}>
          <${Link} to=${`/kontrol/${c.id}`} class=${cx('rail__item', path === `/kontrol/${c.id}` && 'is-on')}>
            <span class="rail__thumb">${c.thumb ? html`<img src=${c.thumb} alt="" />` : null}</span>
            <span class="rail__text">${c.caption || 'Yalnızca görsel'}</span>
            <span class=${cx('rail__dot', c.result ? `rail__dot--${c.band}` : 'rail__dot--wait')} aria-hidden="true"></span>
          <//>
        </li>`)}
      </ul>
    </div>` : null}
    <div class="rail__foot">
      <a href="/gizlilik">Gizlilik</a><a href="/">Ana sayfa</a>
      <p>${FOOTER}</p>
    </div>
  </aside>`;
}

function TabBar({ path }) {
  const active = (to) => (to === '/kontrol' ? path === '/kontrol' : path.startsWith(to));
  return html`<nav class="tabbar" aria-label="Uygulama">
    ${NAV.map((n) => html`<${Link} key=${n.to} to=${n.to} class=${cx('tabbar__item', active(n.to) && 'is-on')} aria-current=${active(n.to) ? 'page' : null}>
      <${Icon} name=${n.icon} size=${22} /><span>${n.short}</span>
    <//>`)}
  </nav>`;
}

function App() {
  const { path, query } = useRoute();
  const [crash] = useErrorBoundary();
  let page, mode = 'page';
  const check = /^\/kontrol\/([^/]+)$/.exec(path);
  const shared = /^\/r\/([^/]+)$/.exec(path);
  if (crash) page = html`<${StateBlock} code="server" />`;
  else if (path === '/kontrol') page = html`<${NewPage} query=${query} />`;
  else if (check) { mode = 'check'; page = html`<${CheckPage} key=${check[1] + query.toString()} id=${decodeURIComponent(check[1])} query=${query} />`; }
  else if (path === '/gecmis') page = html`<${HistoryPage} query=${query} />`;
  else if (path === '/kurallar') page = html`<${RulesPage} />`;
  else if (path === '/karsilastir') page = html`<${ComparePage} />`;
  else if (shared) { mode = 'shared'; page = html`<${SharedPage} token=${decodeURIComponent(shared[1])} />`; }
  else page = html`<${StateBlock} code="notfound" />`;

  if (mode === 'shared') {
    return html`<div class="solo">
      <header class="solo__bar"><a class="logo" href="/">Reklara</a><${Link} to="/kontrol" class="btn btn--sm btn--paper">${HISTORY.new}<//></header>
      <main id="icerik" class="solo__main" tabindex="-1">${page}</main>
      <${Toasts} />
    </div>`;
  }
  return html`<div class=${cx('shell', `shell--${mode}`)}>
    <${Rail} path=${path} />
    <header class="topbar">
      <a class="logo" href="/" aria-label="Reklara ana sayfa">Reklara</a>
      <${Link} to="/kontrol" transition="fresh" class="btn btn--sm"><${Icon} name="plus" />${HISTORY.new}<//>
    </header>
    <main id="icerik" class="stage" tabindex="-1">${page}</main>
    <${TabBar} path=${path} />
    <${Toasts} />
  </div>`;
}

const root = document.getElementById('app');
root.textContent = '';
render(html`<${App} />`, root);
document.documentElement.classList.add('app-ready');
