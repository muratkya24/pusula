import argparse
import json

from pusula.bm25 import BM25
from pusula.deney import KOK, QDRANT, Deney, deney_secenegi, secilen_deney
from pusula.embed import model_yukle

K = 5

ARAMALAR = ("vektor", "bm25", "hibrit")
ADAY = 20
RRF_K = 60


def rrf(listeler: list[list[str]], k: int) -> list[tuple[str, float]]:
    puan = {}
    for liste in listeler:
        for sira, kimlik in enumerate(liste, 1):
            puan[kimlik] = puan.get(kimlik, 0.0) + 1 / (RRF_K + sira)
    return sorted(puan.items(), key=lambda p: -p[1])[:k]


class Arayici:
    def __init__(self, deney: Deney = Deney(), arama: str = "vektor",
                 kirp: int | None = None) -> None:
        self.deney, self.arama = deney, arama
        self.model = self.istemci = self.bm25 = None
        if arama in ("vektor", "hibrit"):
            self._vektoru_ac()
        if arama in ("bm25", "hibrit"):
            self._kelimeyi_ac(kirp)

    def _vektoru_ac(self) -> None:
        KUNYE, KOLEKSIYON = self.deney.kunye, self.deney.koleksiyon
        if not KUNYE.exists() or not QDRANT.exists():
            raise SystemExit("HATA: vektörler ya da indeks yok — önce embed ve indeks çalışmalı.")

        from qdrant_client import QdrantClient

        self.kunye = json.loads(KUNYE.read_text(encoding="utf-8"))
        if self.kunye["model"] != self.deney.model_bilgisi["hf"]:
            raise SystemExit(f"HATA: vektörler {self.kunye['model']} ile hesaplanmış, istenen "
                             f"{self.deney.model_bilgisi['hf']} — embed ve indeks yeniden çalışmalı.")
        self.model = model_yukle(self.kunye["model"])

        self.istemci = QdrantClient(path=str(QDRANT))
        if not self.istemci.collection_exists(KOLEKSIYON):
            self.kapat()
            raise SystemExit(f"HATA: {KOLEKSIYON} koleksiyonu yok — `python -m pusula.indeks` çalışmalı.")
        boyut = self.istemci.get_collection(KOLEKSIYON).config.params.vectors.size
        if boyut != self.kunye["boyut"]:
            self.kapat()
            raise SystemExit(f"HATA: koleksiyon {boyut} boyutlu, künye {self.kunye['boyut']} — "
                             "embed ve indeks yeniden çalışmalı.")

    def _kelimeyi_ac(self, kirp: int | None) -> None:
        if not self.deney.kartlar.exists():
            self.kapat()
            raise SystemExit(f"HATA: {self.deney.kartlar.relative_to(KOK)} yok — önce kartlar üretilmeli.")
        with self.deney.kartlar.open(encoding="utf-8") as f:
            self.kartlar = [json.loads(satir) for satir in f]
        self.bm25 = BM25([k["embed_text"] for k in self.kartlar], kirp)
        self.kimlikten = {k["id"]: k for k in self.kartlar}

    def _vektorle(self, soru: str, k: int) -> list[dict]:
        vektor = self.model.encode(soru, normalize_embeddings=self.kunye["normalize"],
                                   prompt_name=self.deney.model_bilgisi["soru_istemi"])
        noktalar = self.istemci.query_points(self.deney.koleksiyon, query=vektor.tolist(),
                                             limit=k, with_payload=True).points
        return [{**n.payload, "puan": n.score} for n in noktalar]

    def _kelimeyle(self, soru: str, k: int) -> list[dict]:
        return [{**self.kartlar[i], "puan": puan} for i, puan in self.bm25.ara(soru, k)]

    def ara(self, soru: str, k: int = K) -> list[dict]:
        if self.arama == "vektor":
            return self._vektorle(soru, k)
        if self.arama == "bm25":
            return self._kelimeyle(soru, k)
        listeler = [[kart["id"] for kart in yol(soru, ADAY)]
                    for yol in (self._vektorle, self._kelimeyle)]
        return [{**self.kimlikten[kimlik], "puan": puan} for kimlik, puan in rrf(listeler, k)]

    def kapat(self) -> None:
        if self.istemci is not None:
            self.istemci.close()

    def __enter__(self) -> "Arayici":
        return self

    def __exit__(self, *_) -> None:
        self.kapat()


def arama_secenegi(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--arama", choices=ARAMALAR, default="vektor",
                        help="arama yolu (varsayılan: vektor)")
    parser.add_argument("--kirp", type=int, default=None, metavar="N",
                        help="bm25/hibrit: kelimelerin yalnız ilk N harfi (ekleri atmak için)")


def main() -> None:
    parser = argparse.ArgumentParser(description="Soruya en yakın kartları getirir.")
    parser.add_argument("soru", nargs="+")
    deney_secenegi(parser)
    arama_secenegi(parser)
    args = parser.parse_args()
    soru = " ".join(args.soru).strip()

    with Arayici(secilen_deney(args), args.arama, args.kirp) as arayici:
        sonuclar = arayici.ara(soru)
        koleksiyon = arayici.deney.koleksiyon

    print(f"Soru: {soru}\n")
    for sira, kart in enumerate(sonuclar, 1):
        baslik = f" — {kart['baslik']}" if kart["baslik"] else ""
        print(f"{sira}. {kart['puan']:.3f}  {kart['id']:<30} {kart['atif']}{baslik}")
    print(f"\n{len(sonuclar)} kart · arama: {args.arama} · koleksiyon: {koleksiyon} · "
          f"{QDRANT.relative_to(KOK)}/")


if __name__ == "__main__":
    main()
