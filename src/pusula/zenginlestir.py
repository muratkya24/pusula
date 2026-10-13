import json
import re
from collections import Counter
from itertools import groupby
from pathlib import Path

from pusula.chunk import geri_birlestir

KOK = Path(__file__).resolve().parents[2]
GIRDI = KOK / "data" / "interim" / "04_chunk" / "chunks.jsonl"
CIKTI = KOK / "data" / "processed" / "chunks.jsonl"

CONTEXT_MAKS = 2500

TARIH =r"\d{1,2}/\d{1,2}/\d{4}"

DIPNOT = re.compile(
    r"\((?:Değişik|Ek|Mülga|İptal)[^():]*:[^()]*" + TARIH + r"[^()]*\)"
    r"|\(" + TARIH + r"-\d+/\d+ md\.\)"
    r"|\([^()]*yerine işlenmiştir\.?\)"
    r"|\(…\)"
)

DONUSUM_COPU = "Error: Reference source not found"

DIPNOT_ISARETI = re.compile(r"(?<=[.:;,]) \(\d+\)$")

NUMARA = re.compile(r"^(?:\(\d+\)|([a-zçğıöşü])\1*\))")


def dipnot_temizle(metin: str) -> str:
    satirlar = []
    for ham in metin.split("\n"):
        s = DIPNOT.sub("", ham).replace(DONUSUM_COPU, "")
        s = DIPNOT_ISARETI.sub("", s)
        s = re.sub(r" {2,}", " ", s)
        s = re.sub(r" ([,.;:])", r"\1", s)
        s = s.strip()
        if not s:
            continue
        if s != ham and NUMARA.fullmatch(s):
            continue
        satirlar.append(s)
    return "\n".join(satirlar)


def icerik_var_mi(metin: str) -> bool:
    for s in metin.split("\n"):
        s = NUMARA.sub("", s)
        s = re.sub(r"\(\d+\)|\bila\b", "", s)
        if s.strip(" .,;:-"):
            return True
    return False


TUR_ATIF = {"": "m.", "GEÇİCİ": "geçici m.", "EK": "ek m."}
TUR_ETIKET = {"": "Madde", "GEÇİCİ": "Geçici Madde", "EK": "Ek Madde"}


def atif_etiketi(c: dict) -> str:
    atif = f"{c['kisa_ad']}, {TUR_ATIF[c['tur']]}{c['madde']}"
    if c["fikra"] is not None:
        atif += f"/{c['fikra']}"
    if c["bent"] is not None:
        atif += f"-{c['bent']}"
    return atif


def embed_metni(c: dict) -> str:
    kimlik = f"{c['kisa_ad']}, {TUR_ETIKET[c['tur']]} {c['madde']}"
    if c["baslik"]:
        kimlik += f" — {c['baslik']}"
    parcalar = [kimlik]
    if c["giris"]:
        parcalar.append(c["giris"])
    parcalar.append(c["text"])
    return "\n".join(parcalar)


def tam_metin(kartlar: list[dict]) -> str:
    return dipnot_temizle(geri_birlestir(kartlar))


def context_basamagi(madde_tam: str, fikra_tam: str | None) -> str:
    if len(madde_tam) <= CONTEXT_MAKS:
        return "madde"
    if fikra_tam is not None and len(fikra_tam) <= CONTEXT_MAKS:
        return "fikra"
    return "zincir"


def context_metni(c: dict, madde_tam: str, fikra_tam: str | None = None) -> str:
    baslik = f"{c['kisa_ad']} — {TUR_ETIKET[c['tur']]} {c['madde']}"
    if c["baslik"]:
        baslik += f": {c['baslik']}"

    basamak = context_basamagi(madde_tam, fikra_tam)
    if basamak == "madde":
        return baslik + "\n" + madde_tam
    if basamak == "fikra":
        return baslik + "\n" + fikra_tam

    parcalar = [baslik]
    if c["giris"]:
        parcalar.append(c["giris"])
    parcalar.append(c["text"])
    return "\n".join(parcalar)


def karti_hazirla(ham: dict, madde_tam: str, fikra_tam: str | None = None) -> dict:
    c = dict(ham)
    c["raw_text"] = ham["text"]
    c["text"] = dipnot_temizle(c["text"])
    for alan in ("giris", "baslik"):
        if c[alan]:
            c[alan] = dipnot_temizle(c[alan]) or None
    c["atif"] = atif_etiketi(c)
    c["embed_text"] = embed_metni(c)
    c["context"] = context_metni(c, madde_tam, fikra_tam)
    return c


def main() -> None:
    if not GIRDI.exists():
        raise SystemExit(f"HATA: {GIRDI.relative_to(KOK)} yok — önce Aşama 4'ü çalıştır.")
    with GIRDI.open(encoding="utf-8") as f:
        ham = [json.loads(satir) for satir in f]

    def madde_anahtari(c):
        return (c["doc_id"], c["tur"], c["madde"])

    gruplar = [list(g) for _, g in groupby(ham, key=madde_anahtari)]
    if len(gruplar) != len({madde_anahtari(c) for c in ham}):
        raise SystemExit("HATA: bir maddenin kartları dağınık — Aşama 4 çıktısının sırası bozuk.")

    kartlar = []
    ayiklanan = []
    context_dali = Counter()
    for grup in gruplar:
        madde_tam = tam_metin(grup)
        fikra_tamlari = {f: tam_metin(list(g))
                         for f, g in groupby(grup, key=lambda c: c["fikra"]) if f is not None}
        for h in grup:
            fikra_tam = fikra_tamlari[h["fikra"]] if h["strateji"] == "bent" else None
            k = karti_hazirla(h, madde_tam, fikra_tam)
            if not icerik_var_mi(k["text"]):
                ayiklanan.append(k["id"])
                continue
            kartlar.append(k)
            context_dali[context_basamagi(madde_tam, fikra_tam)] += 1

    CIKTI.parent.mkdir(parents=True, exist_ok=True)
    with CIKTI.open("w", encoding="utf-8") as f:
        for k in kartlar:
            f.write(json.dumps(k, ensure_ascii=False) + "\n")

    dipnot = sum(len(DIPNOT.findall(h["text"])) for h in ham)
    ek_once = sum(h["text"].count("(EK-") for h in ham)
    ek_sonra = sum(k["text"].count("(EK-") for k in kartlar)
    ctx_maks = max(len(k["context"]) for k in kartlar)
    print(f"okunan: {len(ham)} kart · {len(gruplar)} madde")
    print(f"ayıklanan (içeriksiz): {len(ayiklanan)} → {', '.join(ayiklanan) or '-'}")
    print(f"dipnot: {dipnot} silindi · (EK-x): {ek_once} → {ek_sonra}")
    print(f"context: tam madde {context_dali['madde']} · tam fıkra {context_dali['fikra']} · "
          f"atalar zinciri {context_dali['zincir']} kart · maks {ctx_maks} kr")
    print(f"\n{len(kartlar)} kart → {CIKTI.relative_to(KOK)}")

    sorunlar = []
    iz = [k["id"] for k in kartlar
          if any(k[a] and (DIPNOT.search(k[a]) or DONUSUM_COPU in k[a])
                 for a in ("text", "giris", "baslik", "embed_text", "context"))]
    if iz:
        sorunlar.append(f"dipnot izi: {', '.join(iz)}")
    if ek_once != ek_sonra:
        sorunlar.append(f"(EK-x) göndermesi kayboldu: {ek_once} → {ek_sonra}")
    for alan in ("id", "atif"):
        tekrar = [v for v, n in Counter(k[alan] for k in kartlar).items() if n > 1]
        if tekrar:
            sorunlar.append(f"{alan} tekrarı: {', '.join(tekrar)}")
    if sorunlar:
        raise SystemExit("SORUNLU: " + " | ".join(sorunlar))
    print("Otomatik kontroller geçti. Şimdi rastgele 10 kartın embed_text ve context'ini GÖZLE oku.")


if __name__ == "__main__":
    main()
