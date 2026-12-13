# -*- coding: utf-8 -*-
"""
actualizar_sniim.py (v2 - Parser robusto para tablas HTML del SNIIM)
Descarga automáticamente los precios recientes del SNIIM para los cultivos
en mapeo_cultivos_sniim.json y los inserta/actualiza en Supabase (sniim_precios).
"""
import os
import json
import time
import datetime as dt
from pathlib import Path
from io import StringIO
import requests
import pandas as pd

try:
    import psycopg2
    from psycopg2.extras import execute_values
    PSYCOPG2_OK = True
except ImportError:
    PSYCOPG2_OK = False

URL_RESULTADOS = (
    "http://www.economia-sniim.gob.mx/nuevo/Consultas/MercadosNacionales/"
    "PreciosDeMercado/Agricolas/ResultadosConsultaFechaFrutasYHortalizas.aspx"
)
ARCHIVO_MAPEO = Path("mapeo_cultivos_sniim.json")
RESPALDO_CSV = Path("sniim_actualizacion_reciente.csv")
DIAS_ATRAS = int(os.getenv("SNIIM_DIAS_ATRAS", "7"))
SUPABASE_DB_URL = os.getenv("SUPABASE_DB_URL", "").strip()

def extraer_tabla_sniim(html_text: str) -> pd.DataFrame:
    """Detecta la tabla de resultados incluso cuando el SNIIM usa <td> en lugar de <th>."""
    try:
        tablas = pd.read_html(StringIO(html_text), header=None)
    except ValueError:
        return pd.DataFrame()

    for t in tablas:
        if t.empty or t.shape[1] < 5:
            continue
        for idx_row in range(min(4, len(t))):
            fila_txt = " ".join(str(x).lower() for x in t.iloc[idx_row].tolist())
            if "fecha" in fila_txt and ("frec" in fila_txt or "precio" in fila_txt or "min" in fila_txt):
                df_clean = t.iloc[idx_row + 1 :].copy()
                df_clean.columns = [str(x).strip() for x in t.iloc[idx_row].tolist()]
                return df_clean.reset_index(drop=True)
    return pd.DataFrame()

def consultar_sniim_producto(
    id_prod: str,
    nombre_prod: str,
    calidad_default: str,
    fecha_ini: dt.date,
    fecha_fin: dt.date,
) -> pd.DataFrame:
    params = {
        "fechaInicio": fecha_ini.strftime("%d/%m/%Y"),
        "fechaFinal": fecha_fin.strftime("%d/%m/%Y"),
        "ProductoId": id_prod,
        "OrigenId": "-1",
        "Origen": "Todos",
        "DestinoId": "-1",
        "Destino": "Todos",
        "PreciosPorId": "2",   # 2 = Por kilogramo
        "RegistrosPorPagina": "1000",
    }
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
    resp = requests.get(URL_RESULTADOS, params=params, headers=headers, timeout=40)
    resp.raise_for_status()

    tabla_datos = extraer_tabla_sniim(resp.text)
    if tabla_datos.empty:
        return pd.DataFrame()

    col_map = {}
    for c in tabla_datos.columns:
        cl = str(c).strip().lower()
        if "fecha" in cl:
            col_map[c] = "fecha"
        elif "presenta" in cl or "unidad" in cl:
            col_map[c] = "unidad"
        elif "destino" in cl:
            col_map[c] = "destino"
        elif "frec" in cl:
            col_map[c] = "precio_promedio"
        elif "calidad" in cl:
            col_map[c] = "calidad"

    df = tabla_datos.rename(columns=col_map)
    if "fecha" not in df.columns or "precio_promedio" not in df.columns:
        return pd.DataFrame()

    df["fecha"] = pd.to_datetime(df["fecha"], dayfirst=True, errors="coerce").dt.strftime("%Y-%m-%d")
    df["precio_promedio"] = (
        df["precio_promedio"].astype(str).str.replace("$", "", regex=False).str.replace(",", "", regex=False).str.strip()
    )
    df["precio_promedio"] = pd.to_numeric(df["precio_promedio"], errors="coerce")
    df = df.dropna(subset=["fecha", "precio_promedio"]).copy()
    if df.empty:
        return pd.DataFrame()

    dest = df["destino"].astype(str).str.strip() if "destino" in df.columns else pd.Series(["Nacional"] * len(df))
    entidades, centrales = [], []
    for d in dest:
        if ":" in d:
            e, c = d.split(":", 1)
            entidades.append(e.strip())
            centrales.append(c.strip())
        else:
            entidades.append("Nacional")
            centrales.append(d.strip())

    out = pd.DataFrame({
        "fecha": df["fecha"].values,
        "producto": nombre_prod,
        "calidad": df["calidad"].astype(str).str.strip().values if "calidad" in df.columns else calidad_default,
        "unidad": df["unidad"].astype(str).str.strip().values if "unidad" in df.columns else "Kilogramo",
        "entidad": entidades,
        "central_abasto": centrales,
        "precio_promedio": df["precio_promedio"].values,
    })
    return out

def subir_a_supabase(df: pd.DataFrame) -> None:
    if not SUPABASE_DB_URL:
        print("[INFO] SUPABASE_DB_URL no definida. Se omitió la carga a Supabase (solo respaldo CSV).")
        return
    if not PSYCOPG2_OK:
        raise ImportError("Falta instalar psycopg2-binary: pip install psycopg2-binary")

    filas = [
        (
            r.fecha, r.producto, r.calidad, r.unidad,
            r.entidad, r.central_abasto, float(r.precio_promedio),
        )
        for r in df.itertuples(index=False)
    ]

    sql = """
        INSERT INTO sniim_precios (fecha, producto, calidad, unidad, entidad, central_abasto, precio_promedio)
        VALUES %s
        ON CONFLICT (fecha, producto, calidad, entidad, central_abasto)
        DO UPDATE SET
            unidad = EXCLUDED.unidad,
            precio_promedio = EXCLUDED.precio_promedio;
    """
    conn = psycopg2.connect(SUPABASE_DB_URL)
    try:
        with conn.cursor() as cur:
            execute_values(cur, sql, filas, page_size=500)
        conn.commit()
        print(f"Supabase actualizado correctamente: {len(filas):,} registros procesados.")
    finally:
        conn.close()

def main():
    if not ARCHIVO_MAPEO.exists():
        raise FileNotFoundError(
            f"No existe {ARCHIVO_MAPEO}. Ejecuta primero extraer_cultivos_carpeta.py y detectar_faltantes_sniim.py"
        )

    mapeo = json.loads(ARCHIVO_MAPEO.read_text(encoding="utf-8"))
    hoy = dt.date.today()
    fecha_ini = hoy - dt.timedelta(days=DIAS_ATRAS)
    print(f"Consultando SNIIM del {fecha_ini} al {hoy} para {len(mapeo)} cultivo(s)...")

    frames = []
    for item in mapeo:
        id_p = item["id_sniim"]
        nom_local = item.get("producto_local") or item["producto_sniim"]
        cal_def = item.get("calidad_sniim") or "Primera"
        try:
            df_p = consultar_sniim_producto(id_p, nom_local, cal_def, fecha_ini, hoy)
            if not df_p.empty:
                frames.append(df_p)
                print(f"  OK {nom_local} [{cal_def}] (ID {id_p}): {len(df_p)} filas")
            else:
                print(f"  -- {nom_local} [{cal_def}] (ID {id_p}): sin registros en el periodo")
        except Exception as e:
            print(f"  [ERROR] {nom_local} (ID {id_p}): {e}")
        time.sleep(0.8)

    if not frames:
        print("No se obtuvieron registros nuevos.")
        return

    df_total = pd.concat(frames, ignore_index=True).drop_duplicates(
        subset=["fecha", "producto", "calidad", "entidad", "central_abasto"],
        keep="last",
    )
    df_total.to_csv(RESPALDO_CSV, index=False, encoding="utf-8")
    print(f"Respaldo guardado en {RESPALDO_CSV} ({len(df_total):,} filas).")
    subir_a_supabase(df_total)

if __name__ == "__main__":
    main()