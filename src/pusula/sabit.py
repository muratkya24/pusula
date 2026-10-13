import json
from itertools import groupby

from pusula.deney import KOK, Deney, madde_kimligi
from pusula.zenginlestir import TUR_ATIF, dipnot_temizle, icerik_var_mi, tam_metin

GIRDI = KOK / "data" / "interim" / "04_chunk" / "chunks.jsonl"
PARCA = 1500
DENEY = Deney(f"sabit{PARCA}")

TUR_BELGE = {"": "MADDE", "GEÇİCİ": "GEÇİCİ MADDE", "EK": "EK MADDE"}


def madde_blogu(grup: list[dict]) -> str | None:
    govde = tam_metin(grup)
    if not icerik_var_mi(govde):
        return None
    ilk = grup[0]
    baslik = dipnot_temizle(ilk["baslik"]) if ilk["baslik"] else ""
    blok = f"{TUR_BELGE[ilk['tur']]} {ilk['madde']}- {govde}"
    return f"{baslik}\n{blok}" if baslik else blok


def belge_metni(gruplar: list[list[dict]]) -> tuple[str, list[tuple[int, int, dict]]]:
    metin, araliklar = "", []
    for grup in gruplar:
        blok = madde_blogu(grup)
        if blok is None:
            continue
        if metin:
            metin += "\n\n"
        araliklar.append((len(metin), len(metin) + len(blok), grup[0]))
        metin += blok
    return metin, araliklar


def atif_etiketi(dokunulan: list[dict]) -> str:
    def etiket(c):
        return f"{TUR_ATIF[c['tur']]}{c['madde']}"
    ilk, son = dokunulan[0], dokunulan[-1]
    aralik = etiket(ilk) if ilk is son else f"{etiket(ilk)} – {etiket(son)}"
    return f"{ilk['kisa_ad']}, {aralik}"


def belgeyi_kes(doc_id: str, gruplar: list[list[dict]]) -> list[dict]:
    metin, araliklar = belge_metni(gruplar)
    parcalar = []
    for sira, bas in enumerate(range(0, len(metin), PARCA), 1):
        son = min(bas + PARCA, len(metin))
        dokunulan = [c for b, s, c in araliklar if b < son and s > bas]
        ilk = gruplar[0][0]
        parcalar.append({
            "id": f"{DENEY.ad}-{doc_id}-{sira:03d}",
            "doc_id": doc_id,
            "kanun": ilk["kanun"],
            "kisa_ad": ilk["kisa_ad"],
            "sira": sira,
            "maddeler": [madde_kimligi(doc_id, c["tur"], c["madde"]) for c in dokunulan],
            "baslik": None,
            "text": metin[bas:son],
            "strateji": DENEY.ad,
            "atif": atif_etiketi(dokunulan) if dokunulan else ilk["kisa_ad"],
            "embed_text": metin[bas:son],
        })
    if "".join(p["text"] for p in parcalar) != metin:
        raise SystemExit(f"SORUNLU: {doc_id} — parçalar yan yana konunca metin geri çıkmıyor.")
    return parcalar


def main() -> None:
    if not GIRDI.exists():
        raise SystemExit(f"HATA: {GIRDI.relative_to(KOK)} yok — önce Aşama 4'ü çalıştır.")
    with GIRDI.open(encoding="utf-8") as f:
        ham = [json.loads(satir) for satir in f]

    parcalar = []
    print(f"{'doc_id':<18}{'karakter':>10}{'parça':>7}")
    for doc_id, belge in groupby(ham, key=lambda c: c["doc_id"]):
        gruplar = [list(g) for _, g in groupby(belge, key=lambda c: (c["tur"], c["madde"]))]
        yeni = belgeyi_kes(doc_id, gruplar)
        print(f"{doc_id:<18}{sum(len(p['text']) for p in yeni):>10}{len(yeni):>7}")
        parcalar += yeni

    DENEY.kartlar.parent.mkdir(parents=True, exist_ok=True)
    with DENEY.kartlar.open("w", encoding="utf-8") as f:
        for p in parcalar:
            f.write(json.dumps(p, ensure_ascii=False) + "\n")

    dokunma = [len(p["maddeler"]) for p in parcalar]
    print(f"\n{len(parcalar)} parça × en çok {PARCA} kr → {DENEY.kartlar.relative_to(KOK)}")
    print(f"bir parça ortalama {sum(dokunma) / len(dokunma):.1f} maddeye dokunuyor "
          f"(en çok {max(dokunma)})")

    sorunlar = []
    if len({p["id"] for p in parcalar}) != len(parcalar):
        sorunlar.append("id tekrarı")
    if any(not p["maddeler"] for p in parcalar):
        sorunlar.append("hiçbir maddeye dokunmayan parça")
    if any(len(p["text"]) > PARCA for p in parcalar):
        sorunlar.append(f"{PARCA} karakteri aşan parça")
    if sorunlar:
        raise SystemExit("SORUNLU: " + " | ".join(sorunlar))
    print("Otomatik kontroller geçti (metin birebir geri çıkıyor, her parça en az bir maddeye dokunuyor).")


if __name__ == "__main__":
    main()
