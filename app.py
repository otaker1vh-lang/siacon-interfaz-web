import io
import itertools
import unicodedata
import uuid
from urllib.parse import quote

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import requests
import streamlit as st

from operaciones import obtener_configuracion, obtener_logger, registrar_excepcion
from alertas import generar_alertas_integradas, resumir_alertas_territoriales
from seguimiento_alertas import (actualizar_historial, cambiar_atencion, exportar_historial,
                                 importar_historial, huella_alerta)
from persistencia_alertas import (cargar_seguimiento, guardar_corte, guardar_cambio_atencion)

_LOG = obtener_logger("siacon.app")

from analytics import (
    COLUMNAS_METRICAS,
    UNIDADES_METRICAS,
    agregar_siacon,
    calcular_metricas_ponderadas,
    calcular_tmac,
    clasificar_subsector_agro,
    df_a_excel_bytes,
    pronosticar_holt_amortiguado,
    calcular_avance_mensual_real,
    ETIQUETAS_18_MESES,
    calcular_ciclo_y_fenologia_municipal,
    COLORES_FENOLOGIA,
    exportar_excel_ejecutivo,
    generar_grafica_png_sniim,
)
from db import (
    cargar_catalogos_siacon,
    cargar_mapas_geojson,
    cargar_metadata_sniim,
    cargar_unidades_sniim,
    cargar_balanza_agro,
    consultar_siacon,
    consultar_sniim_filtrado,
    cargar_balanza_mensual,
    cargar_avance_agricola,
    cargar_resumen_ejecutivo_sniim,
    cargar_riesgo_fitosanitario,
    cargar_catalogos_avance,
)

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
    .siacon-brand { display:flex; align-items:center; gap:14px; padding:10px 0 18px 0; }
    .siacon-brand-mark { display:flex; align-items:center; justify-content:center; width:48px; height:48px; border-radius:13px; background:#153b32; font-size:25px; }
    .siacon-brand-title { color:#ffffff; font-size:21px; font-weight:750; letter-spacing:.1px; }
    .siacon-brand-subtitle { color:#8b9bb4; font-size:11px; letter-spacing:1.1px; text-transform:uppercase; margin-top:3px; }
    .siacon-module-card { min-height:154px; padding:18px; margin:4px 0 10px 0; border:1px solid #334155; border-radius:12px; background:linear-gradient(145deg,#17263b,#111c30); }
    .siacon-module-icon { font-size:25px; margin-bottom:10px; }
    .siacon-module-title { color:#ffffff; font-size:16px; font-weight:700; margin-bottom:7px; }
    .siacon-module-description { color:#a9b8cc; font-size:13px; line-height:1.5; }
    /* Acabado visual ejecutivo: jerarquía, superficies y controles consistentes. */
    .block-container { padding-top: 2.1rem; padding-bottom: 2rem; max-width: 1600px; }
    /* Evita recortes del encabezado y compacta la navegación entre dominios. */
    .siacon-brand { margin-top: .25rem; padding: 8px 0 12px 0; min-height: 66px; overflow: visible; }
    .siacon-brand-title { line-height: 1.35; padding-top: 2px; overflow: visible; }
    div[data-testid="stRadio"] { margin-bottom: .35rem !important; }
    div[data-testid="stRadio"] + div[data-testid="stVerticalBlock"] { gap: .75rem !important; }
    .block-container [data-testid="stVerticalBlock"] { gap: .85rem; }
    .block-container hr { margin-top: .65rem; margin-bottom: .65rem; }
    [data-testid="stMetric"] { background:linear-gradient(145deg,#17263b,#111c30); border:1px solid #2b405b; border-radius:14px; padding:16px 18px; }
    [data-testid="stMetricLabel"] { color:#a9b8cc !important; font-size:0.82rem !important; }
    [data-testid="stMetricValue"] { color:#f8fafc !important; font-weight:750 !important; }
    div[data-testid="stVerticalBlockBorderWrapper"] { border-color:#2b405b !important; border-radius:14px !important; }
    .stButton > button { border-radius:10px; font-weight:650; min-height:42px; transition:all .15s ease; }
    .stButton > button[kind="primary"] { background:linear-gradient(100deg,#0f766e,#0d9488); border:0; color:white; }
    .stButton > button[kind="primary"]:hover { background:linear-gradient(100deg,#0d9488,#14b8a6); border:0; }
    [data-testid="stPlotlyChart"] { border:1px solid rgba(71,85,105,.45); border-radius:14px; padding:5px; background:rgba(15,23,42,.22); }
    hr { border-color:#26364d !important; }
    div[role="radiogroup"] { gap:8px; }
    div[role="radiogroup"] label { background:#17263b; border:1px solid #334155; border-radius:9px; padding:7px 12px; }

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

    .param-label {
        font-size: 14px;
        font-weight: 500;
        color: #e2e8f0 !important;
        margin-bottom: 4px !important;
        padding-bottom: 2px !important;
        display: block;
    }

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
    .alerta-critica-box strong { color: #ffffff !important; }

    .cruce-siacon-box {
        background-color: #0f2942;
        border: 1px solid #1e4976;
        border-left: 5px solid #38bdf8;
        color: #e0f2fe !important;
        padding: 14px 18px;
        border-radius: 8px;
        margin-top: 8px;
        margin-bottom: 12px;
        font-size: 14px;
        line-height: 1.5;
    }
    .cruce-siacon-box strong { color: #ffffff !important; }

    .alerta-estable-box {
        background-color: #0f2e22;
        border: 1px solid #1b4d38;
        border-left: 5px solid #22c55e;
        color: #dcfce7 !important;
        padding: 14px 18px;
        border-radius: 8px;
        margin-bottom: 14px;
        font-size: 14px;
        line-height: 1.5;
    }
    .alerta-estable-box strong { color: #ffffff !important; }

    .alerta-preventiva-box {
        background-color: #2e2410;
        border: 1px solid #5c4516;
        border-left: 5px solid #f59e0b;
        color: #fef3c7 !important;
        padding: 14px 18px;
        border-radius: 8px;
        margin-bottom: 14px;
        font-size: 14px;
        line-height: 1.5;
    }
    .alerta-preventiva-box strong { color: #ffffff !important; }

    /* Tarjetas KPI (st.metric) con alto contraste en escritorio y móvil */
    div[data-testid="stMetric"] {
        background-color: #1e293b !important;
        border: 1px solid #334155 !important;
        border-radius: 10px !important;
        padding: 14px 16px !important;
    }
    div[data-testid="stMetricLabel"] p {
        color: #cbd5e1 !important;
        font-size: 13px !important;
        font-weight: 600 !important;
    }
    div[data-testid="stMetricValue"] > div {
        color: #ffffff !important;
        font-size: 26px !important;
        font-weight: 700 !important;
    }
    div[data-testid="stMetricDelta"] {
        background-color: #0f172a !important;
        border: 1px solid #334155 !important;
        border-radius: 6px !important;
        padding: 2px 8px !important;
        margin-top: 6px !important;
        width: fit-content !important;
    }
    div[data-testid="stMetricDelta"] > div {
        color: #f8fafc !important;
        font-weight: 600 !important;
        font-size: 13px !important;
    }
    div[data-testid="stMetricDelta"] svg {
        fill: currentColor !important;
    }

    @media (max-width: 768px) {
        .block-container {
            padding-top: 1.2rem !important;
            padding-left: 0.75rem !important;
            padding-right: 0.75rem !important;
            padding-bottom: 2rem !important;
        }
        .main-title { font-size: 21px !important; }
        .subtitle { font-size: 10px !important; margin-bottom: 14px !important; }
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
        div[data-testid="stMetric"] {
            background-color: #1e293b;
            border: 1px solid #334155;
            border-radius: 8px;
            padding: 10px 12px !important;
            margin-bottom: 6px !important;
        }
        div[data-testid="stMetricValue"] { font-size: 20px !important; }
        .js-plotly-plot, .plotly { max-width: 100% !important; overflow-x: auto !important; }
    }

    /* Comentarios y captions con mayor legibilidad */
    div[data-testid="stCaptionContainer"],
    .stCaption,
    small {
        color: #cbd5e1 !important;
        font-size: 13px !important;
        line-height: 1.45 !important;
    }

    /* Alertas nativas de Streamlit (st.info, st.warning, st.error, st.success) con alto contraste */
    div[data-testid="stAlert"],
    div[data-baseweb="notification"] {
        border-radius: 8px !important;
        padding: 12px 16px !important;
        margin-top: 8px !important;
        margin-bottom: 12px !important;
        box-shadow: 0 2px 8px rgba(0, 0, 0, 0.28) !important;
    }
    div[data-testid="stAlert"] p,
    div[data-testid="stAlert"] div,
    div[data-testid="stAlert"] span,
    div[data-baseweb="notification"] p,
    div[data-baseweb="notification"] div {
        color: #f8fafc !important;
        font-size: 14px !important;
        line-height: 1.5 !important;
    }
    div[data-testid="stAlert"]:has(svg[data-testid="stAlertErrorIcon"]),
    div[data-baseweb="notification"][kind="negative"] {
        background-color: #2d1219 !important;
        border: 1px solid #7f1d1d !important;
        border-left: 5px solid #ef4444 !important;
    }
    div[data-testid="stAlert"]:has(svg[data-testid="stAlertWarningIcon"]),
    div[data-baseweb="notification"][kind="warning"] {
        background-color: #2b210b !important;
        border: 1px solid #78350f !important;
        border-left: 5px solid #f59e0b !important;
    }
    div[data-testid="stAlert"]:has(svg[data-testid="stAlertInfoIcon"]),
    div[data-baseweb="notification"][kind="info"] {
        background-color: #0d253f !important;
        border: 1px solid #1e40af !important;
        border-left: 5px solid #38bdf8 !important;
    }
    div[data-testid="stAlert"]:has(svg[data-testid="stAlertSuccessIcon"]),
    div[data-baseweb="notification"][kind="positive"] {
        background-color: #0d2b1e !important;
        border: 1px solid #166534 !important;
        border-left: 5px solid #22c55e !important;
    }
    div[data-testid="stAlert"]:has(svg[data-testid="stAlertSuccessIcon"]),
    div[data-baseweb="notification"][kind="positive"] {
        background-color: #0d2b1e !important;
        border: 1px solid #166534 !important;
        border-left: 5px solid #22c55e !important;
    }

    /* === PEGA AQUÍ LOS NUEVOS ESTILOS DEL MONITOR SNIIM === */
    .sniim-card {
        background-color: #162033;
        border: 1px solid #334155;
        border-left: 4px solid #22c55e;
        border-radius: 10px;
        padding: 14px 16px;
        height: 100%;
    }
    .sniim-card-crit { border-left-color: #ef4444; }
    .sniim-card-warn { border-left-color: #f59e0b; }
    .sniim-card-info { border-left-color: #38bdf8; }
    .sniim-card-title {
        font-size: 11px;
        font-weight: 700;
        text-transform: uppercase;
        letter-spacing: 0.8px;
        color: #94a3b8 !important;
        margin-bottom: 10px;
    }
    .sniim-rank-item {
        display: flex;
        justify-content: space-between;
        align-items: center;
        padding: 6px 0;
        border-bottom: 1px solid rgba(148, 163, 184, 0.14);
        font-size: 13px;
    }
    .sniim-rank-item:last-child { border-bottom: none; }
    /* Contenedor st.expander (Monitor Nacional Ejecutivo) integrado al fondo oscuro */
    div[data-testid="stExpander"] {
        background-color: #111c33 !important;
        border: 1px solid #334155 !important;
        border-radius: 12px !important;
        overflow: hidden !important;
        margin-bottom: 18px !important;
    }
    div[data-testid="stExpander"] details summary {
        background-color: #162033 !important;
        color: #f8fafc !important;
        padding: 12px 16px !important;
        font-weight: 600 !important;
        border-bottom: 1px solid #263449 !important;
    }
    div[data-testid="stExpander"] details summary:hover {
        background-color: #1e293b !important;
    }
    div[data-testid="stExpander"] details summary svg {
        fill: #d4af37 !important;
    }

    /* Marco limpio para tablas */
    div[data-testid="stDataFrame"] {
        border: 1px solid #334155 !important;
        border-radius: 10px !important;
        overflow: hidden !important;
    }
</style>
""", unsafe_allow_html=True)


# -----------------------------------------------------------------------------
# 2. CATÁLOGOS Y CONSTANTES
# -----------------------------------------------------------------------------
geo_estados_data, geo_municipios_data = cargar_mapas_geojson()

GRUPOS_CULTIVOS_OPCIONES = [
    "Todos",
    "Alimentación y Agroindustriales",
    "Alimentación, Agroindustriales y Ornamentales",
    "Viveros, semillas para siembra y cultivos en m²/plantas/gruesas/manojos",
]

PALETAS_SANKEY = {
    "C": ["#22c55e", "#10b981", "#84cc16", "#16a34a", "#4ade80", "#059669"],
    "V": ["#f59e0b", "#eab308", "#f97316", "#fbbf24", "#fb923c", "#d97706"],
    "E": ["#06b6d4", "#3b82f6", "#8b5cf6", "#ec4899", "#14b8a6", "#6366f1", "#0ea5e9", "#a855f7"],
    "M": ["#38bdf8", "#818cf8", "#f472b6", "#2dd4bf", "#a78bfa", "#60a5fa", "#fb7185", "#34d399"],
}

FLUJOS_SANKEY_CONFIG = {
    "Cultivo → Variedad → Estado → Municipio": ["cultivo", "variedad", "estado", "municipio"],
    "Cultivo → Estado → Variedad → Municipio": ["cultivo", "estado", "variedad", "municipio"],
    "Cultivo → Estado → Municipio (Sin variedad)": ["cultivo", "estado", "municipio"],
    "Estado → Cultivo → Variedad": ["estado", "cultivo", "variedad"],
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


def hex_to_rgba(hex_color: str, alpha: float = 0.42) -> str:
    h = hex_color.lstrip("#")
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    return f"rgba({r}, {g}, {b}, {alpha})"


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
        st.session_state[slider_key] = max(1, min(max_v, st.session_state[slider_key]))
    return st.slider(
        meta["label"],
        min_value=1,
        max_value=max_v,
        value=default_v,
        step=1,
        disabled=(n_u <= 1),
        key=slider_key,
    )


def _filtrar_top_dim(df_in: pd.DataFrame, dim: str, top_n: int, metrica: str) -> pd.DataFrame:
    if df_in.empty:
        return df_in
    if dim == "municipio":
        top_df = agregar_siacon(df_in, ["estado", "municipio"]).sort_values(metrica, ascending=False).head(top_n)
        claves = set(zip(top_df["estado"], top_df["municipio"]))
        return df_in[df_in.apply(lambda r: (r["estado"], r["municipio"]) in claves, axis=1)].copy()
    top_df = agregar_siacon(df_in, [dim]).sort_values(metrica, ascending=False).head(top_n)
    return df_in[df_in[dim].isin(set(top_df[dim].tolist()))].copy()


# -----------------------------------------------------------------------------
# 2. NAVEGACIÓN POR DOMINIOS Y MÓDULOS
# -----------------------------------------------------------------------------
# La navegación agrupa las cinco funciones existentes sin cambiar su lógica interna.
DOMINIOS = {
    "Inicio": [],
    "Producción agrícola": [
        ("Cierre SIACON y mapas", "🌱 SIACON: Cierre y Mapas"),
        ("Avance de siembras y cosechas", "🌾 Avance Siembras y Cosechas"),
    ],
    "Mercados y comercio": [
        ("Precios agropecuarios (SNIIM)", "💲 Precios SNIIM"),
        ("Balanza comercial agroalimentaria", "🌎 Balanza Comercial"),
    ],
    "Sanidad agroalimentaria": [
        ("Monitor fitosanitario", "🐛 Monitor Fitosanitario"),
    ],
    "Herramientas y consultas": [
        ("Mapas y reportes SIACON", "🌱 SIACON: Cierre y Mapas"),
    ],
    "Centro de alertas": [
        ("Alertas agroalimentarias integradas", "🚨 Centro de Alertas"),
    ],
}

if "nav_categoria" not in st.session_state:
    st.session_state["nav_categoria"] = "Inicio"

st.markdown(
    """
    <div class="siacon-brand">
      <div class="siacon-brand-mark">🌱</div>
      <div>
        <div class="siacon-brand-title">SIACON · Inteligencia agroalimentaria</div>
        <div class="siacon-brand-subtitle">Estadísticas · Mercados · Comercio · Sanidad</div>
      </div>
    </div>
    """,
    unsafe_allow_html=True,
)

def _navegar_desde_inicio(categoria: str, modulo: str) -> None:
    """Actualiza la navegación desde el callback del botón de portada."""
    st.session_state["nav_categoria"] = categoria
    st.session_state[f"nav_modulo_{categoria}"] = modulo


categoria_activa = st.radio(
    "Áreas de consulta",
    list(DOMINIOS.keys()),
    horizontal=True,
    label_visibility="collapsed",
    key="nav_categoria",
)

if categoria_activa == "Inicio":
    st.markdown("# Centro de información agroalimentaria")
    st.markdown(
        "Panorama nacional de la producción agrícola y acceso integrado a información de "
        "avance productivo, mercados, comercio exterior y sanidad agroalimentaria."
    )

    st.markdown("### Resumen ejecutivo · SIACON")
    st.caption(
        "Indicadores nacionales calculados a partir de los registros oficiales de cierre municipal. "
        "Selecciona el periodo y genera el resumen cuando lo necesites."
    )
    c_periodo, c_accion = st.columns([2, 1])
    with c_periodo:
        periodo_inicio, periodo_fin = st.slider(
            "Periodo de consulta", min_value=2003, max_value=2025,
            value=(2018, 2025), step=1, key="home_periodo_siacon",
        )
    with c_accion:
        st.write("")
        generar_resumen_home = st.button(
            "Generar resumen nacional", type="primary", use_container_width=True,
            key="home_generar_resumen",
        )

    if generar_resumen_home:
        try:
            with st.spinner("Consultando los cierres municipales de SIACON..."):
                df_home_raw = consultar_siacon(
                    anios=(periodo_inicio, periodo_fin),
                    grupo_cultivos_sel="Todos",
                    cultivos_seleccionados=[],
                    variedades_por_cultivo={},
                    variedades_globales=[],
                    estado_input="Todos",
                    municipio_input="",
                    ciclos=[],
                    modalidades=[],
                )
            if df_home_raw is None or df_home_raw.empty:
                st.session_state.pop("home_resumen_siacon", None)
                st.warning("SIACON no devolvió registros para el periodo seleccionado.")
            else:
                st.session_state["home_resumen_siacon"] = {
                    "periodo": (periodo_inicio, periodo_fin),
                    "datos": df_home_raw,
                }
        except Exception as exc:
            event_id = registrar_excepcion("resumen_ejecutivo_inicio", exc, _LOG)
            st.error(
                f"No fue posible generar el resumen nacional de SIACON. "
                f"Código de diagnóstico: {event_id}."
            )

    resumen_home = st.session_state.get("home_resumen_siacon")
    if resumen_home:
        periodo_guardado = resumen_home.get("periodo", ())
        if periodo_guardado != (periodo_inicio, periodo_fin):
            st.info("El resumen mostrado corresponde al periodo anterior. Genera nuevamente para actualizarlo.")
        else:
            df_home = calcular_metricas_ponderadas(resumen_home["datos"].copy())
            df_home_anual = agregar_siacon(df_home, ["anio"]).sort_values("anio")
            df_home_anual["anio"] = pd.to_numeric(df_home_anual["anio"], errors="coerce")
            df_home_anual = df_home_anual.dropna(subset=["anio"])
            if not df_home_anual.empty:
                ultimo = df_home_anual.iloc[-1]
                anio_ultimo = int(ultimo["anio"])

                def _home_normalizar_estado(valor):
                    if not isinstance(valor, str):
                        return ""
                    normalizado = unicodedata.normalize("NFD", valor.strip().lower())
                    normalizado = "".join(c for c in normalizado if unicodedata.category(c) != "Mn")
                    equivalencias = {
                        "veracruz de ignacio de la llave": "veracruz",
                        "coahuila de zaragoza": "coahuila",
                        "michoacan de ocampo": "michoacan",
                        "estado de mexico": "mexico",
                    }
                    return equivalencias.get(normalizado, normalizado)

                # Mapa nacional: utiliza las mismas métricas agregadas que alimentan las tarjetas.
                st.markdown("#### Mapa nacional interactivo · Producción por estado")
                if geo_estados_data and geo_estados_data.get("features"):
                    df_estados_home = agregar_siacon(
                        df_home[df_home["anio"] == anio_ultimo].copy(), ["estado"]
                    )
                    df_estados_home["estado_key"] = df_estados_home["estado"].apply(_home_normalizar_estado)
                    geo_estados_home = pd.DataFrame([
                        {
                            "geo_id": str(feature.get("id", i)),
                            "estado_geo": feature.get("properties", {}).get("NOMGEO", ""),
                            "estado_key": _home_normalizar_estado(feature.get("properties", {}).get("NOMGEO", "")),
                        }
                        for i, feature in enumerate(geo_estados_data.get("features", []))
                    ])
                    df_mapa_home = geo_estados_home.merge(
                        df_estados_home, on="estado_key", how="left", suffixes=("", "_siacon")
                    )
                    df_mapa_home["volumenproduccion"] = pd.to_numeric(
                        df_mapa_home.get("volumenproduccion"), errors="coerce"
                    )
                    df_mapa_home["tiene_registro"] = df_mapa_home["volumenproduccion"].notna()
                    df_mapa_home["estado"] = df_mapa_home["estado"].fillna(df_mapa_home["estado_geo"])
                    max_mapa_home = float(df_mapa_home["volumenproduccion"].max()) if df_mapa_home["tiene_registro"].any() else 0.0
                    # Los estados sin registro quedan sin dato (fondo oscuro); un cero registrado
                    # sí participa en la escala y no se confunde con ausencia de información.
                    fig_mapa_home = px.choropleth(
                        df_mapa_home,
                        geojson=geo_estados_data,
                        locations="geo_id",
                        featureidkey="id",
                        color="volumenproduccion",
                        color_continuous_scale=[
                            [0.00, "#fff1b8"], [0.18, "#fbbf24"],
                            [0.42, "#f97316"], [0.68, "#0f766e"], [1.00, "#064e3b"],
                        ],
                        range_color=(0, max_mapa_home if max_mapa_home > 0 else 1),
                        hover_name="estado_geo",
                        hover_data={
                            "volumenproduccion": ":,.2f",
                            "tiene_registro": True,
                            "estado": False,
                            "estado_key": False,
                            "geo_id": False,
                        },
                    )
                    fig_mapa_home.update_traces(
                        marker_line_color="rgba(203,213,225,0.82)", marker_line_width=1.05,
                        colorbar=dict(
                            title=dict(text="Toneladas", font=dict(size=13, color="#e2e8f0")),
                            tickformat=",.0f", tickfont=dict(size=11, color="#cbd5e1"),
                            outlinewidth=0, thickness=15, len=0.78,
                        ),
                        hovertemplate=(
                            "<b>%{hovertext}</b><br>Producción: %{z:,.2f} ton"
                            "<extra></extra>"
                        ),
                    )
                    fig_mapa_home.update_geos(
                        fitbounds="locations", visible=False,
                        showcountries=False, showcoastlines=False,
                        showland=True, landcolor="#0b1325",
                    )
                    fig_mapa_home.update_layout(
                        template="plotly_dark", height=540,
                        margin=dict(l=8, r=24, t=12, b=8),
                        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                        font=dict(family="Inter, Segoe UI, sans-serif", color="#dbe5f1", size=12),
                        geo=dict(bgcolor="rgba(0,0,0,0)"),
                    )
                    st.plotly_chart(
                        fig_mapa_home, width="stretch", key="home_mapa_estados"
                    )
                    opciones_estados_home = sorted(
                        [e for e in geo_estados_home["estado_geo"].dropna().unique() if e]
                    )
                    estado_previo = st.session_state.get("home_estado_seleccionado", "Nacional")
                    opciones_selector = ["Nacional"] + opciones_estados_home
                    if estado_previo not in opciones_selector:
                        estado_previo = "Nacional"
                    estado_foco = st.selectbox(
                        "Selecciona un estado para actualizar los indicadores y las tendencias",
                        opciones_selector,
                        index=opciones_selector.index(estado_previo),
                        key="home_estado_selector",
                    )
                    st.session_state["home_estado_seleccionado"] = estado_foco
                else:
                    st.warning("No está disponible el GeoJSON estatal; se mostrarán los indicadores nacionales.")
                    estado_foco = "Nacional"

                if estado_foco == "Nacional":
                    df_home_foco = df_home.copy()
                    etiqueta_foco = "Nacional"
                else:
                    df_home_foco = df_home[
                        df_home["estado"].apply(_home_normalizar_estado)
                        == _home_normalizar_estado(estado_foco)
                    ].copy()
                    etiqueta_foco = estado_foco

                df_home_anual_foco = agregar_siacon(df_home_foco, ["anio"]).sort_values("anio")
                df_home_anual_foco["anio"] = pd.to_numeric(
                    df_home_anual_foco["anio"], errors="coerce"
                )
                df_home_anual_foco = df_home_anual_foco.dropna(subset=["anio"])
                if df_home_anual_foco.empty:
                    st.warning(
                        f"No hay registros de SIACON para {etiqueta_foco} en el periodo seleccionado. "
                        "Se muestran los indicadores nacionales como referencia."
                    )
                    df_home_foco = df_home.copy()
                    df_home_anual_foco = df_home_anual.copy()
                    etiqueta_foco = f"Nacional (sin datos para {estado_foco})"
                ultimo = df_home_anual_foco.iloc[-1]
                anio_ultimo = int(ultimo["anio"])
                st.caption(f"Indicadores correspondientes a: **{etiqueta_foco} · {anio_ultimo}**")

                def _home_numero(valor, decimales=1):
                    try:
                        numero = float(valor)
                        return f"{numero:,.{decimales}f}" if np.isfinite(numero) else "Sin dato"
                    except (TypeError, ValueError):
                        return "Sin dato"

                def _home_compacto(valor, unidad):
                    try:
                        numero = float(valor)
                        if not np.isfinite(numero):
                            return "Sin dato"
                        if abs(numero) >= 1_000_000:
                            return f"{numero / 1_000_000:,.2f} M {unidad}"
                        if abs(numero) >= 1_000:
                            return f"{numero / 1_000:,.1f} mil {unidad}"
                        return f"{numero:,.1f} {unidad}"
                    except (TypeError, ValueError):
                        return "Sin dato"

                st.caption(f"Último año con registros dentro del periodo: **{anio_ultimo}**")
                k1, k2, k3, k4 = st.columns(4)
                k1.metric("Producción", _home_compacto(ultimo.get("volumenproduccion"), "ton"))
                k2.metric("Superficie cosechada", _home_compacto(ultimo.get("cosechada"), "ha"))
                k3.metric("Rendimiento", f"{_home_numero(ultimo.get('Rendimiento'), 2)} ton/ha")
                k4.metric(
                    "Valor de producción",
                    (f"${float(ultimo['valorproduccion']) / 1_000_000:,.2f} mil millones"
                     if pd.notna(ultimo.get("valorproduccion")) else "Sin dato"),
                )

                st.markdown("#### Evolución nacional")
                graf1, graf2 = st.columns(2)
                with graf1:
                    fig_prod_home = px.line(
                        df_home_anual_foco, x="anio", y="volumenproduccion", markers=True,
                        title="Producción agrícola", labels={"anio": "Año", "volumenproduccion": "Toneladas"},
                        template="plotly_dark",
                    )
                    fig_prod_home.update_traces(line=dict(color="#2dd4bf", width=3), marker=dict(size=7))
                    fig_prod_home.update_layout(
                        margin=dict(l=14, r=14, t=55, b=12), height=340,
                        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                        font=dict(family="Inter, Segoe UI, sans-serif", color="#cbd5e1"),
                        xaxis=dict(showgrid=False, zeroline=False),
                        yaxis=dict(showgrid=True, gridcolor="rgba(148,163,184,.16)", zeroline=False),
                    )
                    st.plotly_chart(fig_prod_home, width="stretch", key="home_grafica_produccion")
                with graf2:
                    fig_sup_home = px.line(
                        df_home_anual_foco, x="anio", y="cosechada", markers=True,
                        title="Superficie cosechada", labels={"anio": "Año", "cosechada": "Hectáreas"},
                        template="plotly_dark",
                    )
                    fig_sup_home.update_traces(line=dict(color="#fbbf24", width=3), marker=dict(size=7))
                    fig_sup_home.update_layout(
                        margin=dict(l=14, r=14, t=55, b=12), height=340,
                        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                        font=dict(family="Inter, Segoe UI, sans-serif", color="#cbd5e1"),
                        xaxis=dict(showgrid=False, zeroline=False),
                        yaxis=dict(showgrid=True, gridcolor="rgba(148,163,184,.16)", zeroline=False),
                    )
                    st.plotly_chart(fig_sup_home, width="stretch", key="home_grafica_superficie")

                df_ultimo = df_home_foco[df_home_foco["anio"] == anio_ultimo]
                if estado_foco == "Nacional" and not df_ultimo.empty and "estado" in df_ultimo.columns:
                    top_estados = agregar_siacon(df_ultimo, ["estado"])
                    top_estados = top_estados.sort_values("volumenproduccion", ascending=False).head(5)
                    st.markdown(f"#### Cinco estados con mayor producción · {anio_ultimo}")
                    if not top_estados.empty:
                        fig_top_home = px.bar(
                            top_estados.sort_values("volumenproduccion"),
                            x="volumenproduccion", y="estado", orientation="h",
                            labels={"volumenproduccion": "Toneladas", "estado": "Estado"},
                            template="plotly_dark",
                        )
                        fig_top_home.update_layout(
                            margin=dict(l=10, r=10, t=15, b=10), height=300,
                            yaxis_title=None,
                        )
                        st.plotly_chart(fig_top_home, width="stretch", key="home_top_estados")

                with st.expander("Ver tabla anual del resumen"):
                    columnas_home = [
                        c for c in ["anio", "volumenproduccion", "sembrada", "cosechada",
                                    "siniestrada", "Rendimiento", "valorproduccion"]
                        if c in df_home_anual.columns
                    ]
                    tabla_home = df_home_anual_foco[columnas_home].rename(columns={
                        "anio": "Año", "volumenproduccion": "Producción (ton)",
                        "sembrada": "Superficie sembrada (ha)", "cosechada": "Superficie cosechada (ha)",
                        "siniestrada": "Superficie siniestrada (ha)", "Rendimiento": "Rendimiento (ton/ha)",
                        "valorproduccion": "Valor de producción (miles de pesos)",
                    })
                    st.dataframe(tabla_home, hide_index=True, width="stretch")
            else:
                st.info("No hay valores anuales válidos para presentar en el resumen.")
    else:
        st.info("El resumen ejecutivo aún no se ha generado. Selecciona un periodo y pulsa el botón para consultar SIACON.")

    st.divider()
    st.markdown("### Explora los módulos")
    accesos = [
        ("🌱", "Producción agrícola", "Cierres históricos, indicadores, mapas estatales y municipales.", "Producción agrícola", "Cierre SIACON y mapas"),
        ("🌾", "Avance agrícola", "Seguimiento de siembras y cosechas por periodo y territorio.", "Producción agrícola", "Avance de siembras y cosechas"),
        ("💲", "Precios agropecuarios", "Consulta de precios y comportamiento de mercados (SNIIM).", "Mercados y comercio", "Precios agropecuarios (SNIIM)"),
        ("🌎", "Comercio exterior", "Consulta de balanza comercial agroalimentaria.", "Mercados y comercio", "Balanza comercial agroalimentaria"),
        ("🐛", "Sanidad agroalimentaria", "Monitor de riesgos y alertas fitosanitarias.", "Sanidad agroalimentaria", "Monitor fitosanitario"),
        ("📊", "Mapas y reportes", "Herramientas de análisis, mapas y exportación de resultados SIACON.", "Herramientas y consultas", "Mapas y reportes SIACON"),
    ]
    for fila in range(0, len(accesos), 3):
        cols = st.columns(3)
        for col, item in zip(cols, accesos[fila:fila + 3]):
            emoji, titulo, descripcion, destino, destino_modulo = item
            with col:
                st.markdown(
                    f"""
                    <div class="siacon-module-card">
                      <div class="siacon-module-icon">{emoji}</div>
                      <div class="siacon-module-title">{titulo}</div>
                      <div class="siacon-module-description">{descripcion}</div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
                st.button(
                    "Abrir módulo",
                    key=f"home_{fila}_{titulo}",
                    use_container_width=True,
                    on_click=_navegar_desde_inicio,
                    args=(destino, destino_modulo),
                )

    st.caption(
        "Fuentes adicionales disponibles en sus respectivos módulos: avance agrícola, SNIIM, "
        "balanza comercial y monitor fitosanitario. Sus periodos y coberturas se consultan por separado."
    )
    st.stop()

modulos_disponibles = DOMINIOS[categoria_activa]
if len(modulos_disponibles) > 1:
    etiquetas_modulos = [x[0] for x in modulos_disponibles]
    modulo_elegido = st.selectbox(
        "Selecciona un módulo",
        etiquetas_modulos,
        key=f"nav_modulo_{categoria_activa}",
        label_visibility="collapsed",
    )
    modulo_activo = dict(modulos_disponibles)[modulo_elegido]
elif modulos_disponibles:
    modulo_activo = modulos_disponibles[0][1]
else:
    modulo_activo = "🌱 SIACON: Cierre y Mapas"

st.caption(f"Área: **{categoria_activa}**  ·  Módulo: **{modulo_activo}**")
st.divider()

if modulo_activo == "🌱 SIACON: Cierre y Mapas":
    (
        lista_estados,
        lista_cultivos,
        lista_variedades,
        lista_ciclos_db,
        lista_modalidades_db,
        mapa_cultivo_variedades,
    ) = cargar_catalogos_siacon()

pmr_siacon_referencia = st.session_state.get("pmr_siacon_referencia")

if modulo_activo == "🌱 SIACON: Cierre y Mapas":
    # -----------------------------------------------------------------------------
    # 3. SECCIÓN 1: PARÁMETROS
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
                vars_filtradas = [v for v in lista_variedades if busq_vg.strip().lower() in v.lower()] if busq_vg.strip() else lista_variedades
                sel_vg = set(st.session_state["variedades_globales_checked"])
                with st.container(height=240):
                    for v_item in vars_filtradas:
                        if st.checkbox(v_item, value=(v_item in sel_vg), key=f"chk_vg_{v_item}"):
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
                vars_filtradas = [v for v in opciones_var if busq_vu.strip().lower() in v.lower()] if busq_vu.strip() else opciones_var
                with st.container(height=240):
                    for v_item in vars_filtradas:
                        if st.checkbox(v_item, value=(v_item in sel_u), key=f"chk_v_{cultivo_unico}_{v_item}"):
                            sel_u.add(v_item)
                        else:
                            sel_u.discard(v_item)
                st.session_state["variedades_checked_map"][cultivo_unico] = sorted(sel_u)
            variedades_por_cultivo[cultivo_unico] = st.session_state["variedades_checked_map"][cultivo_unico]
            if variedades_por_cultivo[cultivo_unico]:
                st.caption(f"Variedades: {', '.join(variedades_por_cultivo[cultivo_unico][:3])}")
        else:
            st.text_input("Variedades múltiples", value=f"Configura abajo ({len(cultivos_seleccionados)} cultivos)", disabled=True, label_visibility="collapsed")

    with c3:
        st.markdown("<div class='param-label'>📍 ESTADO</div>", unsafe_allow_html=True)
        estado_input = st.selectbox("ESTADO", lista_estados, label_visibility="collapsed")

    with c4:
        st.markdown("<div class='param-label'>🏘️ MUNICIPIO</div>", unsafe_allow_html=True)
        municipio_input = st.text_input("MUNICIPIO", placeholder="Ej: Ahome, Guasave...", label_visibility="collapsed")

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
                            vars_f = [v for v in opciones_var if busq_vm.strip().lower() in v.lower()] if busq_vm.strip() else opciones_var
                            with st.container(height=200):
                                for v_item in vars_f:
                                    if st.checkbox(v_item, value=(v_item in sel_m), key=f"chk_v_{cult}_{v_item}"):
                                        sel_m.add(v_item)
                                    else:
                                        sel_m.discard(v_item)
                            st.session_state["variedades_checked_map"][cult] = sorted(sel_m)
                        variedades_por_cultivo[cult] = st.session_state["variedades_checked_map"][cult]
                    else:
                        variedades_por_cultivo[cult] = []
                        st.text_input(f"Variedades de {cult}", value="Sin variedades registradas", disabled=True, key=f"var_none_{cult}")

    c5, c6, c7, c8 = st.columns(4)
    with c5:
        ciclos = st.multiselect("🌤️ CICLO", lista_ciclos_db, default=[])
    with c6:
        modalidades = st.multiselect("💧 MODALIDAD", lista_modalidades_db, default=[])
    with c7:
        metricas_seleccionadas = st.multiselect("📊 MÉTRICA(S) [1 o 2 recomendadas]", list(COLUMNAS_METRICAS.keys()), default=["Producción"])
    with c8:
        anios = st.slider("📅 RANGO DE AÑOS", 2003, 2025, (2018, 2025))

    grupo_cultivos_sel = st.selectbox("🧺 GRUPO / CLASIFICACIÓN DE CULTIVOS", GRUPOS_CULTIVOS_OPCIONES, index=0, key="filtro_grupo_cultivos")

    st.markdown("---")

    datos_disponibles = False
    df = pd.DataFrame()
    pmr_siacon_referencia = None

    # -----------------------------------------------------------------------------
    # 4. CAPA DE VISUALIZACIÓN INMEDIATA (DASHBOARD SIACON PONDERADO)
    # -----------------------------------------------------------------------------
    if not metricas_seleccionadas:
        st.warning("⚠️ Selecciona al menos una métrica para visualizar los datos.")
    elif len(metricas_seleccionadas) > 2:
        st.warning("⚠️ Para una mejor visualización, se recomienda seleccionar un máximo de 2 métricas simultáneas.")
    else:
        try:
            df_raw = consultar_siacon(
                anios=anios,
                grupo_cultivos_sel=grupo_cultivos_sel,
                cultivos_seleccionados=cultivos_seleccionados,
                variedades_por_cultivo=variedades_por_cultivo,
                variedades_globales=variedades_globales,
                estado_input=estado_input,
                municipio_input=municipio_input,
                ciclos=ciclos,
                modalidades=modalidades,
            )

            if not df_raw.empty:
                datos_disponibles = True
                df = calcular_metricas_ponderadas(df_raw)
                cols_to_plot = list(metricas_seleccionadas)
                ultimo_anio = int(df["anio"].max())
                anios_disp_todos = sorted([int(a) for a in df["anio"].dropna().unique().tolist()])

                # Guardar Precio Medio Rural ponderado del último año ($/kg) para cruce con SNIIM
                df_ult_ref = agregar_siacon(df[df["anio"] == ultimo_anio], ["anio"])
                if not df_ult_ref.empty and df_ult_ref["Precio medio rural"].iloc[0] > 0:
                    pmr_siacon_referencia = {
                        "anio": ultimo_anio,
                        "pmr_ton": float(df_ult_ref["Precio medio rural"].iloc[0]),
                        "pmr_kg": float(df_ult_ref["Precio medio rural"].iloc[0]) / 1000.0,
                        "cultivos": cultivos_seleccionados,
                    }
                    st.session_state["pmr_siacon_referencia"] = pmr_siacon_referencia

                # -----------------------------------------------------------------
                # EVOLUCIÓN TEMPORAL CON DESGLOSE SANKEY
                # -----------------------------------------------------------------
                g_col1, g_col2 = st.columns([2.2, 1])

                with g_col1:
                    st.markdown("### 📈 Evolución Temporal con Desglose Sankey por Año")

                    opt_c1, opt_c2, opt_c3 = st.columns([1.1, 1.1, 1.3])
                    with opt_c1:
                        tipo_grafico_ev = st.selectbox("📊 Tipo de gráfico", ["Líneas", "Barras", "Área"], key="ev_tipo_grafico")
                    with opt_c2:
                        st.write("")
                        mostrar_tendencia = st.checkbox("📉 Mostrar línea de tendencia", value=False, key="ev_mostrar_tendencia")
                    with opt_c3:
                        st.write("")
                        activar_sankey_ev = st.checkbox("🔀 Activar desglose Sankey", value=False, key="ev_activar_sankey")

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

                    df_plot_line = agregar_siacon(df, ["anio"]).sort_values("anio")
                    metrica_main = cols_to_plot[0]
                    unidad_main = UNIDADES_METRICAS.get(metrica_main, "")

                    tiene_sankey_v = activar_sankey_ev and (len(anios_sankey_sel) > 0)
                    y_domain_line = [0.0, 0.36] if tiene_sankey_v else [0.0, 1.0]

                    fig_line = go.Figure()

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

                    if mostrar_tendencia and len(df_plot_line) >= 2:
                        x_num = df_plot_line["anio"].astype(float).values
                        y_num = df_plot_line[metrica_main].astype(float).values
                        slope, intercept = np.polyfit(x_num, y_num, 1)
                        fig_line.add_trace(
                            go.Scatter(
                                x=df_plot_line["anio"],
                                y=slope * x_num + intercept,
                                name=f"Tendencia ({metrica_main})",
                                mode="lines",
                                line=dict(color="#ef4444", width=2.2, dash="dash"),
                                hovertemplate="Año %{x}<br>Tendencia: %{y:,.2f} " + unidad_main + "<extra></extra>",
                            )
                        )
                        if len(cols_to_plot) == 2:
                            y_num2 = df_plot_line[cols_to_plot[1]].astype(float).values
                            slope2, intercept2 = np.polyfit(x_num, y_num2, 1)
                            fig_line.add_trace(
                                go.Scatter(
                                    x=df_plot_line["anio"],
                                    y=slope2 * x_num + intercept2,
                                    name=f"Tendencia ({cols_to_plot[1]})",
                                    mode="lines",
                                    yaxis="y2",
                                    line=dict(color="#38bdf8", width=2, dash="dot"),
                                    hovertemplate="Año %{x}<br>Tendencia: %{y:,.2f}<extra></extra>",
                                )
                            )

                    x_min = float(df_plot_line["anio"].min()) - 0.65
                    x_max = float(df_plot_line["anio"].max()) + 0.65
                    y_vals = df_plot_line[metrica_main].astype(float)
                    y_min_v, y_max_v = float(y_vals.min()), float(y_vals.max())
                    y_pad = (y_max_v - y_min_v) * 0.15 if y_max_v > y_min_v else max(abs(y_max_v) * 0.15, 1.0)
                    if tipo_grafico_ev in ("Barras", "Área"):
                        y_range_low, y_range_high = min(0.0, y_min_v), y_max_v + y_pad
                    else:
                        y_range_low, y_range_high = y_min_v - y_pad, y_max_v + y_pad

                    cultivos_en_df = [c for c in df["cultivo"].dropna().unique().tolist() if c != "Sin cultivo"]
                    es_entrelazado_estados = (len(anios_sankey_sel) == 2) and (len(cultivos_en_df) == 1)

                    if tiene_sankey_v and es_entrelazado_estados:
                        yr1, yr2 = sorted(anios_sankey_sel)
                        cultivo_unico_lbl = cultivos_en_df[0]
                        df_2y = df[(df["anio"].isin([yr1, yr2])) & (~df["estado"].isin(["Nacional", "General"]))].copy()
                        if not df_2y.empty:
                            df_2y_agg = agregar_siacon(df_2y, ["estado", "anio"])
                            piv_est = df_2y_agg.pivot_table(index="estado", columns="anio", values=metrica_main, aggfunc="first", fill_value=0.0).reset_index()
                            for y_chk in (yr1, yr2):
                                if y_chk not in piv_est.columns:
                                    piv_est[y_chk] = 0.0
                            piv_est["total_ref"] = piv_est[yr1] + piv_est[yr2]
                            piv_est = piv_est[piv_est["total_ref"] > 0].sort_values("total_ref", ascending=False).head(top_n_est_sk)

                            if not piv_est.empty:
                                x_norm_1 = (float(yr1) - x_min) / (x_max - x_min)
                                x_norm_2 = (float(yr2) - x_min) / (x_max - x_min)
                                x0_ent = max(0.02, min(x_norm_1, x_norm_2) - 0.06)
                                x1_ent = min(0.98, max(x_norm_1, x_norm_2) + 0.06)
                                if (x1_ent - x0_ent) < 0.38:
                                    mid_x = (x0_ent + x1_ent) / 2.0
                                    x0_ent, x1_ent = max(0.02, mid_x - 0.22), min(0.98, mid_x + 0.22)

                                n_est_ent = len(piv_est)
                                nodos_e = [f"{cultivo_unico_lbl} {yr1}"]
                                colores_e = ["#3b82f6"]
                                src_e, tgt_e, val_e, lcol_e = [], [], [], []

                                for idx_i, (_, r_e) in enumerate(piv_est.iterrows(), start=1):
                                    est_nom, v1 = str(r_e["estado"]), float(r_e[yr1])
                                    nodos_e.append(f"{est_nom} ({yr1})")
                                    colores_e.append(PALETAS_SANKEY["E"][(idx_i - 1) % len(PALETAS_SANKEY["E"])])
                                    if v1 > 0:
                                        src_e.append(0)
                                        tgt_e.append(idx_i)
                                        val_e.append(v1)
                                        lcol_e.append(hex_to_rgba(PALETAS_SANKEY["E"][(idx_i - 1) % len(PALETAS_SANKEY["E"])], 0.35))

                                for idx_i, (_, r_e) in enumerate(piv_est.iterrows(), start=1):
                                    est_nom, v1, v2 = str(r_e["estado"]), float(r_e[yr1]), float(r_e[yr2])
                                    if v1 > 0:
                                        pct = ((v2 - v1) / v1) * 100.0
                                        lbl_2 = f"{est_nom} ({'+' if pct >= 0 else ''}{pct:.1f}%)"
                                        color_var = "#22c55e" if pct >= 0 else "#ef4444"
                                    else:
                                        lbl_2, color_var = f"{est_nom} (Nuevo)", "#22c55e"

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
                                    v1, v2 = float(r_e[yr1]), float(r_e[yr2])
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
                                            pad=12, thickness=16,
                                            line=dict(color="#0b1325", width=0.8),
                                            label=nodos_e, color=colores_e,
                                            hovertemplate="%{label}<br>%{value:,.2f} " + unidad_main + "<extra></extra>",
                                        ),
                                        link=dict(
                                            source=src_e, target=tgt_e, value=val_e, color=lcol_e,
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
                            df_y = df_y[(~df_y["estado"].isin(["Nacional", "General"])) & (~df_y["municipio"].isin(["General", "Nacional"]))]
                            if df_y.empty:
                                continue

                            top_e = agregar_siacon(df_y, ["estado"]).sort_values(metrica_main, ascending=False).head(top_n_est_sk)
                            df_y = df_y[df_y["estado"].isin(set(top_e["estado"].tolist()))].copy()

                            if orden_sankey != "Estado → Cultivo → Variedad":
                                top_m = agregar_siacon(df_y, ["estado", "municipio"]).sort_values(metrica_main, ascending=False).head(top_n_mun_sk)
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
                                    agregar_siacon(df_y, [nivs_v[i], nivs_v[i + 1]])[[nivs_v[i], nivs_v[i + 1], metrica_main]]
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
                                        pad=8, thickness=12, line=dict(color="#0b1325", width=0.6),
                                        label=lbl_v, color=col_v,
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
                        xaxis=dict(title=dict(text="Año", font=dict(color="#ffffff", size=12)), tickfont=dict(color="#ffffff", size=11), showgrid=False, zeroline=False, dtick=1, range=[x_min, x_max]),
                        yaxis=dict(title=dict(text=f"<b>{metrica_main}</b>", font=dict(color="#ffffff", size=12)), tickfont=dict(color="#ffffff", size=11), showgrid=False, zeroline=False, domain=y_domain_line, range=[y_range_low, y_range_high]),
                        margin=dict(l=20, r=20, t=30, b=20),
                        height=680 if tiene_sankey_v else 450,
                    )
                    if len(cols_to_plot) == 2:
                        layout_kwargs["yaxis2"] = dict(
                            title=dict(text=f"<b>{cols_to_plot[1]}</b>", font=dict(color="#00ACC1", size=12)),
                            tickfont=dict(color="#00ACC1", size=11),
                            overlaying="y", side="right", showgrid=False, zeroline=False,
                        )

                    fig_line.update_layout(**layout_kwargs)
                    st.plotly_chart(fig_line, use_container_width=True, theme=None, config=PLOTLY_PNG_CONFIG_CHART)

                with g_col2:
                    for metrica_activa in cols_to_plot:
                        unidad = UNIDADES_METRICAS.get(metrica_activa, "")
                        st.markdown(f"### 📊 Top {metrica_activa} ({unidad}) - {ultimo_anio}")

                        df_last = df[df["anio"] == ultimo_anio]
                        agrupacion = "municipio" if estado_input != "Todos" else "estado"
                        df_bar = agregar_siacon(df_last, [agrupacion]).sort_values(metrica_activa, ascending=False).head(10)

                        escala_top = [[0.00, "#86cfa5"], [0.50, "#269b63"], [1.00, "#f2c14e"]]
                        max_bar = float(df_bar[metrica_activa].max()) if not df_bar.empty else 0.0
                        fig_bar = px.bar(
                            df_bar, x=metrica_activa, y=agrupacion, orientation="h",
                            color=metrica_activa, color_continuous_scale=escala_top,
                            range_color=(0, max_bar if max_bar > 0 else 1), text=metrica_activa,
                        )
                        fig_bar.update_traces(
                            texttemplate="%{text:,.2f}", textposition="outside",
                            textfont=dict(color="#ffffff", size=12), cliponaxis=False,
                            marker_line_width=0, hovertemplate="%{y}<br>%{x:,.2f}<extra></extra>",
                        )
                        fig_bar.update_layout(
                            template="plotly_dark", plot_bgcolor="#0b1325", paper_bgcolor="#0b1325",
                            font=dict(color="#ffffff"), hoverlabel=dict(bgcolor="#1e293b", font=dict(color="#ffffff")),
                            xaxis=dict(title="", tickfont=dict(color="#ffffff"), showgrid=False, zeroline=False),
                            yaxis=dict(title="", autorange="reversed", tickfont=dict(color="#ffffff", size=12), showgrid=False, zeroline=False),
                            showlegend=False, coloraxis_showscale=False,
                            margin=dict(l=10, r=95, t=15, b=20),
                            height=320 if len(cols_to_plot) > 1 else 560,
                        )
                        st.plotly_chart(fig_bar, use_container_width=True, theme=None, config=PLOTLY_PNG_CONFIG_CHART)

                # -----------------------------------------------------------------
                # SANKEY ENTRELAZADO DE VARIACIÓN (2 AÑOS)
                # -----------------------------------------------------------------
                st.markdown("### ⚖️ Entrelazado de Variación entre 2 Años (Sankey Comparativo)")
                if len(anios_disp_todos) >= 2:
                    anios_sel_ord = sorted(anios_sankey_sel) if len(anios_sankey_sel) == 2 else [anios_disp_todos[0], anios_disp_todos[-1]]
                    cmp_c1, cmp_c2, cmp_c3, cmp_c4 = st.columns(4)
                    with cmp_c1:
                        anio_cmp_1 = st.selectbox("📅 Año inicial", anios_disp_todos, index=anios_disp_todos.index(anios_sel_ord[0]), key="sankey_cmp_a1")
                    with cmp_c2:
                        anio_cmp_2 = st.selectbox("📅 Año final", anios_disp_todos, index=anios_disp_todos.index(anios_sel_ord[1]), key="sankey_cmp_a2")
                    with cmp_c3:
                        var_cmp_sel = st.selectbox("🔎 Variable a entrelazar", ["Estado", "Cultivo", "Variedad", "Municipio"], key="sankey_cmp_var")
                    with cmp_c4:
                        top_n_cmp = st.slider("🏆 Top elementos", min_value=3, max_value=20, value=10, step=1, key="sankey_cmp_top")

                    if anio_cmp_1 == anio_cmp_2:
                        st.info("Selecciona dos años distintos para visualizar el entrelazado de variación.")
                    else:
                        col_dim_cmp = var_cmp_sel.lower()
                        for metrica_cmp in cols_to_plot:
                            unidad_cmp = UNIDADES_METRICAS.get(metrica_cmp, "")
                            df_c = df[df["anio"].isin([anio_cmp_1, anio_cmp_2])].copy()
                            df_c = df_c[~df_c[col_dim_cmp].isin(["Nacional", "General"])]
                            df_c["entidad_cmp"] = (
                                df_c["municipio"].astype(str) + " (" + df_c["estado"].astype(str).str[:3] + ".)"
                                if col_dim_cmp == "municipio"
                                else df_c[col_dim_cmp].astype(str)
                            )
                            df_c_agg = agregar_siacon(df_c, ["entidad_cmp", "anio"])
                            piv_c = df_c_agg.pivot_table(index="entidad_cmp", columns="anio", values=metrica_cmp, aggfunc="first", fill_value=0.0).reset_index()
                            for y_chk in (anio_cmp_1, anio_cmp_2):
                                if y_chk not in piv_c.columns:
                                    piv_c[y_chk] = 0.0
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
                                    lbl_ent = f"{r_c['entidad_cmp']} ({'+' if pct >= 0 else ''}{pct:.1f}%)"
                                    color_ent = "#22c55e" if pct >= 0 else "#ef4444"
                                else:
                                    lbl_ent, color_ent = f"{r_c['entidad_cmp']} (Nuevo)", "#22c55e"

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
                                            pad=16, thickness=20, line=dict(color="#0b1325", width=1.0),
                                            label=nodos_cmp, color=colores_nodos_cmp,
                                            hovertemplate="%{label}<br>%{value:,.2f} " + unidad_cmp + "<extra></extra>",
                                        ),
                                        link=dict(
                                            source=sources_cmp, target=targets_cmp, value=values_cmp, color=colores_links_cmp,
                                            hovertemplate="%{source.label} → %{target.label}<br>%{value:,.2f} " + unidad_cmp + "<extra></extra>",
                                        ),
                                    )
                                ]
                            )
                            fig_cmp.update_layout(
                                title=dict(text=f"Variación {anio_cmp_1} vs {anio_cmp_2} por {var_cmp_sel} — {metrica_cmp} ({unidad_cmp})", font=dict(color="#ffffff", size=16)),
                                font=dict(color="#ffffff", size=12), paper_bgcolor="#0b1325", plot_bgcolor="#0b1325",
                                margin=dict(l=15, r=15, t=48, b=15), height=460,
                            )
                            st.plotly_chart(fig_cmp, use_container_width=True, theme=None, config=PLOTLY_PNG_CONFIG_CHART, key=f"sankey_cmp_{metrica_cmp}")
                else:
                    st.info("Amplía el rango de años en la Sección 1 para comparar al menos 2 años.")

                # -----------------------------------------------------------------
                # FLUJO DE DISTRIBUCIÓN (SANKEY INTERACTIVO)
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
                    df_sk_base, sufijo_anio_sk = df.copy(), f"{anios[0]}-{anios[1]}"
                elif anio_sankey_sel_flujo.startswith("Último año"):
                    df_sk_base, sufijo_anio_sk = df[df["anio"] == ultimo_anio].copy(), str(int(ultimo_anio))
                else:
                    anio_elegido_sk = int(anio_sankey_sel_flujo)
                    df_sk_base, sufijo_anio_sk = df[df["anio"] == anio_elegido_sk].copy(), str(anio_elegido_sk)

                with sk_c2:
                    orden_sankey_flujo = st.selectbox("🔄 Orden del flujo", list(FLUJOS_SANKEY_CONFIG.keys()), key="sankey_orden_flujo_completo")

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
                    sel_var_foco = st.selectbox("🔍 Enfocar Variedad", ["Todas"] + vars_disp_sk, index=idx_var, key="sankey_sel_var_foco")
                    st.session_state["sankey_focus_var"] = None if sel_var_foco == "Todas" else sel_var_foco
                with fk_c2:
                    idx_est = (ests_disp_sk.index(st.session_state["sankey_focus_est"]) + 1) if st.session_state["sankey_focus_est"] in ests_disp_sk else 0
                    sel_est_foco = st.selectbox("🔍 Enfocar Estado", ["Todos"] + ests_disp_sk, index=idx_est, key="sankey_sel_est_foco")
                    st.session_state["sankey_focus_est"] = None if sel_est_foco == "Todos" else sel_est_foco
                with fk_c3:
                    st.write("")
                    if st.button("🔄 Restablecer vista", key="btn_reset_sankey", use_container_width=True):
                        st.session_state["sankey_focus_var"] = None
                        st.session_state["sankey_focus_est"] = None
                        st.rerun()

                for metrica_activa in cols_to_plot:
                    unidad = UNIDADES_METRICAS.get(metrica_activa, "")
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
                        df_m = _filtrar_top_dim(df_m, dim_lim, val_lim, metrica_activa)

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
                            agregar_siacon(df_m, [col_src, col_tgt])[[col_src, col_tgt, metrica_activa]]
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

                    x_dom_0, x_dom_1, y_dom_0, y_dom_1 = 0.20, 0.80, 0.04, 0.90
                    node_x_pos, node_y_pos, node_labels_plot, anotaciones_ext = [], [], [], []
                    nombres_nivel = {"C": "Cultivo", "V": "Variedad", "E": "Estado", "M": "Municipio"}

                    for col_i, pref_col in enumerate(prefijos_orden):
                        x_col_rel = 0.001 if col_i == 0 else (0.999 if col_i == n_cols_sk - 1 else col_i / (n_cols_sk - 1))
                        anotaciones_ext.append(
                            dict(
                                x=x_dom_0 + x_col_rel * (x_dom_1 - x_dom_0), y=0.96, xref="paper", yref="paper",
                                text=f"<b>{nombres_nivel.get(pref_col, '')}</b>", showarrow=False, xanchor="center",
                                font=dict(color="#d4af37", size=12),
                            )
                        )

                    for n in nodos_unicos:
                        pref_n, etiq_n = n.split("|", 1)
                        col_i = prefijos_orden.index(pref_n)
                        lista_col = nodos_por_col[pref_n]
                        pos_i, n_en_col = lista_col.index(n), len(lista_col)
                        x_rel = 0.001 if col_i == 0 else (0.999 if col_i == n_cols_sk - 1 else col_i / (n_cols_sk - 1))
                        y_rel = 0.5 if n_en_col == 1 else (0.04 + 0.92 * (pos_i / (n_en_col - 1)))
                        node_x_pos.append(x_rel)
                        node_y_pos.append(y_rel)
                        y_paper = y_dom_1 - y_rel * (y_dom_1 - y_dom_0)

                        if col_i == 0:
                            node_labels_plot.append("")
                            anotaciones_ext.append(dict(x=x_dom_0 - 0.015, y=y_paper, xref="paper", yref="paper", text=etiq_n, showarrow=False, xanchor="right", yanchor="middle", font=dict(color="#ffffff", size=11)))
                        elif col_i == n_cols_sk - 1:
                            node_labels_plot.append("")
                            anotaciones_ext.append(dict(x=x_dom_1 + 0.015, y=y_paper, xref="paper", yref="paper", text=etiq_n, showarrow=False, xanchor="left", yanchor="middle", font=dict(color="#ffffff", size=11)))
                        else:
                            node_labels_plot.append(etiq_n)

                    fig_sankey = go.Figure(
                        data=[
                            go.Sankey(
                                arrangement="freeform",
                                domain=dict(x=[x_dom_0, x_dom_1], y=[y_dom_0, y_dom_1]),
                                node=dict(
                                    pad=18, thickness=20, line=dict(color="#0b1325", width=1.0),
                                    label=node_labels_plot, x=node_x_pos, y=node_y_pos,
                                    color=node_colors, customdata=node_labels,
                                    hovertemplate="%{customdata}<br>Total: %{value:,.2f} " + unidad + "<extra></extra>",
                                ),
                                link=dict(
                                    source=[idx_map[s] for s in links_df["src"]],
                                    target=[idx_map[t] for t in links_df["tgt"]],
                                    value=links_df["val"].tolist(), color=link_colors,
                                    hovertemplate="%{source.customdata} → %{target.customdata}<br>%{value:,.2f} " + unidad + "<extra></extra>",
                                ),
                            )
                        ]
                    )
                    fig_sankey.update_layout(
                        title=dict(text=f"Sankey de {metrica_activa} ({unidad}) — {sufijo_anio_sk} ({etiqueta_alcance}{foco_txt})", font=dict(color="#ffffff", size=16)),
                        font=dict(color="#ffffff", size=12), paper_bgcolor="#0b1325", plot_bgcolor="#0b1325",
                        annotations=anotaciones_ext, uirevision=f"sankey_{metrica_activa}_{orden_sankey_flujo}_{sufijo_anio_sk}",
                        margin=dict(l=20, r=20, t=55, b=20), height=540,
                    )
                    st.plotly_chart(fig_sankey, use_container_width=True, theme=None, config=PLOTLY_PNG_CONFIG_CHART, key=f"sankey_chart_flujo_{metrica_activa}")

                # -----------------------------------------------------------------
                # RESUMEN DETALLADO POR VARIABLE, VARIACIÓN ANUAL Y TMAC (CAGR)
                # -----------------------------------------------------------------
                st.markdown("### 📋 Resumen Detallado por Variable, Variación Anual y TMAC")
                df_resumen = agregar_siacon(df, ["anio"]).sort_values("anio")

                cols_metric_cards = st.columns(len(cols_to_plot))
                for idx, m_label in enumerate(cols_to_plot):
                    with cols_metric_cards[idx]:
                        with st.container(border=True):
                            tmac = None
                            if len(df_resumen) >= 2:
                                tmac = calcular_tmac(
                                    float(df_resumen[m_label].iloc[0]),
                                    float(df_resumen[m_label].iloc[-1]),
                                    int(df_resumen["anio"].iloc[-1]) - int(df_resumen["anio"].iloc[0]),
                                )
                            tmac_txt = f" | TMAC: {'+' if tmac >= 0 else ''}{tmac:.2f}%" if tmac is not None else ""
                            st.markdown(f"#### 📊 {m_label.upper()}{tmac_txt}")
                            st.markdown("---")

                            val_anterior = None
                            for _, row in df_resumen.iterrows():
                                val_actual = float(row[m_label])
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
                                st.markdown(
                                    f"""
                                    <div style='display: flex; justify-content: space-between; align-items: center; margin-bottom: 8px; font-size: 14px;'>
                                        <span style='color: #8b9bb4; font-weight: bold;'>Año {anio_actual}:</span>
                                        <div style='text-align: right;'>
                                            <span style='color: #ffffff; font-weight: bold;'>{val_actual:,.2f}</span>{badge}
                                        </div>
                                    </div>
                                    """,
                                    unsafe_allow_html=True,
                                )
            else:
                st.info("No se encontraron registros en la Base de Datos para esta combinación exacta de filtros.")
        except Exception as e:
            event_id = registrar_excepcion("consulta_dashboard_siacon", e, _LOG)
            st.warning(f"No fue posible completar la consulta. Verifica la conexión e inténtalo nuevamente. Código: {event_id}.")

    st.markdown("---")

    # -----------------------------------------------------------------------------
    # 5. SECCIÓN 2: MAPAS Y GENERACIÓN DE INTELIGENCIA
    # -----------------------------------------------------------------------------
    st.markdown("<h4 style='color: #d4af37 !important;'>2. Mapa y Reporte</h4>", unsafe_allow_html=True)
    st.caption("Genera mapas ponderados y análisis agroclimático.")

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

    API_BASE_URL = str(obtener_configuracion(
        "SIACON_API_BASE_URL", "https://siacon-api-2m6lhlkauq-uc.a.run.app"
    )).rstrip("/")
    API_URL = f"{API_BASE_URL}/consulta"
    BASE_FILE_URL = f"{API_BASE_URL}/archivos/"

    st.write("")
    col_btn1, col_btn2 = st.columns(2)
    with col_btn1:
        btn_mapa_rapido = st.button("🗺️ Generar Solo Mapa (Rápido)", type="secondary", use_container_width=True)
    with col_btn2:
        btn_ia_completo = st.button("🚀 Análisis (Excel)", type="primary", use_container_width=True)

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
                    df_mapa_anio = df[df["anio"] == anio_mapa]
                    if df_mapa_anio.empty:
                        st.warning(f"No hay datos registrados para el año {anio_mapa} con estos filtros.")
                        continue

                    for metrica_activa in metricas_seleccionadas:
                        with st.container():
                            unidad = UNIDADES_METRICAS.get(metrica_activa, "")
                            st.markdown(f"<h3 style='text-align: center; color: #e2e8f0; margin-bottom: 20px;'>🗺️ Distribución de {metrica_activa} ({unidad}) - {anio_mapa}</h3>", unsafe_allow_html=True)

                            geojson_usar = geo_estados_data if nivel == "Estatal" else geo_municipios_data
                            columna_df = "estado" if nivel == "Estatal" else "municipio"
                            group_cols = [columna_df, "estado"] if nivel == "Municipal" else [columna_df]

                            df_agrupado = agregar_siacon(df_mapa_anio, group_cols)
                            df_agrupado = df_agrupado[~df_agrupado[columna_df].isin(["Nacional", "General"])]

                            def limpiar_estado(nombre_estado):
                                if not isinstance(nombre_estado, str):
                                    return ""
                                n = "".join(c for c in unicodedata.normalize("NFD", nombre_estado.lower()) if unicodedata.category(c) != "Mn")
                                for orig, rep in [
                                    ("veracruz de ignacio de la llave", "veracruz"),
                                    ("coahuila de zaragoza", "coahuila"),
                                    ("michoacan de ocampo", "michoacan"),
                                    ("estado de mexico", "mexico"),
                                ]:
                                    n = n.replace(orig, rep)
                                return n.strip()

                            if nivel == "Municipal" and "estado" in df_agrupado.columns:
                                df_agrupado["estado_limpio"] = df_agrupado["estado"].apply(limpiar_estado)

                            mapa_estados = {}
                            if nivel == "Municipal" and geo_estados_data:
                                for f_est in geo_estados_data["features"]:
                                    cve = f_est["properties"].get("CVEGEO") or f_est["properties"].get("CVE_ENT")
                                    nom = f_est["properties"].get("NOMGEO") or f_est["properties"].get("NOM_ENT")
                                    if cve and nom:
                                        mapa_estados[cve] = nom

                            geo_records = []
                            for f in geojson_usar["features"]:
                                record = {"id": f["id"], columna_df: f["properties"].get("NOMGEO", "")}
                                if nivel == "Municipal":
                                    cve_ent = f["properties"].get("CVE_ENT") or (f["properties"].get("CVEGEO", "")[:2] if len(f["properties"].get("CVEGEO", "")) >= 2 else None)
                                    estado_geo = mapa_estados.get(cve_ent, "")
                                    record["estado_geo"] = estado_geo
                                    record["estado_limpio"] = limpiar_estado(estado_geo)
                                geo_records.append(record)

                            df_all = pd.DataFrame(geo_records)
                            if nivel == "Municipal" and "estado_limpio" in df_all.columns and "estado_limpio" in df_agrupado.columns:
                                df_plot_map = pd.merge(df_all, df_agrupado, on=[columna_df, "estado_limpio"], how="left").fillna({metrica_activa: 0})
                            else:
                                df_plot_map = pd.merge(df_all, df_agrupado, on=columna_df, how="left").fillna({metrica_activa: 0})

                            valores_positivos = pd.to_numeric(df_plot_map[metrica_activa], errors="coerce").fillna(0)
                            valores_positivos = valores_positivos[valores_positivos > 0]
                            limite_color = max(float(valores_positivos.quantile(0.98)) if not valores_positivos.empty else 1.0, 1e-9)

                            try:
                                fig_mapa = px.choropleth(
                                    df_plot_map, geojson=geojson_usar, locations="id", color=metrica_activa,
                                    color_continuous_scale=[[0.00, "#f1f5f9"], [0.10, "#d9f0a3"], [0.25, "#addd8e"], [0.45, "#78c679"], [0.65, "#41ab5d"], [0.82, "#238443"], [1.00, "#005a32"]],
                                    range_color=(0, limite_color), hover_name=columna_df,
                                    hover_data={metrica_activa: ":,.2f", "id": False, "estado": False},
                                )

                                if nivel == "Municipal":
                                    fig_mapa.update_traces(marker_line_width=0.1, marker_line_color="rgba(255, 255, 255, 0.2)")
                                    estados_nombres = [f["properties"].get("NOMGEO", "") for f in geo_estados_data["features"]]
                                    fig_mapa.add_trace(
                                        go.Choropleth(
                                            geojson=geo_estados_data, locations=estados_nombres, featureidkey="properties.NOMGEO",
                                            z=[0] * len(estados_nombres), colorscale=[[0, "rgba(0,0,0,0)"], [1, "rgba(0,0,0,0)"]],
                                            marker_line_width=1.0, marker_line_color="rgba(30, 41, 59, 0.4)", showscale=False, hoverinfo="skip",
                                        )
                                    )
                                else:
                                    fig_mapa.update_traces(marker_line_width=0.8, marker_line_color="rgba(255, 255, 255, 0.5)")

                                df_top = pd.DataFrame()
                                if tipo_etiqueta != "Ocultar":
                                    df_top = df_plot_map[df_plot_map[metrica_activa] > 0].sort_values(metrica_activa, ascending=False).drop_duplicates(subset=[columna_df]).head(10)
                                    lats, lons, texts = [], [], []
                                    for _, row in df_top.iterrows():
                                        val_num = row[metrica_activa]
                                        nombre_display = f"{row[columna_df]}, {row['estado']}" if nivel == "Municipal" and pd.notna(row.get("estado")) else str(row[columna_df])
                                        txt = f"{nombre_display}: {val_num:,.2f} {unidad}"
                                        for f in geojson_usar["features"]:
                                            if f["id"] == row["id"] and f.get("geometry"):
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
                                                extract_points(f["geometry"].get("coordinates", []))
                                                if all_lons and all_lats:
                                                    lons.append((min(all_lons) + max(all_lons)) / 2)
                                                    lats.append((min(all_lats) + max(all_lats)) / 2)
                                                    texts.append(txt)
                                                break
                                    if lats and lons:
                                        fig_mapa.add_scattergeo(lon=lons, lat=lats, hovertext=texts, mode="markers", marker=dict(size=5, color="#ef4444", line=dict(width=1, color="#ffffff")), name="Top 10")

                                fig_mapa.update_geos(visible=False, projection_type="mercator", lonaxis_range=[-118.5, -86.0], lataxis_range=[14.0, 33.2], bgcolor="rgba(0,0,0,0)")
                                fig_mapa.update_layout(
                                    height=520, margin={"r": 10, "t": 10, "l": 10, "b": 10}, paper_bgcolor="#0b1325", plot_bgcolor="#0b1325", font=dict(color="#ffffff"),
                                    geo=dict(bgcolor="rgba(0,0,0,0)", domain=dict(x=[0.0, 1.0], y=[0.0, 1.0])),
                                    coloraxis_colorbar=dict(title=dict(text=unidad, font=dict(color="#ffffff")), tickfont=dict(color="#ffffff"), len=0.75, thickness=14),
                                )

                                plotly_map_config = {
                                    "displaylogo": False,
                                    "toImageButtonOptions": {"format": "png", "filename": f"mapa_{metrica_activa.lower().replace(' ', '_')}_{anio_mapa}", "height": 900, "width": 1600, "scale": 3},
                                }
                                map_col, table_col = st.columns([4.8, 1.4])
                                with map_col:
                                    st.plotly_chart(fig_mapa, use_container_width=True, theme=None, config=plotly_map_config)
                                    buffer = io.StringIO()
                                    fig_mapa.write_html(buffer, include_plotlyjs="cdn", config=plotly_map_config)
                                    st.download_button(
                                        label=f"⬇️ Descargar Mapa Interactivo de {metrica_activa} ({anio_mapa})",
                                        data=buffer.getvalue().encode("utf-8"),
                                        file_name=f"mapa_{metrica_activa.lower().replace(' ', '_')}_{anio_mapa}.html",
                                        mime="text/html",
                                        key=f"descarga_mapa_{metrica_activa}_{anio_mapa}",
                                        use_container_width=True,
                                    )
                                with table_col:
                                    if tipo_etiqueta != "Ocultar" and not df_top.empty:
                                        st.markdown(f"#### 🏆 Top 10 {columna_df.capitalize()}")
                                        df_top_table = df_top.copy()
                                        if nivel == "Municipal" and "estado" in df_top_table.columns:
                                            df_top_table[columna_df] = df_top_table.apply(lambda r: f"{r[columna_df]}, {r['estado']}" if pd.notna(r.get("estado")) else r[columna_df], axis=1)
                                        df_top_table = df_top_table[[columna_df, metrica_activa]].sort_values(metrica_activa, ascending=False).reset_index(drop=True)
                                        df_top_table.insert(0, "Lugar", [f"#{i}" for i in range(1, len(df_top_table) + 1)])
                                        col_metrica_name = f"{metrica_activa}\n({unidad})"
                                        df_top_table.rename(columns={columna_df: columna_df.capitalize(), metrica_activa: col_metrica_name}, inplace=True)
                                        max_top = max(float(df_top_table[col_metrica_name].max()), 1e-9)
                                        st.dataframe(
                                            df_top_table.style.format({col_metrica_name: "{:,.2f}"}).bar(subset=[col_metrica_name], color="#238443", vmin=0, vmax=max_top),
                                            hide_index=True, use_container_width=True, height=min(420, 36 * (len(df_top_table) + 1)),
                                        )
                            except Exception as e:
                                event_id = registrar_excepcion("renderizado_mapa_geoespacial", e, _LOG)
                                st.error(f"No fue posible renderizar el mapa. Verifica los datos geográficos y filtros. Código: {event_id}.")
                            st.markdown("<br><hr>", unsafe_allow_html=True)

    # ----------------- ANÁLISIS PROFUNDO (CLOUD RUN) -----------------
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
                partes_cv = [f"{c} (variedades: {', '.join(variedades_por_cultivo.get(c, []))})" if variedades_por_cultivo.get(c) else f"{c} (todas las variedades)" for c in cultivos_seleccionados]
                prompt_agente = f"Genera un reporte de {metricas_agente.lower()} para los cultivos y variedades: {'; '.join(partes_cv)}"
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
            prompt_agente += f" {rango_txt}. Nivel requerido para el reporte: {nivel.lower()}. Exporta a excel y devuelve el Análisis Agroclimático textual."

            with st.spinner("🧠 El Agente SIACON está analizando el clima, sequía y generando el reporte..."):
                try:
                    respuesta = requests.post(API_URL, json={"pregunta": prompt_agente}, timeout=900)
                    respuesta.raise_for_status()
                    datos = respuesta.json()
                    if datos.get("ok"):
                        excel_descargas, errores_descarga = [], []
                        for doc in datos.get("archivos", []):
                            if str(doc).lower().endswith(".xlsx"):
                                nombre_doc = str(doc).split("/")[-1]
                                url_doc = f"{BASE_FILE_URL}{quote(str(doc).lstrip('/'), safe='/')}"
                                try:
                                    r_doc = requests.get(url_doc, timeout=120)
                                    if r_doc.status_code == 200 and r_doc.content[:4] == b"PK\x03\x04":
                                        excel_descargas.append({"nombre": nombre_doc, "bytes": r_doc.content})
                                    else:
                                        errores_descarga.append(f"No se pudo validar {nombre_doc} (HTTP {r_doc.status_code}).")
                                except Exception as e_dl:
                                    event_id = registrar_excepcion(f"descarga_reporte:{nombre_doc}", e_dl, _LOG)
                                    errores_descarga.append(f"No se pudo descargar {nombre_doc}. Código: {event_id}.")
                        st.session_state["ia_reporte_cache"] = {"excels": excel_descargas, "errores": errores_descarga, "texto": datos.get("respuesta", "")}
                    else:
                        detalle_agente = str(datos.get("error", "El servicio devolvió una respuesta no satisfactoria."))
                        event_id = registrar_excepcion("respuesta_error_agente", RuntimeError(detalle_agente), _LOG)
                        st.error(f"El servicio de análisis no pudo completar la solicitud. Código: {event_id}.")
                except requests.exceptions.ReadTimeout:
                    st.error("❌ El servidor tardó demasiado en responder (Timeout). Intenta reducir el rango de años.")
                except Exception as e:
                    event_id = registrar_excepcion("conexion_agente_cloud_run", e, _LOG)
                    st.error(f"No fue posible comunicarse con el servicio de análisis. Código de diagnóstico: {event_id}.")

    if st.session_state.get("ia_reporte_cache"):
        cache_ia = st.session_state["ia_reporte_cache"]
        res_col1, res_col2 = st.columns([1, 1.2])
        with res_col1:
            st.markdown("### 📥 Descargar Matrices de Excel")
            for idx_x, item_x in enumerate(cache_ia["excels"]):
                st.download_button(
                    label=f"⬇️ {item_x['nombre']}", data=item_x["bytes"], file_name=item_x["nombre"],
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    use_container_width=True, key=f"dl_excel_ia_{idx_x}_{item_x['nombre']}",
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

elif modulo_activo == "🌾 Avance Siembras y Cosechas":
    # =============================================================================
    # 8. SECCIÓN 5: AVANCE DE SIEMBRAS Y COSECHAS MENSUALES (2018 - 2027)
    # =============================================================================
    st.markdown("---")
    st.markdown(
        "<h4 style='color: #d4af37 !important;'>5. Avance de Siembras y Cosechas Mensuales (2018 – 2027)</h4>",
        unsafe_allow_html=True,
    )

    cats_av = cargar_catalogos_avance()
    if not cats_av:
        st.info("ℹ️ Sube `avance_agricola_mensual.parquet` al bucket `agro-datos` en Supabase Storage para activar este módulo.")
    else:
        MESES_AV = {
            1: "Ene", 2: "Feb", 3: "Mar", 4: "Abr", 5: "May", 6: "Jun",
            7: "Jul", 8: "Ago", 9: "Sep", 10: "Oct", 11: "Nov", 12: "Dic",
        }
        METRICAS_AV_MAP = {
            "Superficie sembrada (ha)": ("sembrada", "sembrada_mes_real", "ha"),
            "Superficie cosechada (ha)": ("cosechada", "cosechada_mes_real", "ha"),
            "Superficie siniestrada (ha)": ("siniestrada", "siniestrada_mes_real", "ha"),
            "Producción (ton)": ("produccion", "produccion_mes_real", "ton"),
        }

        av_f1, av_f2, av_f3, av_f4, av_f5, av_f6 = st.columns([1.2, 1.0, 1.0, 0.9, 0.9, 1.1])
        with av_f1:
            cults_av = cats_av["cultivos"]
            def_cult_av = ["Maíz grano"] if "Maíz grano" in cults_av else cults_av[:1]
            av_cult_sel = st.multiselect("🌾 Cultivo(s)", cults_av, default=def_cult_av, key="av_cult")
        with av_f2:
            av_est_sel = st.selectbox("📍 Estado", cats_av["estados"], key="av_est")

        df_av_f = cargar_avance_agricola(tuple(av_cult_sel), av_est_sel)

        with av_f3:
            muns_av = sorted(df_av_f["municipio"].dropna().astype(str).unique().tolist()) if not df_av_f.empty else []
            av_mun_sel = st.multiselect("🏘️ Municipio(s)", muns_av, default=[], placeholder="Todos...", key="av_mun")
        with av_f4:
            av_ciclo_sel = st.multiselect("🌤️ Ciclo", cats_av["ciclos"], default=[], key="av_ciclo")
        with av_f5:
            av_mod_sel = st.multiselect("💧 Modalidad", cats_av["modalidades"], default=[], key="av_mod")
        with av_f6:
            av_metrica_lbl = st.selectbox("📊 Variable", list(METRICAS_AV_MAP.keys()), key="av_metrica")

        col_acum, col_real, unidad_av = METRICAS_AV_MAP[av_metrica_lbl]
        if av_mun_sel:
            df_av_f = df_av_f[df_av_f["municipio"].isin(av_mun_sel)]
        if av_ciclo_sel:
            df_av_f = df_av_f[df_av_f["ciclo"].isin(av_ciclo_sel)]
        if av_mod_sel:
            df_av_f = df_av_f[df_av_f["modalidad"].isin(av_mod_sel)]

        if df_av_f.empty:
            st.warning("Sin registros de avance agrícola para los filtros seleccionados.")
        else:
            df_av_calc = calcular_avance_mensual_real(df_av_f)

            # Contrato de columnas para el módulo fenológico. Algunas versiones anteriores
            # de analytics.py sólo exponían la columna histórica *_mes_real; no asumir
            # que las columnas nuevas existen sin comprobarlo. Los faltantes permanecen
            # como NaN (nunca como cero) para no inventar superficie sembrada.
            columnas_siembra_feno = (
                "sembrada_mes_real_agricola",
                "sembrada_mes_real_calendario",
            )
            columna_legacy_siembra = "sembrada_mes_real"
            columnas_agregadas = []
            for _col_feno in columnas_siembra_feno:
                if _col_feno not in df_av_calc.columns:
                    # La columna histórica corresponde al calendario agrícola; no
                    # reutilizarla para el calendario ordinario porque cambiaría su significado.
                    if _col_feno == "sembrada_mes_real_agricola" and columna_legacy_siembra in df_av_calc.columns:
                        df_av_calc[_col_feno] = pd.to_numeric(
                            df_av_calc[columna_legacy_siembra], errors="coerce"
                        )
                    else:
                        df_av_calc[_col_feno] = np.nan
                    columnas_agregadas.append(_col_feno)
            if columnas_agregadas and not df_av_calc.empty:
                st.warning(
                    "Se detectó una versión de cálculo sin todas las columnas mensuales "
                    "esperadas. Se conservarán como dato no disponible (sin convertirlo "
                    "a cero). Verifica que app.py y analytics.py pertenezcan a la misma versión."
                )

            # Selector de calendario: Año Agrícola (18 meses) vs Año Ordinario (12 meses)
            tipo_calendario_av = st.radio(
                "🗓️ Tipo de calendario",
                [
                    "🌾 Año Agrícola (18 meses: Oct t-1 → Mar t+1)",
                    "📆 Año Ordinario (12 meses: Ene → Dic)",
                ],
                horizontal=True,
                key="av_tipo_calendario",
            )
            es_agricola = tipo_calendario_av.startswith("🌾")
            # Los acumulados SIAP se reinician por calendario distinto; usar el delta que corresponde.
            col_real = f"{col_acum}_mes_real_agricola" if es_agricola else f"{col_acum}_mes_real_calendario"
            col_anio_av = "anio_agricola" if es_agricola else "anio_reporte"
            etiqueta_anio_av = "Año Agrícola" if es_agricola else "Año Ordinario"

            anios_av_disp = sorted(df_av_calc[col_anio_av].dropna().unique().astype(int).tolist())

            # Selector de modo: Mensual Real vs Acumulado
            av_m1, av_m2, av_m3, av_m4 = st.columns([1.6, 1.0, 1.0, 1.1])
            with av_m1:
                modo_calculo_av = st.radio(
                    "🧮 Tipo de dato mensual",
                    ["📆 Mensual Real (incremento del mes)", "📈 Acumulado al Mes (dato oficial SIAP)"],
                    index=1,
                    horizontal=True,
                    key="av_modo_calculo",
                )
            with av_m2:
                tipo_graf_av = st.selectbox("📊 Tipo de gráfico", ["Líneas", "Barras", "Área"], key="av_tipo_graf")
            with av_m3:
                st.write("")
                mostrar_tend_av = st.checkbox("📉 Tendencia", value=False, key="av_tend")
            with av_m4:
                st.write("")
                activar_sk_av = st.checkbox("🔀 Desglose Sankey", value=False, key="av_sankey_chk")

            col_val_activa = col_real if modo_calculo_av.startswith("📆") else col_acum

            tab_av_ev, tab_av_comp, tab_av_feno = st.tabs([
                f"📈 Evolución Temporal con Desglose Sankey ({etiqueta_anio_av})",
                f"📅 Comparativa Mensual y Acumulado ({etiqueta_anio_av})",
                "🌱 Municipios, Ciclo Productivo y Gantt Fenológico",
            ])

            with tab_av_feno:
                f_c1, f_c2, f_c3 = st.columns([1.0, 1.2, 1.0])
                with f_c1:
                    anio_feno_sel = st.selectbox(f"📅 {etiqueta_anio_av}", sorted(anios_av_disp, reverse=True), key="av_feno_anio")
                with f_c2:
                    col_mes_feno = "mes_idx_agricola" if es_agricola else "mes"
                    meses_feno_disp = sorted([
                        int(m) for m in df_av_calc[col_mes_feno].dropna().unique()
                        if 1 <= int(m) <= (18 if es_agricola else 12)
                    ])
                    if es_agricola:
                        etiqueta_mes_feno = lambda m: f"Mes {m}: {ETIQUETAS_18_MESES.get(m, str(m))}"
                    else:
                        etiqueta_mes_feno = lambda m: f"{MESES_AV.get(m, str(m))}"
                    if not meses_feno_disp:
                        st.info("No hay meses válidos para construir el análisis fenológico con los filtros seleccionados.")
                        mes_feno_sel = None
                    else:
                        mes_feno_sel = st.selectbox(
                            "📆 Mes específico de siembra",
                            options=meses_feno_disp,
                            index=min(len(meses_feno_disp) - 1, 6),
                            format_func=etiqueta_mes_feno,
                            key="av_feno_mes",
                        )
                with f_c3:
                    top_n_mun_feno = st.slider("🏆 Top municipios", 5, 25, 12, 1, key="av_feno_top")

                df_feno_anio = df_av_calc[df_av_calc[col_anio_av] == anio_feno_sel].copy()
                col_sembrada_feno = "sembrada_mes_real_agricola" if es_agricola else "sembrada_mes_real_calendario"

                # Separar registros oficiales, incrementos mensuales calculables y revisiones.
                # Un acumulado positivo no demuestra que toda esa superficie se haya sembrado
                # en el mes; por ello sólo se usa como alternativa claramente identificada.
                if mes_feno_sel is not None:
                    df_mes_sel = df_feno_anio[df_feno_anio[col_mes_feno] == mes_feno_sel].copy()
                else:
                    df_mes_sel = df_feno_anio.iloc[0:0].copy()

                delta_mes_num = pd.to_numeric(df_mes_sel[col_sembrada_feno], errors="coerce") if not df_mes_sel.empty else pd.Series(dtype="float64")
                hay_delta_calculable = bool(delta_mes_num.notna().any())
                df_siem_mes = pd.DataFrame(columns=["estado", "municipio", "sembrada_mes_real"])
                if not df_mes_sel.empty:
                    df_siem_mes = (
                        df_mes_sel[pd.to_numeric(df_mes_sel[col_sembrada_feno], errors="coerce") > 0]
                        .groupby(["estado", "municipio"], observed=True, as_index=False)[col_sembrada_feno]
                        .sum(min_count=1)
                        .sort_values(col_sembrada_feno, ascending=False)
                        .head(top_n_mun_feno)
                        .rename(columns={col_sembrada_feno: "sembrada_mes_real"})
                    )
                df_siem_mes["etiqueta"] = df_siem_mes["municipio"].astype(str) + " (" + df_siem_mes["estado"].astype(str).str[:4] + ".)"

                # Superficie acumulada oficial para los casos en que no existe delta mensual
                # calculable (primer reporte, hueco temporal o revisión del acumulado).
                df_siem_acum = pd.DataFrame(columns=["estado", "municipio", "sembrada_acumulada"])
                if not df_mes_sel.empty and "sembrada" in df_mes_sel.columns:
                    df_siem_acum = (
                        df_mes_sel[pd.to_numeric(df_mes_sel["sembrada"], errors="coerce") > 0]
                        .groupby(["estado", "municipio"], observed=True, as_index=False)["sembrada"]
                        .sum(min_count=1)
                        .sort_values("sembrada", ascending=False)
                        .head(top_n_mun_feno)
                        .rename(columns={"sembrada": "sembrada_acumulada"})
                    )
                    df_siem_acum["etiqueta"] = df_siem_acum["municipio"].astype(str) + " (" + df_siem_acum["estado"].astype(str).str[:4] + ".)"

                g_m1, g_m2 = st.columns(2)
                with g_m1:
                    etiqueta_mes_seleccionado = (ETIQUETAS_18_MESES.get(mes_feno_sel) if es_agricola else MESES_AV.get(mes_feno_sel)) if mes_feno_sel is not None else "el periodo seleccionado"
                    st.markdown(f"#### 🚜 Municipios con siembra en {etiqueta_mes_seleccionado} ({anio_feno_sel})")
                    if not df_siem_mes.empty:
                        fig_hm = px.bar(
                            df_siem_mes, x="sembrada_mes_real", y="etiqueta", color="estado",
                            orientation="h", text_auto=",.0f",
                            labels={"sembrada_mes_real": "Incremento de superficie del mes (ha)", "etiqueta": "Municipio"},
                        )
                        fig_hm.update_layout(
                            template="plotly_dark", plot_bgcolor="#0b1325", paper_bgcolor="#0b1325",
                            yaxis=dict(autorange="reversed"), margin=dict(l=10, r=30, t=20, b=20), height=420,
                        )
                        st.plotly_chart(fig_hm, use_container_width=True, theme=None, config=PLOTLY_PNG_CONFIG_CHART, key="av_mun_siembra_mes")
                        delta_sel_num = pd.to_numeric(df_mes_sel[col_sembrada_feno], errors="coerce")
                        n_mun_delta_calculable = int(df_mes_sel.loc[delta_sel_num.notna(), "municipio"].nunique())
                        n_mun_con_delta_positivo = int(df_mes_sel.loc[delta_sel_num > 0, "municipio"].nunique())
                        n_mun_con_registro = int(df_mes_sel["municipio"].nunique())
                        if n_mun_delta_calculable < n_mun_con_registro or n_mun_con_delta_positivo < n_mun_delta_calculable:
                            st.caption(
                                f"Incremento mensual calculable para {n_mun_delta_calculable:,} de {n_mun_con_registro:,} municipios con registro; "
                                f"{n_mun_con_delta_positivo:,} presentan incremento positivo."
                            )
                    elif not df_mes_sel.empty and hay_delta_calculable:
                        st.info("Hay registros y el incremento mensual sí pudo calcularse, pero ninguno de los municipios presenta un incremento positivo en este periodo. La superficie acumulada oficial puede consultarse como referencia, sin interpretarla como siembra del mes.")
                    elif not df_mes_sel.empty and not df_siem_acum.empty:
                        st.info("Hay registros oficiales de superficie sembrada, pero el incremento mensual no es calculable para este periodo (por ejemplo, primer reporte o falta de continuidad). Se muestra la superficie acumulada oficial como referencia; no debe interpretarse como siembra realizada exclusivamente en este mes.")
                        fig_ac = px.bar(
                            df_siem_acum, x="sembrada_acumulada", y="etiqueta", color="estado",
                            orientation="h", text_auto=",.0f",
                            labels={"sembrada_acumulada": "Superficie sembrada acumulada oficial (ha)", "etiqueta": "Municipio"},
                        )
                        fig_ac.update_layout(
                            template="plotly_dark", plot_bgcolor="#0b1325", paper_bgcolor="#0b1325",
                            yaxis=dict(autorange="reversed"), margin=dict(l=10, r=30, t=20, b=20), height=420,
                        )
                        st.plotly_chart(fig_ac, use_container_width=True, theme=None, config=PLOTLY_PNG_CONFIG_CHART, key="av_mun_siembra_acumulada_mes")
                    elif not df_mes_sel.empty:
                        st.warning("Existen registros para este mes, pero no hay superficie acumulada positiva ni incremento mensual positivo que pueda mostrarse.")
                    else:
                        st.info("No hay registros para este mes y año con los filtros seleccionados.")

                    # Permite consultar el dato acumulado oficial incluso cuando sí hay deltas.
                    if not df_siem_acum.empty and (not df_siem_mes.empty or (not df_mes_sel.empty and hay_delta_calculable)):
                        with st.expander("Consultar también la superficie acumulada oficial (no equivale a la siembra del mes)"):
                            fig_ac = px.bar(
                                df_siem_acum, x="sembrada_acumulada", y="etiqueta", color="estado",
                                orientation="h", text_auto=",.0f",
                                labels={"sembrada_acumulada": "Superficie sembrada acumulada oficial (ha)", "etiqueta": "Municipio"},
                            )
                            fig_ac.update_layout(
                                template="plotly_dark", plot_bgcolor="#0b1325", paper_bgcolor="#0b1325",
                                yaxis=dict(autorange="reversed"), margin=dict(l=10, r=30, t=20, b=20), height=420,
                            )
                            st.plotly_chart(fig_ac, use_container_width=True, theme=None, config=PLOTLY_PNG_CONFIG_CHART, key="av_mun_siembra_acumulada_expander")

                # 2. Comparativa en porcentaje: % Siembra vs % Producción por mes
                with g_m2:
                    st.markdown(f"#### ⚖️ Distribución % Mensual: Siembra vs. Producción ({anio_feno_sel})")
                    col_real_siembra_feno = "sembrada_mes_real_agricola" if es_agricola else "sembrada_mes_real_calendario"
                    col_real_prod_feno = "produccion_mes_real_agricola" if es_agricola else "produccion_mes_real_calendario"
                    df_pct_sp = (
                        df_feno_anio[df_feno_anio[col_mes_feno].between(1, 18 if es_agricola else 12)]
                        .groupby(col_mes_feno, as_index=False)[[col_real_siembra_feno, col_real_prod_feno]]
                        .sum(min_count=1)
                        .sort_values(col_mes_feno)
                        .rename(columns={col_mes_feno: "mes_graf", col_real_siembra_feno: "sembrada_mes_real", col_real_prod_feno: "produccion_mes_real"})
                    )
                    tot_s = df_pct_sp["sembrada_mes_real"].sum(min_count=1)
                    tot_p = df_pct_sp["produccion_mes_real"].sum(min_count=1)
                    df_pct_sp["pct_siembra"] = (df_pct_sp["sembrada_mes_real"] / tot_s * 100.0) if pd.notna(tot_s) and tot_s > 0 else np.nan
                    df_pct_sp["pct_produccion"] = (df_pct_sp["produccion_mes_real"] / tot_p * 100.0) if pd.notna(tot_p) and tot_p > 0 else np.nan
                    df_pct_sp["mes_lbl"] = df_pct_sp["mes_graf"].map(ETIQUETAS_18_MESES if es_agricola else MESES_AV)

                    fig_sp = go.Figure()
                    fig_sp.add_trace(go.Bar(x=df_pct_sp["mes_lbl"], y=df_pct_sp["pct_siembra"], name="% Siembra mensual", marker_color="#4CAF50"))
                    fig_sp.add_trace(go.Scatter(x=df_pct_sp["mes_lbl"], y=df_pct_sp["pct_produccion"], name="% Producción mensual", mode="lines+markers", line=dict(color="#F97316", width=3)))
                    fig_sp.update_layout(
                        template="plotly_dark", plot_bgcolor="#0b1325", paper_bgcolor="#0b1325",
                        yaxis=dict(title="% del total anual", ticksuffix="%"), hovermode="x unified",
                        legend=dict(orientation="h", y=1.08), margin=dict(l=10, r=10, t=25, b=20), height=420,
                    )
                    st.plotly_chart(fig_sp, use_container_width=True, theme=None, config=PLOTLY_PNG_CONFIG_CHART, key="av_pct_siembra_prod")

                # 3. Diagrama de Gantt Fenológico Interactivo (derivado de datos reales)
                st.markdown(f"#### 🗓️ Diagrama de Gantt Fenológico por Municipio y Ciclo ({anio_feno_sel})")
                df_ciclo = calcular_ciclo_y_fenologia_municipal(
                    df_feno_anio, col_anio=col_anio_av, mes_corte=mes_feno_sel
                )
                if df_ciclo.empty:
                    st.info("Sin suficientes registros para construir el Gantt fenológico.")
                else:
                    df_ciclo_top = df_ciclo.sort_values("sembrada_max", ascending=False).head(top_n_mun_feno).copy()
                    ciclo_corto = df_ciclo_top["ciclo"].astype(str).map(
                        lambda c: "OI" if "oto" in c.lower() else ("PV" if "pri" in c.lower() else c[:6])
                    )
                    df_ciclo_top["etiqueta"] = (
                        df_ciclo_top["municipio"].astype(str)
                        + " (" + df_ciclo_top["estado"].astype(str).str[:4] + ".) · " + ciclo_corto
                    )

                    fig_gantt = go.Figure()
                    leyenda_usada = set()

                    for _, r in df_ciclo_top.iterrows():
                        mun_lbl = r["etiqueta"]
                        s1, s2 = r["ini_siembra"], r["fin_siembra"]
                        c1, c2 = r["ini_cosecha"], r["fin_cosecha"]

                        segmentos = []
                        ini_s_x = (s1 - 0.4) if pd.notna(s1) else None
                        ini_c_x = (c1 - 0.4) if pd.notna(c1) else None

                        if pd.notna(s1) and pd.notna(s2):
                            # Evita que una siembra escalonada tape el inicio de la cosecha
                            fin_s_x = min(s2 + 0.4, ini_c_x) if (ini_c_x is not None and ini_c_x > ini_s_x) else (s2 + 0.4)
                            segmentos.append(("Siembra / Emergencia", ini_s_x, fin_s_x))

                            # Vegetativo y Floración ocupan el hueco real entre el fin de siembra y el inicio de cosecha
                            if ini_c_x is not None and ini_c_x > fin_s_x:
                                mid = fin_s_x + (ini_c_x - fin_s_x) / 2.0
                                segmentos.append(("Desarrollo Vegetativo", fin_s_x, mid))
                                segmentos.append(("Floración / Llenado", mid, ini_c_x))

                        if pd.notna(c1) and pd.notna(c2):
                            segmentos.append(("Cosecha Activa", ini_c_x, max(c2, c1) + 0.4))

                        for etapa_nom, ini_x, fin_x in segmentos:
                            if fin_x <= ini_x:
                                continue
                            mostrar_leg = etapa_nom not in leyenda_usada
                            leyenda_usada.add(etapa_nom)
                            ciclo_txt = f"{r['duracion_ciclo_meses']} meses" if pd.notna(r["duracion_ciclo_meses"]) else "En curso"
                            fig_gantt.add_trace(
                                go.Bar(
                                    y=[mun_lbl],
                                    x=[fin_x - ini_x],
                                    base=[ini_x],
                                    orientation="h",
                                    name=etapa_nom,
                                    legendgroup=etapa_nom,
                                    showlegend=mostrar_leg,
                                    marker=dict(color=COLORES_FENOLOGIA[etapa_nom], line=dict(color="#0b1325", width=1)),
                                    hovertemplate=(
                                        f"<b>{mun_lbl}</b><br>{etapa_nom}"
                                        f"<br>Ciclo est. (ponderado): {ciclo_txt}"
                                        f"<br>Etapa actual: {r['etapa_actual']}<extra></extra>"
                                    ),
                                )
                            )

                    mapa_ejes = ETIQUETAS_18_MESES if es_agricola else MESES_AV
                    rango_eje = [0.4, 18.6] if es_agricola else [0.4, 12.6]
                    fig_gantt.update_layout(
                        template="plotly_dark", barmode="overlay",
                        plot_bgcolor="#0b1325", paper_bgcolor="#0b1325",
                        xaxis=dict(
                            title="Calendario Agrícola (18 meses)" if es_agricola else "Calendario Ordinario (12 meses)",
                            tickmode="array",
                            tickvals=list(mapa_ejes.keys()),
                            ticktext=list(mapa_ejes.values()),
                            range=rango_eje,
                        ),
                        yaxis=dict(autorange="reversed", title=""),
                        legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0),
                        margin=dict(l=15, r=15, t=40, b=20),
                        height=max(380, len(df_ciclo_top) * 34),
                    )
                    if mes_feno_sel is not None:
                        fig_gantt.add_vline(
                            x=mes_feno_sel,
                            line_dash="dash",
                            line_color="#38bdf8",
                            annotation_text=f"Corte: {mapa_ejes.get(mes_feno_sel, mes_feno_sel)}",
                            annotation_font_color="#38bdf8",
                        )
                    st.plotly_chart(fig_gantt, use_container_width=True, theme=None, config=PLOTLY_PNG_CONFIG_CHART, key="av_gantt_feno")

                    st.dataframe(
                        df_ciclo_top[[
                            "estado", "municipio", "cultivo", "ciclo", "etapa_actual", "duracion_ciclo_meses",
                            "sembrada_max", "avance_cosecha_pct", "siniestralidad_pct", "rendimiento_ton_ha"
                        ]].rename(columns={
                            "estado": "Estado", "municipio": "Municipio", "cultivo": "Cultivo", "ciclo": "Ciclo",
                            "etapa_actual": "Etapa Fenológica", "duracion_ciclo_meses": "Ciclo Est. (meses)",
                            "sembrada_max": "Sembrada (ha)", "avance_cosecha_pct": "Avance Cosecha (%)",
                            "siniestralidad_pct": "Siniestralidad (%)", "rendimiento_ton_ha": "Rendimiento (t/ha)",
                        }),
                        use_container_width=True, hide_index=True,
                    )

            # ---------------------------------------------------------------------
            # TAB 1: EVOLUCIÓN TEMPORAL CON DESGLOSE SANKEY POR AÑO
            # ---------------------------------------------------------------------
            with tab_av_ev:
                if es_agricola:
                    meses_validos_idx = sorted(
                        [int(m) for m in df_av_calc["mes_idx_agricola"].dropna().unique() if 1 <= int(m) <= 18]
                    )
                    if not meses_validos_idx:
                        meses_validos_idx = list(range(1, 19))
                    mes_corte_ev = st.selectbox(
                        "📆 Mes de corte del Año Agrícola (compara todos los años agrícolas al mismo mes)",
                        options=meses_validos_idx,
                        index=len(meses_validos_idx) - 1,
                        format_func=lambda m: f"Mes {m}: {ETIQUETAS_18_MESES.get(m, str(m))}",
                        key="av_mes_corte_ev_ag",
                    )
                    df_av_corte = df_av_calc[df_av_calc["mes_idx_agricola"] == mes_corte_ev].copy()
                else:
                    mes_corte_ev = st.selectbox(
                        "📆 Mes de corte del Año Ordinario (compara todos los años al mismo mes)",
                        options=list(MESES_AV.keys()),
                        index=int(df_av_calc["mes"].max()) - 1,
                        format_func=lambda m: f"Corte a {MESES_AV[m]}",
                        key="av_mes_corte_ev_ord",
                    )
                    df_av_corte = df_av_calc[df_av_calc["mes"] == mes_corte_ev].copy()

                df_av_anual = (
                    df_av_corte.groupby(col_anio_av, as_index=False)[col_val_activa]
                    .sum(min_count=1)
                    .dropna(subset=[col_val_activa])
                    .rename(columns={col_anio_av: "anio"})
                    .sort_values("anio")
                )

                anios_sk_av = []
                top_est_av = 6
                top_mun_av = 8
                if activar_sk_av:
                    sk_a1, sk_a2, sk_a3 = st.columns([1.6, 1.0, 1.0])
                    with sk_a1:
                        anios_sk_av = st.multiselect(
                            "📅 Año(s) para brotar Sankey (1 o 2)",
                            options=anios_av_disp,
                            default=[anios_av_disp[-1]] if anios_av_disp else [],
                            max_selections=2,
                            key="av_anios_sk",
                        )
                    with sk_a2:
                        top_est_av = st.slider("🗺️ Estados", 1, 15, 6, 1, key="av_sk_est")
                    with sk_a3:
                        top_mun_av = st.slider("🏘️ Municipios", 3, 20, 8, 1, key="av_sk_mun")

                tiene_sk_av = activar_sk_av and len(anios_sk_av) > 0
                y_dom_av = [0.0, 0.36] if tiene_sk_av else [0.0, 1.0]

                fig_av = go.Figure()
                if tipo_graf_av == "Barras":
                    fig_av.add_trace(
                        go.Bar(
                            x=df_av_anual["anio"],
                            y=df_av_anual[col_val_activa],
                            name=av_metrica_lbl,
                            marker=dict(
                                color=["#facc15" if int(a) in anios_sk_av else "#22c55e" for a in df_av_anual["anio"]],
                                line=dict(width=1.2, color="#ffffff"),
                            ),
                            hovertemplate=etiqueta_anio_av + " %{x}<br>%{y:,.2f} " + unidad_av + "<extra></extra>",
                        )
                    )
                else:
                    fig_av.add_trace(
                        go.Scatter(
                            x=df_av_anual["anio"],
                            y=df_av_anual[col_val_activa],
                            name=av_metrica_lbl,
                            mode="lines+markers",
                            fill="tozeroy" if tipo_graf_av == "Área" else None,
                            fillcolor="rgba(34, 197, 94, 0.18)" if tipo_graf_av == "Área" else None,
                            line=dict(width=3, color="#22c55e"),
                            marker=dict(
                                size=[12 if int(a) in anios_sk_av else 8 for a in df_av_anual["anio"]],
                                color=["#ffffff" if int(a) in anios_sk_av else "#22c55e" for a in df_av_anual["anio"]],
                                line=dict(width=2, color="#22c55e"),
                            ),
                            hovertemplate=etiqueta_anio_av + " %{x}<br>%{y:,.2f} " + unidad_av + "<extra></extra>",
                        )
                    )

                if mostrar_tend_av and len(df_av_anual) >= 2:
                    x_n = df_av_anual["anio"].astype(float).values
                    y_n = df_av_anual[col_val_activa].astype(float).values
                    sl, ic = np.polyfit(x_n, y_n, 1)
                    fig_av.add_trace(
                        go.Scatter(
                            x=df_av_anual["anio"],
                            y=sl * x_n + ic,
                            name="Tendencia",
                            mode="lines",
                            line=dict(color="#ef4444", width=2.2, dash="dash"),
                        )
                    )

                # Desglose Sankey vertical por año seleccionado
                if tiene_sk_av and not df_av_anual.empty:
                    x_min_a = float(df_av_anual["anio"].min()) - 0.65
                    x_max_a = float(df_av_anual["anio"].max()) + 0.65
                    half_w_a = 0.14 if len(anios_sk_av) == 2 else 0.18

                    for yr_s in sorted(anios_sk_av):
                        df_ya = df_av_corte[(df_av_corte[col_anio_av] == yr_s) & (df_av_corte[col_val_activa] > 0)].copy()
                        if df_ya.empty:
                            continue
                        top_e_a = df_ya.groupby("estado")[col_val_activa].sum().nlargest(top_est_av).index
                        df_ya = df_ya[df_ya["estado"].isin(top_e_a)].copy()
                        top_m_a = df_ya.groupby(["estado", "municipio"])[col_val_activa].sum().nlargest(top_mun_av).index
                        df_ya = df_ya[df_ya.set_index(["estado", "municipio"]).index.isin(top_m_a)].copy()

                        df_ya["n_c"] = "C|" + df_ya["cultivo"].astype(str)
                        df_ya["n_e"] = "E|" + df_ya["estado"].astype(str)
                        df_ya["n_m"] = "M|" + df_ya["municipio"].astype(str)

                        lks_a = pd.concat([
                            df_ya.groupby(["n_m", "n_e"], as_index=False)[col_val_activa].sum().rename(columns={"n_m": "src", "n_e": "tgt", col_val_activa: "val"}),
                            df_ya.groupby(["n_e", "n_c"], as_index=False)[col_val_activa].sum().rename(columns={"n_e": "src", "n_c": "tgt", col_val_activa: "val"}),
                        ], ignore_index=True)
                        lks_a = lks_a[lks_a["val"] > 0]
                        if lks_a.empty:
                            continue

                        nodos_a = list(dict.fromkeys(lks_a["src"].tolist() + lks_a["tgt"].tolist()))
                        idx_a = {n: i for i, n in enumerate(nodos_a)}
                        cnt_a = {"C": 0, "E": 0, "M": 0}
                        lbl_a, col_a, cmap_a = [], [], {}
                        for n in nodos_a:
                            pf, et = n.split("|", 1)
                            pal = PALETAS_SANKEY.get(pf, ["#64748b"])
                            hx = pal[cnt_a[pf] % len(pal)]
                            cnt_a[pf] += 1
                            lbl_a.append(et)
                            col_a.append(hx)
                            cmap_a[n] = hx

                        x_norm_a = (float(yr_s) - x_min_a) / max(x_max_a - x_min_a, 1e-6)
                        x0_a = max(0.01, min(0.99 - 2 * half_w_a, x_norm_a - half_w_a))
                        x1_a = min(0.99, x0_a + 2 * half_w_a)

                        fig_av.add_trace(
                            go.Sankey(
                                orientation="v",
                                arrangement="snap",
                                domain=dict(x=[x0_a, x1_a], y=[0.44, 0.97]),
                                node=dict(
                                    pad=8, thickness=12, line=dict(color="#0b1325", width=0.6),
                                    label=lbl_a, color=col_a,
                                    hovertemplate=f"{etiqueta_anio_av} {yr_s}<br>" + "%{label}<br>%{value:,.2f} " + unidad_av + "<extra></extra>",
                                ),
                                link=dict(
                                    source=[idx_a[s] for s in lks_a["src"]],
                                    target=[idx_a[t] for t in lks_a["tgt"]],
                                    value=lks_a["val"].tolist(),
                                    color=[hex_to_rgba(cmap_a.get(t, "#22c55e"), 0.45) for t in lks_a["tgt"]],
                                ),
                            )
                        )

                fig_av.update_layout(
                    template="plotly_dark",
                    plot_bgcolor="#0b1325",
                    paper_bgcolor="#0b1325",
                    font=dict(color="#ffffff", size=11),
                    xaxis=dict(title=etiqueta_anio_av, dtick=1, showgrid=False),
                    yaxis=dict(title=f"<b>{av_metrica_lbl}</b>", domain=y_dom_av, showgrid=False),
                    margin=dict(l=20, r=20, t=30, b=20),
                    height=680 if tiene_sk_av else 440,
                )
                st.plotly_chart(fig_av, use_container_width=True, theme=None, config=PLOTLY_PNG_CONFIG_CHART, key="av_evolucion_sankey")

            # ---------------------------------------------------------------------
            # TAB 2: COMPARATIVA MENSUAL REAL VS ACUMULADO
            # ---------------------------------------------------------------------
            with tab_av_comp:
                anios_comp_av = st.multiselect(
                    f"📅 {etiqueta_anio_av}s a comparar",
                    options=anios_av_disp,
                    default=anios_av_disp[-3:] if len(anios_av_disp) >= 3 else anios_av_disp,
                    key="av_anios_comp",
                )
                df_av_m = df_av_calc[df_av_calc[col_anio_av].isin(anios_comp_av)].copy()

                if df_av_m.empty:
                    st.info(f"Selecciona al menos un {etiqueta_anio_av.lower()}.")
                else:
                    if es_agricola:
                        df_av_m = df_av_m[df_av_m["mes_idx_agricola"].between(1, 18)].copy()
                        col_m_ord = "mes_idx_agricola"
                        mapa_m_lbl = ETIQUETAS_18_MESES
                    else:
                        col_m_ord = "mes"
                        mapa_m_lbl = MESES_AV

                    df_m_agg = (
                        df_av_m.groupby([col_anio_av, col_m_ord], as_index=False)[[col_real, col_acum]]
                        .sum(min_count=1)
                        .sort_values([col_anio_av, col_m_ord])
                    )
                    df_m_agg["mes_nom"] = df_m_agg[col_m_ord].map(mapa_m_lbl)
                    df_m_agg["anio_str"] = df_m_agg[col_anio_av].astype(str)
                    orden_m_graf = [mapa_m_lbl[m] for m in sorted(df_m_agg[col_m_ord].unique())]

                    c_g1, c_g2 = st.columns(2)
                    with c_g1:
                        st.markdown(f"#### 📆 {av_metrica_lbl} — Mensual Real (incremento del mes)")
                        fig_mr = px.bar(
                            df_m_agg, x="mes_nom", y=col_real, color="anio_str", barmode="group",
                            category_orders={"mes_nom": orden_m_graf},
                            labels={"mes_nom": "Mes", col_real: f"Real del mes ({unidad_av})", "anio_str": etiqueta_anio_av},
                        )
                        fig_mr.update_layout(
                            template="plotly_dark", plot_bgcolor="#0b1325", paper_bgcolor="#0b1325",
                            font=dict(color="#ffffff"), margin=dict(l=15, r=15, t=25, b=20), height=400,
                        )
                        st.plotly_chart(fig_mr, use_container_width=True, theme=None, config=PLOTLY_PNG_CONFIG_CHART, key="av_mensual_real")

                    with c_g2:
                        st.markdown(f"#### 📈 {av_metrica_lbl} — Curva Acumulada Oficial")
                        fig_ac = px.line(
                            df_m_agg, x="mes_nom", y=col_acum, color="anio_str", markers=True,
                            category_orders={"mes_nom": orden_m_graf},
                            labels={"mes_nom": "Mes", col_acum: f"Acumulado ({unidad_av})", "anio_str": etiqueta_anio_av},
                        )
                        fig_ac.update_layout(
                            template="plotly_dark", plot_bgcolor="#0b1325", paper_bgcolor="#0b1325",
                            font=dict(color="#ffffff"), hovermode="x unified",
                            margin=dict(l=15, r=15, t=25, b=20), height=400,
                        )
                        st.plotly_chart(fig_ac, use_container_width=True, theme=None, config=PLOTLY_PNG_CONFIG_CHART, key="av_acumulado_curva")

                    st.dataframe(
                        df_m_agg[["mes_nom", col_anio_av, col_real, col_acum]]
                        .rename(columns={
                            "mes_nom": "Mes",
                            col_anio_av: etiqueta_anio_av,
                            col_real: f"Mensual Real ({unidad_av})",
                            col_acum: f"Acumulado ({unidad_av})",
                        })
                        .style.format({
                            f"Mensual Real ({unidad_av})": "{:,.2f}",
                            f"Acumulado ({unidad_av})": "{:,.2f}",
                        }),
                        use_container_width=True,
                        hide_index=True,
                    )

                    xlsx_av = exportar_excel_ejecutivo(
                        df_m_agg[["mes_nom", col_anio_av, col_real, col_acum]].rename(columns={"mes_nom": "Mes", col_anio_av: etiqueta_anio_av, col_real: f"Mensual Real ({unidad_av})", col_acum: f"Acumulado ({unidad_av})"}),
                        f"Avance de Siembras y Cosechas — {av_metrica_lbl}",
                        "Avance_Agricola",
                    )
                    if xlsx_av:
                        st.download_button("⬇️ Descargar Avance Agrícola (Excel Ejecutivo)", data=xlsx_av, file_name="avance_siembras_cosechas.xlsx", mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", use_container_width=True, key="dl_avance_xlsx")

elif modulo_activo == "💲 Precios SNIIM":
    # =============================================================================
    # 6. SECCIÓN 3: PRECIOS SNIIM (CONSULTA BAJO DEMANDA + CONTROL DE UNIDAD + HOLT)
    # =============================================================================
    st.markdown("---")
    st.markdown("<h4 style='color: #d4af37 !important;'>3. Precios SNIIM: Pronóstico Amortiguado, Alertas Preventivas y Análisis Multi-Fecha</h4>", unsafe_allow_html=True)
 
    
    meta_sniim = cargar_metadata_sniim()

    if not meta_sniim:
        st.info("ℹ️ Aún no hay datos en la tabla `sniim_precios` de Supabase ni en `sniim_estandarizado.csv`.")
    else:
        dias_sin_act = (pd.Timestamp.today().date() - meta_sniim["ultima_fecha"]).days
        if dias_sin_act <= 4:
            st.caption(
                f"🟢 Base SNIIM al día — Última fecha: **{meta_sniim['ultima_fecha']}** "
                f"(hace {dias_sin_act} día(s)) | **{meta_sniim['total_registros']:,}** registros | **{meta_sniim['total_productos']}** cultivos."
            )
        else:
            st.warning(
                f"⚠️ Base SNIIM desactualizada — Última fecha registrada: **{meta_sniim['ultima_fecha']}** "
                f"(hace {dias_sin_act} días). Revisa la ejecución de `actualizar_sniim.py`."
            )

        with st.expander("🚨 Monitor Nacional Ejecutivo de Precios (Alertas, Rankings y Dispersión)", expanded=True):
            df_mon = cargar_resumen_ejecutivo_sniim(meta_sniim["fuente"])
            if df_mon.empty:
                st.info("Sin datos recientes en kilogramo para el monitor ejecutivo.")
            else:
                f_max = df_mon["fecha"].max()
                n_centrales = int(df_mon["central_abasto"].nunique())
                n_prods = int(df_mon["producto"].nunique())

                # Calcular variaciones semanal (7d), mensual (30d), anual (365d) y racha al alza por (producto, calidad)
                serie_pc = (
                    df_mon.groupby(["producto", "calidad", "fecha"], as_index=False)["precio_promedio"]
                    .mean()
                    .sort_values(["producto", "calidad", "fecha"])
                )
                filas_prio = []
                for (prod, cal), g in serie_pc.groupby(["producto", "calidad"]):
                    p_act = float(g["precio_promedio"].iloc[-1])
                    g_sem = g[g["fecha"] <= f_max - pd.Timedelta(days=7)]
                    g_mes = g[g["fecha"] <= f_max - pd.Timedelta(days=30)]
                    g_ani = g[g["fecha"] <= f_max - pd.Timedelta(days=365)]

                    var_sem = ((p_act - g_sem["precio_promedio"].iloc[-1]) / g_sem["precio_promedio"].iloc[-1] * 100.0) if not g_sem.empty and g_sem["precio_promedio"].iloc[-1] > 0 else np.nan
                    var_mes = ((p_act - g_mes["precio_promedio"].iloc[-1]) / g_mes["precio_promedio"].iloc[-1] * 100.0) if not g_mes.empty and g_mes["precio_promedio"].iloc[-1] > 0 else np.nan
                    var_ani = ((p_act - g_ani["precio_promedio"].iloc[-1]) / g_ani["precio_promedio"].iloc[-1] * 100.0) if not g_ani.empty and g_ani["precio_promedio"].iloc[-1] > 0 else np.nan

                    # Racha de periodos consecutivos al alza
                    diffs = g["precio_promedio"].diff().dropna().values[::-1]
                    racha = 0
                    for d in diffs:
                        if d > 0:
                            racha += 1
                        else:
                            break

                    if (pd.notna(var_sem) and var_sem >= 15) or (pd.notna(var_mes) and var_mes >= 30):
                        nivel_alerta = "CRÍTICA"
                    elif (pd.notna(var_sem) and var_sem >= 8) or (pd.notna(var_mes) and var_mes >= 15) or racha >= 3:
                        nivel_alerta = "ALERTA"
                    else:
                        nivel_alerta = "ESTABLE"

                    filas_prio.append({
                        "Producto": prod, "Calidad": cal, "Precio Actual ($/kg)": p_act,
                        "Var. Semanal (%)": var_sem, "Var. Mensual (%)": var_mes,
                        "Var. Anual (%)": var_ani, "Periodos al Alza": racha, "Nivel": nivel_alerta,
                    })

                df_prio = pd.DataFrame(filas_prio)
                df_alertas = df_prio[df_prio["Nivel"].isin(["CRÍTICA", "ALERTA"])]

                # Fila 1: 4 Tarjetas KPI
                mk1, mk2, mk3, mk4 = st.columns(4)
                mk1.metric("📅 Última actualización", f_max.strftime("%d/%m/%Y"))
                mk2.metric("🥕 Productos monitoreados", f"{n_prods}")
                mk3.metric("🏪 Centrales con información", f"{n_centrales}")
                mk4.metric("🚨 Alertas activas", f"{len(df_alertas)}", "ALERTA / CRÍTICA")

                # Fila 2: 4 Tarjetas de Ranking Ejecutivo con estilo oscuro (.sniim-card)
                rk1, rk2, rk3, rk4 = st.columns(4)

                def _render_rank_card(titulo: str, items: list[tuple[str, str]], variante: str = ""):
                    filas_html = "".join(
                        f"<div class='sniim-rank-item'><span>{k}</span><strong>{v}</strong></div>"
                        for k, v in items
                    ) or "<div class='sniim-rank-item' style='color:#94a3b8;'>Sin datos</div>"
                    st.markdown(
                        f"<div class='sniim-card {variante}'><div class='sniim-card-title'>{titulo}</div>{filas_html}</div>",
                        unsafe_allow_html=True,
                    )

                with rk1:
                    top_sem = [
                        (f"{r['Producto']} <small style='color:#94a3b8;'>({r['Calidad']})</small>", f"<span style='color:#f87171;'>{r['Var. Semanal (%)']:+.1f}%</span>")
                        for _, r in df_prio.dropna(subset=["Var. Semanal (%)"]).nlargest(3, "Var. Semanal (%)").iterrows()
                    ]
                    _render_rank_card("📈 Mayor incremento semanal", top_sem, "sniim-card-crit")

                with rk2:
                    top_mes = [
                        (f"{r['Producto']} <small style='color:#94a3b8;'>({r['Calidad']})</small>", f"<span style='color:#fbbf24;'>{r['Var. Mensual (%)']:+.1f}%</span>")
                        for _, r in df_prio.dropna(subset=["Var. Mensual (%)"]).nlargest(3, "Var. Mensual (%)").iterrows()
                    ]
                    _render_rank_card("🗓️ Mayor incremento mensual", top_mes, "sniim-card-warn")

                with rk3:
                    prods_alerta = set(df_alertas["Producto"])
                    top_ent_al = df_mon[df_mon["producto"].isin(prods_alerta)].groupby("entidad")["producto"].nunique().nlargest(3)
                    items_ent = [(ent_n, f"<span style='color:#38bdf8;'>{cnt_a} alertas</span>") for ent_n, cnt_a in top_ent_al.items()]
                    _render_rank_card("📍 Entidades con más alertas", items_ent, "sniim-card-info")

                with rk4:
                    top_racha = [
                        (r["Producto"], f"<span style='color:#f97316;'>{int(r['Periodos al Alza'])} periodos</span>")
                        for _, r in df_prio.nlargest(3, "Periodos al Alza").iterrows()
                    ]
                    _render_rank_card("🔥 Incremento sostenido", top_racha, "sniim-card-warn")

                # Tabla de Priorización Ejecutiva con formato condicional oscuro
                st.markdown("#### 📋 Priorización Ejecutiva")

                def _estilo_nivel(val):
                    if val == "CRÍTICA":
                        return "background-color: rgba(239, 68, 68, 0.25); color: #fca5a5; font-weight: 700;"
                    if val == "ALERTA":
                        return "background-color: rgba(245, 158, 11, 0.25); color: #fcd34d; font-weight: 700;"
                    return "background-color: rgba(34, 197, 94, 0.18); color: #86efac; font-weight: 600;"

                def _estilo_var(val):
                    if pd.isna(val):
                        return "color: #94a3b8;"
                    if val >= 15:
                        return "color: #f87171; font-weight: 700;"
                    if val > 0:
                        return "color: #fbbf24; font-weight: 600;"
                    if val < 0:
                        return "color: #4ade80; font-weight: 600;"
                    return "color: #cbd5e1;"

                st.dataframe(
                    df_prio.sort_values(["Nivel", "Var. Semanal (%)"], ascending=[True, False])
                    .style.format({
                        "Precio Actual ($/kg)": "${:,.2f}",
                        "Var. Semanal (%)": "{:+.1f}%",
                        "Var. Mensual (%)": "{:+.1f}%",
                        "Var. Anual (%)": "{:+.1f}%",
                    }, na_rep="—")
                    .map(_estilo_nivel, subset=["Nivel"])
                    .map(_estilo_var, subset=["Var. Semanal (%)", "Var. Mensual (%)", "Var. Anual (%)"]),
                    use_container_width=True,
                    hide_index=True,
                    height=340,
                )

                d_sn1, d_sn2 = st.columns(2)
                with d_sn1:
                    xlsx_prio = exportar_excel_ejecutivo(df_prio, "Monitor Nacional de Precios SNIIM — Priorización Ejecutiva", "Priorizacion_SNIIM")
                    if xlsx_prio:
                        st.download_button("⬇️ Descargar Priorización (Excel Ejecutivo)", data=xlsx_prio, file_name="monitor_precios_sniim.xlsx", mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", use_container_width=True, key="dl_sniim_exec_xlsx")

                # Dispersión: Precio vs Variación diaria (%)
                st.markdown("#### 🔵 Dispersión: Precio vs. Variación Diaria (%)")
                serie_pc["var_diaria_pct"] = serie_pc.groupby(["producto", "calidad"])["precio_promedio"].pct_change() * 100.0
                df_disp = serie_pc.dropna(subset=["var_diaria_pct"]).tail(1500)
                fig_disp = px.scatter(
                    df_disp, x="precio_promedio", y="var_diaria_pct", hover_name="producto",
                    hover_data=["calidad", "fecha"], opacity=0.65,
                    color_discrete_sequence=["#ef4444"],
                    labels={"precio_promedio": "Precio ($/kg)", "var_diaria_pct": "Variación diaria (%)"},
                )
                fig_disp.update_layout(
                    template="plotly_dark", plot_bgcolor="#0b1325", paper_bgcolor="#0b1325",
                    margin=dict(l=15, r=15, t=20, b=20), height=340,
                )
                st.plotly_chart(fig_disp, use_container_width=True, theme=None, config=PLOTLY_PNG_CONFIG_CHART, key="sniim_disp_diaria")

        p_c1, p_c2, p_c3, p_c4, p_c5 = st.columns([1.4, 1.1, 1.0, 0.85, 0.85])
        with p_c1:
            prods_sniim = meta_sniim["productos"]
            prod_sel_sniim = st.multiselect(
                "🥕 Cultivo(s) SNIIM",
                options=prods_sniim,
                default=[prods_sniim[0]] if prods_sniim else [],
                key="sniim_prod_sel",
            )
        with p_c2:
            ent_sel_sniim = st.selectbox("📍 Entidad", meta_sniim["entidades"], key="sniim_ent_sel")
        with p_c3:
            unidades_disp = cargar_unidades_sniim(tuple(prod_sel_sniim), ent_sel_sniim, meta_sniim["fuente"])
            opciones_unidad = ["Todas"] + unidades_disp if unidades_disp else ["Todas"]
            idx_unidad_def = 0
            for i_u, u_nom in enumerate(opciones_unidad):
                if u_nom.strip().lower() in ("kilogramo", "kg", "kilo"):
                    idx_unidad_def = i_u
                    break
            if idx_unidad_def == 0 and unidades_disp:
                idx_unidad_def = 1
            unidad_sel_sniim = st.selectbox("⚖️ Unidad de medida", opciones_unidad, index=idx_unidad_def, key="sniim_unidad_sel")
        with p_c4:
            umbral_caida_pct = st.number_input("🔻 Alerta caída (%)", min_value=5.0, max_value=60.0, value=15.0, step=1.0, key="sniim_umbral_caida")
        with p_c5:
            umbral_alza_pct = st.number_input("🔺 Alerta alza (%)", min_value=5.0, max_value=100.0, value=25.0, step=1.0, key="sniim_umbral_alza")

        df_sn = consultar_sniim_filtrado(tuple(prod_sel_sniim), ent_sel_sniim, unidad_sel_sniim, meta_sniim["fuente"])

        if df_sn.empty:
            st.warning("Sin registros SNIIM para los filtros seleccionados.")
        else:
            tab_pron, tab_multi, tab_desc = st.tabs([
                "📈 Tendencia, Pronóstico y Alertas",
                "🔀 Análisis Multi-Fecha (Sankey / Gráficas / Cuadro)",
                "📥 Descarga de Datos",
            ])

            with tab_pron:
                # No mezclar precios de productos o calidades distintas en un único pronóstico.
                productos_pron = sorted(df_sn["producto"].dropna().astype(str).unique().tolist())
                # El producto ya queda definido por el filtro principal SNIIM.
                # Solo se solicita una selección adicional si el filtro principal
                # contiene varios productos, evitando repetir un control redundante.
                if len(productos_pron) == 1:
                    producto_pron_sel = productos_pron[0]
                    st.caption(f"Producto analizado: **{producto_pron_sel}**")
                else:
                    producto_pron_sel = st.selectbox(
                        "Producto de la serie (selecciona uno para evitar mezclar precios)",
                        productos_pron,
                        key="sniim_producto_pron",
                    )
                df_sn_producto = df_sn[df_sn["producto"].astype(str) == producto_pron_sel].copy()
                calidades_pron = sorted(df_sn_producto["calidad"].dropna().astype(str).unique().tolist()) if "calidad" in df_sn_producto.columns else []
                if calidades_pron:
                    calidad_pron_sel = st.selectbox("Calidad", calidades_pron, key="sniim_calidad_pron")
                    df_sn_pron = df_sn_producto[df_sn_producto["calidad"].astype(str) == calidad_pron_sel].copy()
                else:
                    df_sn_pron = df_sn_producto
                # Mediana diaria de cotizaciones para un producto y calidad específicos.
                # No es un promedio ponderado por volumen; se informa el número de cotizaciones.
                serie_completa = (
                    df_sn_pron.dropna(subset=["fecha", "precio_promedio"])
                    .groupby("fecha", as_index=False)
                    .agg(precio_promedio=("precio_promedio", "median"), n_cotizaciones=("precio_promedio", "count"))
                    .sort_values("fecha")
                    .reset_index(drop=True)
                )
                if serie_completa.empty:
                    st.warning("No hay cotizaciones válidas para construir la serie de precios.")
                    st.stop()
                fecha_min_hist = serie_completa["fecha"].min()
                fecha_max_hist = serie_completa["fecha"].max()
                total_dias_disp = max(1, int((fecha_max_hist - fecha_min_hist).days) + 1)

                pr_c1, pr_c2, pr_c3 = st.columns([1.2, 1, 1])
                with pr_c1:
                    min_dias_slider = min(7, total_dias_disp)
                    if total_dias_disp > min_dias_slider:
                        dias_hist_sel = st.slider(
                            "📆 Días de histórico a mostrar",
                            min_value=min_dias_slider,
                            max_value=total_dias_disp,
                            value=total_dias_disp,
                            step=1,
                            key="sniim_dias_historico",
                        )
                    else:
                        dias_hist_sel = total_dias_disp
                        st.caption(f"📆 Histórico disponible: {total_dias_disp} día(s)")
                with pr_c2:
                    dias_pronostico = st.slider(
                        "🔮 Horizonte de pronóstico (periodos futuros)",
                        3, 30, 10, 1,
                        key="sniim_dias_pronostico",
                    )
                with pr_c3:
                    ventana_tend = st.slider(
                        "📐 Ventana de calibración Holt (últimas obs.)",
                        10, 60, 21, 1,
                        key="sniim_ventana_tend",
                    )

                fecha_corte = fecha_max_hist - pd.Timedelta(days=dias_hist_sel - 1)
                serie_diaria = serie_completa[serie_completa["fecha"] >= fecha_corte].copy().reset_index(drop=True)
                if serie_diaria.empty:
                    serie_diaria = serie_completa.copy()

                st.caption(f"Producto: **{producto_pron_sel}** | Calidad: **{calidad_pron_sel if calidades_pron else 'No especificada'}** | Agregación: mediana de cotizaciones por fecha (no ponderada por volumen).")
                st.caption(
                    f"🗓️ Periodo graficado: **{serie_diaria['fecha'].min().strftime('%Y-%m-%d')}** "
                    f"al **{serie_diaria['fecha'].max().strftime('%Y-%m-%d')}** "
                    f"({len(serie_diaria)} fechas; mediana diaria de cotizaciones)."
                )

                serie_diaria["media_movil_8"] = serie_diaria["precio_promedio"].rolling(window=8, min_periods=1).mean()
                media_hist = float(serie_diaria["precio_promedio"].mean())
                piso_critico = media_hist * (1.0 - umbral_caida_pct / 100.0)
                techo_critico = media_hist * (1.0 + umbral_alza_pct / 100.0)

                ventana_t = serie_diaria.tail(min(ventana_tend, len(serie_diaria))).copy()
                y_t = ventana_t["precio_promedio"].astype(float).values
                precio_actual = float(y_t[-1])

                y_fut, banda_sup, banda_inf, pendiente = pronosticar_holt_amortiguado(y_t, dias_pronostico)
                ultima_fecha = serie_diaria["fecha"].max()
                # El modelo opera por observación; usa el intervalo mediano observado para fechar el pronóstico.
                _delta_dias = serie_diaria["fecha"].sort_values().diff().dt.days.dropna()
                _paso_dias = max(1, int(round(_delta_dias.median()))) if not _delta_dias.empty else 1
                fechas_fut = pd.date_range(start=ultima_fecha + pd.Timedelta(days=_paso_dias), periods=dias_pronostico, freq=f"{_paso_dias}D")
                dias_estimados_pronostico = _paso_dias * dias_pronostico
                precio_pron_final = float(y_fut[-1]) if len(y_fut) > 0 else precio_actual

                k1, k2, k3, k4 = st.columns(4)
                k1.metric(f"Precio mediano actual ({unidad_sel_sniim})", f"${precio_actual:,.2f}")
                k2.metric("Promedio de medianas diarias", f"${media_hist:,.2f}", f"{((precio_actual - media_hist) / media_hist * 100):+.1f}%" if media_hist > 0 else None)
                k3.metric(f"Pronóstico Holt (+{dias_pronostico} periodos)", f"${precio_pron_final:,.2f}", f"{(precio_pron_final - precio_actual):+.2f}")
                k4.metric("Tendencia amortiguada", f"{pendiente:+.2f} $/observación")

                # Cruce SIACON + SNIIM con alto contraste
                if pmr_siacon_referencia and ("kilo" in unidad_sel_sniim.lower() or "kg" in unidad_sel_sniim.lower()):
                    pmr_kg = pmr_siacon_referencia["pmr_kg"]
                    brecha_abs = precio_actual - pmr_kg
                    brecha_pct = (brecha_abs / pmr_kg * 100.0) if pmr_kg > 0 else 0.0
                    st.markdown(
                        f"""
                        <div class="cruce-siacon-box">
                            🔄 <strong>Cruce SIACON vs. SNIIM (Margen de comercialización):</strong>
                            PMR productor ({pmr_siacon_referencia['anio']}): <strong>${pmr_kg:,.2f}/kg</strong> vs.
                            Mayoreo SNIIM actual: <strong>${precio_actual:,.2f}/kg</strong>
                            → Brecha: <strong>${brecha_abs:+,.2f}/kg ({brecha_pct:+.1f}%)</strong>.
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )

                # Semáforo de alertas con alto contraste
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
                    st.markdown(
                        f"""
                        <div class="alerta-preventiva-box">
                            🟡 <strong>ALERTA PREVENTIVA (CAÍDA PROYECTADA):</strong> El modelo Holt proyecta alcanzar
                            <strong>${precio_pron_final:,.2f}</strong> en aproximadamente {dias_estimados_pronostico} días
                            (por debajo del piso de <strong>${piso_critico:,.2f}</strong>).
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )
                elif pendiente > 0 and precio_pron_final >= techo_critico:
                    st.markdown(
                        f"""
                        <div class="alerta-preventiva-box">
                            🟡 <strong>ALERTA PREVENTIVA (ALZA PROYECTADA):</strong> El modelo Holt proyecta alcanzar
                            <strong>${precio_pron_final:,.2f}</strong> en aproximadamente {dias_estimados_pronostico} días
                            (por encima del techo de <strong>${techo_critico:,.2f}</strong>).
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )
                else:
                    st.markdown(
                        f"""
                        <div class="alerta-estable-box">
                            🟢 <strong>COMERCIALIZACIÓN ESTABLE:</strong> El pronóstico a {dias_pronostico} periodos (aprox. {dias_estimados_pronostico} días)
                            (<strong>${precio_pron_final:,.2f}</strong>) se mantiene dentro del rango normal
                            (<strong>${piso_critico:,.2f} – ${techo_critico:,.2f}</strong>).
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )

                fig_precio = go.Figure()
                fig_precio.add_trace(go.Scatter(x=serie_diaria["fecha"], y=serie_diaria["precio_promedio"], name="Mediana diaria histórica", mode="lines", line=dict(color="#38bdf8", width=2)))
                fig_precio.add_trace(go.Scatter(x=serie_diaria["fecha"], y=serie_diaria["media_movil_8"], name="Media móvil de medianas (8 fechas)", mode="lines", line=dict(color="#d4af37", width=2.5)))
                if len(fechas_fut) > 0:
                    fig_precio.add_trace(go.Scatter(x=list(fechas_fut) + list(fechas_fut[::-1]), y=list(banda_sup) + list(banda_inf[::-1]), fill="toself", fillcolor="rgba(249, 115, 22, 0.18)", line=dict(color="rgba(255,255,255,0)"), name="Banda aproximada del modelo (no calibrada)", hoverinfo="skip"))
                    fig_precio.add_trace(go.Scatter(x=[serie_diaria["fecha"].iloc[-1]] + list(fechas_fut), y=[precio_actual] + list(y_fut), name=f"Pronóstico Holt ({dias_pronostico} periodos)", mode="lines+markers", line=dict(color="#f97316", width=2.8, dash="dash"), marker=dict(size=6, color="#f97316")))

                fig_precio.add_hline(y=media_hist, line_dash="dot", line_color="#22c55e", annotation_text=f"Promedio de medianas: ${media_hist:,.2f}", annotation_font_color="#22c55e")
                fig_precio.add_hline(y=piso_critico, line_dash="dash", line_color="#ef4444", annotation_text=f"Piso crítico: ${piso_critico:,.2f}", annotation_font_color="#ef4444")
                fig_precio.add_hline(y=techo_critico, line_dash="dash", line_color="#f59e0b", annotation_text=f"Techo crítico: ${techo_critico:,.2f}", annotation_font_color="#f59e0b")

                fig_precio.update_layout(
                    template="plotly_dark", plot_bgcolor="#0b1325", paper_bgcolor="#0b1325", font=dict(color="#ffffff"), hovermode="x unified",
                    xaxis=dict(title="Fecha", showgrid=False, tickfont=dict(color="#ffffff")),
                    yaxis=dict(title=f"Precio ($ / {unidad_sel_sniim})", showgrid=False, tickfont=dict(color="#ffffff")),
                    legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0),
                    margin=dict(l=20, r=20, t=35, b=20), height=440,
                )
                st.plotly_chart(fig_precio, use_container_width=True, theme=None, config=PLOTLY_PNG_CONFIG_CHART, key="sniim_linea_precios")

                df_pron_export = pd.DataFrame({
                    "fecha": fechas_fut.strftime("%Y-%m-%d"),
                    "unidad": unidad_sel_sniim,
                    "precio_pronosticado": np.round(y_fut, 2),
                    "limite_inferior": np.round(banda_inf, 2),
                    "limite_superior": np.round(banda_sup, 2),
                })

            with tab_multi:
                fechas_disp_sn = sorted(df_sn["fecha"].dt.strftime("%Y-%m-%d").unique().tolist(), reverse=True)
                m_c1, m_c2, m_c3 = st.columns([1.6, 1.6, 1.2])
                with m_c1:
                    fechas_sel_sn = st.multiselect("📅 Selecciona una o varias fechas", options=fechas_disp_sn, default=fechas_disp_sn[:2] if len(fechas_disp_sn) >= 2 else fechas_disp_sn[:1], key="sniim_fechas_sankey")
                with m_c2:
                    tipo_vista_sn = st.selectbox("👁️ Tipo de visualización", ["🔀 Diagrama Sankey", "📊 Barras Comparativas por Central", "📦 Distribución de Precios (Boxplot)", "📋 Cuadro / Tabla Detallada"], key="sniim_tipo_vista")
                with m_c3:
                    top_n_sn_sk = st.slider("🏆 Máx. nodos por nivel", 3, 25, 10, 1, key="sniim_top_n_sk")

                df_sk_sn = df_sn[df_sn["fecha"].dt.strftime("%Y-%m-%d").isin(fechas_sel_sn)].copy() if fechas_sel_sn else pd.DataFrame()
                if df_sk_sn.empty:
                    st.info("Selecciona al menos una fecha con datos disponibles.")
                else:
                    df_sk_sn["fecha_str"] = df_sk_sn["fecha"].dt.strftime("%Y-%m-%d")
                    with st.expander("🎯 Filtrar nodos específicos por variable (Central de abasto, Entidad, Cultivo)", expanded=False):
                        nf_c1, nf_c2, nf_c3 = st.columns(3)
                        with nf_c1:
                            sel_centrales_nodos = st.multiselect("🏪 Central(es) de abasto", options=sorted(df_sk_sn["central_abasto"].dropna().unique().tolist()), default=[], key="sniim_nodos_central")
                        with nf_c2:
                            sel_entidades_nodos = st.multiselect("📍 Entidad(es) de origen", options=sorted(df_sk_sn["entidad"].dropna().unique().tolist()), default=[], key="sniim_nodos_entidad")
                        with nf_c3:
                            sel_cultivos_nodos = st.multiselect("🥕 Cultivo(s)", options=sorted(df_sk_sn["producto"].dropna().unique().tolist()), default=[], key="sniim_nodos_cultivo")

                    if sel_centrales_nodos:
                        df_sk_sn = df_sk_sn[df_sk_sn["central_abasto"].isin(sel_centrales_nodos)].copy()
                    if sel_entidades_nodos:
                        df_sk_sn = df_sk_sn[df_sk_sn["entidad"].isin(sel_entidades_nodos)].copy()
                    if sel_cultivos_nodos:
                        df_sk_sn = df_sk_sn[df_sk_sn["producto"].isin(sel_cultivos_nodos)].copy()

                    if df_sk_sn.empty:
                        st.warning("No hay registros que coincidan con los nodos seleccionados.")
                    else:
                        prom_sel = float(df_sk_sn["precio_promedio"].mean())
                        s1, s2, s3, s4 = st.columns(4)
                        s1.metric("💲 Promedio general (selección)", f"${prom_sel:,.2f}")
                        s2.metric("⬇️ Precio mínimo", f"${float(df_sk_sn['precio_promedio'].min()):,.2f}")
                        s3.metric("⬆️ Precio máximo", f"${float(df_sk_sn['precio_promedio'].max()):,.2f}")
                        s4.metric("🏷️ Precios distintos", f"{int(df_sk_sn['precio_promedio'].round(2).nunique())}")

                        if tipo_vista_sn == "🔀 Diagrama Sankey":
                            if unidad_sel_sniim == "Todas" and df_sk_sn["unidad"].nunique() > 1:
                                unidades_mezcladas = ", ".join(sorted(df_sk_sn["unidad"].dropna().unique().tolist()))
                                st.markdown(
                                    f"""
                                    <div class="alerta-preventiva-box">
                                        ⚠️ <strong>Unidades mezcladas en la vista actual:</strong> Se están promediando precios de distintas presentaciones
                                        (<em>{unidades_mezcladas}</em>). Selecciona una presentación específica en <strong>⚖️ Unidad de medida</strong>
                                        para evitar mezclar precios por kilogramo con cajas o bultos.
                                    </div>
                                    """,
                                    unsafe_allow_html=True,
                                )

                            VARS_COMBINABLES = [
                                ("central_abasto", "Central de abasto"),
                                ("precio_entidad", "Precio por entidad"),
                                ("precio_central", "Precio por central de abasto"),
                            ]
                            FLUJOS_SNIIM = {}
                            for k_perm in (3, 2, 1):
                                for perm in itertools.permutations(VARS_COMBINABLES, k_perm):
                                    etiqueta = f"{k_perm + 2} vars: Fecha → Precio promedio → " + " → ".join(p[1] for p in perm)
                                    FLUJOS_SNIIM[etiqueta] = ["fecha_str", "precio_prom_fecha"] + [p[0] for p in perm]

                            sk_o1, sk_o2 = st.columns([2.6, 1.1])
                            with sk_o1:
                                orden_sniim_sk = st.selectbox("🔄 Orden del flujo Sankey", options=list(FLUJOS_SNIIM.keys()), key="sniim_orden_sankey")
                            with sk_o2:
                                st.write("")
                                mostrar_nodo_prom = st.checkbox("➕ Mantener nodo de Promedio final", value=True, key="sniim_mostrar_nodo_prom")

                            df_sk_plot = df_sk_sn.copy()
                            niveles_base = list(FLUJOS_SNIIM[orden_sniim_sk])

                            # 1. Aplicar filtro Top N antes de calcular etiquetas de promedio para mantener congruencia
                            if "central_abasto" in niveles_base and not sel_centrales_nodos:
                                top_cent_sk = (
                                    df_sk_plot.groupby("central_abasto", as_index=False)["precio_promedio"]
                                    .mean()
                                    .sort_values("precio_promedio", ascending=False)
                                    .head(top_n_sn_sk)
                                )
                                df_sk_plot = df_sk_plot[df_sk_plot["central_abasto"].isin(set(top_cent_sk["central_abasto"]))].copy()

                            if "precio_entidad" in niveles_base and not sel_entidades_nodos:
                                top_ent_sk = (
                                    df_sk_plot.groupby("entidad", as_index=False)["precio_promedio"]
                                    .mean()
                                    .sort_values("precio_promedio", ascending=False)
                                    .head(top_n_sn_sk)
                                )
                                df_sk_plot = df_sk_plot[df_sk_plot["entidad"].isin(set(top_ent_sk["entidad"]))].copy()

                            # 2. Calcular promedios sobre el conjunto ya filtrado
                            prom_plot_global = float(df_sk_plot["precio_promedio"].mean())
                            df_sk_plot["precio_prom_fecha"] = (
                                df_sk_plot.groupby("fecha_str")["precio_promedio"]
                                .transform("mean")
                                .map(lambda v: f"Prom. ${v:,.2f}")
                            )
                            prom_ent = df_sk_plot.groupby(["fecha_str", "entidad"])["precio_promedio"].transform("mean")
                            df_sk_plot["precio_entidad"] = (
                                df_sk_plot["entidad"].astype(str) + " ($" + prom_ent.map(lambda v: f"{v:,.2f}") + ")"
                            )
                            df_sk_plot["precio_central"] = df_sk_plot["precio_promedio"].map(lambda v: f"${v:,.2f}")
                            df_sk_plot["nodo_promedio"] = f"Promedio final: ${prom_plot_global:,.2f}"

                            niveles_sn = niveles_base + (["nodo_promedio"] if mostrar_nodo_prom else [])
                            if "precio_central" in niveles_sn:
                                top_pc = (
                                    df_sk_plot.groupby("precio_central", as_index=False)["precio_promedio"]
                                    .mean()
                                    .sort_values("precio_promedio", ascending=False)
                                    .head(top_n_sn_sk)
                                )
                                df_sk_plot = df_sk_plot[df_sk_plot["precio_central"].isin(set(top_pc["precio_central"]))].copy()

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

                            # 3. Calcular promedio, mínimo, máximo y conteo real por cada nodo
                            stats_nodo_sn: dict[str, dict] = {}
                            for c_n in niveles_sn:
                                col_nodo = f"n_{c_n}"
                                df_sk_plot[col_nodo] = f"{pref_map_sn[c_n]}|" + df_sk_plot[c_n].astype(str)
                                grp_n = df_sk_plot.groupby(col_nodo)["precio_promedio"].agg(["mean", "min", "max", "count"])
                                for k_nodo, r_st in grp_n.iterrows():
                                    stats_nodo_sn[k_nodo] = {
                                        "mean": float(r_st["mean"]),
                                        "min": float(r_st["min"]),
                                        "max": float(r_st["max"]),
                                        "count": int(r_st["count"]),
                                    }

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
                                lbl_sn_hover, col_sn, cmap_sn = [], [], {}
                                for n in nodos_sn:
                                    p_n, e_n = n.split("|", 1)
                                    hx = pal_sn[p_n][cnt_sn[p_n] % len(pal_sn[p_n])]
                                    cnt_sn[p_n] += 1
                                    st_n = stats_nodo_sn.get(n, {"mean": 0.0, "min": 0.0, "max": 0.0, "count": 0})
                                    if p_n == "M":
                                        hover_txt = (
                                            f"<b>{e_n}</b><br>"
                                            f"Precio promedio: <b>${st_n['mean']:,.2f}</b><br>"
                                            f"Rango: ${st_n['min']:,.2f} – ${st_n['max']:,.2f} ({st_n['count']} reg.)"
                                        )
                                    else:
                                        hover_txt = (
                                            f"<b>{e_n}</b><br>"
                                            f"Promedio del grupo: <b>${st_n['mean']:,.2f}</b> ({st_n['count']} reg.)"
                                        )
                                    lbl_sn_hover.append(hover_txt)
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

                                x_cols_rel = (
                                    ([0.001, 0.14] + [0.14 + (0.859 * (i / (n_cols_sn - 2))) for i in range(1, n_cols_sn - 1)])
                                    if n_cols_sn >= 3
                                    else [0.001, 0.999]
                                )
                                x_cols_rel[-1] = 0.999

                                x_dom_0, x_dom_1, y_dom_0, y_dom_1 = 0.14, 0.84, 0.03, 0.91
                                node_x_sn, node_y_sn, node_labels_sn_plot, anotaciones_sn = [], [], [], []
                                for col_i, pref_col in enumerate(prefijos_ord_sn):
                                    anotaciones_sn.append(
                                        dict(
                                            x=x_dom_0 + x_cols_rel[col_i] * (x_dom_1 - x_dom_0),
                                            y=0.97,
                                            xref="paper",
                                            yref="paper",
                                            text=f"<b>{nombres_nivel_sn.get(pref_col, '')}</b>",
                                            showarrow=False,
                                            xanchor="center",
                                            font=dict(color="#d4af37", size=12),
                                        )
                                    )

                                def _acortar(txt: str, max_len: int = 24) -> str:
                                    return txt if len(txt) <= max_len else txt[: max_len - 1] + "…"

                                for n in nodos_sn:
                                    pref_n, etiq_n = n.split("|", 1)
                                    col_i = prefijos_ord_sn.index(pref_n)
                                    lista_col = nodos_por_col_sn[pref_n]
                                    pos_i, n_en_col = lista_col.index(n), len(lista_col)
                                    x_rel = x_cols_rel[col_i]
                                    y_rel = (
                                        (0.5 if n_en_col == 1 else (0.38 + 0.24 * (pos_i / (n_en_col - 1))))
                                        if col_i == 0
                                        else (0.5 if n_en_col == 1 else (0.02 + 0.96 * (pos_i / (n_en_col - 1))))
                                    )
                                    node_x_sn.append(x_rel)
                                    node_y_sn.append(y_rel)
                                    y_paper = y_dom_1 - y_rel * (y_dom_1 - y_dom_0)

                                    if pref_n == "M":
                                        prom_m = stats_nodo_sn.get(n, {}).get("mean", 0.0)
                                        etiq_mostrar = f"{_acortar(etiq_n, 18)} (${prom_m:,.2f})"
                                    else:
                                        etiq_mostrar = etiq_n

                                    if col_i == 0:
                                        node_labels_sn_plot.append("")
                                        anotaciones_sn.append(
                                            dict(
                                                x=x_dom_0 - 0.012,
                                                y=y_paper,
                                                xref="paper",
                                                yref="paper",
                                                text=f"<b>{etiq_n}</b>",
                                                showarrow=False,
                                                xanchor="right",
                                                yanchor="middle",
                                                bgcolor="rgba(11, 19, 37, 0.85)",
                                                borderpad=3,
                                                font=dict(color="#fde68a", size=11),
                                            )
                                        )
                                    elif col_i == n_cols_sn - 1:
                                        node_labels_sn_plot.append("")
                                        anotaciones_sn.append(
                                            dict(
                                                x=x_dom_1 + 0.012,
                                                y=y_paper,
                                                xref="paper",
                                                yref="paper",
                                                text=_acortar(etiq_mostrar, 28),
                                                showarrow=False,
                                                xanchor="left",
                                                yanchor="middle",
                                                bgcolor="rgba(11, 19, 37, 0.85)",
                                                borderpad=3,
                                                font=dict(color="#ffffff", size=11),
                                            )
                                        )
                                    else:
                                        node_labels_sn_plot.append(_acortar(etiq_mostrar, 26))

                                alto_dinamico = max(560, min(880, max((len(v) for v in nodos_por_col_sn.values()), default=6) * 36))
                                fig_sn_sk = go.Figure(
                                    data=[
                                        go.Sankey(
                                            arrangement="freeform",
                                            domain=dict(x=[x_dom_0, x_dom_1], y=[y_dom_0, y_dom_1]),
                                            textfont=dict(color="#ffffff", size=12, family="Arial, sans-serif"),
                                            node=dict(
                                                pad=20,
                                                thickness=16,
                                                line=dict(color="#0b1325", width=1.0),
                                                label=node_labels_sn_plot,
                                                x=node_x_sn,
                                                y=node_y_sn,
                                                color=col_sn,
                                                customdata=lbl_sn_hover,
                                                hovertemplate="%{customdata}<extra></extra>",
                                            ),
                                            link=dict(
                                                source=[idx_sn[s] for s in links_sn["src"]],
                                                target=[idx_sn[t] for t in links_sn["tgt"]],
                                                value=links_sn["val"].tolist(),
                                                color=[hex_to_rgba(cmap_sn.get(s, "#94a3b8"), 0.28) for s in links_sn["src"]],
                                                hovertemplate="Tramo promedio: <b>$%{value:,.2f}</b><extra></extra>",
                                            ),
                                        )
                                    ]
                                )
                                fig_sn_sk.update_layout(
                                    title=dict(text=f"Sankey SNIIM ({unidad_sel_sniim}) — {orden_sniim_sk}", font=dict(color="#ffffff", size=15)),
                                    font=dict(color="#ffffff", size=12),
                                    paper_bgcolor="#0b1325",
                                    plot_bgcolor="#0b1325",
                                    annotations=anotaciones_sn,
                                    uirevision=f"sniim_sk_{orden_sniim_sk}_{mostrar_nodo_prom}_{'_'.join(fechas_sel_sn)}",
                                    margin=dict(l=15, r=15, t=55, b=15),
                                    height=alto_dinamico,
                                )
                                st.plotly_chart(fig_sn_sk, use_container_width=True, theme=None, config=PLOTLY_PNG_CONFIG_CHART, key="sniim_sankey_multifecha")

                        elif tipo_vista_sn == "📊 Barras Comparativas por Central":
                            df_bar_sn = df_sk_sn.groupby(["central_abasto", "fecha_str"], as_index=False)["precio_promedio"].mean().sort_values("precio_promedio", ascending=False)
                            top_cent = df_bar_sn.groupby("central_abasto")["precio_promedio"].mean().nlargest(top_n_sn_sk).index
                            df_bar_sn = df_bar_sn[df_bar_sn["central_abasto"].isin(top_cent)]
                            fig_b_sn = px.bar(df_bar_sn, x="precio_promedio", y="central_abasto", color="fecha_str", barmode="group", orientation="h", text_auto=".2f", labels={"precio_promedio": f"Precio ($/{unidad_sel_sniim})", "central_abasto": "Central de abasto", "fecha_str": "Fecha"})
                            fig_b_sn.add_vline(x=prom_sel, line_dash="dot", line_color="#22c55e", annotation_text=f"Promedio: ${prom_sel:,.2f}", annotation_font_color="#22c55e")
                            fig_b_sn.update_layout(template="plotly_dark", plot_bgcolor="#0b1325", paper_bgcolor="#0b1325", font=dict(color="#ffffff"), yaxis=dict(autorange="reversed"), margin=dict(l=20, r=40, t=35, b=20), height=520)
                            st.plotly_chart(fig_b_sn, use_container_width=True, theme=None, config=PLOTLY_PNG_CONFIG_CHART, key="sniim_barras_cmp")

                        elif tipo_vista_sn == "📦 Distribución de Precios (Boxplot)":
                            top_ent_box = df_sk_sn.groupby("entidad")["precio_promedio"].mean().nlargest(top_n_sn_sk).index
                            fig_box = px.box(df_sk_sn[df_sk_sn["entidad"].isin(top_ent_box)], x="entidad", y="precio_promedio", color="fecha_str", points="all", labels={"entidad": "Entidad", "precio_promedio": f"Precio ($/{unidad_sel_sniim})", "fecha_str": "Fecha"})
                            fig_box.add_hline(y=prom_sel, line_dash="dot", line_color="#22c55e", annotation_text=f"Promedio: ${prom_sel:,.2f}", annotation_font_color="#22c55e")
                            fig_box.update_layout(template="plotly_dark", plot_bgcolor="#0b1325", paper_bgcolor="#0b1325", font=dict(color="#ffffff"), margin=dict(l=20, r=20, t=35, b=20), height=500)
                            st.plotly_chart(fig_box, use_container_width=True, theme=None, config=PLOTLY_PNG_CONFIG_CHART, key="sniim_box_cmp")

                        else:
                            df_tabla_sn = df_sk_sn[["fecha_str", "producto", "calidad", "unidad", "entidad", "central_abasto", "precio_promedio"]].copy()
                            df_tabla_sn.columns = ["Fecha", "Cultivo", "Calidad", "Unidad", "Entidad", "Central de abasto", "Precio ($)"]
                            st.dataframe(df_tabla_sn.sort_values(["Fecha", "Precio ($)"], ascending=[False, False]).style.format({"Precio ($)": "${:,.2f}"}), use_container_width=True, hide_index=True, height=460)

            with tab_desc:
                st.markdown("Descarga los datos filtrados de precios históricos, el detalle multi-fecha o la tabla de pronóstico futuro.")
                dl_c1, dl_c2, dl_c3 = st.columns(3)

                df_hist_exp = df_sn.copy()
                df_hist_exp["fecha"] = df_hist_exp["fecha"].dt.strftime("%Y-%m-%d")

                with dl_c1:
                    st.markdown("**1. Histórico SNIIM filtrado**")
                    st.download_button("⬇️ Descargar Histórico (CSV)", data=df_hist_exp.to_csv(index=False).encode("utf-8-sig"), file_name="sniim_historico_filtrado.csv", mime="text/csv", use_container_width=True, key="dl_sniim_hist_csv")
                    xlsx_hist = df_a_excel_bytes(df_hist_exp, "Historico_SNIIM")
                    if xlsx_hist:
                        st.download_button("⬇️ Descargar Histórico (Excel)", data=xlsx_hist, file_name="sniim_historico_filtrado.xlsx", mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", use_container_width=True, key="dl_sniim_hist_xlsx")
                    png_sniim = generar_grafica_png_sniim(df_sn, ", ".join(prod_sel_sniim[:2]) or "SNIIM", unidad_sel_sniim)
                    if png_sniim:
                        st.download_button("🖼️ Descargar Gráfica por Central (PNG 300 DPI)", data=png_sniim, file_name="precio_por_central_sniim.png", mime="image/png", use_container_width=True, key="dl_sniim_exec_png")

                with dl_c2:
                    st.markdown("**2. Pronóstico de precios futuros**")
                    if not df_pron_export.empty:
                        st.download_button("⬇️ Descargar Pronóstico (CSV)", data=df_pron_export.to_csv(index=False).encode("utf-8-sig"), file_name="sniim_pronostico_precios.csv", mime="text/csv", use_container_width=True, key="dl_sniim_pron_csv")
                        xlsx_pron = df_a_excel_bytes(df_pron_export, "Pronostico_SNIIM")
                        if xlsx_pron:
                            st.download_button("⬇️ Descargar Pronóstico (Excel)", data=xlsx_pron, file_name="sniim_pronostico_precios.xlsx", mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", use_container_width=True, key="dl_sniim_pron_xlsx")
                    else:
                        st.info("Sin suficientes observaciones para exportar pronóstico.")

                with dl_c3:
                    st.markdown("**3. Selección Multi-Fecha**")
                    if not df_sk_sn.empty:
                        df_mf_exp = df_sk_sn[["fecha_str", "producto", "calidad", "unidad", "entidad", "central_abasto", "precio_promedio"]].copy()
                        st.download_button("⬇️ Descargar Multi-Fecha (CSV)", data=df_mf_exp.to_csv(index=False).encode("utf-8-sig"), file_name="sniim_multifecha.csv", mime="text/csv", use_container_width=True, key="dl_sniim_mf_csv")
                        xlsx_mf = df_a_excel_bytes(df_mf_exp, "MultiFecha_SNIIM")
                        if xlsx_mf:
                            st.download_button("⬇️ Descargar Multi-Fecha (Excel)", data=xlsx_mf, file_name="sniim_multifecha.xlsx", mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", use_container_width=True, key="dl_sniim_mf_xlsx")
                    else:
                        st.info("Selecciona al menos una fecha en la pestaña Multi-Fecha.")

elif modulo_activo == "🌎 Balanza Comercial":
    # =============================================================================
    # 7. SECCIÓN 4: BALANZA COMERCIAL AGROALIMENTARIA (DATAMÉXICO / PARQUET)
    # =============================================================================
    st.markdown("---")
    st.markdown("<h4 style='color: #d4af37 !important;'>4. Balanza Comercial Agroalimentaria (Exportaciones vs. Importaciones)</h4>", unsafe_allow_html=True)

    df_balanza = cargar_balanza_agro()

    if df_balanza.empty:
        st.info("ℹ️ Configura `BALANZA_PARQUET_URL` en `db.py` (o en Secrets) con la URL pública de Supabase Storage para visualizar la balanza comercial.")
    else:
        anio_min_b, anio_max_b = int(df_balanza["anio"].min()), int(df_balanza["anio"].max())

        df_balanza["subsector"] = df_balanza["capitulo"].apply(clasificar_subsector_agro)
        subsectores_disp = ["Agrícola", "Agroindustrial", "Pecuario y Apícola", "Pesquero"]

        sub_sel = st.multiselect(
            "🧩 Subsector(es) agroalimentario(s) [elige 1, 2, 3 o los 4]",
            options=subsectores_disp,
            default=subsectores_disp,
            key="balanza_subsectores",
        )

        df_b_sub = df_balanza[df_balanza["subsector"].isin(sub_sel)] if sub_sel else df_balanza

        with st.expander("🔎 Ver qué capítulos y fracciones componen los subsectores seleccionados", expanded=False):
            comp_df = (
                df_b_sub.groupby(["subsector", "capitulo_nom"], as_index=False)["fraccion_hs"]
                .nunique()
                .rename(columns={"subsector": "Subsector", "capitulo_nom": "Capítulo LIGIE", "fraccion_hs": "Fracciones únicas"})
                .sort_values(["Subsector", "Capítulo LIGIE"])
            )
            st.dataframe(comp_df, use_container_width=True, hide_index=True)

        b_c1, b_c2, b_c3, b_c4 = st.columns([0.9, 1.2, 1.7, 1.1])
        with b_c1:
            anios_b = st.slider("📅 Rango de años", anio_min_b, anio_max_b, (anio_min_b, anio_max_b), key="balanza_anios")
        with b_c2:
            caps_disp = sorted(df_b_sub["capitulo_nom"].dropna().unique().tolist())
            caps_sel = st.multiselect("📦 Capítulo(s) HS2", options=caps_disp, default=[], placeholder="Todos los capítulos...", key="balanza_caps")
        with b_c3:
            df_b_tmp = df_b_sub[df_b_sub["capitulo_nom"].isin(caps_sel)] if caps_sel else df_b_sub
            fracciones_disp = sorted(df_b_tmp["fraccion_nico"].dropna().unique().tolist())
            fracciones_sel = st.multiselect(
                "🔖 Fracción arancelaria + NICO",
                options=fracciones_disp,
                default=[],
                placeholder="Escribe fracción, NICO o producto...",
                key="balanza_fracciones_nico",
            )
        with b_c4:
            paises_disp = sorted(df_b_sub["pais_socio"].dropna().unique().tolist())
            paises_sel = st.multiselect("🏳️ País(es) socio", options=paises_disp, default=[], placeholder="Todos los países...", key="balanza_paises")

        df_bf = df_b_sub[df_b_sub["anio"].between(anios_b[0], anios_b[1])].copy()

        if caps_sel:
            df_bf = df_bf[df_bf["capitulo_nom"].isin(caps_sel)]
        if fracciones_sel:
            df_bf = df_bf[df_bf["fraccion_nico"].isin(fracciones_sel)]
        if paises_sel:
            df_bf = df_bf[df_bf["pais_socio"].isin(paises_sel)]

        if df_bf.empty:
            st.warning("Sin registros comerciales para esta combinación de filtros.")
        else:
            # Normalizar detección de Exportación / Importación
            es_exp = df_bf["flujo"].str.lower().str.contains("export")
            es_imp = df_bf["flujo"].str.lower().str.contains("import")

            total_exp = float(df_bf.loc[es_exp, "valor_usd"].sum())
            total_imp = float(df_bf.loc[es_imp, "valor_usd"].sum())
            saldo_neto = total_exp - total_imp
            cobertura = (total_exp / total_imp * 100.0) if total_imp > 0 else 0.0

            bk1, bk2, bk3, bk4 = st.columns(4)
            bk1.metric("📤 Exportaciones (USD)", f"${total_exp / 1e6:,.1f} M")
            bk2.metric("📥 Importaciones (USD)", f"${total_imp / 1e6:,.1f} M")
            bk3.metric(
                "⚖️ Saldo Comercial (USD)",
                f"${saldo_neto / 1e6:+,.1f} M",
                "Superávit" if saldo_neto >= 0 else "Déficit",
            )
            bk4.metric("📊 Tasa de Cobertura", f"{cobertura:,.1f}%")

            MESES_NOM = {
                1: "Enero", 2: "Febrero", 3: "Marzo", 4: "Abril",
                5: "Mayo", 6: "Junio", 7: "Julio", 8: "Agosto",
                9: "Septiembre", 10: "Octubre", 11: "Noviembre", 12: "Diciembre",
            }

            tab_bal_ev, tab_bal_mensual, tab_bal_analisis, tab_bal_sk, tab_bal_top = st.tabs([
                    "📊 Evolución de la Balanza",
                    "📅 Mensual y Acumulado",
                    "📋 Análisis y Comportamiento Ejecutivo",
                    "🔀 Flujo Comercial (Sankey)",
                    "🌍 Top Socios, Productos y Descarga",
                ])

            with tab_bal_ev:
                df_anual = (
                    df_bf.assign(
                        exp_usd=np.where(es_exp, df_bf["valor_usd"], 0.0),
                        imp_usd=np.where(es_imp, df_bf["valor_usd"], 0.0),
                    )
                    .groupby("anio", as_index=False)[["exp_usd", "imp_usd"]]
                    .sum()
                    .sort_values("anio")
                )
                df_anual["saldo_usd"] = df_anual["exp_usd"] - df_anual["imp_usd"]

                fig_bal = go.Figure()
                fig_bal.add_trace(
                    go.Bar(
                        x=df_anual["anio"],
                        y=df_anual["exp_usd"] / 1e6,
                        name="Exportaciones (M USD)",
                        marker_color="#22c55e",
                        hovertemplate="Año %{x}<br>Exportaciones: $%{y:,.2f} M USD<extra></extra>",
                    )
                )
                fig_bal.add_trace(
                    go.Bar(
                        x=df_anual["anio"],
                        y=-(df_anual["imp_usd"] / 1e6),
                        name="Importaciones (M USD)",
                        marker_color="#ef4444",
                        hovertemplate="Año %{x}<br>Importaciones: $%{customdata:,.2f} M USD<extra></extra>",
                        customdata=df_anual["imp_usd"] / 1e6,
                    )
                )
                fig_bal.add_trace(
                    go.Scatter(
                        x=df_anual["anio"],
                        y=df_anual["saldo_usd"] / 1e6,
                        name="Saldo Comercial (M USD)",
                        mode="lines+markers",
                        line=dict(color="#d4af37", width=3),
                        marker=dict(size=8, color="#facc15", line=dict(width=1.5, color="#0b1325")),
                        hovertemplate="Año %{x}<br>Saldo: $%{y:+,.2f} M USD<extra></extra>",
                    )
                )
                fig_bal.add_hline(y=0, line_color="#64748b", line_width=1)
                fig_bal.update_layout(
                    template="plotly_dark",
                    barmode="relative",
                    plot_bgcolor="#0b1325",
                    paper_bgcolor="#0b1325",
                    font=dict(color="#ffffff"),
                    hovermode="x unified",
                    xaxis=dict(title="Año", dtick=1, showgrid=False, tickfont=dict(color="#ffffff")),
                    yaxis=dict(title="Millones de USD", showgrid=False, tickfont=dict(color="#ffffff")),
                    legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0),
                    margin=dict(l=20, r=20, t=35, b=20),
                    height=460,
                )
                st.plotly_chart(fig_bal, use_container_width=True, theme=None, config=PLOTLY_PNG_CONFIG_CHART, key="balanza_evolucion")
            with tab_bal_mensual:
                df_mensual = cargar_balanza_mensual()
                if df_mensual.empty:
                    st.info("ℹ️ Ejecuta `actualizar_balanza_mensual.py` para generar y subir `comercio_agro_mensual.parquet` a Supabase Storage.")
                else:
                    df_mensual["subsector"] = df_mensual["capitulo"].apply(clasificar_subsector_agro)
                    df_mf = df_mensual.copy()
                    if sub_sel:
                        df_mf = df_mf[df_mf["subsector"].isin(sub_sel)]
                    if caps_sel:
                        df_mf = df_mf[df_mf["capitulo_nom"].isin(caps_sel)]
                    if fracciones_sel:
                        pares_sel = []
                        for item in fracciones_sel:
                            cod_txt = item.split(" | ", 1)[0].strip()
                            partes_cod = cod_txt.split("-", 1)
                            hs_dig = "".join(c for c in partes_cod[0] if c.isdigit())
                            nico_dig = "".join(c for c in partes_cod[1] if c.isdigit()).zfill(2) if len(partes_cod) > 1 else "00"
                            if hs_dig:
                                pares_sel.append((hs_dig, nico_dig))

                        if pares_sel:
                            mask_frac = pd.Series(False, index=df_mf.index)
                            tiene_nicos_reales = "nico" in df_mf.columns and (df_mf["nico"] != "00").any()
                            for hs_dig, nico_dig in pares_sel:
                                cond_hs = df_mf["fraccion_hs"].str.startswith(hs_dig, na=False)
                                if nico_dig != "00" and tiene_nicos_reales:
                                    cond_hs = cond_hs & (df_mf["nico"] == nico_dig)
                                mask_frac = mask_frac | cond_hs
                            df_mf = df_mf[mask_frac]
                    if paises_sel:
                        df_mf = df_mf[df_mf["pais_socio"].isin(paises_sel)]

                    if df_mf.empty:
                        st.warning("Sin registros mensuales para los filtros seleccionados.")
                    else:
                        anios_m_disp = sorted(df_mf["anio"].dropna().unique().astype(int).tolist())
                        default_anios_m = anios_m_disp[-3:] if len(anios_m_disp) >= 3 else anios_m_disp

                        es_exp_m = df_mf["flujo"].str.lower().str.contains("export")
                        es_imp_m = df_mf["flujo"].str.lower().str.contains("import")
                        df_m_base = df_mf.assign(
                            exp_m=np.where(es_exp_m, df_mf["valor_usd"] / 1e6, 0.0),
                            imp_m=np.where(es_imp_m, df_mf["valor_usd"] / 1e6, 0.0),
                        )

                        modo_vista_m = st.radio(
                            "📊 Modo de análisis temporal",
                            ["📆 Por Mes (comparativa entre meses y años)", "📈 Acumulado al Mes (Enero – Mes corte)"],
                            horizontal=True,
                            key="bal_modo_mensual",
                        )

                        if modo_vista_m.startswith("📆"):
                            mc1, mc2 = st.columns([1.2, 1.4])
                            with mc1:
                                anios_m_sel = st.multiselect("📅 Años a comparar", options=anios_m_disp, default=default_anios_m, key="bal_m_anios")
                            with mc2:
                                meses_m_sel = st.multiselect(
                                    "🗓️ Meses a incluir (vacío = todos)",
                                    options=list(MESES_NOM.keys()),
                                    default=[],
                                    format_func=lambda m: MESES_NOM[m],
                                    key="bal_m_meses",
                                )

                            df_pm = df_m_base[df_m_base["anio"].isin(anios_m_sel)].copy()
                            if meses_m_sel:
                                df_pm = df_pm[df_pm["mes"].isin(meses_m_sel)]

                            if df_pm.empty:
                                st.info("Sin datos mensuales para la selección actual.")
                            else:
                                df_pm_agg = df_pm.groupby(["anio", "mes"], as_index=False)[["exp_m", "imp_m"]].sum().sort_values(["anio", "mes"])
                                df_pm_agg["saldo_m"] = df_pm_agg["exp_m"] - df_pm_agg["imp_m"]
                                df_pm_agg["mes_nom"] = df_pm_agg["mes"].map(MESES_NOM)
                                df_pm_agg["anio_str"] = df_pm_agg["anio"].astype(str)

                                df_pm_agg = df_pm_agg.sort_values(["mes", "anio"])
                                # Solo calcula variación interanual cuando existe el año calendario inmediato anterior.
                                for _var, _col in (("var_exp_pct", "exp_m"), ("var_imp_pct", "imp_m")):
                                    _prev = df_pm_agg[["anio", "mes", _col]].copy()
                                    _prev["anio"] = _prev["anio"] + 1
                                    _prev = _prev.rename(columns={_col: "_valor_prev"})
                                    df_pm_agg = df_pm_agg.merge(_prev, on=["anio", "mes"], how="left")
                                    df_pm_agg[_var] = np.where(
                                        df_pm_agg["_valor_prev"].notna() & (df_pm_agg["_valor_prev"] != 0),
                                        (df_pm_agg[_col] / df_pm_agg["_valor_prev"] - 1) * 100.0,
                                        np.nan,
                                    )
                                    df_pm_agg = df_pm_agg.drop(columns=["_valor_prev"])

                                flujo_graf_m = st.selectbox("🔎 Variable a graficar", ["Exportaciones (MDD)", "Importaciones (MDD)", "Saldo (MDD)"], key="bal_m_var_graf")
                                col_y_m = {"Exportaciones (MDD)": "exp_m", "Importaciones (MDD)": "imp_m", "Saldo (MDD)": "saldo_m"}[flujo_graf_m]
                                orden_meses_graf = [MESES_NOM[m] for m in sorted(df_pm_agg["mes"].unique())]

                                fig_pm = px.line(
                                    df_pm_agg.sort_values(["anio", "mes"]),
                                    x="mes_nom", y=col_y_m, color="anio_str", markers=True,
                                    category_orders={"mes_nom": orden_meses_graf},
                                    labels={"mes_nom": "Mes", col_y_m: flujo_graf_m, "anio_str": "Año"},
                                )
                                fig_pm.update_layout(
                                    template="plotly_dark", plot_bgcolor="#0b1325", paper_bgcolor="#0b1325",
                                    font=dict(color="#ffffff"), hovermode="x unified",
                                    margin=dict(l=20, r=20, t=35, b=20), height=420,
                                )
                                st.plotly_chart(fig_pm, use_container_width=True, theme=None, config=PLOTLY_PNG_CONFIG_CHART, key="bal_mensual_chart")

                                st.dataframe(
                                    df_pm_agg.sort_values(["mes", "anio"])[["mes_nom", "anio", "exp_m", "var_exp_pct", "imp_m", "var_imp_pct", "saldo_m"]]
                                    .rename(columns={
                                        "mes_nom": "Mes", "anio": "Año", "exp_m": "Exportaciones (MDD)",
                                        "var_exp_pct": "Var. Exp (%)", "imp_m": "Importaciones (MDD)",
                                        "var_imp_pct": "Var. Imp (%)", "saldo_m": "Saldo (MDD)",
                                    })
                                    .style.format({
                                        "Exportaciones (MDD)": "${:,.1f}", "Importaciones (MDD)": "${:,.1f}",
                                        "Saldo (MDD)": "${:+,.1f}", "Var. Exp (%)": "{:+.1f}%", "Var. Imp (%)": "{:+.1f}%",
                                    }, na_rep="N/D"),
                                    use_container_width=True, hide_index=True,
                                )
                        else:
                            ac1, ac2 = st.columns([1.1, 1.5])
                            with ac1:
                                mes_corte_ac = st.selectbox(
                                    "📆 Acumulado desde Enero hasta:",
                                    options=list(MESES_NOM.keys()),
                                    index=8,
                                    format_func=lambda m: f"Enero – {MESES_NOM[m]}",
                                    key="bal_ac_mes_corte",
                                )
                            with ac2:
                                anios_ac_sel = st.multiselect("📅 Años a comparar", options=anios_m_disp, default=default_anios_m, key="bal_ac_anios")

                            df_ac = df_m_base[(df_m_base["anio"].isin(anios_ac_sel)) & (df_m_base["mes"] <= mes_corte_ac)].copy()
                            if df_ac.empty:
                                st.info("Sin datos acumulados para los años y mes de corte seleccionados.")
                            else:
                                df_ac_agg = df_ac.groupby("anio", as_index=False)[["exp_m", "imp_m"]].sum().sort_values("anio")
                                df_ac_agg["saldo_m"] = df_ac_agg["exp_m"] - df_ac_agg["imp_m"]
                                df_ac_agg["comercio_m"] = df_ac_agg["exp_m"] + df_ac_agg["imp_m"]
                                # La variación solo es interanual si el año previo está presente y no es cero.
                                df_ac_agg["anio_previo"] = df_ac_agg["anio"] - 1
                                _prev_ac = df_ac_agg[["anio", "exp_m", "imp_m", "saldo_m"]].copy()
                                _prev_ac["anio"] = _prev_ac["anio"] + 1
                                _prev_ac = _prev_ac.rename(columns={"exp_m": "exp_prev", "imp_m": "imp_prev", "saldo_m": "saldo_prev"})
                                df_ac_agg = df_ac_agg.merge(_prev_ac, on="anio", how="left")
                                df_ac_agg["var_exp_pct"] = np.where(df_ac_agg["exp_prev"].notna() & (df_ac_agg["exp_prev"] != 0), (df_ac_agg["exp_m"] / df_ac_agg["exp_prev"] - 1) * 100.0, np.nan)
                                df_ac_agg["var_imp_pct"] = np.where(df_ac_agg["imp_prev"].notna() & (df_ac_agg["imp_prev"] != 0), (df_ac_agg["imp_m"] / df_ac_agg["imp_prev"] - 1) * 100.0, np.nan)
                                df_ac_agg["var_saldo_m"] = df_ac_agg["saldo_m"] - df_ac_agg["saldo_prev"]
                                df_ac_agg = df_ac_agg.drop(columns=["anio_previo", "exp_prev", "imp_prev", "saldo_prev"])
                                df_ac_agg["Periodo"] = df_ac_agg["anio"].astype(str).map(lambda a: f"Ene–{MESES_NOM[mes_corte_ac][:3]} {a}")

                                fig_ac = go.Figure()
                                fig_ac.add_trace(go.Bar(x=df_ac_agg["Periodo"], y=df_ac_agg["exp_m"], name="Exportaciones", marker_color="#22c55e", text=df_ac_agg["exp_m"].map(lambda v: f"${v:,.0f}"), textposition="outside"))
                                fig_ac.add_trace(go.Bar(x=df_ac_agg["Periodo"], y=df_ac_agg["imp_m"], name="Importaciones", marker_color="#ef4444", text=df_ac_agg["imp_m"].map(lambda v: f"${v:,.0f}"), textposition="outside"))
                                fig_ac.add_trace(go.Bar(x=df_ac_agg["Periodo"], y=df_ac_agg["saldo_m"], name="Saldo", marker_color="#d4af37", text=df_ac_agg["saldo_m"].map(lambda v: f"${v:+,.0f}"), textposition="outside"))
                                fig_ac.update_layout(
                                    template="plotly_dark", barmode="group", plot_bgcolor="#0b1325", paper_bgcolor="#0b1325",
                                    font=dict(color="#ffffff"), yaxis=dict(title="Millones de USD", showgrid=False),
                                    xaxis=dict(title="", showgrid=False), legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0),
                                    margin=dict(l=20, r=20, t=40, b=20), height=420,
                                )
                                st.plotly_chart(fig_ac, use_container_width=True, theme=None, config=PLOTLY_PNG_CONFIG_CHART, key="bal_acumulado_chart")

                                st.dataframe(
                                    df_ac_agg[["Periodo", "exp_m", "var_exp_pct", "imp_m", "var_imp_pct", "saldo_m", "var_saldo_m", "comercio_m"]]
                                    .rename(columns={
                                        "exp_m": "Exportaciones (MDD)", "var_exp_pct": "Var. Exp (%)",
                                        "imp_m": "Importaciones (MDD)", "var_imp_pct": "Var. Imp (%)",
                                        "saldo_m": "Saldo (MDD)", "var_saldo_m": "Dif. Saldo (MDD)",
                                        "comercio_m": "Comercio Total (MDD)",
                                    })
                                    .style.format({
                                        "Exportaciones (MDD)": "${:,.1f}", "Importaciones (MDD)": "${:,.1f}",
                                        "Saldo (MDD)": "${:+,.1f}", "Dif. Saldo (MDD)": "${:+,.1f}",
                                        "Comercio Total (MDD)": "${:,.1f}", "Var. Exp (%)": "{:+.1f}%", "Var. Imp (%)": "{:+.1f}%",
                                    }, na_rep="Base"),
                                    use_container_width=True, hide_index=True,
                                )

            with tab_bal_analisis:
                anio_act = int(df_bf["anio"].max())
                anio_ant = anio_act - 1
                df_act = df_bf[df_bf["anio"] == anio_act].copy()
                df_ant = df_bf[df_bf["anio"] == anio_ant].copy()
                periodo_comparacion = "año completo"
                if "mes" in df_bf.columns and not df_act.empty:
                    meses_act = pd.to_numeric(df_act["mes"], errors="coerce").dropna()
                    if not meses_act.empty:
                        mes_corte_act = int(meses_act.max())
                        df_act = df_act[pd.to_numeric(df_act["mes"], errors="coerce") <= mes_corte_act].copy()
                        df_ant = df_ant[pd.to_numeric(df_ant["mes"], errors="coerce") <= mes_corte_act].copy()
                        periodo_comparacion = f"enero–{MESES_NOM.get(mes_corte_act, str(mes_corte_act))}"

                df_act["subsector"] = df_act["capitulo"].apply(clasificar_subsector_agro)
                exp_act = float(df_act.loc[df_act["flujo"].str.lower().str.contains("export"), "valor_usd"].sum()) / 1e6
                imp_act = float(df_act.loc[df_act["flujo"].str.lower().str.contains("import"), "valor_usd"].sum()) / 1e6
                saldo_act = exp_act - imp_act

                texto_comp = ""
                if not df_ant.empty:
                    exp_ant = float(df_ant.loc[df_ant["flujo"].str.lower().str.contains("export"), "valor_usd"].sum()) / 1e6
                    imp_ant = float(df_ant.loc[df_ant["flujo"].str.lower().str.contains("import"), "valor_usd"].sum()) / 1e6
                    saldo_ant = exp_ant - imp_ant
                    dif_saldo = saldo_act - saldo_ant
                    pct_exp = ((exp_act - exp_ant) / exp_ant * 100) if exp_ant != 0 else np.nan
                    pct_imp = ((imp_act - imp_ant) / imp_ant * 100) if imp_ant != 0 else np.nan
                    _txt_pct_exp = f"{pct_exp:+.1f}%" if pd.notna(pct_exp) else "N/D (base cero o faltante)"
                    _txt_pct_imp = f"{pct_imp:+.1f}%" if pd.notna(pct_imp) else "N/D (base cero o faltante)"
                    texto_comp = (
                        f" En la comparación equivalente ({periodo_comparacion}) respecto a <strong>{anio_ant}</strong>, el saldo varió en <strong>${dif_saldo:+,.1f} MDD</strong>, "
                        f"con exportaciones cambiando <strong>{_txt_pct_exp}</strong> e importaciones <strong>{_txt_pct_imp}</strong>."
                    )

                tipo_saldo = "superávit" if saldo_act >= 0 else "déficit"
                st.markdown(
                    f"""
                    <div class="analisis-box">
                        <strong>Análisis Ejecutivo de la Balanza Comercial Agroalimentaria ({anio_act})</strong><br><br>
                        En <strong>{anio_act}</strong>, la Balanza Comercial Agroalimentaria registró un
                        <strong>{tipo_saldo} de ${abs(saldo_act):,.1f} MDD</strong>, derivado de
                        <strong>${exp_act:,.1f} MDD</strong> en exportaciones y
                        <strong>${imp_act:,.1f} MDD</strong> en importaciones (comercio total de
                        <strong>${exp_act + imp_act:,.1f} MDD</strong>).{texto_comp}
                    </div>
                    """,
                    unsafe_allow_html=True,
                )

                st.markdown(f"#### 🧩 Comportamiento por Subsector ({anio_act}, MDD)")
                df_sub = (
                    df_act.assign(
                        Exportaciones=np.where(df_act["flujo"].str.lower().str.contains("export"), df_act["valor_usd"] / 1e6, 0.0),
                        Importaciones=np.where(df_act["flujo"].str.lower().str.contains("import"), df_act["valor_usd"] / 1e6, 0.0),
                    )
                    .groupby("subsector", as_index=False)[["Exportaciones", "Importaciones"]]
                    .sum()
                )
                df_sub["Saldo"] = df_sub["Exportaciones"] - df_sub["Importaciones"]
                df_sub["Comercio Total"] = df_sub["Exportaciones"] + df_sub["Importaciones"]
                df_sub = df_sub.sort_values("Saldo", ascending=False)

                st.dataframe(
                    df_sub.style.format({
                        "Exportaciones": "${:,.1f}",
                        "Importaciones": "${:,.1f}",
                        "Saldo": "${:+,.1f}",
                        "Comercio Total": "${:,.1f}",
                    }),
                    use_container_width=True,
                    hide_index=True,
                )

                df_prod_sal = (
                    df_act.assign(
                        exp_m=np.where(df_act["flujo"].str.lower().str.contains("export"), df_act["valor_usd"] / 1e6, 0.0),
                        imp_m=np.where(df_act["flujo"].str.lower().str.contains("import"), df_act["valor_usd"] / 1e6, 0.0),
                    )
                    .groupby(["subsector", "producto"], as_index=False)[["exp_m", "imp_m"]]
                    .sum()
                )
                df_prod_sal["saldo_m"] = df_prod_sal["exp_m"] - df_prod_sal["imp_m"]

                col_sup, col_def = st.columns(2)
                with col_sup:
                    st.markdown(f"#### 🟢 Top 8 Productos con Mayor Superávit ({anio_act})")
                    top_sup = df_prod_sal[df_prod_sal["saldo_m"] > 0].sort_values("saldo_m", ascending=False).head(8)
                    st.dataframe(
                        top_sup[["subsector", "producto", "saldo_m"]].rename(
                            columns={"subsector": "Subsector", "producto": "Producto", "saldo_m": "Superávit (MDD)"}
                        ).style.format({"Superávit (MDD)": "${:+,.1f}"}),
                        use_container_width=True,
                        hide_index=True,
                    )
                with col_def:
                    st.markdown(f"#### 🔴 Top 8 Productos con Mayor Déficit ({anio_act})")
                    top_def = df_prod_sal[df_prod_sal["saldo_m"] < 0].sort_values("saldo_m", ascending=True).head(8)
                    st.dataframe(
                        top_def[["subsector", "producto", "saldo_m"]].rename(
                            columns={"subsector": "Subsector", "producto": "Producto", "saldo_m": "Déficit (MDD)"}
                        ).style.format({"Déficit (MDD)": "${:+,.1f}"}),
                        use_container_width=True,
                        hide_index=True,
                    )

            with tab_bal_sk:
                FLUJOS_BALANZA_SANKEY = {
                    "Capítulo → País": ["capitulo_nom", "pais_socio"],
                    "País → Capítulo": ["pais_socio", "capitulo_nom"],
                    "Producto / Fracción → País": ["prod_etiqueta", "pais_socio"],
                    "País → Producto / Fracción": ["pais_socio", "prod_etiqueta"],
                    "Capítulo → Producto / Fracción → País": ["capitulo_nom", "prod_etiqueta", "pais_socio"],
                    "País → Capítulo → Producto / Fracción": ["pais_socio", "capitulo_nom", "prod_etiqueta"],
                    "Subsector → Capítulo → País": ["subsector", "capitulo_nom", "pais_socio"],
                    "País → Subsector → Capítulo": ["pais_socio", "subsector", "capitulo_nom"],
                }

                sk_b1, sk_b2, sk_b3 = st.columns([1.0, 1.6, 1.1])
                with sk_b1:
                    flujo_sk_sel = st.selectbox("🔄 Flujo a desglosar", ["Exportaciones", "Importaciones"], key="bal_sk_flujo")
                with sk_b2:
                    orden_bal_sk = st.selectbox("🔀 Orden del flujo", list(FLUJOS_BALANZA_SANKEY.keys()), key="bal_sk_orden")
                with sk_b3:
                    top_n_bal = st.slider("🏆 Máx. nodos por nivel", 4, 20, 10, 1, key="bal_sk_top")

                mask_f = es_exp if flujo_sk_sel == "Exportaciones" else es_imp
                df_bsk = df_bf[mask_f].copy()

                if df_bsk.empty:
                    st.info(f"Sin datos de {flujo_sk_sel.lower()} para el Sankey.")
                else:
                    if "subsector" not in df_bsk.columns:
                        df_bsk["subsector"] = df_bsk["capitulo"].apply(clasificar_subsector_agro)
                    if "fraccion_nico" in df_bsk.columns:
                        df_bsk["prod_etiqueta"] = df_bsk["fraccion_nico"].astype(str)
                    else:
                        df_bsk["prod_etiqueta"] = (
                            df_bsk["fraccion_hs"].astype(str) + "-" + df_bsk["nico"].astype(str) + " | " + df_bsk["producto"].astype(str)
                        )

                    dims_bal = FLUJOS_BALANZA_SANKEY[orden_bal_sk]
                    for dim_col in dims_bal:
                        top_vals = df_bsk.groupby(dim_col)["valor_usd"].sum().nlargest(top_n_bal).index
                        df_bsk = df_bsk[df_bsk[dim_col].isin(top_vals)].copy()

                    pref_bal = {
                        "subsector": "S",
                        "capitulo_nom": "C",
                        "prod_etiqueta": "P",
                        "pais_socio": "G",
                    }
                    nombres_nivel_bal = {
                        "S": "Subsector",
                        "C": "Capítulo HS2",
                        "P": "Fracción / Producto",
                        "G": "País socio",
                    }
                    paletas_bal = {
                        "S": ["#a855f7", "#8b5cf6", "#ec4899", "#06b6d4"],
                        "C": ["#22c55e", "#10b981", "#84cc16", "#16a34a", "#34d399", "#059669"],
                        "P": ["#f59e0b", "#eab308", "#fbbf24", "#f97316", "#fb923c", "#d97706"],
                        "G": ["#38bdf8", "#3b82f6", "#0ea5e9", "#818cf8", "#2dd4bf", "#60a5fa"],
                    }

                    for dim_col in dims_bal:
                        df_bsk[f"n_{dim_col}"] = f"{pref_bal[dim_col]}|" + df_bsk[dim_col].astype(str)

                    links_list_b = []
                    for i_b in range(len(dims_bal) - 1):
                        c_src = f"n_{dims_bal[i_b]}"
                        c_tgt = f"n_{dims_bal[i_b + 1]}"
                        agg_b = df_bsk.groupby([c_src, c_tgt], as_index=False)["valor_usd"].sum()
                        agg_b = agg_b.rename(columns={c_src: "src", c_tgt: "tgt"})
                        agg_b["val_m"] = agg_b["valor_usd"] / 1e6
                        links_list_b.append(agg_b)

                    links_b = pd.concat(links_list_b, ignore_index=True)
                    links_b = links_b[links_b["val_m"] > 0]

                    if links_b.empty:
                        st.info(f"Sin enlaces suficientes de {flujo_sk_sel.lower()} para construir el Sankey.")
                    else:
                        nodos_b = list(dict.fromkeys(links_b["src"].tolist() + links_b["tgt"].tolist()))
                        idx_b = {n: i for i, n in enumerate(nodos_b)}
                        cnt_b = {k: 0 for k in paletas_bal}
                        lbl_b_full, col_b, cmap_b = [], [], {}

                        for n in nodos_b:
                            p_n, e_n = n.split("|", 1)
                            pal = paletas_bal.get(p_n, ["#64748b"])
                            hx = pal[cnt_b[p_n] % len(pal)]
                            cnt_b[p_n] += 1
                            lbl_b_full.append(e_n)
                            col_b.append(hx)
                            cmap_b[n] = hx

                        prefijos_ord_b = [pref_bal[d] for d in dims_bal]
                        n_cols_b = len(prefijos_ord_b)
                        tot_src_b = links_b.groupby("src")["val_m"].sum().to_dict()
                        tot_tgt_b = links_b.groupby("tgt")["val_m"].sum().to_dict()
                        val_nodo_b = {n: max(tot_src_b.get(n, 0.0), tot_tgt_b.get(n, 0.0)) for n in nodos_b}

                        nodos_por_col_b = {p: [] for p in prefijos_ord_b}
                        for n in nodos_b:
                            p_n = n.split("|", 1)[0]
                            if p_n in nodos_por_col_b:
                                nodos_por_col_b[p_n].append(n)
                        for p_n in nodos_por_col_b:
                            nodos_por_col_b[p_n].sort(key=lambda x: val_nodo_b.get(x, 0.0), reverse=True)

                        # Márgenes amplios a izquierda y derecha para colocar los nombres fuera del diagrama
                        x_dom_0, x_dom_1, y_dom_0, y_dom_1 = 0.25, 0.75, 0.04, 0.90
                        node_x_b, node_y_b, node_labels_b_plot, anotaciones_b = [], [], [], []

                        for col_i, pref_col in enumerate(prefijos_ord_b):
                            x_col_rel = 0.001 if col_i == 0 else (0.999 if col_i == n_cols_b - 1 else col_i / (n_cols_b - 1))
                            anotaciones_b.append(
                                dict(
                                    x=x_dom_0 + x_col_rel * (x_dom_1 - x_dom_0),
                                    y=0.97,
                                    xref="paper",
                                    yref="paper",
                                    text=f"<b>{nombres_nivel_bal.get(pref_col, '')}</b>",
                                    showarrow=False,
                                    xanchor="center",
                                    font=dict(color="#d4af37", size=12),
                                )
                            )

                        def _acortar_bal(txt: str, max_len: int = 34) -> str:
                            return txt if len(txt) <= max_len else txt[: max_len - 1] + "…"

                        for n in nodos_b:
                            pref_n, etiq_n = n.split("|", 1)
                            col_i = prefijos_ord_b.index(pref_n)
                            lista_col = nodos_por_col_b[pref_n]
                            pos_i, n_en_col = lista_col.index(n), len(lista_col)
                            x_rel = 0.001 if col_i == 0 else (0.999 if col_i == n_cols_b - 1 else col_i / (n_cols_b - 1))
                            y_rel = 0.5 if n_en_col == 1 else (0.03 + 0.94 * (pos_i / (n_en_col - 1)))
                            node_x_b.append(x_rel)
                            node_y_b.append(y_rel)
                            y_paper = y_dom_1 - y_rel * (y_dom_1 - y_dom_0)

                            if col_i == 0:
                                node_labels_b_plot.append("")
                                anotaciones_b.append(
                                    dict(
                                        x=x_dom_0 - 0.012,
                                        y=y_paper,
                                        xref="paper",
                                        yref="paper",
                                        text=_acortar_bal(etiq_n, 34),
                                        showarrow=False,
                                        xanchor="right",
                                        yanchor="middle",
                                        bgcolor="rgba(11, 19, 37, 0.85)",
                                        borderpad=2,
                                        font=dict(color="#ffffff", size=11),
                                    )
                                )
                            elif col_i == n_cols_b - 1:
                                node_labels_b_plot.append("")
                                anotaciones_b.append(
                                    dict(
                                        x=x_dom_1 + 0.012,
                                        y=y_paper,
                                        xref="paper",
                                        yref="paper",
                                        text=_acortar_bal(etiq_n, 34),
                                        showarrow=False,
                                        xanchor="left",
                                        yanchor="middle",
                                        bgcolor="rgba(11, 19, 37, 0.85)",
                                        borderpad=2,
                                        font=dict(color="#ffffff", size=11),
                                    )
                                )
                            else:
                                node_labels_b_plot.append(_acortar_bal(etiq_n, 24))

                        alto_bal_sk = max(520, min(860, max((len(v) for v in nodos_por_col_b.values()), default=6) * 38))
                        fig_bsk = go.Figure(
                            data=[
                                go.Sankey(
                                    arrangement="freeform",
                                    domain=dict(x=[x_dom_0, x_dom_1], y=[y_dom_0, y_dom_1]),
                                    textfont=dict(color="#ffffff", size=11, family="Arial, sans-serif"),
                                    node=dict(
                                        pad=16,
                                        thickness=18,
                                        line=dict(color="#0b1325", width=0.8),
                                        label=node_labels_b_plot,
                                        x=node_x_b,
                                        y=node_y_b,
                                        color=col_b,
                                        customdata=lbl_b_full,
                                        hovertemplate="<b>%{customdata}</b><br>Total: $%{value:,.2f} M USD<extra></extra>",
                                    ),
                                    link=dict(
                                        source=[idx_b[s] for s in links_b["src"]],
                                        target=[idx_b[t] for t in links_b["tgt"]],
                                        value=links_b["val_m"].tolist(),
                                        color=[hex_to_rgba(cmap_b.get(s, "#22c55e"), 0.36) for s in links_b["src"]],
                                        hovertemplate="%{source.customdata} → %{target.customdata}<br>$%{value:,.2f} M USD<extra></extra>",
                                    ),
                                )
                            ]
                        )
                        fig_bsk.update_layout(
                            title=dict(
                                text=f"Flujo de {flujo_sk_sel} ({orden_bal_sk}, {anios_b[0]}–{anios_b[1]}) — Millones de USD",
                                font=dict(color="#ffffff", size=15),
                            ),
                            font=dict(color="#ffffff", size=12),
                            paper_bgcolor="#0b1325",
                            plot_bgcolor="#0b1325",
                            annotations=anotaciones_b,
                            uirevision=f"bal_sk_{flujo_sk_sel}_{orden_bal_sk}_{anios_b[0]}_{anios_b[1]}_{top_n_bal}",
                            margin=dict(l=15, r=15, t=55, b=15),
                            height=alto_bal_sk,
                        )
                        st.plotly_chart(fig_bsk, use_container_width=True, theme=None, config=PLOTLY_PNG_CONFIG_CHART, key="balanza_sankey")

            with tab_bal_top:
                tc1, tc2 = st.columns(2)
                with tc1:
                    st.markdown("#### 🌎 Top 10 Países Socios (M USD)")
                    df_top_paises = (
                        df_bf.assign(
                            exp_m=np.where(es_exp, df_bf["valor_usd"] / 1e6, 0.0),
                            imp_m=np.where(es_imp, df_bf["valor_usd"] / 1e6, 0.0),
                        )
                        .groupby("pais_socio", as_index=False)[["exp_m", "imp_m"]]
                        .sum()
                    )
                    df_top_paises["total_m"] = df_top_paises["exp_m"] + df_top_paises["imp_m"]
                    df_top_paises = df_top_paises.sort_values("total_m", ascending=False).head(10)

                    fig_tp = go.Figure()
                    fig_tp.add_trace(go.Bar(y=df_top_paises["pais_socio"], x=df_top_paises["exp_m"], name="Exportaciones", orientation="h", marker_color="#22c55e"))
                    fig_tp.add_trace(go.Bar(y=df_top_paises["pais_socio"], x=df_top_paises["imp_m"], name="Importaciones", orientation="h", marker_color="#ef4444"))
                    fig_tp.update_layout(
                        template="plotly_dark", barmode="group", plot_bgcolor="#0b1325", paper_bgcolor="#0b1325",
                        font=dict(color="#ffffff"), yaxis=dict(autorange="reversed", title=""), xaxis=dict(title="Millones de USD"),
                        margin=dict(l=10, r=20, t=20, b=20), height=420,
                    )
                    st.plotly_chart(fig_tp, use_container_width=True, theme=None, config=PLOTLY_PNG_CONFIG_CHART, key="bal_top_paises")

                with tc2:
                    st.markdown("#### 🥑 Top 10 Productos HS4 (M USD)")
                    df_top_prods = (
                        df_bf.assign(
                            exp_m=np.where(es_exp, df_bf["valor_usd"] / 1e6, 0.0),
                            imp_m=np.where(es_imp, df_bf["valor_usd"] / 1e6, 0.0),
                        )
                        .groupby("producto", as_index=False)[["exp_m", "imp_m"]]
                        .sum()
                    )
                    df_top_prods["total_m"] = df_top_prods["exp_m"] + df_top_prods["imp_m"]
                    df_top_prods = df_top_prods.sort_values("total_m", ascending=False).head(10)

                    fig_tprod = go.Figure()
                    fig_tprod.add_trace(go.Bar(y=df_top_prods["producto"].str.slice(0, 32), x=df_top_prods["exp_m"], name="Exportaciones", orientation="h", marker_color="#22c55e"))
                    fig_tprod.add_trace(go.Bar(y=df_top_prods["producto"].str.slice(0, 32), x=df_top_prods["imp_m"], name="Importaciones", orientation="h", marker_color="#ef4444"))
                    fig_tprod.update_layout(
                        template="plotly_dark", barmode="group", plot_bgcolor="#0b1325", paper_bgcolor="#0b1325",
                        font=dict(color="#ffffff"), yaxis=dict(autorange="reversed", title=""), xaxis=dict(title="Millones de USD"),
                        margin=dict(l=10, r=20, t=20, b=20), height=420,
                    )
                    st.plotly_chart(fig_tprod, use_container_width=True, theme=None, config=PLOTLY_PNG_CONFIG_CHART, key="bal_top_prods")

                st.markdown("#### 📥 Descargar Datos Filtrados de Balanza")
                dc1, dc2 = st.columns(2)
                df_b_exp = df_bf[["anio", "flujo", "capitulo_nom", "fraccion_hs", "nico", "producto", "pais_socio", "valor_usd"]].copy()
                with dc1:
                    st.download_button(
                        "⬇️ Descargar Balanza (CSV)",
                        data=df_b_exp.to_csv(index=False).encode("utf-8-sig"),
                        file_name=f"balanza_agro_{anios_b[0]}_{anios_b[1]}.csv",
                        mime="text/csv",
                        use_container_width=True,
                        key="dl_bal_csv",
                    )
                with dc2:
                    xlsx_bal = df_a_excel_bytes(df_b_exp, "Balanza_Agro")
                    if xlsx_bal:
                        st.download_button(
                            "⬇️ Descargar Balanza (Excel)",
                            data=xlsx_bal,
                            file_name=f"balanza_agro_{anios_b[0]}_{anios_b[1]}.xlsx",
                            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                            use_container_width=True,
                            key="dl_bal_xlsx",
                        )

elif modulo_activo == "🐛 Monitor Fitosanitario":
    # =============================================================================
    # 9. SECCIÓN 6: MONITOR FITOSANITARIO MUNICIPAL (GDD + FENOLOGÍA + CLIMA)
    # =============================================================================
    st.markdown("---")
    st.markdown(
        "<h4 style='color: #d4af37 !important;'>6. Monitor Fitosanitario Municipal (GDD, Humedad Relativa y Ventana Fenológica)</h4>",
        unsafe_allow_html=True,
    )

    df_fito_raw = cargar_riesgo_fitosanitario()

    if df_fito_raw.empty:
        st.info(
            "ℹ️ Ejecuta `actualizar_riesgo_fitosanitario.py` para generar y subir "
            "`riesgo_fitosanitario_municipal.parquet` al bucket `agro-datos` en Supabase Storage."
        )
    else:
        if "fecha_calculo" in df_fito_raw.columns:
            _fecha_fito_dt = pd.to_datetime(df_fito_raw["fecha_calculo"], errors="coerce")
            if _fecha_fito_dt.notna().any():
                _ultima_calc_fito = _fecha_fito_dt.max()
                df_fito_raw = df_fito_raw.loc[_fecha_fito_dt.eq(_ultima_calc_fito)].copy()
                fecha_calc_fito = _ultima_calc_fito.strftime("%Y-%m-%d")
            else:
                fecha_calc_fito = "N/D"
        else:
            fecha_calc_fito = "N/D"
        st.caption(f"🗓️ Último cálculo epidemiológico: **{fecha_calc_fito}** | Motor: Seno Simple (GDD) + Humedad Relativa + Ventana Fenológica SIAP.")

        ft_c1, ft_c2, ft_c3, ft_c4 = st.columns([1.2, 1.1, 1.3, 1.0])
        with ft_c1:
            cults_ft = ["Todos"] + sorted(df_fito_raw["cultivo"].dropna().astype(str).unique().tolist())
            ft_cult_sel = st.selectbox("🌾 Cultivo", cults_ft, key="fito_cult")
        with ft_c2:
            ests_ft = ["Todos"] + sorted(df_fito_raw["estado"].dropna().astype(str).unique().tolist())
            ft_est_sel = st.selectbox("📍 Estado", ests_ft, key="fito_est")
        with ft_c3:
            df_ft_tmp = df_fito_raw if ft_cult_sel == "Todos" else df_fito_raw[df_fito_raw["cultivo"] == ft_cult_sel]
            riesgos_ft = ["Todos"] + sorted(df_ft_tmp["riesgo"].dropna().astype(str).unique().tolist())
            ft_riesgo_sel = st.selectbox("🐛 Plaga / Enfermedad", riesgos_ft, key="fito_riesgo")
        with ft_c4:
            niveles_ft = ["CRÍTICO", "ALTO", "MEDIO", "BAJO"]
            ft_nivel_sel = st.multiselect("🚨 Nivel de riesgo", niveles_ft, default=["CRÍTICO", "ALTO", "MEDIO"], key="fito_nivel")

        df_ft = df_fito_raw.copy()
        if ft_cult_sel != "Todos":
            df_ft = df_ft[df_ft["cultivo"] == ft_cult_sel]
        if ft_est_sel != "Todos":
            df_ft = df_ft[df_ft["estado"] == ft_est_sel]
        if ft_riesgo_sel != "Todos":
            df_ft = df_ft[df_ft["riesgo"] == ft_riesgo_sel]
        if ft_nivel_sel:
            df_ft = df_ft[df_ft["nivel_riesgo"].isin(ft_nivel_sel)]

        if df_ft.empty:
            st.warning("Sin alertas fitosanitarias para esta combinación de filtros.")
        else:
            # KPIs ejecutivos: contar alertas únicas y superficie una sola vez por municipio-cultivo.
            claves_alerta = [c for c in ("estado", "municipio", "cultivo", "riesgo", "tipo") if c in df_ft.columns]
            df_alertas_unicas = df_ft.drop_duplicates(subset=claves_alerta) if claves_alerta else df_ft.copy()
            muns_mon = int(df_ft[[c for c in ("estado", "municipio") if c in df_ft.columns]].drop_duplicates().shape[0]) if {"estado", "municipio"}.issubset(df_ft.columns) else 0
            n_crit_alt = int(df_alertas_unicas["nivel_riesgo"].isin(["CRÍTICO", "ALTO"]).sum()) if "nivel_riesgo" in df_alertas_unicas else 0
            if {"estado", "municipio", "cultivo", "nivel_riesgo", "sembrada_ha"}.issubset(df_ft.columns):
                df_sup = df_ft.assign(_es_alto=df_ft["nivel_riesgo"].isin(["CRÍTICO", "ALTO"]))
                df_sup = df_sup.groupby(["estado", "municipio", "cultivo"], dropna=False).agg(
                    en_riesgo=("_es_alto", "max"), sembrada_ha=("sembrada_ha", "max")
                ).reset_index()
                ha_riesgo = float(df_sup.loc[df_sup["en_riesgo"], "sembrada_ha"].sum(min_count=1))
                ha_riesgo = 0.0 if pd.isna(ha_riesgo) else ha_riesgo
            else:
                ha_riesgo = float("nan")
            df_prog = df_alertas_unicas if "progreso_pct" in df_alertas_unicas else pd.DataFrame()
            prom_prog = float(pd.to_numeric(df_prog.get("progreso_pct"), errors="coerce").mean()) if not df_prog.empty else float("nan")

            fk1, fk2, fk3, fk4 = st.columns(4)
            fk1.metric("🏘️ Municipios monitoreados", f"{muns_mon:,}")
            fk2.metric("🚨 Alertas Críticas / Altas", f"{n_crit_alt:,}")
            fk3.metric("🌾 Superficie en riesgo alto (ha)", f"{ha_riesgo:,.0f}" if pd.notna(ha_riesgo) else "N/D")
            fk4.metric("🌡️ Progreso térmico promedio", f"{prom_prog:.1f}%" if pd.notna(prom_prog) else "N/D")

            col_map_ft, col_bar_ft = st.columns([1.45, 1.0])

            # 1. Mapa municipal de riesgo (máximo progreso_pct por municipio)
            with col_map_ft:
                st.markdown("#### 🗺️ Mapa Municipal de Nivel de Riesgo")
                st.caption("El color representa la categoría de riesgo. El avance GDD se conserva como dato emergente; los municipios sin registro aparecen en gris.")
                if geo_municipios_data is None or geo_estados_data is None:
                    st.info("No se cargaron los GeoJSON municipales en el repositorio.")
                else:
                    def _norm_fito(s):
                        if not isinstance(s, str):
                            return ""
                        n = "".join(c for c in unicodedata.normalize("NFD", s.lower()) if unicodedata.category(c) != "Mn")
                        for orig, rep in [
                            ("veracruz de ignacio de la llave", "veracruz"),
                            ("coahuila de zaragoza", "coahuila"),
                            ("michoacan de ocampo", "michoacan"),
                            ("estado de mexico", "mexico"),
                        ]:
                            n = n.replace(orig, rep)
                        return n.strip()

                    # Prioriza la severidad epidemiológica, no el mayor avance GDD.
                    _orden_riesgo = {"SIN DATO": 0, "BAJO": 1, "MEDIO": 2, "ALTO": 3, "CRÍTICO": 4}
                    df_ft_map = df_ft.copy()
                    df_ft_map["_prioridad_riesgo"] = df_ft_map["nivel_riesgo"].astype(str).str.upper().map(_orden_riesgo).fillna(0)
                    df_ft_map = (
                        df_ft_map.sort_values(["_prioridad_riesgo", "progreso_pct"], ascending=[False, False], na_position="last")
                        .drop_duplicates(subset=["estado", "municipio"])
                        .copy()
                    )
                    df_ft_map["estado_limpio"] = df_ft_map["estado"].apply(_norm_fito)
                    # Si el Parquet incluye clave geoestadística, úsala como llave primaria.
                    _col_cve_ft = next((c for c in ("CVEGEO", "cvegeo", "cve_geo", "clave_mun") if c in df_ft_map.columns), None)
                    if _col_cve_ft:
                        df_ft_map["_cvegeo_join"] = df_ft_map[_col_cve_ft].astype("string").str.replace(r"\D", "", regex=True).str.zfill(5)

                    mapa_est_cve = {
                        (f["properties"].get("CVEGEO") or f["properties"].get("CVE_ENT")): (
                            f["properties"].get("NOMGEO") or f["properties"].get("NOM_ENT")
                        )
                        for f in geo_estados_data["features"]
                    }
                    geo_recs_ft = []
                    for f in geo_municipios_data["features"]:
                        cve_e = f["properties"].get("CVE_ENT") or f["properties"].get("CVEGEO", "")[:2]
                        _cvegeo_geo = f["properties"].get("CVEGEO") or f["properties"].get("CVE_MUN") or ""
                        geo_recs_ft.append({
                            "id": f.get("id") or _cvegeo_geo,
                            "_cvegeo_join": str(_cvegeo_geo).zfill(5) if _cvegeo_geo else "",
                            "municipio": f["properties"].get("NOMGEO", ""),
                            "estado_limpio": _norm_fito(mapa_est_cve.get(cve_e, "")),
                        })

                    _geo_ft_df = pd.DataFrame(geo_recs_ft)
                    if _col_cve_ft and _geo_ft_df["_cvegeo_join"].ne("").any():
                        df_plot_ft = pd.merge(_geo_ft_df, df_ft_map, on="_cvegeo_join", how="left", suffixes=("", "_dato"))
                    else:
                        df_plot_ft = pd.merge(
                            _geo_ft_df.drop(columns=["_cvegeo_join"]),
                            df_ft_map.drop(columns=["_cvegeo_join"], errors="ignore"),
                            on=["municipio", "estado_limpio"],
                            how="left",
                        )
                    df_plot_ft["nivel_riesgo"] = df_plot_ft["nivel_riesgo"].fillna("SIN DATO").astype(str).str.upper()
                    df_plot_ft["riesgo"] = df_plot_ft["riesgo"].fillna("Sin alerta")

                    fig_ft_map = px.choropleth(
                        df_plot_ft,
                        geojson=geo_municipios_data,
                        locations="id",
                        color="nivel_riesgo",
                        category_orders={"nivel_riesgo": ["SIN DATO", "BAJO", "MEDIO", "ALTO", "CRÍTICO"]},
                        color_discrete_map={"SIN DATO": "#64748b", "BAJO": "#22c55e", "MEDIO": "#facc15", "ALTO": "#f97316", "CRÍTICO": "#ef4444"},
                        hover_name="municipio",
                        hover_data={
                            "progreso_pct": ":.1f",
                            "riesgo": True,
                            "nivel_riesgo": True,
                            "id": False,
                        },
                    )
                    fig_ft_map.update_traces(marker_line_width=0.1, marker_line_color="rgba(255,255,255,0.15)")
                    fig_ft_map.update_geos(
                        visible=False, projection_type="mercator",
                        lonaxis_range=[-118.5, -86.0], lataxis_range=[14.0, 33.2], bgcolor="rgba(0,0,0,0)",
                    )
                    fig_ft_map.update_layout(
                        height=460, margin=dict(l=5, r=5, t=10, b=5),
                        paper_bgcolor="#0b1325", plot_bgcolor="#0b1325", font=dict(color="#ffffff"),
                        legend_title_text="Nivel de riesgo",
                    )
                    st.plotly_chart(fig_ft_map, use_container_width=True, theme=None, config=PLOTLY_PNG_CONFIG_CHART, key="fito_mapa_mun")

            # 2. Top 15 alertas por municipio
            with col_bar_ft:
                st.markdown("#### 🔥 Top 15 Alertas Activas")
                df_top_ft = df_alertas_unicas.copy()
                df_top_ft["_prioridad_top"] = df_top_ft["nivel_riesgo"].astype(str).str.upper().map({"BAJO": 1, "MEDIO": 2, "ALTO": 3, "CRÍTICO": 4}).fillna(0)
                df_top_ft = df_top_ft.sort_values(["_prioridad_top", "progreso_pct"], ascending=[False, False], na_position="last").head(15).copy()
                df_top_ft["etq"] = df_top_ft["municipio"].astype(str) + " · " + df_top_ft["riesgo"].astype(str).str.slice(0, 18)

                fig_ft_bar = px.bar(
                    df_top_ft, x="progreso_pct", y="etq", color="nivel_riesgo", orientation="h",
                    text_auto=".1f",
                    color_discrete_map={"CRÍTICO": "#ef4444", "ALTO": "#f97316", "MEDIO": "#facc15", "BAJO": "#22c55e"},
                    labels={"progreso_pct": "Avance GDD (%)", "etq": "", "nivel_riesgo": "Nivel"},
                )
                fig_ft_bar.update_layout(
                    template="plotly_dark", plot_bgcolor="#0b1325", paper_bgcolor="#0b1325",
                    yaxis=dict(autorange="reversed"), xaxis=dict(range=[0, 108]),
                    legend=dict(orientation="h", y=1.06), margin=dict(l=10, r=20, t=25, b=15), height=460,
                )
                st.plotly_chart(fig_ft_bar, use_container_width=True, theme=None, config=PLOTLY_PNG_CONFIG_CHART, key="fito_top_bar")

            # 3. Tabla detallada y descarga
            st.markdown("#### 📋 Detalle de Alertas Fitosanitarias por Municipio")
            cols_ver_ft = [
                "estado", "municipio", "cultivo", "etapa_fenologica", "riesgo", "tipo",
                "nivel_riesgo", "progreso_pct", "gdd_acumulado", "gdd_meta", "generacion_est", "sembrada_ha",
            ]
            cols_presentes_ft = [c for c in cols_ver_ft if c in df_ft.columns]
            st.dataframe(
                df_ft[cols_presentes_ft].sort_values("progreso_pct", ascending=False).style.format({
                    "progreso_pct": "{:.1f}%",
                    "gdd_acumulado": "{:,.1f}",
                    "sembrada_ha": "{:,.0f}",
                }),
                use_container_width=True, hide_index=True, height=360,
            )

            dl_f1, dl_f2 = st.columns(2)
            with dl_f1:
                st.download_button(
                    "⬇️ Descargar Alertas (CSV)",
                    data=df_ft[cols_presentes_ft].to_csv(index=False).encode("utf-8-sig"),
                    file_name=f"alertas_fitosanitarias_{fecha_calc_fito}.csv",
                    mime="text/csv", use_container_width=True, key="dl_fito_csv",
                )
            with dl_f2:
                xlsx_fito = df_a_excel_bytes(df_ft[cols_presentes_ft], "Alertas_Fitosanitarias")
                if xlsx_fito:
                    st.download_button(
                        "⬇️ Descargar Alertas (Excel)",
                        data=xlsx_fito,
                        file_name=f"alertas_fitosanitarias_{fecha_calc_fito}.xlsx",
                        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        use_container_width=True, key="dl_fito_xlsx",
                    )

elif modulo_activo == "🚨 Centro de Alertas":
    st.markdown("## Centro de Alertas Agroalimentarias")
    st.caption(
        "Motor de señales preventivas que cruza fuentes disponibles. Las alertas son indicadores "
        "de seguimiento, no diagnósticos ni pronósticos agronómicos. Cada fuente conserva su fecha, "
        "cobertura y unidad originales."
    )
    st.warning(
        "Las reglas de descenso productivo, variación de precios y proporción de siniestro usan "
        "umbrales operativos configurables; no sustituyen umbrales oficiales ni validación técnica."
    )
    # Recuperar el historial persistido una sola vez por sesión de Streamlit.
    if not st.session_state.get("alertas_seguimiento_db_cargado", False):
        try:
            activos_db, eventos_db, atenciones_db = cargar_seguimiento()
            st.session_state["alertas_seguimiento_activos"] = activos_db
            st.session_state["alertas_seguimiento_eventos"] = eventos_db
            st.session_state["alertas_seguimiento_atenciones"] = atenciones_db
            st.session_state["alertas_seguimiento_db_estado"] = "conectado"
            st.session_state["alertas_seguimiento_db_cargado"] = True
        except Exception as exc:
            event_id = registrar_excepcion("cargar_seguimiento_supabase", exc, _LOG)
            st.session_state.setdefault("alertas_seguimiento_activos", {})
            st.session_state.setdefault("alertas_seguimiento_eventos", [])
            st.session_state.setdefault("alertas_seguimiento_atenciones", {})
            st.session_state["alertas_seguimiento_db_estado"] = "error"
            st.session_state["alertas_seguimiento_db_error"] = event_id
            st.session_state["alertas_seguimiento_db_cargado"] = True

    if st.session_state.get("alertas_seguimiento_db_estado") == "conectado":
        st.caption("🟢 Historial persistente conectado a Supabase")
    else:
        st.warning(
            "El historial persistente no está disponible. La sesión continuará en memoria; "
            "revisa que las tablas de seguimiento estén creadas en Supabase. "
            f"Código: {st.session_state.get('alertas_seguimiento_db_error', 'N/D')}."
        )
    a1, a2, a3 = st.columns(3)
    with a1:
        usar_fito = st.checkbox("Monitor fitosanitario", value=True, key="alertas_usar_fito")
        usar_avance = st.checkbox("Avance agrícola", value=False, key="alertas_usar_avance")
    with a2:
        usar_sniim = st.checkbox("Precios SNIIM", value=True, key="alertas_usar_sniim")
        usar_siacon = st.checkbox("Comparar producción SIACON", value=False, key="alertas_usar_siacon")
    with a3:
        umbral_siniestro = st.number_input("Siniestro preventivo (%)", min_value=5.0, max_value=80.0, value=20.0, step=5.0, key="alertas_umbral_siniestro")
        umbral_precio = st.number_input("Alza semanal preventiva (%)", min_value=3.0, max_value=50.0, value=8.0, step=1.0, key="alertas_umbral_precio")
    generar = st.button("Analizar fuentes y generar alertas", type="primary", width="stretch", key="alertas_generar")
    if generar:
        fuentes = {}
        errores_fuentes = []
        try:
            with st.spinner("Consultando fuentes seleccionadas y evaluando reglas..."):
                if usar_fito:
                    try:
                        fuentes["fito"] = cargar_riesgo_fitosanitario()
                    except Exception as exc:
                        errores_fuentes.append("Monitor fitosanitario")
                        registrar_excepcion("motor_alertas_fito", exc, _LOG)
                if usar_avance:
                    try:
                        fuentes["avance"] = cargar_avance_agricola((), "Todos")
                    except Exception as exc:
                        errores_fuentes.append("Avance agrícola")
                        registrar_excepcion("motor_alertas_avance", exc, _LOG)
                if usar_sniim:
                    try:
                        meta_alertas = cargar_metadata_sniim()
                        fuentes["sniim"] = cargar_resumen_ejecutivo_sniim(meta_alertas["fuente"]) if meta_alertas else pd.DataFrame()
                    except Exception as exc:
                        errores_fuentes.append("SNIIM")
                        registrar_excepcion("motor_alertas_sniim", exc, _LOG)
                if usar_siacon:
                    try:
                        anio_fin_alertas = pd.Timestamp.today().year - 1
                        anio_ini_alertas = max(2003, anio_fin_alertas - 2)
                        fuentes["siacon"] = consultar_siacon(
                            anios=(anio_ini_alertas, anio_fin_alertas),
                            grupo_cultivos_sel="Todos", cultivos_seleccionados=[],
                            variedades_por_cultivo={}, variedades_globales=[],
                            estado_input="Todos", municipio_input="", ciclos=[], modalidades=[],
                        )
                    except Exception as exc:
                        errores_fuentes.append("SIACON")
                        registrar_excepcion("motor_alertas_siacon", exc, _LOG)
            df_alertas_motor = generar_alertas_integradas(
                df_fito=fuentes.get("fito"), df_avance=fuentes.get("avance"),
                df_sniim=fuentes.get("sniim"), df_siacon=fuentes.get("siacon"),
                umbral_siniestro_pct=umbral_siniestro,
                umbral_semanal_precio=umbral_precio,
            )
            activos_previos = st.session_state.get("alertas_seguimiento_activos", {})
            eventos_previos = st.session_state.get("alertas_seguimiento_eventos", [])
            atenciones_previas = st.session_state.get("alertas_seguimiento_atenciones", {})
            n_eventos_previos = len(eventos_previos)
            activos, eventos, atenciones, _ = actualizar_historial(
                df_alertas_motor, activos_previos, eventos_previos, atenciones_previas
            )
            eventos_nuevos = eventos[n_eventos_previos:]
            st.session_state["alertas_seguimiento_activos"] = activos
            st.session_state["alertas_seguimiento_eventos"] = eventos
            st.session_state["alertas_seguimiento_atenciones"] = atenciones
            if st.session_state.get("alertas_seguimiento_db_estado") == "conectado":
                try:
                    guardar_corte(activos, eventos_nuevos, str(uuid.uuid4()))
                    st.session_state["alertas_seguimiento_db_estado"] = "conectado"
                except Exception as exc:
                    event_id = registrar_excepcion("guardar_corte_alertas_supabase", exc, _LOG)
                    st.session_state["alertas_seguimiento_db_estado"] = "error"
                    st.session_state["alertas_seguimiento_db_error"] = event_id
            st.session_state["alertas_motor_resultado"] = df_alertas_motor
            st.session_state["alertas_motor_fuentes"] = {k: (0 if v is None else len(v)) for k, v in fuentes.items()}
            st.session_state["alertas_motor_errores"] = errores_fuentes
            st.session_state["alertas_motor_fecha"] = pd.Timestamp.now().strftime("%Y-%m-%d %H:%M")
        except Exception as exc:
            event_id = registrar_excepcion("motor_alertas_integradas", exc, _LOG)
            st.error(f"No fue posible completar el análisis de alertas. Código: {event_id}.")

    resultado_alertas = st.session_state.get("alertas_motor_resultado")
    if resultado_alertas is not None:
        activos_seg = st.session_state.get("alertas_seguimiento_activos", {})
        if not resultado_alertas.empty:
            resultado_alertas = resultado_alertas.copy()
            resultado_alertas["Seguimiento"] = resultado_alertas.apply(
                lambda r: activos_seg.get(huella_alerta(r), {}).get("estado_seguimiento", "N/D"), axis=1
            )
            resultado_alertas["Atención"] = resultado_alertas.apply(
                lambda r: st.session_state.get("alertas_seguimiento_atenciones", {}).get(huella_alerta(r), "Pendiente"), axis=1
            )
        fuentes_usadas = st.session_state.get("alertas_motor_fuentes", {})
        errores = st.session_state.get("alertas_motor_errores", [])
        st.caption(f"Último análisis: {st.session_state.get('alertas_motor_fecha', 'N/D')} · Fuentes consultadas: {', '.join(fuentes_usadas) if fuentes_usadas else 'ninguna'}")
        if errores:
            st.warning("No fue posible consultar estas fuentes: " + ", ".join(errores) + ". Las demás se analizaron de forma independiente.")
        n_crit = int(resultado_alertas["Nivel"].eq("Crítica").sum()) if not resultado_alertas.empty else 0
        n_alt = int(resultado_alertas["Nivel"].eq("Alta").sum()) if not resultado_alertas.empty else 0
        n_prev = int(resultado_alertas["Nivel"].eq("Preventiva").sum()) if not resultado_alertas.empty else 0
        k1, k2, k3, k4 = st.columns(4)
        k1.metric("Alertas críticas", f"{n_crit:,}")
        k2.metric("Alertas altas", f"{n_alt:,}")
        k3.metric("Preventivas", f"{n_prev:,}")
        k4.metric("Total de señales", f"{len(resultado_alertas):,}")

        # Panel territorial: agrega señales sin sumar magnitudes de fuentes distintas.
        # El indicador cartográfico es número de alertas, no un índice de riesgo agronómico.
        if not resultado_alertas.empty:
            st.markdown("### Distribución territorial de alertas")
            st.caption("El mapa contabiliza señales generadas por el motor. No representa probabilidad de daño ni superficie afectada.")
            def _alerta_norm_geo(valor):
                # Normalización local: no depende de helpers externos no importados.
                if valor is None or pd.isna(valor):
                    return ""
                n = unicodedata.normalize("NFKD", str(valor).strip().casefold())
                n = "".join(c for c in n if unicodedata.category(c) != "Mn")
                n = " ".join("".join(c if c.isalnum() or c.isspace() else " " for c in n).split())
                equivalencias = {
                    "veracruz de ignacio de la llave": "veracruz",
                    "coahuila de zaragoza": "coahuila",
                    "michoacan de ocampo": "michoacan",
                    "estado de mexico": "mexico",
                    "ciudad de mexico": "ciudad de mexico",
                }
                return equivalencias.get(n, n)

            alertas_geo = resultado_alertas.copy()
            alertas_geo["_estado_key"] = alertas_geo["Estado"].map(_alerta_norm_geo)
            alertas_geo["_municipio_key"] = alertas_geo["Municipio"].map(_alerta_norm_geo)
            alertas_geo["_severidad"] = alertas_geo["Nivel"].map({"Preventiva": 1, "Alta": 2, "Crítica": 3}).fillna(0).astype(int)
            estados_geo = alertas_geo[alertas_geo["_estado_key"].ne("") & alertas_geo["_estado_key"].ne("nacional")]
            resumen_estados_alerta, resumen_municipios_alerta = resumir_alertas_territoriales(resultado_alertas)
            c_mapa_estado, c_mapa_municipio = st.columns([1, 1])
            with c_mapa_estado:
                st.markdown("#### Alertas por entidad")
                if geo_estados_data and geo_estados_data.get("features") and not estados_geo.empty:
                    geo_est_recs = []
                    for i, feat in enumerate(geo_estados_data["features"]):
                        props = feat.get("properties", {})
                        geo_est_recs.append({
                            "geo_id": str(feat.get("id", props.get("CVEGEO", props.get("CVE_ENT", i)))),
                            "estado_geo": props.get("NOMGEO", props.get("NOM_ENT", "")),
                            "_estado_key": _alerta_norm_geo(props.get("NOMGEO", props.get("NOM_ENT", ""))),
                        })
                    df_geo_est = pd.DataFrame(geo_est_recs)
                    df_mapa_est_alertas = df_geo_est.merge(
                        resumen_estados_alerta.rename(columns={"estado_key": "_estado_key"}),
                        on="_estado_key", how="left"
                    )
                    df_mapa_est_alertas["alertas"] = df_mapa_est_alertas["alertas"].fillna(0)
                    df_mapa_est_alertas["severidad_max"] = df_mapa_est_alertas["severidad_max"].fillna(0)
                    fig_alertas_est = px.choropleth(
                        df_mapa_est_alertas, geojson=geo_estados_data, locations="geo_id",
                        featureidkey="id", color="alertas",
                        color_continuous_scale=[[0, "#243247"], [0.25, "#facc15"], [0.6, "#f97316"], [1, "#b91c1c"]],
                        hover_name="estado_geo", hover_data={"alertas": True, "cultivos": True, "municipios": True, "geo_id": False, "_estado_key": False, "severidad_max": False},
                    )
                    fig_alertas_est.update_geos(fitbounds="locations", visible=False, showcountries=False, showcoastlines=False, bgcolor="rgba(0,0,0,0)")
                    fig_alertas_est.update_traces(marker_line_color="#94a3b8", marker_line_width=0.8, colorbar_title="Alertas")
                    fig_alertas_est.update_layout(template="plotly_dark", height=430, margin=dict(l=0,r=0,t=5,b=0), paper_bgcolor="rgba(0,0,0,0)", geo=dict(bgcolor="rgba(0,0,0,0)"))
                    st.plotly_chart(fig_alertas_est, width="stretch", key="alertas_mapa_estatal")
                else:
                    st.info("No hay alertas con entidad identificada o no está disponible el GeoJSON estatal.")

            with c_mapa_municipio:
                st.markdown("#### Alertas por municipio")
                estados_con_municipio = sorted([x for x in estados_geo["Estado"].dropna().unique() if str(x).strip()])
                estado_mapa = st.selectbox("Entidad para explorar municipios", estados_con_municipio, key="alertas_mapa_estado_municipal") if estados_con_municipio else None
                if estado_mapa and geo_municipios_data and geo_municipios_data.get("features"):
                    alertas_mun = alertas_geo[
                        (alertas_geo["_estado_key"] == _alerta_norm_geo(estado_mapa)) &
                        (alertas_geo["_municipio_key"].ne("")) &
                        (alertas_geo["_municipio_key"] != "no identificado")
                    ]
                    df_count_mun = resumen_municipios_alerta[
                        resumen_municipios_alerta["estado_key"] == _alerta_norm_geo(estado_mapa)
                    ].drop(columns=["estado_key"]).rename(columns={"municipio_key": "_municipio_key"})
                    geo_mun_recs = []
                    geojson_mun_estado_features = []
                    # CVE_ENT permite filtrar el GeoJSON por entidad; los nombres se homologan sin acentos.
                    clave_estado_geo = None
                    for feat_est in (geo_estados_data or {}).get("features", []):
                        pr = feat_est.get("properties", {})
                        if _alerta_norm_geo(pr.get("NOMGEO", pr.get("NOM_ENT", ""))) == _alerta_norm_geo(estado_mapa):
                            clave_estado_geo = str(pr.get("CVE_ENT", pr.get("CVEGEO", "")))[:2]
                            break
                    for i, feat in enumerate(geo_municipios_data["features"]):
                        pr = feat.get("properties", {})
                        cv_ent = str(pr.get("CVE_ENT", pr.get("CVEGEO", "")))[:2]
                        if clave_estado_geo and cv_ent and cv_ent != clave_estado_geo:
                            continue
                        geo_mun_recs.append({"geo_id": str(feat.get("id", pr.get("CVEGEO", i))), "municipio_geo": pr.get("NOMGEO", ""), "_municipio_key": _alerta_norm_geo(pr.get("NOMGEO", ""))})
                        geojson_mun_estado_features.append(feat)
                    df_geo_mun = pd.DataFrame(geo_mun_recs)
                    geojson_mun_estado = {"type": "FeatureCollection", "features": geojson_mun_estado_features}
                    if not df_geo_mun.empty:
                        df_mapa_mun_alertas = df_geo_mun.merge(df_count_mun, on="_municipio_key", how="left")
                        df_mapa_mun_alertas["alertas"] = df_mapa_mun_alertas["alertas"].fillna(0)
                        fig_alertas_mun = px.choropleth(
                            df_mapa_mun_alertas, geojson=geojson_mun_estado, locations="geo_id",
                            featureidkey="id", color="alertas",
                            color_continuous_scale=[[0, "#243247"], [0.25, "#facc15"], [0.6, "#f97316"], [1, "#b91c1c"]],
                            hover_name="municipio_geo", hover_data={"alertas": True, "cultivos": True, "fuentes": True, "geo_id": False, "_municipio_key": False, "severidad_max": False},
                        )
                        fig_alertas_mun.update_geos(visible=False, projection_type="mercator", lonaxis_range=[-118.5,-86.0], lataxis_range=[14.0,33.2], bgcolor="rgba(0,0,0,0)")
                        fig_alertas_mun.update_traces(marker_line_color="rgba(203,213,225,.5)", marker_line_width=0.25, colorbar_title="Alertas")
                        fig_alertas_mun.update_layout(template="plotly_dark", height=430, margin=dict(l=0,r=0,t=5,b=0), paper_bgcolor="rgba(0,0,0,0)", geo=dict(bgcolor="rgba(0,0,0,0)"))
                        st.plotly_chart(fig_alertas_mun, width="stretch", key="alertas_mapa_municipal")
                    else:
                        st.info("No se encontraron geometrías municipales para la entidad seleccionada.")
                elif not estado_mapa:
                    st.info("No hay municipios identificados para representar.")
                else:
                    st.info("No está disponible el GeoJSON municipal.")

        if resultado_alertas.empty:
            st.success("No se identificaron señales con los umbrales seleccionados y las fuentes consultadas. Esto no equivale a ausencia de riesgo.")
        else:
            filtros_alerta = st.columns(3)
            with filtros_alerta[0]:
                niveles_filtro = st.multiselect("Nivel", ["Crítica", "Alta", "Preventiva"], default=["Crítica", "Alta", "Preventiva"], key="alertas_niveles_filtro")
            with filtros_alerta[1]:
                cultivos_alerta = sorted(resultado_alertas["Cultivo"].dropna().unique().tolist())
                cultivos_filtro = st.multiselect("Cultivo", cultivos_alerta, default=[], key="alertas_cultivos_filtro")
            with filtros_alerta[2]:
                estados_alerta = sorted(resultado_alertas["Estado"].dropna().unique().tolist())
                estados_filtro = st.multiselect("Estado", estados_alerta, default=[], key="alertas_estados_filtro")
            vista_alertas = resultado_alertas[resultado_alertas["Nivel"].isin(niveles_filtro)].copy()
            if cultivos_filtro:
                vista_alertas = vista_alertas[vista_alertas["Cultivo"].isin(cultivos_filtro)]
            if estados_filtro:
                vista_alertas = vista_alertas[vista_alertas["Estado"].isin(estados_filtro)]
            st.dataframe(vista_alertas, width="stretch", hide_index=True, height=440)

            st.markdown("### Ficha de seguimiento de alerta")
            if not vista_alertas.empty:
                def _etiqueta_ficha_alerta(idx, fila):
                    return f"{idx + 1}. [{fila['Nivel']}] {fila['Cultivo']} · {fila['Estado']} / {fila['Municipio']} · {fila['Tipo']}"
                opciones_ficha = list(vista_alertas.index)
                seleccion_ficha = st.selectbox(
                    "Selecciona una señal para consultar su evidencia",
                    opciones_ficha,
                    format_func=lambda idx: _etiqueta_ficha_alerta(idx, vista_alertas.loc[idx]),
                    key="alertas_ficha_seleccion",
                )
                ficha = vista_alertas.loc[seleccion_ficha]
                with st.container(border=True):
                    f1, f2, f3 = st.columns(3)
                    f1.markdown(f"**Nivel**\n\n{ficha['Nivel']}")
                    f2.markdown(f"**Fuente**\n\n{ficha['Fuente']}")
                    f3.markdown(f"**Fecha de referencia**\n\n{ficha['Fecha']}")
                    st.markdown(f"**Cultivo:** {ficha['Cultivo']}  ")
                    st.markdown(f"**Ubicación:** {ficha['Municipio']}, {ficha['Estado']}  ")
                    st.markdown(f"**Tipo de señal:** {ficha['Tipo']}  ")
                    st.markdown(f"**Evidencia:** {ficha['Indicador']}  ")
                    if pd.notna(ficha.get("Valor")):
                        st.markdown(f"**Valor observado:** {ficha['Valor']} {ficha['Unidad']}")
                    st.markdown(f"**Confianza de coincidencia:** {ficha['Confianza']}")
                    st.info(f"**Acción sugerida:** {ficha['Acción sugerida']}")
                    st.caption("La ficha documenta una señal analítica. Antes de intervenir, confirme el dato original, su fecha, cobertura y contexto técnico.")

            st.markdown("### Control de atención")
            if not vista_alertas.empty:
                opciones_control = list(vista_alertas.index)
                seleccion_control = st.selectbox(
                    "Alerta para actualizar", opciones_control,
                    format_func=lambda idx: f"{vista_alertas.loc[idx]['Nivel']} · {vista_alertas.loc[idx]['Cultivo']} · {vista_alertas.loc[idx]['Estado']} / {vista_alertas.loc[idx]['Municipio']}",
                    key="alertas_control_seleccion",
                )
                fila_control = vista_alertas.loc[seleccion_control]
                fp_control = huella_alerta(fila_control)
                estados_atencion = ["Pendiente", "En revisión", "Atendida", "Descartada"]
                estado_actual = st.session_state.get("alertas_seguimiento_atenciones", {}).get(fp_control, "Pendiente")
                c_estado, c_nota, c_guardar = st.columns([1, 2, 1])
                with c_estado:
                    nuevo_estado = st.selectbox(
                        "Estado de atención", estados_atencion,
                        index=estados_atencion.index(estado_actual) if estado_actual in estados_atencion else 0,
                        key="alertas_control_estado",
                    )
                with c_nota:
                    nota_control = st.text_input("Nota de seguimiento (opcional)", key="alertas_control_nota")
                with c_guardar:
                    st.write("")
                    if st.button("Guardar atención", type="primary", width="stretch", key="alertas_control_guardar"):
                        atenciones, eventos = cambiar_atencion(
                            fp_control, nuevo_estado,
                            st.session_state.get("alertas_seguimiento_activos", {}),
                            st.session_state.get("alertas_seguimiento_atenciones", {}),
                            st.session_state.get("alertas_seguimiento_eventos", []), nota_control,
                        )
                        st.session_state["alertas_seguimiento_atenciones"] = atenciones
                        st.session_state["alertas_seguimiento_eventos"] = eventos
                        if st.session_state.get("alertas_seguimiento_db_estado") == "conectado":
                            try:
                                activo_actual = st.session_state.get("alertas_seguimiento_activos", {}).get(fp_control, {})
                                evento_actual = eventos[-1] if eventos else {}
                                guardar_cambio_atencion(fp_control, activo_actual, evento_actual)
                                st.success("Estado de atención guardado en Supabase.")
                            except Exception as exc:
                                event_id = registrar_excepcion("guardar_atencion_alerta_supabase", exc, _LOG)
                                st.session_state["alertas_seguimiento_db_estado"] = "error"
                                st.session_state["alertas_seguimiento_db_error"] = event_id
                                st.error(f"No se pudo guardar en Supabase. El cambio permanece en esta sesión. Código: {event_id}.")
                        else:
                            st.warning("El cambio quedó en esta sesión, pero no se pudo confirmar su persistencia en Supabase.")
                        st.rerun()

            with st.expander("Historial de alertas y respaldo", expanded=False):
                st.caption("La bitácora conserva cada corte y los cambios de atención. 'No detectada' no significa que el riesgo esté resuelto.")
                eventos_hist = st.session_state.get("alertas_seguimiento_eventos", [])
                if eventos_hist:
                    df_hist = pd.DataFrame(eventos_hist)
                    cols_hist = [c for c in ["fecha_evento", "evento", "Nivel", "Cultivo", "Estado", "Municipio", "Fuente", "estado_atencion", "Indicador", "nota_seguimiento"] if c in df_hist.columns]
                    st.dataframe(df_hist[cols_hist].sort_values("fecha_evento", ascending=False), width="stretch", hide_index=True, height=300)
                    st.download_button(
                        "Descargar respaldo del historial", data=exportar_historial(eventos_hist),
                        file_name="historial_alertas_siacon.csv", mime="text/csv", key="alertas_historial_exportar",
                    )
                else:
                    st.info("Aún no hay eventos históricos registrados.")
                archivo_hist = st.file_uploader("Recuperar historial desde un respaldo CSV", type=["csv"], key="alertas_historial_importar")
                if archivo_hist is not None and st.button("Importar historial a esta sesión", key="alertas_historial_importar_btn"):
                    try:
                        importados = pd.read_csv(archivo_hist)
                        activos_i, eventos_i, atenciones_i = importar_historial(importados)
                        st.session_state["alertas_seguimiento_activos"] = activos_i
                        st.session_state["alertas_seguimiento_eventos"] = eventos_i
                        st.session_state["alertas_seguimiento_atenciones"] = atenciones_i
                        st.success(f"Historial recuperado en esta sesión: {len(eventos_i):,} eventos. La importación CSV no sobrescribe la bitácora de Supabase.")
                        st.rerun()
                    except Exception as exc:
                        registrar_excepcion("importar_historial_alertas", exc, _LOG)
                        st.error("No se pudo importar el respaldo. Verifica que sea un CSV exportado por este módulo.")

            st.download_button(
                "Descargar alertas (CSV)", data=vista_alertas.to_csv(index=False).encode("utf-8-sig"),
                file_name="alertas_agroalimentarias.csv", mime="text/csv", width="stretch",
                key="alertas_descargar_csv",
            )
        with st.expander("Cobertura y reglas aplicadas", expanded=False):
            st.write("Registros consultados por fuente:")
            st.json(fuentes_usadas)
            st.markdown(
                "- **Fitosanidad:** conserva únicamente el último corte disponible y niveles ALTO/CRÍTICO.\n"
                "- **Avance:** alerta cuando la proporción de superficie siniestrada alcanza el umbral elegido, si las columnas existen.\n"
                "- **SNIIM:** detecta aumentos frente a observaciones de al menos 7 o 30 días anteriores; no representa precio en origen.\n"
                "- **SIACON:** compara los dos últimos años consecutivos disponibles por cultivo, estado y municipio; no compara años con huecos.\n"
                "- **Balanza comercial:** queda fuera de la severidad automática en esta primera versión porque la clasificación arancelaria no equivale de forma directa al catálogo de cultivos SIACON."
            )
    else:
        st.info("Selecciona las fuentes y pulsa **Analizar fuentes y generar alertas**. Las consultas se ejecutan bajo demanda.")

