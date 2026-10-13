import re
from pathlib import Path

from bs4 import BeautifulSoup
from docx import Document

KOK = Path(__file__).resolve().parents[2]
GIRDI = KOK / "data" / "hazir"
CIKTI = KOK / "data" / "interim" / "01_ham"


def oku_docx(yol: Path) -> list[str]:
    belge = Document(yol)
    return [p.text for p in belge.paragraphs]


KAYNAK_BOSLUGU = re.compile(r"[ \t\r\n]+")


def oku_html(yol: Path) -> list[str]:
    metin = yol.read_bytes().decode("utf-16")
    soup = BeautifulSoup(metin, "html.parser")
    return [KAYNAK_BOSLUGU.sub(" ", p.get_text()).strip() for p in soup.find_all("p")]


OKUYUCULAR = {
    ".docx": oku_docx,
    ".html": oku_html,
}


def yaz(paragraflar: list[str], yol: Path) -> None:
    for i, p in enumerate(paragraflar):
        if "\n" in p:
            raise ValueError(f"{yol.name}: {i}. paragraf satır sonu içeriyor: {p[:60]!r}")
    yol.parent.mkdir(parents=True, exist_ok=True)
    yol.write_text("\n".join(paragraflar) + "\n", encoding="utf-8")


BOZUK_HARFLER = set("þÞýÝðÐÃÄÅ�")
TURKCE_HARFLER = set("çğıöşüÇĞİÖŞÜ")


def denetle(paragraflar: list[str]) -> dict:
    metin = "\n".join(paragraflar)
    return {
        "paragraf": len(paragraflar),
        "bos": sum(1 for p in paragraflar if not p.strip()),
        "karakter": len(metin),
        "kelime": len(metin.split()),
        "turkce": sum(1 for c in metin if c in TURKCE_HARFLER),
        "bozuk": sum(1 for c in metin if c in BOZUK_HARFLER),
        "bom": "﻿" in metin,
    }


def main() -> None:
    dosyalar = sorted(y for y in GIRDI.iterdir() if not y.name.startswith("."))
    for yol in dosyalar:
        if yol.suffix not in OKUYUCULAR:
            raise SystemExit(f"HATA: tanınmayan format: {yol.name}")
    doc_idler = [y.stem for y in dosyalar]
    if len(doc_idler) != len(set(doc_idler)):
        raise SystemExit(f"HATA: aynı doc_id'ye sahip birden fazla dosya: {doc_idler}")

    for eski in CIKTI.glob("*.txt"):
        eski.unlink()

    print(f"{'doc_id':<18}{'paragraf':>9}{'boş':>6}{'karakter':>10}{'kelime':>8}"
          f"{'türkçe':>8}{'bozuk':>7}  bom")
    sorunlu = []
    for yol in dosyalar:
        doc_id = yol.stem
        paragraflar = OKUYUCULAR[yol.suffix](yol)
        yaz(paragraflar, CIKTI / f"{doc_id}.txt")

        s = denetle(paragraflar)
        print(f"{doc_id:<18}{s['paragraf']:>9,}{s['bos']:>6,}{s['karakter']:>10,}"
              f"{s['kelime']:>8,}{s['turkce']:>8,}{s['bozuk']:>7}  {'VAR' if s['bom'] else '-'}")
        if s["bozuk"] or s["bom"] or not s["turkce"]:
            sorunlu.append(doc_id)

    print(f"\n{len(dosyalar)} belge → {CIKTI.relative_to(KOK)}/")
    if sorunlu:
        raise SystemExit(f"SORUNLU: {', '.join(sorunlu)} — kodlamayı kontrol et.")
    print("Otomatik kontroller geçti. Şimdi .txt dosyalarını GÖZLE oku.")


if __name__ == "__main__":
    main()
