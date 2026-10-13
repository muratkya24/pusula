import json
import re
from collections import Counter
from pathlib import Path

KOK = Path(__file__).resolve().parents[2]
GIRDI = KOK / "data" / "interim" / "03_madde"
CIKTI = KOK / "data" / "interim" / "04_chunk" / "chunks.jsonl"

CHUNK_MAKS = 1400

TUR_KISALTMA = {"": "m", "GEÇİCİ": "gm", "EK": "em"}

FIKRA = re.compile(r"^\((\d+)\) ")


def fikralara_bol(govde: str) -> list[dict]:
    fikralar = []
    bekleyen = []
    for satir in govde.split("\n"):
        m = FIKRA.match(satir)
        if m:
            fikralar.append({"no": m.group(1), "satirlar": bekleyen + [satir]})
            bekleyen = []
        elif fikralar:
            fikralar[-1]["satirlar"].append(satir)
        else:
            bekleyen.append(satir)

    numaralar = [int(f["no"]) for f in fikralar]
    if numaralar != list(range(1, len(fikralar) + 1)):
        return []
    return [{"no": f["no"], "metin": "\n".join(f["satirlar"])} for f in fikralar]


ALFABE = "abcçdefgğhıijklmnoöprsştuüvyz"
BENT_SIRASI = [harf * n for n in (1, 2, 3) for harf in ALFABE]

BENT = re.compile(r"^(([a-zçğıöşü])\2*)\) ")


def bentlere_bol(fikra: str) -> dict | None:
    giris = []
    bentler = []
    for satir in fikra.split("\n"):
        m = BENT.match(satir)
        if m:
            bentler.append({"harf": m.group(1), "satirlar": [satir]})
        elif bentler:
            bentler[-1]["satirlar"].append(satir)
        else:
            giris.append(satir)

    harfler = [b["harf"] for b in bentler]
    if not bentler or harfler != BENT_SIRASI[:len(harfler)]:
        return None
    return {
        "giris": "\n".join(giris),
        "bentler": [{"harf": b["harf"], "metin": "\n".join(b["satirlar"])} for b in bentler],
    }


def chunk_id(doc_id: str, madde: dict, fikra: str | None = None, bent: str | None = None) -> str:
    no = madde["no"].replace("/", "").lower()
    parca = f"{doc_id}-{TUR_KISALTMA[madde['tur']]}{no}"
    if fikra is not None:
        parca += f"-f{fikra}"
    if bent is not None:
        parca += f"-b{bent}"
    return parca


def maddeyi_parcala(doc_id: str, belge: dict, madde: dict) -> list[dict]:
    def kayit(text, strateji, fikra=None, bent=None, giris=None, buyuk=False):
        return {
            "id": chunk_id(doc_id, madde, fikra, bent),
            "doc_id": doc_id,
            "kanun": belge["ad"],
            "kisa_ad": belge["kisa_ad"],
            "tur": madde["tur"],
            "madde": madde["no"],
            "fikra": fikra,
            "bent": bent,
            "baslik": madde["baslik"],
            "giris": giris,
            "text": text,
            "strateji": strateji,
            "buyuk": buyuk,
            "kaynak_dosya": belge["kaynak_dosya"],
            "indirme_tarihi": belge["indirme_tarihi"],
            "satir": madde["satir"],
        }

    govde = madde["govde"]
    if len(govde) <= CHUNK_MAKS:
        return [kayit(govde, "madde")]

    fikralar = fikralara_bol(govde)
    if not fikralar:
        return [kayit(govde, "madde", buyuk=True)]

    chunklar = []
    for f in fikralar:
        if len(f["metin"]) <= CHUNK_MAKS:
            chunklar.append(kayit(f["metin"], "fikra", fikra=f["no"]))
            continue
        b = bentlere_bol(f["metin"])
        if b is None:
            chunklar.append(kayit(f["metin"], "fikra", fikra=f["no"], buyuk=True))
            continue
        for bent in b["bentler"]:
            chunklar.append(kayit(bent["metin"], "bent", fikra=f["no"], bent=bent["harf"],
                                  giris=b["giris"], buyuk=len(bent["metin"]) > CHUNK_MAKS))
    return chunklar


def geri_birlestir(chunklar: list[dict]) -> str:
    parcalar = []
    girisi_eklenen_fikra = None
    for c in chunklar:
        if c["giris"] and c["fikra"] != girisi_eklenen_fikra:
            parcalar.append(c["giris"])
            girisi_eklenen_fikra = c["fikra"]
        parcalar.append(c["text"])
    return "\n".join(parcalar)


def main() -> None:
    dosyalar = sorted(GIRDI.glob("*.json"))
    if not dosyalar:
        raise SystemExit(f"HATA: {GIRDI.relative_to(KOK)}/ boş — önce Aşama 3'ü çalıştır.")

    print(f"{'doc_id':<18}{'madde':>7}{'fıkra':>7}{'bent':>6}{'toplam':>8}{'büyük':>7}")
    tum = []
    kapsama_hatasi = []
    for yol in dosyalar:
        d = json.loads(yol.read_text(encoding="utf-8"))
        belge_chunklari = []
        for madde in d["maddeler"]:
            chunklar = maddeyi_parcala(d["doc_id"], d["belge"], madde)
            if geri_birlestir(chunklar) != madde["govde"]:
                kapsama_hatasi.append(chunklar[0]["id"])
            belge_chunklari += chunklar

        s = Counter(c["strateji"] for c in belge_chunklari)
        buyuk = sum(c["buyuk"] for c in belge_chunklari)
        print(f"{d['doc_id']:<18}{s['madde']:>7}{s['fikra']:>7}{s['bent']:>6}"
              f"{len(belge_chunklari):>8}{buyuk:>7}")
        tum += belge_chunklari

    CIKTI.parent.mkdir(parents=True, exist_ok=True)
    with CIKTI.open("w", encoding="utf-8") as f:
        for c in tum:
            f.write(json.dumps(c, ensure_ascii=False) + "\n")

    s = Counter(c["strateji"] for c in tum)
    buyukler = [c for c in tum if c["buyuk"]]
    print(f"{'TOPLAM':<18}{s['madde']:>7}{s['fikra']:>7}{s['bent']:>6}{len(tum):>8}{len(buyukler):>7}")

    boylar = sorted(len(c["text"]) for c in tum)
    kucuk = sum(1 for b in boylar if b < 200)
    print(f"\nboyut: min {boylar[0]} · medyan {boylar[len(boylar) // 2]} · maks {boylar[-1]}"
          f" · <200 kr: {kucuk} ({kucuk / len(boylar):.0%})")
    print("büyük:", ", ".join(f"{c['id']} ({len(c['text'])})" for c in buyukler) or "-")
    print(f"\n{len(tum)} chunk → {CIKTI.relative_to(KOK)}")

    sorunlar = []
    if kapsama_hatasi:
        sorunlar.append(f"kapsama tutmuyor: {', '.join(kapsama_hatasi)}")
    tekrar = [i for i, n in Counter(c["id"] for c in tum).items() if n > 1]
    if tekrar:
        sorunlar.append(f"ID tekrarı: {', '.join(tekrar)}")
    bos = [c["id"] for c in tum if not c["text"].strip()]
    if bos:
        sorunlar.append(f"boş chunk: {', '.join(bos)}")
    if sorunlar:
        raise SystemExit("SORUNLU: " + " | ".join(sorunlar))
    print("Otomatik kontroller geçti (kapsama birebir). Şimdi rastgele 10 chunk'ı GÖZLE oku.")


if __name__ == "__main__":
    main()
