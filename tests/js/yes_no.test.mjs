// isYesNo picks the Evet/Hayır quick replies, so a wrong answer hides the buttons a question needs.
// Run in Node against the real lib.js; tests/test_web_js.py calls this file.
globalThis.location = new URL('https://reklara.test/');

const { isYesNo } = await import(new URL('../../web/assets/js/app/lib.js', import.meta.url));

const CASES = [
  [true, 'Bu paylaşım bir iş birliği mi?'],
  [true, 'Paylaşımdaki iddiayı destekleyen bir belgen var mı (test raporu, sertifika, satış verisi)?'],
  [true, 'Bu paylaşım için bir markadan ücret, hediye ürün ya da indirim kodu aldın mı?'],
  [true, 'Görseldeki dipnot yazıları telefonda rahat okunuyor mu?'],
  [true, 'Paylaşımda tüketiciyi yanıltabilecek bir eksik ya da abartı olmadığından emin misin?'],
  [true, 'Ürün yerli üretim midir?'],
  [true, 'BU BİR İŞ BİRLİĞİ Mİ?'],
  // Past-tense questions are still yes/no.
  [true, 'Bunu önceden biliyor muydun?'],
  [true, 'Kampanya bitmiş miydi?'],
  // Only a whole question particle counts: a word that starts with mi/mü is not a second one.
  [true, 'Ürün müşteriye ulaştı mı?'],
  [true, 'Bu indirim mümkün mü?'],
  [true, 'Kampanya miktarı sınırlı mı?'],
  [true, 'Mutlaka belirtmen gerekiyor mu?'],

  [false, 'İndirimden önceki fiyatı ve kampanyanın başlangıç ve bitiş tarihlerini yazar mısın?'],
  [false, 'İndirimden hemen önce bu ürünü kaça satıyordun?'],
  [false, 'Kampanya ne zaman bitiyor?'],
  [false, 'Hangi tarihlerde geçerli?'],
  [false, 'Fiyatı paylaşır mısınız?'],
  // Two options in one sentence: Evet or Hayır cannot answer it.
  [false, 'Ürünü sen mi satın aldın yoksa marka mı gönderdi?'],
  [false, 'Hangisi geçerli, indirimli mi normal mi?'],
];

let failed = 0;
for (const [expected, text] of CASES) {
  const got = isYesNo(text);
  const ok = got === expected;
  if (!ok) failed++;
  console.log(`${ok ? 'ok  ' : 'FAIL'}  yes/no=${String(expected).padEnd(5)} got=${String(got).padEnd(5)}  ${text}`);
}
console.log(`\n${CASES.length - failed}/${CASES.length} cases pass`);
if (failed) process.exit(1);
