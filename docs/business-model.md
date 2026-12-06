# Reklara iş planı ve pilot fiyatları

6 Aralık 2026 · MET-12 · Ekip kararına sunulan öneri. Tablolardaki sayılar `python scripts/pricing_model.py` ile yeniden üretilir.

**Öneri:** Satıcıya kredi değil **gönderi** satalım. İlk üç gönderi ücretsiz olsun. Küçük satıcının ürünü 99 TL'lik Kampanya paketi: 10 gönderi, 6 ay geçerli. Ayda 20'den fazla gönderi kontrol ettirene 199 TL'lik Esnaf aboneliğini, ajansa marka başına 499 TL'yi sunalım. Kredi matrisi içeride maliyet takibinde kalsın.

Gerekçe kısaca şu: bir kontrol bize yaklaşık 10 kuruşa, revizyonlarıyla bir gönderi 20 kuruşa mal oluyor. Bu, paketteki gönderi fiyatının %2'si. Krediyle ölçülecek bir maliyet farkı yok. Bilmediğimiz şey, satıcının ayda kaç gönderi kontrol ettirdiği ve bunun için ödeyip ödemediği. Paket bu ikisini doğrudan ölçer.

## Müşteri, ihtiyaç ve ilk satış

İlk müşteri kendi indirim duyurusunu yazan, görselini hazırlayan ve yayın kararını veren butik sahibi. Mum, ev eşyası, aksesuar ve el yapımı ürün satan dükkânlarla başlayalım. Bir sonraki kampanyasının tarihi belli olan satıcı, hem ürünü denemek hem de tekrar kullanım ihtiyacını ölçmek için iyi bir aday. Sponsorlu içerik hazırlayan bağımsız üretici ikinci müşteri grubu. Ajans tarafında kullanıcı müşteri temsilcisi, bütçe sahibi ajans yöneticisi.

Örneğin mum dükkânı perşembe akşamı “Her şeyde %50 indirim” yazılı bir görsel gönderiyor. Bazı ürünler kapsam dışıysa Reklara hangi ürünlerin dahil olduğunu soruyor. Satıcı bilgiyi verince açıklamayı yeniden kontrol ediyor. Sorun görseldeyse sonuç görseldeki ifadeyi de işaretlemeli. Satıcının satın aldığı fayda, gönderi yayına girmeden neyi değiştireceğini bilmek. Başarıyı, kaç önerinin uygulanabildiği, satıcının kaç dakika harcadığı ve bir sonraki kampanyada geri gelip gelmediğiyle ölçelim.

İlk sürümün ücretli kapsamı indirim iddiaları ve sponsorlu içerik açıklamaları. Sonuç, ilgili maddeyi, eksik bilgiyi ve uygulanabiliyorsa yeniden kontrol edilmiş metni içerir. Belirsizlik satıcıya görünür. Ürün bir ön kontrol sunar. Hukuki görüş, insan incelemesi, yayın izni ve ceza tazmini paket kapsamı dışındadır. Karmaşık iddialar için satıcı kendi danışmanıyla ilerleyebilir. [Ürün kapsamı ve deney sonuçları](status.md) · [Küçük satıcı araştırması](small-sellers.md)

## Teklifler

Fiyatlar KDV dahil ve teklif testinde kullanılacak tutarlardır. Ödeme isteği ve gerçek gönderi sıklığı henüz ölçülmedi.

| Teklif | Ödeme | Alıcının elde ettiği | Kime, ne zaman? |
| --- | ---: | --- | --- |
| Dene | Ücretsiz | Hesap başına bir defa 3 tam gönderi kontrolü. Kart gerekmez. | İlk DM'de, kendi taslağıyla |
| Kampanya | 99 TL tek sefer | Tek marka için 10 gönderi, satın almadan itibaren 6 ay geçerli | Küçük satıcının ürünü. Deneme ya da bakiye bitince |
| Esnaf | 199 TL/ay | Tek marka için her fatura döneminde 30 gönderi | Ayda 20'den fazla gönderi kontrol ettiren satıcı ve içerik üreticisi |
| Ajans | Marka başına 499 TL/ay. Pilot: 5 marka, 30 gün, 2.499 TL | Marka başına 40 gönderi, markalar arasında ortak havuz. Marka bazında haftalık inceleme özeti ve bir başlangıç görüşmesi | Özel teklif. İlk pilotta özetleri ekip hazırlar. Yenileme ayrıca onaylanır. |
| Kurumsal | Teklif | İnceleme paneli, API ve yerel kurulum | Bir ajans pilotu yenilendikten sonra, keşif görüşmesiyle |

Her teklifte aynı kural kapsamı ve tam sonuç vardır. Aylık haklar yeni fatura döneminde yenilenir ve devretmez. Paket abonelikten bağımsız alınabilir. İki hak aynı anda varsa önce son kullanma tarihi en yakın olanı harcanır. Sonuçta kalan gönderi sayısı ve son tarih görünür. Bakiye bitince satıcı paketi açıkça seçer veya yenilemeyi bekler. Aboneliği iptal eden satıcı dönem sonuna kadar kalan hakkı kullanabilir. Yıllık indirim kararını iki yenileme kohortundan sonra verelim.

**Müşteri hesabı.** Ayda 2 gönderi kontrol ettiren satıcı paketi 5 ayda bitirir: ayda yaklaşık 20 TL. Ayda 8 gönderide bu 79 TL olur. Ayda 20 gönderide iki paket 198 TL, Esnaf 199 TL eder. 21–30 gönderide Esnaf 199 TL, üç paket 297 TL. Abonelik yani ancak ayda 20 gönderinin üstünde ucuz. Satıcıya kendi sayısına göre ucuz olanı gösterelim: Esnaf'ı, bir ay içinde ikinci paketini de bitirene önerelim. Ajans priminin karşılığı, markaların dosyalarını ayırmak ve ekipte kimin hangi düzeltmeyi beklediğini tek özette görmek. Bu değer pilotta kanıtlanmazsa ajans marka başına Esnaf alır (199 TL), bu da bize panelin gerekip gerekmediğini söyler.

### Bir gönderiyi ne zaman sayarız?

- Bir taslak, tek markanın tek teklifi için bir açıklama ve en çok üç sabit görsel içerir. Yalnız metin de bir taslaktır. Dört veya daha çok görsel, ses ve video pilotun ücretli kapsamı dışındadır. Satıcıya kapsamı işlemden önce gösterelim. Gelen paylaşımdan yalnız kapak okunabiliyorsa kontrol edilen görselleri sayıp diğerlerini isteyelim.
- Sonuç satıcıya erişilebilir olduğunda bir hak düşer. Eksik bilgiyi sormak, aynı sonucu yeniden açmak, yinelenen DM, teknik hata ve yalnızca kapsam dışı cevabı ücretsizdir. Kontrol edilen bir kural hakkında somut, gerekçeli bulgu veya bulgu olmadığına dair sonuç bir hak kullanır.
- Aynı teklifte ilk 24 saatte iki satıcı revizyonu dahildir. Önerilen metnin sistem içi tekrar kontrolü bu iki hakkı kullanmaz. Üçüncü revizyonda veya teklif değiştiğinde yeni hakkın kullanılacağını gösterip onay alalım. Örnek DM metni: “Bu taslağı kontrol ettik. Kalan 7 gönderin var. Aynı kampanya için 24 saat içinde iki düzeltme gönderebilirsin.”
- İçeride taslak kimliğiyle tek rezervasyon açılır, teslimde kesinleştirilir, hatada bırakılır. Her denemenin maliyeti ayrıca kaydedilir. Ucuz bir başarısız çağrı da gider yaratır. Ödeme ekranını açmadan önce DM ve web aynı bakiye ve yeniden deneme kurallarıyla çalışmalı.

## Neden gönderi? Üç taslağın karşılaştırması

Bugüne kadar üç birim denedik: v3'te kontrol (Esnaf 299 TL, 200 kontrol), v4'te kredi (Esnaf 99 TL, 150 kredi; Pro 199 TL, 350 kredi) ve bu belgedeki gönderi. Üçünü aynı gider ve aynı talep varsayımlarıyla karşılaştırdık. Olağan gider MET-47 ölçümüne, içerik türleri arasındaki fark v4'ün token tahminine dayanıyor. Satıcıların gönderi sıklığı ve gönderi başına ödeme isteği varsayımdır, pilot bunları ölçecek. [Önceki kredi matrisi, hesaplar ve ekip katkıları](https://github.com/tunabayramoglu/YTU-META-2026/blob/4ca8f6cd83541b2e68a513822639f2d55f9b4638/docs/business-model.md)

**1. Müşteriye yansıtılacak bir maliyet farkı yok.** MET-47'de 137 gönderi 0,28 dolar tuttu: gönderi başına yaklaşık 0,10 TL. Revizyon payıyla olağan bütçe 0,20 TL. Pakette bir gönderinin KDV hariç geliri 8,25 TL, model gideri bunun %2'si. Kredi, pahalı içeriğin maliyetini müşteriye yansıtmak için vardı. İzin verdiğimiz en pahalı gönderi (üç görsel, önbelleksiz, ilk kontrol ve iki tam revizyon) 2,35 TL tutuyor. Bunu fiyatla değil üç görsel sınırıyla yönetmek yeterli. Satıcı da DM atmadan önce “1 + kart sayısı” hesabı yapmak zorunda kalmaz.

**2. En kötü durumda kredi daha korunaklı değil.** Tablo, bütün hakkın izin verilen en pahalı içerikte ve önbelleksiz kullanıldığını varsayar. Destek gideri hariçtir. Kredi planları cömert görünsün diye büyük tutuldu: 350 kredi 350 metin kontrolü demek. v4 bu yüzden kredi başına 0,40 TL'lik bir çalışma zamanı tavanına dayanıyordu: tavan aşılınca kontrol yarıda duruyor. Gönderi biriminde böyle bir korumaya gerek kalmıyor.

| Plan | Komisyon sonrası gelir | Gider, 1,5 çağrı | Marj | Gider, 3 çağrı | Marj |
| --- | ---: | ---: | ---: | ---: | ---: |
| v3 Esnaf 299 TL, 200 kontrol | 236,09 TL | 234,90 TL | %0 | 469,80 TL | −%94 |
| v4 Esnaf 99 TL, 150 kredi | 78,00 TL | 53,41 TL | %30 | 106,81 TL | −%35 |
| v4 Pro 199 TL, 350 kredi | 157,05 TL | 124,62 TL | %20 | 249,23 TL | −%56 |
| Kampanya 99 TL, 10 gönderi | 78,00 TL | 11,75 TL | %80 | 23,49 TL | %66 |
| Esnaf 199 TL, 30 gönderi | 157,05 TL | 35,24 TL | %73 | 70,47 TL | %52 |

**3. Her ay yenilenen ücretsiz hak, çekirdek müşteriden gelir bırakmıyor.** v4'ün ayda 20 ücretsiz kredisi, olağan içerik karışımında (gönderi başına 2,25 kredi) ayda yaklaşık 9 gönderi eder. Ayda 2–8 gönderi kontrol ettiren butik hiç ödemez. v3'te ilk 3 tam kontrol her ay ücretsizdi. Aşağıdaki tablo, satıcının en ucuz yolu seçtiğini varsayar.

| Satıcının aylık ödemesi (TL) | 2 gönderi | 4 | 8 | 12 | 20 | 30 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| v3 kontrol | 0 | 75 | 75 | 75 | 75 | 101 |
| v4 kredi | 0 | 0 | 0 | 75 | 75 | 75 |
| Gönderi (öneri) | 20 | 40 | 79 | 119 | 198 | 199 |
| Yalnız abonelik, 149 TL | 149 | 149 | 149 | 149 | 149 | 149 |
| Gönderi başı 15 TL | 30 | 60 | 120 | 180 | 300 | 450 |

**4. Üç taslakta da paket, aboneliğin altını oyuyor.** v3'te Esnaf (299 TL), ayda 84 kontrole kadar Kampanya paketlerinden pahalıydı. v4'te Esnaf (99 TL), ayda yaklaşık 68 gönderiye kadar “20 ücretsiz kredi ve iki ayda bir 149 TL'lik ek paket”ten pahalı: tablodaki 75 TL budur. Gönderi modelinde abonelik 21 gönderide ucuzlamaya başlıyor. Küçük satıcının ürünü yani pakettir. Aboneliği düzenli gelir kalemi diye sunmadan önce, kaç satıcının ayda 20 gönderiyi geçtiğini pilotta görelim.

**5. Aynı talep varsayımıyla gönderi modeli en çok satıcıdan gelir alıyor.** Ücretsiz sonucu yararlı bulmuş 100 satıcıyı üç sıklık dağılımına böldük: seyrek (ortalama 3,7 gönderi/ay), orta (5,8) ve yoğun (13,4). Satıcı, gönderi başına en çok 15 TL ödüyorsa:

| Model | Seyrek: ödeyen | Ciro (TL/ay) | Orta: ödeyen | Ciro | Yoğun: ödeyen | Ciro |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| v3 kontrol | 20 | 1.516 | 38 | 2.909 | 80 | 6.631 |
| v4 kredi | 7 | 522 | 16 | 1.192 | 50 | 3.725 |
| Gönderi, paket 6 ay (öneri) | 70 | 3.278 | 85 | 5.339 | 100 | 11.786 |
| Gönderi, paket 90 gün | 45 | 2.832 | 65 | 4.993 | 92 | 11.628 |
| Yalnız abonelik, 149 TL | 7 | 1.043 | 16 | 2.384 | 50 | 7.450 |

10 TL'de de gönderi modeli açık farkla önde. Yalnız abonelik 25 TL'de orta ve yoğun dağılımda başa baş geliyor, 40 TL'de öne geçiyor (orta dağılımda 7.450 TL'ye karşı 5.587 TL). Bunun için ayda dört gönderisi olan butiğin 149 TL ödemesi gerekir. Gönderi başı 15 TL kâğıt üzerinde daha çok ciro yazar (orta dağılımda 8.760 TL). Ama her kontrolde ayrı ödeme kararı ve işlem ücreti gerektirir, hesap bu sürtünmeyi saymıyor. Paket aynı şeyin ön ödemeli hâli. Buradan çıkan ders birim fiyat: 149 TL'lik paket, 99 TL'deki satışın %64'ünü korursa daha çok katkı bırakır.

**6. Paketin süresi 90 gün yerine 6 ay olsun.** Ayda 1–2 gönderisi olan satıcı 90 günde paketin yalnız 3–6 gönderisini kullanabilir, gönderi başına 16–33 TL ödemiş olur. 6 ay geçerlilik, satıcı gönderi başına 10–15 TL ödüyorsa ciroyu seyrek dağılımda %16–40, orta dağılımda %7–19 artırıyor. 25 TL'de iki süre başa baş. 40 TL'de 90 gün %10–23 daha çok kazandırıyor, çünkü kullanılmayan haklar yanıyor. Ödeme isteğini bilmediğimiz ve yanan hak satıcıyı küstürdüğü için uzun süreyle başlayalım. Paketin kaç haftada bittiği de bize sıklığı doğrudan ölçer.

**Bakılan diğer seçenekler.** Kararı ücretsiz verip düzeltmeyi ücretli yapmak en geniş kullanıcıyı getirir, ama “sorun var, ne olduğunu öğrenmek için öde” bir uyum ürününde güveni zedeler. Koltuk başına ücret tek kişilik dükkânda anlam taşımaz. Reklam harcamasının yüzdesi, Ads Manager bağlantısı gelince denenebilir. Ceza tazmini içeren bir güvence kapsam dışıdır. Küçük satıcıdan düzenli gelir için en umut verici yol hesap korumasıdır: hesabını bağlayan satıcının her yeni gönderisi otomatik incelenir ve aylık sabit ücret alınır. Gider buna uygun (ayda 30 gönderi yaklaşık 6 TL), ama hesap bağlama ve otomatik inceleme [yol haritasında](roadmap.md) sonraki adımlar. Video talebi yeterliyse “bir Reel incelemesi” için kapsamı ve fiyatı önceden gösteren ayrı bir teklif deneyelim.

## Pazar ve alternatifler

Ticaret Bakanlığı 2025'te Türkiye'de e-ticaret yapan 634.611 işletme saydı. Instagram'da kendi kampanyasını hazırlayan ve bu iş için bütçe ayıran dükkânların sayısı ayrı ölçülmeli. İlk erişilebilir pazarı aşağıdan sayalım. Her ortak toplulukta ulaşılabilen benzersiz satıcı, bu ay kampanya yapanların payı, kendi taslağını deneyenler ve gerçekten ödeme yapanlar ayrı kaydedilsin. Aynı dükkân iki kanaldan geldiyse bir kez sayılsın. [Ticaret Bakanlığı, 2025 e-ticaret raporu](https://ticaret.gov.tr/duyurular/turkiyede-e-ticaretin-gorunumu-raporu-yayinlandi-12-05-2026)

| Satıcının bugünkü seçeneği | Reklara'nın satışta kanıtlaması gereken fark |
| --- | --- |
| Kendisi okuyup yayınlamak veya genel bir sohbet aracına sormak | Aynı taslakta eksik fiyat bilgisini sorabilmek, doğru dayanağı göstermek ve önerilen değişikliği tekrar kontrol etmek. Pilotta süre ve kör uzman değerlendirmesiyle karşılaştırılmalı. |
| Legalitify | Ücretsiz planda ayda 3 reklam metni analizi, 499 TL/ay planda 200, 1.499 TL/ay planda 1.000 analiz veriyor (KDV dahil, 6 Aralık 2026). Ürün ağırlıklı olarak web sitesi uyum taraması. Reklara'nın farkı, taslağı görseliyle DM'de almak, eksik bilgiyi sormak ve Kurul kararını göstermek olmalı. Bu fiyat, ayda birkaç gönderisi olan satıcıdan abonelik istemenin zor olduğunu da gösteriyor. [Legalitify fiyatları](https://legalitify.com/pricing) |
| RÖK veya hukuk danışmanı | RÖK yayın öncesi danışma sunuyor. Basit bir indirim veya iş birliği taslağını DM içinde çözebilme ve gerektiğinde insan incelemesine taşıyabilme. [RÖK yayın öncesi danışma hizmeti](https://www.rok.org.tr/yayin-oncesi-danisma/) |
| Ajansın mevcut onay aracı | Planable aylık 39 ABD dolarına çalışma alanı başına 60 gönderi, 59 dolara 150 gönderi sunuyor. Bu, ajansların alışık olduğu marka başı paketleme örneği. Türkiye'deki ödeme isteğini Reklara'nın kendi satışları göstermeli. [Planable fiyatları](https://help.planable.io/hc/en-us/articles/21715370520092-Questions-on-pricing) |

Kurul kararlarına herkes ulaşabilir. Zaman içinde birikebilecek avantaj, hangi eksik sorunun satıcının taslağını çözdüğünü ölçmek, kural değişikliklerini tarihli tutmak ve izinli, bağımsız değerlendirilmiş gerçek taslaklarla kaliteyi izlemek. Bugünkü model deneyleri Kurulun bulgularıyla uyumu ölçüyor. Gerçek satıcı reklamlarında bağımsız değerlendirme bekleniyor. [Model değerlendirmesi](reviewer.md) · [Yol haritası](roadmap.md)

## Birim ekonomisi ve finansman ihtiyacı

Aşağıdaki sayılar pilot bütçesi için senaryodur. Katkı = KDV hariç gelir − ödeme komisyonu − gönderi işleme gideri − hesaba ayrılan destek emeği. Planlama için KDV %20, ödeme için brüt tutarın %4,29'u + 0,25 TL alındı. iyzico oranı kurumsal satıcılara sunulabilen bir tekliftir. Canlı tahsilat öncesi muhasebeci KDV'yi, ekip sağlayıcı sözleşmesini teyit eder. [iyzico ticari teklif koşulları](https://www.iyzico.com/isim-icin/sme-sifir-komisyon)

| Varsayım | Olağan kullanım | Yoğun kullanım |
| --- | ---: | ---: |
| Dahil gönderilerin kullanımı | %60 | %100 |
| Kullanılan gönderi başına model gideri, revizyonlar dahil | 0,20 TL bütçe | 2,349 TL |
| Paket / Esnaf / ajans markası / ajans pilotu için destek gideri | 5 / 15 / 30 / 150 TL | 10 / 30 / 72 / 360 TL |

Olağan bütçe, ölçülen 0,10 TL'nin üstünde, format karışımı ve revizyon için pay içeriyor. Yoğun senaryo her gönderiyi üç görselli, önbelleksiz ve iki tam revizyonlu sayar. Destek zamanı için 300 TL/saat varsayımıyla olağan ajans bütçesi ayda yalnız 30 dakikadır. Görüşme ve dört manuel özet bunu aşarsa gerçek dakikaları gider yazalım. Süre 3 saate çıkarsa olağan ajans katkısı yaklaşık 1.051 TL'ye düşer. Başarısız işler, iade ve döviz değişimleri ayrıca izlenmeli.

| Satış başına | KDV hariç gelir | Komisyon | Olağan katkı | Yoğun katkı |
| --- | ---: | ---: | ---: | ---: |
| Kampanya paketi | 82,50 TL | 4,50 TL | 71,80 TL (%87) | 44,51 TL (%54) |
| Esnaf ayı | 165,83 TL | 8,79 TL | 138,45 TL (%83) | 56,58 TL (%34) |
| Ajans markası, ay | 415,83 TL | 21,66 TL | 359,38 TL (%86) | 228,22 TL (%55) |
| Ajans pilot dönemi, 5 marka | 2.082,50 TL | 107,46 TL | 1.801,04 TL (%86) | 1.145,24 TL (%55) |

**Nakit ve başabaş.** Önceki plandaki 3.555 TL/ay sabit gider tahminini kullanalım. Sunucu, alan adı, yedek, ödeme hizmeti, muhasebe ve diğer giderler dahil. 100 yeni deneme × 3 gönderi × 0,20 TL = 60 TL daha. Aylık ekip ücretleri ve büyüme bütçesi bu hesabın dışındadır, son sütun 60.000 TL'lik bir ekip giderini ekler.

| Müşteri | Aylık katkı | Sabit gideri karşılayan sayı | + 60.000 TL ekip |
| --- | ---: | ---: | ---: |
| Paket alıcısı, 3 ayda bir paket (ayda 3 gönderi) | 23,9 TL | 152 | 2.658 |
| Paket alıcısı, ayda bir paket (ayda 10 gönderi) | 71,8 TL | 51 | 886 |
| Esnaf abonesi | 138,4 TL | 27 | 460 |
| Ajans markası | 359,4 TL | 11 | 178 |

Her taslak yoğun maliyete ulaşırsa denemeler 705 TL tutar ve Esnaf eşiği 76 hesaba çıkar. 100 Esnaf abonesi 19.900 TL brüt aylık tahsilat, KDV hariç yaklaşık 16.583 TL aylık tekrarlayan gelir getirir. Paket satışını ve yenilenmemiş pilotu tekrarlayan gelire dahil etmeyelim. Tablonun söylediği şu: küçük satıcı paketi ürünü kanıtlar ve veri getirir, ama bir ekibi tek başına taşımaz. Ekip giderini 36 ajans (beşer marka) ya da 460 abone karşılar.

**Yalnız paketle sabit gider.** Aylık yeni deneme sayısı, denemeden ilk pakete geçiş oranına ve bir alıcının ömrü boyunca aldığı paket sayısına bağlı. Örneğin her on denemeden biri paket alır ve alıcı toplam iki paket alırsa ayda 259 yeni deneme gerekir.

| Deneme → ilk paket | Alıcı başına 1 paket | 2 paket | 4 paket |
| --- | ---: | ---: | ---: |
| %5 | 1.189 | 541 | 259 |
| %10 | 541 | 259 | 127 |
| %20 | 259 | 127 | 63 |

**Edinim tavanı.** Tek paket alıcısında ikinci satış görülene kadar tavan ilk paketin katkısıdır: 71,80 TL. Esnaf'ta üç aylık geri ödeme hedefi için 3 × 138,45 ≈ 415 TL olağan katkı bulunur, yoğun kullanımda yaklaşık 170 TL. Bu hesap üç ödemenin de gelmesine bağlı. Kanal başına edinim maliyetine kurucu zamanı, ücretsiz kullanım, ortak payı ve reklam gideri dahil edilmeli. Bu tavanlarla ücretli reklam çıkmaz. İlk kanal kurucu satışı ve satıcı toplulukları olmalı.

## Gelir merdiveni

| Adım | Müşteri | Teklif | Olağan katkı | Bir sonraki adıma geçmek için görmemiz gereken |
| --- | --- | --- | ---: | --- |
| 1 | Küçük satıcı | Dene, sonra Kampanya paketi | Paket başına 71,80 TL | Deneyenlerin paket alması ve paketi bitirenin yenisini alması |
| 2 | Düzenli satıcı, içerik üreticisi | Esnaf | Ayda 138,45 TL | Ayda 20 gönderiyi geçen satıcıların payı ve ikinci ay ödemesi |
| 3 | Ajans | Marka başına 499 TL | Marka başına ayda 359,38 TL | İki ücretli pilot ve en az bir yenileme. Sonra panel. |
| 4 | Marka içi reklam inceleme ekipleri | Kurumsal teklif: panel, API, yerel kurulum | Keşif ve kurulum bedeli ayrı | Yenilenmiş ajans pilotu ve gerçek gönderilerde bağımsız kalite ölçümü |

Küçük satıcı adımı, sonraki adımların satışını da besler: gerçek taslaklar, hangi sorunun işe yaradığı ve kaliteyi gösteren ölçüm oradan gelir. Para ise ajans ve kurumsal adımlarda: bir ajans markası 15 paket alıcısına (3 ayda bir paket) denk katkı bırakır. Kurumsal fiyatı iki piyasa örneği çerçeveler: Legalitify'ın API'li planı 1.499 TL/ay, v4 araştırmasındaki OrqLabs ajans planı 7.990 TL + KDV. Kendi fiyatımızı keşif görüşmelerinden sonra koyalım. Yerel kurulum maliyetlerini küçük satıcı fiyatına yüklemeyelim.

## İlk 90 gün ve yatırım kararları

| Dönem | Yapılacak iş | Bir sonraki harcamayı açan kanıt |
| --- | --- | --- |
| Gün 1–14 | Kurucu, satıcı topluluklarından ve butik çevresinden 20 satıcıyla görüşür. Son kampanyayı, ayda kaç ayrı teklif hazırladıklarını ve bugün kimin kontrol ettiğini sorar. Beş ajansa son müşteri onay akışını anlattırır. Bir satış görüşmesinde aynı teklifi “10 gönderi” ve v4 kredi kartıyla gösterip her birinden 3 görselli 10 taslağın bedelini açıklamasını ister. Sunum sırasını değiştirir. | Gönderi birimini 20 satıcıdan en az 16'sı yardımsız açıklayabiliyor mu? Satıcıların ayda kaç gönderisi kapsama giriyor? |
| Gün 15–45 | Veri kullanımı ve barındırma koşulları uygun, onaylı kanalda kapalı pilot. Kendi taslağıyla tam sonuç alan 40 satıcıya Kampanya paketini göster. Esnaf'ı yalnız bir ayda ikinci paketini bitirene öner. Başvuru, ilk sonuç, teklif, tahsilat, kullanılan düzeltme ve haftalık kullanılan gönderi adetlerini kanala göre kaydet. Her kanalın benzersiz davet sayısını da tut. | İlk 40 aktif satıcıdan en az 8 gerçek ödeme hedefle. Talep zayıfsa önce “seyrek ihtiyaç”, “sonuca güvenmiyorum” ve “fiyat yüksek” gerekçelerini ayır. |
| Gün 46–90 | Paketlerin kaç haftada bittiğini, bitirenlerin yeni paket alımını, Esnaf'ta ikinci dönem ödemesini ve destek dakikalarını izle. İlk beş ajans görüşmesinden iki ücretli pilot hedefle. Her birinde iki müşteri kampanyasında mevcut onay süresiyle karşılaştır. | Aşağıdaki karar tablosu. Örneklem küçükse kohortu büyüt. |

Paketi takvimdeki kampanyaların hemen öncesinde gösterelim: yılbaşı, 14 Şubat, Anneler Günü.

| 90. günde görülen | Seçilecek yol |
| --- | --- |
| Ödeyenlerin çoğu ayda 10'dan az gönderi kullanıyor | Paket ana ürün kalır. Küçük satıcıdan düzenli gelir için hesap korumasını (hesap bağlama ve otomatik inceleme) öne al. Geliri ajanslarda büyüt. |
| Ödeyenlerin en az üçte biri ayda 20 gönderiyi geçiyor | Esnaf'ı öne çıkar. Yenileme zamanı gelen 10 hesaptan 6'sı ikinci ayı öderse aboneliği büyüt ve 249 TL'yi test et. |
| Paketi bitirenlerin en az yarısı 30 gün içinde yenisini alıyor | Kanal başına edinime bütçe ayır, tavan paket katkısı kadar. 149 TL'lik paketi yeni bir kohortta test et. |
| 40 aktif satıcıdan 8'den az ödeme, gerekçe “güvenmiyorum” | Fiyata dokunma. Gerçek gönderi değerlendirmesini ve soru akışını düzelt. |
| 8'den az ödeme, gerekçe “seyrek ihtiyaç” | Küçük satıcıyı ücretsiz kanal ve veri kaynağı olarak tut. Satışı içerik üreticilerine ve ajanslara kaydır. |
| İki ajans ödüyor ve en az biri aynı bedelle yeniliyor | Panel geliştirmeye başla, marka başı fiyatı listeye koy. |

Fiyatı ayrı test edelim. İlk kohorttan sonra benzer sıklıkta paylaşan yeni satıcılara aynı ürün için iki fiyattan birini teklif et. Tek değişken fiyat olsun. Hangi teklifi gördüğünü, ödediğini ve yeniden alıp almadığını kaydet. Kararı teklif gören satıcı başına 60 günlük toplam katkıya göre ver. Eşikler belli: 149 TL'lik paket, 99 TL'deki satışın %64'ünü, 249 TL'lik Esnaf 199 TL'deki satışın %78'ini korursa daha çok katkı bırakır. Az sayıda satıştan fiyat esnekliği sonucu çıkarmayalım.

**Kalite ve dağıtım koşulları.** Bağımsız iki değerlendirici gerçek gönderilerde kaç önemli sorunun kaçtığını, kaç temiz taslağın gereksiz düzeltmeye gittiğini ve önerinin kullanılabilirliğini ölçmeli. Pilotun veri izinleri, barındırma şartları ve kamuya açık DM için Meta erişimi doğrulanmalı. Eşikler yalnız kalibrasyon bölümünde seçilir. Satıcı veya kampanya bölümler arasında paylaşılmaz. Satıcılar düzeltmeyi uygulayamıyorsa önce ürünü düzeltelim. Kayıt ve trafik satın almak bu sorunu çözmez. [Gerçek gönderi değerlendirmesi ve kanal sıralaması](roadmap.md)

İlk satışlar kurucunun gösterdiği tek bir gerçek taslaktan gelsin. Sonra izinli bir satıcı topluluğu veya e-ticaret eğitmeniyle aynı demoyu tekrarlayıp kaynak başına ücretli ve yeniden alan hesapları sayalım. Ajans paneli, API, yerel kurulum, Ads Manager ve yeni ülkeler sonraki yatırımlardır.

## Sunumda kullanılabilecek özet

“Reklara, satıcının Instagram taslağındaki indirim ve iş birliği ifadelerini yayın öncesi kontrol eder. İlk üç gönderi ücretsiz. 10 gönderilik paket 99 TL, düzenli kullanana ayda 199 TL, ajansa marka başına 499 TL. Bunlar pilotta test edeceğimiz fiyatlar.”

Soru gelirse üç sayı yeter. Bir kontrol bize yaklaşık 10 kuruşa mal oluyor (ölçüldü). Olağan kullanımda satış başına katkı %83–87 (varsayım). Sabit gideri 27 abone ya da 11 ajans markası karşılıyor, büyüme ajans ve kurumsal adımlardan geliyor. Ödeme isteği henüz ölçülmedi, bunu söyleyelim.
