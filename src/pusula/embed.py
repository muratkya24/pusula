import argparse
import json
import os
import sys

import numpy as np

from pusula.deney import KOK, deney_secenegi, secilen_deney

MODEL_DIZINI = KOK / ".cache" / "hf"
PAKET = 16


def model_yukle(hf_adi: str, cevrimdisi: bool = True):
    os.environ.setdefault("HF_HOME", str(MODEL_DIZINI))
    os.environ.setdefault("SENTENCE_TRANSFORMERS_HOME", str(MODEL_DIZINI))
    os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
    if cevrimdisi:
        os.environ["HF_HUB_OFFLINE"] = "1"

    import torch
    from sentence_transformers import SentenceTransformer

    try:
        return SentenceTransformer(hf_adi, model_kwargs={"dtype": torch.float32})
    except OSError:
        raise SystemExit(f"HATA: {hf_adi} yerelde yok — bir kez indirilmeli: "
                         "`python -m pusula.embed --indir`")


def main() -> None:
    parser = argparse.ArgumentParser(description="Kartları vektöre çevirir.")
    deney_secenegi(parser)
    parser.add_argument("--indir", action="store_true",
                        help="modeli internetten bir kez indirir (.cache/hf) ve çıkar")
    args = parser.parse_args()
    deney = secilen_deney(args)
    GIRDI, VEKTOR, KUNYE = deney.kartlar, deney.vektor, deney.kunye
    MODEL, BOYUT = deney.model_bilgisi["hf"], deney.model_bilgisi["boyut"]

    if args.indir:
        model_yukle(MODEL, cevrimdisi=False)
        print(f"{MODEL} hazır → {MODEL_DIZINI.relative_to(KOK)}/")
        return
    if not GIRDI.exists():
        raise SystemExit(f"HATA: {GIRDI.relative_to(KOK)} yok — önce kartlar üretilmeli "
                         "(madde: Aşama 5 · sabit1500: `python -m pusula.sabit`).")

    model = model_yukle(MODEL)

    with GIRDI.open(encoding="utf-8") as f:
        kartlar = [json.loads(satir) for satir in f]
    metinler = [k["embed_text"] for k in kartlar]

    kesilen = sum(len(ids) > model.max_seq_length
                  for ids in model.tokenizer(metinler, truncation=False)["input_ids"])

    vektorler = model.encode(metinler, batch_size=PAKET, normalize_embeddings=True,
                             show_progress_bar=True)
    vektorler = np.asarray(vektorler, dtype=np.float32)

    sorunlar = []
    if vektorler.shape != (len(kartlar), BOYUT):
        sorunlar.append(f"boyut {vektorler.shape}, beklenen ({len(kartlar)}, {BOYUT})")
    if not np.isfinite(vektorler).all():
        sorunlar.append("bozuk sayı (nan/inf) var")
    uzunluklar = np.linalg.norm(vektorler, axis=1)
    if not np.allclose(uzunluklar, 1.0, atol=1e-3):
        sorunlar.append(f"normalize değil: uzunluk {uzunluklar.min():.3f}-{uzunluklar.max():.3f}")
    if sorunlar:
        raise SystemExit("SORUNLU: " + " | ".join(sorunlar))

    np.save(VEKTOR, vektorler)
    kunye = {"model": MODEL, "boyut": BOYUT, "normalize": True,
             "soru_istemi": deney.model_bilgisi["soru_istemi"],
             "idler": [k["id"] for k in kartlar]}
    KUNYE.write_text(json.dumps(kunye, ensure_ascii=False), encoding="utf-8")

    print(f"{len(kartlar)} kart × {BOYUT} sayı → {VEKTOR.relative_to(KOK)} "
          f"({VEKTOR.stat().st_size / 1e6:.1f} MB) · model: {MODEL} · cihaz: {model.device}")
    print(f"modelin okuma sınırını ({model.max_seq_length} token) aşıp kesilen kart: {kesilen}")
    print("Otomatik kontroller geçti (boyut, bozuk sayı yok, uzunluk 1).")


if __name__ == "__main__":
    sys.exit(main())
