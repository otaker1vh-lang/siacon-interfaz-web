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

COLORES_FENOLOGIA = {
    "Siembra / Emergencia": "#A5D6A7",
    "Desarrollo Vegetativo": "#4CAF50",
    "Floración / Llenado": "#FACC15",
    "Cosecha Activa": "#F97316",
    "Cierre de Cosecha": "#8D6E63",
    "Sin Actividad": "#334155",
}


def calcular_ciclo_y_fenologia_municipal(df_av_calc: pd.DataFrame, col_anio: str = "anio_agricola") -> pd.DataFrame:
    """
    Estima indirectamente el ciclo productivo y la ventana fenológica por municipio
    usando exclusivamente los datos reales de siembra y cosecha mensual del SIAP.
    """
    if df_av_calc.empty:
        return pd.DataFrame()

    df_w = df_av_calc[df_av_calc["mes_idx_agricola"].between(1, 18)].copy()
    if df_w.empty:
        return pd.DataFrame()

    grp_cols = [col_anio, "estado", "municipio", "cultivo"]
    agg_m = (
        df_w.groupby(grp_cols + ["mes_idx_agricola"], observed=True, as_index=False)[
            ["sembrada_mes_real", "cosechada_mes_real", "produccion_mes_real", "sembrada", "cosechada", "siniestrada", "produccion"]
        ]
        .sum()
    )

    filas = []
    for keys, g in agg_m.groupby(grp_cols, observed=True):
        anio_v, est_v, mun_v, cult_v = keys
        g = g.sort_values("mes_idx_agricola")

        s_tot = float(g["sembrada"].max())
        c_tot = float(g["cosechada"].max())
        sin_tot = float(g["siniestrada"].max())
        p_tot = float(g["produccion"].max())
        if s_tot <= 0 and p_tot <= 0:
            continue

        g_s = g[g["sembrada_mes_real"] > 0]
        g_c = g[g["cosechada_mes_real"] > 0]

        ini_s = int(g_s["mes_idx_agricola"].min()) if not g_s.empty else None
        fin_s = int(g_s["mes_idx_agricola"].max()) if not g_s.empty else None
        mes_pond_s = (
            float((g_s["mes_idx_agricola"] * g_s["sembrada_mes_real"]).sum() / g_s["sembrada_mes_real"].sum())
            if not g_s.empty and g_s["sembrada_mes_real"].sum() > 0 else None
        )

        ini_c = int(g_c["mes_idx_agricola"].min()) if not g_c.empty else None
        fin_c = int(g_c["mes_idx_agricola"].max()) if not g_c.empty else None
        mes_pond_c = (
            float((g_c["mes_idx_agricola"] * g_c["cosechada_mes_real"]).sum() / g_c["cosechada_mes_real"].sum())
            if not g_c.empty and g_c["cosechada_mes_real"].sum() > 0 else None
        )

        duracion_meses = (
            round(max(0.5, mes_pond_c - mes_pond_s), 1)
            if (mes_pond_s is not None and mes_pond_c is not None and mes_pond_c >= mes_pond_s)
            else None
        )

        # Etapa actual al último mes reportado del municipio en ese año
        ult = g.iloc[-1]
        mes_ult = int(ult["mes_idx_agricola"])
        pct_cosecha = (float(ult["cosechada"]) / s_tot * 100.0) if s_tot > 0 else 0.0
        pct_siniestro = (sin_tot / s_tot * 100.0) if s_tot > 0 else 0.0
        rendimiento = (p_tot / c_tot) if c_tot > 0 else 0.0

        if pct_cosecha >= 85.0:
            etapa = "Cierre de Cosecha"
        elif pct_cosecha > 0.0:
            etapa = "Cosecha Activa"
        elif float(ult["sembrada_mes_real"]) > 0:
            etapa = "Siembra / Emergencia"
        elif ini_s is not None and ini_c is not None and ini_c > ini_s:
            punto_medio = ini_s + (ini_c - ini_s) / 2.0
            etapa = "Desarrollo Vegetativo" if mes_ult < punto_medio else "Floración / Llenado"
        elif s_tot > 0:
            etapa = "Desarrollo Vegetativo"
        else:
            etapa = "Sin Actividad"

        filas.append({
            "anio": int(anio_v),
            "estado": est_v,
            "municipio": mun_v,
            "cultivo": cult_v,
            "ini_siembra": ini_s,
            "fin_siembra": fin_s,
            "ini_cosecha": ini_c,
            "fin_cosecha": fin_c,
            "duracion_ciclo_meses": duracion_meses,
            "etapa_actual": etapa,
            "sembrada_max": s_tot,
            "cosechada_max": c_tot,
            "produccion_max": p_tot,
            "avance_cosecha_pct": round(pct_cosecha, 1),
            "siniestralidad_pct": round(pct_siniestro, 1),
            "rendimiento_ton_ha": round(rendimiento, 2),
        })

    return pd.DataFrame(filas)