// Every sentence the app says, in one place. Address form is "sen".
// Fixed phrases (do not reword): the three band names, FOOTER and AI_NOTICE.

export const FOOTER = 'Bu bir ön kontroldür, hukuki görüş değildir.';
export const AI_NOTICE = 'Yapay zekâ ile hazırlanan ön kontrol önerisidir.';
export const INSTAGRAM = 'https://www.instagram.com/';
export const IG_HANDLE = '@reklara.demo';

export const BAND = {
  fix: { name: 'Düzelt', tip: 'Bir kurala takılabilecek yeri ve düzeltme önerisini gör.' },
  ask: { name: 'Kontrol et', tip: 'Bu kuralı değerlendirmek için hangi bilginin eksik olduğunu gör.' },
  ok: { name: 'Bulgu yok', tip: 'Kontrol edilen bu kuralla ilgili bir sorun bulunmadı.' },
};
export const DECISION_BAND = { fix: 'fix', escalate: 'ask', publish: 'ok' };

// Seller-facing names of the rule families (the official title is shown next to them).
export const RULE_NAME = {
  ortulu_reklam: 'Reklam ve iş birliği',
  indirim_fiyat: 'Fiyat ve indirim bilgisi',
  ispat: 'Kanıt isteyen ürün iddiaları',
  sunum: 'Dipnotlar ve kampanya koşulları',
  genel: 'Gönderinin verdiği genel izlenim',
  haksiz_uygulama: 'Haksız ticari uygulamalar',
};

// The first step depends on what the seller sent: see `progressSteps`.
export const PROGRESS = [
  'Görseline bakıyorum',
  'Açıklamanı okuyorum',
  'İlgili maddeleri kontrol ediyorum',
  'Benzer Kurul kararlarını arıyorum',
  'Sonucu hazırlıyorum',
];
export const progressSteps = (hasImage, hasCaption) => [
  hasImage ? PROGRESS[0] : 'Gönderini alıyorum',
  hasCaption ? PROGRESS[1] : 'Görseldeki yazıları okuyorum',
  ...PROGRESS.slice(2),
];
// A recheck after an answer is one line that walks through these, then says RECHECK_DONE.
export const RECHECK_STEPS = ['Yanıtını ekliyorum', 'Bu kurala yeniden bakıyorum', 'Sonucu güncelliyorum'];
export const RECHECK_DONE = 'Sonucu güncelledim';
export const PROGRESS_SLOW = 'Kontrol beklediğimden uzun sürüyor. Sonucu hazırlamaya devam ediyorum.';

// The server asks the discount questions in the formal "siz". The page asks the same thing in "sen".
export const QUESTION = {
  price_before: { text: 'İndirimden hemen önce bu ürünü kaça satıyordun?', hint: 'Örneğin 400 TL', input: 'decimal' },
  discounted_price: { text: 'İndirimde bu ürünü kaça satıyorsun?', hint: 'Örneğin 200 TL', input: 'decimal' },
  dates: { text: 'Kampanyan ne zaman başlıyor, ne zaman bitiyor?', hint: 'Örneğin 5–12 Aralık', input: 'text' },
  lowest_price_10d: {
    text: 'Kampanyadan önceki 10 günde, indirimi yaptığın yerde bu ürünü en düşük kaça sattın?',
    hint: 'Örneğin 400 TL', input: 'decimal',
  },
  stock_quantity: { text: 'Kampanya için bu üründen kaç adet ayırdın?', hint: 'Örneğin 40', input: 'numeric' },
  excluded: { text: 'Hangi ürünler indirim dışında?', hint: 'Virgülle ayırabilirsin', input: 'text' },
};
// Why each question is asked: one short line under the question.
export const QUESTION_WHY = {
  price_before: 'Madde 14: indirimden önceki fiyat reklamda yazmalı.',
  discounted_price: 'İndirim oranını gerçek fiyatlarla karşılaştırmak için.',
  dates: 'Madde 14: kampanyanın başlangıç ve bitiş tarihleri reklamda yazmalı.',
  lowest_price_10d: 'Madde 14: önceki fiyat, son 10 günün en düşük fiyatını aşmamalı.',
  stock_quantity: 'Madde 14: stok sınırlıysa miktarı reklamda yazmalı.',
  excluded: 'Madde 14: indirime girmeyen ürünler açıkça belirtilmeli.',
};
export const ANSWER_UNREADABLE = 'Yanıtını anlayamadım. Bir daha yazar mısın?';
export const ANSWER_ERRORS = [
  [/sayı yaz/i, 'Bir sayı yazman yeterli.'],
  [/tarihini birlikte/i, 'Başlangıç ve bitiş tarihini birlikte yaz. Örneğin 5–12 Aralık.'],
];

export const CHAT = {
  received: 'Gönderin geldi. Görseline ve açıklamana bakıyorum.',
  sponsor: (brand) => `Başlamadan bir şey sorayım. Bu gönderi için ${brand || 'bir markayla'} ${brand ? 'ile ' : ''}bir anlaşman var mı?`,
  sponsorWhy: 'Ücret, hediye ürün ya da indirim kodu da sayılır.',
  needsFacts: 'Bu bir indirim duyurusu. Kontrol edebilmem için birkaç bilgiye ihtiyacım var.',
  fix: 'Açıklamanda düzeltilmesi gereken yerleri işaretledim. Gerekçeyi ve önerdiğim açıklamayı Dosya’da görebilirsin.',
  fixNoCaption: 'Gönderinde düzeltilmesi gereken yerleri işaretledim. Gerekçeyi Dosya’da görebilirsin.',
  // `n`: the questions still open. A card saved before the count was kept says no number.
  ask: (n) => (n > 1 ? `Kontrolü tamamlamak için ${n} sorum var. Yanıtlarınla yeniden bakacağım.`
    : n === 1 ? 'Kontrolü tamamlamak için bir sorum var. Yanıtınla yeniden bakacağım.'
      // Every question is closed, answered or skipped: the card must not promise one.
      : n === 0 ? 'Soru kalmadı. Dosya’da her kuralın sonucunu görebilirsin.'
        : 'Kontrolü tamamlamak için birkaç bilgiye ihtiyacım var. Yanıtlarınla yeniden bakacağım.'),
  askNoQuestion: 'Bazı kurallar için kesin bir şey söyleyemiyorum. Nedenini Dosya’da görebilirsin.',
  unsure: 'Bu gönderiyi baktığım kurallarla değerlendiremedim. Nedenini Dosya’da görebilirsin.',
  nothing: 'Kontrol edebilmem için gönderinin açıklamasını ya da görselini ekle.',
  ok: 'Baktığım kurallarla ilgili bir bulguya rastlamadım. Hangi kuralları kontrol ettiğimi Dosya’da görebilirsin.',
  ruleQuestion: (name) => `${name} için bir sorum var.`,
  earlier: (c) => (c ? `Önceki sonuç: ${c}` : 'Önceki sonuç'),
  skipped: 'Tamam, bu soruyu geçiyorum. Bu kuralın sonucu “Kontrol et” olarak kalır.',
  demoAnswer: 'Bu kayıtlı bir örnek, bu yüzden yanıtınla yeniden kontrol edemiyorum. Kendi gönderinde yanıtın yeniden kontrolde kullanılır.',
  demoNote: 'Kayıtlı örnek. Yanıtlar hazır, dokunman yeterli.',
  done: 'Kontrol tamam. Yeni bir gönderin olduğunda yine buradayım.',
  composerIdle: 'Reklara bir şey sorarsa buradan yanıtlarsın',
  composerAnswer: 'Yanıtını yaz',
};

export const QUICK = { yes: 'Evet', no: 'Hayır', unknown: 'Bilmiyorum', skip: 'Atla', none: 'Yok' };

export const FILE = {
  title: 'Dosya',
  caption: 'Gönderi açıklaman',
  fix: 'Önerilen açıklama',
  rules: 'Bakılan kurallar',
  similar: 'Benzer Kurul kararı',
  scope: 'Kapsam dışında kalanlar',
  copy: 'Açıklamayı kopyala',
  copied: 'Açıklama kopyalandı.',
  openIg: 'Instagram’ı aç',
  recheckOk: 'Yeniden kontrolde bu bulgu tekrarlanmadı.',
  recheckFail: 'Yeniden kontrolde aynı bulgu çıktı. Bu kısmın hâlâ düzeltilmesi gerekiyor.',
  recheckAsk: 'Yeniden kontrolde bu kısım için bir bilgi daha gerekti.',
  waiting: 'Kontrol bitince işaretler burada görünür.',
  noImage: 'Bu kontrolde görsel yok. Yalnızca açıklamaya bakıldı.',
  noImageShared: 'Gönderinin görseli bu bağlantıda gösterilmez.',
  noMarks: 'İşaret yok. Baktığım kurallarda bu gönderiyle ilgili bir bulguya rastlamadım.',
  noRules: 'Bu gönderiyi baktığım kurallarla değerlendiremedim.',
  redacted: 'ad gizlendi',
  similarFix: 'Bu karardan çıkan öneri',
  video: 'Video ve Reels bu sürümde kontrol edilmiyor.',
  health: 'Başka kurumların denetlediği sağlık ürünü iddiaları kapsam dışında.',
  showDiff: 'Değişiklikleri göster',
  showClean: 'Son hâlini göster',
  readArticle: 'Maddeyi oku',
  shareLink: 'Bağlantıyı kopyala',
  linkCopied: 'Bağlantı kopyalandı.',
};

export const FEEDBACK = {
  open: 'Bu sonuç yanlış mı?',
  prompt: 'Sonuçta neyi yanlış buldun?',
  reasons: [
    ['false_flag', 'Olmayan bir sorunu işaretledi'],
    ['missed', 'Bir sorunu gözden kaçırdı'],
    ['unrelated', 'İlgisiz bir madde ya da karar gösterdi'],
  ],
  send: 'Geri bildirim gönder',
  thanks: 'Geri bildirimin için teşekkürler.',
  failed: 'Geri bildirim gönderilemedi.',
  retry: 'Yeniden dene',
};

export const NEW = {
  title: 'Hangi gönderine bakalım?',
  dropHover: 'Bırak, ekleyeyim.',
  captionLabel: 'Gönderi açıklaman',
  placeholder: 'Açıklamanı yapıştır ya da görselini ekle',
  placeholderMore: 'Açıklamasını da ekleyebilirsin',
  newline: 'yeni satır',
  examples: 'Örnekle dene',
  submit: 'Kontrolü başlat',
  limits: 'En fazla 10 görsel, her biri 15 MB’a kadar.',
};

export const HISTORY = {
  title: 'Geçmiş',
  lead: 'Kontrol geçmişin bu tarayıcıda saklanır.',
  filters: [['all', 'Tümü'], ['fix', 'Düzelt'], ['wait', 'Yarım kalanlar'], ['ok', 'Bulgu yok']],
  emptyTitle: 'Henüz kontrol yok',
  emptyBody: 'İlk gönderini kontrol ettiğinde sonucu burada görebilirsin.',
  emptyFilter: 'Bu grupta henüz kontrol yok.',
  new: 'Yeni kontrol',
  open: 'Sonucu aç',
  answer: 'Soruyu yanıtla',
  resume: 'Kontrole dön',
  waitingAnswer: 'Yanıt bekliyor',
  unfinished: 'Yarım kaldı',
  copyLink: 'Bağlantıyı kopyala',
  remove: 'Geçmişten kaldır',
  clear: 'Tüm geçmişi sil',
  clearTitle: 'Tüm geçmişi silmek ister misin?',
  clearBody: 'Buradaki tüm kontrol kayıtları kaldırılacak. Bu işlemi geri alamazsın.',
  removeTitle: 'Bu kaydı geçmişten kaldıralım mı?',
  removeBody: 'Bu kontrolü artık geçmişte göremezsin.',
  cancel: 'Vazgeç',
  removed: 'Geçmişten silindi.',
  removeFailed: 'Silinemedi. Tarayıcının site verisi ayarlarını kontrol et.',
};

export const SHARED = {
  banner: 'Bu gönderinin ön kontrol sonucu.',
  bannerDemo: 'Kayıtlı bir örneğin ön kontrol sonucu.',
  continue: 'Yeni kontrol başlat',
  continueDemo: 'Örneği aç',
};

export const RULES = {
  title: 'Hangi kurallara bakıyoruz?',
  body: 'Reklara, Ticari Reklam ve Haksız Ticari Uygulamalar Yönetmeliği’ne ve 6502 sayılı Kanun’a bakar. Sonuçta ilgili maddeyi, benzer bir Reklam Kurulu kararı bulunduğunda onu da görürsün.',
};

export const COMPARE = {
  title: 'Aynı reklamlar, iki değerlendirme',
  intro: 'İki araca da Reklam Kurulunun 162 kararındaki reklam anlatımlarını ve düzeltilmiş 15 deneme taslağını verdik.',
  plain: 'Genel sohbet aracı',
  reklara: 'Reklara',
  boardCaption: 'Bu sayılar, 162 geçmiş kararda değerlendirmelerin Kurul bulgularıyla ne ölçüde örtüştüğünü gösteriyor. Araçlar reklamın kendisini değil, karardaki anlatımını gördü. Reklara diğerleri için “Kontrol et” dedi ve bir soru sordu.',
  legendFix: 'Düzelt',
  legendAsk: 'Kontrol et (bir soruyla)',
  legendPlain: 'Sorun var dedi',
  plainLabel: 'Aşağıdaki metin Reklara’nın değil, karşılaştırmada kullanılan sohbet aracının kayıtlı yanıtıdır.',
  draftCaption: 'Taslak denemesi, iş birliği açıklaması düzeltildiğinde aynı uyarının tekrarlanıp tekrarlanmadığına bakıyor. Gerçek satıcı gönderilerindeki performansı henüz ölçmedik.',
};

// In-app error states. `action` names what the button does; the view decides how.
export const ERRORS = {
  timeout: { title: 'Kontrol yarım kaldı', body: 'Önceki kontrol tamamlanmış olabilir. Yeniden başlatmak yeni bir kontrol olarak sayılabilir.', button: 'Kontrolü yeniden başlat', action: 'retry' },
  round_unknown: { title: 'Önceki kontrole ulaşılamadı', body: 'Önceki kontrol tamamlanmış olabilir. Yeniden başlatmak yeni bir kontrol olarak sayılabilir.', button: 'Kontrolü yeniden başlat', action: 'retry' },
  round_failed: { title: 'Önceki kontrol tamamlanamadı', body: 'Gönderin burada duruyor. Yeniden başlatırsan yeni bir kontrol olarak sayılır.', button: 'Yeni kontrol başlat', action: 'retry' },
  offline: { title: 'Bağlantı yok', body: 'İnternete yeniden bağlanınca kontrolü tekrar dene.', button: 'Yeniden dene', action: 'retry' },
  server: { title: 'Bizim tarafta bir aksilik oldu', body: 'Kontrolü biraz sonra yeniden dene.', button: 'Yeniden dene', action: 'retry' },
  rate_limited: { title: 'Saatlik kontrol sınırına ulaştın', body: 'Gönderin burada duruyor.', button: 'Yeniden dene', action: 'retry' },
  daily_limit: { title: 'Bugünlük kontroller doldu', body: 'Deneme sürümünün günlük toplam kontrol sınırına ulaşıldı. Gönderin burada duruyor.', button: 'Yeniden dene', action: 'retry' },
  gone: { title: 'Sonuç artık burada yok', body: 'Bu bağlantı artık açılmadığı için gönderini yeniden kontrol edebilirsin.', button: 'Yeni kontrol', action: 'new' },
  too_large: { title: 'Bu görsel fazla büyük', body: 'Dosyayı 15 MB ya da altına indirip yeniden ekle.', button: 'Başka görsel seç', action: 'pick' },
  too_large_total: { title: 'Gönderi yüklenemedi', body: 'Görseller birlikte fazla yer tutuyor. Birkaçını çıkarıp yeniden dene.', button: 'Gönderiyi düzenle', action: 'edit' },
  too_long: { title: 'Açıklama çok uzun', body: 'Açıklamayı 10.000 karakterin altına indirip yeniden dene.', button: 'Gönderiyi düzenle', action: 'edit' },
  invalid_image: { title: 'Bu dosyayı açamadık', body: 'Görseli farklı bir dosya biçiminde kaydedip yeniden ekle.', button: 'Başka dosya seç', action: 'pick', inChat: 'Gönderiyi düzenle' },
  too_many_images: { title: 'Birkaç görseli çıkar', body: 'Bir kontrolde en fazla 10 görsel ekleyebilirsin.', button: 'Görselleri düzenle', action: 'dismiss', inChat: 'Gönderiyi düzenle' },
  bad_request: { title: 'Bu gönderiyi okuyamadım', body: 'Gönderini yeniden ekleyip bir daha dene.', button: 'Gönderiyi düzenle', action: 'edit' },
  video: { title: 'Bu kez görselle başlayalım', body: 'Bu sürümde video ve Reels yerine gönderinin görselini ve açıklamasını ekle.', button: 'Görsel ekle', action: 'pick' },
  storage: { title: 'Bu tarayıcıya kaydedemedik', body: 'Tarayıcının site verisi ayarlarını kontrol et ya da Reklara’yı başka bir tarayıcıda aç.', button: 'Tamam', action: 'dismiss' },
  missing: { title: 'Bu kontrol bu tarayıcıda yok', body: 'Kontrol geçmişi, kontrolü yaptığın tarayıcıda saklanır. Gönderini yeniden kontrol edebilirsin.', button: 'Yeni kontrol', action: 'new' },
  notfound: { title: 'Bu sayfa yerinde yok', body: 'Bağlantıyı kontrol et ya da ana sayfadan devam et.', button: 'Ana sayfaya dön', action: 'home' },
};

export const TOAST = { copied: 'Açıklama kopyalandı.', link: 'Bağlantı kopyalandı.', deleted: 'Geçmişten silindi.', saved: 'Sonuç kaydedildi.' };

export const A11Y = {
  send: 'Mesajı gönder', attach: 'Görsel ekle', close: 'Kapat', menu: 'Menüyü aç', back: 'Geri dön',
  remove: 'Görseli çıkar', more: 'Diğer işlemler',
};

const MONTHS = ['Ocak', 'Şubat', 'Mart', 'Nisan', 'Mayıs', 'Haziran', 'Temmuz', 'Ağustos', 'Eylül', 'Ekim', 'Kasım', 'Aralık'];

/** "Bugün 14:20", "Dün", "3 Aralık", "3 Aralık 2025". */
export function when(ts, now = Date.now()) {
  const d = new Date(ts), n = new Date(now);
  const day = (x) => new Date(x.getFullYear(), x.getMonth(), x.getDate()).getTime();
  const diff = Math.round((day(n) - day(d)) / 864e5);
  const hm = `${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`;
  if (diff === 0) return `Bugün ${hm}`;
  if (diff === 1) return 'Dün';
  return `${d.getDate()} ${MONTHS[d.getMonth()]}${d.getFullYear() === n.getFullYear() ? '' : ' ' + d.getFullYear()}`;
}

/** "13 Kasım 2025" from "2025-11-13". */
export function longDate(iso) {
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso || '');
  return m ? `${+m[3]} ${MONTHS[+m[2] - 1]} ${m[1]}` : '';
}

/** "Düzelt 1 · Kontrol et 1 · Bulgu yok 3" */
export function counts(c) {
  const groups = [c.fix, c.ask, c.ok].filter(Boolean);
  if (groups.length === 1) return `${groups[0]} kural`;
  return [c.fix && `${BAND.fix.name} ${c.fix}`, c.ask && `${BAND.ask.name} ${c.ask}`, c.ok && `${BAND.ok.name} ${c.ok}`].filter(Boolean).join(' · ');
}

// Fixed sentences the server sends in the formal "siz", restated in "sen".
const SERVER_TEXT = {
  'Hiçbir kural bu reklama uygulanamadı; uzman incelemesi gerekir.': 'Baktığım kuralların hiçbiri bu gönderiye uymadı. Emin olmak için bir uzmana danışabilirsin.',
  'Model yanıtı okunamadı; uzman incelemesi gerekir.': 'Bu kural için bir sonuca varamadım. Kontrolü yeniden başlatabilir ya da bir uzmana danışabilirsin.',
  'Uzman incelemesi önerilir.': 'Bu kısım için bir uzmana danışmanı öneririm.',
  'Reklam metnini veya görselini iletin.': 'Gönderinin açıklamasını ya da görselini ekle.',
  'Reklamdaki tüm yazıları (görseldekiler dahil) metin olarak iletin.': 'Görseldeki yazılar dâhil, gönderideki tüm yazıları açıklamaya ekle.',
  'Sunulan kayıtlar uzman incelemesi gerektirir.': 'Verdiğin bilgilerle kesin bir şey söyleyemiyorum. Bu kısım için bir uzmana danışabilirsin.',
  'Kampanya tarihlerini ve ilgili satış kanalının tarihli fiyat kayıtlarını iletin.': 'Kampanya tarihlerin ve indirimden önceki fiyatların tarihli bir kaydı var mı?',
  'İddiayı destekleyen tarihli kanıtları iletin.': 'Bu iddiayı destekleyen tarihli bir belgen var mı?',
  'Gönderinin ticari ilişki ve sponsorluk bağlamını iletin.': 'Bu gönderi için bir markayla anlaşman var mı?',
  'Reklamın yayımlanacağı boyuttaki görselini iletin.': 'Görseli, yayımlayacağın boyutta ekler misin?',
  // why a rule was not looked at (uyum/routing.py)
  'Ticari ilişki olmadığı bildirildi.': 'Bir markayla anlaşman olmadığını söyledin.',
  'Görsel yok; metinde dipnot ya da koşul ifadesi bulunamadı.': 'Görsel yok; açıklamada dipnot ya da koşul ifadesi bulamadım.',
  'Reklam yazılarında fiyat ya da indirim ifadesi bulunamadı.': 'Gönderide fiyat ya da indirim ifadesi bulamadım.',
  'Reklam yazılarında kanıt gerektiren bir iddia ifadesi bulunamadı.': 'Gönderide kanıt isteyen bir iddia bulamadım.',
};
/** A sentence from the server as the page says it. */
export const plain = (text) => SERVER_TEXT[(text || '').trim()] || text || '';
export function countsSpoken(c) {
  return [
    c.fix ? `${c.fix} kural için düzeltme gerekiyor.` : '',
    c.ask ? `${c.ask} kural için ek inceleme gerekiyor.` : '',
    c.ok ? `${c.ok} kuralda bulgu yok.` : '',
  ].filter(Boolean).join(' ');
}

export function tl(n) {
  return `${Number(n).toLocaleString('tr-TR', { maximumFractionDigits: 2 })} TL`;
}

const SANCTION = { durdurma: 'Durdurma', 'idari para cezası': 'İdari para cezası', 'erişim engeli': 'Erişim engeli', 'erişimin engellenmesi': 'Erişim engeli' };
export function sanction(s) { return SANCTION[s] || (s ? s.charAt(0).toLocaleUpperCase('tr-TR') + s.slice(1) : ''); }
