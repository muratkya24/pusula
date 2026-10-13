from pusula.ara import rrf
from pusula.bm25 import BM25, kelimeler
from pusula.normalize import tr_kucuk


def test_tr_kucuk():
    assert tr_kucuk("İLGİLİ KIŞI") == "ilgili kışı"


def test_kelimeler():
    assert kelimeler("Kurul'a, hâlinde: (EK-1) İlgili") == ["kurul", "halinde", "ek", "1", "ilgili"]
    assert kelimeler("Müşterilerimize müşterinin", kirp=5) == ["müşte", "müşte"]


def test_bm25_nadir_kelime_one_gecer():
    kartlar = [
        "ödeme hizmeti sağlayıcısı ödeme işlemini gerçekleştirir",
        "ödeme hizmeti sağlayıcısı taksit uygulayamaz",
        "kişisel veriler işlenemez",
    ]
    sonuc = BM25(kartlar).ara("ödeme taksit", k=3)
    assert [i for i, _ in sonuc] == [1, 0]


def test_bm25_kirpma_ekleri_esler():
    kartlar = ["müşterinin kimliği tespit edilir", "kurul karar verir"]
    assert BM25(kartlar).ara("müşterilerimize", k=2) == []
    assert [i for i, _ in BM25(kartlar, kirp=5).ara("müşterilerimize", k=2)] == [0]


def test_rrf_iki_listede_ustte_olan_kazanir():
    vektor, kelime = ["a", "b", "c"], ["b", "d", "a"]
    assert [kimlik for kimlik, _ in rrf([vektor, kelime], k=4)] == ["b", "a", "d", "c"]
