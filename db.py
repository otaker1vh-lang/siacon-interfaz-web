import json
import pandas as pd
import streamlit as st
import io
import os
import requests
import numpy as np
import duckdb
import tempfile
import logging
import time
from pathlib import Path

from operaciones import obtener_configuracion, obtener_logger, registrar_excepcion


_LOG = obtener_logger("siacon.data")


def _ruta_local(nombre: str) -> str | None:
    """Resuelve un archivo local desde el directorio del proyecto o el cwd."""
    candidatos = [Path(__file__).resolve().parent / nombre, Path.cwd() / nombre]
    for ruta in candidatos:
        if ruta.is_file():
            return str(ruta)
    return None


def _url_configurada(nombre: str, valor_entorno: str) -> str:
    """Resuelve URL desde entorno/secrets y conserva el endpoint público por defecto."""
    return str(obtener_configuracion(nombre, valor_entorno) or "").strip()


def _leer_csv_local(nombre: str, **kwargs) -> pd.DataFrame:
    """Lee un CSV local resolviendo la ruta respecto al proyecto o cwd."""
    ruta = _ruta_local(nombre)
    if not ruta:
        raise FileNotFoundError(f"No se localizó el archivo requerido: {nombre}")
    return pd.read_csv(ruta, **kwargs)


def _leer_parquet_local(ruta: str, fuente: str) -> pd.DataFrame:
    """Lee un Parquet local y reporta explícitamente si el archivo está dañado."""
    try:
        return pd.read_parquet(ruta)
    except Exception as exc:
        event_id = registrar_excepcion(f"lectura_parquet_local:{fuente}", exc, _LOG)
        st.error(f"No fue posible leer la copia local de {fuente}. Código de diagnóstico: {event_id}.")
        return pd.DataFrame()


def _leer_parquet_remoto(url: str, timeout: int = 60) -> pd.DataFrame:
    """Descarga y valida un Parquet remoto; propaga errores para permitir fallback explícito."""
    if not url:
        raise ValueError("No se configuró una URL para la fuente Parquet.")
    resp = requests.get(url, timeout=(10, timeout))
    resp.raise_for_status()
    if not resp.content:
        raise ValueError("La fuente remota devolvió un archivo vacío.")
    return pd.read_parquet(io.BytesIO(resp.content))


def _avisar_fallback(fuente: str, error: Exception, ruta_local: str | None = None) -> None:
    event_id = registrar_excepcion(f"fallback_fuente:{fuente}", error, _LOG)
    if ruta_local:
        st.warning(f"No fue posible actualizar {fuente}; se utilizará una copia local. Código: {event_id}.")
    else:
        st.warning(f"No fue posible obtener {fuente} y no hay copia local disponible. Código: {event_id}.")


def _validar_parquet_duckdb(ruta: str) -> None:
    """Comprueba que DuckDB pueda abrir el Parquet, incluso si contiene cero filas."""
    ruta_sql = str(ruta).replace("'", "''")
    con = duckdb.connect()
    try:
        con.execute(f"DESCRIBE SELECT * FROM read_parquet('{ruta_sql}')")
    finally:
        con.close()

def get_connection():
    return st.connection("supabase", type="sql", ttl=3600)


@st.cache_data(ttl=86400, show_spinner=False)
def cargar_catalogos_siacon():
    conn = get_connection()
    try:
        estados = ["Todos"] + conn.query("SELECT DISTINCT nomestado FROM cat_estado ORDER BY nomestado")["nomestado"].tolist()
        cultivos = conn.query("SELECT DISTINCT nomcultivo FROM cat_cultivo ORDER BY nomcultivo")["nomcultivo"].tolist()
        variedades = conn.query("SELECT DISTINCT nomvariedad FROM cat_variedad ORDER BY nomvariedad")["nomvariedad"].tolist()
        ciclos_db = conn.query("SELECT DISTINCT nomciclo FROM cat_ciclo ORDER BY nomciclo")["nomciclo"].tolist()
        modalidades_db = conn.query("SELECT DISTINCT nommodalidad FROM cat_modalidad ORDER BY nommodalidad")["nommodalidad"].tolist()

        df_cv = conn.query("""
            SELECT DISTINCT c.nomcultivo, v.nomvariedad
            FROM cat_cultivo c
            JOIN cat_variedad v ON c.idcultivo = v.idcultivo
            WHERE v.nomvariedad IS NOT NULL AND TRIM(v.nomvariedad) <> ''
            ORDER BY c.nomcultivo, v.nomvariedad
        """)
        mapa_cv = {}
        if not df_cv.empty:
            for cult, grp in df_cv.groupby("nomcultivo"):
                mapa_cv[cult] = sorted(grp["nomvariedad"].dropna().unique().tolist())

        return estados, cultivos, variedades, ciclos_db, modalidades_db, mapa_cv
    except Exception as e:
        # No sustituir catálogos reales por ejemplos: eso puede inducir consultas
        # aparentemente válidas con opciones que no provienen de SIACON.
        event_id = registrar_excepcion("carga_catalogos_siacon", e, _LOG)
        st.error(f"No fue posible cargar los catálogos oficiales de SIACON. Verifica la conexión. Código: {event_id}.")
        return ["Todos"], [], [], [], [], {}


@st.cache_data(show_spinner=False)
def cargar_mapas_geojson():
    def procesar_geojson(geojson_data):
        for i, feature in enumerate(geojson_data.get("features", [])):
            feature["id"] = str(i)
            geom = feature.get("geometry")
            if not geom:
                continue
            g_type = geom.get("type")
            coords = geom.get("coordinates", [])
            if g_type == "Polygon":
                geom["coordinates"] = [anillo[::-1] for anillo in coords]
            elif g_type == "MultiPolygon":
                geom["coordinates"] = [[anillo[::-1] for anillo in poli] for poli in coords]
        return geojson_data

    try:
        ruta_estados = _ruta_local("geo_estados.json")
        ruta_municipios = _ruta_local("geo_municipios.json")
        if not ruta_estados or not ruta_municipios:
            faltantes = [n for n, r in (("geo_estados.json", ruta_estados), ("geo_municipios.json", ruta_municipios)) if not r]
            raise FileNotFoundError("No se localizaron los archivos geográficos: " + ", ".join(faltantes))
        with open(ruta_estados, "r", encoding="utf-8") as f:
            geo_estados = procesar_geojson(json.load(f))
        with open(ruta_municipios, "r", encoding="utf-8") as f:
            geo_municipios = procesar_geojson(json.load(f))
        return geo_estados, geo_municipios
    except Exception as e:
        event_id = registrar_excepcion("carga_geojson", e, _LOG)
        st.error(f"No fue posible cargar los archivos geográficos. Verifica su ubicación e integridad. Código: {event_id}.")
        return None, None


def clausula_grupo_cultivos(grupo_sel: str) -> str:
    """Devuelve la condición SQL para filtrar cultivos según su clasificación productiva."""
    if not grupo_sel or grupo_sel == "Todos":
        return ""

    cond_no_tonelada = (
        "("
        "COALESCE(u.nomunidad, '') ILIKE '%planta%' OR "
        "COALESCE(u.nomunidad, '') ILIKE '%gruesa%' OR "
        "COALESCE(u.nomunidad, '') ILIKE '%manojo%' OR "
        "COALESCE(u.nomunidad, '') ILIKE '%m2%' OR "
        "COALESCE(u.nomunidad, '') ILIKE '%m²%' OR "
        "COALESCE(u.nomunidad, '') ILIKE '%metro%' OR "
        "COALESCE(u.nomunidad, '') ILIKE '%pieza%' OR "
        "COALESCE(u.nomunidad, '') ILIKE '%docena%'"
        ")"
    )
    cond_vivero_semilla = (
        "("
        "COALESCE(c.nomcultivo, '') ILIKE '%semilla%' OR "
        "COALESCE(c.nomcultivo, '') ILIKE '%vivero%' OR "
        "COALESCE(c.nomcultivo, '') ILIKE '%planta%' OR "
        "COALESCE(c.nomcultivo, '') ILIKE '%esqueje%' OR "
        "COALESCE(c.nomcultivo, '') ILIKE '%almácigo%' OR "
        "COALESCE(c.nomcultivo, '') ILIKE '%almacigo%'"
        ")"
    )
    cond_ornamental = (
        "("
        "COALESCE(c.nomcultivo, '') ILIKE '%flor%' OR "
        "COALESCE(c.nomcultivo, '') ILIKE '%rosa%' OR "
        "COALESCE(c.nomcultivo, '') ILIKE '%crisantemo%' OR "
        "COALESCE(c.nomcultivo, '') ILIKE '%clavel%' OR "
        "COALESCE(c.nomcultivo, '') ILIKE '%gladiola%' OR "
        "COALESCE(c.nomcultivo, '') ILIKE '%nochebuena%' OR "
        "COALESCE(c.nomcultivo, '') ILIKE '%cempasuchil%' OR "
        "COALESCE(c.nomcultivo, '') ILIKE '%cempasúchil%' OR "
        "COALESCE(c.nomcultivo, '') ILIKE '%gerbera%' OR "
        "COALESCE(c.nomcultivo, '') ILIKE '%lilium%' OR "
        "COALESCE(c.nomcultivo, '') ILIKE '%orquidea%' OR "
        "COALESCE(c.nomcultivo, '') ILIKE '%orquídea%' OR "
        "COALESCE(c.nomcultivo, '') ILIKE '%anturio%' OR "
        "COALESCE(c.nomcultivo, '') ILIKE '%follaje%' OR "
        "COALESCE(c.nomcultivo, '') ILIKE '%ornamental%' OR "
        "COALESCE(c.nomcultivo, '') ILIKE '%terciopelo%' OR "
        "COALESCE(c.nomcultivo, '') ILIKE '%nube%' OR "
        "COALESCE(c.nomcultivo, '') ILIKE '%alhel%' OR "
        "COALESCE(c.nomcultivo, '') ILIKE '%azucena%' OR "
        "COALESCE(c.nomcultivo, '') ILIKE '%tulip%' OR "
        "COALESCE(c.nomcultivo, '') ILIKE '%ave del para%' OR "
        "COALESCE(c.nomcultivo, '') ILIKE '%agapando%' OR "
        "COALESCE(c.nomcultivo, '') ILIKE '%alstroemeria%' OR "
        "COALESCE(c.nomcultivo, '') ILIKE '%statice%' OR "
        "COALESCE(c.nomcultivo, '') ILIKE '%margarita%' OR "
        "COALESCE(c.nomcultivo, '') ILIKE '%pasto%' OR "
        "COALESCE(c.nomcultivo, '') ILIKE '%arbol de navidad%' OR "
        "COALESCE(c.nomcultivo, '') ILIKE '%árbol de navidad%'"
        ")"
    )

    if grupo_sel == "Alimentación y Agroindustriales":
        return f" AND NOT ({cond_no_tonelada} OR {cond_vivero_semilla} OR {cond_ornamental})"
    if grupo_sel == "Alimentación, Agroindustriales y Ornamentales":
        return f" AND ((NOT ({cond_no_tonelada} OR {cond_vivero_semilla})) OR {cond_ornamental})"
    if grupo_sel == "Viveros, semillas para siembra y cultivos en m²/plantas/gruesas/manojos":
        return f" AND ({cond_no_tonelada} OR {cond_vivero_semilla})"
    return ""


@st.cache_data(ttl=900, show_spinner=False)
def consultar_siacon(
    anios: tuple[int, int],
    grupo_cultivos_sel: str,
    cultivos_seleccionados: list[str],
    variedades_por_cultivo: dict[str, list[str]],
    variedades_globales: list[str],
    estado_input: str,
    municipio_input: str,
    ciclos: list[str],
    modalidades: list[str],
) -> pd.DataFrame:
    """
    Consulta siempre las sumas base (producción, sembrada, cosechada, siniestrada, valor)
    para garantizar promedios ponderados exactos en cualquier nivel de agregación.
    """
    conn = get_connection()
    query = """
    SELECT
        a.anio,
        COALESCE(c.nomcultivo, 'Sin cultivo') as cultivo,
        COALESCE(v.nomvariedad, 'Sin variedad') as variedad,
        COALESCE(e.nomestado, 'Nacional') as estado,
        COALESCE(m.nommunicipio, 'General') as municipio,
        SUM(a.volumenproduccion) as volumenproduccion,
        SUM(a.sembrada) as sembrada,
        SUM(a.cosechada) as cosechada,
        SUM(a.siniestrada) as siniestrada,
        SUM(a.valorproduccion) as valorproduccion
    FROM agro_cierre_municipal a
    LEFT JOIN cat_cultivo c ON a.idcultivo = c.idcultivo
    LEFT JOIN cat_estado e ON a.idestado = e.idestado
    LEFT JOIN cat_municipio m ON a.idestado = m.idestado AND a.idmunicipio = m.idmunicipio
    LEFT JOIN cat_variedad v ON a.idcultivo = v.idcultivo AND a.idvariedad = v.idvariedad
    LEFT JOIN cat_ciclo ci ON a.idciclo = ci.idciclo
    LEFT JOIN cat_modalidad mo ON a.idmodalidad = mo.idmodalidad
    LEFT JOIN cat_unidadmedida u ON a.idunidadmedida = u.idunidadmedida
    WHERE a.anio BETWEEN :anio_inicio AND :anio_fin
    """
    params = {"anio_inicio": anios[0], "anio_fin": anios[1]}
    query += clausula_grupo_cultivos(grupo_cultivos_sel)

    if cultivos_seleccionados:
        cultivo_or_clauses = []
        for c_idx, cult in enumerate(cultivos_seleccionados):
            c_key = f"cult_{c_idx}"
            params[c_key] = cult
            cult_cond = f"LOWER(TRIM(c.nomcultivo)) = LOWER(TRIM(:{c_key}))"
            vars_cult = variedades_por_cultivo.get(cult, [])
            if vars_cult:
                var_or_clauses = []
                for v_idx, var in enumerate(vars_cult):
                    v_key = f"var_{c_idx}_{v_idx}"
                    params[v_key] = var
                    var_or_clauses.append(f"LOWER(TRIM(v.nomvariedad)) = LOWER(TRIM(:{v_key}))")
                cultivo_or_clauses.append(f"({cult_cond} AND ({' OR '.join(var_or_clauses)}))")
            else:
                cultivo_or_clauses.append(f"({cult_cond})")
        query += f" AND ({' OR '.join(cultivo_or_clauses)})"
    elif variedades_globales:
        var_global_clauses = []
        for v_idx, var in enumerate(variedades_globales):
            v_key = f"var_g_{v_idx}"
            params[v_key] = var
            var_global_clauses.append(f"LOWER(TRIM(v.nomvariedad)) = LOWER(TRIM(:{v_key}))")
        query += f" AND ({' OR '.join(var_global_clauses)})"

    if estado_input != "Todos" and estado_input.lower() not in ["nacional"]:
        query += " AND LOWER(TRIM(e.nomestado)) = LOWER(TRIM(:estado))"
        params["estado"] = estado_input

    if municipio_input and municipio_input.strip():
        muns_limpios = [m.strip() for m in municipio_input.split(",") if m.strip()]
        if muns_limpios:
            mun_clauses = []
            for m_idx, m_val in enumerate(muns_limpios):
                m_key = f"municipio_{m_idx}"
                mun_clauses.append(f"LOWER(TRIM(m.nommunicipio)) = LOWER(TRIM(:{m_key}))")
                params[m_key] = m_val
            query += f" AND ({' OR '.join(mun_clauses)})"

    if ciclos:
        ciclo_conditions = []
        for idx, cic in enumerate(ciclos):
            key = f"ciclo_{idx}"
            ciclo_conditions.append(f"LOWER(TRIM(ci.nomciclo)) = LOWER(TRIM(:{key}))")
            params[key] = cic
        query += f" AND ({' OR '.join(ciclo_conditions)})"

    if modalidades:
        mod_conditions = []
        for idx, mod in enumerate(modalidades):
            key = f"mod_{idx}"
            mod_conditions.append(f"LOWER(TRIM(mo.nommodalidad)) = LOWER(TRIM(:{key}))")
            params[key] = mod
        query += f" AND ({' OR '.join(mod_conditions)})"

    query += " GROUP BY a.anio, c.nomcultivo, v.nomvariedad, e.nomestado, m.nommunicipio ORDER BY a.anio"
    return conn.query(query, params=params)


@st.cache_data(ttl=3600, show_spinner=False)
def cargar_metadata_sniim():
    """Carga solo catálogos y frescura de datos SNIIM para evitar traer toda la tabla a RAM."""
    conn = get_connection()
    try:
        meta = conn.query("""
            SELECT MAX(fecha) AS ultima_fecha, COUNT(*) AS total_registros, COUNT(DISTINCT producto) AS total_productos
            FROM sniim_precios
        """)
        prods = conn.query("SELECT DISTINCT producto FROM sniim_precios WHERE producto IS NOT NULL ORDER BY producto")["producto"].tolist()
        ents = ["Todas"] + conn.query("SELECT DISTINCT entidad FROM sniim_precios WHERE entidad IS NOT NULL ORDER BY entidad")["entidad"].tolist()
        if not meta.empty and pd.notna(meta["ultima_fecha"].iloc[0]):
            return {
                "fuente": "supabase",
                "ultima_fecha": pd.to_datetime(meta["ultima_fecha"].iloc[0]).date(),
                "total_registros": int(meta["total_registros"].iloc[0]),
                "total_productos": int(meta["total_productos"].iloc[0]),
                "productos": prods,
                "entidades": ents,
            }
    except Exception as exc:
        event_id = registrar_excepcion("metadata_sniim_supabase", exc, _LOG)
        _LOG.warning("Se intentará respaldo CSV para metadata SNIIM. Código: %s", event_id)

    try:
        df_local = _leer_csv_local("sniim_estandarizado.csv", usecols=["fecha", "producto", "entidad"])
        df_local["fecha"] = pd.to_datetime(df_local["fecha"], errors="coerce")
        df_local = df_local.dropna(subset=["fecha"])
        if not df_local.empty:
            return {
                "fuente": "csv",
                "ultima_fecha": df_local["fecha"].max().date(),
                "total_registros": int(len(df_local)),
                "total_productos": int(df_local["producto"].nunique()),
                "productos": sorted(df_local["producto"].dropna().unique().tolist()),
                "entidades": ["Todas"] + sorted(df_local["entidad"].dropna().unique().tolist()),
            }
    except Exception as exc:
        event_id = registrar_excepcion("metadata_sniim_csv", exc, _LOG)
        _LOG.warning("No fue posible obtener metadata SNIIM desde CSV. Código: %s", event_id)

    return None


@st.cache_data(ttl=1800, show_spinner=False)
def cargar_unidades_sniim(productos: tuple[str, ...], entidad: str, fuente: str) -> list[str]:
    if not productos:
        return []
    if fuente == "supabase":
        conn = get_connection()
        params = {}
        p_clauses = []
        for i, p in enumerate(productos):
            params[f"p_{i}"] = p
            p_clauses.append(f":p_{i}")
        q = f"SELECT DISTINCT unidad FROM sniim_precios WHERE producto IN ({', '.join(p_clauses)})"
        if entidad != "Todas":
            q += " AND entidad = :entidad"
            params["entidad"] = entidad
        q += " ORDER BY unidad"
        try:
            res = conn.query(q, params=params)
            return res["unidad"].dropna().tolist()
        except Exception as exc:
            registrar_excepcion("unidades_sniim_supabase", exc, _LOG)
            return []
    else:
        df_local = _leer_csv_local("sniim_estandarizado.csv", usecols=["producto", "entidad", "unidad"])
        df_local = df_local[df_local["producto"].isin(productos)]
        if entidad != "Todas":
            df_local = df_local[df_local["entidad"] == entidad]
        return sorted(df_local["unidad"].dropna().unique().tolist())


@st.cache_data(ttl=1800, show_spinner=False)
def consultar_sniim_filtrado(
    productos: tuple[str, ...],
    entidad: str,
    unidad: str,
    fuente: str,
) -> pd.DataFrame:
    """Consulta bajo demanda solo los registros SNIIM filtrados."""
    if not productos:
        return pd.DataFrame()

    if fuente == "supabase":
        conn = get_connection()
        params = {}
        p_clauses = []
        for i, p in enumerate(productos):
            params[f"p_{i}"] = p
            p_clauses.append(f":p_{i}")
        q = f"""
            SELECT fecha, producto, calidad, unidad, entidad, central_abasto, precio_promedio
            FROM sniim_precios
            WHERE producto IN ({', '.join(p_clauses)})
        """
        if entidad != "Todas":
            q += " AND entidad = :entidad"
            params["entidad"] = entidad
        if unidad and unidad != "Todas":
            q += " AND unidad = :unidad"
            params["unidad"] = unidad
        q += " ORDER BY fecha"
        df_s = conn.query(q, params=params)
    else:
        df_s = _leer_csv_local("sniim_estandarizado.csv")
        df_s = df_s[df_s["producto"].isin(productos)]
        if entidad != "Todas":
            df_s = df_s[df_s["entidad"] == entidad]
        if unidad and unidad != "Todas":
            df_s = df_s[df_s["unidad"] == unidad]

    if not df_s.empty:
        df_s["fecha"] = pd.to_datetime(df_s["fecha"], errors="coerce")
        df_s["precio_promedio"] = pd.to_numeric(df_s["precio_promedio"], errors="coerce")
        df_s = df_s.dropna(subset=["fecha", "precio_promedio"])
    return df_s

BALANZA_PARQUET_URL = os.getenv(
    "BALANZA_PARQUET_URL",
    "https://nnvbgnshoogwljnedlch.supabase.co/storage/v1/object/public/agro-datos/comercio_agro_balanza.parquet",
)

CAPITULOS_AGRO_NOMBRES = {
    "01": "01 - Animales vivos",
    "02": "02 - Carne y despojos comestibles",
    "03": "03 - Pescados, crustáceos y moluscos",
    "04": "04 - Lácteos, huevos y miel",
    "05": "05 - Otros productos de origen animal",
    "06": "06 - Plantas vivas y floricultura",
    "07": "07 - Hortalizas, plantas, raíces y tubérculos",
    "08": "08 - Frutas y frutos comestibles",
    "09": "09 - Café, té, yerba mate y especias",
    "10": "10 - Cereales",
    "11": "11 - Productos de la molinería y malta",
    "12": "12 - Semillas y frutos oleaginosos",
    "13": "13 - Gomas, resinas y extractos vegetales",
    "14": "14 - Materias trenzables y otros prod. vegetales",
    "15": "15 - Grasas y aceites animales o vegetales",
    "16": "16 - Preparaciones de carne o pescado",
    "17": "17 - Azúcares y artículos de confitería",
    "18": "18 - Cacao y sus preparaciones",
    "19": "19 - Preparaciones a base de cereales y harina",
    "20": "20 - Preparaciones de hortalizas y frutas",
    "21": "21 - Preparaciones alimenticias diversas",
    "22": "22 - Bebidas, líquidos alcohólicos y vinagre",
    "23": "23 - Residuos de industrias alimentarias / forrajes",
    "24": "24 - Tabaco y sucedáneos",
    "29": "29 - Compuestos orgánicos (manitol, sorbitol, glicerol)",
    "33": "33 - Aceites esenciales",
    "35": "35 - Materias albuminoideas y almidones",
    "38": "38 - Productos químicos agroindustriales",
    "41": "41 - Pieles y cueros en bruto",
    "43": "43 - Peletería en bruto",
    "50": "50 - Seda en bruto",
    "51": "51 - Lana y pelo fino u ordinario",
    "52": "52 - Algodón sin cardar ni peinar",
    "53": "53 - Lino y cáñamo en bruto",
}


def _enriquecer_columnas_balanza(df_in: pd.DataFrame) -> pd.DataFrame:
    """Normaliza columnas y construye código arancelario + NICO para balanza anual y mensual."""
    if df_in.empty:
        return df_in

    df_out = df_in.copy()
    df_out["anio"] = pd.to_numeric(df_out["anio"], errors="coerce").astype("Int64")
    if "mes" in df_out.columns:
        df_out["mes"] = pd.to_numeric(df_out["mes"], errors="coerce").fillna(12).astype("Int8")
    df_out["valor_usd"] = pd.to_numeric(df_out["valor_usd"], errors="coerce").fillna(0.0)
    df_out["capitulo"] = df_out["capitulo"].astype(str).str.zfill(2)
    df_out["capitulo_nom"] = df_out["capitulo"].map(CAPITULOS_AGRO_NOMBRES).fillna(df_out["capitulo"])
    df_out["flujo"] = df_out["flujo"].astype(str).str.strip()
    df_out["producto"] = df_out["producto"].astype(str).str.strip()
    df_out["pais_socio"] = df_out["pais_socio"].astype(str).str.strip()

    f_clean = df_out["fraccion_hs"].astype(str).str.replace(r"\D", "", regex=True)
    df_out["fraccion_hs"] = f_clean

    if "nico" not in df_out.columns:
        df_out["nico"] = "00"
    n_clean = df_out["nico"].astype(str).str.replace(r"\D", "", regex=True).str.zfill(2)
    df_out["nico"] = n_clean

    len_f = f_clean.str.len()
    cod_8 = f_clean.str[:4] + "." + f_clean.str[4:6] + "." + f_clean.str[6:8] + "-" + n_clean
    cod_6 = f_clean.str[:4] + "." + f_clean.str[4:6] + "-" + n_clean
    cod_def = f_clean + "-" + n_clean

    df_out["cod_fraccion_nico"] = pd.Series(
        np.select([len_f == 8, len_f == 6], [cod_8, cod_6], default=cod_def),
        index=df_out.index,
    )
    df_out["fraccion_nico"] = df_out["cod_fraccion_nico"] + " | " + df_out["producto"]
    return df_out


@st.cache_data(ttl=86400, show_spinner=False)
def cargar_balanza_agro() -> pd.DataFrame:
    """Carga balanza anual desde Storage o respaldo local, diferenciando fallas de fuente."""
    url = _url_configurada("BALANZA_PARQUET_URL", BALANZA_PARQUET_URL)
    try:
        df_b = _leer_parquet_remoto(url, timeout=60) if url and "TU-PROYECTO" not in url else None
    except Exception as exc:
        ruta_local = _ruta_local("data/comercio_agro_balanza.parquet")
        if ruta_local:
            _avisar_fallback("Balanza comercial anual", exc, ruta_local)
            df_b = _leer_parquet_local(ruta_local, "la balanza comercial anual")
        else:
            _avisar_fallback("Balanza comercial anual", exc)
            return pd.DataFrame()
    if df_b is None:
        ruta_local = _ruta_local("data/comercio_agro_balanza.parquet")
        if not ruta_local:
            st.warning("Balanza comercial anual: URL sin configurar y sin archivo local disponible.")
            return pd.DataFrame()
        df_b = _leer_parquet_local(ruta_local, "la balanza comercial anual")
    return _enriquecer_columnas_balanza(df_b)


BALANZA_MENSUAL_PARQUET_URL = os.getenv(
    "BALANZA_MENSUAL_PARQUET_URL",
    "https://nnvbgnshoogwljnedlch.supabase.co/storage/v1/object/public/agro-datos/comercio_agro_mensual.parquet",
)


@st.cache_data(ttl=86400, show_spinner=False)
def cargar_balanza_mensual() -> pd.DataFrame:
    """Carga balanza mensual desde Storage o respaldo local, diferenciando fallas de fuente."""
    url = _url_configurada("BALANZA_MENSUAL_PARQUET_URL", BALANZA_MENSUAL_PARQUET_URL)
    try:
        df_m = _leer_parquet_remoto(url, timeout=60)
    except Exception as exc:
        ruta_local = _ruta_local("data/comercio_agro_mensual.parquet")
        if ruta_local:
            _avisar_fallback("Balanza comercial mensual", exc, ruta_local)
            df_m = _leer_parquet_local(ruta_local, "la balanza comercial mensual")
        else:
            _avisar_fallback("Balanza comercial mensual", exc)
            return pd.DataFrame()
    return _enriquecer_columnas_balanza(df_m)


AVANCE_PARQUET_URL = os.getenv(
    "AVANCE_PARQUET_URL",
    "https://nnvbgnshoogwljnedlch.supabase.co/storage/v1/object/public/agro-datos/avance_agricola_mensual.parquet",
)
AVANCE_PARQUET_CACHE_PATH = os.getenv("AVANCE_PARQUET_CACHE_PATH", "/tmp/avance_agricola_mensual.parquet")


@st.cache_data(ttl=21600, show_spinner=False)
def obtener_ruta_avance_parquet() -> str | None:
    """Obtiene una copia válida del Parquet de avance; actualiza /tmp de forma atómica.

    La copia temporal se considera fresca durante seis horas. Si falla la descarga,
    se conserva una copia anterior válida antes de recurrir al archivo del proyecto.
    """
    ruta_tmp = AVANCE_PARQUET_CACHE_PATH
    url = _url_configurada("AVANCE_PARQUET_URL", AVANCE_PARQUET_URL)

    # Reutilizar temporal reciente solo si DuckDB confirma que sigue siendo legible.
    if os.path.isfile(ruta_tmp) and os.path.getsize(ruta_tmp) > 0:
        edad = max(0.0, time.time() - os.path.getmtime(ruta_tmp))
        if edad < 21600:
            try:
                _validar_parquet_duckdb(ruta_tmp)
                return ruta_tmp
            except Exception as exc:
                registrar_excepcion("validacion_cache_avance", exc, _LOG)

    error_remoto = None
    if url:
        tmp_descarga = None
        try:
            resp = requests.get(url, timeout=(10, 90))
            resp.raise_for_status()
            if not resp.content:
                raise ValueError("La fuente remota devolvió un archivo vacío.")
            Path(ruta_tmp).parent.mkdir(parents=True, exist_ok=True)
            fd, tmp_descarga = tempfile.mkstemp(prefix="avance_agricola_", suffix=".parquet", dir=str(Path(ruta_tmp).parent))
            with os.fdopen(fd, "wb") as archivo:
                archivo.write(resp.content)
                archivo.flush()
                os.fsync(archivo.fileno())
            _validar_parquet_duckdb(tmp_descarga)
            os.replace(tmp_descarga, ruta_tmp)
            return ruta_tmp
        except Exception as exc:
            error_remoto = exc
            if tmp_descarga and os.path.exists(tmp_descarga):
                try:
                    os.remove(tmp_descarga)
                except OSError:
                    pass

    # Una copia temporal antigua pero válida es preferible a dejar el módulo sin datos.
    if os.path.isfile(ruta_tmp) and os.path.getsize(ruta_tmp) > 0:
        try:
            _validar_parquet_duckdb(ruta_tmp)
            if error_remoto:
                _avisar_fallback("Avance agrícola", error_remoto, f"{ruta_tmp} (copia anterior)")
            return ruta_tmp
        except Exception:
            pass

    ruta_local = _ruta_local("data/avance_agricola_mensual.parquet")
    if ruta_local:
        try:
            _validar_parquet_duckdb(ruta_local)
            if error_remoto:
                _avisar_fallback("Avance agrícola", error_remoto, ruta_local)
            return ruta_local
        except Exception as exc:
            event_id = registrar_excepcion("validacion_respaldo_avance", exc, _LOG)
            st.warning(f"El respaldo local de avance agrícola no pudo validarse. Código: {event_id}.")

    if error_remoto:
        _avisar_fallback("Avance agrícola", error_remoto)
    else:
        st.warning("Avance agrícola: no hay URL configurada ni archivo Parquet local disponible.")
    return None


@st.cache_data(ttl=86400, show_spinner=False)
def cargar_avance_agricola(cultivos: tuple[str, ...] = (), estado: str = "Todos") -> pd.DataFrame:
    """Consulta el Parquet con DuckDB y garantiza el cierre de la conexión."""
    ruta = obtener_ruta_avance_parquet()
    if not ruta:
        return pd.DataFrame()

    ruta_sql = str(ruta).replace("'", "''")
    conds, params = [], []
    if cultivos:
        conds.append("cultivo IN (" + ", ".join(["?"] * len(cultivos)) + ")")
        params.extend(cultivos)
    if estado and estado != "Todos":
        conds.append("estado = ?")
        params.append(estado)
    where_sql = f"WHERE {' AND '.join(conds)}" if conds else ""

    con = duckdb.connect()
    try:
        df_av = con.execute(f"SELECT * FROM read_parquet('{ruta_sql}') {where_sql}", params).df()
    except Exception as exc:
        event_id = registrar_excepcion("consulta_parquet_avance", exc, _LOG)
        st.error(f"No fue posible consultar el avance agrícola. Código de diagnóstico: {event_id}.")
        return pd.DataFrame()
    finally:
        con.close()

    if not df_av.empty:
        if "anio_reporte" not in df_av.columns and "anio" in df_av.columns:
            df_av["anio_reporte"] = df_av["anio"]
        if "anio_agricola" not in df_av.columns:
            df_av["anio_agricola"] = df_av["anio_reporte"]
    return df_av


@st.cache_data(ttl=86400, show_spinner=False)
def cargar_catalogos_avance() -> dict:
    """Obtiene catálogos del Parquet con una conexión y cierre garantizado."""
    ruta = obtener_ruta_avance_parquet()
    if not ruta:
        return {}
    ruta_sql = str(ruta).replace("'", "''")
    con = duckdb.connect()
    try:
        consulta = f"""
            SELECT
                list_sort(list_distinct(list(cultivo) FILTER (WHERE cultivo IS NOT NULL))) AS cultivos,
                list_sort(list_distinct(list(estado) FILTER (WHERE estado IS NOT NULL))) AS estados,
                list_sort(list_distinct(list(ciclo) FILTER (WHERE ciclo IS NOT NULL))) AS ciclos,
                list_sort(list_distinct(list(modalidad) FILTER (WHERE modalidad IS NOT NULL))) AS modalidades
            FROM read_parquet('{ruta_sql}')
        """
        fila = con.execute(consulta).fetchone()
        cultivos, estados, ciclos, modalidades = fila
        return {
            "cultivos": cultivos or [],
            "estados": ["Todos"] + (estados or []),
            "ciclos": ciclos or [],
            "modalidades": modalidades or [],
        }
    except Exception as exc:
        event_id = registrar_excepcion("catalogos_parquet_avance", exc, _LOG)
        st.error(f"No fue posible leer los catálogos del avance agrícola. Código: {event_id}.")
        return {}
    finally:
        con.close()


@st.cache_data(ttl=3600, show_spinner=False)
def cargar_resumen_ejecutivo_sniim(fuente: str) -> pd.DataFrame:
    """Trae los últimos 370 días de SNIIM (solo kg) para calcular el Monitor Nacional."""
    if fuente == "supabase":
        conn = get_connection()
        q = """
            SELECT fecha, producto, calidad, entidad, central_abasto, precio_promedio
            FROM sniim_precios
            WHERE fecha >= (SELECT MAX(fecha) - INTERVAL '370 days' FROM sniim_precios)
              AND (LOWER(unidad) LIKE '%kilo%' OR LOWER(unidad) = 'kg')
        """
        try:
            df = conn.query(q)
        except Exception as exc:
            event_id = registrar_excepcion("resumen_ejecutivo_sniim_supabase", exc, _LOG)
            raise RuntimeError(f"No fue posible consultar el resumen SNIIM en Supabase. Código: {event_id}.") from None
    else:
        df = _leer_csv_local("sniim_estandarizado.csv")
        df = df[df["unidad"].astype(str).str.lower().str.contains("kilo|kg", na=False)]

    if not df.empty:
        df["fecha"] = pd.to_datetime(df["fecha"], errors="coerce")
        df["precio_promedio"] = pd.to_numeric(df["precio_promedio"], errors="coerce")
        df = df.dropna(subset=["fecha", "precio_promedio"])
    return df

RIESGO_FITO_PARQUET_URL = os.getenv(
    "RIESGO_FITO_PARQUET_URL",
    "https://nnvbgnshoogwljnedlch.supabase.co/storage/v1/object/public/agro-datos/riesgo_fitosanitario_municipal.parquet",
)


@st.cache_data(ttl=21600, show_spinner=False)
def cargar_riesgo_fitosanitario() -> pd.DataFrame:
    """Carga riesgo fitosanitario desde Storage o respaldo local, reportando fallas."""
    url = _url_configurada("RIESGO_FITO_PARQUET_URL", RIESGO_FITO_PARQUET_URL)
    try:
        df_f = _leer_parquet_remoto(url, timeout=60)
    except Exception as exc:
        ruta_local = _ruta_local("riesgo_fitosanitario_municipal.parquet") or _ruta_local("data/riesgo_fitosanitario_municipal.parquet")
        if ruta_local:
            _avisar_fallback("Monitor fitosanitario", exc, ruta_local)
            df_f = _leer_parquet_local(ruta_local, "el monitor fitosanitario")
        else:
            _avisar_fallback("Monitor fitosanitario", exc)
            return pd.DataFrame()

    if not df_f.empty:
        for c in ("gdd_acumulado", "progreso_pct", "sembrada_ha"):
            if c in df_f.columns:
                df_f[c] = pd.to_numeric(df_f[c], errors="coerce").fillna(0.0)
    return df_f
