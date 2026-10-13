import json
import re
from collections import Counter
from pathlib import Path

from pusula.normalize import tr_buyuk

KOK = Path(__file__).resolve().parents[2]
GIRDI = KOK / "data" / "interim" / "02_paragraf"
CIKTI = KOK / "data" / "interim" / "03_madde"
BELGELER = KOK / "data" / "belgeler.json"

BEKLENEN_MADDE = 230
BASLIKSIZ_SINIRI = 0.10

MADDE = re.compile(
    r"^(?:(EK|GEÇİCİ) )?"
    r"MADDE "
    r"(\d+(?:/[A-ZÇĞİÖŞÜ])?"
    r"(?: ?- ?\d+(?= ?-))?)"
    r" ?- ?"
)


def madde_coz(satir: str) -> dict | None:
    m = MADDE.match(satir)
    if m is None:
        return None
    return {
        "tur": m.group(1) or "",
        "no": m.group(2).replace(" ", ""),
        "kalan": satir[m.end():],
    }


BOLUM = re.compile(r"^\S+ (?:BÖLÜM|KISIM)$")

FIKRA_BENT_BASI = re.compile(r"^(?:\(\d+\)|[a-zçğıöşü]\))")

BASLIK_MAKS = 200


def baslik_bul(satirlar: list[str], i: int) -> str | None:
    if i < 1:
        return None
    aday = satirlar[i - 1]

    if madde_coz(aday) or BOLUM.match(aday):
        return None
    if aday.endswith((".", ":", ";")):
        return None
    if FIKRA_BENT_BASI.match(aday):
        return None
    if len(aday) >= BASLIK_MAKS:
        return None
    if i >= 2 and BOLUM.match(satirlar[i - 2]):
        return None
    return aday


def maddelere_bol(kayitlar: list[dict]) -> list[dict]:
    metinler = [k["metin"] for k in kayitlar]
    cozumler = [madde_coz(s) for s in metinler]
    madde_yerleri = [i for i, c in enumerate(cozumler) if c]

    yapi = set()
    for i, s in enumerate(metinler):
        if BOLUM.match(s):
            yapi.update((i, i + 1))
    basliklar = {}
    for i in madde_yerleri:
        basliklar[i] = baslik_bul(metinler, i)
        if basliklar[i] is not None:
            yapi.add(i - 1)

    maddeler = []
    sonlar = madde_yerleri[1:] + [len(metinler)]
    for bas, son in zip(madde_yerleri, sonlar):
        c = cozumler[bas]
        govde = [c["kalan"]] if c["kalan"] else []
        govde += [metinler[j] for j in range(bas + 1, son) if j not in yapi]
        maddeler.append({
            "tur": c["tur"],
            "no": c["no"],
            "baslik": basliklar[bas],
            "govde": "\n".join(govde),
            "satir": kayitlar[bas]["satir"],
        })
    return maddeler


def belge_kaydi(doc_id: str, belgeler: dict, kayitlar: list[dict]) -> dict:
    kayit = belgeler.get(doc_id)
    if kayit is None:
        raise ValueError(f"{doc_id}: belgeler.json'da kaydı yok — kanun adı olmadan devam edilmez.")

    ilk_madde = next(i for i, k in enumerate(kayitlar) if madde_coz(k["metin"]))
    bas = tr_buyuk(" ".join(k["metin"] for k in kayitlar[:ilk_madde]))
    if tr_buyuk(kayit["ad"]) not in bas:
        raise ValueError(f"{doc_id}: kayıttaki ad belgenin başlığında yok: {kayit['ad']!r}")
    if kayit["sayi"] and kayit["sayi"] not in bas:
        raise ValueError(f"{doc_id}: kayıttaki sayı ({kayit['sayi']}) belgenin künyesinde yok.")
    return kayit


def aralik(no: str) -> tuple[int, int]:
    if "-" in no:
        bas, son = no.split("-")
        return int(bas), int(son)
    n = int(no.split("/")[0])
    return n, n


def denetle(maddeler: list[dict]) -> dict:
    anahtarlar = [(m["tur"], m["no"]) for m in maddeler]
    tekrar = [f"{t} {n}".strip() for (t, n), c in Counter(anahtarlar).items() if c > 1]

    atlama = []
    son_gorulen = {}
    for m in maddeler:
        bas, bitis = aralik(m["no"])
        onceki = son_gorulen.get(m["tur"])
        if onceki is None:
            beklenen = 1
        elif "/" in m["no"]:
            beklenen = onceki[1]
        else:
            beklenen = onceki[1] + 1
        if bas != beklenen:
            atlama.append(f"{m['tur']} {onceki[0] if onceki else '-'}→{m['no']}".strip())
        son_gorulen[m["tur"]] = (m["no"], bitis)

    return {
        "madde": len(maddeler),
        "basliksiz": sum(1 for m in maddeler if m["baslik"] is None),
        "tekrar": tekrar,
        "atlama": atlama,
        "bos": [f"{m['tur']} {m['no']}".strip() for m in maddeler if not m["govde"].strip()],
    }


def main() -> None:
    dosyalar = sorted(GIRDI.glob("*.jsonl"))
    if not dosyalar:
        raise SystemExit(f"HATA: {GIRDI.relative_to(KOK)}/ boş — önce Aşama 2'yi çalıştır.")

    belgeler = json.loads(BELGELER.read_text(encoding="utf-8"))

    CIKTI.mkdir(parents=True, exist_ok=True)
    for eski in CIKTI.glob("*.json"):
        eski.unlink()

    print(f"{'doc_id':<18}{'madde':>6}{'başlıksız':>14}  sorunlar")
    sorunlu = []
    toplam = toplam_basliksiz = 0
    for yol in dosyalar:
        doc_id = yol.stem
        with yol.open(encoding="utf-8") as f:
            kayitlar = [json.loads(satir) for satir in f]
        belge = belge_kaydi(doc_id, belgeler, kayitlar)
        maddeler = maddelere_bol(kayitlar)

        with (CIKTI / f"{doc_id}.json").open("w", encoding="utf-8") as f:
            json.dump({"doc_id": doc_id, "belge": belge, "maddeler": maddeler},
                      f, ensure_ascii=False, indent=2)

        s = denetle(maddeler)
        toplam += s["madde"]
        toplam_basliksiz += s["basliksiz"]
        sorunlar = [f"{ad}: {', '.join(s[ad])}" for ad in ("tekrar", "atlama", "bos") if s[ad]]
        oran = s["basliksiz"] / s["madde"]
        print(f"{doc_id:<18}{s['madde']:>6}{s['basliksiz']:>7} ({oran:>4.0%})  {' | '.join(sorunlar) or '-'}")
        if sorunlar:
            sorunlu.append(doc_id)

    oran = toplam_basliksiz / toplam
    print(f"{'TOPLAM':<18}{toplam:>6}{toplam_basliksiz:>7} ({oran:>4.0%})")
    print(f"\n{len(dosyalar)} belge → {CIKTI.relative_to(KOK)}/")

    if toplam != BEKLENEN_MADDE:
        sorunlu.append(f"toplam madde {toplam}, beklenen {BEKLENEN_MADDE}")
    if oran >= BASLIKSIZ_SINIRI:
        sorunlu.append(f"başlıksız oranı {oran:.0%} (sınır {BASLIKSIZ_SINIRI:.0%})")
    if sorunlu:
        raise SystemExit(f"SORUNLU: {'; '.join(sorunlu)}")
    print("Otomatik kontroller geçti. Şimdi .json dosyalarını GÖZLE oku.")


if __name__ == "__main__":
    main()
