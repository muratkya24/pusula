from pusula.cevapla import atiflari_denetle, kaynaklari_kur

M5 = {"doc_id": "kvkk", "kisa_ad": "6698 s. KVKK", "tur": "", "madde": "5", "text": "x"}


def test_ayni_madde_metni_bir_kez_gonderilir():
    kartlar = [
        {**M5, "context": "m.5'in tamamı"},
        {**M5, "context": "m.5'in tamamı"},
        {**M5, "tur": "GEÇİCİ", "madde": "1", "context": "geçici m.1"},
    ]
    assert kaynaklari_kur(kartlar) == [
        {"etiket": "6698 s. KVKK, m.5", "metin": "m.5'in tamamı", "maddeler": ["kvkk:5"]},
        {"etiket": "6698 s. KVKK, geçici m.1", "metin": "geçici m.1", "maddeler": ["kvkk:geçici 1"]},
    ]


def test_atif_denetimi():
    etiketler = ["6698 s. KVKK, m.5"]
    cevap = "İşlenebilir [6698 s. KVKK, m.5/2]. Ayrıca [6698 s. KVKK, m.5; 6698 s. KVKK, m.51] ve [Kaynak 1]."
    atiflar, gecersiz = atiflari_denetle(cevap, etiketler)
    assert len(atiflar) == 4
    assert gecersiz == ["6698 s. KVKK, m.51", "Kaynak 1"]


def test_tek_parantezde_birden_fazla_madde():
    etiketler = ["Ödeme Hizmetleri Yönetmeliği, m.62", "Ödeme Hizmetleri Yönetmeliği, geçici m.1"]
    cevap = "Uygulanır [Ödeme Hizmetleri Yönetmeliği, m.62/3, geçici m.1]. Ayrıca [Ödeme Hizmetleri Yönetmeliği, m.62, m.1]."
    atiflar, gecersiz = atiflari_denetle(cevap, etiketler)
    assert atiflar == ["Ödeme Hizmetleri Yönetmeliği, m.62/3", "Ödeme Hizmetleri Yönetmeliği, geçici m.1",
                       "Ödeme Hizmetleri Yönetmeliği, m.62", "Ödeme Hizmetleri Yönetmeliği, m.1"]
    assert gecersiz == ["Ödeme Hizmetleri Yönetmeliği, m.1"]
