// MET-69: "?bellek" keeps checks in memory, and memory mode must behave like IndexedDB. A read
// hands back a copy, so a check that marks its own round in flight cannot read that round back as
// another tab's and send its very first request as a resume (409 `round_unknown`).
// Run in Node against the real lib.js and flow.js; tests/test_web_js.py calls this file.
import assert from 'node:assert/strict';

globalThis.location = { search: '?bellek' };

/* ---------- a fake /api/chat: one reply, or a request that never answers ---------- */
const posted = [];
let queue = [];
const PUBLISH = { decision: 'publish', result: { decision: 'publish', rules: [], scope: [], skipped: [] } };
globalThis.fetch = async (path, init) => {
  if (path !== '/api/chat') throw new Error(`unexpected fetch ${path}`);
  posted.push(JSON.parse(init.body));
  const next = queue.shift();
  if (next === 'timeout') {
    const aborted = new Error('The operation was aborted.');
    aborted.name = 'AbortError';
    throw aborted;
  }
  return { ok: true, status: 200, headers: { get: () => null }, json: async () => next };
};

const { store } = await import(new URL('../../web/assets/js/app/lib.js', import.meta.url));
const { createCheck, getFlow } = await import(new URL('../../web/assets/js/app/flow.js', import.meta.url));

/* ---------- 1. the memory store hands back a copy, like IndexedDB ---------- */
await store.put({ id: 'kopya', updated: 10, caption: 'Eski fiyat', inflight: null });
const read = await store.get('kopya');
read.caption = 'Yeni fiyat';
read.inflight = { requestId: 'kopya-0' };
const again = await store.get('kopya');
assert.notEqual(read, again, 'each read is its own copy');
assert.equal(again.caption, 'Eski fiyat', 'editing a record that was read must not change the stored one');
assert.equal(again.inflight, null, 'a round this run marked in flight must not already be saved');
const rows = await store.all();
rows.find((r) => r.id === 'kopya').caption = 'Başka fiyat';
assert.equal((await store.all()).find((r) => r.id === 'kopya').caption, 'Eski fiyat',
  'the history list is made of copies too');

/* ---------- 2. the first round of a brand-new check is not a resume ---------- */
queue = [PUBLISH];
const id = await createCheck({ caption: 'Yeni kokulu mumlar geldi', files: [] });
const flow = await getFlow(id);
flow.instant = true;                       // no waiting: the timers are pictures, not code
await flow.start();
assert.equal(posted.length, 1, 'one round');
assert.equal(posted[0].resume_only, undefined, 'a brand-new check must not ask the server to resume');
assert.equal(typeof posted[0].request_id, 'string', 'the round carries the id it saved');

/* ---------- 3. a round that never answered still resumes on retry ---------- */
queue = ['timeout', PUBLISH];
const second = await createCheck({ caption: 'İkinci kontrol', files: [] });
const retried = await getFlow(second);
retried.instant = true;
await retried.start();
assert.equal(retried.snapshot().status, 'error', 'the failed round is saved as an error');
await retried.retry();
assert.equal(posted.length, 3, 'the retry sent the round again');
assert.equal(posted[2].resume_only, true, 'the retry of a timed-out round resumes it');
assert.equal(posted[2].request_id, posted[1].request_id, 'and uses the id it already saved');

console.log('memory_store: 3 cases pass');
console.log('cases pass');
