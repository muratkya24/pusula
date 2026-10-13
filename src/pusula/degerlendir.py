import argparse
import json
import statistics
from datetime import datetime
from pathlib import Path

from pusula.ara import K, Arayici, arama_secenegi
from pusula.cevapla import CIKTI_MAKS, KURALLAR, cevapla
from pusula.deney import KOK, deney_secenegi, secilen_deney

SORULAR = KOK / "eval" / "questions.jsonl"
SONUCLAR = KOK / "eval" / "sonuclar"


def calistir(args: argparse.Namespace, cikti: Path) -> None:
    with SORULAR.open(encoding="utf-8") as f:
        sorular = [json.loads(satir) for satir in f]
    if args.sorular:
        istenen = args.sorular.split(",")
        sorular = [s for s in sorular if s["id"] in istenen]

    cikti.parent.mkdir(parents=True, exist_ok=True)
    with Arayici(secilen_deney(args), args.arama, args.kirp) as arayici, \
            cikti.open("w", encoding="utf-8") as f:
        for sira, soru in enumerate(sorular, 1):
            s = cevapla(soru["question"], arayici)
            if sira == 1:
                kunye = {"tarih": datetime.now().isoformat(timespec="seconds"),
                         "model": s["model"], "koleksiyon": arayici.deney.koleksiyon,
                         "arama": args.arama, "kirp": args.kirp, "kart": K,
                         "cikti_maks": CIKTI_MAKS, "kurallar": KURALLAR}
                f.write(json.dumps({"kunye": kunye}, ensure_ascii=False) + "\n")
            kayit = {"sira": sira, "id": soru["id"], "answerable": soru["answerable"],
                     "expected": soru["expected"], **s}
            f.write(json.dumps(kayit, ensure_ascii=False) + "\n")
            f.flush()
            durum = "ret  " if s["ret"] else "cevap"
            print(f"{sira:>3}/{len(sorular)}  {soru['id']}  {durum}  {s['sure']['toplam_sn']:5.1f} sn",
                  flush=True)


def atif_maddeleri(s: dict) -> set[str]:
    maddeler = set()
    for atif in s["atiflar"]:
        for etiket, kaynak_maddeleri in zip(s["kaynaklar"], s["kaynak_maddeleri"]):
            if atif == etiket or atif.startswith((etiket + "/", etiket + "-")):
                maddeler.update(kaynak_maddeleri)
    return maddeler


def yuzde(pay: int, payda: int) -> str:
    return f"{pay}/{payda} = %{100 * pay / payda:.1f}" if payda else "0/0"


def hiz(kayitlar: list[dict], ne: str) -> float:
    def okunan(s):
        return s["sure"][f"{ne}_token"] - (s["sure"]["girdi_onbellek"] if ne == "girdi" else 0)
    return sum(okunan(s) for s in kayitlar) / sum(s["sure"][f"{ne}_sn"] for s in kayitlar)


def rapor(dosya: Path) -> None:
    with dosya.open(encoding="utf-8") as f:
        satirlar = [json.loads(satir) for satir in f]
    kunye, kayitlar = satirlar[0]["kunye"], satirlar[1:]
    print(f"\n{dosya.relative_to(KOK) if dosya.is_relative_to(KOK) else dosya}")
    print(f"{kunye['tarih']} · model: {kunye['model']} · koleksiyon: {kunye['koleksiyon']} · "
          f"arama: {kunye['arama']} · {kunye['kart']} kart · çıktı sınırı {kunye['cikti_maks']} token")

    var = [s for s in kayitlar if s["answerable"]]
    yok = [s for s in kayitlar if not s["answerable"]]
    print(f"\n── Ret davranışı ({len(var)} cevaplanabilir, {len(yok)} cevaplanamaz soru)")
    dogru_ret = [s for s in yok if s["ret"]]
    print(f"Doğru ret  (cevaplanamazı reddetti):    {yuzde(len(dogru_ret), len(yok))}   hedef ≥ %80")
    yanlis_ret = [s for s in var if s["ret"]]
    print(f"Yanlış ret (cevaplanabiliri reddetti):  {yuzde(len(yanlis_ret), len(var))}   hedef ≤ %10")
    arama_kacirdi = [s for s in yanlis_ret
                     if not set(s["expected"]) & {m for km in s["kaynak_maddeleri"] for m in km}]
    model_kacirdi = [s for s in yanlis_ret if s not in arama_kacirdi]
    print(f"    arama kaçırdı (doğru madde modele gitmedi): {len(arama_kacirdi)}  "
          f"{' '.join(s['id'] for s in arama_kacirdi)}")
    print(f"    model kaçırdı (doğru madde önündeydi):      {len(model_kacirdi)}  "
          f"{' '.join(s['id'] for s in model_kacirdi)}")
    uydurdu = [s for s in yok if not s["ret"]]
    if uydurdu:
        print(f"    cevaplanamaza cevap verdi: {' '.join(s['id'] for s in uydurdu)}")

    cevaplar = [s for s in var if not s["ret"]]
    print(f"\n── Kaynak gösterme (cevap verilen {len(cevaplar)} cevaplanabilir soru)")
    print(f"En az bir atıf var:               {yuzde(sum(not s['atifsiz'] for s in cevaplar), len(cevaplar))}")
    isabet = [s for s in cevaplar if set(s["expected"]) & atif_maddeleri(s)]
    print(f"Atıf beklenen maddeyi gösteriyor: {yuzde(len(isabet), len(cevaplar))}")
    uydurma = [s for s in kayitlar if s["gecersiz_atiflar"]]
    print(f"Uydurma atıf içeren cevap ({len(kayitlar)} soruda): {len(uydurma)}")
    for s in uydurma:
        print(f"    {s['id']}: {' · '.join(s['gecersiz_atiflar'])}")
    iskalar = [s for s in cevaplar if s not in isabet]
    if iskalar:
        print(f"    atfı beklenen maddeyi göstermeyenler: {' '.join(s['id'] for s in iskalar)}")
    kesilen = [s for s in kayitlar if s["kesildi"]]
    print(f"Sınırda kesilen cevap: {len(kesilen)}  {' '.join(s['id'] for s in kesilen)}")

    def ozet(ad: str, grup: list[dict]) -> None:
        if not grup:
            return
        sureler = sorted(s["sure"]["toplam_sn"] for s in grup)
        p90 = sureler[min(len(sureler) - 1, round(0.9 * (len(sureler) - 1)))]
        print(f"{ad:<22}{len(grup):>3} soru · p50 {statistics.median(sureler):5.1f} sn · "
              f"p90 {p90:5.1f} · en kısa {sureler[0]:5.1f} · en uzun {sureler[-1]:5.1f}")

    print("\n── Süre (hedef: p50 ≤ 20 sn)")
    ozet("Bütün sorular", kayitlar)
    ozet("  cevap verilenler", [s for s in kayitlar if not s["ret"]])
    ozet("  reddedilenler", [s for s in kayitlar if s["ret"]])
    n = len(kayitlar)
    for ne, ad in (("girdi", "Girdi (okuma)"), ("cikti", "Çıktı (yazma)")):
        print(f"{ad}: soru başına ort. {sum(s['sure'][f'{ne}_token'] for s in kayitlar) / n:6.0f} token · "
              f"{sum(s['sure'][f'{ne}_sn'] for s in kayitlar) / n:5.1f} sn · {hiz(kayitlar, ne):5.1f} token/sn")
    print(f"Girdinin önbellekten gelen kısmı: soru başına ort. "
          f"{sum(s['sure']['girdi_onbellek'] for s in kayitlar) / n:.0f} token (okunmadı, süreye girmez)")
    print(f"Arama: soru başına ort. {sum(s['sure']['arama_sn'] for s in kayitlar) / n:.2f} sn")
    if n >= 20:
        ilk, son = kayitlar[:10], kayitlar[-10:]
        print(f"Isınma: ilk 10 soru girdi {hiz(ilk, 'girdi'):.1f} / çıktı {hiz(ilk, 'cikti'):.1f} token/sn · "
              f"son 10 soru girdi {hiz(son, 'girdi'):.1f} / çıktı {hiz(son, 'cikti'):.1f} token/sn")
    print(f"Toplam çalışma: {sum(s['sure']['toplam_sn'] for s in kayitlar) / 60:.1f} dakika")


def main() -> None:
    parser = argparse.ArgumentParser(description="Test setini cevaplatır ve otomatik ölçüleri çıkarır.")
    deney_secenegi(parser)
    arama_secenegi(parser)
    parser.add_argument("--rapor", nargs="?", const="son", metavar="DOSYA",
                        help="çalıştırma, yalnız kayıttan rapor çıkar (dosya verilmezse son kayıt)")
    parser.add_argument("--sorular", metavar="q01,q58", help="yalnız bu sorular (deneme için)")
    parser.add_argument("--cikti", type=Path, help="kaydın yazılacağı dosya (deneme için)")
    args = parser.parse_args()

    if args.rapor:
        kayitlar = sorted(SONUCLAR.glob("*.jsonl"))
        if args.rapor == "son" and not kayitlar:
            raise SystemExit(f"HATA: {SONUCLAR.relative_to(KOK)}/ boş — önce ölçüm çalıştırılmalı.")
        return rapor(kayitlar[-1] if args.rapor == "son" else Path(args.rapor))

    deney = secilen_deney(args)
    ad = f"{datetime.now():%Y-%m-%d_%H%M}_{deney.koleksiyon}_{args.arama}.jsonl"
    cikti = args.cikti or SONUCLAR / ad
    calistir(args, cikti)
    rapor(cikti)


if __name__ == "__main__":
    main()
