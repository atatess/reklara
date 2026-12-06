// A check: "Sohbet" on the left, "Dosya" on the right. On a phone the two are tabs.
import { html, useEffect, useLayoutEffect, useRef, useState } from '../vendor-preact-htm.js';
import {
  A11Y, AI_NOTICE, BAND, CHAT, ERRORS, FILE, HISTORY, INSTAGRAM, PROGRESS_SLOW, QUICK, RECHECK_DONE,
  RECHECK_STEPS, counts, progressSteps, when,
} from './copy.js';
import { answerHint, copyText, cx, fixOf, imageUrl, isYesNo, storage, store } from './lib.js';
import { createDemo, forget, getFlow } from './flow.js';
import { FileSheet, hasCaptionPlaceholder, PLACEHOLDER_NOTICE } from './file.js';
import { Band, Dialog, Icon, Link, Menu, navigate, toast, viewReady, withTransition } from './ui.js';

/** Loads the flow of a check and re-renders on every change. `at` jumps a recorded example ahead. */
function useFlow(id, at, preview) {
  const [state, setState] = useState({ check: null, flow: null, error: null });
  useEffect(() => {
    let alive = true, off = () => {};
    setState({ check: null, flow: null, error: null });
    (async () => {
      if (at && id.startsWith('ornek-')) await createDemo(id.slice(6));
      const flow = await getFlow(id);
      if (!alive) return;
      off = flow.subscribe((check) => alive && setState({ check, flow, error: null }));
      setState({ check: flow.snapshot(), flow, error: null });
      if (at) await flow.jump(at); else await flow.start();
      if (preview) flow.preview(preview);
    })().catch((error) => alive && setState({ check: null, flow: null, error }));
    return () => { alive = false; off(); };
  }, [id, at, preview]);
  return state;
}

function Avatar() {
  return html`<span class="avatar" aria-hidden="true">R</span>`;
}

function PostBubble({ check }) {
  const first = check.images[0];
  return html`<div class="msg msg--me msg--post">
    <div class="postcard">
      ${first ? html`<div class="postcard__img"><img src=${check.thumb || imageUrl(first)} alt="" />
        ${check.images.length > 1 ? html`<span class="postcard__count num">${check.images.length}</span>` : null}</div>` : null}
      <div class="postcard__body">
        ${check.account ? html`<p class="postcard__who">@${check.account}</p>` : null}
        <p class="postcard__text">${check.caption || 'Yalnızca görsel'}</p>
      </div>
    </div>
  </div>`;
}

function Progress({ m, check }) {
  if (m.state === 'typing') {
    return html`<div class="msg msg--rk" aria-hidden="true"><${Avatar} /><div class="bubble bubble--typing"><i></i><i></i><i></i></div></div>`;
  }
  const done = m.state === 'done';
  // A recheck after an answer is one line: what it is doing now, then that the result is updated.
  // A recheck that runs long says so under that line, like a check does.
  if (m.recheck) {
    const slow = m.slow && !done;
    return html`<div class=${cx('msg msg--rk msg--quiet', slow && 'msg--stack')} role=${done ? null : 'status'} aria-live=${done ? null : 'polite'}>
      ${done
        ? html`<span class="donebar"><${Icon} name="check" size=${14} />${RECHECK_DONE}<span class="num"> · ${m.seconds} sn</span></span>`
        : html`<span class="donebar"><span class="pulse" aria-hidden="true"></span>${RECHECK_STEPS[Math.min(m.step, RECHECK_STEPS.length - 1)]}</span>`}
      ${slow ? html`<p class="progress__slow">${PROGRESS_SLOW}</p>` : null}
    </div>`;
  }
  const bar = html`<span class="donebar"><${Icon} name="check" size=${14} />Kontrol tamamlandı<span class="num"> · ${m.seconds} sn</span></span>`;
  // The list you watched stays where it is, ticked: nothing above it moves when the result arrives.
  // On a later visit it is one line.
  if (done && !m.open) return html`<div class="msg msg--rk msg--quiet">${bar}</div>`;
  const steps = progressSteps((check.images || []).length > 0, Boolean(check.caption));
  return html`<div class="msg msg--rk"><${Avatar} />
    <div class=${cx('progress', done && 'is-done')} aria-live="off">
      <ol>
        ${steps.map((label, k) => html`<li key=${k} class=${k < m.step ? 'is-done' : k === m.step ? 'is-now' : ''}>
          <span class="progress__dot" aria-hidden="true">${k < m.step ? html`<${Icon} name="check" size=${13} />` : null}</span>
          <span>${label}</span>
        </li>`)}
      </ol>
      ${done ? html`<p class="progress__done">${bar}</p>` : null}
      ${m.slow && !done ? html`<p class="progress__slow">${PROGRESS_SLOW}</p>` : null}
    </div>
  </div>`;
}

function Question({ q, open }) {
  return html`<div class="msg msg--rk"><${Avatar} />
    <div class=${cx('bubble bubble--q', q.kind === 'rule' && 'bubble--ask', open && 'is-open')}>
      ${q.kind === 'rule' ? html`<p class="bubble__label"><${Band} band="ask" /><span>${q.name}</span></p>` : null}
      ${q.error ? html`<p class="bubble__error">${q.error}</p>` : null}
      <p class="bubble__q">${q.text}</p>
      ${q.why ? html`<p class="bubble__why">${q.why}</p>` : null}
    </div>
  </div>`;
}

function Result({ m, latest, onOpenFile }) {
  // A result a recheck replaced stays as one quiet line; the latest one is the card.
  if (!latest) return html`<div class="msg msg--rk msg--quiet"><span class="donebar">${CHAT.earlier(counts(m.counts))}</span></div>`;
  const note = CHAT[m.note || m.band];
  return html`<div class="msg msg--rk"><${Avatar} />
    <div class=${cx('resultcard', `resultcard--${m.band}`)}>
      <div class="resultcard__top"><${Band} band=${m.band} large /><span class="resultcard__counts num">${counts(m.counts)}</span></div>
      <p>${typeof note === 'function' ? note(m.open) : note}</p>
      <button class="textbtn resultcard__open" type="button" onClick=${onOpenFile}>Dosya’yı aç<${Icon} name="arrow" size=${14} /></button>
      <p class="resultcard__ai">${AI_NOTICE}</p>
    </div>
  </div>`;
}

function ErrorMsg({ code, check, flow }) {
  const e = ERRORS[code] || ERRORS.server;
  // The chat has no file picker: whatever is wrong with the post itself is fixed back on the draft.
  const action = ['pick', 'dismiss', 'edit'].includes(e.action) ? 'edit' : e.action;
  const act = () => {
    if (action === 'retry') flow.retry();
    else if (action === 'edit') navigate(check.demo ? `/kontrol?ornek=${check.demo}` : `/kontrol?taslak=${encodeURIComponent(check.id)}`);
    else if (action === 'history') navigate('/gecmis');
    else navigate('/kontrol');
  };
  const retryAfter = check.error?.retryAfter || 0;
  let wait = '';
  if (code === 'rate_limited' || code === 'daily_limit') {
    if (retryAfter >= 3600) wait = `Yaklaşık ${Math.round(retryAfter / 3600)} saat sonra yeniden deneyebilirsin.`;
    else if (retryAfter >= 60) wait = `Yaklaşık ${Math.ceil(retryAfter / 60)} dakika sonra yeniden deneyebilirsin.`;
    else if (retryAfter > 0) wait = `${retryAfter} saniye sonra yeniden deneyebilirsin.`;
    else wait = 'Sınır yenilendiğinde tekrar deneyebilirsin.';
  }
  return html`<div class="msg msg--rk"><${Avatar} />
    <div class="errorcard" role="alert">
      <svg class="errorcard__mark" viewBox="0 0 120 14" preserveAspectRatio="none" aria-hidden="true"><path d="M2 8q7-9 14 0t14 0 14 0 14 0 14 0 14 0 14 0 14 0" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg>
      <h3>${e.title}</h3>
      <p>${e.body}${wait && ' ' + wait}</p>
      <button class="btn btn--sm" type="button" onClick=${act}>${action === 'retry' ? html`<${Icon} name="refresh" />` : null}${action === 'edit' ? (e.inChat || e.button) : e.button}</button>
    </div>
  </div>`;
}

function Thread({ check, flow, onOpenFile }) {
  const end = useRef(null);
  const seen = useRef(false);
  const last = check.thread[check.thread.length - 1];
  const results = check.thread.filter((m) => m.kind === 'result');
  const latest = results[results.length - 1]?.id;
  useEffect(() => {
    const calm = !seen.current || matchMedia('(prefers-reduced-motion: reduce)').matches;
    end.current?.scrollIntoView({ block: 'end', behavior: calm ? 'auto' : 'smooth' });
    seen.current = true;
  }, [check.thread.length, last?.state, last?.step]);
  return html`<div class="thread" role="log" aria-label="Sohbet">
    <p class="thread__day num">${when(check.created)}</p>
    ${check.thread.map((m) => {
      if (m.kind === 'post') return html`<${PostBubble} key=${m.id} check=${check} />`;
      if (m.kind === 'progress') return html`<${Progress} key=${m.id} m=${m} check=${check} />`;
      if (m.kind === 'question') return html`<${Question} key=${m.id} q=${m.q} open=${check.pending?.id === m.q.id} />`;
      if (m.kind === 'result') return html`<${Result} key=${m.id} m=${m} latest=${m.id === latest} onOpenFile=${onOpenFile} />`;
      if (m.kind === 'error') return html`<${ErrorMsg} key=${m.id} code=${m.code} check=${check} flow=${flow} />`;
      if (m.who === 'me') return html`<div class="msg msg--me" key=${m.id}><div class="bubble bubble--me">${m.text}</div></div>`;
      return html`<div class="msg msg--rk" key=${m.id}><${Avatar} /><div class="bubble">${m.text}</div></div>`;
    })}
    <div ref=${end} class="thread__end"></div>
  </div>`;
}

function CheckStatus({ check }) {
  const last = check.thread.at(-1);
  const steps = progressSteps(check.images.length > 0, Boolean(check.caption));
  const message = last?.kind === 'progress'
    ? last.slow ? PROGRESS_SLOW : last.state === 'typing' ? 'Reklara yazıyor' : steps[last.step]
    : '';
  return html`<div class="sr-only" role="status">${message}</div>`;
}

function Composer({ check, flow }) {
  const [text, setText] = useState('');
  // A new question's chips appear under a cursor that has not moved: no hover look until it does.
  const [still, setStill] = useState(true);
  const input = useRef(null);
  const form = useRef(null);
  // After a failed step the only thing to do is on the error card.
  const q = check.status === 'error' ? null : check.pending;
  const busy = check.status === 'checking';
  const typed = Boolean(q) && !q.locked && q.kind !== 'sponsor';
  useEffect(() => {
    setText('');
    setStill(true);
    if (!q) return;
    // A new question takes the focus only from someone who is already in the conversation.
    const at = document.activeElement;
    const inChat = !at || at === document.body || at.id === 'icerik' || Boolean(at.closest?.('.pane--chat'));
    if (!inChat) return;
    if (typed) { if (matchMedia('(pointer:fine)').matches) input.current?.focus(); }
    else form.current?.querySelector('.chip')?.focus({ preventScroll: true });
  }, [q?.id]);

  if (check.status === 'error') return null;
  if (!q) {
    const fix = fixOf(check.result);
    const hasPlaceholder = hasCaptionPlaceholder(fix?.fix.caption);
    const copy = async () => { if (await copyText(fix.fix.caption)) toast(FILE.copied); };
    return html`<div class="composer composer--idle">
      ${busy ? html`<p class="composer__note"><span class="pulse" aria-hidden="true"></span>Reklara bakıyor</p>` : null}
      ${!busy && check.status === 'done' ? html`<div class="composer__actions">
        ${hasPlaceholder ? html`<p class="composer__placeholder">${PLACEHOLDER_NOTICE}</p>` : null}
        ${fix ? html`<button class="btn btn--sm composer__dup" type="button" onClick=${copy}><${Icon} name="copy" />${FILE.copy}</button>` : null}
        ${fix ? html`<a class="btn btn--sm btn--paper composer__dup" href=${INSTAGRAM} target="_blank" rel="noopener"><${Icon} name="instagram" />${FILE.openIg}</a>` : null}
        <${Link} to="/kontrol" transition="fresh" class="btn btn--sm btn--paper"><${Icon} name="plus" />${HISTORY.new}<//>
      </div>` : null}
    </div>`;
  }

  const send = (e) => {
    e?.preventDefault();
    const value = text.trim();
    if (!value) return;
    flow.answer(value, 'text', q.id);
  };
  let chips = [];
  if (q.kind === 'sponsor') {
    chips = q.suggest ? [[QUICK.yes, 'yes']] : [[QUICK.yes, 'yes'], [QUICK.no, 'no']];
  } else if (q.context) {
    chips = [['Kendi ürünüm', 'no'], ['Ücretli iş birliği', 'yes'], [QUICK.unknown, 'unknown'], [QUICK.skip, 'skip']];
  } else if (q.kind === 'discount') {
    chips = (q.suggest || []).map((s) => [s, 'text']);
  } else {
    // Evet and Hayır only answer a yes-or-no question; an open one gets the text field with an example.
    const open = [[QUICK.unknown, 'unknown'], [QUICK.skip, 'skip']];
    chips = isYesNo(q.text) ? [[QUICK.yes, 'text'], [QUICK.no, 'text'], ...open] : open;
  }
  const hint = q.hint || (q.kind === 'rule' && !isYesNo(q.text) ? answerHint(q.text) : '');
  // The tapped chip leaves with its question: a new question gets new buttons with no focus or hover left on them.
  const pick = (e, label, how, id) => { e.currentTarget.blur(); flow.answer(label, how, id); };
  return html`<form class="composer" ref=${form} onSubmit=${send}>
    ${chips.length ? html`<div class=${cx('chips', still && 'chips--still')} key=${q.id} role="group" aria-label="Hazır yanıtlar"
      onPointerMove=${still ? () => setStill(false) : null}>
      ${chips.map(([label, how]) => html`<button key=${label} type="button" class=${cx('chip', how === 'skip' && 'chip--quiet')}
        onClick=${(e) => pick(e, label, how, q.id)}>${label}</button>`)}
    </div>` : null}
    ${typed ? html`<div class="composer__row">
      <label class="sr-only" for="yanit">${CHAT.composerAnswer}</label>
      <input id="yanit" ref=${input} class="composer__input" type="text" inputmode=${q.input || 'text'} autocomplete="off"
        placeholder=${hint || CHAT.composerAnswer} value=${text} onInput=${(e) => setText(e.target.value)} />
      <button class="composer__send" type="submit" aria-label=${A11Y.send} disabled=${!text.trim()}><${Icon} name="send" /></button>
    </div>` : null}
    ${q.locked && check.demo ? html`<p class="composer__note">${CHAT.demoNote}</p>` : null}
  </form>`;
}

export function CheckPage({ id, query }) {
  const at = query.get('at') || '';
  const { check, flow, error } = useFlow(id, at, query.get('hata') || '');
  const [pane, setPane] = useState(query.get('gorunum') === 'dosya' ? 'file' : 'chat');
  const [confirm, setConfirm] = useState(false);
  const [fresh, setFresh] = useState(false);
  const hadResult = useRef(null);

  // The marks draw themselves once, when the result arrives while you watch.
  useEffect(() => {
    if (!check) return;
    if (hadResult.current === false && check.result) setFresh(true);
    hadResult.current = Boolean(check.result);
  }, [check?.result]);
  useEffect(() => { document.title = check?.caption ? `${check.caption.slice(0, 40)} · Reklara` : 'Kontrol · Reklara'; }, [check?.id]);
  // A transition from the new-check box waits for the post to be in the thread before it moves it there.
  useLayoutEffect(() => { if (error || check?.thread.length) viewReady(); });

  if (error) return html`<${StateBlock} code=${error.code === 'missing' ? 'missing' : 'server'} />`;
  if (!check) return html`<div class="loading" role="status"><span class="pulse"></span><span class="sr-only">Yükleniyor</span></div>`;

  // The flow stops first: a request still on its way must not write the record back.
  const remove = async () => {
    forget(check.id);
    const ok = await store.remove(check.id);
    toast(ok ? HISTORY.removed : HISTORY.removeFailed);
    navigate('/gecmis');
  };
  const focusIn = (find) => requestAnimationFrame(() => find()?.focus({ preventScroll: true }));
  // A phone shows one pane at a time: Dosya slides in from the right, Sohbet from the left.
  const show = (next) => {
    if (next === pane) return;
    if (matchMedia('(max-width: 940px)').matches) withTransition(next === 'file' ? 'to-file' : 'to-chat', () => setPane(next));
    else setPane(next);
  };
  const openFile = () => { show('file'); focusIn(() => document.getElementById('bolme-dosya')); };
  const openChat = () => {
    show('chat');
    focusIn(() => document.querySelector('.composer .chip, .composer__input') || document.getElementById('bolme-sohbet'));
  };
  const onTabKey = (e) => {
    const next = { ArrowRight: pane === 'chat' ? 'file' : 'chat', ArrowLeft: pane === 'chat' ? 'file' : 'chat', Home: 'chat', End: 'file' }[e.key];
    if (!next) return;
    e.preventDefault();
    show(next);
    focusIn(() => document.getElementById(next === 'chat' ? 'sekme-sohbet' : 'sekme-dosya'));
  };
  const copyLink = async () => { if (await copyText(`${location.origin}/r/${check.token}`)) toast(FILE.linkCopied); };
  const menu = [
    check.token && { icon: 'link', label: HISTORY.copyLink, onClick: copyLink },
    { icon: 'trash', label: HISTORY.remove, danger: true, onClick: () => setConfirm(true) },
  ].filter(Boolean);

  return html`<div class="check" data-pane=${pane}>
    <header class="check__bar">
      <${Link} to="/gecmis" class="iconbtn check__back" aria-label=${A11Y.back}><${Icon} name="back" /><//>
      <div class="check__title">
        <h1>${check.caption ? check.caption : 'Görsel kontrolü'}</h1>
      </div>
      <${Band} band=${check.result ? check.band : null} />
      <${Menu} items=${menu} />
    </header>
    <div class="check__tabs" role="tablist" aria-label="Görünüm" onKeyDown=${onTabKey}>
      <button type="button" role="tab" id="sekme-sohbet" aria-controls="bolme-sohbet" aria-selected=${pane === 'chat'} tabindex=${pane === 'chat' ? 0 : -1}
        onClick=${() => show('chat')}><${Icon} name="chat" size=${18} />Sohbet</button>
      <button type="button" role="tab" id="sekme-dosya" aria-controls="bolme-dosya" aria-selected=${pane === 'file'} tabindex=${pane === 'file' ? 0 : -1}
        onClick=${() => show('file')}><${Icon} name="file" size=${18} />${FILE.title}
        ${check.result ? html`<span class=${cx('tabdot', `tabdot--${check.band}`)} aria-hidden="true"></span>` : null}</button>
    </div>
    <div class="check__panes">
      <section class="pane pane--chat" id="bolme-sohbet" tabindex="-1" aria-label="Sohbet">
        ${!storage.persistent ? html`<p class="pane__warn">${ERRORS.storage.title}. ${ERRORS.storage.body}</p>` : null}
        <${CheckStatus} check=${check} />
        <${Thread} check=${check} flow=${flow} onOpenFile=${openFile} />
        <${Composer} check=${check} flow=${flow} />
      </section>
      <section class="pane pane--file" id="bolme-dosya" tabindex="-1" aria-label=${FILE.title}>
        <${FileSheet} check=${check} animate=${fresh} onAsk=${openChat} />
      </section>
    </div>
    ${confirm ? html`<${Dialog} title=${HISTORY.removeTitle} body=${HISTORY.removeBody} confirm=${HISTORY.remove} cancel=${HISTORY.cancel} danger
      onConfirm=${remove} onClose=${() => setConfirm(false)} />` : null}
  </div>`;
}

/** A full-page state: missing check, expired link, unknown address. */
export function StateBlock({ code }) {
  const e = ERRORS[code] || ERRORS.server;
  const to = e.action === 'history' ? '/gecmis' : e.action === 'home' ? '/' : '/kontrol';
  return html`<div class="state">
    <div class="state__sheet sheet">
      <p class="state__code hand" aria-hidden="true">${code === 'notfound' ? '404' : code === 'gone' ? 'silindi' : '?'}</p>
      <h1 tabindex="-1">${e.title}</h1>
      <p>${e.body}</p>
      ${e.action === 'retry'
        ? html`<button class="btn" type="button" onClick=${() => location.reload()}><${Icon} name="refresh" />${e.button}</button>`
        : e.action === 'home' ? html`<a class="btn" href="/">${e.button}</a>` : html`<${Link} to=${to} class="btn">${e.button}<//>`}
    </div>
  </div>`;
}
