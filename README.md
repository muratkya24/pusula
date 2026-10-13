# Pusula

**Yerel çalışan, kaynak gösteren Türkçe mevzuat asistanı (RAG).**

## Özet

Pusula; kişisel verilerin korunması, ödeme hizmetleri ve suç gelirlerinin aklanmasının önlenmesi
mevzuatı hakkındaki Türkçe soruları, cevabın dayandığı **kanun ve madde numarasını göstererek**
yanıtlar. Arama da dil modeli de aynı bilgisayarda çalışır; hiçbir veri dışarı gönderilmez.

```
soru ──► arama: en yakın 5 kart ──► kaynaklar + kurallar ──► dil modeli ──► kaynaklı cevap
         (bge-m3 + Qdrant)                                   (Qwen3-14B)     + atıf denetimi
```

| Bileşen | Seçim |
|---|---|
| Kapsam | 6 mevzuat belgesi → 230 madde → 1.008 aranabilir kart |
| Parçalama | Madde bazlı, üç kademe: madde → fıkra → bent |
| Embedding | `BAAI/bge-m3` (1.024 boyut) |
| Vektör veritabanı | Qdrant, gömülü mod (sunucu gerektirmez) |
| Dil modeli | `Qwen3-14B` (Q4_K_M), llama.cpp ile yerelde |
| Çerçeve | Yok: LangChain / LlamaIndex kullanılmadan sade Python |

Öne çıkan sonuçlar (ayrıntı ve sınırlar [aşağıda](#yapılan-testler-ve-sonuçları)):

- Doğru maddeyi ilk 5 sonuçta bulma (**Hit@5**): **%89,3** (50/56 soru).
- Verilen cevapların **tamamında** kaynak gösterildi (28/28); %89,3'ünde gösterilen kaynak beklenen maddeydi.
- Yanıt süresi ortancası **37 saniye** (MacBook Air M4, 24 GB); 20 saniyelik hedef bu donanımda karşılanmadı.
- Cevapların içerik doğruluğu **henüz ölçülmedi**.

## Amaç

Bir ödeme kuruluşunda çalışanların mevzuat sorularına hızlı ve kaynağı belli cevap alabilmesi
için tasarlanmış bir pilot çalışmadır. Senaryo kurgusaldır; kapsamdaki mevzuat gerçektir ve
herkese açıktır.

Tasarımı belirleyen kurallar:

1. **Veri dışarı çıkmaz.** Harici bir dil modeli servisi kullanılmaz; modeller yerelde çalışır,
   çalışma anında internet bağlantısı gerekmez.
2. **Her cevap kaynak gösterir:** kanun ya da yönetmeliğin adı, madde ve varsa fıkra numarası.
3. **Uydurma yok.** Cevap belgelerde yoksa sistem yalnızca şunu söyler:
   *"Bu soru sağlanan mevzuat kapsamında yer almıyor."*
4. Türkçe soru, Türkçe cevap.
5. Her cevabın altında *"Bu cevap hukuki görüş değildir."* uyarısı bulunur.
6. Bütün bileşenler açık kaynaklıdır (bge-m3 ve llama.cpp MIT; Qdrant ve Qwen3 Apache 2.0).

İkinci amaç, tasarım kararlarını varsayımla değil **ölçümle** vermektir: metnin nasıl
parçalanacağı, hangi embedding modelinin kullanılacağı ve aramanın nasıl yapılacağı aynı test
seti üzerinde karşılaştırılmış, olumsuz sonuçlar da raporlanmıştır.

### Kapsamdaki mevzuat

Belgeler 24 Eylül 2026'da mevzuat.gov.tr'den indirilmiştir (`data/hazir/`).

| Kimlik | Belge | Tür |
|---|---|---|
| `kvkk` | 6698 sayılı Kişisel Verilerin Korunması Kanunu | Kanun |
| `kvkk-imha` | Kişisel Verilerin Silinmesi, Yok Edilmesi veya Anonim Hale Getirilmesi Hakkında Yönetmelik | Yönetmelik |
| `kvkk-aydinlatma` | Aydınlatma Yükümlülüğünün Yerine Getirilmesinde Uyulacak Usul ve Esaslar Hakkında Tebliğ | Tebliğ |
| `6493` | 6493 sayılı Ödeme ve Menkul Kıymet Mutabakat Sistemleri, Ödeme Hizmetleri ve Elektronik Para Kuruluşları Hakkında Kanun | Kanun |
| `odeme-yonetmelik` | Ödeme Hizmetleri ve Elektronik Para İhracı ile Ödeme Hizmeti Sağlayıcıları Hakkında Yönetmelik | Yönetmelik |
| `5549` | 5549 sayılı Suç Gelirlerinin Aklanmasının Önlenmesi Hakkında Kanun | Kanun |

## Nasıl kullanılır

### Gereksinimler

- Python 3.12 ve [uv](https://docs.astral.sh/uv/)
- Cevap üretimi için [llama.cpp](https://github.com/ggml-org/llama.cpp) (`llama-server`) ve
  `Qwen3-14B-Q4_K_M.gguf` model dosyası (9 GB, `huggingface.co/Qwen/Qwen3-14B-GGUF`).
  Yalnız arama ve Hit@5 ölçümü için gerekmez.

### Kurulum

```bash
git clone https://github.com/muratkya24/pusula.git
cd pusula
uv sync
```

Embedding modeli bir kez indirilir (≈ 2,3 GB, proje içindeki `.cache/hf/` klasörüne). Sonraki
bütün adımlar çevrimdışı çalışır.

```bash
uv run python -m pusula.embed --indir
```

### 1. Belgeleri işle

```bash
for a in extract normalize madde chunk zenginlestir dogrula; do uv run python -m pusula.$a || break; done
```

| Aşama | Modül | Ne yapar |
|---|---|---|
| 1 | `extract` | `.docx` / `.html` belgelerinden düz metin çıkarır |
| 2 | `normalize` | Metni tek biçime getirir, belge sonundaki ekleri ayırır |
| 3 | `madde` | Metni maddelere böler (230 madde) |
| 4 | `chunk` | Uzun maddeleri fıkra ve bentlere böler |
| 5 | `zenginlestir` | Değişiklik dipnotlarını temizler; her karta atıf, aranacak metin ve dil modeline gidecek bağlamı ekler (1.008 kart) |
| 6 | `dogrula` | Nihai kartları kaynak metinle uçtan uca karşılaştırır |

### 2. Vektörleri üret ve indeksle

```bash
uv run python -m pusula.embed
uv run python -m pusula.indeks
```

### 3. Ara

```bash
uv run python -m pusula.ara "Açık rıza olmadan kişisel veri hangi durumlarda işlenebilir?"
```

```
1. 0.753  kvkk-m5          6698 s. KVKK, m.5 — Kişisel verilerin işlenme şartları
2. 0.673  kvkk-m8          6698 s. KVKK, m.8 — Kişisel verilerin aktarılması
3. 0.663  kvkk-m28-f1      6698 s. KVKK, m.28/1 — İstisnalar
...
```

Arama yolu `--arama vektor|bm25|hibrit` ile seçilir (varsayılan `vektor`).

### 4. Cevapla

Dil modeli sunucusunu ayrı bir terminalde başlatın:

```bash
llama-server -m /yol/Qwen3-14B-Q4_K_M.gguf -c 8192 -ngl 99 --jinja --host 127.0.0.1 --port 8080
```

```bash
uv run python -m pusula.cevapla "Açık rıza olmadan kişisel veri hangi durumlarda işlenebilir?"
```

```
Açık rıza olmadan kişisel veri, 5. maddenin 2. fıkrasında belirtilen şartlardan birinin varlığı
hâlinde işlenebilir. Bu şartlar arasında kanunlarda açıkça öngörülmesi, fiili imkânsızlık nedeniyle
rızasını açıklayamayacak durumda bulunması, bir sözleşmenin kurulması veya ifasıyla doğrudan ilgili
olması gibi durumlar yer alır [6698 s. KVKK, m.5/2].

Bu cevap hukuki görüş değildir.

Kaynaklar: 6698 s. KVKK, m.5 · 6698 s. KVKK, m.8 · 6698 s. KVKK, m.28 · 6698 s. KVKK, m.6
```

Uyarı cümlesini model değil kod ekler. Cevaptaki her atıf, modele verilen kaynaklarla
karşılaştırılır; listede olmayan bir kaynak gösterilirse cevabın altında belirtilir.

### 5. Testleri ve ölçümleri çalıştır

```bash
uv run pytest                                          # birim testleri
uv run python -m pusula.olc                            # Hit@5
uv run python -m pusula.olc --arama hibrit --kirp 5    # hibrit arama ile Hit@5
uv run python -m pusula.degerlendir                    # uçtan uca: cevaplatır, kaydeder, raporlar
uv run python -m pusula.degerlendir --rapor            # son kayıttan rapor (dil modeli gerekmez)
```

Karşılaştırma deneyleri ayrı dosyalara ve ayrı koleksiyonlara yazar, birbirini ezmez:

```bash
uv run python -m pusula.sabit                                                              # sabit 1.500 karakterlik kesim
for a in embed indeks olc; do uv run python -m pusula.$a --deney sabit1500 || break; done
uv run python -m pusula.embed --indir --model qwen3-0.6b                                   # ikinci embedding modeli
for a in embed indeks olc; do uv run python -m pusula.$a --model qwen3-0.6b || break; done
```

### Proje yapısı

```
pusula/
├── src/pusula/
│   ├── extract.py · normalize.py · madde.py · chunk.py · zenginlestir.py · dogrula.py
│   ├── embed.py · indeks.py      kartlar → vektör → Qdrant
│   ├── ara.py · bm25.py          vektör, kelime (BM25) ve hibrit arama
│   ├── cevapla.py                arama + dil modeli + atıf denetimi
│   ├── olc.py · degerlendir.py   Hit@5 ve uçtan uca ölçüm
│   └── sabit.py · deney.py       karşılaştırma deneyleri
├── tests/                        birim testleri
├── eval/
│   ├── questions.jsonl           test seti (69 soru)
│   └── sonuclar/                 uçtan uca ölçümün ham kaydı
└── data/
    ├── hazir/                    mevzuat belgeleri
    └── belgeler.json             belge kaydı (ad, tür, sayı, atıf kısa adı)
```

## Yapılan testler ve sonuçları

### Test seti

`eval/questions.jsonl`: **69 soru**; 56'sı belgelerden cevaplanabilir, 13'ü bilerek kapsam dışı
(örneğin "Yarın dolar kuru ne olur?"). Her cevaplanabilir soruda beklenen kaynak **madde**
düzeyinde işaretlidir (`kvkk:5`).

### Ayrıştırma doğrulaması

- 16 birim testi (madde, fıkra ve bent ayrıştırma, dipnot temizliği, BM25, atıf denetimi).
- Uçtan uca denetim: 230 maddenin 230'u nihai kartlardan birebir geri kurulabiliyor.

### Deney 1 — Metin nasıl parçalanmalı?

Aynı metin iki şekilde kesildi; embedding modeli `bge-m3`, 56 soru.

| | Sabit 1.500 karakter | Madde bazlı |
|---|---|---|
| **Hit@5** | 48/56 = %85,7 | **50/56 = %89,3** |
| İlk 5 sonucun dokunduğu ayrı madde (ortalama) | 9,6 | 4,1 |
| İlk 5 sonucun toplam metni (ortalama) | 7.399 karakter | 3.268 karakter |
| Kart sayısı | 268 | 1.008 |

Madde bazlı parçalama aynı isabeti, biraz fazlasıyla, **yarısından az metinle** veriyor. Ölçü
sabit kesimin lehine cömerttir: bir parça, dokunduğu her maddeyi getirmiş sayılır.

### Deney 2 — Hangi embedding modeli?

Aynı 1.008 kart, iki modelle.

| | bge-m3 | Qwen3-Embedding-0.6B |
|---|---|---|
| **Hit@5** | **50/56 = %89,3** | 47/56 = %83,9 |

Daha yeni olan model bu test setinde geride kaldı; `bge-m3` ile devam edildi. İki model farklı
soruları kaçırıyor.

### Deney 3 — Yalnız vektör mü, hibrit mi?

Vektör araması, kelime araması (BM25) ve ikisinin birleşimi (RRF) karşılaştırıldı. Türkçedeki ek
sorununa karşı kelimelerin ilk N harfini alan basit bir kırpma da denendi.

| Arama | Hit@5 |
|---|---|
| Yalnız vektör | 50/56 = %89,3 |
| Yalnız BM25, kırpmasız | 37/56 = %66,1 |
| Yalnız BM25, ilk 5 harf | 47/56 = %83,9 |
| Hibrit, kırpmasız | 49/56 = %87,5 |
| Hibrit, ilk 4 harf | 48/56 = %85,7 |
| Hibrit, ilk 5 harf | 51/56 = %91,1 |
| Hibrit, ilk 6 harf | 50/56 = %89,3 |

En iyi hibrit yalnızca 1 soru fazla buluyor ve bu kazanç tek bir ayara bağlı: kırpma bir harf
değişince kayboluyor. Bu yüzden %91,1 esas alınmadı; **varsayılan arama vektör olarak bırakıldı.**
Kırpmanın kendisi ise BM25'i 37'den 47'ye çıkarıyor: Türkçede ek sorunu gerçek.

### Uçtan uca ölçüm

Koşullar: MacBook Air (Apple M4, 24 GB, fansız), `Qwen3-14B-Q4_K_M`, llama.cpp 0.5.0, 8.192
token'lık bağlam penceresi, soru başına 5 kart, cevap üst sınırı 300 token, düşünme modu kapalı,
sıcaklık 0. **Kapsam: 69 sorunun ilk 29'u** (hepsi cevaplanabilir). Ham kayıt: `eval/sonuclar/`.

| Süre | |
|---|---|
| Yanıt süresi, ortanca (p50) | **37,0 sn** |
| Yanıt süresi, p90 | 47,4 sn |
| Arama | 0,16 sn |
| Girdi: kuralları ve kaynakları okuma | ortalama 1.983 token, 25,8 sn, **67 token/sn** |
| Çıktı: cevabı yazma | ortalama 91 token, 10,3 sn, **8,9 token/sn** |

| Kaynak gösterme ve ret | |
|---|---|
| Cevapta en az bir atıf var | 28/28 = %100 |
| Atıf beklenen maddeyi gösteriyor | 25/28 = %89,3 |
| Yanlış ret (cevaplanabilir soruyu reddetme) | 1/29 = %3,4 |

Ölçümden çıkan notlar:

- **Sürenin çoğu okumadır.** Kaynakları okumak (26 sn), cevabı yazmaktan (10 sn) uzun sürüyor.
- **Bilgisayar ısındıkça yavaşlıyor.** İlk 10 soruda okuma 73, yazma 9,4 token/sn; son 10 soruda
  64,6 ve 8,5. Soğuk makinede tek soruyla ölçülen hız (96 ve 10,4 token/sn) sürekli kullanımı
  olduğundan iyi gösterir.
- **Düşünme modu pahalı.** Açıkken kısa bir soru 5 saniyeden 32 saniyeye çıktı; kapalı tutuldu.
- **Önbellek ölçümü yanıltabilir.** Sunucu daha önce okuduğu istemi yeniden okumaz; aynı soru
  ikinci kez sorulunca süre 34,8 saniyeden 13,2 saniyeye indi. Ölçüm, sunucu yeniden
  başlatıldıktan sonra yapıldı.

### Hedeflere göre durum

| Kriter | Hedef | Durum |
|---|---|---|
| Doğru kaynağı bulma (Hit@5) | ≥ %80 | **%89,3** — karşılandı |
| Yanlış ret | ≤ %10 | %3,4 — 56 sorunun 29'unda ölçüldü |
| Yanıt süresi (p50) | ≤ 20 sn | 37,0 sn — karşılanmadı |
| Doğru ret (kapsam dışı soruyu reddetme) | ≥ %80 | ölçülmedi |
| Cevap doğruluğu | ≥ %75 | ölçülmedi |

### Sınırlamalar

- **Cevap doğruluğu ölçülmedi.** Ölçülen, doğru maddenin bulunması ve kaynak gösterilmesidir;
  cevapların içeriği referans cevaplarla karşılaştırılmadı.
- **Doğru ret ölçülmedi.** Kapsam dışı 13 soru uçtan uca ölçüme girmedi; yalnız ikisi elle
  denendi, ikisinde de ret cümlesi geldi.
- **Arama kaçırdığında model her zaman reddetmiyor.** 29 sorunun üçünde doğru madde modele
  ulaşmadı; model yine de önündeki kaynaklardan atıflı cevap yazdı.
- **Gündelik dil ile mevzuat dili ayrışınca arama zorlanıyor.** Soru "müşteri" der, kanun "ilgili
  kişi". Bütün deneylerde kaçan sorular bu türdendir; hibrit arama da çözmedi.
- **Test seti küçüktür ve sistemi geliştiren kişi tarafından yazılmıştır;** hukukçu onayından
  geçmemiştir. 1-2 soruluk farklar anlamlı sayılmamalıdır.
- Uzun maddelerde dil modeli maddenin tamamını değil, bulunan parçayı ve üst başlıklarını görür;
  liste, gönderme ve istisna içeren sorularda cevap eksik kalabilir.
