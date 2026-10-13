import json
import re
import unicodedata
from pathlib import Path

KOK = Path(__file__).resolve().parents[2]
GIRDI = KOK / "data" / "interim" / "01_ham"
CIKTI = KOK / "data" / "interim" / "02_paragraf"

KUYRUK_SINIRI = 0.05

TIRE_CESITLERI = str.maketrans(dict.fromkeys("‐‑‒–—―−", "-"))

BOSLUK = re.compile(r"\s+")


TR_BUYUK = str.maketrans({"i": "İ", "ı": "I"})


def tr_buyuk(metin: str) -> str:
    return metin.translate(TR_BUYUK).upper()


TR_KUCUK = str.maketrans({"I": "ı", "İ": "i"})


def tr_kucuk(metin: str) -> str:
    return metin.translate(TR_KUCUK).lower()


def normalize(satir: str) -> str:
    satir = unicodedata.normalize("NFC", satir)
    satir = satir.translate(TIRE_CESITLERI)
    satir = BOSLUK.sub(" ", satir)
    return satir.strip()


MADDE_SATIRI = re.compile(r"^(?:(?:EK|GEÇİCİ) )?MADDE \d")

KUYRUK_ISARETI = re.compile(
    r"CETVEL"
    r"|EK VE DEĞİŞİKLİK GETİREN"
    r"|Yayımlandığı Resmî Gazete"
    r"|^_{5,}"
    r"|Ekleri için tıklayınız"
)


def kuyruk_kes(satirlar: list[str]) -> tuple[list[str], list[str]]:
    madde_satirlari = [i for i, s in enumerate(satirlar) if MADDE_SATIRI.match(s)]
    if not madde_satirlari:
        raise ValueError("Hiç MADDE satırı bulunamadı — kuyruk aranamaz.")

    son_madde = madde_satirlari[-1]
    for i in range(son_madde + 1, len(satirlar)):
        if KUYRUK_ISARETI.search(satirlar[i]):
            return satirlar[:i], satirlar[i:]
    return satirlar, []


def bos_at(satirlar: list[str]) -> list[dict]:
    return [{"satir": i, "metin": s} for i, s in enumerate(satirlar, start=1) if s]


def main() -> None:
    dosyalar = sorted(GIRDI.glob("*.txt"))
    if not dosyalar:
        raise SystemExit(f"HATA: {GIRDI.relative_to(KOK)}/ boş — önce Aşama 1'i çalıştır.")

    CIKTI.mkdir(parents=True, exist_ok=True)
    for eski in CIKTI.glob("*.jsonl"):
        eski.unlink()

    print(f"{'doc_id':<18}{'ham':>6}{'boş':>6}{'kuyruk':>8}{'kalan':>7}{'kesilen':>9}  kuyruk başı")
    sorunlu = []
    for yol in dosyalar:
        doc_id = yol.stem
        ham = yol.read_text(encoding="utf-8").removesuffix("\n").split("\n")
        satirlar = [normalize(s) for s in ham]
        govde, kuyruk = kuyruk_kes(satirlar)
        kayitlar = bos_at(govde)

        with (CIKTI / f"{doc_id}.jsonl").open("w", encoding="utf-8") as f:
            for k in kayitlar:
                f.write(json.dumps(k, ensure_ascii=False) + "\n")

        oran = sum(map(len, kuyruk)) / sum(map(len, satirlar))
        bos = len(govde) - len(kayitlar)
        bas = kuyruk[0][:40] if kuyruk else "-"
        print(f"{doc_id:<18}{len(ham):>6}{bos:>6}{len(kuyruk):>8}{len(kayitlar):>7}{oran:>9.1%}  {bas}")
        if oran > KUYRUK_SINIRI:
            sorunlu.append(doc_id)

    print(f"\n{len(dosyalar)} belge → {CIKTI.relative_to(KOK)}/")
    if sorunlu:
        raise SystemExit(f"SORUNLU: {', '.join(sorunlu)} — kuyruk sınırdan ({KUYRUK_SINIRI:.0%}) "
                         "büyük, yanlış yerden kesilmiş olabilir.")
    print("Otomatik kontroller geçti. Şimdi .jsonl dosyalarını GÖZLE oku.")


if __name__ == "__main__":
    main()
