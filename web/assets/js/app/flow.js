// One check from the first message to the last: what to ask, when to call the server, what to say.
// A check is a plain record (kept in IndexedDB); a Flow moves it forward and tells the views.
import { ANSWER_ERRORS, ANSWER_UNREADABLE, CHAT, QUESTION, QUESTION_WHY, RECHECK_STEPS, tl } from './copy.js';
import {
  ApiError, api, countBands, example, fixOf, makeThumb, overallBand, ruleName, ruleQuestion, sleep, sponsorCue, store,
  toUpload, uid,
} from './lib.js';

const STEP_MS = 1900;       // a real check takes about 10 s: five steps of about 2 s
const DEMO_STEP_MS = 900;   // recorded examples play faster
const TYPING_MS = 1800;     // an answer to a question usually comes back sooner than this
const SLOW_MS = 20000;
// Leave a margin inside the server's ten-minute replay window.
const RESUME_MS = 9 * 60 * 1000;
const flows = new Map();

export const demoId = (exampleId) => `ornek-${exampleId}`;

function blank(fields) {
  const now = Date.now();
  return {
    id: uid(), created: now, updated: now, caption: '', images: [], thumb: '', account: '',
    demo: null, round: 0, sponsor: false,
    form: { discount: null, evidence: {}, sponsorship_confirmed: null, brand: '' },
    thread: [], pending: null, asked: {}, settled: {}, flags: {},
    result: null, token: null, decision: null, band: null, status: 'new', error: null,
    ...fields,
  };
}

/** A new check from what the seller added. `files` are image Blobs. */
export async function createCheck({ caption, files }) {
  const images = files.map((blob) => ({ blob, name: blob.name || '' }));
  let thumb = '';
  if (images[0]) thumb = await makeThumb(images[0].blob);   // rejects when the file is not an image
  const check = blank({ caption: caption.trim(), images, thumb });
  await store.put(check);
  return check.id;
}

/** A recorded example as a fresh check. It always starts from the beginning. */
export async function createDemo(exampleId) {
  const ex = await example(exampleId);
  if (!ex) throw new ApiError('missing');
  const id = demoId(ex.id);
  forget(id);
  const check = blank({
    id, caption: ex.caption, images: [{ url: ex.image, alt: ex.alt }], thumb: ex.image.replace(/\.jpg$/, '-s.jpg'),
    account: ex.account, demo: ex.id, sponsor: Boolean(ex.sponsor),
    form: { discount: null, evidence: {}, sponsorship_confirmed: null, brand: ex.brand || '' },
  });
  await store.put(check);
  return id;
}

export async function getFlow(id) {
  if (flows.has(id)) return flows.get(id);
  let check = await store.get(id);
  if (!check && id.startsWith('ornek-')) {
    await createDemo(id.slice(6));
    check = await store.get(id);
  }
  if (!check) throw new ApiError('missing');
  const flow = new Flow(check);
  flows.set(id, flow);
  return flow;
}

/** Stop a check for good: a request still on its way must not write the record back. */
export function forget(id) {
  flows.get(id)?.kill();
  flows.delete(id);
}
export function forgetAll() {
  flows.forEach((flow) => flow.kill());
  flows.clear();
}

/**
 * The question this check asked for a rule. This branch stores a plain string; a check saved by
 * MET-57 holds `{question, answer}` instead, and either shape has to read back as the question.
 * A check saved before this branch stores `true`: the question was only written to the thread, so
 * the last question asked for that rule is the one to read back.
 */
function askedQuestion(c, rule) {
  const stored = c.asked[rule];
  if (typeof stored === 'string') return stored;
  if (stored && typeof stored === 'object' && typeof stored.question === 'string') return stored.question;
  if (stored !== true) return null;
  return c.thread.findLast((m) => m.kind === 'question' && m.q?.rule === rule)?.q.text ?? null;
}

class Flow {
  constructor(check) {
    this.check = check;
    this.listeners = new Set();
    this.instant = false;
    this.timers = [];
    this.dead = false;
    // A finished checklist stays open only in the visit that watched it run.
    check.thread = check.thread.map((m) => (m.kind === 'progress' && m.open ? { ...m, open: false } : m));
    // Resume a recent interrupted request using its saved ID. Older checks need an explicit restart.
    const stranded = check.status === 'new' && check.thread.length > 0;
    if (check.status === 'checking' || stranded) {
      check.thread = check.thread.filter((m) => m.kind !== 'progress' || m.state === 'done');
      if (check.inflight?.requestId && Date.now() - check.inflight.startedAt < RESUME_MS) {
        this.interrupted = true;
        return;
      }
      check.status = 'error';
      check.pending = null;
      check.error = { code: 'round_unknown', retry: check.inflight || {} };
      check.thread.push({ id: uid(), t: Date.now(), who: 'rk', kind: 'error', code: 'round_unknown' });
    }
  }

  subscribe(fn) { this.listeners.add(fn); return () => this.listeners.delete(fn); }
  /** The record as the views get it: a copy, so a render never sees a half-made change. */
  snapshot() { return { ...this.check }; }
  emit() {
    if (this.dead) return;
    const copy = this.snapshot();
    this.listeners.forEach((fn) => fn(copy));
  }
  async save() {
    if (this.dead) return;
    this.check.updated = Date.now();
    this.emit();
    if (!this.frozen) await store.put(this.check);
  }
  kill() { this.dead = true; this.clearTimers(); this.listeners.clear(); }

  say(message) {
    const full = { id: uid(), t: Date.now(), ...message };
    this.check.thread = [...this.check.thread, full];
    return full.id;
  }
  patch(id, fields) {
    this.check.thread = this.check.thread.map((m) => (m.id === id ? { ...m, ...fields } : m));
  }
  drop(id) { this.check.thread = this.check.thread.filter((m) => m.id !== id); }
  ask(q) { q.id = uid(); this.say({ who: 'rk', kind: 'question', q }); this.check.pending = q; this.check.status = 'asking'; }
  clearTimers() { this.timers.forEach(clearTimeout); this.timers = []; }

  async start() {
    const c = this.check;
    if (this.interrupted) {
      this.interrupted = false;
      return this.run({ ...c.inflight, resumeOnly: true });
    }
    if (c.thread.length) return;
    this.say({ who: 'me', kind: 'post' });
    const cue = c.demo ? (c.sponsor ? { brand: c.form.brand } : null) : sponsorCue(c.caption);
    if (cue) {
      c.form.brand = cue.brand;
      this.ask({ kind: 'sponsor', text: CHAT.sponsor(cue.brand), why: CHAT.sponsorWhy, suggest: c.demo ? ['yes'] : null, locked: true });
      return this.save();
    }
    return this.run();
  }

  async payload(replyTo, answer) {
    const c = this.check;
    if (!this.uploads) this.uploads = await Promise.all(c.images.filter((i) => i.blob).map((i) => toUpload(i.blob)));
    const body = { caption: c.caption, images_b64: this.uploads, discount: c.form.discount };
    if (Object.keys(c.form.evidence).length) body.evidence = c.form.evidence;
    if (c.form.sponsorship_confirmed !== null) body.sponsorship_confirmed = c.form.sponsorship_confirmed;
    if (c.form.brand && c.form.sponsorship_confirmed) body.brand = c.form.brand;
    if (replyTo) { body.reply_to = replyTo; body.answer = answer; }
    return body;
  }

  async demoRound() {
    const c = this.check;
    const ex = await example(c.demo);
    const round = ex.rounds[c.round];
    if (!round) throw new ApiError('server');
    c.round += 1;
    const hasResult = Boolean(round.reply.result);
    if (!this.instant) await sleep(hasResult ? DEMO_STEP_MS * 5 + 500 : 650);
    const reply = JSON.parse(JSON.stringify(round.reply));
    if (hasResult) reply.token = demoId(c.demo);
    reply.next = ex.rounds[c.round]?.answer || null;
    return reply;
  }

  async run({ replyTo, answer, requestId, startedAt = Date.now(), resumeOnly = false } = {}) {
    const c = this.check;
    c.status = 'checking';
    c.error = null;
    c.pending = null;
    c.inflight = { replyTo, answer, requestId, startedAt };
    const started = Date.now();
    // A question round answers at once; a check takes seconds. Start with three dots, and show the
    // checklist when the answer does not come back quickly.
    const demoResult = c.demo && this.demoWillCheck;
    // A run after a result, with no discount answer, is the recheck after a rule answer (or its retry).
    const recheck = Boolean(c.result) && !replyTo;
    const last = recheck ? RECHECK_STEPS.length - 1 : 4;
    const pid = this.say({
      who: 'rk', kind: 'progress', state: demoResult || recheck ? 'steps' : 'typing', step: 0, slow: false, recheck,
    });
    this.emit();
    if (this.frozen) { this.patch(pid, { state: 'steps', step: 2 }); this.emit(); return; }
    const stepMs = c.demo ? DEMO_STEP_MS : STEP_MS;
    const tick = (step) => {
      this.patch(pid, { state: 'steps', step });
      this.emit();
      if (step < last) this.timers.push(setTimeout(() => tick(step + 1), stepMs));
    };
    if (!this.instant && recheck) this.timers.push(setTimeout(() => tick(1), stepMs));
    else if (!this.instant) this.timers.push(setTimeout(() => tick(demoResult ? 1 : 0), demoResult ? stepMs : replyTo ? TYPING_MS : 1100));
    // A recheck comes back sooner, but it can wait too: the same hint is promised for it.
    if (!this.instant) this.timers.push(setTimeout(() => { this.patch(pid, { slow: true }); this.emit(); }, SLOW_MS));
    const send = async () => {
      // A second tab may be waiting on the same check. Use the saved reply if the first tab
      // finished while we were waiting, including when its user already answered another question.
      const saved = await store.get(c.id);
      if (this.dead) return;
      if ((saved?.requestRound || 0) > (c.requestRound || 0)) {
        this.clearTimers();
        this.check = saved;
        this.emit();
        return;
      }
      if (!requestId) {
        // The same saved round and answers still derive the same ID if the first tab closed.
        c.inflight.requestId = `${c.id}-${c.requestRound || 0}`;
        // A LAN HTTP preview may lack Web Crypto. The server also verifies the actual inputs.
        if (globalThis.crypto?.subtle) {
          const state = JSON.stringify([c.form, replyTo, answer]);
          const digest = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(state));
          const hash = Array.from(new Uint8Array(digest).slice(0, 16), (byte) => byte.toString(16).padStart(2, '0')).join('');
          c.inflight.requestId += `-${hash}`;
        }
        if (saved?.inflight?.requestId === c.inflight.requestId) {
          resumeOnly = true;
          c.inflight.startedAt = saved.inflight.startedAt;
        }
      }
      const body = await this.payload(replyTo, answer);
      if (resumeOnly && Date.now() - c.inflight.startedAt >= RESUME_MS) throw new ApiError('round_unknown');
      await this.save();
      if (this.dead) return;
      const reply = await api.chat({ ...body, request_id: c.inflight.requestId, ...(resumeOnly ? { resume_only: true } : {}) });
      return receive(reply);
    };
    const receive = async (reply) => {
      if (this.dead) return;
      this.clearTimers();
      if (reply.result) {
        // A recorded example plays faster than the check it records, so carry the real time.
        const recorded = reply.latency_ms >= 1000 ? reply.latency_ms : 0;
        const seconds = Math.max(1, Math.round((recorded || Date.now() - started) / 1000));
        this.patch(pid, { state: 'done', step: last + 1, seconds, open: !this.instant });
      } else this.drop(pid);
      if (!c.demo) c.requestRound = (c.requestRound || 0) + 1;
      c.inflight = null;
      await this.handle(reply);
    };
    const fail = async (err) => {
      if (this.dead) return;
      this.clearTimers();
      this.drop(pid);
      c.status = 'error';
      c.error = { code: err.code || 'server', retry: c.inflight || { replyTo, answer }, retryAfter: err.retryAfter || 0 };
      this.say({ who: 'rk', kind: 'error', code: c.error.code });
      await this.save();
    };
    if (c.demo) {
      await this.demoRound().then(receive).catch(fail);
    } else if (navigator.locks) {
      await navigator.locks.request(`reklara-check-${c.id}`, () => send().catch(fail));
    } else {
      await send().catch(fail);
    }
  }

  async handle(reply) {
    const c = this.check;
    if (reply.discount !== undefined) c.form.discount = reply.discount;
    if (reply.question) {
      const field = reply.question.field;
      const known = QUESTION[field] || {};
      // "Bir sayı yazın. İndirimden önceki fiyat kaç TL?": the server could not read the answer.
      const trouble = (reply.text || '').replace(reply.question.text, '').trim();
      let error = '';
      if (trouble) error = (ANSWER_ERRORS.find(([re]) => re.test(trouble)) || [null, ANSWER_UNREADABLE])[1];
      if (!c.flags.facts) { c.flags.facts = true; this.say({ who: 'rk', kind: 'text', text: CHAT.needsFacts }); }
      let suggest = null;
      if (c.demo) suggest = reply.next ? [reply.next] : null;
      else if (field === 'lowest_price_10d' && c.form.discount?.price_before) suggest = [tl(c.form.discount.price_before)];
      else if (field === 'excluded') suggest = ['Yok'];
      // The next round of a recorded example runs the check when no question follows it.
      if (c.demo) {
        const ex = await example(c.demo);
        this.demoWillCheck = Boolean(ex.rounds[c.round]?.reply.result);
      }
      this.ask({
        kind: 'discount', field, text: known.text || reply.question.text, why: QUESTION_WHY[field] || '',
        hint: known.hint || '', input: known.input || 'text', error, suggest, locked: Boolean(c.demo),
      });
      return this.save();
    }
    if (reply.result) {
      const merged = this.keepSettled(reply.result);
      const result = merged.result;
      c.result = result;
      c.settled = merged.settled;
      c.token = reply.token || c.token;
      c.decision = result.decision;
      c.band = overallBand(result);
      const counts = countBands(result);
      // What the card says depends on what the Dosya can show: a corrected caption, a question, or neither.
      let note = c.band;
      if (!counts.fix && !counts.ask && !counts.ok) note = 'unsure';
      else if (c.band === 'fix' && !fixOf(result)) note = 'fixNoCaption';
      else if (c.band === 'ask' && !this.openRule()) note = 'askNoQuestion';
      // The newest result message is the card: an answer can change its count without a new one.
      c.lastResult = this.say({ who: 'rk', kind: 'result', band: c.band, note, counts, open: this.openRules().length });
      return this.nextRuleQuestion();
    }
    // Neither a question nor a result: there was nothing to check.
    this.say({ who: 'rk', kind: 'text', text: CHAT.nothing });
    c.status = 'done';
    return this.save();
  }

  /**
   * Every round reviews all rules again, so a rule the seller already answered could come back with
   * another band and a new question (MET-61). An answer settles its rule for the rest of the check:
   * the rule keeps the band, the reason and the question it had when the seller answered, so the
   * same question is not asked twice and a later round cannot take the answer back — a flip between
   * "Bulgu yok" and "Kontrol et" stays hidden. Two things still come from the newest round: a rule
   * that is still at "Düzelt" takes the newest suggested caption and recheck, because the caption
   * may have been edited since; and a rule that comes back worse than it was settled — now at
   * "Düzelt" — is shown as it is, and settles again at that band. A rule the newest round no longer
   * reviews, because the server skips it, stays in the list at its settled band.
   *
   * Pure: it returns the rules to show and the settled map to keep, and leaves the check alone.
   */
  keepSettled(result) {
    const c = this.check;
    const settled = { ...(c.settled || {}) };
    const seen = new Set();
    const rules = (result.rules || []).map((r) => {
      seen.add(r.rule);
      const before = settled[r.rule];
      if (!before) {
        const asked = askedQuestion(c, r.rule);
        if (!asked) return r;
        const kept = { ...r, question: asked };
        if (r.review_reason && r.review_reason === r.question) kept.review_reason = asked;
        settled[r.rule] = kept;
        return kept;
      }
      // A worsening is a real finding: the seller sees the new band, and it holds from now on.
      if (r.decision === 'fix' && before.decision !== 'fix') {
        settled[r.rule] = r;
        return r;
      }
      // Still "Düzelt": the fix the seller has to act on is the newest one, and it stays the one
      // a later round shows.
      if (r.decision === 'fix' && before.decision === 'fix' && r.fix) {
        const newest = { ...before, fix: r.fix };
        settled[r.rule] = newest;
        return newest;
      }
      return before;
    });
    // A rule can leave `rules` between rounds: the server skips it once it has an answer. It stays
    // shown with the band and the question it was settled with — an answer stays answered.
    for (const [rule, r] of Object.entries(settled)) if (!seen.has(rule)) rules.push(r);
    const severity = { publish: 0, escalate: 1, fix: 2 };
    const decision = rules.reduce((d, r) => (severity[r.decision] > severity[d] ? r.decision : d), 'publish');
    return {
      settled,
      result: {
        ...result, rules, scope: rules.map((r) => r.rule),
        decision: rules.length ? decision : result.decision,
        skipped: (result.skipped || []).filter((s) => !settled[s.rule]),
      },
    };
  }

  /** The next rule Reklara has a real question about. A reason that is not a question is not asked. */
  openRules() {
    const c = this.check;
    return (c.result?.rules || []).filter((r) => r.decision === 'escalate' && !c.asked[r.rule] && ruleQuestion(r));
  }
  openRule() { return this.openRules()[0] || null; }

  /** The result message the chat shows as a card. A check saved before `lastResult` still has one. */
  resultCard() {
    const c = this.check;
    if (c.lastResult) return c.lastResult;
    const results = c.thread.filter((m) => m.kind === 'result');
    return results.length ? results[results.length - 1].id : null;
  }

  nextRuleQuestion() {
    const c = this.check;
    // A skip, or an answer to a recorded example, closes a question without a new result:
    // the card's count follows the questions that are left.
    const card = this.resultCard();
    if (card) this.patch(card, { open: this.openRules().length });
    const rule = this.openRule();
    if (rule) {
      const context = rule.question_kind === 'sponsorship_context';
      this.ask({ kind: 'rule', rule: rule.rule, name: ruleName(rule), text: ruleQuestion(rule), input: 'text',
        context, locked: context });
    } else {
      c.pending = null;
      c.status = 'done';
    }
    return this.save();
  }

  /** The seller's reply to the open question. `how`: 'text', 'yes', 'no', 'skip' or 'unknown'. */
  async answer(text, how = 'text', questionId = this.check.pending?.id) {
    const c = this.check;
    const q = c.pending;
    if (!q || q.id !== questionId || c.status === 'checking') return;
    this.say({ who: 'me', kind: 'answer', text, questionId: q.id });
    c.pending = null;
    if (q.kind === 'sponsor') {
      c.form.sponsorship_confirmed = how === 'yes';
      if (how !== 'yes') c.form.brand = '';
      if (c.demo) { const ex = await example(c.demo); this.demoWillCheck = Boolean(ex.rounds[c.round]?.reply.result); }
      return this.run();
    }
    if (q.kind === 'discount') return this.run({ replyTo: q.field, answer: text });
    c.asked = { ...c.asked, [q.rule]: q.text };   // the question asked, as a plain string: a settled rule keeps it
    if (how === 'skip' || how === 'unknown') {
      // Not answered, so not checked again: the rule stays as it is.
      const now = (c.result?.rules || []).find((r) => r.rule === q.rule);
      if (now) c.settled = { ...(c.settled || {}), [q.rule]: now };
      this.say({ who: 'rk', kind: 'text', text: CHAT.skipped });
      return this.nextRuleQuestion();
    }
    if (q.context) {
      c.form.sponsorship_confirmed = how === 'yes';
      if (how !== 'yes') c.form.brand = '';
    } else {
      c.form.evidence = { ...c.form.evidence, [q.rule]: text };
    }
    if (c.demo) {
      this.say({ who: 'rk', kind: 'text', text: CHAT.demoAnswer });
      return this.nextRuleQuestion();
    }
    return this.run();
  }

  /** Try the failed step again. */
  async retry() {
    const c = this.check;
    if (c.status !== 'error') return;
    const again = c.error?.retry || {};
    const resumeOnly = Boolean(again.requestId) && ['timeout', 'offline', 'server'].includes(c.error?.code);
    c.thread = c.thread.filter((m) => m.kind !== 'error');
    if (!c.thread.length) return this.start();
    if (c.error?.code === 'round_failed') {
      return this.run({ ...again, requestId: `${c.id}-${uid()}`, startedAt: Date.now() });
    }
    return this.run({ ...again, startedAt: resumeOnly ? again.startedAt : Date.now(), resumeOnly });
  }

  /**
   * Jump to a state without waiting, for screenshots and the jury:
   * 'soru' (first question), 'soruN', 'ilerleme' (checklist running), 'sonuc' (result), 'bitti'.
   * Only recorded examples can do this.
   */
  async jump(stage) {
    const c = this.check;
    if (!c.demo || !stage) return;
    this.instant = true;
    const wanted = /^soru(\d+)$/.exec(stage);
    const stopAt = stage === 'soru' ? 1 : wanted ? Number(wanted[1]) : 0;
    let questions = 0;
    await this.start();
    for (let guard = 0; guard < 20; guard++) {
      const q = this.check.pending;
      if (!q) break;
      if (q.kind !== 'rule') questions += 1;
      if (stopAt && questions >= stopAt) break;
      if (q.kind === 'rule' && stage !== 'bitti') break;
      const ex = await example(c.demo);
      if (stage === 'ilerleme' && ex.rounds[this.check.round]?.reply.result) this.frozen = true;
      if (q.kind === 'sponsor') await this.answer('Evet', 'yes');
      else if (q.kind === 'discount') await this.answer(q.suggest?.[0] || '', 'text');
      else await this.answer('Atla', 'skip');
      if (this.frozen) break;
    }
    this.instant = false;
    // A checklist stopped half-way is a picture, not a check: the next visit starts from the record.
    if (this.frozen) flows.delete(c.id);
  }

  /** Show an error state without a failed request (design review). */
  preview(code) {
    this.say({ who: 'rk', kind: 'error', code });
    this.check.status = 'error';
    this.check.pending = null;
    this.check.error = { code, retryAfter: code === 'rate_limited' ? 1500 : 0 };
    this.frozen = true;
    flows.delete(this.check.id);
    this.emit();
  }
}

/** A result opened from its link: the stored reply as a read-only check. */
export async function loadShared(token) {
  if (token.startsWith('ornek-')) {
    const ex = await example(token.slice(6));
    if (!ex) throw new ApiError('gone');
    const reply = ex.rounds[ex.rounds.length - 1].reply;
    return blank({
      id: token, caption: ex.caption, images: [{ url: ex.image, alt: ex.alt }], account: ex.account, demo: ex.id,
      result: reply.result, token, decision: reply.decision, band: overallBand(reply.result), status: 'done', shared: true,
    });
  }
  const item = await api.result(token);
  const reply = item.reply || {};
  if (!reply.result) throw new ApiError('gone');
  return blank({
    id: token, caption: item.caption || '', created: (item.created || 0) * 1000 || Date.now(),
    hasImages: item.has_images,
    result: reply.result, token, decision: reply.decision, band: overallBand(reply.result), status: 'done', shared: true,
  });
}
