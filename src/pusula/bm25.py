import math
import re
from collections import Counter, defaultdict

from pusula.normalize import tr_kucuk

K1 = 1.5
B = 0.75

KESME_EKI = re.compile(r"['’]\w+")
SAPKASIZ = str.maketrans("âîû", "aiu")


def kelimeler(metin: str, kirp: int | None = None) -> list[str]:
    metin = tr_kucuk(KESME_EKI.sub("", metin)).translate(SAPKASIZ)
    sozcukler = re.findall(r"\w+", metin)
    return [s[:kirp] for s in sozcukler] if kirp else sozcukler


class BM25:
    def __init__(self, metinler: list[str], kirp: int | None = None) -> None:
        self.kirp = kirp
        belgeler = [Counter(kelimeler(m, kirp)) for m in metinler]
        self.n = len(belgeler)
        self.uzunluk = [sum(b.values()) for b in belgeler]
        self.ortalama = sum(self.uzunluk) / self.n

        self.gecenler = defaultdict(list)
        for i, b in enumerate(belgeler):
            for kelime, adet in b.items():
                self.gecenler[kelime].append((i, adet))

    def nadirlik(self, kelime: str) -> float:
        gecen = len(self.gecenler.get(kelime, ()))
        return math.log(1 + (self.n - gecen + 0.5) / (gecen + 0.5))

    def ara(self, soru: str, k: int) -> list[tuple[int, float]]:
        puan = defaultdict(float)
        for kelime in set(kelimeler(soru, self.kirp)):
            nadirlik = self.nadirlik(kelime)
            for i, adet in self.gecenler.get(kelime, ()):
                denge = 1 - B + B * self.uzunluk[i] / self.ortalama
                puan[i] += nadirlik * adet * (K1 + 1) / (adet + K1 * denge)
        return sorted(puan.items(), key=lambda p: -p[1])[:k]
