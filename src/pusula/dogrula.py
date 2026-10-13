import json
import random
import re
import sys
from collections import Counter
from itertools import groupby

from pusula.chunk import CHUNK_MAKS, geri_birlestir
from pusula.madde import BEKLENEN_MADDE
from pusula.zenginlestir import CIKTI as NIHAI
from pusula.zenginlestir import DIPNOT, DONUSUM_COPU, KOK, dipnot_temizle, icerik_var_mi

PARAGRAF = KOK / "data" / "interim" / "02_paragraf"
MADDE = KOK / "data" / "interim" / "03_madde"

KAPSAMA_SINIRI = 0.90

BILINEN_BUYUK = {
    "5549-gm3-f1", "kvkk-m27-f4", "odeme-yonetmelik-m11-f1", "odeme-yonetmelik-m11-f10-ba",
    "odeme-yonetmelik-m11-f12", "odeme-yonetmelik-gm1-f9",
}

ZORUNLU = ("id", "doc_id", "kanun", "kisa_ad", "madde", "text", "raw_text", "atif",
           "embed_text", "context", "strateji", "kaynak_dosya", "indirme_tarihi")

ATIF = re.compile(r"^.+, (?:m\.|geçici m\.|ek m\.)\d+(?:/[A-ZÇĞİÖŞÜ])?(?:/\d+(?:-[a-zçğıöşü]+)?)?$")


def icerikli_satirlar(metin: str) -> list[str]:
    return [s for s in metin.split("\n") if icerik_var_mi(s)]


def main() -> None:
    if not NIHAI.exists():
        raise SystemExit(f"HATA: {NIHAI.relative_to(KOK)} yok — önce Aşama 5'i çalıştır.")
    with NIHAI.open(encoding="utf-8") as f:
        kartlar = [json.loads(satir) for satir in f]

    def madde_anahtari(c):
        return (c["doc_id"], c["tur"], c["madde"])

    def ad(anahtar):
        return " ".join(p for p in anahtar if p)

    nihai = {a: list(g) for a, g in groupby(kartlar, key=madde_anahtari)}
    sorunlar = []

    belge_kr = 0
    for yol in sorted(PARAGRAF.glob("*.jsonl")):
        with yol.open(encoding="utf-8") as f:
            belge_kr += sum(len(json.loads(satir)["metin"]) for satir in f)
    ham_kr = sum(len(geri_birlestir([{**c, "text": c["raw_text"]} for c in g])) for g in nihai.values())
    temiz_kr = sum(len(geri_birlestir(g)) for g in nihai.values())
    kapsama = ham_kr / belge_kr
    if kapsama < KAPSAMA_SINIRI:
        sorunlar.append(f"kapsama %{kapsama * 100:.1f} < %{KAPSAMA_SINIRI * 100:.0f}")

    madde_sayisi = 0
    mulga = []
    for yol in sorted(MADDE.glob("*.json")):
        d = json.loads(yol.read_text(encoding="utf-8"))
        for m in d["maddeler"]:
            madde_sayisi += 1
            anahtar = (d["doc_id"], m["tur"], m["no"])
            beklenen = icerikli_satirlar(dipnot_temizle(m["govde"]))
            bulunan = icerikli_satirlar(geri_birlestir(nihai.get(anahtar, [])))
            if anahtar not in nihai and not beklenen:
                mulga.append(anahtar)
            elif bulunan != beklenen:
                sorunlar.append(f"metin tutmuyor: {ad(anahtar)}")
    if madde_sayisi != BEKLENEN_MADDE:
        sorunlar.append(f"madde sayısı {madde_sayisi}, beklenen {BEKLENEN_MADDE}")
    if len(nihai) + len(mulga) != madde_sayisi:
        sorunlar.append(f"madde kayıp: nihai {len(nihai)} + mülga {len(mulga)} ≠ {madde_sayisi}")

    for alan in ("id", "atif"):
        tekrar = [v for v, n in Counter(k[alan] for k in kartlar).items() if n > 1]
        if tekrar:
            sorunlar.append(f"{alan} tekrarı: {', '.join(tekrar)}")
    for k in kartlar:
        bos = [a for a in ZORUNLU if not k[a]]
        if bos:
            sorunlar.append(f"boş alan: {k['id']} ({', '.join(bos)})")
        if not icerik_var_mi(k["text"]):
            sorunlar.append(f"içeriksiz kart: {k['id']}")
        if not ATIF.match(k["atif"]):
            sorunlar.append(f"atıf biçimi: {k['id']} → {k['atif']}")
        if not k["embed_text"].endswith(k["text"]) or not k["embed_text"].startswith(k["kisa_ad"]):
            sorunlar.append(f"embed_text kimlik + metin değil: {k['id']}")
        if k["text"] not in k["context"]:
            sorunlar.append(f"context kartın metnini içermiyor: {k['id']}")
        if any(k[a] and (DIPNOT.search(k[a]) or DONUSUM_COPU in k[a])
               for a in ("text", "giris", "baslik", "embed_text", "context")):
            sorunlar.append(f"dipnot izi: {k['id']}")
    buyukler = {k["id"] for k in kartlar if k["buyuk"]}
    asan = {k["id"] for k in kartlar if len(k["text"]) > CHUNK_MAKS}
    if buyukler != BILINEN_BUYUK:
        sorunlar.append(f"büyük listesi değişti: {', '.join(sorted(buyukler ^ BILINEN_BUYUK))}")
    if asan - buyukler:
        sorunlar.append(f"{CHUNK_MAKS}'ü aşıp işaretsiz: {', '.join(sorted(asan - buyukler))}")

    s = Counter(k["strateji"] for k in kartlar)
    belge = Counter(k["doc_id"] for k in kartlar)
    boylar = sorted(len(k["text"]) for k in kartlar)
    print(f"kapsama: %{kapsama * 100:.1f} ham · %{temiz_kr / belge_kr * 100:.1f} temiz "
          f"({ham_kr:,} / {belge_kr:,} kr; sınır %{KAPSAMA_SINIRI * 100:.0f})")
    print(f"madde: {madde_sayisi} = {len(nihai)} nihai + {len(mulga)} tamamen mülga "
          f"({', '.join(ad(a) for a in mulga)})")
    print(f"kart: {len(kartlar)} · madde {s['madde']} · fıkra {s['fikra']} · bent {s['bent']}")
    print("belge: " + " · ".join(f"{d} {n}" for d, n in sorted(belge.items())))
    print(f"boyut (text): min {boylar[0]} · medyan {boylar[len(boylar) // 2]} · maks {boylar[-1]} · "
          f"{CHUNK_MAKS}'ü aşan {len(asan)} (hepsi 'buyuk')")
    print(f"embed_text maks {max(len(k['embed_text']) for k in kartlar)} · "
          f"context maks {max(len(k['context']) for k in kartlar)} kr")

    if sorunlar:
        raise SystemExit("\nSORUNLU:\n  " + "\n  ".join(sorunlar))
    print("\nTüm otomatik kontroller geçti. Son adım — bu 10 kartı GÖZLE oku:")

    tohum = int(sys.argv[1]) if len(sys.argv) > 1 else 0
    for k in random.Random(tohum).sample(kartlar, 10):
        print(f"\n── {k['id']} · [{k['atif']}] · context {len(k['context'])} kr")
        print(k["embed_text"])


if __name__ == "__main__":
    main()
