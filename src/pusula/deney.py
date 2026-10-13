import argparse
from dataclasses import dataclass
from pathlib import Path

KOK = Path(__file__).resolve().parents[2]
ISLENMIS = KOK / "data" / "processed"
QDRANT = KOK / "qdrant_data"

KESIMLER = ("madde", "sabit1500")
KESIM = "madde"
MODEL = "bge-m3"

MODELLER = {
    "bge-m3":     {"hf": "BAAI/bge-m3",               "boyut": 1024, "soru_istemi": None},
    "qwen3-0.6b": {"hf": "Qwen/Qwen3-Embedding-0.6B", "boyut": 1024, "soru_istemi": "query"},
}

TUR_ONEK = {"": "", "GEÇİCİ": "geçici ", "EK": "ek "}


@dataclass(frozen=True)
class Deney:
    ad: str = KESIM
    model: str = MODEL

    @property
    def _kesim_eki(self) -> str:
        return "" if self.ad == KESIM else f"_{self.ad}"

    @property
    def _eki(self) -> str:
        return self._kesim_eki + ("" if self.model == MODEL else f"_{self.model}")

    @property
    def kartlar(self) -> Path:
        return ISLENMIS / f"chunks{self._kesim_eki}.jsonl"

    @property
    def vektor(self) -> Path:
        return ISLENMIS / f"vektorler{self._eki}.npy"

    @property
    def kunye(self) -> Path:
        return ISLENMIS / f"vektorler{self._eki}.json"

    @property
    def koleksiyon(self) -> str:
        return f"{self.ad}_{self.model}"

    @property
    def model_bilgisi(self) -> dict:
        return MODELLER[self.model]


def deney_secenegi(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--deney", choices=KESIMLER, default=KESIM,
                        help=f"hangi kesimin kartları (varsayılan: {KESIM})")
    parser.add_argument("--model", choices=tuple(MODELLER), default=MODEL,
                        help=f"hangi embedding modeli (varsayılan: {MODEL})")


def secilen_deney(args: argparse.Namespace) -> Deney:
    return Deney(args.deney, args.model)


def madde_kimligi(doc_id: str, tur: str, madde: str) -> str:
    return f"{doc_id}:{TUR_ONEK[tur]}{madde}"
