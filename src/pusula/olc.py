import argparse
import json

from pusula.ara import K, Arayici, arama_secenegi
from pusula.deney import KOK, deney_secenegi, madde_kimligi, secilen_deney

SORULAR = KOK / "eval" / "questions.jsonl"


def kartin_maddeleri(kart: dict) -> list[str]:
    if "maddeler" in kart:
        return kart["maddeler"]
    return [madde_kimligi(kart["doc_id"], kart["tur"], kart["madde"])]


def main() -> None:
    parser = argparse.ArgumentParser(description="Hit@5 ölçümü.")
    deney_secenegi(parser)
    arama_secenegi(parser)
    args = parser.parse_args()
    deney = secilen_deney(args)

    if not SORULAR.exists():
        raise SystemExit(f"HATA: {SORULAR.relative_to(KOK)} yok.")
    with SORULAR.open(encoding="utf-8") as f:
        sorular = [json.loads(satir) for satir in f]
    sorular = [s for s in sorular if s["answerable"]]

    isabet, hepsi, kacanlar = 0, 0, []
    ag, karakter = 0, 0
    with Arayici(deney, args.arama, args.kirp) as arayici:
        koleksiyon = arayici.deney.koleksiyon
        for s in sorular:
            kartlar = arayici.ara(s["question"])
            gelen = [m for k in kartlar for m in kartin_maddeleri(k)]
            ag += len(set(gelen))
            karakter += sum(len(k["text"]) for k in kartlar)
            bulunan = [m for m in s["expected"] if m in gelen]
            isabet += bool(bulunan)
            hepsi += len(bulunan) == len(s["expected"])
            if not bulunan:
                kacanlar.append((s, gelen))

    n = len(sorular)
    print(f"Hit@{K} = {isabet}/{n} = %{100 * isabet / n:.1f}   "
          f"(arama: {args.arama}{f', kırp {args.kirp}' if args.kirp else ''} · "
          f"koleksiyon: {koleksiyon} · cevaplanabilir {n} soru)")
    print(f"Beklenenlerin hepsi ilk {K}'te: {hepsi}/{n} = %{100 * hepsi / n:.1f}")
    print(f"Ağ: ilk {K} kart soru başına ortalama {ag / n:.1f} ayrı maddeye dokunuyor, "
          f"{karakter / n:.0f} karakter")

    if kacanlar:
        print(f"\nKaçan {len(kacanlar)} soru (beklenen madde ilk {K}'te yok):")
        for s, gelen in kacanlar:
            print(f"  {s['id']}  {s['question']}")
            print(f"       beklenen: {', '.join(s['expected'])}")
            print(f"       gelen:    {', '.join(gelen)}")


if __name__ == "__main__":
    main()
