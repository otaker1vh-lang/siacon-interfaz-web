import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import requests
from urllib.parse import quote
import json
import io
import unicodedata
import numpy as np

# -----------------------------------------------------------------------------
# 1. CONFIGURACIÓN Y ESTILOS
# -----------------------------------------------------------------------------
st.set_page_config(page_title="Dashboard SIACON", page_icon="🌱", layout="wide")

st.markdown("""
<style>
    .stApp { background-color: #0b1325; color: #e2e8f0; }
    h1, h2, h3, h4, h5, h6, p, label, .stMarkdown { color: #e2e8f0 !important; }
    .main-title { color: #ffffff !important; font-size: 26px; font-weight: 700; margin-bottom: 2px; }
    .subtitle { color: #8b9bb4 !important; font-size: 11px; text-transform: uppercase; letter-spacing: 1px; margin-bottom: 25px; }
    
    /* Misma altura (40px) para Cultivo(s), Estado y Municipio */
    .stSelectbox > div > div,
    .stMultiSelect > div > div,
    .stTextInput > div > div {
        background-color: #1e293b !important;
        border: 1px solid #334155 !important;
        min-height: 40px !important;
    }
    input[type="text"] { color: #ffffff !important; -webkit-text-fill-color: #ffffff !important; }
    .stSelectbox div[data-baseweb="select"] div, .stMultiSelect div[data-baseweb="select"] div { color: #ffffff !important; }
    .stMultiSelect span[data-baseweb="tag"] { background-color: #2E7D32 !important; color: #ffffff !important; }
    .stMultiSelect span[data-baseweb="tag"] span { color: #ffffff !important; }
    div[role="listbox"] { background-color: #1e293b !important; }
    div[role="option"] { color: #ffffff !important; }

    /* Popover de Variedades: fondo oscuro, letras blancas y misma altura (40px) */
    div[data-testid="stPopover"] > button {
        background-color: #1e293b !important;
        color: #ffffff !important;
        border: 1px solid #334155 !important;
        width: 100%;
        height: 40px !important;
        min-height: 40px !important;
        padding-top: 0 !important;
        padding-bottom: 0 !important;
        justify-content: space-between;
    }
    div[data-testid="stPopover"] > button p,
    div[data-testid="stPopover"] > button svg {
        color: #ffffff !important;
        fill: #ffffff !important;
    }
    div[data-testid="stPopoverBody"],
    div[data-baseweb="popover"] > div {
        background-color: #1e293b !important;
        border: 1px solid #334155 !important;
        color: #ffffff !important;
    }
    div[data-testid="stPopoverBody"] label,
    div[data-testid="stPopoverBody"] p,
    div[data-testid="stPopoverBody"] span {
        color: #ffffff !important;
    }

    /* Alineación exacta de etiquetas de parámetros */
    .param-label {
        font-size: 14px;
        font-weight: 500;
        color: #e2e8f0 !important;
        margin-bottom: 4px !important;
        padding-bottom: 2px !important;
        display: block;
    }
    
    /* Botón Mapa Personalizado */
    button[kind="secondary"] {
        background-color: #0f766e !important;
        color: white !important;
        border: 1px solid #0f766e !important;
    }
    button[kind="secondary"]:hover {
        background-color: #0d9488 !important;
        border: 1px solid #0d9488 !important;
    }
    
    .analisis-box { background-color: #1e293b; padding: 20px; border-radius: 8px; border-left: 5px solid #2E7D32; margin-top: 10px; font-size: 15px;}

    /* Alerta crítica con tonos suaves y alta legibilidad */
    .alerta-critica-box {
        background-color: #2a1b24;
        border: 1px solid #4c2332;
        border-left: 5px solid #fb7185;
        color: #ffe4e6 !important;
        padding: 14px 18px;
        border-radius: 8px;
        margin-bottom: 14px;
        font-size: 14px;
        line-height: 1.5;
    }
    .alerta-critica-box strong {
        color: #ffffff !important;
    }

/* === OPTIMIZACIÓN RESPONSIVA PARA CELULAR === */
    @media (max-width: 768px) {
        .block-container {
            padding-top: 1.2rem !important;
            padding-left: 0.75rem !important;
            padding-right: 0.75rem !important;
            padding-bottom: 2rem !important;
        }
        .main-title {
            font-size: 21px !important;
        }
        .subtitle {
            font-size: 10px !important;
            margin-bottom: 14px !important;
        }
        /* Controles táctiles más cómodos */
        .stButton > button,
        .stDownloadButton > button,
        div[data-testid="stPopover"] > button {
            min-height: 46px !important;
            font-size: 14px !important;
        }
        .stSelectbox > div > div,
        .stMultiSelect > div > div,
        .stTextInput > div > div {
            min-height: 44px !important;
            font-size: 15px !important;
        }
        /* Pestañas con scroll horizontal limpio en pantalla angosta */
        div[data-baseweb="tab-list"] {
            overflow-x: auto !important;
            flex-wrap: nowrap !important;
            gap: 6px !important;
            padding-bottom: 4px !important;
        }
        button[data-baseweb="tab"] {
            white-space: nowrap !important;
            font-size: 13px !important;
            padding: 8px 12px !important;
        }
        /* Tarjetas KPI compactas y legibles */
        div[data-testid="stMetric"] {
            background-color: #1e293b;
            border: 1px solid #334155;
            border-radius: 8px;
            padding: 10px 12px !important;
            margin-bottom: 6px !important;
        }
        div[data-testid="stMetricValue"] {
            font-size: 20px !important;
        }
        /* Evitar que gráficas anchas desborden la pantalla */
        .js-plotly-plot, .plotly {
            max-width: 100% !important;
            overflow-x: auto !important;
        }
    }

</style>
""", unsafe_allow_html=True)

st.markdown('<div class="main-title">🌱 Dashboard SIACON</div>', unsafe_allow_html=True)
st.markdown('<div class="subtitle">Generador de Reportes.</div>', unsafe_allow_html=True)

# -----------------------------------------------------------------------------
# 2. CONEXIÓN Y CARGA DE CATÁLOGOS DESDE SUPABASE
# -----------------------------------------------------------------------------
conn = st.connection("supabase", type="sql", ttl=3600)

@st.cache_data(ttl=86400, show_spinner=False)
def cargar_catalogos():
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
    except Exception:
        return (
            ["Todos", "Sinaloa", "Sonora", "Michoacán", "Jalisco", "Zacatecas"],
            ["Maíz grano", "Frijol", "Sorgo grano", "Trigo grano"],
            ["Blanco", "Amarillo", "Negro", "Pinto"],
            ["Otoño-Invierno", "Primavera-Verano", "Perennes"],
            ["Riego", "Temporal"],
            {
                "Maíz grano": ["Amarillo", "Blanco"],
                "Frijol": ["Negro", "Pinto"],
                "Sorgo grano": ["Sin clasificar"],
                "Trigo grano": ["Cristalino", "Panificable"],
            },
        )

(
    lista_estados,
    lista_cultivos,
    lista_variedades,
    lista_ciclos_db,
    lista_modalidades_db,
    mapa_cultivo_variedades,
) = cargar_catalogos()

@st.cache_data(show_spinner=False)
def cargar_mapas_geojson():
    def procesar_geojson(geojson_data):
        for i, feature in enumerate(geojson_data.get('features', [])):
            feature['id'] = str(i)
            geom = feature.get('geometry')
            if not geom:
                continue
            g_type = geom.get('type')
            coords = geom.get('coordinates', [])
            if g_type == 'Polygon':
                geom['coordinates'] = [anillo[::-1] for anillo in coords]
            elif g_type == 'MultiPolygon':
                geom['coordinates'] = [[anillo[::-1] for anillo in poli] for poli in coords]
        return geojson_data

    try:
        with open("geo_estados.json", "r", encoding="utf-8") as f:
            geo_estados = procesar_geojson(json.load(f))
        with open("geo_municipios.json", "r", encoding="utf-8") as f:
            geo_municipios = procesar_geojson(json.load(f))
        return geo_estados, geo_municipios
    except Exception as e:
        st.error(f"Error técnico detallado: {e}")
        return None, None

geo_estados_data, geo_municipios_data = cargar_mapas_geojson()

columnas_metricas = {
    "Producción": "volumenproduccion",
    "Superficie sembrada": "sembrada",
    "Superficie cosechada": "cosechada",
    "Superficie siniestrada": "siniestrada",
    "Rendimiento": "rendimiento",
    "Valor de la producción": "valorproduccion",
    "Precio medio rural": "preciomediorural",
    "Índice de siniestralidad": "indice_siniestralidad"
}

unidades_metricas = {
    "Producción": "ton",
    "Superficie sembrada": "ha",
    "Superficie cosechada": "ha",
    "Superficie siniestrada": "ha",
    "Rendimiento": "ton/ha",
    "Valor de la producción": "miles de pesos",
    "Precio medio rural": "$/ton",
    "Índice de siniestralidad": "%"
}

METRICAS_PROMEDIO = {"Rendimiento", "Precio medio rural", "Índice de siniestralidad"}

GRUPOS_CULTIVOS_OPCIONES = [
    "Todos",
    "Alimentación y Agroindustriales",
    "Alimentación, Agroindustriales y Ornamentales",
    "Viveros, semillas para siembra y cultivos en m²/plantas/gruesas/manojos",
]

def _clausula_grupo_cultivos(grupo_sel: str) -> str:
    """Devuelve la condición SQL para filtrar cultivos según su clasificación productiva y unidad de medida."""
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

def hex_to_rgba(hex_color: str, alpha: float = 0.42) -> str:
    h = hex_color.lstrip("#")
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    return f"rgba({r}, {g}, {b}, {alpha})"

PALETAS_SANKEY = {
    "C": ["#22c55e", "#10b981", "#84cc16", "#16a34a", "#4ade80", "#059669"],  # Verdes (Cultivo)
    "V": ["#f59e0b", "#eab308", "#f97316", "#fbbf24", "#fb923c", "#d97706"],  # Dorados/Naranjas (Variedad)
    "E": ["#06b6d4", "#3b82f6", "#8b5cf6", "#ec4899", "#14b8a6", "#6366f1", "#0ea5e9", "#a855f7"],  # Cian/Azul/Violeta (Estado)
    "M": ["#38bdf8", "#818cf8", "#f472b6", "#2dd4bf", "#a78bfa", "#60a5fa", "#fb7185", "#34d399"],  # Pasteles vibrantes (Municipio)
}

FLUJOS_SANKEY_CONFIG = {
    # 4 variables
    "Cultivo → Variedad → Estado → Municipio": ["cultivo", "variedad", "estado", "municipio"],
    "Cultivo → Estado → Variedad → Municipio": ["cultivo", "estado", "variedad", "municipio"],
    # 3 variables
    "Cultivo → Estado → Municipio (Sin variedad)": ["cultivo", "estado", "municipio"],
    "Estado → Cultivo → Variedad": ["estado", "cultivo", "variedad"],
    # 2 variables
    "Estado → Cultivo": ["estado", "cultivo"],
    "Cultivo → Estado": ["cultivo", "estado"],
    "Cultivo → Variedad": ["cultivo", "variedad"],
    "Estado → Variedad": ["estado", "variedad"],
    "Variedad → Estado": ["variedad", "estado"],
    "Estado → Municipio": ["estado", "municipio"],
    "Cultivo → Municipio": ["cultivo", "municipio"],
    "Variedad → Municipio": ["variedad", "municipio"],
}

META_DIM_SANKEY = {
    "cultivo":   {"label": "🌾 Cantidad de cultivos",   "col_node": "n_cult", "max_cap": 30, "default": 8,  "plural": "cultivos"},
    "variedad":  {"label": "🌱 Cantidad de variedades", "col_node": "n_var",  "max_cap": 30, "default": 10, "plural": "variedades"},
    "estado":    {"label": "🗺️ Cantidad de estados",    "col_node": "n_est",  "max_cap": 32, "default": 8,  "plural": "estados"},
    "municipio": {"label": "🏘️ Cantidad de municipios", "col_node": "n_mun",  "max_cap": 30, "default": 12, "plural": "municipios"},
}

def _contar_unicos_dim(df_in: pd.DataFrame, dim: str) -> int:
    if df_in.empty:
        return 0
    if dim == "estado":
        return int(df_in[~df_in["estado"].isin(["Nacional", "General"])]["estado"].dropna().nunique())
    if dim == "municipio":
        sub = df_in[~df_in["municipio"].isin(["General", "Nacional"])]
        return int(sub[["estado", "municipio"]].dropna().drop_duplicates().shape[0])
    return int(df_in[dim].dropna().nunique())

def _render_slider_dim(df_in: pd.DataFrame, dim: str, key_prefix: str) -> int:
    meta = META_DIM_SANKEY[dim]
    n_u = _contar_unicos_dim(df_in, dim)
    max_v = max(2, min(meta["max_cap"], n_u)) if n_u > 0 else 2
    default_v = min(meta["default"], max_v)
    slider_key = f"{key_prefix}_{dim}"
    if slider_key in st.session_state:
        if st.session_state[slider_key] > max_v:
            st.session_state[slider_key] = max_v
        elif st.session_state[slider_key] < 1:
            st.session_state[slider_key] = 1
    return st.slider(
        meta["label"],
        min_value=1,
        max_value=max_v,
        value=default_v,
        step=1,
        disabled=(n_u <= 1),
        key=slider_key,
    )

def _filtrar_top_dim(df_in: pd.DataFrame, dim: str, top_n: int, metrica: str, op_agg: str) -> pd.DataFrame:
    if df_in.empty:
        return df_in
    if dim == "municipio":
        top_df = (
            df_in.groupby(["estado", "municipio"], as_index=False)[metrica]
            .agg(op_agg)
            .sort_values(metrica, ascending=False)
            .head(top_n)
        )
        claves = set(zip(top_df["estado"], top_df["municipio"]))
        return df_in[df_in.apply(lambda r: (r["estado"], r["municipio"]) in claves, axis=1)].copy()
    top_df = (
        df_in.groupby(dim, as_index=False)[metrica]
        .agg(op_agg)
        .sort_values(metrica, ascending=False)
        .head(top_n)
    )
    return df_in[df_in[dim].isin(set(top_df[dim].tolist()))].copy()

# -----------------------------------------------------------------------------
# 3. SECCIÓN 1: FILTROS (ESCRITURA DIRECTA EN CULTIVOS + CASILLAS EN VARIEDADES)
# -----------------------------------------------------------------------------
st.markdown("<h4 style='color: #d4af37 !important;'>1. Parámetros</h4>", unsafe_allow_html=True)

if "variedades_checked_map" not in st.session_state:
    st.session_state["variedades_checked_map"] = {}
if "variedades_globales_checked" not in st.session_state:
    st.session_state["variedades_globales_checked"] = []

variedades_por_cultivo = {}
variedades_globales = []

c1, c2, c3, c4 = st.columns(4)
with c1:
    st.markdown("<div class='param-label'>🌾 CULTIVO(S)</div>", unsafe_allow_html=True)
    default_cultivos = ["Maíz grano"] if "Maíz grano" in lista_cultivos else []
    cultivos_seleccionados = st.multiselect(
        "CULTIVO(S)",
        options=lista_cultivos,
        default=default_cultivos,
        placeholder="Escribe un cultivo y selecciónalo...",
        label_visibility="collapsed",
    )

with c2:
    st.markdown("<div class='param-label'>🌱 VARIEDAD(ES)</div>", unsafe_allow_html=True)
    if len(cultivos_seleccionados) == 0:
        n_vg = len(st.session_state["variedades_globales_checked"])
        lbl_vg = f"{n_vg} seleccionada(s)" if n_vg > 0 else "Todas las variedades"
        with st.popover(lbl_vg, use_container_width=True):
            busq_vg = st.text_input("Buscar variedad...", key="busq_var_global", placeholder="Ej: Blanco, Negro...")
            vars_filtradas = [
                v_item for v_item in lista_variedades
                if busq_vg.strip().lower() in v_item.lower()
            ] if busq_vg.strip() else lista_variedades
            sel_vg = set(st.session_state["variedades_globales_checked"])
            with st.container(height=240):
                for v_item in vars_filtradas:
                    marcado = st.checkbox(v_item, value=(v_item in sel_vg), key=f"chk_vg_{v_item}")
                    if marcado:
                        sel_vg.add(v_item)
                    else:
                        sel_vg.discard(v_item)
            st.session_state["variedades_globales_checked"] = sorted(sel_vg)
        variedades_globales = st.session_state["variedades_globales_checked"]

    elif len(cultivos_seleccionados) == 1:
        cultivo_unico = cultivos_seleccionados[0]
        opciones_var = mapa_cultivo_variedades.get(cultivo_unico, lista_variedades)
        sel_u = set(st.session_state["variedades_checked_map"].get(cultivo_unico, []))
        lbl_vu = f"{len(sel_u)} seleccionada(s)" if sel_u else f"Todas ({cultivo_unico})"
        with st.popover(lbl_vu, use_container_width=True):
            busq_vu = st.text_input("Buscar variedad...", key=f"busq_vu_{cultivo_unico}", placeholder="Ej: Blanco, Amarillo...")
            vars_filtradas = [
                v_item for v_item in opciones_var
                if busq_vu.strip().lower() in v_item.lower()
            ] if busq_vu.strip() else opciones_var
            with st.container(height=240):
                for v_item in vars_filtradas:
                    marcado = st.checkbox(v_item, value=(v_item in sel_u), key=f"chk_v_{cultivo_unico}_{v_item}")
                    if marcado:
                        sel_u.add(v_item)
                    else:
                        sel_u.discard(v_item)
            st.session_state["variedades_checked_map"][cultivo_unico] = sorted(sel_u)
        variedades_por_cultivo[cultivo_unico] = st.session_state["variedades_checked_map"][cultivo_unico]
        if variedades_por_cultivo[cultivo_unico]:
            st.caption(f"Variedades: {', '.join(variedades_por_cultivo[cultivo_unico][:3])}")

    else:
        st.text_input(
            "Variedades múltiples",
            value=f"Configura abajo ({len(cultivos_seleccionados)} cultivos)",
            disabled=True,
            label_visibility="collapsed",
        )

with c3:
    st.markdown("<div class='param-label'>📍 ESTADO</div>", unsafe_allow_html=True)
    estado_input = st.selectbox("ESTADO", lista_estados, label_visibility="collapsed")

with c4:
    st.markdown("<div class='param-label'>🏘️ MUNICIPIO</div>", unsafe_allow_html=True)
    municipio_input = st.text_input("MUNICIPIO", placeholder="Ej: Ahome, Guasave...", label_visibility="collapsed")

# Selector dinámico con casillas de verificación por cultivo cuando hay 2 o más cultivos
if len(cultivos_seleccionados) > 1:
    st.caption("🌱 Selecciona las variedades con las casillas para cada cultivo (sin marcar = todas las variedades):")
    num_cols = min(len(cultivos_seleccionados), 4)
    for start_idx in range(0, len(cultivos_seleccionados), num_cols):
        batch = cultivos_seleccionados[start_idx : start_idx + num_cols]
        var_cols = st.columns(len(batch))
        for col_ui, cult in zip(var_cols, batch):
            with col_ui:
                opciones_var = mapa_cultivo_variedades.get(cult, [])
                if opciones_var:
                    sel_m = set(st.session_state["variedades_checked_map"].get(cult, []))
                    lbl_vm = f"{cult}: {len(sel_m)} var." if sel_m else f"{cult}: Todas"
                    with st.popover(lbl_vm, use_container_width=True):
                        busq_vm = st.text_input("Buscar...", key=f"busq_vm_{cult}", placeholder="Filtrar variedad...")
                        vars_f = [
                            v_item for v_item in opciones_var
                            if busq_vm.strip().lower() in v_item.lower()
                        ] if busq_vm.strip() else opciones_var
                        with st.container(height=200):
                            for v_item in vars_f:
                                marcado = st.checkbox(v_item, value=(v_item in sel_m), key=f"chk_v_{cult}_{v_item}")
                                if marcado:
                                    sel_m.add(v_item)
                                else:
                                    sel_m.discard(v_item)
                        st.session_state["variedades_checked_map"][cult] = sorted(sel_m)
                    variedades_por_cultivo[cult] = st.session_state["variedades_checked_map"][cult]
                else:
                    variedades_por_cultivo[cult] = []
                    st.text_input(
                        f"Variedades de {cult}",
                        value="Sin variedades registradas",
                        disabled=True,
                        key=f"var_none_{cult}",
                    )

c5, c6, c7, c8 = st.columns(4)
with c5:
    ciclos = st.multiselect("🌤️ CICLO", lista_ciclos_db, default=[])
with c6:
    modalidades = st.multiselect("💧 MODALIDAD", lista_modalidades_db, default=[])
with c7:
    metricas_seleccionadas = st.multiselect("📊 MÉTRICA(S) [1 o 2 recomendadas]", list(columnas_metricas.keys()), default=["Producción"])
with c8:
    anios = st.slider("📅 RANGO DE AÑOS", 2003, 2025, (2018, 2025))

# Regla de clasificación de cultivos
grupo_cultivos_sel = st.selectbox(
    "🧺 GRUPO / CLASIFICACIÓN DE CULTIVOS",
    GRUPOS_CULTIVOS_OPCIONES,
    index=0,
    key="filtro_grupo_cultivos",
)

st.markdown("---")

datos_disponibles = False
df = pd.DataFrame()

# Configuración de descarga PNG en alta resolución para gráficas
PLOTLY_PNG_CONFIG_CHART = {
    "displaylogo": False,
    "toImageButtonOptions": {
        "format": "png",
        "filename": "grafica_siacon",
        "height": 850,
        "width": 1400,
        "scale": 3,
    },
}

# -----------------------------------------------------------------------------
# 4. CAPA DE VISUALIZACIÓN INMEDIATA (DASHBOARD)
# -----------------------------------------------------------------------------
if not metricas_seleccionadas:
    st.warning("⚠️ Selecciona al menos una métrica para visualizar los datos.")
elif len(metricas_seleccionadas) > 2:
    st.warning("⚠️ Para una mejor visualización, se recomienda seleccionar un máximo de 2 métricas simultáneas.")
else:
    select_metrics = []
    for m_label in metricas_seleccionadas:
        col_db = columnas_metricas[m_label]
        if col_db in ['rendimiento', 'preciomediorural', 'indice_siniestralidad']:
            select_metrics.append(f"AVG(a.{col_db}) as {col_db}")
        else:
            select_metrics.append(f"SUM(a.{col_db}) as {col_db}")

    metrics_sql = ", ".join(select_metrics)

    query = f"""
    SELECT 
        a.anio, 
        COALESCE(c.nomcultivo, 'Sin cultivo') as cultivo,
        COALESCE(v.nomvariedad, 'Sin variedad') as variedad,
        COALESCE(e.nomestado, 'Nacional') as estado,
        COALESCE(m.nommunicipio, 'General') as municipio,
        {metrics_sql}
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

    # Regla de grupo/clasificación de cultivos
    query += _clausula_grupo_cultivos(grupo_cultivos_sel)

    # Filtro combinado de múltiples cultivos y sus variedades específicas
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

    # Coincidencia exacta para Estado (evita que "Baja California" incluya "Baja California Sur")
    if estado_input != "Todos" and estado_input.lower() not in ["nacional"]:
        query += " AND LOWER(TRIM(e.nomestado)) = LOWER(TRIM(:estado))"
        params["estado"] = estado_input

    # Coincidencia exacta para Municipio(s) separados por coma (evita cruces parciales de nombres)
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

    try:
        df = conn.query(query, params=params)

        if not df.empty:
            datos_disponibles = True
            cols_to_plot = []
            for m_label in metricas_seleccionadas:
                col_db = columnas_metricas[m_label]
                df[m_label] = pd.to_numeric(df[col_db], errors='coerce').fillna(0)
                cols_to_plot.append(m_label)

            agg_funcs = {m: ("mean" if m in METRICAS_PROMEDIO else "sum") for m in cols_to_plot}
            ultimo_anio = int(df["anio"].max())
            anios_disp_todos = sorted([int(a) for a in df["anio"].dropna().unique().tolist()])

            # -----------------------------------------------------------------
            # EVOLUCIÓN TEMPORAL CON DESGLOSE SANKEY ACTIVABLE POR AÑO
            # -----------------------------------------------------------------
            g_col1, g_col2 = st.columns([2.2, 1])

            with g_col1:
                st.markdown("### 📈 Evolución Temporal con Desglose Sankey por Año")

                # Controles principales: tipo de gráfico, tendencia y activador del menú Sankey
                opt_c1, opt_c2, opt_c3 = st.columns([1.1, 1.1, 1.3])
                with opt_c1:
                    tipo_grafico_ev = st.selectbox(
                        "📊 Tipo de gráfico",
                        ["Líneas", "Barras", "Área"],
                        key="ev_tipo_grafico",
                    )
                with opt_c2:
                    st.write("")
                    mostrar_tendencia = st.checkbox(
                        "📉 Mostrar línea de tendencia",
                        value=False,
                        key="ev_mostrar_tendencia",
                    )
                with opt_c3:
                    st.write("")
                    activar_sankey_ev = st.checkbox(
                        "🔀 Activar desglose Sankey",
                        value=False,
                        key="ev_activar_sankey",
                    )

                anios_sankey_sel = []
                orden_sankey = "Cultivo → Estado → Municipio"
                top_n_est_sk = 6
                top_n_mun_sk = 8

                if activar_sankey_ev:
                    ev_c1, ev_c2, ev_c3, ev_c4 = st.columns([1.4, 1.5, 0.85, 0.85])
                    with ev_c1:
                        default_anios_sk = [ultimo_anio] if ultimo_anio in anios_disp_todos else []
                        anios_sankey_sel = st.multiselect(
                            "📅 Año(s) para brotar Sankey (1 o 2)",
                            options=anios_disp_todos,
                            default=default_anios_sk,
                            max_selections=2,
                            key="anios_sankey_vertical",
                        )
                    with ev_c2:
                        orden_sankey = st.selectbox(
                            "🔄 Flujo vertical (abajo → arriba)",
                            [
                                "Cultivo → Estado → Municipio",
                                "Cultivo → Variedad → Estado → Municipio",
                                "Cultivo → Estado → Variedad → Municipio",
                                "Estado → Cultivo → Variedad",
                            ],
                            key="sankey_orden_vertical",
                        )
                    with ev_c3:
                        top_n_est_sk = st.slider("🗺️ Estados", 1, 15, 6, 1, key="sk_v_est")
                    with ev_c4:
                        top_n_mun_sk = st.slider("🏘️ Municipios", 3, 20, 8, 1, key="sk_v_mun")

                df_plot_line = df.groupby("anio", as_index=False).agg(agg_funcs).sort_values("anio")
                metrica_main = cols_to_plot[0]
                unidad_main = unidades_metricas.get(metrica_main, "")
                op_main = "mean" if metrica_main in METRICAS_PROMEDIO else "sum"

                tiene_sankey_v = activar_sankey_ev and (len(anios_sankey_sel) > 0)
                y_domain_line = [0.0, 0.36] if tiene_sankey_v else [0.0, 1.0]

                fig_line = go.Figure()

                # Trazo principal según tipo de gráfico seleccionado
                if tipo_grafico_ev == "Barras":
                    fig_line.add_trace(
                        go.Bar(
                            x=df_plot_line["anio"],
                            y=df_plot_line[metrica_main],
                            name=metrica_main,
                            marker=dict(
                                color=["#facc15" if int(a) in anios_sankey_sel else "#d4af37" for a in df_plot_line["anio"]],
                                line=dict(width=1.5, color="#ffffff"),
                            ),
                            offsetgroup=0,
                            hovertemplate="Año %{x}<br>" + metrica_main + ": %{y:,.2f} " + unidad_main + "<extra></extra>",
                        )
                    )
                else:
                    fig_line.add_trace(
                        go.Scatter(
                            x=df_plot_line["anio"],
                            y=df_plot_line[metrica_main],
                            name=metrica_main,
                            mode="lines+markers",
                            fill="tozeroy" if tipo_grafico_ev == "Área" else None,
                            fillcolor="rgba(212, 175, 55, 0.18)" if tipo_grafico_ev == "Área" else None,
                            marker=dict(
                                size=[12 if int(a) in anios_sankey_sel else 8 for a in df_plot_line["anio"]],
                                color=["#ffffff" if int(a) in anios_sankey_sel else "#d4af37" for a in df_plot_line["anio"]],
                                line=dict(width=2, color="#d4af37"),
                            ),
                            line=dict(width=3, color="#d4af37"),
                            hovertemplate="Año %{x}<br>" + metrica_main + ": %{y:,.2f} " + unidad_main + "<extra></extra>",
                        )
                    )

                # Segunda métrica si está seleccionada
                if len(cols_to_plot) == 2:
                    if tipo_grafico_ev == "Barras":
                        fig_line.add_trace(
                            go.Bar(
                                x=df_plot_line["anio"],
                                y=df_plot_line[cols_to_plot[1]],
                                name=cols_to_plot[1],
                                marker=dict(color="#00ACC1", opacity=0.85),
                                yaxis="y2",
                                offsetgroup=1,
                                hovertemplate="Año %{x}<br>" + cols_to_plot[1] + ": %{y:,.2f}<extra></extra>",
                            )
                        )
                    else:
                        fig_line.add_trace(
                            go.Scatter(
                                x=df_plot_line["anio"],
                                y=df_plot_line[cols_to_plot[1]],
                                name=cols_to_plot[1],
                                mode="lines+markers",
                                fill="tozeroy" if tipo_grafico_ev == "Área" else None,
                                fillcolor="rgba(0, 172, 193, 0.14)" if tipo_grafico_ev == "Área" else None,
                                marker=dict(size=8, color="#00ACC1", line=dict(width=1.5, color="#ffffff")),
                                line=dict(width=2.5, color="#00ACC1"),
                                yaxis="y2",
                                hovertemplate="Año %{x}<br>" + cols_to_plot[1] + ": %{y:,.2f}<extra></extra>",
                            )
                        )

                # Línea de tendencia (regresión lineal)
                if mostrar_tendencia and len(df_plot_line) >= 2:
                    x_num = df_plot_line["anio"].astype(float).values
                    y_num = df_plot_line[metrica_main].astype(float).values
                    slope, intercept = np.polyfit(x_num, y_num, 1)
                    y_trend = slope * x_num + intercept
                    fig_line.add_trace(
                        go.Scatter(
                            x=df_plot_line["anio"],
                            y=y_trend,
                            name=f"Tendencia ({metrica_main})",
                            mode="lines",
                            line=dict(color="#ef4444", width=2.2, dash="dash"),
                            hovertemplate="Año %{x}<br>Tendencia: %{y:,.2f} " + unidad_main + "<extra></extra>",
                        )
                    )
                    if len(cols_to_plot) == 2:
                        y_num2 = df_plot_line[cols_to_plot[1]].astype(float).values
                        slope2, intercept2 = np.polyfit(x_num, y_num2, 1)
                        y_trend2 = slope2 * x_num + intercept2
                        fig_line.add_trace(
                            go.Scatter(
                                x=df_plot_line["anio"],
                                y=y_trend2,
                                name=f"Tendencia ({cols_to_plot[1]})",
                                mode="lines",
                                yaxis="y2",
                                line=dict(color="#38bdf8", width=2, dash="dot"),
                                hovertemplate="Año %{x}<br>Tendencia: %{y:,.2f}<extra></extra>",
                            )
                        )

                # Rango fijo de ejes para alinear los Sankeys exactamente sobre el punto/barra (x, y)
                x_min = float(df_plot_line["anio"].min()) - 0.65
                x_max = float(df_plot_line["anio"].max()) + 0.65
                y_vals = df_plot_line[metrica_main].astype(float)
                y_min_v, y_max_v = float(y_vals.min()), float(y_vals.max())
                y_pad = (y_max_v - y_min_v) * 0.15 if y_max_v > y_min_v else max(abs(y_max_v) * 0.15, 1.0)
                if tipo_grafico_ev in ("Barras", "Área"):
                    y_range_low = min(0.0, y_min_v)
                    y_range_high = y_max_v + y_pad
                else:
                    y_range_low, y_range_high = y_min_v - y_pad, y_max_v + y_pad

                # Verificar si son 2 años y 1 solo cultivo para entrelazar estados directamente arriba
                cultivos_en_df = [c for c in df["cultivo"].dropna().unique().tolist() if c != "Sin cultivo"]
                es_entrelazado_estados = (len(anios_sankey_sel) == 2) and (len(cultivos_en_df) == 1)

                if tiene_sankey_v and es_entrelazado_estados:
                    yr1, yr2 = sorted(anios_sankey_sel)
                    cultivo_unico_lbl = cultivos_en_df[0]
                    df_2y = df[(df["anio"].isin([yr1, yr2])) & (df[metrica_main] > 0)].copy()
                    df_2y = df_2y[~df_2y["estado"].isin(["Nacional", "General"])]

                    if not df_2y.empty:
                        piv_est = (
                            df_2y.groupby(["estado", "anio"], as_index=False)[metrica_main]
                            .agg(op_main)
                            .pivot_table(index="estado", columns="anio", values=metrica_main, aggfunc="first", fill_value=0.0)
                            .reset_index()
                        )
                        if yr1 not in piv_est.columns:
                            piv_est[yr1] = 0.0
                        if yr2 not in piv_est.columns:
                            piv_est[yr2] = 0.0
                        piv_est["total_ref"] = piv_est[yr1] + piv_est[yr2]
                        piv_est = piv_est[piv_est["total_ref"] > 0].sort_values("total_ref", ascending=False).head(top_n_est_sk)

                        if not piv_est.empty:
                            x_norm_1 = (float(yr1) - x_min) / (x_max - x_min)
                            x_norm_2 = (float(yr2) - x_min) / (x_max - x_min)
                            x0_ent = max(0.02, min(x_norm_1, x_norm_2) - 0.06)
                            x1_ent = min(0.98, max(x_norm_1, x_norm_2) + 0.06)
                            if (x1_ent - x0_ent) < 0.38:
                                mid_x = (x0_ent + x1_ent) / 2.0
                                x0_ent = max(0.02, mid_x - 0.22)
                                x1_ent = min(0.98, mid_x + 0.22)

                            n_est_ent = len(piv_est)
                            nodos_e = [f"{cultivo_unico_lbl} {yr1}"]
                            colores_e = ["#3b82f6"]
                            src_e, tgt_e, val_e, lcol_e = [], [], [], []

                            for idx_i, (_, r_e) in enumerate(piv_est.iterrows(), start=1):
                                est_nom = str(r_e["estado"])
                                v1 = float(r_e[yr1])
                                nodos_e.append(f"{est_nom} ({yr1})")
                                colores_e.append(PALETAS_SANKEY["E"][(idx_i - 1) % len(PALETAS_SANKEY["E"])])
                                if v1 > 0:
                                    src_e.append(0)
                                    tgt_e.append(idx_i)
                                    val_e.append(v1)
                                    lcol_e.append(hex_to_rgba(PALETAS_SANKEY["E"][(idx_i - 1) % len(PALETAS_SANKEY["E"])], 0.35))

                            for idx_i, (_, r_e) in enumerate(piv_est.iterrows(), start=1):
                                est_nom = str(r_e["estado"])
                                v1 = float(r_e[yr1])
                                v2 = float(r_e[yr2])
                                if v1 > 0:
                                    pct = ((v2 - v1) / v1) * 100.0
                                    signo = "+" if pct >= 0 else ""
                                    lbl_2 = f"{est_nom} ({signo}{pct:.1f}%)"
                                    color_var = "#22c55e" if pct >= 0 else "#ef4444"
                                else:
                                    lbl_2 = f"{est_nom} (Nuevo)"
                                    color_var = "#22c55e"

                                idx_n2 = n_est_ent + idx_i
                                nodos_e.append(lbl_2)
                                colores_e.append(color_var)

                                flujo_medio = max(v1, v2) if (v1 > 0 and v2 > 0) else (v1 if v1 > 0 else v2)
                                if flujo_medio > 0:
                                    src_e.append(idx_i)
                                    tgt_e.append(idx_n2)
                                    val_e.append(flujo_medio)
                                    lcol_e.append(hex_to_rgba(color_var, 0.50))

                            idx_final = 2 * n_est_ent + 1
                            nodos_e.append(f"{cultivo_unico_lbl} {yr2}")
                            colores_e.append("#f59e0b")

                            for idx_i, (_, r_e) in enumerate(piv_est.iterrows(), start=1):
                                v2 = float(r_e[yr2])
                                v1 = float(r_e[yr1])
                                color_var = "#22c55e" if v2 >= v1 else "#ef4444"
                                if v2 > 0:
                                    src_e.append(n_est_ent + idx_i)
                                    tgt_e.append(idx_final)
                                    val_e.append(v2)
                                    lcol_e.append(hex_to_rgba(color_var, 0.42))

                            fig_line.add_trace(
                                go.Sankey(
                                    orientation="h",
                                    arrangement="snap",
                                    domain=dict(x=[x0_ent, x1_ent], y=[0.44, 0.97]),
                                    node=dict(
                                        pad=12,
                                        thickness=16,
                                        line=dict(color="#0b1325", width=0.8),
                                        label=nodos_e,
                                        color=colores_e,
                                        hovertemplate="%{label}<br>%{value:,.2f} " + unidad_main + "<extra></extra>",
                                    ),
                                    link=dict(
                                        source=src_e,
                                        target=tgt_e,
                                        value=val_e,
                                        color=lcol_e,
                                        hovertemplate="%{source.label} → %{target.label}<br>%{value:,.2f} " + unidad_main + "<extra></extra>",
                                    ),
                                )
                            )

                elif tiene_sankey_v:
                    half_w = 0.13 if len(anios_sankey_sel) == 2 else 0.16
                    for yr_sel in sorted(anios_sankey_sel):
                        row_yr = df_plot_line[df_plot_line["anio"] == yr_sel]
                        if row_yr.empty:
                            continue
                        val_yr = float(row_yr[metrica_main].iloc[0])

                        x_norm = (float(yr_sel) - x_min) / (x_max - x_min)
                        y_norm = y_domain_line[0] + (y_domain_line[1] - y_domain_line[0]) * ((val_yr - y_range_low) / (y_range_high - y_range_low))

                        x0 = max(0.01, min(0.99 - 2 * half_w, x_norm - half_w))
                        x1 = min(0.99, x0 + 2 * half_w)
                        y0 = min(0.46, max(0.06, y_norm + 0.02))
                        y1 = min(0.98, y0 + 0.54)

                        df_y = df[(df["anio"] == yr_sel) & (df[metrica_main] > 0)].copy()
                        df_y = df_y[~df_y["estado"].isin(["Nacional", "General"])]
                        df_y = df_y[~df_y["municipio"].isin(["General", "Nacional"])]
                        if df_y.empty:
                            continue

                        top_e = df_y.groupby("estado", as_index=False)[metrica_main].agg(op_main).sort_values(metrica_main, ascending=False).head(top_n_est_sk)
                        df_y = df_y[df_y["estado"].isin(set(top_e["estado"].tolist()))].copy()

                        if orden_sankey != "Estado → Cultivo → Variedad":
                            top_m = df_y.groupby(["estado", "municipio"], as_index=False)[metrica_main].agg(op_main).sort_values(metrica_main, ascending=False).head(top_n_mun_sk)
                            df_y = df_y[df_y.apply(lambda r: (r["estado"], r["municipio"]) in set(zip(top_m["estado"], top_m["municipio"])), axis=1)].copy()

                        df_y["n_cult"] = "C|" + df_y["cultivo"].astype(str)
                        df_y["n_var"] = "V|" + df_y["variedad"].astype(str)
                        df_y["n_est"] = "E|" + df_y["estado"].astype(str)
                        df_y["n_mun"] = "M|" + df_y["municipio"].astype(str)

                        if orden_sankey == "Cultivo → Variedad → Estado → Municipio":
                            nivs_v = ["n_mun", "n_est", "n_var", "n_cult"]
                        elif orden_sankey == "Cultivo → Estado → Variedad → Municipio":
                            nivs_v = ["n_mun", "n_var", "n_est", "n_cult"]
                        elif orden_sankey == "Estado → Cultivo → Variedad":
                            nivs_v = ["n_var", "n_cult", "n_est"]
                        else:
                            nivs_v = ["n_mun", "n_est", "n_cult"]

                        lks_v = pd.concat(
                            [
                                df_y.groupby([nivs_v[i], nivs_v[i + 1]], as_index=False)[metrica_main]
                                .agg(op_main)
                                .rename(columns={nivs_v[i]: "src", nivs_v[i + 1]: "tgt", metrica_main: "val"})
                                for i in range(len(nivs_v) - 1)
                            ],
                            ignore_index=True,
                        )
                        lks_v = lks_v[lks_v["val"] > 0]
                        if lks_v.empty:
                            continue

                        nodos_v = list(dict.fromkeys(lks_v["src"].tolist() + lks_v["tgt"].tolist()))
                        idx_v = {n: i for i, n in enumerate(nodos_v)}
                        cnt_v = {"C": 0, "V": 0, "E": 0, "M": 0}
                        lbl_v, col_v, cmap_v = [], [], {}
                        for n in nodos_v:
                            pf, et = n.split("|", 1)
                            pal = PALETAS_SANKEY.get(pf, ["#64748b"])
                            hx = pal[cnt_v.get(pf, 0) % len(pal)]
                            cnt_v[pf] = cnt_v.get(pf, 0) + 1
                            lbl_v.append(et)
                            col_v.append(hx)
                            cmap_v[n] = hx

                        fig_line.add_trace(
                            go.Sankey(
                                orientation="v",
                                arrangement="snap",
                                domain=dict(x=[x0, x1], y=[y0, y1]),
                                node=dict(
                                    pad=8,
                                    thickness=12,
                                    line=dict(color="#0b1325", width=0.6),
                                    label=lbl_v,
                                    color=col_v,
                                    hovertemplate=f"Año {yr_sel}<br>" + "%{label}<br>%{value:,.2f} " + unidad_main + "<extra></extra>",
                                ),
                                link=dict(
                                    source=[idx_v[s] for s in lks_v["src"]],
                                    target=[idx_v[t] for t in lks_v["tgt"]],
                                    value=lks_v["val"].tolist(),
                                    color=[hex_to_rgba(cmap_v.get(t, "#22c55e"), 0.45) for t in lks_v["tgt"]],
                                    hovertemplate=f"Año {yr_sel}<br>" + "%{target.label} → %{source.label}<br>%{value:,.2f} " + unidad_main + "<extra></extra>",
                                ),
                            )
                        )

                layout_kwargs = dict(
                    template="plotly_dark",
                    plot_bgcolor="#0b1325",
                    paper_bgcolor="#0b1325",
                    hovermode="closest",
                    barmode="group",
                    font=dict(color="#ffffff", size=10),
                    legend=dict(font=dict(color="#ffffff"), orientation="h", yanchor="bottom", y=1.01, xanchor="left", x=0),
                    hoverlabel=dict(bgcolor="#1e293b", font=dict(color="#ffffff")),
                    xaxis=dict(
                        title=dict(text="Año", font=dict(color="#ffffff", size=12)),
                        tickfont=dict(color="#ffffff", size=11),
                        showgrid=False,
                        zeroline=False,
                        dtick=1,
                        range=[x_min, x_max],
                    ),
                    yaxis=dict(
                        title=dict(text=f"<b>{metrica_main}</b>", font=dict(color="#ffffff", size=12)),
                        tickfont=dict(color="#ffffff", size=11),
                        showgrid=False,
                        zeroline=False,
                        domain=y_domain_line,
                        range=[y_range_low, y_range_high],
                    ),
                    margin=dict(l=20, r=20, t=30, b=20),
                    height=680 if tiene_sankey_v else 450,
                )
                if len(cols_to_plot) == 2:
                    layout_kwargs["yaxis2"] = dict(
                        title=dict(text=f"<b>{cols_to_plot[1]}</b>", font=dict(color="#00ACC1", size=12)),
                        tickfont=dict(color="#00ACC1", size=11),
                        overlaying="y",
                        side="right",
                        showgrid=False,
                        zeroline=False,
                    )

                fig_line.update_layout(**layout_kwargs)
                st.plotly_chart(fig_line, use_container_width=True, theme=None, config=PLOTLY_PNG_CONFIG_CHART)

            with g_col2:
                for metrica_activa in cols_to_plot:
                    unidad = unidades_metricas.get(metrica_activa, "")
                    st.markdown(f"### 📊 Top {metrica_activa} ({unidad}) - {ultimo_anio}")

                    df_last = df[df["anio"] == ultimo_anio]
                    agrupacion = "municipio" if estado_input != "Todos" else "estado"
                    op_top = "mean" if metrica_activa in METRICAS_PROMEDIO else "sum"

                    df_bar = (
                        df_last.groupby(agrupacion, as_index=False)[metrica_activa]
                        .agg(op_top)
                        .sort_values(metrica_activa, ascending=False)
                        .head(10)
                    )

                    escala_top = [
                        [0.00, "#86cfa5"],
                        [0.50, "#269b63"],
                        [1.00, "#f2c14e"],
                    ]
                    max_bar = float(df_bar[metrica_activa].max()) if not df_bar.empty else 0.0
                    fig_bar = px.bar(
                        df_bar,
                        x=metrica_activa,
                        y=agrupacion,
                        orientation="h",
                        color=metrica_activa,
                        color_continuous_scale=escala_top,
                        range_color=(0, max_bar if max_bar > 0 else 1),
                        text=metrica_activa,
                    )
                    fig_bar.update_traces(
                        texttemplate="%{text:,.2f}",
                        textposition="outside",
                        textfont=dict(color="#ffffff", size=12),
                        cliponaxis=False,
                        marker_line_width=0,
                        hovertemplate="%{y}<br>%{x:,.2f}<extra></extra>",
                    )
                    fig_bar.update_layout(
                        template="plotly_dark",
                        plot_bgcolor="#0b1325",
                        paper_bgcolor="#0b1325",
                        font=dict(color="#ffffff"),
                        hoverlabel=dict(bgcolor="#1e293b", font=dict(color="#ffffff")),
                        xaxis=dict(
                            title="",
                            tickfont=dict(color="#ffffff"),
                            showgrid=False,
                            zeroline=False,
                        ),
                        yaxis=dict(
                            title="",
                            autorange="reversed",
                            tickfont=dict(color="#ffffff", size=12),
                            showgrid=False,
                            zeroline=False,
                        ),
                        showlegend=False,
                        coloraxis_showscale=False,
                        margin=dict(l=10, r=95, t=15, b=20),
                        height=320 if len(cols_to_plot) > 1 else 560,
                    )
                    st.plotly_chart(fig_bar, use_container_width=True, theme=None, config=PLOTLY_PNG_CONFIG_CHART)

            # -----------------------------------------------------------------
            # SANKEY ENTRELAZADO DE VARIACIÓN (2 AÑOS: ESTADO, CULTIVO, VARIEDAD O MUNICIPIO)
            # -----------------------------------------------------------------
            st.markdown("### ⚖️ Entrelazado de Variación entre 2 Años (Sankey Comparativo)")
            if len(anios_disp_todos) >= 2:
                anios_sel_ord = sorted(anios_sankey_sel) if len(anios_sankey_sel) == 2 else [anios_disp_todos[0], anios_disp_todos[-1]]
                cmp_c1, cmp_c2, cmp_c3, cmp_c4 = st.columns(4)
                with cmp_c1:
                    anio_cmp_1 = st.selectbox(
                        "📅 Año inicial",
                        anios_disp_todos,
                        index=anios_disp_todos.index(anios_sel_ord[0]),
                        key="sankey_cmp_a1",
                    )
                with cmp_c2:
                    anio_cmp_2 = st.selectbox(
                        "📅 Año final",
                        anios_disp_todos,
                        index=anios_disp_todos.index(anios_sel_ord[1]),
                        key="sankey_cmp_a2",
                    )
                with cmp_c3:
                    var_cmp_sel = st.selectbox(
                        "🔎 Variable a entrelazar",
                        ["Estado", "Cultivo", "Variedad", "Municipio"],
                        key="sankey_cmp_var",
                    )
                with cmp_c4:
                    top_n_cmp = st.slider("🏆 Top elementos", min_value=3, max_value=20, value=10, step=1, key="sankey_cmp_top")

                if anio_cmp_1 == anio_cmp_2:
                    st.info("Selecciona dos años distintos para visualizar el entrelazado de variación.")
                else:
                    col_dim_cmp = var_cmp_sel.lower()
                    for metrica_cmp in cols_to_plot:
                        unidad_cmp = unidades_metricas.get(metrica_cmp, "")
                        op_cmp = "mean" if metrica_cmp in METRICAS_PROMEDIO else "sum"

                        df_c = df[df["anio"].isin([anio_cmp_1, anio_cmp_2])].copy()
                        df_c = df_c[~df_c[col_dim_cmp].isin(["Nacional", "General"])]

                        if col_dim_cmp == "municipio":
                            df_c["entidad_cmp"] = df_c["municipio"].astype(str) + " (" + df_c["estado"].astype(str).str[:3] + ".)"
                        else:
                            df_c["entidad_cmp"] = df_c[col_dim_cmp].astype(str)

                        piv_c = (
                            df_c.groupby(["entidad_cmp", "anio"], as_index=False)[metrica_cmp]
                            .agg(op_cmp)
                            .pivot_table(index="entidad_cmp", columns="anio", values=metrica_cmp, aggfunc="first", fill_value=0.0)
                            .reset_index()
                        )
                        if anio_cmp_1 not in piv_c.columns:
                            piv_c[anio_cmp_1] = 0.0
                        if anio_cmp_2 not in piv_c.columns:
                            piv_c[anio_cmp_2] = 0.0

                        piv_c["total_ref"] = piv_c[anio_cmp_1] + piv_c[anio_cmp_2]
                        piv_c = piv_c[piv_c["total_ref"] > 0].sort_values("total_ref", ascending=False).head(top_n_cmp)

                        if piv_c.empty:
                            st.info(f"Sin datos comparables para {metrica_cmp} entre {anio_cmp_1} y {anio_cmp_2}.")
                            continue

                        nodos_cmp = [f"Año {anio_cmp_1}"]
                        colores_nodos_cmp = ["#3b82f6"]
                        sources_cmp, targets_cmp, values_cmp, colores_links_cmp = [], [], [], []

                        idx_anio_2 = len(piv_c) + 1
                        for i_row, (_, r_c) in enumerate(piv_c.iterrows(), start=1):
                            v1, v2 = float(r_c[anio_cmp_1]), float(r_c[anio_cmp_2])
                            if v1 > 0:
                                pct = ((v2 - v1) / v1) * 100.0
                                signo = "+" if pct >= 0 else ""
                                lbl_ent = f"{r_c['entidad_cmp']} ({signo}{pct:.1f}%)"
                                color_ent = "#22c55e" if pct >= 0 else "#ef4444"
                            else:
                                lbl_ent = f"{r_c['entidad_cmp']} (Nuevo)"
                                color_ent = "#22c55e"

                            nodos_cmp.append(lbl_ent)
                            colores_nodos_cmp.append(color_ent)

                            if v1 > 0:
                                sources_cmp.append(0)
                                targets_cmp.append(i_row)
                                values_cmp.append(v1)
                                colores_links_cmp.append(hex_to_rgba(color_ent, 0.38))
                            if v2 > 0:
                                sources_cmp.append(i_row)
                                targets_cmp.append(idx_anio_2)
                                values_cmp.append(v2)
                                colores_links_cmp.append(hex_to_rgba(color_ent, 0.55))

                        nodos_cmp.append(f"Año {anio_cmp_2}")
                        colores_nodos_cmp.append("#f59e0b")

                        fig_cmp = go.Figure(
                            data=[
                                go.Sankey(
                                    arrangement="snap",
                                    node=dict(
                                        pad=16,
                                        thickness=20,
                                        line=dict(color="#0b1325", width=1.0),
                                        label=nodos_cmp,
                                        color=colores_nodos_cmp,
                                        hovertemplate="%{label}<br>%{value:,.2f} " + unidad_cmp + "<extra></extra>",
                                    ),
                                    link=dict(
                                        source=sources_cmp,
                                        target=targets_cmp,
                                        value=values_cmp,
                                        color=colores_links_cmp,
                                        hovertemplate="%{source.label} → %{target.label}<br>%{value:,.2f} " + unidad_cmp + "<extra></extra>",
                                    ),
                                )
                            ]
                        )
                        fig_cmp.update_layout(
                            title=dict(
                                text=f"Variación {anio_cmp_1} vs {anio_cmp_2} por {var_cmp_sel} — {metrica_cmp} ({unidad_cmp})",
                                font=dict(color="#ffffff", size=16),
                            ),
                            font=dict(color="#ffffff", size=12),
                            paper_bgcolor="#0b1325",
                            plot_bgcolor="#0b1325",
                            margin=dict(l=15, r=15, t=48, b=15),
                            height=460,
                        )
                        st.plotly_chart(fig_cmp, use_container_width=True, theme=None, config=PLOTLY_PNG_CONFIG_CHART, key=f"sankey_cmp_{metrica_cmp}")
            else:
                st.info("Amplía el rango de años en la Sección 1 para comparar al menos 2 años.")

            # -----------------------------------------------------------------
            # FLUJO DE DISTRIBUCIÓN (SANKEY INTERACTIVO CON 2, 3 Y 4 VARIABLES Y SLIDERS DINÁMICOS)
            # -----------------------------------------------------------------
            st.markdown("### 🔀 Flujo de Distribución (Sankey)")

            if "sankey_focus_var" not in st.session_state:
                st.session_state["sankey_focus_var"] = None
            if "sankey_focus_est" not in st.session_state:
                st.session_state["sankey_focus_est"] = None

            sk_c1, sk_c2, sk_c3, sk_c4 = st.columns(4)
            with sk_c1:
                anios_disponibles_sk = sorted(df["anio"].dropna().unique().tolist(), reverse=True)
                opciones_anio_sk = [f"Último año ({int(ultimo_anio)})", "Todos los años del rango"] + [str(int(a)) for a in anios_disponibles_sk]
                anio_sankey_sel_flujo = st.selectbox("📅 Año para el Sankey", opciones_anio_sk, key="sankey_anio_sel_flujo")

            if anio_sankey_sel_flujo == "Todos los años del rango":
                df_sk_base = df.copy()
                sufijo_anio_sk = f"{anios[0]}-{anios[1]}"
            elif anio_sankey_sel_flujo.startswith("Último año"):
                df_sk_base = df[df["anio"] == ultimo_anio].copy()
                sufijo_anio_sk = str(int(ultimo_anio))
            else:
                anio_elegido_sk = int(anio_sankey_sel_flujo)
                df_sk_base = df[df["anio"] == anio_elegido_sk].copy()
                sufijo_anio_sk = str(anio_elegido_sk)

            with sk_c2:
                orden_sankey_flujo = st.selectbox(
                    "🔄 Orden del flujo",
                    list(FLUJOS_SANKEY_CONFIG.keys()),
                    key="sankey_orden_flujo_completo",
                )

            dims_flujo_activo = FLUJOS_SANKEY_CONFIG[orden_sankey_flujo]
            dim_slider_1, dim_slider_2 = dims_flujo_activo[-2], dims_flujo_activo[-1]

            with sk_c3:
                top_n_s1 = _render_slider_dim(df_sk_base, dim_slider_1, "sankey_flujo_s1")
            with sk_c4:
                top_n_s2 = _render_slider_dim(df_sk_base, dim_slider_2, "sankey_flujo_s2")

            vars_disp_sk = sorted([v for v in df_sk_base["variedad"].dropna().unique().tolist() if str(v).strip() != ""])
            ests_disp_sk = sorted([e for e in df_sk_base["estado"].dropna().unique().tolist() if e not in ("Nacional", "General")])

            if st.session_state["sankey_focus_var"] not in vars_disp_sk:
                st.session_state["sankey_focus_var"] = None
            if st.session_state["sankey_focus_est"] not in ests_disp_sk:
                st.session_state["sankey_focus_est"] = None

            fk_c1, fk_c2, fk_c3 = st.columns([2, 2, 1])
            with fk_c1:
                idx_var = (vars_disp_sk.index(st.session_state["sankey_focus_var"]) + 1) if st.session_state["sankey_focus_var"] in vars_disp_sk else 0
                sel_var_foco = st.selectbox(
                    "🔍 Enfocar Variedad",
                    ["Todas"] + vars_disp_sk,
                    index=idx_var,
                    key="sankey_sel_var_foco",
                )
                st.session_state["sankey_focus_var"] = None if sel_var_foco == "Todas" else sel_var_foco
            with fk_c2:
                idx_est = (ests_disp_sk.index(st.session_state["sankey_focus_est"]) + 1) if st.session_state["sankey_focus_est"] in ests_disp_sk else 0
                sel_est_foco = st.selectbox(
                    "🔍 Enfocar Estado",
                    ["Todos"] + ests_disp_sk,
                    index=idx_est,
                    key="sankey_sel_est_foco",
                )
                st.session_state["sankey_focus_est"] = None if sel_est_foco == "Todos" else sel_est_foco
            with fk_c3:
                st.write("")
                if st.button("🔄 Restablecer vista", key="btn_reset_sankey", use_container_width=True):
                    st.session_state["sankey_focus_var"] = None
                    st.session_state["sankey_focus_est"] = None
                    st.rerun()

            for metrica_activa in cols_to_plot:
                unidad = unidades_metricas.get(metrica_activa, "")
                op_sk = "mean" if metrica_activa in METRICAS_PROMEDIO else "sum"

                df_m = df_sk_base[df_sk_base[metrica_activa] > 0].copy()
                if "estado" in dims_flujo_activo:
                    df_m = df_m[~df_m["estado"].isin(["Nacional", "General"])]
                if "municipio" in dims_flujo_activo:
                    df_m = df_m[~df_m["municipio"].isin(["General", "Nacional"])]

                if st.session_state["sankey_focus_var"]:
                    df_m = df_m[df_m["variedad"] == st.session_state["sankey_focus_var"]].copy()
                if st.session_state["sankey_focus_est"]:
                    df_m = df_m[df_m["estado"] == st.session_state["sankey_focus_est"]].copy()

                if df_m.empty:
                    st.info(f"Sin datos positivos para construir el Sankey de {metrica_activa} ({sufijo_anio_sk}).")
                    continue

                for dim_lim, val_lim in ((dim_slider_1, top_n_s1), (dim_slider_2, top_n_s2)):
                    if dim_lim == "estado" and st.session_state["sankey_focus_est"]:
                        continue
                    if dim_lim == "variedad" and st.session_state["sankey_focus_var"]:
                        continue
                    df_m = _filtrar_top_dim(df_m, dim_lim, val_lim, metrica_activa, op_sk)

                if df_m.empty:
                    st.info(f"Sin datos suficientes tras aplicar el límite de {META_DIM_SANKEY[dim_slider_2]['plural']}.")
                    continue

                n_final_s2 = _contar_unicos_dim(df_m, dim_slider_2)
                etiqueta_alcance = f"Top {n_final_s2} {META_DIM_SANKEY[dim_slider_2]['plural']}"

                df_m["n_cult"] = "C|" + df_m["cultivo"].astype(str)
                df_m["n_var"] = "V|" + df_m["variedad"].astype(str)
                df_m["n_est"] = "E|" + df_m["estado"].astype(str)
                df_m["n_mun"] = "M|" + df_m["municipio"].astype(str) + " (" + df_m["estado"].astype(str).str[:3] + ".)"

                niveles = [META_DIM_SANKEY[d]["col_node"] for d in dims_flujo_activo]

                links_list = []
                for idx_niv in range(len(niveles) - 1):
                    col_src, col_tgt = niveles[idx_niv], niveles[idx_niv + 1]
                    l_df = (
                        df_m.groupby([col_src, col_tgt], as_index=False)[metrica_activa]
                        .agg(op_sk)
                        .rename(columns={col_src: "src", col_tgt: "tgt", metrica_activa: "val"})
                    )
                    links_list.append(l_df)

                links_df = pd.concat(links_list, ignore_index=True)
                links_df = links_df[links_df["val"] > 0]

                if links_df.empty:
                    st.info(f"Sin enlaces suficientes para el Sankey de {metrica_activa} ({sufijo_anio_sk}).")
                    continue

                nodos_unicos = list(dict.fromkeys(links_df["src"].tolist() + links_df["tgt"].tolist()))
                idx_map = {n: i for i, n in enumerate(nodos_unicos)}

                contadores_nivel = {"C": 0, "V": 0, "E": 0, "M": 0}
                node_labels, node_colors, node_color_map = [], [], {}

                for n in nodos_unicos:
                    prefijo, etiqueta = n.split("|", 1)
                    paleta = PALETAS_SANKEY.get(prefijo, ["#64748b"])
                    c_hex = paleta[contadores_nivel.get(prefijo, 0) % len(paleta)]
                    contadores_nivel[prefijo] = contadores_nivel.get(prefijo, 0) + 1
                    node_labels.append(etiqueta)
                    node_colors.append(c_hex)
                    node_color_map[n] = c_hex

                link_colors = [hex_to_rgba(node_color_map.get(s, "#94a3b8"), 0.42) for s in links_df["src"]]

                foco_desc = []
                if st.session_state["sankey_focus_var"]:
                    foco_desc.append(f"Variedad: {st.session_state['sankey_focus_var']}")
                if st.session_state["sankey_focus_est"]:
                    foco_desc.append(f"Estado: {st.session_state['sankey_focus_est']}")
                foco_txt = f" | {' · '.join(foco_desc)}" if foco_desc else ""

                # Posiciones iniciales ordenadas por nivel y etiquetas por fuera del gráfico
                col_a_prefijo = {"cultivo": "C", "variedad": "V", "estado": "E", "municipio": "M"}
                prefijos_orden = [col_a_prefijo[d] for d in dims_flujo_activo]
                n_cols_sk = len(prefijos_orden)

                tot_src = links_df.groupby("src")["val"].sum().to_dict()
                tot_tgt = links_df.groupby("tgt")["val"].sum().to_dict()
                val_nodo = {n: max(tot_src.get(n, 0.0), tot_tgt.get(n, 0.0)) for n in nodos_unicos}

                nodos_por_col = {p: [] for p in prefijos_orden}
                for n in nodos_unicos:
                    p_n = n.split("|", 1)[0]
                    if p_n in nodos_por_col:
                        nodos_por_col[p_n].append(n)
                for p_n in nodos_por_col:
                    nodos_por_col[p_n].sort(key=lambda x: val_nodo.get(x, 0.0), reverse=True)

                x_dom_0, x_dom_1 = 0.20, 0.80
                y_dom_0, y_dom_1 = 0.04, 0.90

                node_x_pos, node_y_pos = [], []
                node_labels_plot = []
                anotaciones_ext = []

                nombres_nivel = {"C": "Cultivo", "V": "Variedad", "E": "Estado", "M": "Municipio"}
                for col_i, pref_col in enumerate(prefijos_orden):
                    x_col_rel = 0.001 if col_i == 0 else (0.999 if col_i == n_cols_sk - 1 else col_i / (n_cols_sk - 1))
                    x_paper_col = x_dom_0 + x_col_rel * (x_dom_1 - x_dom_0)
                    anotaciones_ext.append(
                        dict(
                            x=x_paper_col,
                            y=0.96,
                            xref="paper",
                            yref="paper",
                            text=f"<b>{nombres_nivel.get(pref_col, '')}</b>",
                            showarrow=False,
                            xanchor="center",
                            font=dict(color="#d4af37", size=12),
                        )
                    )

                for n in nodos_unicos:
                    pref_n, etiq_n = n.split("|", 1)
                    col_i = prefijos_orden.index(pref_n)
                    lista_col = nodos_por_col[pref_n]
                    pos_i = lista_col.index(n)
                    n_en_col = len(lista_col)

                    x_rel = 0.001 if col_i == 0 else (0.999 if col_i == n_cols_sk - 1 else col_i / (n_cols_sk - 1))
                    y_rel = 0.5 if n_en_col == 1 else (0.04 + 0.92 * (pos_i / (n_en_col - 1)))

                    node_x_pos.append(x_rel)
                    node_y_pos.append(y_rel)

                    y_paper = y_dom_1 - y_rel * (y_dom_1 - y_dom_0)

                    if col_i == 0:
                        node_labels_plot.append("")
                        anotaciones_ext.append(
                            dict(
                                x=x_dom_0 - 0.015,
                                y=y_paper,
                                xref="paper",
                                yref="paper",
                                text=etiq_n,
                                showarrow=False,
                                xanchor="right",
                                yanchor="middle",
                                font=dict(color="#ffffff", size=11),
                            )
                        )
                    elif col_i == n_cols_sk - 1:
                        node_labels_plot.append("")
                        anotaciones_ext.append(
                            dict(
                                x=x_dom_1 + 0.015,
                                y=y_paper,
                                xref="paper",
                                yref="paper",
                                text=etiq_n,
                                showarrow=False,
                                xanchor="left",
                                yanchor="middle",
                                font=dict(color="#ffffff", size=11),
                            )
                        )
                    else:
                        node_labels_plot.append(etiq_n)

                fig_sankey = go.Figure(
                    data=[
                        go.Sankey(
                            arrangement="freeform",
                            domain=dict(x=[x_dom_0, x_dom_1], y=[y_dom_0, y_dom_1]),
                            node=dict(
                                pad=18,
                                thickness=20,
                                line=dict(color="#0b1325", width=1.0),
                                label=node_labels_plot,
                                x=node_x_pos,
                                y=node_y_pos,
                                color=node_colors,
                                customdata=node_labels,
                                hovertemplate="%{customdata}<br>Total: %{value:,.2f} " + unidad + "<extra></extra>",
                            ),
                            link=dict(
                                source=[idx_map[s] for s in links_df["src"]],
                                target=[idx_map[t] for t in links_df["tgt"]],
                                value=links_df["val"].tolist(),
                                color=link_colors,
                                hovertemplate="%{source.customdata} → %{target.customdata}<br>%{value:,.2f} " + unidad + "<extra></extra>",
                            ),
                        )
                    ]
                )

                fig_sankey.update_layout(
                    title=dict(
                        text=f"Sankey de {metrica_activa} ({unidad}) — {sufijo_anio_sk} ({etiqueta_alcance}{foco_txt})",
                        font=dict(color="#ffffff", size=16),
                    ),
                    font=dict(color="#ffffff", size=12),
                    paper_bgcolor="#0b1325",
                    plot_bgcolor="#0b1325",
                    annotations=anotaciones_ext,
                    uirevision=f"sankey_{metrica_activa}_{orden_sankey_flujo}_{sufijo_anio_sk}",
                    margin=dict(l=20, r=20, t=55, b=20),
                    height=540,
                )

                st.plotly_chart(
                    fig_sankey,
                    use_container_width=True,
                    theme=None,
                    config=PLOTLY_PNG_CONFIG_CHART,
                    key=f"sankey_chart_flujo_{metrica_activa}",
                )

            # -----------------------------------------------------------------
            # RESUMEN DETALLADO POR VARIABLE Y VARIACIÓN ANUAL
            # -----------------------------------------------------------------
            st.markdown("### 📋 Resumen Detallado por Variable y Variación Anual")
            df_resumen = df.groupby("anio", as_index=False).agg(agg_funcs).sort_values("anio")

            cols_metric_cards = st.columns(len(cols_to_plot))
            for idx, m_label in enumerate(cols_to_plot):
                with cols_metric_cards[idx]:
                    with st.container(border=True):
                        st.markdown(f"#### 📊 {m_label.upper()}")
                        st.markdown("---")

                        val_anterior = None
                        for _, row in df_resumen.iterrows():
                            val_actual = row[m_label]
                            anio_actual = int(row["anio"])

                            if val_anterior is not None and val_anterior != 0:
                                var_pct = ((val_actual - val_anterior) / abs(val_anterior)) * 100
                                if var_pct > 0:
                                    badge = f"<span style='color: #4ade80; font-weight: 600; margin-left: 6px;'>▲ +{var_pct:.1f}%</span>"
                                elif var_pct < 0:
                                    badge = f"<span style='color: #f87171; font-weight: 600; margin-left: 6px;'>▼ {var_pct:.1f}%</span>"
                                else:
                                    badge = "<span style='color: #94a3b8; font-weight: 600; margin-left: 6px;'>0.0%</span>"
                            else:
                                badge = "<span style='color: #94a3b8; font-weight: 600; margin-left: 6px;'>Base</span>"

                            val_anterior = val_actual

                            fila_html = f"""
                            <div style='display: flex; justify-content: space-between; align-items: center; margin-bottom: 8px; font-size: 14px;'>
                                <span style='color: #8b9bb4; font-weight: bold;'>Año {anio_actual}:</span>
                                <div style='text-align: right;'>
                                    <span style='color: #ffffff; font-weight: bold;'>{val_actual:,.2f}</span>{badge}
                                </div>
                            </div>
                            """
                            st.markdown(fila_html, unsafe_allow_html=True)

        else:
            st.info("No se encontraron registros en la Base de Datos para esta combinación exacta de filtros.")
    except Exception as e:
        st.warning(f"Error consultando la base de datos: {e}")

st.markdown("---")

# -----------------------------------------------------------------------------
# 5. SECCIÓN 2: MAPAS Y GENERACIÓN DE INTELIGENCIA
# -----------------------------------------------------------------------------
st.markdown("<h4 style='color: #d4af37 !important;'>2. Mapa y Reporte</h4>", unsafe_allow_html=True)
st.caption("Genera mapas y análisis.")

c9, c10, c11, c12 = st.columns(4)
with c9:
    nivel = st.selectbox("🌐 NIVEL DE MAPEO", ["Municipal", "Estatal"], index=0)
with c10:
    st.write("")
    generar_mapa = st.checkbox("🗺️ GENERAR MAPA", value=True)
with c11:
    anios_mapa = st.multiselect("📅 AÑOS MAPA", [str(y) for y in range(2003, 2026)], default=["2024"], disabled=not generar_mapa)
with c12:
    tipo_etiqueta = st.selectbox("🏷️ TOP 10 DESTACADOS", ["Mostrar Puntos y Tabla", "Ocultar"], disabled=not generar_mapa)

API_URL = "https://siacon-api-2m6lhlkauq-uc.a.run.app/consulta"
BASE_FILE_URL = "https://siacon-api-2m6lhlkauq-uc.a.run.app/archivos/"

st.write("")

col_btn1, col_btn2 = st.columns(2)
with col_btn1:
    btn_mapa_rapido = st.button("🗺️ Generar Solo Mapa (Rápido)", type="secondary", use_container_width=True)
with col_btn2:
    btn_ia_completo = st.button("🚀 Análisis (Excel)", type="primary", use_container_width=True)

# ----------------- MAPA INTERACTIVO (MOTOR NATIVO SIN MAPBOX) -----------------
if btn_mapa_rapido:
    if not generar_mapa or not anios_mapa:
        st.error("⚠️ Activa 'Generar Mapa' y selecciona al menos un año.")
    elif not datos_disponibles:
        st.error("⚠️ No hay datos disponibles para dibujar el mapa. Verifica tus filtros en la Sección 1.")
    elif geo_estados_data is None or geo_municipios_data is None:
        st.error("⚠️ No se encontraron los archivos GeoJSON en el repositorio.")
    else:
        with st.spinner("🗺️ Renderizando mapas..."):
            st.markdown("---")

            for anio_mapa_str in sorted(anios_mapa):
                anio_mapa = int(anio_mapa_str)
                df_mapa_anio = df[df['anio'] == anio_mapa]

                if df_mapa_anio.empty:
                    st.warning(f"No hay datos registrados para el año {anio_mapa} con estos filtros.")
                    continue

                for metrica_activa in metricas_seleccionadas:
                    with st.container():
                        unidad = unidades_metricas.get(metrica_activa, "")
                        titulo_mapa = f"🗺️ Distribución de {metrica_activa} ({unidad}) - {anio_mapa}"

                        st.markdown(f"<h3 style='text-align: center; color: #e2e8f0; margin-bottom: 20px;'>{titulo_mapa}</h3>", unsafe_allow_html=True)

                        geojson_usar = geo_estados_data if nivel == "Estatal" else geo_municipios_data
                        columna_df = "estado" if nivel == "Estatal" else "municipio"

                        group_cols = [columna_df, "estado"] if nivel == "Municipal" else [columna_df]
                        op_map = "mean" if metrica_activa in METRICAS_PROMEDIO else "sum"

                        df_agrupado = df_mapa_anio.groupby(group_cols)[metrica_activa].agg(op_map).reset_index()
                        df_agrupado = df_agrupado[~df_agrupado[columna_df].isin(["Nacional", "General"])]

                        def limpiar_estado(nombre_estado):
                            if not isinstance(nombre_estado, str):
                                return ""
                            n = nombre_estado.lower()
                            n = ''.join(c for c in unicodedata.normalize('NFD', n) if unicodedata.category(c) != 'Mn')
                            n = n.replace("veracruz de ignacio de la llave", "veracruz")
                            n = n.replace("coahuila de zaragoza", "coahuila")
                            n = n.replace("michoacan de ocampo", "michoacan")
                            n = n.replace("estado de mexico", "mexico")
                            return n.strip()

                        if nivel == "Municipal" and "estado" in df_agrupado.columns:
                            df_agrupado["estado_limpio"] = df_agrupado["estado"].apply(limpiar_estado)

                        mapa_estados = {}
                        if nivel == "Municipal" and geo_estados_data:
                            for f_est in geo_estados_data['features']:
                                cve = f_est['properties'].get('CVEGEO') or f_est['properties'].get('CVE_ENT')
                                nom = f_est['properties'].get('NOMGEO') or f_est['properties'].get('NOM_ENT')
                                if cve and nom:
                                    mapa_estados[cve] = nom

                        geo_records = []
                        for f in geojson_usar['features']:
                            record = {"id": f['id'], columna_df: f['properties'].get('NOMGEO', '')}

                            if nivel == "Municipal":
                                cve_ent = f['properties'].get('CVE_ENT') or (f['properties'].get('CVEGEO', '')[:2] if len(f['properties'].get('CVEGEO', '')) >= 2 else None)
                                estado_geo = mapa_estados.get(cve_ent, "")
                                record['estado_geo'] = estado_geo
                                record['estado_limpio'] = limpiar_estado(estado_geo)

                            geo_records.append(record)

                        df_all = pd.DataFrame(geo_records)

                        if nivel == "Municipal" and "estado_limpio" in df_all.columns and "estado_limpio" in df_agrupado.columns:
                            df_plot_map = pd.merge(df_all, df_agrupado, on=[columna_df, "estado_limpio"], how='left').fillna({metrica_activa: 0})
                        else:
                            df_plot_map = pd.merge(df_all, df_agrupado, on=columna_df, how='left').fillna({metrica_activa: 0})

                        valores_positivos = pd.to_numeric(df_plot_map[metrica_activa], errors="coerce").fillna(0)
                        valores_positivos = valores_positivos[valores_positivos > 0]
                        limite_color = float(valores_positivos.quantile(0.98)) if not valores_positivos.empty else 1.0
                        limite_color = max(limite_color, 1e-9)

                        try:
                            fig_mapa = px.choropleth(
                                df_plot_map,
                                geojson=geojson_usar,
                                locations='id',
                                color=metrica_activa,
                                color_continuous_scale=[
                                    [0.00, "#f1f5f9"],
                                    [0.10, "#d9f0a3"],
                                    [0.25, "#addd8e"],
                                    [0.45, "#78c679"],
                                    [0.65, "#41ab5d"],
                                    [0.82, "#238443"],
                                    [1.00, "#005a32"],
                                ],
                                range_color=(0, limite_color),
                                hover_name=columna_df,
                                hover_data={metrica_activa: ':,.2f', 'id': False, 'estado': False}
                            )

                            if nivel == "Municipal":
                                fig_mapa.update_traces(marker_line_width=0.1, marker_line_color='rgba(255, 255, 255, 0.2)')

                                estados_nombres = [f['properties'].get('NOMGEO', '') for f in geo_estados_data['features']]
                                fig_mapa.add_trace(
                                    go.Choropleth(
                                        geojson=geo_estados_data,
                                        locations=estados_nombres,
                                        featureidkey="properties.NOMGEO",
                                        z=[0] * len(estados_nombres),
                                        colorscale=[[0, 'rgba(0,0,0,0)'], [1, 'rgba(0,0,0,0)']],
                                        marker_line_width=1.0,
                                        marker_line_color='rgba(30, 41, 59, 0.4)',
                                        showscale=False,
                                        hoverinfo='skip'
                                    )
                                )
                            else:
                                fig_mapa.update_traces(marker_line_width=0.8, marker_line_color='rgba(255, 255, 255, 0.5)')

                            df_top = pd.DataFrame()
                            if tipo_etiqueta != "Ocultar":
                                df_top = df_plot_map[df_plot_map[metrica_activa] > 0].sort_values(metrica_activa, ascending=False).drop_duplicates(subset=[columna_df]).head(10)
                                lats, lons, texts = [], [], []

                                for _, row in df_top.iterrows():
                                    val_num = row[metrica_activa]
                                    nombre_display = f"{row[columna_df]}, {row['estado']}" if nivel == "Municipal" and pd.notna(row.get('estado')) else str(row[columna_df])
                                    txt = f"{nombre_display}: {val_num:,.2f} {unidad}"

                                    for f in geojson_usar['features']:
                                        if f['id'] == row['id']:
                                            geom = f['geometry']
                                            if geom:
                                                all_lons, all_lats = [], []

                                                def extract_points(coords_list):
                                                    if not coords_list:
                                                        return
                                                    if isinstance(coords_list[0], (int, float)):
                                                        all_lons.append(coords_list[0])
                                                        all_lats.append(coords_list[1])
                                                    else:
                                                        for item in coords_list:
                                                            extract_points(item)

                                                extract_points(geom.get('coordinates', []))
                                                if all_lons and all_lats:
                                                    lons.append((min(all_lons) + max(all_lons)) / 2)
                                                    lats.append((min(all_lats) + max(all_lats)) / 2)
                                                    texts.append(txt)
                                            break

                                if lats and lons:
                                    fig_mapa.add_scattergeo(
                                        lon=lons, lat=lats,
                                        hovertext=texts,
                                        mode="markers",
                                        marker=dict(size=5, color="#ef4444", line=dict(width=1, color="#ffffff")),
                                        name="Top 10"
                                    )

                            fig_mapa.update_geos(
                                visible=False,
                                projection_type="mercator",
                                lonaxis_range=[-118.5, -86.0],
                                lataxis_range=[14.0, 33.2],
                                bgcolor='rgba(0,0,0,0)',
                            )

                            fig_mapa.update_layout(
                                height=520,
                                margin={"r": 10, "t": 10, "l": 10, "b": 10},
                                paper_bgcolor="#0b1325",
                                plot_bgcolor="#0b1325",
                                font=dict(color="#ffffff"),
                                geo=dict(
                                    bgcolor='rgba(0,0,0,0)',
                                    domain=dict(x=[0.0, 1.0], y=[0.0, 1.0]),
                                ),
                                coloraxis_colorbar=dict(
                                    title=dict(text=unidad, font=dict(color="#ffffff")),
                                    tickfont=dict(color="#ffffff"),
                                    len=0.75,
                                    thickness=14,
                                ),
                            )

                            plotly_map_config = {
                                "displaylogo": False,
                                "toImageButtonOptions": {
                                    "format": "png",
                                    "filename": f"mapa_{metrica_activa.lower().replace(' ', '_')}_{anio_mapa}",
                                    "height": 900,
                                    "width": 1600,
                                    "scale": 3,
                                },
                            }

                            map_col, table_col = st.columns([4.8, 1.4])

                            with map_col:
                                st.plotly_chart(
                                    fig_mapa,
                                    use_container_width=True,
                                    theme=None,
                                    config=plotly_map_config,
                                )

                                buffer = io.StringIO()
                                fig_mapa.write_html(buffer, include_plotlyjs='cdn', config=plotly_map_config)
                                html_bytes = buffer.getvalue().encode('utf-8')

                                st.download_button(
                                    label=f"⬇️ Descargar Mapa Interactivo de {metrica_activa} ({anio_mapa})",
                                    data=html_bytes,
                                    file_name=f"mapa_{metrica_activa.lower().replace(' ', '_')}_{anio_mapa}.html",
                                    mime="text/html",
                                    key=f"descarga_mapa_{metrica_activa}_{anio_mapa}",
                                    use_container_width=True
                                )

                            with table_col:
                                if tipo_etiqueta != "Ocultar" and not df_top.empty:
                                    st.markdown(f"#### 🏆 Top 10 {columna_df.capitalize()}")

                                    df_top_table = df_top.copy()
                                    if nivel == "Municipal" and "estado" in df_top_table.columns:
                                        df_top_table[columna_df] = df_top_table.apply(
                                            lambda r: f"{r[columna_df]}, {r['estado']}" if pd.notna(r.get("estado")) else r[columna_df],
                                            axis=1
                                        )

                                    df_top_table = df_top_table[[columna_df, metrica_activa]]
                                    df_top_table = df_top_table.sort_values(
                                        metrica_activa, ascending=False
                                    ).reset_index(drop=True)
                                    df_top_table.insert(0, "Lugar", [f"#{i}" for i in range(1, len(df_top_table) + 1)])

                                    col_metrica_name = f"{metrica_activa}\n({unidad})"
                                    df_top_table.rename(
                                        columns={
                                            columna_df: columna_df.capitalize(),
                                            metrica_activa: col_metrica_name
                                        }, inplace=True
                                    )

                                    max_top = float(df_top_table[col_metrica_name].max()) if not df_top_table.empty else 0.0
                                    max_top = max(max_top, 1e-9)

                                    st.dataframe(
                                        df_top_table.style
                                        .format({col_metrica_name: "{:,.2f}"})
                                        .bar(subset=[col_metrica_name], color="#238443", vmin=0, vmax=max_top)
                                        .set_properties(
                                            subset=["Lugar"],
                                            **{"color": "#f2c14e", "font-weight": "bold", "text-align": "center", "font-size": "9px", "padding": "3px"}
                                        )
                                        .set_properties(
                                            subset=[col_metrica_name],
                                            **{"color": "#0b1325", "font-weight": "bold", "font-size": "9px", "padding": "3px"}
                                        )
                                        .set_properties(
                                            subset=[columna_df.capitalize()],
                                            **{"color": "#0b1325", "font-size": "9px", "padding": "3px"}
                                        )
                                        .set_table_styles([
                                            {'selector': 'th', 'props': [('font-size', '9px'), ('white-space', 'normal'), ('word-wrap', 'break-word'), ('max-width', '75px'), ('text-align', 'center'), ('color', '#0b1325')]},
                                            {'selector': 'td', 'props': [('font-size', '9px')]}
                                        ]),
                                        hide_index=True,
                                        use_container_width=True,
                                        height=min(420, 36 * (len(df_top_table) + 1))
                                    )
                                else:
                                    st.write("")

                        except Exception as e:
                            st.error(f"Error renderizando el mapa geoespacial: {e}")

                        st.markdown("<br><hr>", unsafe_allow_html=True)

# ----------------- ANÁLISIS PROFUNDO (CLOUD RUN) CON VALIDACIÓN DE EXCEL -----------------
if "ia_reporte_cache" not in st.session_state:
    st.session_state["ia_reporte_cache"] = None

if btn_ia_completo:
    if not metricas_seleccionadas:
        st.error("⚠️ Define al menos una 'Métrica' en la Sección 1.")
    else:
        rango_txt = f"del año {anios[0]} al {anios[1]}"
        cobertura = estado_input if estado_input != "Todos" else "Nacional"
        metricas_agente = ", ".join(metricas_seleccionadas)

        if cultivos_seleccionados:
            partes_cv = []
            for cult in cultivos_seleccionados:
                v_list = variedades_por_cultivo.get(cult, [])
                if v_list:
                    partes_cv.append(f"{cult} (variedades: {', '.join(v_list)})")
                else:
                    partes_cv.append(f"{cult} (todas las variedades)")
            cultivo_txt = "; ".join(partes_cv)
            prompt_agente = f"Genera un reporte de {metricas_agente.lower()} para los cultivos y variedades: {cultivo_txt}"
        else:
            prompt_agente = f"Genera un reporte de {metricas_agente.lower()} para todos los cultivos"
            if variedades_globales:
                prompt_agente += f" con variedades {', '.join(variedades_globales)}"

        if grupo_cultivos_sel != "Todos":
            prompt_agente += f" (clasificación de cultivos: {grupo_cultivos_sel})"

        prompt_agente += f" en cobertura {cobertura}."
        if municipio_input:
            prompt_agente += f" Filtra estrictamente por el municipio {municipio_input}."
        if ciclos:
            prompt_agente += f" Ciclos: {', '.join(ciclos)}."
        if modalidades:
            prompt_agente += f" Modalidad: {', '.join(modalidades)}."

        prompt_agente += f" {rango_txt}. Nivel requerido para el reporte: {nivel.lower()}."
        prompt_agente += " Exporta a excel y devuelve el Análisis Agroclimático textual."

        with st.spinner("🧠 El Agente SIACON está analizando el clima, sequía y generando el reporte..."):
            try:
                respuesta = requests.post(API_URL, json={"pregunta": prompt_agente}, timeout=900)
                respuesta.raise_for_status()
                datos = respuesta.json()

                if datos.get("ok"):
                    archivos = datos.get("archivos", [])
                    texto_respuesta = datos.get("respuesta", "")
                    excel_descargas = []
                    errores_descarga = []

                    for doc in archivos:
                        if str(doc).lower().endswith(".xlsx"):
                            nombre_doc = str(doc).split("/")[-1]
                            ruta_rel = str(doc).lstrip("/")
                            url_doc = f"{BASE_FILE_URL}{quote(ruta_rel, safe='/')}"
                            try:
                                r_doc = requests.get(url_doc, timeout=120)
                                contenido = r_doc.content
                                # Verificar firma ZIP/XLSX válida (PK\x03\x04) para evitar archivos dañados
                                if r_doc.status_code == 200 and contenido[:4] == b"PK\x03\x04":
                                    excel_descargas.append({"nombre": nombre_doc, "bytes": contenido})
                                else:
                                    errores_descarga.append(
                                        f"No se pudo validar {nombre_doc} (HTTP {r_doc.status_code}). Verifica que el archivo exista en {url_doc}."
                                    )
                            except Exception as e_dl:
                                errores_descarga.append(f"Error descargando {nombre_doc}: {e_dl}")

                    st.session_state["ia_reporte_cache"] = {
                        "excels": excel_descargas,
                        "errores": errores_descarga,
                        "texto": texto_respuesta,
                    }
                else:
                    st.error(f"❌ Error del agente: {datos.get('error', 'Desconocido')}")
            except requests.exceptions.ReadTimeout:
                st.error("❌ El servidor tardó demasiado en responder (Timeout). Intenta reducir el rango de años.")
            except Exception as e:
                st.error(f"❌ Error de conexión al contenedor: {e}")

# Mostrar resultados persistentes en session_state para que el botón de descarga no desaparezca al hacer clic
if st.session_state.get("ia_reporte_cache"):
    cache_ia = st.session_state["ia_reporte_cache"]
    res_col1, res_col2 = st.columns([1, 1.2])

    with res_col1:
        st.markdown("### 📥 Descargar Matrices de Excel")
        if cache_ia["excels"]:
            for idx_x, item_x in enumerate(cache_ia["excels"]):
                st.download_button(
                    label=f"⬇️ {item_x['nombre']}",
                    data=item_x["bytes"],
                    file_name=item_x["nombre"],
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    use_container_width=True,
                    key=f"dl_excel_ia_{idx_x}_{item_x['nombre']}",
                )
        for err_dl in cache_ia["errores"]:
            st.warning(f"⚠️ {err_dl}")

    with res_col2:
        st.markdown("### 🧠 Reporte Agroclimático Ejecutivo")
        texto_respuesta = cache_ia["texto"]
        if "ANÁLISIS AGROCLIMÁTICO Y ESTRATÉGICO" in texto_respuesta:
            analisis_limpio = texto_respuesta.split("ANÁLISIS AGROCLIMÁTICO Y ESTRATÉGICO")[-1].strip("=\n ")
            st.markdown(f'<div class="analisis-box">{analisis_limpio}</div>', unsafe_allow_html=True)
        else:
            st.info(texto_respuesta)

# =============================================================================
# 6. SECCIÓN 3: PRECIOS SNIIM, PRONÓSTICO, ALERTAS PREVENTIVAS Y ANÁLISIS MULTI-FECHA
# =============================================================================
st.markdown("---")
st.markdown("<h4 style='color: #d4af37 !important;'>3. Precios SNIIM: Pronóstico, Alertas Preventivas y Análisis Multi-Fecha</h4>", unsafe_allow_html=True)

@st.cache_data(ttl=3600, show_spinner=False)
def cargar_datos_sniim():
    try:
        df_s = conn.query("""
            SELECT fecha, producto, calidad, unidad, entidad, central_abasto, precio_promedio
            FROM sniim_precios
            ORDER BY fecha
        """)
        if not df_s.empty:
            df_s["fecha"] = pd.to_datetime(df_s["fecha"], errors="coerce")
            df_s["precio_promedio"] = pd.to_numeric(df_s["precio_promedio"], errors="coerce")
            return df_s.dropna(subset=["fecha", "precio_promedio"])
    except Exception:
        pass

    try:
        df_local = pd.read_csv("sniim_estandarizado.csv")
        df_local["fecha"] = pd.to_datetime(df_local["fecha"], errors="coerce")
        df_local["precio_promedio"] = pd.to_numeric(df_local["precio_promedio"], errors="coerce")
        return df_local.dropna(subset=["fecha", "precio_promedio"])
    except Exception:
        return pd.DataFrame()

def _df_a_excel_bytes(df_export: pd.DataFrame, nombre_hoja: str = "Datos_SNIIM"):
    try:
        buf = io.BytesIO()
        with pd.ExcelWriter(buf, engine="openpyxl") as writer:
            df_export.to_excel(writer, index=False, sheet_name=nombre_hoja[:31])
        return buf.getvalue()
    except ImportError:
        return None

df_sniim = cargar_datos_sniim()

if df_sniim.empty:
    st.info("ℹ️ Aún no hay datos en la tabla `sniim_precios` de Supabase ni en `sniim_estandarizado.csv`. Ejecuta `estandarizar_sniim.py` y sube el archivo a Supabase.")
else:
    # Indicador automático de frescura de datos SNIIM
    ultima_fecha_sniim = df_sniim["fecha"].max().date()
    dias_sin_act = (pd.Timestamp.today().date() - ultima_fecha_sniim).days
    if dias_sin_act <= 4:
        st.caption(
            f"🟢 Base SNIIM al día — Última fecha: **{ultima_fecha_sniim}** "
            f"(hace {dias_sin_act} día(s)) | **{len(df_sniim):,}** registros | **{df_sniim['producto'].nunique()}** cultivos."
        )
    else:
        st.warning(
            f"⚠️ Base SNIIM desactualizada — Última fecha registrada: **{ultima_fecha_sniim}** "
            f"(hace {dias_sin_act} días). Revisa la ejecución de `actualizar_sniim.py`."
        )

    # Filtros globales de la Sección 3 (limpios y en una sola fila)
    p_c1, p_c2, p_c3, p_c4 = st.columns([1.4, 1.2, 1.0, 1.0])
    with p_c1:
        prods_sniim = sorted(df_sniim["producto"].dropna().unique().tolist())
        prod_sel_sniim = st.multiselect(
            "🥕 Cultivo(s) SNIIM",
            options=prods_sniim,
            default=[prods_sniim[0]] if prods_sniim else [],
            key="sniim_prod_sel",
        )
    with p_c2:
        ents_sniim = ["Todas"] + sorted(df_sniim["entidad"].dropna().unique().tolist())
        ent_sel_sniim = st.selectbox("📍 Entidad (Filtro general)", ents_sniim, key="sniim_ent_sel")
    with p_c3:
        umbral_caida_pct = st.number_input(
            "🔻 Alerta caída (% vs media)",
            min_value=5.0,
            max_value=60.0,
            value=15.0,
            step=1.0,
            key="sniim_umbral_caida",
        )
    with p_c4:
        umbral_alza_pct = st.number_input(
            "🔺 Alerta alza (% vs media)",
            min_value=5.0,
            max_value=100.0,
            value=25.0,
            step=1.0,
            key="sniim_umbral_alza",
        )

    df_sn = df_sniim.copy()
    if prod_sel_sniim:
        df_sn = df_sn[df_sn["producto"].isin(prod_sel_sniim)]
    if ent_sel_sniim != "Todas":
        df_sn = df_sn[df_sn["entidad"] == ent_sel_sniim]

    if df_sn.empty:
        st.warning("Sin registros SNIIM para los filtros seleccionados.")
    else:
        tab_pron, tab_multi, tab_desc = st.tabs([
            "📈 Tendencia, Pronóstico y Alertas",
            "🔀 Análisis Multi-Fecha (Sankey / Gráficas / Cuadro)",
            "📥 Descarga de Datos",
        ])

        # =====================================================================
        # PESTAÑA 1: LÍNEA MEDIA, PRONÓSTICO FUTURO Y ALERTA PREVENTIVA
        # =====================================================================
        with tab_pron:
            pr_c1, pr_c2 = st.columns([1, 1])
            with pr_c1:
                dias_pronostico = st.slider(
                    "🔮 Horizonte de pronóstico (días futuros)",
                    min_value=3,
                    max_value=30,
                    value=10,
                    step=1,
                    key="sniim_dias_pronostico",
                )
            with pr_c2:
                ventana_tend = st.slider(
                    "📐 Ventana base de tendencia (últimas observaciones)",
                    min_value=7,
                    max_value=45,
                    value=14,
                    step=1,
                    key="sniim_ventana_tend",
                )

            serie_diaria = (
                df_sn.groupby("fecha", as_index=False)["precio_promedio"]
                .mean()
                .sort_values("fecha")
                .reset_index(drop=True)
            )
            serie_diaria["media_movil_8"] = serie_diaria["precio_promedio"].rolling(window=8, min_periods=1).mean()
            media_hist = float(serie_diaria["precio_promedio"].mean())
            piso_critico = media_hist * (1.0 - umbral_caida_pct / 100.0)
            techo_critico = media_hist * (1.0 + umbral_alza_pct / 100.0)

            ventana_t = serie_diaria.tail(min(ventana_tend, len(serie_diaria))).copy()
            x_t = np.arange(len(ventana_t), dtype=float)
            y_t = ventana_t["precio_promedio"].astype(float).values

            if len(x_t) >= 2:
                pendiente, intercepto = np.polyfit(x_t, y_t, 1)
                y_fit = pendiente * x_t + intercepto
                residuos_std = float(np.std(y_t - y_fit))
                precio_actual = float(y_t[-1])

                ultima_fecha = serie_diaria["fecha"].max()
                fechas_fut = pd.date_range(start=ultima_fecha + pd.Timedelta(days=1), periods=dias_pronostico, freq="D")
                x_fut = np.arange(len(x_t), len(x_t) + dias_pronostico, dtype=float)
                y_fut = np.maximum(0.0, pendiente * x_fut + intercepto)
                banda_sup = y_fut + 1.28 * residuos_std
                banda_inf = np.maximum(0.0, y_fut - 1.28 * residuos_std)
                precio_pron_final = float(y_fut[-1])
            else:
                pendiente, precio_actual, precio_pron_final = 0.0, float(y_t[-1]), float(y_t[-1])
                y_fit = y_t
                fechas_fut = pd.DatetimeIndex([])
                y_fut, banda_sup, banda_inf = np.array([]), np.array([]), np.array([])

            # Tarjetas KPI rápidas
            k1, k2, k3, k4 = st.columns(4)
            k1.metric("Precio actual", f"${precio_actual:,.2f}")
            k2.metric("Media histórica", f"${media_hist:,.2f}", f"{((precio_actual - media_hist) / media_hist * 100):+.1f}%" if media_hist else None)
            k3.metric(f"Pronóstico (+{dias_pronostico} días)", f"${precio_pron_final:,.2f}", f"{(precio_pron_final - precio_actual):+.2f}")
            k4.metric("Tendencia diaria", f"{pendiente:+.2f} $/día")

            # Semáforo de Alerta Preventiva
            if precio_actual <= piso_critico:
                st.markdown(
                    f"""
                    <div class="alerta-critica-box">
                        🟠 <strong>ALERTA CRÍTICA (PRECIO BAJO):</strong> El precio actual
                        (<strong>${precio_actual:,.2f}</strong>) perforó el piso crítico
                        (<strong>${piso_critico:,.2f}</strong>, -{umbral_caida_pct:.0f}% vs media).
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
            elif precio_actual >= techo_critico:
                st.markdown(
                    f"""
                    <div class="alerta-critica-box">
                        🟠 <strong>ALERTA CRÍTICA (PRECIO ALTO):</strong> El precio actual
                        (<strong>${precio_actual:,.2f}</strong>) superó el techo crítico
                        (<strong>${techo_critico:,.2f}</strong>, +{umbral_alza_pct:.0f}% vs media).
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
            elif pendiente < 0 and precio_pron_final <= piso_critico:
                dias_est = max(1, int(round((piso_critico - precio_actual) / pendiente)))
                st.warning(
                    f"🟡 **ALERTA PREVENTIVA (CAÍDA PROYECTADA):** Precio actual **${precio_actual:,.2f}** "
                    f"(**{pendiente:+.2f}/día**). De mantenerse, alcanzará el piso crítico "
                    f"(**${piso_critico:,.2f}**) en ~**{dias_est} día(s)**."
                )
            elif pendiente > 0 and precio_pron_final >= techo_critico:
                dias_est = max(1, int(round((techo_critico - precio_actual) / pendiente)))
                st.warning(
                    f"🟡 **ALERTA PREVENTIVA (ALZA PROYECTADA):** Precio actual **${precio_actual:,.2f}** "
                    f"(**{pendiente:+.2f}/día**). De mantenerse, alcanzará el techo crítico "
                    f"(**${techo_critico:,.2f}**) en ~**{dias_est} día(s)**."
                )
            else:
                st.success(
                    f"🟢 **COMERCIALIZACIÓN ESTABLE:** El pronóstico a {dias_pronostico} días (**${precio_pron_final:,.2f}**) "
                    f"se mantiene dentro del rango normal (${piso_critico:,.2f} – ${techo_critico:,.2f})."
                )

            fig_precio = go.Figure()
            fig_precio.add_trace(
                go.Scatter(
                    x=serie_diaria["fecha"],
                    y=serie_diaria["precio_promedio"],
                    name="Precio promedio histórico",
                    mode="lines",
                    line=dict(color="#38bdf8", width=2),
                )
            )
            fig_precio.add_trace(
                go.Scatter(
                    x=serie_diaria["fecha"],
                    y=serie_diaria["media_movil_8"],
                    name="Promedio móvil (8 obs.)",
                    mode="lines",
                    line=dict(color="#d4af37", width=2.5),
                )
            )
            if len(fechas_fut) > 0:
                fig_precio.add_trace(
                    go.Scatter(
                        x=list(fechas_fut) + list(fechas_fut[::-1]),
                        y=list(banda_sup) + list(banda_inf[::-1]),
                        fill="toself",
                        fillcolor="rgba(249, 115, 22, 0.18)",
                        line=dict(color="rgba(255,255,255,0)"),
                        name="Rango estimado (80%)",
                        hoverinfo="skip",
                    )
                )
                fig_precio.add_trace(
                    go.Scatter(
                        x=[serie_diaria["fecha"].iloc[-1]] + list(fechas_fut),
                        y=[precio_actual] + list(y_fut),
                        name=f"Pronóstico ({dias_pronostico} días)",
                        mode="lines+markers",
                        line=dict(color="#f97316", width=2.8, dash="dash"),
                        marker=dict(size=6, color="#f97316"),
                    )
                )

            fig_precio.add_hline(y=media_hist, line_dash="dot", line_color="#22c55e", annotation_text=f"Media: ${media_hist:,.2f}", annotation_font_color="#22c55e")
            fig_precio.add_hline(y=piso_critico, line_dash="dash", line_color="#ef4444", annotation_text=f"Piso crítico: ${piso_critico:,.2f}", annotation_font_color="#ef4444")
            fig_precio.add_hline(y=techo_critico, line_dash="dash", line_color="#f59e0b", annotation_text=f"Techo crítico: ${techo_critico:,.2f}", annotation_font_color="#f59e0b")

            fig_precio.update_layout(
                template="plotly_dark",
                plot_bgcolor="#0b1325",
                paper_bgcolor="#0b1325",
                font=dict(color="#ffffff"),
                hovermode="x unified",
                xaxis=dict(title="Fecha", showgrid=False, tickfont=dict(color="#ffffff")),
                yaxis=dict(title="Precio ($)", showgrid=False, tickfont=dict(color="#ffffff")),
                legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0),
                margin=dict(l=20, r=20, t=35, b=20),
                height=440,
            )
            st.plotly_chart(fig_precio, use_container_width=True, theme=None, config=PLOTLY_PNG_CONFIG_CHART, key="sniim_linea_precios")

            df_pron_export = pd.DataFrame({
                "fecha": fechas_fut.strftime("%Y-%m-%d") if len(fechas_fut) > 0 else [],
                "precio_pronosticado": np.round(y_fut, 2) if len(y_fut) > 0 else [],
                "limite_inferior": np.round(banda_inf, 2) if len(banda_inf) > 0 else [],
                "limite_superior": np.round(banda_sup, 2) if len(banda_sup) > 0 else [],
            })

        # =====================================================================
        # PESTAÑA 2: ANÁLISIS MULTI-FECHA (SANKEY / BARRAS / BOXPLOT / CUADRO)
        # =====================================================================
        with tab_multi:
            fechas_disp_sn = sorted(df_sn["fecha"].dt.strftime("%Y-%m-%d").unique().tolist(), reverse=True)

            m_c1, m_c2, m_c3 = st.columns([1.6, 1.6, 1.2])
            with m_c1:
                fechas_sel_sn = st.multiselect(
                    "📅 Selecciona una o varias fechas",
                    options=fechas_disp_sn,
                    default=fechas_disp_sn[:2] if len(fechas_disp_sn) >= 2 else fechas_disp_sn[:1],
                    key="sniim_fechas_sankey",
                )
            with m_c2:
                tipo_vista_sn = st.selectbox(
                    "👁️ Tipo de visualización",
                    [
                        "🔀 Diagrama Sankey",
                        "📊 Barras Comparativas por Central",
                        "📦 Distribución de Precios (Boxplot)",
                        "📋 Cuadro / Tabla Detallada",
                    ],
                    key="sniim_tipo_vista",
                )
            with m_c3:
                top_n_sn_sk = st.slider("🏆 Máx. nodos por nivel", 3, 25, 10, 1, key="sniim_top_n_sk")

            df_sk_sn = df_sn[df_sn["fecha"].dt.strftime("%Y-%m-%d").isin(fechas_sel_sn)].copy() if fechas_sel_sn else pd.DataFrame()

            if df_sk_sn.empty:
                st.info("Selecciona al menos una fecha con datos disponibles.")
            else:
                df_sk_sn["fecha_str"] = df_sk_sn["fecha"].dt.strftime("%Y-%m-%d")

                # Selección de nodos específicos por variable
                with st.expander("🎯 Filtrar nodos específicos por variable (Central de abasto, Entidad, Cultivo)", expanded=False):
                    nf_c1, nf_c2, nf_c3 = st.columns(3)
                    with nf_c1:
                        centrales_disp = sorted(df_sk_sn["central_abasto"].dropna().unique().tolist())
                        sel_centrales_nodos = st.multiselect(
                            "🏪 Central(es) de abasto",
                            options=centrales_disp,
                            default=[],
                            placeholder="Todas las centrales...",
                            key="sniim_nodos_central",
                        )
                    with nf_c2:
                        entidades_disp = sorted(df_sk_sn["entidad"].dropna().unique().tolist())
                        sel_entidades_nodos = st.multiselect(
                            "📍 Entidad(es) de origen",
                            options=entidades_disp,
                            default=[],
                            placeholder="Todas las entidades...",
                            key="sniim_nodos_entidad",
                        )
                    with nf_c3:
                        cultivos_disp = sorted(df_sk_sn["producto"].dropna().unique().tolist())
                        sel_cultivos_nodos = st.multiselect(
                            "🥕 Cultivo(s)",
                            options=cultivos_disp,
                            default=[],
                            placeholder="Todos los cultivos...",
                            key="sniim_nodos_cultivo",
                        )

                if sel_centrales_nodos:
                    df_sk_sn = df_sk_sn[df_sk_sn["central_abasto"].isin(sel_centrales_nodos)].copy()
                if sel_entidades_nodos:
                    df_sk_sn = df_sk_sn[df_sk_sn["entidad"].isin(sel_entidades_nodos)].copy()
                if sel_cultivos_nodos:
                    df_sk_sn = df_sk_sn[df_sk_sn["producto"].isin(sel_cultivos_nodos)].copy()

                if df_sk_sn.empty:
                    st.warning("No hay registros que coincidan con los nodos seleccionados.")
                else:
                    # Promedio aparte siempre visible
                    prom_sel = float(df_sk_sn["precio_promedio"].mean())
                    min_sel = float(df_sk_sn["precio_promedio"].min())
                    max_sel = float(df_sk_sn["precio_promedio"].max())
                    n_precios_dist = int(df_sk_sn["precio_promedio"].round(2).nunique())

                    s1, s2, s3, s4 = st.columns(4)
                    s1.metric("💲 Promedio general (selección)", f"${prom_sel:,.2f}")
                    s2.metric("⬇️ Precio mínimo", f"${min_sel:,.2f}")
                    s3.metric("⬆️ Precio máximo", f"${max_sel:,.2f}")
                    s4.metric("🏷️ Precios distintos", f"{n_precios_dist}")

                    if tipo_vista_sn == "🔀 Diagrama Sankey":
                        import itertools

                        # Fecha -> Precio promedio siempre van como 1ra y 2da variable;
                        # las otras 3 variables se permutan en 5, 4 y 3 niveles (15 combinaciones en total).
                        VARS_COMBINABLES = [
                            ("central_abasto", "Central de abasto"),
                            ("precio_entidad", "Precio por entidad"),
                            ("precio_central", "Precio por central de abasto"),
                        ]

                        FLUJOS_SNIIM = {}
                        # Combinaciones de 5 variables (6 permutaciones)
                        for perm in itertools.permutations(VARS_COMBINABLES, 3):
                            etiqueta = "5 vars: Fecha → Precio promedio → " + " → ".join(p[1] for p in perm)
                            FLUJOS_SNIIM[etiqueta] = ["fecha_str", "precio_prom_fecha"] + [p[0] for p in perm]
                        # Combinaciones de 4 variables (6 permutaciones)
                        for perm in itertools.permutations(VARS_COMBINABLES, 2):
                            etiqueta = "4 vars: Fecha → Precio promedio → " + " → ".join(p[1] for p in perm)
                            FLUJOS_SNIIM[etiqueta] = ["fecha_str", "precio_prom_fecha"] + [p[0] for p in perm]
                        # Combinaciones de 3 variables (3 permutaciones)
                        for perm in itertools.permutations(VARS_COMBINABLES, 1):
                            etiqueta = "3 vars: Fecha → Precio promedio → " + perm[0][1]
                            FLUJOS_SNIIM[etiqueta] = ["fecha_str", "precio_prom_fecha", perm[0][0]]

                        sk_o1, sk_o2 = st.columns([2.6, 1.1])
                        with sk_o1:
                            orden_sniim_sk = st.selectbox(
                                "🔄 Orden del flujo Sankey (5, 4 y 3 variables)",
                                options=list(FLUJOS_SNIIM.keys()),
                                key="sniim_orden_sankey",
                            )
                        with sk_o2:
                            st.write("")
                            mostrar_nodo_prom = st.checkbox(
                                "➕ Mantener nodo de Promedio final",
                                value=True,
                                key="sniim_mostrar_nodo_prom",
                            )

                        df_sk_plot = df_sk_sn.copy()

                        # Construir los nodos de precios por nivel
                        prom_por_fecha = df_sk_plot.groupby("fecha_str")["precio_promedio"].transform("mean")
                        df_sk_plot["precio_prom_fecha"] = prom_por_fecha.map(lambda v: f"Prom. ${v:,.2f}")

                        prom_por_entidad = df_sk_plot.groupby(["fecha_str", "entidad"])["precio_promedio"].transform("mean")
                        df_sk_plot["precio_entidad"] = (
                            df_sk_plot["entidad"].astype(str) + " ($" + prom_por_entidad.map(lambda v: f"{v:,.2f}") + ")"
                        )

                        df_sk_plot["precio_central"] = df_sk_plot["precio_promedio"].map(lambda v: f"${v:,.2f}")
                        df_sk_plot["nodo_promedio"] = f"Promedio final: ${prom_sel:,.2f}"

                        niveles_sn = list(FLUJOS_SNIIM[orden_sniim_sk])
                        if mostrar_nodo_prom:
                            niveles_sn.append("nodo_promedio")

                        for d_lim in niveles_sn:
                            if d_lim in ("fecha_str", "precio_prom_fecha", "nodo_promedio"):
                                continue
                            if d_lim == "central_abasto" and sel_centrales_nodos:
                                continue
                            if d_lim == "precio_entidad" and sel_entidades_nodos:
                                continue
                            top_d = (
                                df_sk_plot.groupby(d_lim, as_index=False)["precio_promedio"]
                                .mean()
                                .sort_values("precio_promedio", ascending=False)
                                .head(top_n_sn_sk)
                            )
                            df_sk_plot = df_sk_plot[df_sk_plot[d_lim].isin(set(top_d[d_lim].tolist()))].copy()

                        pref_map_sn = {
                            "fecha_str": "F",
                            "precio_prom_fecha": "PM",
                            "central_abasto": "M",
                            "precio_entidad": "PE",
                            "precio_central": "PC",
                            "nodo_promedio": "PF",
                        }
                        nombres_nivel_sn = {
                            "F": "Fecha",
                            "PM": "Precio promedio",
                            "M": "Central de abasto",
                            "PE": "Precio por entidad",
                            "PC": "Precio por central",
                            "PF": "Promedio final",
                        }
                        for c_n in niveles_sn:
                            df_sk_plot[f"n_{c_n}"] = f"{pref_map_sn[c_n]}|" + df_sk_plot[c_n].astype(str)

                        links_sn = pd.concat(
                            [
                                df_sk_plot.groupby([f"n_{niveles_sn[i]}", f"n_{niveles_sn[i + 1]}"], as_index=False)["precio_promedio"]
                                .mean()
                                .rename(columns={f"n_{niveles_sn[i]}": "src", f"n_{niveles_sn[i + 1]}": "tgt", "precio_promedio": "val"})
                                for i in range(len(niveles_sn) - 1)
                            ],
                            ignore_index=True,
                        )
                        links_sn = links_sn[links_sn["val"] > 0]

                        if not links_sn.empty:
                            nodos_sn = list(dict.fromkeys(links_sn["src"].tolist() + links_sn["tgt"].tolist()))
                            idx_sn = {n: i for i, n in enumerate(nodos_sn)}
                            pal_sn = {
                                "F": ["#f59e0b", "#fb923c", "#eab308", "#fbbf24"],
                                "PM": ["#22c55e", "#10b981", "#84cc16", "#34d399"],
                                "M": PALETAS_SANKEY["M"],
                                "PE": PALETAS_SANKEY["E"],
                                "PC": ["#38bdf8", "#0ea5e9", "#22d3ee", "#818cf8", "#a78bfa"],
                                "PF": ["#4ade80"],
                            }
                            cnt_sn = {k: 0 for k in pal_sn}
                            lbl_sn_full, col_sn, cmap_sn = [], [], {}
                            for n in nodos_sn:
                                p_n, e_n = n.split("|", 1)
                                hx = pal_sn[p_n][cnt_sn[p_n] % len(pal_sn[p_n])]
                                cnt_sn[p_n] += 1
                                lbl_sn_full.append(e_n)
                                col_sn.append(hx)
                                cmap_sn[n] = hx

                            prefijos_ord_sn = [pref_map_sn[c_n] for c_n in niveles_sn]
                            n_cols_sn = len(prefijos_ord_sn)
                            tot_src_sn = links_sn.groupby("src")["val"].sum().to_dict()
                            tot_tgt_sn = links_sn.groupby("tgt")["val"].sum().to_dict()
                            val_nodo_sn = {n: max(tot_src_sn.get(n, 0.0), tot_tgt_sn.get(n, 0.0)) for n in nodos_sn}

                            nodos_por_col_sn = {p: [] for p in prefijos_ord_sn}
                            for n in nodos_sn:
                                p_n = n.split("|", 1)[0]
                                if p_n in nodos_por_col_sn:
                                    nodos_por_col_sn[p_n].append(n)
                            for p_n in nodos_por_col_sn:
                                nodos_por_col_sn[p_n].sort(key=lambda x: val_nodo_sn.get(x, 0.0), reverse=True)

                            # Posición X no uniforme: Fecha (col 0) compacta a la izquierda,
                            # y desde la 2da variable se distribuye ampliamente en todo el espacio.
                            if n_cols_sn >= 3:
                                x_cols_rel = [0.001, 0.14] + [
                                    0.14 + (0.859 * (i / (n_cols_sn - 2))) for i in range(1, n_cols_sn - 1)
                                ]
                                x_cols_rel[-1] = 0.999
                            else:
                                x_cols_rel = [0.001, 0.999]

                            x_dom_0, x_dom_1 = 0.14, 0.84
                            y_dom_0, y_dom_1 = 0.03, 0.91
                            node_x_sn, node_y_sn, node_labels_sn_plot, anotaciones_sn = [], [], [], []

                            for col_i, pref_col in enumerate(prefijos_ord_sn):
                                x_paper_col = x_dom_0 + x_cols_rel[col_i] * (x_dom_1 - x_dom_0)
                                anotaciones_sn.append(
                                    dict(
                                        x=x_paper_col, y=0.97, xref="paper", yref="paper",
                                        text=f"<b>{nombres_nivel_sn.get(pref_col, '')}</b>",
                                        showarrow=False, xanchor="center",
                                        font=dict(color="#d4af37", size=12),
                                    )
                                )

                            def _acortar(txt: str, max_len: int = 24) -> str:
                                return txt if len(txt) <= max_len else txt[: max_len - 1] + "…"

                            for n in nodos_sn:
                                pref_n, etiq_n = n.split("|", 1)
                                col_i = prefijos_ord_sn.index(pref_n)
                                lista_col = nodos_por_col_sn[pref_n]
                                pos_i = lista_col.index(n)
                                n_en_col = len(lista_col)

                                x_rel = x_cols_rel[col_i]
                                # Columna 0 (Fecha): agrupada pequeña en el centro vertical;
                                # Columna 1 en adelante: ocupa todo el espacio vertical (0.02 a 0.98)
                                if col_i == 0:
                                    y_rel = 0.5 if n_en_col == 1 else (0.38 + 0.24 * (pos_i / (n_en_col - 1)))
                                else:
                                    y_rel = 0.5 if n_en_col == 1 else (0.02 + 0.96 * (pos_i / (n_en_col - 1)))

                                node_x_sn.append(x_rel)
                                node_y_sn.append(y_rel)
                                y_paper = y_dom_1 - y_rel * (y_dom_1 - y_dom_0)

                                if col_i == 0:
                                    node_labels_sn_plot.append("")
                                    anotaciones_sn.append(
                                        dict(
                                            x=x_dom_0 - 0.012, y=y_paper, xref="paper", yref="paper",
                                            text=f"<b>{etiq_n}</b>", showarrow=False,
                                            xanchor="right", yanchor="middle",
                                            bgcolor="rgba(11, 19, 37, 0.85)", borderpad=3,
                                            font=dict(color="#fde68a", size=11),
                                        )
                                    )
                                elif col_i == n_cols_sn - 1:
                                    node_labels_sn_plot.append("")
                                    anotaciones_sn.append(
                                        dict(
                                            x=x_dom_1 + 0.012, y=y_paper, xref="paper", yref="paper",
                                            text=_acortar(etiq_n, 28), showarrow=False,
                                            xanchor="left", yanchor="middle",
                                            bgcolor="rgba(11, 19, 37, 0.85)", borderpad=3,
                                            font=dict(color="#ffffff", size=11),
                                        )
                                    )
                                else:
                                    node_labels_sn_plot.append(_acortar(etiq_n, 22))

                            max_nodos_col = max((len(v) for v in nodos_por_col_sn.values()), default=6)
                            alto_dinamico = max(560, min(880, max_nodos_col * 36))

                            # 1. Ocultar el enlace delgado por defecto entre Fecha (F) y Precio promedio (PM)
                            link_colors_sn = []
                            for s_lnk, t_lnk in zip(links_sn["src"], links_sn["tgt"]):
                                if s_lnk.startswith("F|") and t_lnk.startswith("PM|"):
                                    link_colors_sn.append("rgba(0, 0, 0, 0)")
                                else:
                                    link_colors_sn.append(hex_to_rgba(cmap_sn.get(s_lnk, "#94a3b8"), 0.28))

                            # 2. Dibujar embudo curvo (Bézier) desde el nodo compacto de Fecha hasta todo el alto de Precio promedio
                            shapes_embudo = []
                            if len(prefijos_ord_sn) >= 2 and prefijos_ord_sn[0] == "F" and prefijos_ord_sn[1] == "PM":
                                x_f_right = x_dom_0 + x_cols_rel[0] * (x_dom_1 - x_dom_0) + 0.012
                                x_pm_left = x_dom_0 + x_cols_rel[1] * (x_dom_1 - x_dom_0) - 0.002
                                x_mid = (x_f_right + x_pm_left) / 2.0

                                y_paper_map = {
                                    n_key: y_dom_1 - node_y_sn[n_i] * (y_dom_1 - y_dom_0)
                                    for n_i, n_key in enumerate(nodos_sn)
                                }

                                lista_pm = nodos_por_col_sn.get("PM", [])
                                n_pm = max(1, len(lista_pm))
                                tot_pm_val = sum(val_nodo_sn.get(k, 1.0) for k in lista_pm) or 1.0

                                # Rango vertical [y_bot, y_top] de cada barra verde (PM)
                                pm_spans = {}
                                pad_pm = 0.025 if n_pm > 1 else 0.0
                                alto_disp = (y_dom_1 - y_dom_0) - pad_pm * (n_pm - 1)
                                y_cursor = y_dom_1
                                for pm_k in lista_pm:
                                    frac = val_nodo_sn.get(pm_k, 1.0) / tot_pm_val
                                    h_bar = max(0.06, alto_disp * frac)
                                    pm_spans[pm_k] = (max(y_dom_0, y_cursor - h_bar), y_cursor)
                                    y_cursor = y_cursor - h_bar - pad_pm

                                links_f_pm = links_sn[links_sn["src"].str.startswith("F|") & links_sn["tgt"].str.startswith("PM|")]
                                for _, r_fp in links_f_pm.iterrows():
                                    src_f, tgt_pm = r_fp["src"], r_fp["tgt"]
                                    if src_f in y_paper_map and tgt_pm in pm_spans:
                                        yc_f = y_paper_map[src_f]
                                        h_f = 0.028  # Altura compacta de salida en el nodo Fecha
                                        y0_top = min(y_dom_1, yc_f + h_f)
                                        y0_bot = max(y_dom_0, yc_f - h_f)
                                        y1_bot, y1_top = pm_spans[tgt_pm]

                                        path_bezier = (
                                            f"M {x_f_right:.4f},{y0_top:.4f} "
                                            f"C {x_mid:.4f},{y0_top:.4f} {x_mid:.4f},{y1_top:.4f} {x_pm_left:.4f},{y1_top:.4f} "
                                            f"L {x_pm_left:.4f},{y1_bot:.4f} "
                                            f"C {x_mid:.4f},{y1_bot:.4f} {x_mid:.4f},{y0_bot:.4f} {x_f_right:.4f},{y0_bot:.4f} Z"
                                        )
                                        shapes_embudo.append(
                                            dict(
                                                type="path",
                                                path=path_bezier,
                                                xref="paper",
                                                yref="paper",
                                                fillcolor=hex_to_rgba(cmap_sn.get(src_f, "#f59e0b"), 0.34),
                                                line=dict(width=0),
                                                layer="below",
                                            )
                                        )

                            fig_sn_sk = go.Figure(
                                data=[
                                    go.Sankey(
                                        arrangement="freeform",
                                        domain=dict(x=[x_dom_0, x_dom_1], y=[y_dom_0, y_dom_1]),
                                        textfont=dict(color="#ffffff", size=12, family="Arial, sans-serif"),
                                        node=dict(
                                            pad=20, thickness=16,
                                            line=dict(color="#0b1325", width=1.0),
                                            label=node_labels_sn_plot, x=node_x_sn, y=node_y_sn,
                                            color=col_sn, customdata=lbl_sn_full,
                                            hovertemplate="%{customdata}<br>Valor: $%{value:,.2f}<extra></extra>",
                                        ),
                                        link=dict(
                                            source=[idx_sn[s] for s in links_sn["src"]],
                                            target=[idx_sn[t] for t in links_sn["tgt"]],
                                            value=links_sn["val"].tolist(),
                                            color=link_colors_sn,
                                            hovertemplate="%{source.customdata} → %{target.customdata}<br>$%{value:,.2f}<extra></extra>",
                                        ),
                                    )
                                ]
                            )
                            fig_sn_sk.update_layout(
                                title=dict(text=f"Sankey SNIIM — {orden_sniim_sk}", font=dict(color="#ffffff", size=15)),
                                font=dict(color="#ffffff", size=12),
                                paper_bgcolor="#0b1325", plot_bgcolor="#0b1325",
                                annotations=anotaciones_sn,
                                shapes=shapes_embudo,
                                uirevision=f"sniim_sk_{orden_sniim_sk}_{mostrar_nodo_prom}_{'_'.join(fechas_sel_sn)}",
                                margin=dict(l=15, r=15, t=55, b=15), height=alto_dinamico,
                            )
                            st.plotly_chart(fig_sn_sk, use_container_width=True, theme=None, config=PLOTLY_PNG_CONFIG_CHART, key="sniim_sankey_multifecha")

                    elif tipo_vista_sn == "📊 Barras Comparativas por Central":
                        df_bar_sn = (
                            df_sk_sn.groupby(["central_abasto", "fecha_str"], as_index=False)["precio_promedio"]
                            .mean()
                            .sort_values("precio_promedio", ascending=False)
                        )
                        top_cent = df_bar_sn.groupby("central_abasto")["precio_promedio"].mean().nlargest(top_n_sn_sk).index
                        df_bar_sn = df_bar_sn[df_bar_sn["central_abasto"].isin(top_cent)]
                        fig_b_sn = px.bar(
                            df_bar_sn,
                            x="precio_promedio",
                            y="central_abasto",
                            color="fecha_str",
                            barmode="group",
                            orientation="h",
                            text_auto=".2f",
                            labels={"precio_promedio": "Precio ($)", "central_abasto": "Central de abasto", "fecha_str": "Fecha"},
                        )
                        fig_b_sn.add_vline(x=prom_sel, line_dash="dot", line_color="#22c55e", annotation_text=f"Promedio: ${prom_sel:,.2f}", annotation_font_color="#22c55e")
                        fig_b_sn.update_layout(
                            template="plotly_dark", plot_bgcolor="#0b1325", paper_bgcolor="#0b1325",
                            font=dict(color="#ffffff"), yaxis=dict(autorange="reversed"),
                            margin=dict(l=20, r=40, t=35, b=20), height=520,
                        )
                        st.plotly_chart(fig_b_sn, use_container_width=True, theme=None, config=PLOTLY_PNG_CONFIG_CHART, key="sniim_barras_cmp")

                    elif tipo_vista_sn == "📦 Distribución de Precios (Boxplot)":
                        top_ent_box = df_sk_sn.groupby("entidad")["precio_promedio"].mean().nlargest(top_n_sn_sk).index
                        df_box_sn = df_sk_sn[df_sk_sn["entidad"].isin(top_ent_box)]
                        fig_box = px.box(
                            df_box_sn,
                            x="entidad",
                            y="precio_promedio",
                            color="fecha_str",
                            points="all",
                            labels={"entidad": "Entidad", "precio_promedio": "Precio ($)", "fecha_str": "Fecha"},
                        )
                        fig_box.add_hline(y=prom_sel, line_dash="dot", line_color="#22c55e", annotation_text=f"Promedio: ${prom_sel:,.2f}", annotation_font_color="#22c55e")
                        fig_box.update_layout(
                            template="plotly_dark", plot_bgcolor="#0b1325", paper_bgcolor="#0b1325",
                            font=dict(color="#ffffff"), margin=dict(l=20, r=20, t=35, b=20), height=500,
                        )
                        st.plotly_chart(fig_box, use_container_width=True, theme=None, config=PLOTLY_PNG_CONFIG_CHART, key="sniim_box_cmp")

                    else:
                        df_tabla_sn = df_sk_sn[["fecha_str", "producto", "calidad", "entidad", "central_abasto", "precio_promedio"]].copy()
                        df_tabla_sn.columns = ["Fecha", "Cultivo", "Calidad", "Entidad", "Central de abasto", "Precio ($)"]
                        df_tabla_sn = df_tabla_sn.sort_values(["Fecha", "Precio ($)"], ascending=[False, False])
                        st.dataframe(
                            df_tabla_sn.style.format({"Precio ($)": "${:,.2f}"}),
                            use_container_width=True,
                            hide_index=True,
                            height=460,
                        )

        # =====================================================================
        # PESTAÑA 3: DESCARGA DE DATOS (CSV Y EXCEL)
        # =====================================================================
        with tab_desc:
            st.markdown("Descarga los datos filtrados de precios históricos, el detalle multi-fecha o la tabla de pronóstico futuro.")
            dl_c1, dl_c2, dl_c3 = st.columns(3)

            df_hist_exp = df_sn.copy()
            df_hist_exp["fecha"] = df_hist_exp["fecha"].dt.strftime("%Y-%m-%d")

            with dl_c1:
                st.markdown("**1. Histórico SNIIM filtrado**")
                st.download_button(
                    "⬇️ Descargar Histórico (CSV)",
                    data=df_hist_exp.to_csv(index=False).encode("utf-8-sig"),
                    file_name="sniim_historico_filtrado.csv",
                    mime="text/csv",
                    use_container_width=True,
                    key="dl_sniim_hist_csv",
                )
                st.download_button(
                    "⬇️ Descargar Histórico (Excel)",
                    data=_df_a_excel_bytes(df_hist_exp, "Historico_SNIIM"),
                    file_name="sniim_historico_filtrado.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    use_container_width=True,
                    key="dl_sniim_hist_xlsx",
                )

            with dl_c2:
                st.markdown("**2. Pronóstico de precios futuros**")
                if not df_pron_export.empty:
                    st.download_button(
                        "⬇️ Descargar Pronóstico (CSV)",
                        data=df_pron_export.to_csv(index=False).encode("utf-8-sig"),
                        file_name="sniim_pronostico_precios.csv",
                        mime="text/csv",
                        use_container_width=True,
                        key="dl_sniim_pron_csv",
                    )
                    st.download_button(
                        "⬇️ Descargar Pronóstico (Excel)",
                        data=_df_a_excel_bytes(df_pron_export, "Pronostico_SNIIM"),
                        file_name="sniim_pronostico_precios.xlsx",
                        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        use_container_width=True,
                        key="dl_sniim_pron_xlsx",
                    )
                else:
                    st.info("Sin suficientes observaciones para exportar pronóstico.")

            with dl_c3:
                st.markdown("**3. Selección Multi-Fecha**")
                if not df_sk_sn.empty:
                    df_mf_exp = df_sk_sn[["fecha_str", "producto", "calidad", "entidad", "central_abasto", "precio_promedio"]].copy()
                    st.download_button(
                        "⬇️ Descargar Multi-Fecha (CSV)",
                        data=df_mf_exp.to_csv(index=False).encode("utf-8-sig"),
                        file_name="sniim_multifecha.csv",
                        mime="text/csv",
                        use_container_width=True,
                        key="dl_sniim_mf_csv",
                    )
                    st.download_button(
                        "⬇️ Descargar Multi-Fecha (Excel)",
                        data=_df_a_excel_bytes(df_mf_exp, "MultiFecha_SNIIM"),
                        file_name="sniim_multifecha.xlsx",
                        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        use_container_width=True,
                        key="dl_sniim_mf_xlsx",
                    )
                else:
                    st.info("Selecciona al menos una fecha en la pestaña Multi-Fecha.")