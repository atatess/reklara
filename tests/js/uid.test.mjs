// A check id must always be 13 base36 characters: /kontrol/<id> serves the app only for one, so a
// short id means a reload or a bookmark lands on the 404 page.
// Run in Node against the real lib.js; tests/test_web_js.py calls this file.
import assert from 'node:assert/strict';

globalThis.location = new URL('https://reklara.test/');

const { uid } = await import(new URL('../../web/assets/js/app/lib.js', import.meta.url));

const RUNS = 5000;
let shortest = Infinity;
let longest = 0;
for (let i = 0; i < RUNS; i++) {
  const id = uid();
  shortest = Math.min(shortest, id.length);
  longest = Math.max(longest, id.length);
  assert.match(id, /^[a-z0-9]{13}$/, `not a 13-character id: ${JSON.stringify(id)}`);
}

console.log(`\n${RUNS} ids, ${shortest}-${longest} characters`);
console.log('cases pass');
