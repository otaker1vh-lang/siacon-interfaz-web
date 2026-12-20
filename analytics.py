import io
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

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


def calcular_ciclo_y_fenologia_municipal(df_av_calc: pd.DataFrame, col_anio: str = "anio_agricola", mes_corte: int | None = None,) -> pd.DataFrame:
    """
    Estima indirectamente el ciclo productivo y la ventana fenológica por municipio y ciclo
    usando exclusivamente los datos reales de siembra y cosecha mensual del SIAP.
    """
    if df_av_calc.empty:
        return pd.DataFrame()

    es_agricola = (col_anio == "anio_agricola")
    col_mes = "mes_idx_agricola" if es_agricola else "mes"
    lim_max = 18 if es_agricola else 12

    df_w = df_av_calc[df_av_calc[col_mes].between(1, lim_max)].copy()
    if df_w.empty:
        return pd.DataFrame()

    # Incluir 'ciclo' evita mezclar Otoño-Invierno y Primavera-Verano en una misma barra
    grp_cols = [col_anio, "estado", "municipio", "cultivo", "ciclo"]
    agg_m = (
        df_w.groupby(grp_cols + [col_mes], observed=True, as_index=False)[
            ["sembrada_mes_real", "cosechada_mes_real", "produccion_mes_real", "sembrada", "cosechada", "siniestrada", "produccion"]
        ]
        .sum()
    )

    filas = []
    for keys, g in agg_m.groupby(grp_cols, observed=True):
        anio_v, est_v, mun_v, cult_v, ciclo_v = keys
        g = g.sort_values(col_mes)

        s_tot = float(g["sembrada"].max())
        c_tot = float(g["cosechada"].max())
        sin_tot = float(g["siniestrada"].max())
        p_tot = float(g["produccion"].max())
        if s_tot <= 0 and p_tot <= 0:
            continue

        g_s = g[g["sembrada_mes_real"] > 0]
        g_c = g[g["cosechada_mes_real"] > 0]

        ini_s = int(g_s[col_mes].min()) if not g_s.empty else None
        fin_s = int(g_s[col_mes].max()) if not g_s.empty else None
        mes_pond_s = (
            float((g_s[col_mes] * g_s["sembrada_mes_real"]).sum() / g_s["sembrada_mes_real"].sum())
            if not g_s.empty and g_s["sembrada_mes_real"].sum() > 0 else None
        )

        ini_c = int(g_c[col_mes].min()) if not g_c.empty else None
        fin_c = int(g_c[col_mes].max()) if not g_c.empty else None
        mes_pond_c = (
            float((g_c[col_mes] * g_c["cosechada_mes_real"]).sum() / g_c["cosechada_mes_real"].sum())
            if not g_c.empty and g_c["cosechada_mes_real"].sum() > 0 else None
        )

        duracion_meses = (
            round(max(0.5, mes_pond_c - mes_pond_s), 1)
            if (mes_pond_s is not None and mes_pond_c is not None and mes_pond_c >= mes_pond_s)
            else None
        )

        # Evaluar la etapa y el avance exactamente al mes_corte seleccionado
        g_corte = g[g[col_mes] <= mes_corte] if mes_corte is not None else g
        if g_corte.empty:
            etapa = "Sin Actividad"
            pct_cosecha = 0.0
        else:
            ult = g_corte.iloc[-1]
            mes_ult = int(ult[col_mes])
            s_corte = float(ult["sembrada"])
            c_corte = float(ult["cosechada"])
            pct_cosecha = (c_corte / s_tot * 100.0) if s_tot > 0 else 0.0

            if pct_cosecha >= 85.0:
                etapa = "Cierre de Cosecha"
            elif pct_cosecha > 0.0:
                etapa = "Cosecha Activa"
            elif ini_s is not None and ini_c is not None and ini_c > ini_s:
                punto_medio = ini_s + (ini_c - ini_s) / 2.0
                if float(ult["sembrada_mes_real"]) > 0 and mes_ult <= (mes_pond_s or ini_s):
                    etapa = "Siembra / Emergencia"
                elif mes_ult < punto_medio:
                    etapa = "Desarrollo Vegetativo"
                else:
                    etapa = "Floración / Llenado"
            elif s_corte > 0:
                etapa = "Desarrollo Vegetativo"
            else:
                etapa = "Sin Actividad"

        pct_siniestro = (sin_tot / s_tot * 100.0) if s_tot > 0 else 0.0
        rendimiento = (p_tot / c_tot) if c_tot > 0 else 0.0

        filas.append({
            "anio": int(anio_v),
            "estado": est_v,
            "municipio": mun_v,
            "cultivo": cult_v,
            "ciclo": ciclo_v,
            "ini_siembra": ini_s,
            "fin_siembra": fin_s,
            "mes_pond_siembra": round(mes_pond_s, 1) if mes_pond_s is not None else None,
            "ini_cosecha": ini_c,
            "fin_cosecha": fin_c,
            "mes_pond_cosecha": round(mes_pond_c, 1) if mes_pond_c is not None else None,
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

def exportar_excel_ejecutivo(df_export: pd.DataFrame, titulo: str, nombre_hoja: str = "Reporte") -> bytes | None:
    """Genera un archivo .xlsx nativo con formato ejecutivo institucional (sin alertas de HTML)."""
    if df_export.empty:
        return None
    try:
        buf = io.BytesIO()
        with pd.ExcelWriter(buf, engine="openpyxl") as writer:
            df_export.to_excel(writer, index=False, sheet_name=nombre_hoja[:31], startrow=2)
            ws = writer.sheets[nombre_hoja[:31]]

            n_cols = len(df_export.columns)
            n_rows = len(df_export)

            # Título superior
            ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=n_cols)
            cell_t = ws.cell(row=1, column=1, value=titulo)
            cell_t.font = Font(name="Calibri", size=14, bold=True, color="FFFFFF")
            cell_t.fill = PatternFill("solid", fgColor="691C32")
            cell_t.alignment = Alignment(horizontal="left", vertical="center", indent=1)
            ws.row_dimensions[1].height = 28

            # Encabezados de tabla (fila 3)
            fill_hdr = PatternFill("solid", fgColor="1E293B")
            font_hdr = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
            borde_fino = Border(
                bottom=Side(style="thin", color="CBD5E1"),
                top=Side(style="thin", color="CBD5E1"),
            )
            ws.row_dimensions[3].height = 22
            for col_idx in range(1, n_cols + 1):
                c = ws.cell(row=3, column=col_idx)
                c.fill = fill_hdr
                c.font = font_hdr
                c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)

            # Filas de datos y formatos condicionales
            fill_alt = PatternFill("solid", fgColor="F8FAFC")
            fill_crit = PatternFill("solid", fgColor="FEE2E2")
            font_crit = Font(name="Calibri", size=10, bold=True, color="991B1B")
            fill_warn = PatternFill("solid", fgColor="FEF3C7")
            font_warn = Font(name="Calibri", size=10, bold=True, color="92400E")
            fill_ok = PatternFill("solid", fgColor="DCFCE7")
            font_ok = Font(name="Calibri", size=10, bold=True, color="166534")

            for r_idx in range(4, 4 + n_rows):
                for c_idx, col_name in enumerate(df_export.columns, start=1):
                    cell = ws.cell(row=r_idx, column=c_idx)
                    cell.border = borde_fino
                    if r_idx % 2 == 1:
                        cell.fill = fill_alt

                    cn_low = str(col_name).lower()
                    if "precio" in cn_low or "usd" in cn_low:
                        cell.number_format = "$#,##0.00"
                    elif "%" in cn_low or "var." in cn_low:
                        if isinstance(cell.value, (int, float)):
                            cell.value = cell.value / 100.0
                        cell.number_format = "+0.0%;-0.0%;0.0%"
                    elif any(k in cn_low for k in ("sembrada", "cosechada", "produccion", "producción", "ha", "ton")):
                        cell.number_format = "#,##0.00"

                    if cn_low == "nivel":
                        v_str = str(cell.value).upper()
                        if "CRÍTIC" in v_str:
                            cell.fill, cell.font = fill_crit, font_crit
                        elif "ALERTA" in v_str:
                            cell.fill, cell.font = fill_warn, font_warn
                        elif "ESTABLE" in v_str:
                            cell.fill, cell.font = fill_ok, font_ok

            # Autoajuste de columnas, autofiltro y panel inmovilizado
            for c_idx, col_name in enumerate(df_export.columns, start=1):
                max_len = max(
                    len(str(col_name)),
                    int(df_export[col_name].astype(str).str.len().quantile(0.95)) if n_rows > 0 else 10,
                )
                ws.column_dimensions[get_column_letter(c_idx)].width = min(max(max_len + 4, 12), 45)

            ws.auto_filter.ref = f"A3:{get_column_letter(n_cols)}{3 + n_rows}"
            ws.freeze_panes = "A4"

        return buf.getvalue()
    except Exception:
        return None


def generar_grafica_png_sniim(df_sn: pd.DataFrame, producto_lbl: str, unidad_lbl: str, max_centrales: int = 5) -> bytes | None:
    """Genera un PNG ejecutivo (300 DPI, fondo blanco) de precio por central con etiquetas en cambios."""
    if df_sn.empty:
        return None

    df_p = df_sn.copy()
    df_p["fecha"] = pd.to_datetime(df_p["fecha"])
    top_cent = df_p["central_abasto"].value_counts().head(max_centrales).index.tolist()
    df_p = df_p[df_p["central_abasto"].isin(top_cent)]

    paleta = ["#691C32", "#9F7D38", "#1E7E4A", "#B91C1C", "#1D4ED8"]
    fig, ax = plt.subplots(figsize=(14, 7.2), dpi=220)
    fig.patch.set_facecolor("#FFFFFF")
    ax.set_facecolor("#FFFFFF")

    for idx, cent in enumerate(top_cent):
        g = df_p[df_p["central_abasto"] == cent].groupby("fecha", as_index=False)["precio_promedio"].mean().sort_values("fecha")
        if g.empty:
            continue
        color = paleta[idx % len(paleta)]
        ax.plot(g["fecha"], g["precio_promedio"], marker="o", markersize=4.5, linewidth=2.0, color=color, label=cent)

        # Anotar solo inicio, fin y puntos donde el precio cambia (>2%)
        vals = g["precio_promedio"].values
        fechas = g["fecha"].values
        for i in range(len(vals)):
            cambio = (i == 0) or (i == len(vals) - 1) or (abs(vals[i] - vals[i - 1]) / max(vals[i - 1], 1e-6) > 0.02)
            if cambio:
                ax.annotate(
                    f"${vals[i]:,.2f}",
                    (fechas[i], vals[i]),
                    textcoords="offset points",
                    xytext=(0, 7),
                    ha="center",
                    fontsize=8,
                    fontweight="bold",
                    color=color,
                )

    ax.set_title(f"Precio por central de abasto: {producto_lbl}", fontsize=16, fontweight="bold", color="#691C32", pad=22)
    fig.suptitle(f"{unidad_lbl} · Top {len(top_cent)} centrales", y=0.925, fontsize=10, color="#475569")
    ax.set_ylabel(f"Precio promedio ({unidad_lbl})", fontsize=10, color="#334155")
    ax.set_xlabel("Fecha", fontsize=10, color="#334155")
    ax.grid(True, linestyle="-", alpha=0.25, color="#CBD5E1")
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    plt.xticks(rotation=45, ha="right", fontsize=8, color="#475569")
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.16), ncol=2, frameon=False, fontsize=9)
    plt.tight_layout()

    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=220, bbox_inches="tight", facecolor="#FFFFFF")
    plt.close(fig)
    return buf.getvalue()