// The chat flow's own test (MET-65): the open-question count on the result card, and the slow hint
// on a recheck. No browser and no build step: the modules are loaded the way the page loads them,
// with a fake `/api/chat` and a fake clock.
import assert from 'node:assert/strict';
import { setTimeout as realTimeout } from 'node:timers';

/* ---------- a clock the test moves by hand ---------- */
const timers = new Map();
let clock = 0, seq = 0;
globalThis.setTimeout = (fn, ms = 0) => {
  const id = ++seq;
  timers.set(id, { at: clock + ms, fn });
  return id;
};
globalThis.clearTimeout = (id) => { timers.delete(id); };
const flush = () => new Promise((resolve) => realTimeout(resolve, 0));

/** Move the clock to `now + ms`, running every timer that falls due, and let the promises settle. */
async function advance(ms) {
  const target = clock + ms;
  for (;;) {
    await flush();
    const due = [...timers]
      .filter(([, timer]) => timer.at <= target)
      .sort((a, b) => a[1].at - b[1].at)[0];
    if (!due) break;
    timers.delete(due[0]);
    clock = due[1].at;
    due[1].fn();
  }
  clock = target;
  await flush();
}

/* ---------- the page's globals: `location` at load, fetch for the API ---------- */
globalThis.location = { search: '' };
const calls = [];
let replies = [];
globalThis.fetch = async (path, options) => {
  calls.push({ path, body: options?.body ? JSON.parse(options.body) : null });
  const next = replies.shift();
  if (!next) throw new Error(`unexpected request: ${path}`);
  const reply = typeof next === 'function' ? await next() : next;
  return { ok: true, status: 200, headers: { get: () => null }, json: async () => reply };
};

const { CHAT } = await import('../../web/assets/js/app/copy.js');
const { createCheck, getFlow } = await import('../../web/assets/js/app/flow.js');

/* ---------- what the server says ---------- */
const rule = (name, question) => ({ rule: name, title: name, decision: 'escalate', question, articles: ['Madde 7'] });
const SPONSOR_Q = 'Bu gönderi için markayla anlaşman var mı?';
const PROOF_Q = 'Bu iddiayı destekleyen tarihli bir belgen var mı?';
// Two rules Reklara has a question about: the card promises two questions.
const TWO_OPEN = { decision: 'ask', token: 'token-1', result: { rules: [rule('ortulu_reklam', SPONSOR_Q), rule('ispat', PROOF_Q)] } };
// The same check after the answer: the sponsorship rule is settled, the proof one is still open.
const ONE_OPEN = { decision: 'ask', token: 'token-1', result: { rules: [rule('ortulu_reklam', SPONSOR_Q), rule('ispat', PROOF_Q), { rule: 'sunum', title: 'sunum', decision: 'publish', articles: [] }] } };

async function open(caption = 'Yeni kokulu mumlar geldi') {
  const id = await createCheck({ caption, files: [] });
  const flow = await getFlow(id);
  await flow.start();
  const card = () => flow.snapshot().thread.filter((m) => m.kind === 'result').pop();
  const lastProgress = () => flow.snapshot().thread.filter((m) => m.kind === 'progress').pop();
  return { flow, card, lastProgress };
}

/* ---------- 1. skipped questions leave no count behind ---------- */
{
  replies = [TWO_OPEN];
  const { flow, card } = await open();
  assert.equal(card().open, 2, 'a fresh card counts both questions');
  await flow.answer('Atla', 'skip');
  assert.equal(card().open, 1, 'the first skip leaves one question');
  await flow.answer('Atla', 'skip');
  assert.equal(card().open, 0, 'after both skips no question is open');
  assert.equal(flow.snapshot().status, 'done', 'the check is finished');
  assert.match(CHAT.ask(0), /Soru kalmadı/, 'a finished check says so instead of promising questions');
  assert.doesNotMatch(CHAT.ask(0), /sorum var/, 'the card must not promise a question it cannot ask');
}

/* ---------- 2. an answer and the recheck that follows keep the count honest ---------- */
{
  replies = [TWO_OPEN, ONE_OPEN];
  const { flow, card } = await open();
  const first = card().id;
  await flow.answer('Evet, bir anlaşmam var', 'text');
  const cards = flow.snapshot().thread.filter((m) => m.kind === 'result');
  assert.equal(cards.length, 2, 'the recheck added a card');
  assert.notEqual(card().id, first, 'the newest card is the one the chat shows');
  assert.equal(flow.snapshot().lastResult, card().id, 'the check keeps the newest card');
  assert.equal(card().open, 1, 'the new card counts the questions its own result leaves open');
}

/* ---------- 3. a recheck that runs long says so ---------- */
{
  let release;
  const slowReply = new Promise((resolve) => { release = resolve; });
  replies = [TWO_OPEN, () => slowReply];
  const { flow, lastProgress } = await open();
  const answering = flow.answer('Evet, bir anlaşmam var', 'text');
  await flush();
  assert.equal(lastProgress().recheck, true, 'the run after an answer is the one-line recheck');
  assert.equal(lastProgress().slow, false, 'no hint while it is still quick');
  await advance(20000);                 // SLOW_MS in flow.js
  assert.equal(lastProgress().slow, true, 'a recheck slower than SLOW_MS gets the hint');
  release(ONE_OPEN);
  await answering;
}

/* ---------- 4. an earlier card with nothing to count keeps its line whole ---------- */
assert.equal(CHAT.earlier(''), 'Önceki sonuç', 'no dangling colon');
assert.equal(CHAT.earlier('1 Düzelt'), 'Önceki sonuç: 1 Düzelt');

console.log('recheck_chat: 4 cases pass');
console.log('cases pass');
