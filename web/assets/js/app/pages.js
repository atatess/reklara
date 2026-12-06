// The other pages of the app: new check, history, rules, the jury comparison and a shared result.
import { html, useEffect, useMemo, useRef, useState } from '../vendor-preact-htm.js';
import {
  A11Y, AI_NOTICE, COMPARE, ERRORS, FILE, FOOTER, HISTORY, IG_HANDLE, NEW, RULES, SHARED, counts, countsSpoken, when,
} from './copy.js';
import { copyText, countBands, cx, data, fixOf, markCaption, store } from './lib.js';
import { createCheck, createDemo, forget, forgetAll, getFlow, loadShared } from './flow.js';
import { FileSheet, MarkedCaption } from './file.js';
import { StateBlock } from './check.js';
import { Band, Dialog, Icon, Link, Menu, navigate, toast, untilViewReady, useAsync } from './ui.js';

const MAX_FILE = 15 * 1024 * 1024;
const MAX_IMAGES = 10;
const MAX_CAPTION = 10000;

/* ---------- new check: one box, like the first screen of a chat ---------- */
export function NewPage({ query }) {
  const [files, setFiles] = useState([]);          // [{blob, url}]
  const [caption, setCaption] = useState('');
  const [picked, setPicked] = useState(null);      // a recorded example
  const [error, setError] = useState(query.get('hata') || '');
  const [dragging, setDragging] = useState(false);
  const [starting, setStarting] = useState(false);
  const [validating, setValidating] = useState(false);
  const uploads = useRef({ generation: 0, jobs: 0, queue: Promise.resolve() });
  const fileInput = useRef(null);
  const area = useRef(null);
  const depth = useRef(0);                         // dragenter and dragleave fire for every child
  const examples = useAsync(() => data('examples').then((d) => d.examples), 'examples');

  useEffect(() => { document.title = 'Yeni kontrol · Reklara'; }, []);
  // With a mouse the seller lands in the box, ready to paste. A phone keeps its keyboard down until asked.
  useEffect(() => { if (matchMedia('(pointer: fine)').matches) area.current?.focus({ preventScroll: true }); }, []);
  useEffect(() => {
    const wanted = query.get('ornek');
    if (wanted && examples.value) { const ex = examples.value.find((e) => e.id === wanted); if (ex) choose(ex); }
  }, [examples.value]);
  const held = useRef(files);
  held.current = files;
  useEffect(() => () => {
    uploads.current.generation++;
    held.current.forEach((f) => URL.revokeObjectURL(f.url));
  }, []);

  // "?taslak=<id>": a check that could not be sent comes back as a draft, with its images.
  const draftId = query.get('taslak') || '';
  useEffect(() => {
    if (!draftId) return undefined;
    let alive = true;
    store.get(draftId).then((old) => {
      if (!alive || !old || old.demo) return;
      setCaption(old.caption || '');
      setFiles((old.images || []).filter((i) => i.blob).map((i) => ({ blob: i.blob, url: URL.createObjectURL(i.blob) })));
    });
    return () => { alive = false; };
  }, [draftId]);

  const grow = () => { const el = area.current; if (el) { el.style.height = 'auto'; el.style.height = `${el.scrollHeight}px`; } };
  useEffect(grow, [caption]);

  function add(list) {
    if (!list.length) return;
    const batch = uploads.current;
    const generation = batch.generation;
    batch.jobs++;
    setValidating(true);
    batch.queue = batch.queue.then(async () => {
      let problem = '';
      for (const blob of list) {
        if (generation !== batch.generation) return;
        if (blob.type.startsWith('video/')) { problem ||= 'video'; continue; }
        if (!blob.type.startsWith('image/') || !blob.size) { problem ||= 'invalid_image'; continue; }
        if (blob.size > MAX_FILE) { problem ||= 'too_large'; continue; }
        if (held.current.length >= MAX_IMAGES) { problem = 'too_many_images'; break; }
        const url = URL.createObjectURL(blob);
        const img = new Image();
        img.src = url;
        try { await img.decode(); }
        catch { URL.revokeObjectURL(url); problem ||= 'invalid_image'; continue; }
        if (generation !== batch.generation) { URL.revokeObjectURL(url); return; }
        held.current = [...held.current, { blob, url }];
        setFiles(held.current);
        setPicked(null);
      }
      if (generation === batch.generation) setError(problem);
    }).catch(() => {
      if (generation === batch.generation) setError('invalid_image');
    }).finally(() => {
      if (!--batch.jobs && area.current) setValidating(false);
    });
  }
  function removeAt(index) {
    const gone = files[index];
    if (!gone) return;
    URL.revokeObjectURL(gone.url);
    held.current = held.current.filter((f) => f !== gone);   // the queue appends here, not to files
    setFiles(held.current);
    setError('');
  }
  function choose(ex) {
    uploads.current.generation++;
    held.current.forEach((f) => URL.revokeObjectURL(f.url));
    held.current = [];
    setFiles(held.current);
    setPicked(ex);
    setCaption(ex.caption);
    setError('');
  }
  function editCaption(value) {
    setCaption(value);
    if (picked && value !== picked.caption) setPicked(null);   // an edited example is the seller's own post
  }

  // Files can be dropped anywhere on the page; the box shows where they go.
  const carriesFiles = (e) => [...(e.dataTransfer?.types || [])].includes('Files');
  const onDragEnter = (e) => { if (!carriesFiles(e)) return; e.preventDefault(); depth.current += 1; setDragging(true); };
  const onDragOver = (e) => { if (carriesFiles(e)) e.preventDefault(); };
  const onDragLeave = (e) => { if (!carriesFiles(e)) return; depth.current = Math.max(0, depth.current - 1); if (!depth.current) setDragging(false); };
  const onDrop = (e) => { if (!carriesFiles(e)) return; e.preventDefault(); depth.current = 0; setDragging(false); add([...e.dataTransfer.files]); };
  const onPaste = (e) => {
    const images = [...(e.clipboardData?.files || [])];
    if (images.length) { e.preventDefault(); add(images); }
  };

  const ready = Boolean(caption.trim() || files.length || picked);
  // Enter sends, as in any chat. Shift+Enter starts a new line; a phone keyboard's Enter always does.
  const onKey = (e) => {
    if (e.key !== 'Enter' || e.shiftKey || e.isComposing || !matchMedia('(pointer: fine)').matches) return;
    e.preventDefault();
    if (ready && !validating) e.currentTarget.form.requestSubmit();
  };

  async function submit(e) {
    e.preventDefault();
    if (starting || !ready || uploads.current.jobs) return;
    setStarting(true);
    try {
      const id = picked ? await createDemo(picked.id) : await createCheck({ caption, files: files.map((f) => f.blob) });
      if (draftId && !picked) { forget(draftId); await store.remove(draftId); }   // the draft replaces the check it came from
      // The box becomes the post in Sohbet and Dosya opens beside it (see "view transitions" in app.css).
      navigate(`/kontrol/${id}`, { transition: 'send', settled: untilViewReady });
    } catch (err) {
      setError(err.code === 'missing' ? 'server' : 'invalid_image');
      setStarting(false);
    }
  }

  const captionLength = [...caption].length;
  const err = error && ERRORS[error];
  const shots = picked ? [{ url: picked.image, example: true }] : files;
  const pick = () => fileInput.current.click();

  return html`<div class="new" onDragEnter=${onDragEnter} onDragOver=${onDragOver} onDragLeave=${onDragLeave} onDrop=${onDrop}>
    <h1 class="new__title">${NEW.title}</h1>

    <form class=${cx('ask', dragging && 'is-drag')} onSubmit=${submit} onPaste=${onPaste}>
      <input ref=${fileInput} class="sr-only" type="file" accept="image/*" multiple tabindex="-1" aria-hidden="true"
        onChange=${(e) => { add([...e.target.files]); e.target.value = ''; }} />

      ${shots.length ? html`<ul class="ask__shots">
        ${shots.map((f, k) => html`<li key=${f.url} class="ask__shot">
          <img src=${f.url} alt=${picked ? picked.alt : `${k + 1}. görsel`} />
          ${f.example ? html`<span class="tag ask__tag">Örnek</span>`
            : html`<button type="button" class="ask__x" aria-label=${A11Y.remove} onClick=${() => removeAt(k)}><${Icon} name="x" size=${13} /></button>`}
        </li>`)}
      </ul>` : null}

      ${err ? html`<div class="inlineerr" role="alert">
        <div><strong>${err.title}.</strong> ${err.body}</div>
        <button type="button" class="textbtn" onClick=${() => { setError(''); if (err.action === 'pick') pick(); }}>${err.action === 'pick' ? err.button : 'Tamam'}</button>
      </div>` : null}

      <label for="aciklama" class="sr-only">${NEW.captionLabel}</label>
      <textarea id="aciklama" class="ask__text" ref=${area} rows="1" maxlength=${MAX_CAPTION} value=${caption}
        placeholder=${shots.length ? NEW.placeholderMore : NEW.placeholder}
        aria-describedby=${captionLength >= 1800 ? 'caption-count' : null}
        onInput=${(e) => editCaption(e.target.value)} onKeyDown=${onKey}></textarea>
      ${captionLength >= 1800 && html`<p id="caption-count" class="ask__count num">
        ${captionLength.toLocaleString('tr-TR')} / 2.200 karakter${captionLength > 2200 ? ' · Instagram açıklama sınırını aştın. Kontrole devam edebilirsin.' : ' · Instagram açıklama sınırı'}
      </p>`}

      <div class="ask__bar">
        <button type="button" class="ask__attach" aria-label=${A11Y.attach} title=${`${A11Y.attach}. ${NEW.limits}`} onClick=${pick}>
          <${Icon} name="plus" />
        </button>
        <span class=${cx('ask__hint', caption.includes('\n') || caption.length > 40 ? 'is-on' : '')} aria-hidden="true">
          <kbd class="kbd">Shift</kbd> + <kbd class="kbd">Enter</kbd> ${NEW.newline}
        </span>
        <button class=${cx('ask__send', picked && 'is-nudge', starting && 'is-busy')} type="submit"
          aria-label=${NEW.submit} title=${NEW.submit} disabled=${!ready || starting || validating}>
          ${starting ? html`<span class="pulse" aria-hidden="true"></span>` : html`<${Icon} name="send" />`}
        </button>
      </div>

      <div class="ask__drop" aria-hidden="true"><${Icon} name="image" size=${24} />${NEW.dropHover}</div>
    </form>

    <div class="new__examples">
      <span class="new__hint">${NEW.examples}</span>
      ${(examples.value || []).map((ex) => html`<button type="button" key=${ex.id} class=${cx('chip', picked?.id === ex.id && 'is-on')}
        aria-pressed=${picked?.id === ex.id} onClick=${() => choose(ex)}>${ex.chip}</button>`)}
    </div>

    <p class="new__notice">${AI_NOTICE} ${FOOTER}</p>
  </div>`;
}

/* ---------- history ---------- */
// A check waits for the seller only while a question is open. One without a result stopped half-way.
const asking = (check) => Boolean(check.pending) && check.status !== 'error';
const unfinished = (check) => !check.result && !asking(check);
function matches(check, filter) {
  if (filter === 'fix') return check.band === 'fix';
  if (filter === 'ok') return check.band === 'ok' && !asking(check);
  if (filter === 'wait') return asking(check) || unfinished(check);
  return true;
}

function HistoryCard({ check, onRemove }) {
  const c = countBands(check.result);
  const copyLink = async () => { if (await copyText(`${location.origin}/r/${check.token}`)) toast(FILE.linkCopied); };
  const menu = [
    check.token && { icon: 'link', label: HISTORY.copyLink, onClick: copyLink },
    { icon: 'trash', label: HISTORY.remove, danger: true, onClick: () => onRemove(check) },
  ].filter(Boolean);
  return html`<li class="hcard">
    <${Link} to=${`/kontrol/${check.id}`} class="hcard__link">
      <span class="hcard__thumb">${check.thumb ? html`<img src=${check.thumb} alt="" loading="lazy" />` : html`<${Icon} name="file" size=${22} />`}</span>
      <span class="hcard__body">
        <span class="hcard__top">
          ${check.result ? html`<${Band} band=${check.band} />` : null}
          ${unfinished(check) ? html`<span class="band band--ok">${HISTORY.unfinished}</span>` : null}
          ${asking(check) ? html`<span class="hcard__wait">${HISTORY.waitingAnswer}</span>` : null}
          ${check.demo ? html`<span class="tag">Örnek</span>` : null}
        </span>
        <span class="hcard__text">${check.caption || 'Yalnızca görsel'}</span>
        <span class="hcard__meta num">${when(check.updated)}${check.result ? html`<span aria-hidden="true"> · ${counts(c)}</span><span class="sr-only">. ${countsSpoken(c)}</span>` : null}</span>
        <span class="sr-only">. ${asking(check) ? HISTORY.answer : check.result ? HISTORY.open : HISTORY.resume}</span>
      </span>
    <//>
    <${Menu} items=${menu} />
  </li>`;
}

export function HistoryPage({ query }) {
  const [rows, setRows] = useState(null);
  const [filter, setFilter] = useState(query.get('suzgec') || 'all');
  const [dialog, setDialog] = useState(null);
  useEffect(() => { document.title = 'Geçmiş · Reklara'; }, []);
  useEffect(() => {
    let alive = true;
    const load = () => store.all().then((list) => alive && setRows(list));
    (async () => {
      // "?ornekler=1" fills the list with the three recorded examples, already finished.
      if (query.get('ornekler')) {
        const { examples } = await data('examples');
        for (const ex of examples) { await createDemo(ex.id); await (await getFlow(`ornek-${ex.id}`)).jump(ex.id === 'sabun' ? 'sonuc' : 'bitti'); }
      }
      load();
    })().catch(load);
    const off = store.subscribe(load);
    return () => { alive = false; off(); };
  }, []);

  const shown = useMemo(() => (rows || []).filter((r) => matches(r, filter)), [rows, filter]);
  const count = (f) => (rows || []).filter((r) => matches(r, f)).length;
  // The flow stops before its record goes: a request still on its way must not write it back.
  const removeOne = async () => {
    const { id } = dialog.check;
    setDialog(null);
    forget(id);
    toast((await store.remove(id)) ? HISTORY.removed : HISTORY.removeFailed);
  };
  const clearAll = async () => {
    setDialog(null);
    forgetAll();
    toast((await store.clear()) ? HISTORY.removed : HISTORY.removeFailed);
  };

  if (rows === null) return html`<div class="loading" role="status"><span class="pulse"></span><span class="sr-only">Yükleniyor</span></div>`;
  return html`<div class="page">
    <header class="page__head">
      <div>
        <p class="eyebrow">${HISTORY.title}</p>
        <h1>Kontrol ettiğin gönderiler</h1>
        <p class="page__lead">${HISTORY.lead}</p>
      </div>
      <${Link} to="/kontrol" class="btn"><${Icon} name="plus" />${HISTORY.new}<//>
    </header>
    ${rows.length ? html`
      <div class="filters" role="group" aria-label="Süzgeç">
        ${HISTORY.filters.map(([key, label]) => html`<button key=${key} type="button" aria-pressed=${filter === key}
          class=${cx('filter', filter === key && 'is-on')} onClick=${() => setFilter(key)}>${label}<span class="num">${count(key)}</span></button>`)}
      </div>
      ${shown.length ? html`<ul class="hgrid">${shown.map((r) => html`<${HistoryCard} key=${r.id} check=${r} onRemove=${(check) => setDialog({ kind: 'one', check })} />`)}</ul>`
        : html`<p class="page__none">${HISTORY.emptyFilter}</p>`}
      <p class="page__foot"><button class="textbtn textbtn--danger" type="button" onClick=${() => setDialog({ kind: 'all' })}><${Icon} name="trash" size=${16} />${HISTORY.clear}</button></p>
    ` : html`<div class="empty sheet">
      <div class="empty__art" aria-hidden="true"><span></span><span></span><span></span></div>
      <h2>${HISTORY.emptyTitle}</h2>
      <p>${HISTORY.emptyBody}</p>
      <${Link} to="/kontrol" class="btn"><${Icon} name="plus" />${HISTORY.new}<//>
    </div>`}
    ${dialog?.kind === 'one' ? html`<${Dialog} title=${HISTORY.removeTitle} body=${HISTORY.removeBody} confirm=${HISTORY.remove} cancel=${HISTORY.cancel} danger
      onConfirm=${removeOne} onClose=${() => setDialog(null)} />` : null}
    ${dialog?.kind === 'all' ? html`<${Dialog} title=${HISTORY.clearTitle} body=${HISTORY.clearBody} confirm=${HISTORY.clear} cancel=${HISTORY.cancel} danger
      onConfirm=${clearAll} onClose=${() => setDialog(null)} />` : null}
  </div>`;
}

/* ---------- rules ---------- */
export function RulesPage() {
  const rules = useAsync(() => data('rules'), 'rules');
  useEffect(() => { document.title = 'Kurallar · Reklara'; }, []);
  if (rules.error) return html`<${StateBlock} code="server" />`;
  if (!rules.value) return html`<div class="loading" role="status"><span class="pulse"></span><span class="sr-only">Yükleniyor</span></div>`;
  const { families, articles, source } = rules.value;
  return html`<div class="page page--rules">
    <header class="page__head">
      <div>
        <p class="eyebrow">Kurallar</p>
        <h1>${RULES.title}</h1>
        <p class="page__lead">${RULES.body}</p>
      </div>
    </header>
    <ol class="families">
      ${families.map((f, k) => html`<li class="family sheet" key=${f.id}>
        <div class="family__n num" aria-hidden="true">${String(k + 1).padStart(2, '0')}</div>
        <div class="family__main">
          <h2>${f.name}</h2>
          <p class="family__official">${f.official}</p>
          <p class="family__body">${f.body}</p>
          <p class="family__phrase"><span class="family__quote">“<mark class=${f.mark === 'fix' ? 'm-fix' : 'm-ask'}>${f.phrase}</mark>”</span>
            <span class="family__ask hand">sorabiliriz: ${f.asks}</span></p>
          <div class="family__articles">
            ${f.articles.map((a) => html`<details class="article" key=${a}>
              <summary><span class="artchip">Madde ${a}</span><span class="article__title">${articles[a]?.title}</span>
                <span class="article__open">${FILE.readArticle}<${Icon} name="down" size=${14} /></span></summary>
              <div class="article__text serif">${(articles[a]?.text || '').split(/\n+/).map((line, i) => html`<p key=${i}>${line}</p>`)}</div>
            </details>`)}
          </div>
        </div>
      </li>`)}
    </ol>
    <p class="page__source">Madde metinleri kaynağından aynen alınmıştır: ${source}. Başlıkların altındaki kısa açıklamalar bizim sadeleştirmemizdir. ${FOOTER}</p>
  </div>`;
}

/* ---------- compare (jury) ---------- */
/** One dot per ad or draft: `on` in the tone, then `ask` in highlighter yellow, the rest empty. */
function Dots({ total, on, ask = 0, tone, label }) {
  return html`<div class="dots" role="img" aria-label=${label}>
    ${Array.from({ length: total }, (_, k) => html`<i key=${k} class=${k < on ? `is-on is-${tone}` : k < on + ask ? 'is-on is-yellow' : ''}></i>`)}
  </div>`;
}

function Legend({ fix = true }) {
  return html`<ul class="cmp__legend" aria-hidden="true">
    <li><i class="is-ink"></i>${COMPARE.legendPlain}</li>
    ${fix ? html`<li><i class="is-red"></i>${COMPARE.legendFix}</li>` : null}
    <li><i class="is-yellow"></i>${COMPARE.legendAsk}</li>
  </ul>`;
}

// The Turkish suffixes after the numbers below ("85’inde", "32’sini") are written for the numbers
// in compare.json. Check them when the benchmark is run again.
function CompareRow({ title, total, plain, reklara, reklaraAsk, plainText, reklaraText }) {
  return html`<div class="cmp">
    <h2 class="cmp__title">${title}<span class="num">${total} reklam</span></h2>
    <div class="cmp__cols">
      <div class="cmp__col">
        <p class="cmp__who">${COMPARE.plain}</p>
        <p class="cmp__big num">${plain}<span>/${total}</span></p>
        <${Dots} total=${total} on=${plain} tone="ink" label=${plainText} />
        <p class="cmp__text">${plainText}</p>
      </div>
      <div class="cmp__col cmp__col--rk">
        <p class="cmp__who">${COMPARE.reklara}</p>
        <p class="cmp__big num">${reklara}<span>/${total}</span><em>${COMPARE.legendFix}</em></p>
        <${Dots} total=${total} on=${reklara} ask=${reklaraAsk} tone="red" label=${reklaraText} />
        <p class="cmp__text">${reklaraText}</p>
      </div>
    </div>
  </div>`;
}

/** The stored answer of the plain chatbot is Markdown. Only bold, headings and quotes matter here. */
function PlainAnswer({ text }) {
  const bold = (line) => line.split(/\*\*(.+?)\*\*/g).map((part, k) => (k % 2 ? html`<strong key=${k}>${part}</strong>` : part));
  return html`<div class="plain__text">
    ${text.split('\n').filter((l) => l.trim()).map((line, k) => {
      if (/^#{1,6}\s/.test(line)) return html`<p key=${k} class="plain__h">${bold(line.replace(/^#+\s*/, ''))}</p>`;
      if (/^>\s?/.test(line)) return html`<p key=${k} class="plain__quote">${bold(line.replace(/^>\s?/, ''))}</p>`;
      return html`<p key=${k}>${bold(line.replace(/^\s*(?:[*-]|\d+\.)\s+/, '• '))}</p>`;
    })}
  </div>`;
}

export function ComparePage() {
  const state = useAsync(() => Promise.all([data('compare'), data('examples')]), 'compare');
  useEffect(() => { document.title = 'Karşılaştırma · Reklara'; }, []);
  if (state.error) return html`<${StateBlock} code="server" />`;
  if (!state.value) return html`<div class="loading" role="status"><span class="pulse"></span><span class="sr-only">Yükleniyor</span></div>`;
  const [cmp, { examples }] = state.value;
  const soap = examples.find((e) => e.id === 'sabun');
  const result = soap.rounds[soap.rounds.length - 1].reply.result;
  const marked = markCaption(soap.caption, result);
  const fix = fixOf(result);
  const v = cmp.board.violations, cl = cmp.board.cleared, d = cmp.drafts;
  return html`<div class="page page--compare">
    <header class="page__head">
      <div>
        <p class="eyebrow">Jüri için</p>
        <h1>${COMPARE.title}</h1>
        <p class="page__lead">${COMPARE.intro}</p>
      </div>
    </header>

    <section class="cmpblock sheet">
      <${CompareRow} title="Kurulun ihlal bulduğu reklamlar" total=${v.plain[1]} plain=${v.plain[0]} reklara=${v.reklara_fix[0]} reklaraAsk=${v.reklara_ask}
        plainText=${`${v.plain[1]} reklamın ${v.plain[0]}’inde sorun gördü`}
        reklaraText=${`${v.reklara_fix[1]} reklamın ${v.reklara_fix[0]}’sini “Düzelt”, ${v.reklara_ask}’ini “Kontrol et” olarak işaretledi`} />
      <${CompareRow} title="Kurulun ihlal bulmadığı reklamlar" total=${cl.plain[1]} plain=${cl.plain[0]} reklara=${cl.reklara_fix[0]} reklaraAsk=${cl.reklara_ask}
        plainText=${`${cl.plain[1]} reklamın ${cl.plain[0]}’ünde sorun gördü`}
        reklaraText=${`${cl.reklara_fix[1]} reklamın ${cl.reklara_fix[0]}’ini “Düzelt”, ${cl.reklara_ask}’sini “Kontrol et” olarak işaretledi`} />
      <${Legend} />
      <p class="cmp__caption">${COMPARE.boardCaption}</p>
    </section>

    <section class="cmpblock sheet">
      <div class="cmp">
        <h2 class="cmp__title">Düzeltmeden sonra ne oldu?<span class="num">İş birliği açıklaması düzeltilen ${d.n} taslak</span></h2>
        <div class="cmp__cols">
          <div class="cmp__col">
            <p class="cmp__who">${COMPARE.plain}</p>
            <p class="cmp__big num">${d.plain_still_flags}<span>/${d.n}</span></p>
            <${Dots} total=${d.n} on=${d.plain_still_flags} tone="ink" label="Aynı sorunu yeniden işaretlediği taslaklar" />
            <p class="cmp__text">${d.n} taslağın ${d.plain_still_flags}’ünde aynı sorunu yeniden işaretledi</p>
          </div>
          <div class="cmp__col cmp__col--rk">
            <p class="cmp__who">${COMPARE.reklara}</p>
            <p class="cmp__big num">${d.reklara_fix}<span>/${d.n}</span><em>${COMPARE.legendFix}</em></p>
            <${Dots} total=${d.n} on=${d.reklara_fix} ask=${d.reklara_ask} tone="red"
              label=${`${d.n} taslağın ${d.reklara_fix}’ında Düzelt, ${d.reklara_ask}’ünde Kontrol et`} />
            <p class="cmp__text">${d.n} taslağın hiçbirinde aynı bulguyu yeniden işaretlemedi; ${d.reklara_ask}’ünde ek bilgi istedi, ${d.reklara_cleared}’sinde “Bulgu yok” dedi</p>
          </div>
        </div>
      </div>
      <${Legend} fix=${false} />
      <p class="cmp__caption">${COMPARE.draftCaption}</p>
    </section>

    <section class="versus">
      <h2>Aynı taslak, iki yanıt</h2>
      <p class="page__lead">Bir içerik üreticisinin lavantalı sabun gönderisi. Reklam ibaresi yok.</p>
      <div class="versus__cols">
        <div class="plain sheet">
          <p class="cmp__who">${COMPARE.plain}<span class="num">${cmp.plain_answer.chars.toLocaleString('tr-TR')} karakter</span></p>
          <p class="plain__label">${COMPARE.plainLabel}</p>
          <${PlainAnswer} text=${cmp.plain_answer.text} />
          <p class="plain__after">Açıklama düzeltildikten sonra da değiştirilecek bir şey buldu (${cmp.plain_answer.after_chars.toLocaleString('tr-TR')} karakter).</p>
        </div>
        <div class="versus__rk sheet">
          <p class="cmp__who">${COMPARE.reklara}<${Band} band="fix" /></p>
          <${MarkedCaption} parts=${marked.parts} />
          <p class="versus__note">${marked.notes[0]?.text}</p>
          <h3 class="file__label">${FILE.fix}</h3>
          <p class="caption caption--fix">${fix.fix.caption}</p>
          <p class="recheck is-ok"><${Icon} name="check" size=${16} />${FILE.recheckOk}</p>
          <${Link} to="/kontrol?ornek=sabun" class="textbtn">Bu örneği uygulamada aç<${Icon} name="arrow" size=${14} /><//>
        </div>
      </div>
    </section>

    <section class="cmpfacts">
      <div><p class="cmpfacts__n num">${cmp.speed.median_s} sn</p><p>Denemelerde ortanca kontrol süresi. ${cmp.speed.posts} gönderinin yüzde 95’i ${cmp.speed.p95_s} saniyede tamamlandı.</p></div>
      <div><p class="cmpfacts__n num">4.507</p><p>Arşivdeki Reklam Kurulu kararı. 32 toplantı, Mart 2024 ile Ekim 2026 arası.</p></div>
      <div><p class="cmpfacts__n">Örtüşme</p><p>Sayılar Kurul bulgularıyla örtüşmeyi gösterir, gerçek reklamlardaki doğruluğu değil.</p></div>
    </section>
    <p class="page__source">${FOOTER}</p>
  </div>`;
}

/* ---------- a shared result ---------- */
export function SharedPage({ token }) {
  const state = useAsync(() => loadShared(token), token);
  useEffect(() => { document.title = 'Ön kontrol sonucu · Reklara'; }, []);
  if (state.error) return html`<${StateBlock} code=${state.error.code === 'gone' ? 'gone' : 'server'} />`;
  if (!state.value) return html`<div class="loading" role="status"><span class="pulse"></span><span class="sr-only">Yükleniyor</span></div>`;
  const check = state.value;
  return html`<div class="shared">
    <div class="shared__banner">
      <p><${Icon} name="file" size=${18} />${check.demo ? SHARED.bannerDemo : SHARED.banner}</p>
      <${Link} to=${check.demo ? `/kontrol?ornek=${check.demo}` : '/kontrol'} class="btn btn--sm">${check.demo ? SHARED.continueDemo : SHARED.continue}<${Icon} name="arrow" class="arrow" /><//>
    </div>
    <${FileSheet} check=${check} />
    <p class="shared__ig">Yeni bir taslağı Instagram’dan ${IG_HANDLE} hesabına mesajla da gönderebilirsin.</p>
  </div>`;
}

