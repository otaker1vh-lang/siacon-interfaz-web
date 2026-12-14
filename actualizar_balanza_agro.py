import os
import time
from datetime import datetime
from pathlib import Path

import pandas as pd
import requests

# Endpoints oficiales de Tesseract (DataMéxico)
TESSERACT_URLS = [
    "https://www.economia.gob.mx/apidatamexico/tesseract/data.jsonrecords",
    "https://api.datamexico.org/tesseract/data.jsonrecords",
]

ANIO_INICIO = 2015
ANIO_FIN = datetime.now().year
# Secciones 1 a 4 del Sistema Armonizado = Capítulos 01 a 24 (Agroalimentario)
SECCIONES_AGRO = "1,2,3,4"

RUTA_SALIDA = Path("data/comercio_agro_balanza.parquet")
SUPABASE_URL = os.getenv("SUPABASE_URL", "").rstrip("/")
SUPABASE_SERVICE_KEY = os.getenv("SUPABASE_SERVICE_KEY", "")
SUPABASE_BUCKET = os.getenv("SUPABASE_BUCKET", "agro-datos")


def consultar_anio_datamexico(anio: int, nivel_hs: str = "HS4") -> pd.DataFrame:
    """
    Descarga un año de comercio exterior agroalimentario desde DataMéxico.
    nivel_hs puede ser 'HS2' (capítulo), 'HS4' (partida, recomendado) o 'HS6' (subpartida).
    """
    params = {
        "cube": "economy_foreign_trade_ent",
        "drilldowns": f"Year,Flow,{nivel_hs},Country",
        "measures": "Trade Value",
        "Year": str(anio),
        "Section": SECCIONES_AGRO,
        "locale": "es",
    }

    for url in TESSERACT_URLS:
        for intento in range(1, 4):
            try:
                resp = requests.get(url, params=params, timeout=90)
                if resp.status_code == 200:
                    payload = resp.json()
                    registros = payload.get("data", [])
                    if registros:
                        return pd.DataFrame(registros)
                    return pd.DataFrame()
                print(f"  [HTTP {resp.status_code}] {anio} en {url} (intento {intento})")
            except requests.RequestException as exc:
                print(f"  [Error red] {anio} en {url} (intento {intento}): {exc}")
            time.sleep(2 * intento)

    return pd.DataFrame()


def estandarizar_balanza(df_raw: pd.DataFrame, nivel_hs: str = "HS4") -> pd.DataFrame:
    """Normaliza columnas, tipos de datos y códigos para minimizar tamaño en Parquet."""
    if df_raw.empty:
        return pd.DataFrame()

    col_hs_id = f"{nivel_hs} ID"
    col_hs_nom = nivel_hs

    df = pd.DataFrame()
    df["anio"] = pd.to_numeric(df_raw.get("Year"), errors="coerce").astype("Int16")

    # Flow ID: 1 = Importación, 2 = Exportación en DataMéxico
    if "Flow" in df_raw.columns:
        df["flujo"] = df_raw["Flow"].astype(str).str.strip()
    else:
        df["flujo"] = df_raw.get("Flow ID").map({1: "Importación", 2: "Exportación"}).fillna("Otro")

    # Extraer código arancelario y capítulo (primeros 2 dígitos)
    hs_raw = df_raw.get(col_hs_id, "").astype(str).str.strip()
    # DataMéxico antepone el número de sección en algunos IDs; tomamos los últimos 4 o 6 dígitos
    n_digitos = 4 if nivel_hs == "HS4" else (6 if nivel_hs == "HS6" else 2)
    df["fraccion_hs"] = hs_raw.str[-n_digitos:].str.zfill(n_digitos)
    df["capitulo"] = df["fraccion_hs"].str[:2]
    if "nico" in df_raw.columns:
        df["nico"] = df_raw["nico"].astype(str).str.strip().str.zfill(2)
    else:
        df["nico"] = "00"

    df["producto"] = df_raw.get(col_hs_nom, "Sin especificar").astype(str).str.strip()
    df["pais_socio"] = df_raw.get("Country", "Sin especificar").astype(str).str.strip()
    df["valor_usd"] = pd.to_numeric(df_raw.get("Trade Value"), errors="coerce").fillna(0.0).astype("float64")

    # Filtrar estrictamente capítulos agroalimentarios 01 al 24 y valores positivos
    df = df[df["capitulo"].between("01", "24") & (df["valor_usd"] > 0)].copy()

    # Agrupar por si hubo duplicados de país/fracción y optimizar memoria con categorías
    df = (
        df.groupby(["anio", "flujo", "capitulo", "fraccion_hs", "producto", "pais_socio", "nico"], as_index=False)["valor_usd"]
        .sum()
    )
    for col_cat in ["flujo", "capitulo", "fraccion_hs", "producto", "pais_socio", "nico"]:
        df[col_cat] = df[col_cat].astype("category")

    return df


def subir_a_supabase_storage(ruta_archivo: Path) -> None:
    """Sube el archivo Parquet a Supabase Storage (cuota de 1 GB, no usa los 500 MB de Postgres)."""
    if not SUPABASE_URL or not SUPABASE_SERVICE_KEY:
        print("ℹ️ Variables SUPABASE_URL / SUPABASE_SERVICE_KEY no definidas; se omite subida a Storage.")
        return

    url_upload = f"{SUPABASE_URL}/storage/v1/object/{SUPABASE_BUCKET}/{ruta_archivo.name}"
    headers = {
        "Authorization": f"Bearer {SUPABASE_SERVICE_KEY}",
        "Content-Type": "application/octet-stream",
        "x-upsert": "true",
    }
    with open(ruta_archivo, "rb") as f:
        resp = requests.post(url_upload, headers=headers, data=f, timeout=120)

    if resp.status_code in (200, 201):
        print(f"☁️ Subido correctamente a Supabase Storage: {SUPABASE_BUCKET}/{ruta_archivo.name}")
    else:
        print(f"⚠️ Error subiendo a Storage (HTTP {resp.status_code}): {resp.text}")


def main():
    RUTA_SALIDA.parent.mkdir(parents=True, exist_ok=True)
    frames = []

    print(f"🚀 Extrayendo Balanza Agroalimentaria (Capítulos 01–24) de {ANIO_INICIO} a {ANIO_FIN}...")
    for anio in range(ANIO_INICIO, ANIO_FIN + 1):
        print(f"  → Consultando año {anio}...")
        df_anio = consultar_anio_datamexico(anio, nivel_hs="HS6")
        if not df_anio.empty:
            df_limpio = estandarizar_balanza(df_anio, nivel_hs="HS6")
            frames.append(df_limpio)
            print(f"    ✓ {len(df_limpio):,} registros válidos.")
        else:
            print(f"    ⚠️ Sin datos publicados aún para {anio}.")
        time.sleep(0.8)

    if not frames:
        raise RuntimeError("No se obtuvieron registros de DataMéxico.")

    df_final = pd.concat(frames, ignore_index=True)
    df_final.to_parquet(RUTA_SALIDA, engine="pyarrow", compression="zstd", index=False)

    peso_mb = RUTA_SALIDA.stat().st_size / (1024 * 1024)
    print(f"\n✅ Archivo generado: {RUTA_SALIDA} ({len(df_final):,} filas | {peso_mb:.2f} MB)")

    subir_a_supabase_storage(RUTA_SALIDA)


if __name__ == "__main__":
    main()