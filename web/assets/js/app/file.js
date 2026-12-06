// "Dosya": the sheet of paper that holds the post, the marks, the corrected caption and the reasons.
import { html, useEffect, useMemo, useState } from '../vendor-preact-htm.js';
import {
  AI_NOTICE, BAND, FEEDBACK, FILE, FOOTER, INSTAGRAM, counts, countsSpoken, longDate, plain, sanction, tl, when,
} from './copy.js';
import {
  api, articleKey, articleLabel, bandOf, checkText, copyText, countBands, cx, data, diffWords, fixOf, imageUrl,
  markCaption, meetingOf, ruleArticles, ruleName, ruleQuestion, ruleReason,
} from './lib.js';
import { Band, Icon, Stamp, toast } from './ui.js';

/** The caption with the marks on it. Each mark carries the number of its note. */
export function MarkedCaption({ parts, animate }) {
  let i = 0;
  return html`<p class=${cx('caption', animate && 'marks-in')}>
    ${parts.map((p, k) => {
      if (!p.band) return html`<span key=${k}>${p.text}</span>`;
      const index = i++;
      return html`<mark key=${k} class=${p.band === 'fix' ? 'm-fix' : 'm-ask'} style=${`--i:${index}`}>
        ${p.text}<sup class=${cx('ref', `ref--${p.band}`)}><span class="sr-only">${BAND[p.band].name}, not </span>${p.n}</sup>
      </mark>`;
    })}
  </p>`;
}

/** A name the server hid arrives as "[gizlendi]". On paper it is a bar drawn over the word. */
function Redacted({ text }) {
  return String(text || '').split('[gizlendi]').map((part, k) => (k
    ? html`<span class="redact" role="img" aria-label=${FILE.redacted}></span>${part}` : part));
}

const PLACEHOLDER = /(\[[^\[\]\n]+\]|@markaadı(?![\p{L}\d_.]))/u;
export const hasCaptionPlaceholder = (caption) => PLACEHOLDER.test(caption || '');
export const PLACEHOLDER_NOTICE = 'Bu taslaktaki eksik alanları doldurup son hâlini yeniden kontrol et.';

function Diff({ parts, after, clean }) {
  if (clean) return html`<p class="caption caption--fix">${after.split(PLACEHOLDER).map((text, k) => (
    k % 2 ? html`<mark key=${k} class="m-ask">${text}</mark>` : text
  ))}</p>`;
  let i = 0;
  return html`<p class="caption caption--fix marks-in">
    ${parts.map((p, k) => {
      if (p.op === 'eq') return html`<span key=${k}>${p.text}</span>`;
      if (p.op === 'del') return html`<del key=${k} class="m-del">${p.text}</del>`;
      // A trailing space or line break stays outside the highlight so the edge of the mark is clean.
      const body = p.text.trimEnd(), tail = p.text.slice(body.length);
      const lead = body.length - body.trimStart().length;
      return html`<span key=${k}>${body.slice(0, lead)}<ins class="m-add" style=${`--i:${i++}`}>${body.slice(lead)}</ins>${tail}</span>`;
    })}
  </p>`;
}

function Article({ refText, articles }) {
  const key = articleKey(refText);
  const art = articles?.[key];
  if (!art) return html`<span class="artchip">${articleLabel(refText)}</span>`;
  return html`<details class="article">
    <summary><span class="artchip">${articleLabel(refText)}</span><span class="article__title">${art.title}</span>
      <span class="article__open">${FILE.readArticle}<${Icon} name="down" size=${14} /></span></summary>
    <div class="article__text serif">${art.text.split(/\n+/).map((line, k) => html`<p key=${k}>${line}</p>`)}</div>
  </details>`;
}

function Similar({ d }) {
  const meeting = meetingOf(d);
  const date = longDate(d.meeting_date || d.date);
  const sanctions = (d.sanctions || []).map(sanction);
  return html`<li class="similar">
    <div class="similar__meta num">
      ${meeting ? html`<span>${meeting}. toplantı</span>` : null}${date ? html`<span>${date}</span>` : null}
      ${sanctions.map((s) => html`<span class="similar__sanction" key=${s}>${s}</span>`)}
      ${d.fine_tl ? html`<span class="similar__fine">${tl(d.fine_tl)}</span>` : null}
    </div>
    <p class="similar__text serif"><${Redacted} text=${d.summary} /></p>
    ${d.fix ? html`<p class="similar__fix"><span>${FILE.similarFix}</span><${Redacted} text=${d.fix} /></p>` : null}
  </li>`;
}

function AnsweredQuestion({ exchange }) {
  return html`<div class="rule__q">
    <span class="rule__qlabel">Reklara’nın sorusu</span>
    <p><${Redacted} text=${exchange.question} /></p>
    <p class="rule__a"><span>Yanıtın</span>${exchange.answer}</p>
  </div>`;
}

function RuleRow({ rule, articles, open, exchange, SimilarTitle }) {
  const band = bandOf(rule.decision);
  const refs = ruleArticles(rule);
  const checks = rule.discount?.checks || [];
  const similar = (rule.similar_decisions || []).slice(0, 2);
  const question = band === 'ask' ? ruleQuestion(rule) : '';
  const reason = ruleReason(rule);
  return html`<details class=${cx('rule', `rule--${band}`)} open=${open} id=${`kural-${rule.rule}`}>
    <summary class="rule__head">
      <${Band} band=${band} />
      <span class="rule__name">${ruleName(rule)}</span>
      <span class="rule__refs num">${refs.map((r) => articleLabel(r).replaceAll(' ', '\u00a0')).join('\u00a0· ')}</span>
      <${Icon} name="down" size=${18} class="rule__chev" />
    </summary>
    <div class="rule__body">
      <p class="rule__official">${rule.title}</p>
      ${reason && reason !== question ? html`<p class="rule__reason"><${Redacted} text=${reason} /></p>` : null}
      ${checks.length ? html`<ul class="checks">
        ${checks.map((c) => html`<li key=${c.id} class=${c.ok === false ? 'is-bad' : 'is-good'}>
          <span class="checks__mark" aria-hidden="true">${c.ok === false ? html`<${Icon} name="x" size=${14} />` : html`<${Icon} name="check" size=${14} />`}</span>
          <span>${checkText(c)}</span><span class="checks__ref num">Madde ${c.article}</span>
        </li>`)}
      </ul>` : null}
      ${exchange ? html`<${AnsweredQuestion} exchange=${exchange} />` : null}
      ${question && question !== exchange?.question ? html`<div class="rule__q">
        <span class="rule__qlabel">${exchange ? 'Hâlâ açık' : 'Reklara’nın sorusu'}</span>
        <p><${Redacted} text=${question} /></p>
      </div>` : null}
      ${refs.length ? html`<div class="rule__articles">${refs.map((r) => html`<${Article} key=${r} refText=${r} articles=${articles} />`)}</div>` : null}
      ${similar.length ? html`<div class="rule__similar">
        <${SimilarTitle}>${FILE.similar}<//>
        <ul class="similars">${similar.map((d) => html`<${Similar} key=${d.case_id} d=${d} />`)}</ul>
      </div>` : null}
    </div>
  </details>`;
}

function Feedback({ check }) {
  const [state, setState] = useState('closed');   // closed, open, sending, failed, done
  const [reason, setReason] = useState('');
  // Thanks only for feedback that arrived.
  const send = async () => {
    setState('sending');
    try { await api.feedback({ token: check.token || '', reason }); setState('done'); } catch { setState('failed'); }
  };
  if (state === 'done') return html`<p class="feedback__thanks" role="status"><${Icon} name="check" size=${16} />${FEEDBACK.thanks}</p>`;
  if (state === 'closed') {
    return html`<button class="textbtn" type="button" onClick=${() => setState('open')}><${Icon} name="flag" size=${16} />${FEEDBACK.open}</button>`;
  }
  return html`<fieldset class="feedback" disabled=${state === 'sending'}>
    <legend>${FEEDBACK.prompt}</legend>
    ${FEEDBACK.reasons.map(([value, label]) => html`<label class="feedback__opt" key=${value}>
      <input type="radio" name="reason" value=${value} checked=${reason === value} onChange=${() => setReason(value)} /><span>${label}</span>
    </label>`)}
    ${state === 'failed' ? html`<p class="feedback__failed" role="alert">${FEEDBACK.failed}</p>` : null}
    <div class="feedback__actions">
      <button class="btn btn--sm" type="button" disabled=${!reason} onClick=${send}>${state === 'failed' ? FEEDBACK.retry : FEEDBACK.send}</button>
      <button class="textbtn" type="button" onClick=${() => setState('closed')}>Vazgeç</button>
    </div>
  </fieldset>`;
}

function Gallery({ images, account, shared, hasImages }) {
  const [at, setAt] = useState(0);
  if (!images.length) {
    if (shared && hasImages == null) return null;
    return html`<div class="shot shot--none"><${Icon} name="image" size=${22} /><span>${shared && hasImages ? FILE.noImageShared : FILE.noImage}</span></div>`;
  }
  const current = images[Math.min(at, images.length - 1)];
  return html`<figure class="shot">
    <img src=${imageUrl(current)} alt=${current.alt || 'Gönderinin görseli'} />
    ${images.length > 1 ? html`<div class="shot__dots" role="group" aria-label="Görseller">
      ${images.map((_, k) => html`<button key=${k} type="button" aria-pressed=${k === at} aria-label=${`${k + 1}. görsel`}
        class=${k === at ? 'is-on' : ''} onClick=${() => setAt(k)}><i></i></button>`)}
    </div>` : null}
    ${account ? html`<figcaption>@${account}</figcaption>` : null}
  </figure>`;
}

/**
 * The whole sheet. `check` is a check record (or a shared result shaped like one).
 * `animate` plays the marks once, when the result has just arrived.
 */
export function FileSheet({ check, animate, onAsk }) {
  const [articles, setArticles] = useState(null);
  const [clean, setClean] = useState(null);
  useEffect(() => { data('rules').then((d) => setArticles(d.articles), () => setArticles({})); }, []);
  const result = check.result;
  const marked = useMemo(() => markCaption(check.caption || '', result), [check.caption, result]);
  const fix = fixOf(result);
  const hasPlaceholder = hasCaptionPlaceholder(fix?.fix.caption);
  const showClean = clean ?? hasPlaceholder;
  const diff = useMemo(() => (fix ? diffWords(check.caption || '', fix.fix.caption) : []), [check.caption, fix]);
  const removed = diff.some((d) => d.op === 'del' && d.text.trim());
  const band = check.band;
  const c = countBands(result);
  const skipped = result?.skipped || [];
  const evaluated = c.fix + c.ask + c.ok > 0;
  const FileTitle = check.shared ? 'h1' : 'h2';
  const SectionTitle = check.shared ? 'h2' : 'h3';
  const SimilarTitle = check.shared ? 'h3' : 'h4';
  const exchanges = {};
  check.thread?.forEach((message, i) => {
    if (message.kind !== 'question' || message.q.kind !== 'rule') return;
    const answer = check.thread[i + 1];
    // Older history records did not carry a question ID, but answers immediately follow the question.
    if (answer?.kind === 'answer' && (!answer.questionId || answer.questionId === message.q.id)) {
      exchanges[message.q.rule] = { question: message.q.text, answer: answer.text };
    }
  });

  const copyFix = async () => { if (await copyText(fix.fix.caption)) toast(FILE.copied); };
  const copyLink = async () => { if (await copyText(`${location.origin}/r/${check.token}`)) toast(FILE.linkCopied); };
  const recheck = fix?.fix.recheck;

  // `is-reading`: the check is running now, not waiting for the seller's answer.
  return html`<article class=${cx('file', result ? `file--${band}` : 'file--wait', !result && check.status === 'checking' && 'is-reading')} aria-label=${FILE.title}>
    <header class="file__head">
      <div>
        <${FileTitle} class="eyebrow">${FILE.title}<//>
        <p class="file__date num"><span>${when(check.created)}</span>${check.demo ? html`<span class="tag">Kayıtlı örnek</span>` : null}</p>
      </div>
      ${result ? html`<div class="file__verdict">
        <${Stamp} band=${band} />
        <p class="file__counts num"><span aria-hidden="true">${counts(c)}</span><span class="sr-only">${countsSpoken(c)}</span></p>
      </div>` : null}
    </header>

    <section class=${cx('file__post', !check.images.length && 'file__post--caption-only')}>
      <${Gallery} images=${check.images || []} account=${check.account} shared=${check.shared} hasImages=${check.hasImages} />
      <div class="file__text">
        <${SectionTitle} class="file__label">${FILE.caption}<//>
        ${check.caption
          ? html`<${MarkedCaption} parts=${result ? marked.parts : [{ text: check.caption }]} animate=${animate} />`
          : html`<p class="caption caption--none">Açıklama eklenmedi.</p>`}
        ${!result ? html`<p class="file__waiting"><span class="pulse" aria-hidden="true"></span>${FILE.waiting}</p>` : null}
      </div>
    </section>

    ${result ? html`<section class="file__notes">
        ${marked.notes.length ? html`<ol class="notes">
          ${marked.notes.map((n) => html`<li key=${n.n} class=${cx('note', `note--${n.band}`)}>
            <span class=${cx('ref', `ref--${n.band}`)} aria-hidden="true">${n.n}</span>
            <div>
              <p class="note__head"><strong>${BAND[n.band].name}</strong><span>${n.name}</span>
                <span class="note__refs num">${n.articles.map(articleLabel).join(' · ')}</span></p>
              <p class="note__text"><${Redacted} text=${n.band === 'ask' && n.question ? n.question : n.text} /></p>
              ${n.band === 'ask' && onAsk && check.pending?.rule === n.rule
                ? html`<button class="textbtn" type="button" onClick=${onAsk}>Soruyu yanıtla<${Icon} name="arrow" size=${14} /></button>` : null}
            </div>
          </li>`)}
        </ol>` : null}
        ${!marked.notes.length && evaluated ? html`<p class="file__clear">
          <span class="file__clearmark" aria-hidden="true"></span>${FILE.noMarks}
        </p>` : null}
        ${!evaluated ? html`<p class="file__open">${FILE.noRules} ${plain(result.review_reason)}</p>` : null}
    </section>` : null}

    ${fix ? html`<section class="fixbox">
      <div class="fixbox__head">
        <${SectionTitle} class="file__label">${FILE.fix}<//>
        <button class="textbtn" type="button" aria-pressed=${showClean} onClick=${() => setClean(!showClean)}>${showClean ? FILE.showDiff : FILE.showClean}</button>
      </div>
      <${Diff} parts=${diff} after=${fix.fix.caption} clean=${showClean} />
      ${hasPlaceholder ? html`<p class="fixbox__placeholder">${PLACEHOLDER_NOTICE}</p>` : null}
      ${recheck && !(hasPlaceholder && recheck.passes) ? html`<p class=${cx('recheck', recheck.passes ? 'is-ok' : 'is-open')}>
        <${Icon} name=${recheck.passes ? 'check' : 'refresh'} size=${16} />
        ${recheck.passes ? FILE.recheckOk : recheck.decision === 'escalate' ? FILE.recheckAsk : FILE.recheckFail}
      </p>` : null}
      ${!showClean ? html`<p class="fixbox__legend"><ins class="m-add">Mavi</ins> Reklara’nın eklediği yer.${removed ? html` <del class="m-del">Üstü çizili</del> çıkardığı yer.` : null}</p>` : null}
      <div class="fixbox__actions">
        <button class="btn" type="button" onClick=${copyFix}><${Icon} name="copy" />${FILE.copy}</button>
        <a class="btn btn--paper" href=${INSTAGRAM} target="_blank" rel="noopener"><${Icon} name="instagram" />${FILE.openIg}</a>
      </div>
    </section>` : null}

    ${result ? html`<section class="file__rules">
      <${SectionTitle} class="file__label">${FILE.rules}<//>
      ${result.rules.map((rule, k) => html`<${RuleRow} key=${rule.rule} rule=${rule} articles=${articles}
        open=${bandOf(rule.decision) !== 'ok' && k === result.rules.findIndex((r) => bandOf(r.decision) !== 'ok')}
        exchange=${exchanges[rule.rule]} SimilarTitle=${SimilarTitle} />`)}
    </section>` : null}

    ${result ? html`<section class="file__scope">
      <${SectionTitle} class="file__label">${FILE.scope}<//>
      <ul>
        ${skipped.map((s) => html`<li key=${s.rule}><strong>${ruleName(s)}</strong> ${plain(s.reason)}
          ${exchanges[s.rule] ? html`<${AnsweredQuestion} exchange=${exchanges[s.rule]} />` : null}</li>`)}
        <li>${FILE.video}</li>
        <li>${FILE.health}</li>
      </ul>
    </section>` : null}

    <footer class="file__foot">
      ${result ? html`<div class="file__footrow">
        <${Feedback} check=${check} />
        ${check.token ? html`<button class="textbtn" type="button" onClick=${copyLink}><${Icon} name="link" size=${16} />${FILE.shareLink}</button>` : null}
      </div>` : null}
      <p class="footline">${FOOTER}${result ? ` ${AI_NOTICE}` : ''}</p>
    </footer>
  </article>`;
}
