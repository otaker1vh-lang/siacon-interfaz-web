import os
import time
from datetime import datetime
from pathlib import Path

import pandas as pd
import requests

TESSERACT_URLS = [
    "https://www.economia.gob.mx/apidatamexico/tesseract/data.jsonrecords",
    "https://api.datamexico.org/tesseract/data.jsonrecords",
]

ANIO_INICIO = 2015
ANIO_FIN = datetime.now().year
SECCIONES_AGRO = "1,2,3,4"  # Capítulos 01 a 24

RUTA_SALIDA = Path("data/comercio_agro_mensual.parquet")
SUPABASE_URL = os.getenv("SUPABASE_URL", "").rstrip("/")
SUPABASE_SERVICE_KEY = os.getenv("SUPABASE_SERVICE_KEY", "")
SUPABASE_BUCKET = os.getenv("SUPABASE_BUCKET", "agro-datos")


def consultar_anio_mensual_datamexico(anio: int, nivel_hs: str = "HS6") -> pd.DataFrame:
    """Descarga un año desglosado por Mes, Flujo, HS6 y País socio desde DataMéxico."""
    params = {
        "cube": "economy_foreign_trade_ent",
        "drilldowns": f"Month,Flow,{nivel_hs},Country",
        "measures": "Trade Value",
        "Year": str(anio),
        "Section": SECCIONES_AGRO,
        "locale": "es",
    }

    for url in TESSERACT_URLS:
        for intento in range(1, 4):
            try:
                resp = requests.get(url, params=params, timeout=120)
                if resp.status_code == 200:
                    registros = resp.json().get("data", [])
                    return pd.DataFrame(registros) if registros else pd.DataFrame()
                print(f"  [HTTP {resp.status_code}] {anio} en {url} (intento {intento})")
            except requests.RequestException as exc:
                print(f"  [Error red] {anio} en {url} (intento {intento}): {exc}")
            time.sleep(2 * intento)

    return pd.DataFrame()


def estandarizar_mensual(df_raw: pd.DataFrame, nivel_hs: str = "HS6") -> pd.DataFrame:
    if df_raw.empty:
        return pd.DataFrame()

    col_hs_id = f"{nivel_hs} ID"
    df = pd.DataFrame()

    # Month ID viene en formato YYYYMM (ej. 202609)
    month_id = pd.to_numeric(df_raw.get("Month ID"), errors="coerce")
    df["anio"] = (month_id // 100).astype("Int16")
    df["mes"] = (month_id % 100).astype("Int8")

    if "Flow" in df_raw.columns:
        df["flujo"] = df_raw["Flow"].astype(str).str.strip()
    else:
        df["flujo"] = df_raw.get("Flow ID").map({1: "Importación", 2: "Exportación"}).fillna("Otro")

    n_digitos = 6 if nivel_hs == "HS6" else 4
    hs_raw = df_raw.get(col_hs_id, "").astype(str).str.strip()
    df["fraccion_hs"] = hs_raw.str[-n_digitos:].str.zfill(n_digitos)
    df["capitulo"] = df["fraccion_hs"].str[:2]
    df["producto"] = df_raw.get(nivel_hs, "Sin especificar").astype(str).str.strip()
    df["pais_socio"] = df_raw.get("Country", "Sin especificar").astype(str).str.strip()
    df["valor_usd"] = pd.to_numeric(df_raw.get("Trade Value"), errors="coerce").fillna(0.0).astype("float64")

    df = df[df["capitulo"].between("01", "24") & df["mes"].between(1, 12) & (df["valor_usd"] > 0)].copy()

    df = (
        df.groupby(["anio", "mes", "flujo", "capitulo", "fraccion_hs", "producto", "pais_socio"], as_index=False)["valor_usd"]
        .sum()
    )
    for col_cat in ["flujo", "capitulo", "fraccion_hs", "producto", "pais_socio"]:
        df[col_cat] = df[col_cat].astype("category")

    return df


def subir_a_supabase_storage(ruta_archivo: Path) -> None:
    if not SUPABASE_URL or not SUPABASE_SERVICE_KEY:
        print("ℹ️ Variables de Supabase no definidas; se omite subida a Storage.")
        return

    url_upload = f"{SUPABASE_URL}/storage/v1/object/{SUPABASE_BUCKET}/{ruta_archivo.name}"
    headers = {
        "apikey": SUPABASE_SERVICE_KEY,
        "Content-Type": "application/octet-stream",
        "x-upsert": "true",
    }
    if not SUPABASE_SERVICE_KEY.startswith("sb_"):
        headers["Authorization"] = f"Bearer {SUPABASE_SERVICE_KEY}"
    with open(ruta_archivo, "rb") as f:
        resp = requests.post(url_upload, headers=headers, data=f, timeout=180)

    if resp.status_code in (200, 201):
        print(f"☁️ Subido correctamente a Supabase Storage: {SUPABASE_BUCKET}/{ruta_archivo.name}")
    else:
        raise RuntimeError(f"Error subiendo a Storage (HTTP {resp.status_code}): {resp.text}")


def main():
    RUTA_SALIDA.parent.mkdir(parents=True, exist_ok=True)
    frames = []

    print(f"🚀 Extrayendo Balanza Agroalimentaria MENSUAL ({ANIO_INICIO}–{ANIO_FIN})...")
    for anio in range(ANIO_INICIO, ANIO_FIN + 1):
        print(f"  → Consultando año {anio} (mensual)...")
        df_anio = consultar_anio_mensual_datamexico(anio, nivel_hs="HS6")
        if not df_anio.empty:
            df_limpio = estandarizar_mensual(df_anio, nivel_hs="HS6")
            frames.append(df_limpio)
            mes_max = int(df_limpio["mes"].max()) if not df_limpio.empty else 0
            print(f"    ✓ {len(df_limpio):,} registros (hasta mes {mes_max:02d}).")
        else:
            print(f"    ⚠️ Sin datos mensuales publicados para {anio}.")
        time.sleep(0.8)

    if not frames:
        raise RuntimeError("No se obtuvieron registros mensuales de DataMéxico.")

    df_final = pd.concat(frames, ignore_index=True)
    df_final.to_parquet(RUTA_SALIDA, engine="pyarrow", compression="zstd", index=False)

    peso_mb = RUTA_SALIDA.stat().st_size / (1024 * 1024)
    print(f"\n✅ Archivo mensual generado: {RUTA_SALIDA} ({len(df_final):,} filas | {peso_mb:.2f} MB)")
    subir_a_supabase_storage(RUTA_SALIDA)


if __name__ == "__main__":
    main()
