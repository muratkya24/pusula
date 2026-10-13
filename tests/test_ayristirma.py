from pusula.chunk import bentlere_bol, chunk_id, fikralara_bol, maddeyi_parcala
from pusula.madde import madde_coz, maddelere_bol
from pusula.normalize import normalize, tr_buyuk
from pusula.zenginlestir import atif_etiketi, dipnot_temizle, icerik_var_mi, karti_hazirla

KVKK_M5 = """\
ç) İşlendikleri amaçla bağlantılı, sınırlı ve ölçülü olma.
Kişisel verilerin işlenme şartları
MADDE 5- (1) Kişisel veriler ilgili kişinin açık rızası olmaksızın işlenemez.
(2) Aşağıdaki şartlardan birinin varlığı hâlinde, ilgili kişinin açık rızası aranmaksızın kişisel verilerinin işlenmesi mümkündür:
a) Kanunlarda açıkça öngörülmesi.
b) Fiili imkânsızlık nedeniyle rızasını açıklayamayacak durumda bulunan kişinin hayatı veya beden bütünlüğünün korunması için zorunlu olması.
c) Bir sözleşmenin kurulması veya ifasıyla doğrudan doğruya ilgili olması.
ç) Veri sorumlusunun hukuki yükümlülüğünü yerine getirebilmesi için zorunlu olması.
d) İlgili kişinin kendisi tarafından alenileştirilmiş olması.
e) Bir hakkın tesisi, kullanılması veya korunması için veri işlemenin zorunlu olması.
f) Veri sorumlusunun meşru menfaatleri için veri işlenmesinin zorunlu olması.
Özel nitelikli kişisel verilerin işlenme şartları
MADDE 6- (1) Kişilerin ırkı, etnik kökeni özel nitelikli kişisel veridir.
"""

BELGE = {"ad": "Kişisel Verilerin Korunması Kanunu", "kisa_ad": "6698 s. KVKK",
         "kaynak_dosya": "kvkk.docx", "indirme_tarihi": "2026-09-24"}


def kvkk_m5() -> dict:
    kayitlar = [{"satir": i, "metin": normalize(s)} for i, s in enumerate(KVKK_M5.splitlines(), 1)]
    maddeler = maddelere_bol(kayitlar)
    assert [m["no"] for m in maddeler] == ["5", "6"]
    return maddeler[0]


def test_kvkk_m5_baslik_ve_govde():
    m = kvkk_m5()
    assert m["tur"] == ""
    assert m["baslik"] == "Kişisel verilerin işlenme şartları"
    assert m["govde"].startswith("(1) Kişisel veriler")
    assert m["govde"].endswith("zorunlu olması.")
    assert m["satir"] == 3


def test_kvkk_m5_iki_fikra_yedi_bent():
    fikralar = fikralara_bol(kvkk_m5()["govde"])
    assert [f["no"] for f in fikralar] == ["1", "2"]
    b = bentlere_bol(fikralar[1]["metin"])
    assert b["giris"].endswith("mümkündür:")
    assert [x["harf"] for x in b["bentler"]] == ["a", "b", "c", "ç", "d", "e", "f"]


def test_madde_satiri_bicimleri():
    def coz(satir):
        c = madde_coz(normalize(satir))
        return (c["tur"], c["no"]) if c else None

    assert coz("MADDE 5- (1) ...") == ("", "5")
    assert coz("MADDE 5 – (1) ...") == ("", "5")
    assert coz("MADDE 5 –\xa0(1) ...") == ("", "5")
    assert coz("MADDE 4/A- (Ek:...)") == ("", "4/A")
    assert coz("GEÇİCİ MADDE 3- (1) ...") == ("GEÇİCİ", "3")
    assert coz("EK MADDE 1 ‒ (Ek:...)") == ("EK", "1")
    assert coz("MADDE 38 - 39 - (...)") == ("", "38-39")
    assert coz("(1) Bu Kanunun 5 inci MADDE 5- ...") is None


def test_fikra_sirasi_bozuksa_bolunmez():
    assert fikralara_bol("(1) Bir.\n(3) Üç.") == []
    assert fikralara_bol("Ekli (1) sayılı listede yer alır.") == []


def test_bent_harfleri_turk_alfabesi():
    assert bentlere_bol("(1) Giriş:\na) Bir.\nb) İki.\nc) Üç.\nd) Dört.") is None
    harfler = "abcçdefgğhıijklmnoöprsştuüvyz"
    fikra = "(1) Tanımlar:\n" + "\n".join(f"{h}) x." for h in list(harfler) + ["aa", "bb"])
    assert [x["harf"] for x in bentlere_bol(fikra)["bentler"]][-3:] == ["z", "aa", "bb"]


def test_chunk_id():
    assert chunk_id("kvkk", {"tur": "", "no": "5"}) == "kvkk-m5"
    assert chunk_id("kvkk", {"tur": "", "no": "3"}, "1", "ç") == "kvkk-m3-f1-bç"
    assert chunk_id("kvkk", {"tur": "GEÇİCİ", "no": "2"}) == "kvkk-gm2"
    assert chunk_id("odeme-yonetmelik", {"tur": "", "no": "4/A"}, "2") == "odeme-yonetmelik-m4a-f2"


def test_dipnot_temizligi():
    assert dipnot_temizle("(2) (Değişik:2/3/2024-7499/33 md.) Kişisel veriler işlenir.") == \
        "(2) Kişisel veriler işlenir."
    assert dipnot_temizle("a) Bir.\nb) (Mülga: 11/10/2011-KHK-666/1 md.)\nc) Üç.") == "a) Bir.\nc) Üç."
    assert dipnot_temizle("Komisyonuna (…) sunmak.") == "Komisyonuna sunmak."
    assert dipnot_temizle("(1) Başvuru (EK-4) ile yapılır.") == "(1) Başvuru (EK-4) ile yapılır."
    assert dipnot_temizle("(1) Hizmetler şunlardır: (1)\na) Bir.") == "(1) Hizmetler şunlardır:\na) Bir."
    assert not icerik_var_mi(dipnot_temizle("(3) (Mülga:12/11/2019-7192/5 md.)"))
    assert icerik_var_mi("(3) Kurul karar verir.")


def test_kart_atif_embed_context():
    m = kvkk_m5()
    [ham] = maddeyi_parcala("kvkk", BELGE, m)
    k = karti_hazirla(ham, dipnot_temizle(m["govde"]))
    assert k["atif"] == "6698 s. KVKK, m.5"
    assert k["embed_text"].startswith("6698 s. KVKK, Madde 5 — Kişisel verilerin işlenme şartları\n(1)")
    assert k["context"].startswith("6698 s. KVKK — Madde 5: Kişisel verilerin işlenme şartları\n(1)")
    assert atif_etiketi({**ham, "fikra": "2", "bent": "ç"}) == "6698 s. KVKK, m.5/2-ç"
    assert atif_etiketi({**ham, "tur": "GEÇİCİ", "madde": "2", "fikra": "1"}) == "6698 s. KVKK, geçici m.2/1"


def test_tr_buyuk():
    assert tr_buyuk("kişisel verilerin ışığı") == "KİŞİSEL VERİLERİN IŞIĞI"
