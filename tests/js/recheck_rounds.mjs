// MET-61: four rounds of an image-only check against a fake /api/chat (no model, no network).
// Run by tests/test_flow_recheck.py: `node tests/js/recheck_rounds.mjs <path to web/assets/js/app/flow.js>`.
import { pathToFileURL } from 'node:url';

globalThis.location = { search: '?bellek' };   // lib.js keeps checks in memory
const Q = {
  ortulu_reklam: 'Bu paylaşımı bir markayla ticari ilişki kapsamında mı yapıyorsun?',
  indirim_fiyat: 'İndirimden önceki fiyatı ve kampanya tarihlerini yazar mısın?',
  sunum: 'Görseldeki dipnot yazıları telefonda rahat okunur mu?',
  ispat: 'İddiayı destekleyen bir belgen var mı?',
};
const NEW_Q = {   // what a fresh review asks once another rule's answer has changed the prompt
  ortulu_reklam: 'Bu paylaşım kendi hesabınızdan mı yoksa bir etkileyici hesabından mı yapıldı?',
  indirim_fiyat: 'Fiyat geçmişini gösteren bir belgen var mı?',
};
const escalate = (rule, question) => ({ rule, title: rule, decision: 'escalate', question, review_reason: question });
const requests = [];
// Like the live reviewer: every rule is reviewed again each round, and the answers so far change the prompt.
function fakeChat(body) {
  const ev = body.evidence || {};
  const rules = Object.keys(Q).map((rule) => {
    if (rule === 'ortulu_reklam' && ev.ortulu_reklam && !ev.sunum) return { rule, title: rule, decision: 'publish' };
    if (NEW_Q[rule] && ev[rule]) return escalate(rule, NEW_Q[rule]);   // answered, yet flips or asks anew
    if (rule === 'ortulu_reklam' && ev.sunum) return escalate(rule, NEW_Q[rule]);
    if (ev[rule]) return { rule, title: rule, decision: 'publish' };
    return escalate(rule, Q[rule]);
  });
  return { text: '', decision: 'escalate', question: null, result: { decision: 'escalate', rules, scope: Object.keys(Q), skipped: [] }, discount: null, token: `t${requests.length}` };
}
globalThis.fetch = async (path, init) => {
  if (path !== '/api/chat') throw new Error(`unexpected fetch ${path}`);
  const body = JSON.parse(init.body);
  requests.push(body);
  return { ok: true, status: 200, json: async () => fakeChat(body) };
};

const flow = await import(pathToFileURL(process.argv[2]).href);
const id = await flow.createCheck({ caption: '', files: [] });
const f = await flow.getFlow(id);
f.instant = true;
const asked = [];
const rounds = [];
const note = () => {
  const c = f.check;
  if (c.pending?.kind === 'rule') asked.push({ rule: c.pending.rule, text: c.pending.text });
  rounds.push(Object.fromEntries(c.result.rules.map((r) => [r.rule, { decision: r.decision, question: r.question || '' }])));
};
await f.start(); note();
for (const reply of ['Hayır', 'Son 10 günde en düşük 4.999 TL, kampanya 6-13 Aralık', 'Hayır']) {
  await f.answer(reply, reply === 'Hayır' ? 'no' : 'text');
  note();
}
console.log(JSON.stringify({ requests: requests.map((b) => ({ evidence: b.evidence || {} })), asked, rounds, band: f.check.band }));
