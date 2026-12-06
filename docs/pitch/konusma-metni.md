# Reklara sunumu: konuşma metni

Sunum 5 dakika, ardından 5 dakika soru-cevap. Slaytlar [reklara-sunum.html](reklara-sunum.html) dosyasında. 1. slayttan sonra DM akışı filmi (Film A, 23 sn, [docs/media/motion/film-a.html](../media/motion/film-a.html)) kendiliğinden oynar. Konuşma 4:25'te biter, canlı demo için 35 saniye pay kalır.

Tırnak içindekiler söylenecek cümleler. Köşeli parantez içindekiler sahne notu.

## Genel kurallar

- "Yasal" deme. "Belirgin bir sorun bulmadı" de.
- Videodaki mağaza ceza yemedi. Kurul reklamı **durdurdu**.
- Cezayı dolarla söyle: 2026'da bireysel reklamverenlere kesilen cezaların medyanı yaklaşık 17 bin dolar (863.580 TL, 1 $ = 50,99 TL). Cezalar 99.339 TL'den başlıyor. "Herkes ceza yiyor" deme: çoğu dosyada sonuç durdurma ya da erişim engeli.
- Brief'e göre canlı demo sunum içinde zorunlu. 4. slaytta reklara.com'daki kayıtlı örneği çalıştır.
- Rakamları "Kurul kararlarıyla örtüşme" diye anlat, "doğruluk" deme. Gerçek satıcı gönderilerinde ölçüm henüz yapılmadı.
- Sunumu tek kişi yapar. Soru-cevaba herkes katılır.
- Mentor son 1 dakika kala (4:00) el kaldırır. O anda 9. slayt bitmiş olmalı.
- Jürinin önündeki bilgisayarlarda reklara.com açık olsun.
- Filmin müzikli hali (`docs/media/Reklara-film-dm-sound.mp4`) repoda. Sunum onu sesli oynatır. Dosya yoksa film sessiz oynar.

## 1 · Kapak (0:00–0:20)

"Merhaba, biz Softmax & Chill, A4 Martech kategorisindeyiz.

Bir sorumuz var: Instagram'da satış yapan küçük bir işletme, paylaştığı reklamın kurallara uygun olup olmadığını biliyor mu? Çoğu zaman bunu kontrol edecek bir avukatı ya da hukuk ekibi yok.

Biz tam bunun için buradayız. Karşınızda Reklara."

## Video (0:20–0:43)

[Film kendiliğinden başlar. Konuşma yok. Bitince 2. slayta geç.]

## 2 · Problem (0:43–1:15)

"Videodaki örnek uydurma değil. Ev eşyası satan bir mağaza 'Her Şeyde %50 İndirim' yazdı. Kokulu mumların ve tütsülerin kampanyaya dahil olmadığını ve kampanya tarihlerini yazmadı. Reklam Kurulu reklamı durdurdu. Küçük bir işletme için kampanyanın ortasında durmak, üstüne bir de ceza, işi bitirebilir.

Ve bu tek bir örnek değil:

- 2026'da bireysel reklamverenlerin reklamlarında 443 ihlal bulundu.
- Kurulun incelediği reklamların %84'ü Instagram'da yayımlanmıştı.
- 2026'da bireysel reklamverenlere kesilen cezaların medyanı yaklaşık 17 bin dolar."

## 3 · Kime (1:15–1:30)

"Müşterimiz hukuk ekibi olmayan, reklamını Instagram'daki 'Öne çıkar' düğmesiyle veren küçük işletmeler. Uyum için değil, satış için para öderler: kampanyaları yarıda kesilmesin isterler. Mum, sabun, seramik, ne satarlarsa satsınlar, kurallar aynı."

## 4 · Ürün ve canlı demo (1:30–2:05)

[Tarayıcıya geç: reklara.com/kontrol/ornek-mum açık olsun. Hazır yanıtlara dokun.]

"Şimdi canlı gösteriyorum. Bu reklara.com'da kayıtlı bir örnek. Reklara önce eksik bilgiyi soruyor: indirimden önceki fiyat, kampanya tarihleri. Yanıtları veriyorum... ve sonuç geldi: Düzelt, Madde 14/1. Sağda Dosya var: sorunlu ifade kırmızıyla işaretli, altında mavi renkte bizim yazdığımız ve tekrar kontrol ettiğimiz açıklama. Satıcı kopyalayıp paylaşıyor.

Aynı akış Instagram DM'de de çalışıyor. Bu bir ön kontrol, hukuki görüş değil."

[Slayta dön. Canlı demo bozulursa slayttaki ekran görüntüsünü göster ve devam et.]

## 5 · Nasıl çalışır (2:05–2:25)

"Altta Meta'nın Muse Ember modeli var, üstünde bizim katmanımız. Yönetmelik, 6502 sayılı Kanun ve Kurulun 5 kılavuzu modelin önünde, her kural ayrı değerlendiriliyor.

Modelin verdiği ihtimali olduğu gibi göstermiyoruz. Ember 'ihlal ihtimali %10 ya da altı' dediğinde bile Kurul bu reklamların üçte birinde ihlal bulmuş. Bu yüzden her kural için kalibre edip üç seviyeye çeviriyoruz. Bir kontrol yaklaşık 0,002 dolar tutuyor."

## 6 · Kanıt (2:25–3:00)

"Bu katman bir şey değiştiriyor mu? Kurulun karara bağladığı 162 reklamı hem Ember'a doğrudan sorduk hem de Reklara'dan geçirdik. Üç soruda da yüksek olan daha iyi.

1. Kurulun temiz bulduğu reklamlardan Ember'a doğrudan sorunca yalnızca %15'i temiz kaldı. Reklara ile %92'si.
2. Ember'ın alarmlarının %62'si haklı. Bu kümedeki reklamların zaten %62'si ihlalli, yani her reklama 'sorun var' demekle aynı sonuç. Reklara alarm verdiğinde %86 haklı.
3. Satıcı düzeltince Ember 15 taslağın 14'ünde yine 'sorun var' dedi. Reklara 12'sinde sorunu kapattı.

Aynı model. Farkı bizim katmanımız yapıyor."

[Mavi rakamları göster. "Kurul kararlarıyla örtüşme" demeyi unutma.]

Kaynak `docs/reviewer.md`, test kümesi (100 ihlal, 62 temiz karar). Reklara'da alarm "Düzelt" demek.

| Soru | Ember'a doğrudan | Reklara |
| --- | ---: | ---: |
| Temiz reklama boşuna alarm vermedi | %15 (9/62) | %92 (57/62) |
| Alarm verdiğinde haklı çıktı | %62 (85/138) | %86 (32/37) |
| Satıcı düzeltince sorunu kapattı | %7 (1/15) | %80 (12/15) |

## 7 · Konum (3:00–3:15)

"Satıcının bugün üç seçeneği var. Genel bir modele sormak her reklama alarm veriyor. Avukattan yazılı görüş en az 9.000 TL. Ya da hiç bakmamak. Reklara hem Türk mevzuatına özel, hem satıcının zaten kullandığı yerde, DM'de. Meta'nın rakibi değiliz: Meta kendi kurallarını denetliyor, biz Türk mevzuatını, yayından önce."

## 8 · İş modeli (3:15–3:35)

"Satıcı gönderi başına ödüyor. Bir gönderi bir açıklama ve en çok üç görsel, iki düzeltme dahil.

- İlk 3 gönderi ücretsiz.
- Kampanya paketi: bir kerelik 99 TL'ye 10 gönderi, 6 ay geçerli.
- Daha sık paylaşan için Esnaf: ayda 199 TL'ye 30 gönderi.
- Ajanslara marka başına ayda 499 TL.

Bir gönderinin model gideri yaklaşık 20 kuruş, marj %80'in üstünde."

## 9 · Büyüme (3:35–3:50)

"Önce küçük işletmeler, sonra influencer'lar, ardından ajanslar, uzun vadede şirket reklam ekipleri. Bizi koruyan şeyler: 4.507 kararlık Kurul arşivi, güncel kural tabanı, Muse Glimmer üzerinde eğittiğimiz kendi adaptörlerimiz ve modelden bağımsız olmamız."

[Mentor 4:00'te el kaldırır. Kapanışa geç.]

## 10 · Kapanış (3:50–4:25)

"Kısaca: Reklara, küçük işletmenin reklamını yayına girmeden önce Türk reklam mevzuatına göre kontrol ediyor, sorunu gösteriyor ve düzeltilmiş metni veriyor. Hepsi tek bir DM'de.

Meta'dan isteğimiz: Instagram'da reklam yayına girmeden önce, yerel mevzuata göre bir ön kontrol adımı. Reklara bunun nasıl çalışacağını bugün gösteriyor.

Önünüzdeki bilgisayarlarda reklara.com açık, üç hazır örnekle kendiniz deneyebilirsiniz.

Ben Barış. Ata değerlendiriciyi ve arayüzü yaptı, Tuna Instagram DM'yi ve altyapıyı. Reklamınıza bir de Reklara baksın. Teşekkürler."

## Soru-cevap

Ürün ve iş soruları Barış'ta, teknik sorular Ata ve Tuna'da. Soru gelmezse: "İsterseniz sitede bir örneği birlikte çalıştıralım" deyip bilgisayardan bir örnek göster. Sitedeki "Sıkça sorulanlar" da işe yarar.

- **"Reklara ihlallerin sadece %32'sine 'Düzelt' diyor, gerisini kaçırmıyor mu?"**
  "Emin olmadığı yerde 'Kontrol et' deyip satıcıya soru soruyor. Her reklama yanlış alarm verirsek satıcı uyarıları dinlemeyi bırakır."
- **"Bu sonuçlar gerçek reklamlarda da geçerli mi?"**
  "Bunlar Kurul kararlarıyla örtüşme oranları. Gerçek satıcı gönderileriyle ölçüm bir sonraki adımımız."
- **"Ember'ın cevaplarını kim değerlendirdi?"**
  "Meta'nın Muse Spark 1.3 modeli okuyup 'sorun var mı, yok mu' diye sınıflandırdı. Aynı sonucu iki ayrı veri setinde gördük."
- **"Neden kredi değil de gönderi başına?"**
  "Bir kontrol bize yaklaşık 10 kuruşa mal oluyor. İzin verdiğimiz en pahalı gönderi bile 2,35 TL. Pahalı içeriği üç görsel sınırıyla yönetiyoruz, satıcı da kredi hesabı yapmak zorunda kalmıyor."
- **"Ücretsiz deneme size pahalıya patlamaz mı?"**
  "3 ücretsiz gönderi bize kişi başı yaklaşık 60 kuruşa mal oluyor. Deneyenlerin yüzde 1'i bir paket alsa maliyet çıkıyor."
- **"Ajans fiyatı nasıl işliyor?"**
  "Marka başına ayda 499 TL, her marka için 40 gönderi, ortak havuzda. Beş markalı bir ajans ayda 2.495 TL öder."
- **"Video ya da Reels de kontrol ediyor musunuz?"**
  "Şimdilik hayır, görsel ve açıklamayı kontrol ediyoruz. Video yol haritamızda."
