import argparse
import json

import numpy as np
from qdrant_client import QdrantClient
from qdrant_client.models import Distance, PointStruct, VectorParams

from pusula.deney import KOK, QDRANT, deney_secenegi, secilen_deney

BILGIYE_GIRMEYEN = ("raw_text", "embed_text")


def main() -> None:
    parser = argparse.ArgumentParser(description="Kartları ve vektörleri Qdrant'a yükler.")
    deney_secenegi(parser)
    deney = secilen_deney(parser.parse_args())
    KARTLAR, VEKTOR, KUNYE, KOLEKSIYON = deney.kartlar, deney.vektor, deney.kunye, deney.koleksiyon

    for yol in (KARTLAR, VEKTOR, KUNYE):
        if not yol.exists():
            raise SystemExit(f"HATA: {yol.relative_to(KOK)} yok — önce zenginlestir ve embed çalışmalı.")

    with KARTLAR.open(encoding="utf-8") as f:
        kartlar = [json.loads(satir) for satir in f]
    vektorler = np.load(VEKTOR)
    kunye = json.loads(KUNYE.read_text(encoding="utf-8"))

    if [k["id"] for k in kartlar] != kunye["idler"] or len(vektorler) != len(kartlar):
        raise SystemExit("HATA: kartlar ile vektörler tutmuyor — `python -m pusula.embed` yeniden çalışmalı.")
    if kunye["model"] != deney.model_bilgisi["hf"]:
        raise SystemExit(f"HATA: vektörler {kunye['model']} ile hesaplanmış, koleksiyon "
                         f"{KOLEKSIYON} — `python -m pusula.embed` yeniden çalışmalı.")

    istemci = QdrantClient(path=str(QDRANT))
    try:
        if istemci.collection_exists(KOLEKSIYON):
            istemci.delete_collection(KOLEKSIYON)
        istemci.create_collection(
            KOLEKSIYON,
            vectors_config=VectorParams(size=kunye["boyut"], distance=Distance.COSINE),
        )

        noktalar = [
            PointStruct(
                id=i,
                vector=vektorler[i].tolist(),
                payload={alan: deger for alan, deger in kart.items() if alan not in BILGIYE_GIRMEYEN},
            )
            for i, kart in enumerate(kartlar)
        ]
        istemci.upload_points(KOLEKSIYON, noktalar)

        yuklenen = istemci.count(KOLEKSIYON, exact=True).count
    finally:
        istemci.close()

    print(f"{yuklenen} nokta → {QDRANT.relative_to(KOK)}/ · koleksiyon: {KOLEKSIYON} "
          f"({kunye['boyut']} boyut, COSINE, model: {kunye['model']})")
    if yuklenen != len(kartlar):
        raise SystemExit(f"SORUNLU: {len(kartlar)} kart vardı, {yuklenen} nokta yüklendi.")
    print("Otomatik kontrol geçti (nokta sayısı = kart sayısı).")


if __name__ == "__main__":
    main()
