// MET-61: what a settled rule keeps and what the newest round may still change, one case at a time.
// Run by tests/test_flow_recheck.py: `node tests/js/settled_rules.mjs <path to web/assets/js/app/flow.js>`.
import { pathToFileURL } from 'node:url';

globalThis.location = { search: '?bellek' };   // lib.js keeps checks in memory
// These cases go through keepSettled and one skip; a request here would be a mistake in the test.
globalThis.fetch = async (path) => { throw new Error(`unexpected fetch ${path}`); };

const flow = await import(pathToFileURL(process.argv[2]).href);

const fixOfRule = (caption, passes) => ({
  caption, changes: [], recheck: { decision: passes ? 'publish' : 'fix', passes, failed: [] },
});
const rule = (name, decision, extra = {}) => ({ rule: name, title: name, decision, ...extra });
const resultOf = (...rules) => ({ decision: 'escalate', rules, scope: rules.map((r) => r.rule), skipped: [] });
const pick = (merged) => ({
  band: merged.result.decision,
  scope: merged.result.scope,
  rules: merged.result.rules.map((r) => ({
    rule: r.rule, decision: r.decision, question: r.question ?? null, reason: r.review_reason ?? null,
    caption: r.fix?.caption ?? null, passes: r.fix?.recheck?.passes ?? null,
  })),
  skipped: (merged.result.skipped || []).map((s) => s.rule),
  settled: Object.fromEntries(Object.entries(merged.settled).map(([name, r]) => [name, r.decision])),
});

const id = await flow.createCheck({ caption: '', files: [] });
const f = await flow.getFlow(id);
const reset = (asked, settled, result = null) => {
  f.check.asked = asked;
  f.check.settled = settled;
  f.check.result = result;
  f.check.pending = null;
};

// An answered rule that comes back "Düzelt": the worsening is shown, and the rule stays there.
reset({}, { sunum: rule('sunum', 'publish', { question: 'Dipnot telefonda okunur mu?' }) });
const worse = pick(f.keepSettled(resultOf(rule('sunum', 'fix', { fix: fixOfRule('Dipnotu büyütün', false) }))));

// A rule already at "Düzelt": the newest caption and recheck, the question that was asked.
reset({}, {
  indirim_fiyat: rule('indirim_fiyat', 'fix', {
    question: 'İndirimden önceki fiyat kaç TL?', review_reason: 'İndirimden önceki fiyat kaç TL?',
    fix: fixOfRule('Eski metin', false),
  }),
});
const freshMerged = f.keepSettled(resultOf(
  rule('indirim_fiyat', 'fix', { question: 'Fiyat geçmişini gösteren bir belgen var mı?', fix: fixOfRule('Yeni metin', true) }),
));
const fresh = pick(freshMerged);
// The newest caption is the one the settled map keeps too, not just the one shown.
const freshStored = freshMerged.settled.indirim_fiyat?.fix?.caption ?? null;

// A skip, then a recheck that would ask something else: the rule keeps the question it was skipped on.
reset({}, {}, resultOf(rule('ispat', 'escalate', { question: 'İddiayı destekleyen bir belgen var mı?' })));
f.check.status = 'asking';
f.check.pending = { id: 'q1', kind: 'rule', rule: 'ispat', name: 'ispat', text: 'İddiayı destekleyen bir belgen var mı?', input: 'text' };
await f.answer('Atla', 'skip');
const afterSkip = {
  settled: f.check.settled.ispat?.decision ?? null,
  asked: f.check.asked.ispat ?? null,
  pending: f.check.pending?.rule ?? null,
};
const skip = pick(f.keepSettled(resultOf(rule('ispat', 'escalate', { question: 'Başka bir soru?' }))));

// A settled rule the server skips on a later round stays shown: an answer stays answered.
reset({}, { ispat: rule('ispat', 'escalate', { question: 'Belgen var mı?' }) });
const missing = pick(f.keepSettled({
  decision: 'publish', rules: [rule('sunum', 'publish')], scope: ['sunum'],
  skipped: [{ rule: 'ispat', reason: 'zaten yanıtlandı' }],
}));

// A check saved by MET-57 stores `{question, answer}` instead of the question alone.
reset({ ortulu_reklam: { question: 'Marka anlaşması kapsamında mı?', answer: 'Evet' } }, {});
const objectShape = pick(f.keepSettled(resultOf(
  rule('ortulu_reklam', 'escalate', { question: 'Yeni soru?', review_reason: 'Yeni soru?' }),
)));

// The object shape without a question falls back to what the server sent, and settles nothing.
reset({ sunum: { answer: 'Evet' } }, {});
const noQuestion = pick(f.keepSettled(resultOf(rule('sunum', 'escalate', { question: 'Sunucunun sorusu?' }))));

// A check saved before this change stores `true` in `asked`: the question is in the thread.
reset({ sunum: true }, {});
f.check.thread = [
  { id: 'm1', kind: 'question', q: { rule: 'sunum', text: 'Dipnot telefonda okunur mu?' } },
  { id: 'm2', kind: 'answer', text: 'Evet' },
];
const oldAsked = pick(f.keepSettled(resultOf(
  rule('sunum', 'escalate', { question: 'Yeni soru?', review_reason: 'Yeni soru?' }),
)));

// The same `true` with no question for that rule in the thread: as before, the server's question.
reset({ sunum: true }, {});
f.check.thread = [{ id: 'm1', kind: 'question', q: { rule: 'ispat', text: 'Başka bir kuralın sorusu?' } }];
const oldNoQuestion = pick(f.keepSettled(resultOf(rule('sunum', 'escalate', { question: 'Sunucunun sorusu?' }))));

// Pure: two calls on one fixture give the same answer and leave the check alone.
reset({ sunum: true }, { ispat: rule('ispat', 'escalate', { question: 'Belgen var mı?' }) });
f.check.thread = [{ id: 'm1', kind: 'question', q: { rule: 'sunum', text: 'Dipnot telefonda okunur mu?' } }];
const fixture = resultOf(
  rule('sunum', 'fix', { fix: fixOfRule('Dipnotu büyütün', false) }),
  rule('indirim_fiyat', 'fix', { fix: fixOfRule('Fiyatı yazın', true) }),
  rule('ispat', 'escalate', { question: 'Belgen var mı?' }),
);
const stateOf = () => JSON.stringify({
  asked: f.check.asked, settled: f.check.settled, result: f.check.result, thread: f.check.thread,
  pending: f.check.pending,
});
const stateBefore = stateOf();
const once = f.keepSettled(fixture);
const twice = f.keepSettled(fixture);
const pure = { equal: JSON.stringify(once) === JSON.stringify(twice), unchanged: stateOf() === stateBefore };

console.log(JSON.stringify({
  worse, fresh, freshStored, afterSkip, skip, missing, objectShape, noQuestion, oldAsked, oldNoQuestion, pure,
}));
