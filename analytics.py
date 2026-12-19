import io
import numpy as np
import pandas as pd

COLUMNAS_BASE_SQL = [
    "volumenproduccion",
    "sembrada",
    "cosechada",
    "siniestrada",
    "valorproduccion",
]

COLUMNAS_METRICAS = {
    "Producción": "volumenproduccion",
    "Superficie sembrada": "sembrada",
    "Superficie cosechada": "cosechada",
    "Superficie siniestrada": "siniestrada",
    "Rendimiento": "rendimiento",
    "Valor de la producción": "valorproduccion",
    "Precio medio rural": "preciomediorural",
    "Índice de siniestralidad": "indice_siniestralidad",
}

UNIDADES_METRICAS = {
    "Producción": "ton",
    "Superficie sembrada": "ha",
    "Superficie cosechada": "ha",
    "Superficie siniestrada": "ha",
    "Rendimiento": "ton/ha",
    "Valor de la producción": "miles de pesos",
    "Precio medio rural": "$/ton",
    "Índice de siniestralidad": "%",
}


def calcular_metricas_ponderadas(df: pd.DataFrame) -> pd.DataFrame:
    """Calcula todas las métricas SIACON usando razones ponderadas exactas."""
    out = df.copy()
    for col in COLUMNAS_BASE_SQL:
        if col not in out.columns:
            out[col] = 0.0
        out[col] = pd.to_numeric(out[col], errors="coerce").fillna(0.0)

    out["Producción"] = out["volumenproduccion"]
    out["Superficie sembrada"] = out["sembrada"]
    out["Superficie cosechada"] = out["cosechada"]
    out["Superficie siniestrada"] = out["siniestrada"]
    out["Valor de la producción"] = out["valorproduccion"]

    # Rendimiento ponderado: ton / ha cosechada
    out["Rendimiento"] = np.where(
        out["cosechada"] > 0,
        out["volumenproduccion"] / out["cosechada"],
        0.0,
    )

    # Precio medio rural ponderado: (miles de pesos * 1000) / ton
    out["Precio medio rural"] = np.where(
        out["volumenproduccion"] > 0,
        (out["valorproduccion"] * 1000.0) / out["volumenproduccion"],
        0.0,
    )

    # Índice de siniestralidad ponderado: (ha siniestrada / ha sembrada) * 100
    out["Índice de siniestralidad"] = np.where(
        out["sembrada"] > 0,
        (out["siniestrada"] / out["sembrada"]) * 100.0,
        0.0,
    )
    return out


def agregar_siacon(df: pd.DataFrame, group_cols: list[str]) -> pd.DataFrame:
    """Agrupa por las dimensiones indicadas sumando variables base y recalculando ratios ponderados."""
    if df.empty:
        return df.copy()
    present_base = [c for c in COLUMNAS_BASE_SQL if c in df.columns]
    agg_df = df.groupby(group_cols, as_index=False)[present_base].sum()
    return calcular_metricas_ponderadas(agg_df)


def calcular_tmac(val_ini: float, val_fin: float, n_periodos: int) -> float | None:
    """Calcula la Tasa Media Anual de Crecimiento (CAGR) en porcentaje."""
    if n_periodos <= 0 or val_ini <= 0 or val_fin <= 0:
        return None
    return (((val_fin / val_ini) ** (1.0 / n_periodos)) - 1.0) * 100.0


def pronosticar_holt_amortiguado(
    y_values: np.ndarray,
    horizonte: int,
    alpha: float = 0.35,
    beta: float = 0.15,
    phi: float = 0.88,
):
    """
    Suavizamiento exponencial de Holt con tendencia amortiguada (sin dependencias externas).
    Evita proyecciones lineales explosivas en precios agrícolas volátiles.
    """
    y = np.asarray(y_values, dtype=float)
    n = len(y)
    if n == 0:
        return np.array([]), np.array([]), np.array([]), 0.0
    if n == 1:
        y_fut = np.full(horizonte, y[0])
        return y_fut, y_fut, y_fut, 0.0

    level = y[0]
    trend = y[1] - y[0]
    fitted = [level]

    for t in range(1, n):
        prev_level = level
        prev_trend = trend
        pred_t = prev_level + phi * prev_trend
        fitted.append(pred_t)
        level = alpha * y[t] + (1.0 - alpha) * pred_t
        trend = beta * (level - prev_level) + (1.0 - beta) * phi * prev_trend

    residuos = y - np.asarray(fitted)
    std_err = float(np.std(residuos)) if n > 2 else float(np.std(y))

    y_fut = []
    banda_sup = []
    banda_inf = []
    phi_sum = 0.0
    for h in range(1, horizonte + 1):
        phi_sum += phi ** h
        pred_h = max(0.0, level + phi_sum * trend)
        margen = 1.28 * std_err * np.sqrt(h)
        y_fut.append(pred_h)
        banda_sup.append(pred_h + margen)
        banda_inf.append(max(0.0, pred_h - margen))

    return (
        np.asarray(y_fut),
        np.asarray(banda_sup),
        np.asarray(banda_inf),
        float(trend * phi),
    )


def df_a_excel_bytes(df_export: pd.DataFrame, nombre_hoja: str = "Datos") -> bytes | None:
    """Exporta un DataFrame a bytes .xlsx de forma segura."""
    try:
        buf = io.BytesIO()
        with pd.ExcelWriter(buf, engine="openpyxl") as writer:
            df_export.to_excel(writer, index=False, sheet_name=nombre_hoja[:31])
        return buf.getvalue()
    except ImportError:
        return None

def clasificar_subsector_agro(capitulo: str) -> str:
    """Agrupa los capítulos HS2 en los 4 subsectores oficiales de los reportes SADER/SIAP."""
    cap = str(capitulo).zfill(2)
    if cap in ("06", "07", "08", "09", "10", "12", "13", "14"):
        return "Agrícola"
    if cap in ("01", "04", "05"):
        return "Pecuario y Apícola"
    if cap in ("03",):
        return "Pesquero"
    # Capítulos 02 (carnes procesadas/cortes), 11, 15 a 24
    return "Agroindustrial"

MESES_CORTO = {
    1: "Ene", 2: "Feb", 3: "Mar", 4: "Abr", 5: "May", 6: "Jun",
    7: "Jul", 8: "Ago", 9: "Sep", 10: "Oct", 11: "Nov", 12: "Dic",
}

ETIQUETAS_18_MESES = {
    1: "Oct (t-1)", 2: "Nov (t-1)", 3: "Dic (t-1)",
    4: "Ene", 5: "Feb", 6: "Mar", 7: "Abr", 8: "May", 9: "Jun",
    10: "Jul", 11: "Ago", 12: "Sep", 13: "Oct", 14: "Nov", 15: "Dic",
    16: "Ene (t+1)", 17: "Feb (t+1)", 18: "Mar (t+1)",
}


def calcular_avance_mensual_real(df_avance: pd.DataFrame) -> pd.DataFrame:
    """
    Calcula el incremento mensual real (delta mes a mes) a partir de los datos
    acumulados del SIAP, respetando la secuencia cronológica de 18 meses del
    Año Agrícola (Oct t-1 a Mar t+1): Nov - Oct, Ene - Dic, ..., Mar(t+1) - Feb(t+1).
    """
    if df_avance.empty:
        return df_avance.copy()

    df_out = df_avance.copy()

    if "anio_reporte" not in df_out.columns:
        df_out["anio_reporte"] = df_out["anio"]
    if "anio_agricola" not in df_out.columns:
        df_out["anio_agricola"] = df_out["anio_reporte"]

    # Índice de 1 a 18 dentro del Año Agrícola
    dif_anio = df_out["anio_reporte"].astype(int) - df_out["anio_agricola"].astype(int)
    df_out["mes_idx_agricola"] = (dif_anio * 12) + df_out["mes"].astype(int) + 3
    df_out["mes_etiqueta_agricola"] = df_out["mes_idx_agricola"].map(ETIQUETAS_18_MESES).fillna(
        df_out["mes"].map(MESES_CORTO)
    )

    llave_serie = ["anio_agricola", "cultivo", "ciclo", "modalidad", "estado", "municipio"]
    df_out = df_out.sort_values(llave_serie + ["anio_reporte", "mes"]).reset_index(drop=True)

    for col in ["sembrada", "cosechada", "siniestrada", "produccion"]:
        diff_col = df_out.groupby(llave_serie, observed=True)[col].diff()
        df_out[f"{col}_mes_real"] = diff_col.fillna(df_out[col]).clip(lower=0.0)

    return df_out