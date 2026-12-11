import argparse
import json
import re
import time
import urllib.error
import urllib.request

from pusula.ara import Arayici, arama_secenegi
from pusula.deney import deney_secenegi, secilen_deney
from pusula.olc import kartin_maddeleri
from pusula.zenginlestir import TUR_ATIF

SUNUCU = "http://127.0.0.1:8080"
CIKTI_MAKS = 300
ZAMAN_ASIMI = 300

RET = "Bu soru sağlanan mevzuat kapsamında yer almıyor."
UYARI = "Bu cevap hukuki görüş değildir."

KURALLAR = f"""\
Bir ödeme kuruluşunun çalışanlarının mevzuat sorularını cevaplıyorsun.

Kurallar:
1. YALNIZ sana verilen kaynaklara dayan. Kendi bilgini kullanma, tahmin yürütme.
2. Her kaynak, köşeli parantez içindeki adıyla başlar. Yazdığın her bilginin sonuna dayandığı \
kaynağın adını AYNEN, köşeli parantez içinde yaz; fıkra numarasını metinde görüyorsan sonuna \
ekle: ad [X, m.7] ise [X, m.7] ya da fıkrasıyla [X, m.7/2].
3. Sorunun cevabı kaynaklarda yoksa YALNIZCA şu cümleyi yaz, başka hiçbir şey ekleme: {RET}
4. Türkçe yaz. Kısa ve net ol: en fazla 5 cümle. Kaynak metnini uzun uzun kopyalama."""

ATIF = re.compile(r"\[([^\[\]]+)\]")
MADDE = re.compile(r"(?:geçici |ek )?m\.[\w/-]+")


def kaynak_etiketi(kart: dict) -> str:
    if "madde" not in kart:
        return kart["atif"]
    return f"{kart['kisa_ad']}, {TUR_ATIF[kart['tur']]}{kart['madde']}"


def kaynaklari_kur(kartlar: list[dict]) -> list[dict]:
    kaynaklar, gorulen = [], set()
    for kart in kartlar:
        metin = kart.get("context", kart["text"])
        if metin in gorulen:
            continue
        gorulen.add(metin)
        kaynaklar.append({"etiket": kaynak_etiketi(kart), "metin": metin,
                          "maddeler": kartin_maddeleri(kart)})
    return kaynaklar


def istem_kur(soru: str, kaynaklar: list[dict]) -> list[dict]:
    bloklar = [f"[{k['etiket']}]\n{k['metin']}" for k in kaynaklar]
    return [
        {"role": "system", "content": KURALLAR},
        {"role": "user", "content": "Kaynaklar:\n\n" + "\n\n".join(bloklar) + f"\n\nSoru: {soru}"},
    ]


def modele_sor(mesajlar: list[dict]) -> dict:
    govde = {
        "messages": mesajlar,
        "temperature": 0,
        "max_tokens": CIKTI_MAKS,
        "chat_template_kwargs": {"enable_thinking": False},
    }
    istek = urllib.request.Request(f"{SUNUCU}/v1/chat/completions",
                                   json.dumps(govde).encode("utf-8"),
                                   {"Content-Type": "application/json"})
    acici = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with acici.open(istek, timeout=ZAMAN_ASIMI) as yanit:
            y = json.load(yanit)
    except urllib.error.URLError as hata:
        raise SystemExit(f"HATA: dil modeli sunucusuna ulaşılamadı ({SUNUCU}): {hata.reason}\n"
                         "      Önce llama-server başlatılmalı (komut README'de).")
    secim, sure = y["choices"][0], y["timings"]
    return {
        "metin": secim["message"]["content"].strip(),
        "kesildi": secim["finish_reason"] == "length",
        "model": y.get("model", "").rsplit("/", 1)[-1],
        "girdi_token": y["usage"]["prompt_tokens"],
        "girdi_onbellek": sure["cache_n"],
        "girdi_sn": sure["prompt_ms"] / 1000,
        "cikti_token": y["usage"]["completion_tokens"],
        "cikti_sn": sure["predicted_ms"] / 1000,
    }


def atifi_ac(atif: str) -> list[str]:
    ad, _, kalan = atif.partition(", ")
    parcalar = [p.strip() for p in kalan.split(",")]
    if len(parcalar) < 2 or not all(MADDE.fullmatch(p) for p in parcalar):
        return [atif]
    return [f"{ad}, {p}" for p in parcalar]


def atiflari_denetle(metin: str, etiketler: list[str]) -> tuple[list[str], list[str]]:
    atiflar = [p for kose in ATIF.findall(metin) for a in kose.split(";") if a.strip()
               for p in atifi_ac(a.strip())]
    gecersiz = [a for a in atiflar
                if not any(a == e or a.startswith((e + "/", e + "-")) for e in etiketler)]
    return atiflar, gecersiz


def cevapla(soru: str, arayici: Arayici) -> dict:
    basla = time.perf_counter()
    kartlar = arayici.ara(soru)
    arama_sn = time.perf_counter() - basla

    kaynaklar = kaynaklari_kur(kartlar)
    etiketler = [k["etiket"] for k in kaynaklar]
    y = modele_sor(istem_kur(soru, kaynaklar))
    atiflar, gecersiz = atiflari_denetle(y["metin"], etiketler)
    ret = RET.rstrip(".") in y["metin"]

    return {
        "soru": soru,
        "cevap": y["metin"],
        "ret": ret,
        "atiflar": atiflar,
        "gecersiz_atiflar": gecersiz,
        "atifsiz": not ret and not atiflar,
        "kesildi": y["kesildi"],
        "kaynaklar": etiketler,
        "kaynak_maddeleri": [k["maddeler"] for k in kaynaklar],
        "kartlar": [k["id"] for k in kartlar],
        "model": y["model"],
        "sure": {"arama_sn": arama_sn, "girdi_token": y["girdi_token"],
                 "girdi_onbellek": y["girdi_onbellek"], "girdi_sn": y["girdi_sn"],
                 "cikti_token": y["cikti_token"], "cikti_sn": y["cikti_sn"],
                 "toplam_sn": time.perf_counter() - basla},
    }


def goster(s: dict) -> str:
    satirlar = [s["cevap"]]
    if s["kesildi"]:
        satirlar.append(f"(Dikkat: cevap {CIKTI_MAKS} token sınırında kesildi.)")
    if s["gecersiz_atiflar"]:
        satirlar.append("(Dikkat: şu atıflar verilen kaynaklarda yok: "
                        + " · ".join(s["gecersiz_atiflar"]) + ")")
    if s["atifsiz"]:
        satirlar.append("(Dikkat: cevap kaynak göstermiyor.)")
    satirlar.append(UYARI)
    return "\n\n".join(satirlar)


def main() -> None:
    parser = argparse.ArgumentParser(description="Soruyu kaynak göstererek cevaplar.")
    parser.add_argument("soru", nargs="+")
    deney_secenegi(parser)
    arama_secenegi(parser)
    args = parser.parse_args()

    with Arayici(secilen_deney(args), args.arama, args.kirp) as arayici:
        s = cevapla(" ".join(args.soru).strip(), arayici)

    sure = s["sure"]
    print(f"Soru: {s['soru']}\n")
    print(goster(s))
    print(f"\nKaynaklar: {' · '.join(dict.fromkeys(s['kaynaklar']))}")
    print(f"Süre: arama {sure['arama_sn']:.1f} sn · girdi {sure['girdi_token']} token "
          f"({sure['girdi_onbellek']} önbellekten) {sure['girdi_sn']:.1f} sn · çıktı {sure['cikti_token']} token {sure['cikti_sn']:.1f} sn · "
          f"toplam {sure['toplam_sn']:.1f} sn · model: {s['model']}")


if __name__ == "__main__":
    main()
