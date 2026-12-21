"""Motor conservador de alertas agroalimentarias SIACON.

Las reglas generan señales de seguimiento, no diagnósticos agronómicos ni
pronósticos. No modifica ni persiste datos de las fuentes.
"""
from __future__ import annotations

import re
import unicodedata
from typing import Any

import numpy as np
import pandas as pd


def normalizar_texto(valor: Any) -> str:
    if valor is None or (isinstance(valor, float) and np.isnan(valor)):
        return ""
    s = unicodedata.normalize("NFD", str(valor).strip().lower())
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return re.sub(r"\s+", " ", s)


def _num(df: pd.DataFrame, col: str) -> pd.Series:
    return pd.to_numeric(df[col], errors="coerce") if col in df.columns else pd.Series(np.nan, index=df.index)


def _alerta(fuente: str, tipo: str, nivel: str, cultivo: str = "", estado: str = "",
            municipio: str = "", fecha: Any = None, evidencia: str = "", valor: Any = np.nan,
            unidad: str = "", recomendacion: str = "", confianza: str = "Media") -> dict:
    return {
        "Nivel": nivel, "Tipo": tipo, "Cultivo": cultivo or "No identificado",
        "Estado": estado or "Nacional", "Municipio": municipio or "No identificado",
        "Fecha": str(fecha)[:10] if pd.notna(fecha) else "N/D",
        "Fuente": fuente, "Indicador": evidencia, "Valor": valor, "Unidad": unidad,
        "Confianza": confianza, "Acción sugerida": recomendacion,
    }


def alertas_fitosanitarias(df: pd.DataFrame) -> list[dict]:
    if df is None or df.empty or "nivel_riesgo" not in df.columns:
        return []
    d = df.copy()
    fecha_col = "fecha_calculo" if "fecha_calculo" in d.columns else None
    fecha = pd.to_datetime(d[fecha_col], errors="coerce") if fecha_col else pd.Series(pd.NaT, index=d.index)
    if fecha.notna().any():
        d = d.loc[fecha.eq(fecha.max())].copy()
        fecha_corte = fecha.max().date()
    else:
        fecha_corte = None
    d["_nivel"] = d["nivel_riesgo"].astype(str).str.upper().str.strip()
    d = d[d["_nivel"].isin(["CRÍTICO", "CRITICO", "ALTO"])].copy()
    if d.empty:
        return []
    keys = [c for c in ["estado", "municipio", "cultivo", "riesgo", "tipo", "nivel_riesgo"] if c in d.columns]
    d = d.drop_duplicates(subset=keys or None)
    out = []
    for _, r in d.iterrows():
        nivel_raw = str(r.get("_nivel", "")).replace("CRITICO", "CRÍTICO")
        nivel = "Crítica" if nivel_raw == "CRÍTICO" else "Alta"
        gdd = r.get("gdd_acumulado", np.nan)
        progreso = r.get("progreso_pct", np.nan)
        riesgo = str(r.get("riesgo", r.get("tipo", "Riesgo fitosanitario")))
        ev = f"{riesgo}; severidad {nivel_raw}"
        if pd.notna(progreso):
            ev += f"; progreso térmico {float(progreso):.1f}%"
        if pd.notna(gdd):
            ev += f"; GDD {float(gdd):.1f}"
        out.append(_alerta(
            "Monitor fitosanitario", "Riesgo fitosanitario", nivel,
            str(r.get("cultivo", "")), str(r.get("estado", "")), str(r.get("municipio", "")),
            fecha_corte, ev, float(progreso) if pd.notna(progreso) else np.nan, "% GDD",
            "Priorizar verificación técnica en campo y revisar la ficha de riesgo/plaga original.",
            "Alta" if fecha_corte else "Media",
        ))
    return out


def alertas_avance(df: pd.DataFrame, umbral_siniestro_pct: float = 20.0) -> list[dict]:
    """Señala proporción elevada de superficie siniestrada solo si ambas áreas existen."""
    if df is None or df.empty:
        return []
    col_sem = next((c for c in ("sembrada", "sembrada_ha", "superficie_sembrada") if c in df.columns), None)
    col_sin = next((c for c in ("siniestrada", "siniestrada_ha", "superficie_siniestrada") if c in df.columns), None)
    if not col_sem or not col_sin:
        return []
    d = df.copy()
    d["_sem"] = _num(d, col_sem)
    d["_sin"] = _num(d, col_sin)
    dims = [c for c in ("estado", "municipio", "cultivo", "anio_reporte", "anio_agricola", "ciclo", "modalidad") if c in d.columns]
    if not dims:
        return []
    # Si hay corte temporal, usar el más reciente por grupo espacial-productivo.
    fecha_col = next((c for c in ("fecha", "fecha_reporte", "fecha_corte") if c in d.columns), None)
    if fecha_col:
        d["_fecha"] = pd.to_datetime(d[fecha_col], errors="coerce")
        base_dims = [c for c in dims if c not in ("anio_reporte", "anio_agricola")]
        if d["_fecha"].notna().any():
            d = d.sort_values("_fecha").groupby(base_dims, dropna=False).tail(1)
    # Evita sumar cortes repetidos: solo agrega si hay granularidad explícita de ciclo/modalidad.
    group_dims = [c for c in ("estado", "municipio", "cultivo", "anio_reporte", "anio_agricola", "ciclo", "modalidad") if c in d.columns]
    agg = d.groupby(group_dims, dropna=False).agg(sembrada=("_sem", "max"), siniestrada=("_sin", "max")).reset_index()
    agg = agg[(agg["sembrada"] > 0) & agg["siniestrada"].notna()]
    agg["pct"] = agg["siniestrada"] / agg["sembrada"] * 100
    agg = agg[agg["pct"] >= float(umbral_siniestro_pct)]
    out = []
    for _, r in agg.iterrows():
        nivel = "Alta" if r["pct"] >= 35 else "Preventiva"
        cultivo = str(r.get("cultivo", ""))
        out.append(_alerta(
            "Avance agrícola", "Proporción de superficie siniestrada", nivel, cultivo,
            str(r.get("estado", "")), str(r.get("municipio", "")),
            evidencia=f"{r['siniestrada']:,.1f} ha siniestradas de {r['sembrada']:,.1f} ha sembradas",
            valor=round(float(r["pct"]), 1), unidad="% de superficie sembrada",
            recomendacion="Verificar el reporte, ciclo y causas de siniestro antes de definir acciones.",
            confianza="Media",
        ))
    return out


def alertas_precios(df: pd.DataFrame, umbral_semanal: float = 8.0, umbral_mensual: float = 15.0) -> list[dict]:
    if df is None or df.empty or not {"fecha", "producto", "precio_promedio"}.issubset(df.columns):
        return []
    d = df.copy()
    d["fecha"] = pd.to_datetime(d["fecha"], errors="coerce")
    d["precio_promedio"] = _num(d, "precio_promedio")
    d = d.dropna(subset=["fecha", "precio_promedio"])
    if d.empty:
        return []
    dims = [c for c in ("producto", "calidad", "unidad") if c in d.columns]
    if "calidad" not in dims:
        d["calidad"] = "Sin especificar"
        dims.append("calidad")
    corte = d["fecha"].max()
    serie = d.groupby(dims + ["fecha"], dropna=False, as_index=False)["precio_promedio"].median()
    out = []
    for keys, g in serie.groupby(dims, dropna=False):
        g = g.sort_values("fecha")
        actual = g.iloc[-1]
        if actual["precio_promedio"] <= 0:
            continue
        variaciones = {}
        for dias, etiqueta in ((7, "semanal"), (30, "mensual")):
            ref = g[g["fecha"] <= actual["fecha"] - pd.Timedelta(days=dias)]
            if not ref.empty and ref.iloc[-1]["precio_promedio"] > 0:
                variaciones[etiqueta] = (actual["precio_promedio"] / ref.iloc[-1]["precio_promedio"] - 1) * 100
        if not variaciones:
            continue
        if not ((variaciones.get("semanal", -np.inf) >= umbral_semanal) or
                (variaciones.get("mensual", -np.inf) >= umbral_mensual)):
            continue
        if variaciones.get("semanal", -np.inf) >= 15 or variaciones.get("mensual", -np.inf) >= 30:
            nivel = "Alta"
        else:
            nivel = "Preventiva"
        prod = str(actual.get("producto", ""))
        cal = str(actual.get("calidad", ""))
        unidad = str(actual.get("unidad", ""))
        ev = "; ".join(f"variación {k}: {v:+.1f}%" for k, v in variaciones.items())
        out.append(_alerta(
            "SNIIM", "Variación de precio", nivel, prod, "Nacional", "",
            actual["fecha"].date(), f"{cal}; {ev}", float(actual["precio_promedio"]), unidad,
            "Revisar cotizaciones, calidad, unidad y central de abasto; no interpretar como precio en origen.",
            "Media",
        ))
    return out


def alertas_siacon(df: pd.DataFrame, caida_preventiva_pct: float = 20.0, caida_alta_pct: float = 35.0) -> list[dict]:
    """Detecta descensos interanuales solo entre años consecutivos observados."""
    required = {"anio", "cultivo", "estado", "municipio", "volumenproduccion"}
    if df is None or df.empty or not required.issubset(df.columns):
        return []
    d = df.copy()
    d["anio"] = pd.to_numeric(d["anio"], errors="coerce")
    d["volumenproduccion"] = _num(d, "volumenproduccion")
    d = d.dropna(subset=["anio", "volumenproduccion"])
    keys = ["cultivo", "estado", "municipio"]
    agg = d.groupby(keys + ["anio"], dropna=False, as_index=False)["volumenproduccion"].sum(min_count=1)
    out = []
    for _, g in agg.groupby(keys, dropna=False):
        g = g.sort_values("anio")
        if len(g) < 2:
            continue
        prev, curr = g.iloc[-2], g.iloc[-1]
        if int(curr["anio"])-int(prev["anio"]) != 1 or prev["volumenproduccion"] <= 0:
            continue
        pct = (curr["volumenproduccion"] / prev["volumenproduccion"] - 1) * 100
        if pct > -caida_preventiva_pct:
            continue
        nivel = "Alta" if pct <= -caida_alta_pct else "Preventiva"
        out.append(_alerta(
            "SIACON", "Descenso interanual de producción", nivel,
            str(curr["cultivo"]), str(curr["estado"]), str(curr["municipio"]),
            int(curr["anio"]), f"{prev['volumenproduccion']:,.1f} ton ({int(prev['anio'])}) → {curr['volumenproduccion']:,.1f} ton ({int(curr['anio'])})",
            round(float(pct), 1), "% interanual",
            "Contrastar superficie cosechada, rendimiento, clima y posibles revisiones estadísticas antes de atribuir causas.",
            "Media",
        ))
    return out


def generar_alertas_integradas(df_fito=None, df_avance=None, df_sniim=None, df_siacon=None,
                                umbral_siniestro_pct: float = 20.0,
                                umbral_semanal_precio: float = 8.0,
                                umbral_mensual_precio: float = 15.0) -> pd.DataFrame:
    alertas = []
    alertas.extend(alertas_fitosanitarias(df_fito if df_fito is not None else pd.DataFrame()))
    alertas.extend(alertas_avance(df_avance if df_avance is not None else pd.DataFrame(), umbral_siniestro_pct))
    alertas.extend(alertas_precios(df_sniim if df_sniim is not None else pd.DataFrame(), umbral_semanal_precio, umbral_mensual_precio))
    alertas.extend(alertas_siacon(df_siacon if df_siacon is not None else pd.DataFrame()))

    # Convergencia: solo se crea cuando dos fuentes independientes coinciden
    # exactamente en cultivo + estado + municipio; no se infieren equivalencias difusas.
    base = pd.DataFrame(alertas)
    if not base.empty:
        base["_cultivo_key"] = base["Cultivo"].map(normalizar_texto)
        base["_estado_key"] = base["Estado"].map(normalizar_texto)
        base["_municipio_key"] = base["Municipio"].map(normalizar_texto)
        base = base[(base["_cultivo_key"] != "") & (base["_estado_key"] != "") & (base["_municipio_key"] != "")]
        for _, grupo in base.groupby(["_cultivo_key", "_estado_key", "_municipio_key"], dropna=False):
            fuentes = sorted(set(grupo["Fuente"].astype(str)))
            if len(fuentes) < 2:
                continue
            niveles = set(grupo["Nivel"].astype(str))
            nivel = "Crítica" if "Crítica" in niveles else ("Alta" if "Alta" in niveles else "Preventiva")
            primera = grupo.iloc[0]
            alertas.append(_alerta(
                "Cruce multisource", "Convergencia de señales", nivel,
                str(primera["Cultivo"]), str(primera["Estado"]), str(primera["Municipio"]),
                pd.Timestamp.now().date(), "Coincidencia de señales en: " + ", ".join(fuentes),
                len(fuentes), "fuentes independientes",
                "Priorizar revisión territorial conjunta; confirmar fechas, ciclo y cobertura de cada fuente antes de actuar.",
                "Media",
            ))
    cols = ["Nivel", "Tipo", "Cultivo", "Estado", "Municipio", "Fecha", "Fuente", "Indicador", "Valor", "Unidad", "Confianza", "Acción sugerida"]
    out = pd.DataFrame(alertas, columns=cols)
    if not out.empty:
        orden = {"Crítica": 0, "Alta": 1, "Preventiva": 2}
        out["_orden"] = out["Nivel"].map(orden).fillna(9)
        out = out.sort_values(["_orden", "Fecha", "Cultivo"], ascending=[True, False, True]).drop(columns="_orden").reset_index(drop=True)
    return out


def resumir_alertas_territoriales(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Resume señales por estado y municipio; cuenta alertas sin mezclar magnitudes."""
    cols = ["Estado", "Municipio", "Cultivo", "Fuente", "Nivel"]
    if df is None or df.empty or not set(cols).issubset(df.columns):
        vacio = pd.DataFrame(columns=["estado_key", "alertas", "severidad_max", "cultivos", "fuentes", "municipios"])
        return vacio.copy(), vacio.copy()
    d = df.copy()
    equivalencias_estado = {
        "veracruz de ignacio de la llave": "veracruz",
        "coahuila de zaragoza": "coahuila",
        "michoacan de ocampo": "michoacan",
        "estado de mexico": "mexico",
    }
    d["estado_key"] = d["Estado"].map(lambda x: equivalencias_estado.get(normalizar_texto(x), normalizar_texto(x)))
    d["municipio_key"] = d["Municipio"].map(normalizar_texto)
    d["severidad"] = d["Nivel"].map({"Preventiva": 1, "Alta": 2, "Crítica": 3}).fillna(0).astype(int)
    d = d[d["estado_key"].ne("") & d["estado_key"].ne("nacional")]
    estados = d.groupby("estado_key", as_index=False).agg(
        alertas=("Nivel", "size"), severidad_max=("severidad", "max"),
        cultivos=("Cultivo", "nunique"), municipios=("Municipio", "nunique"),
        fuentes=("Fuente", "nunique"),
    )
    municipios = d[d["municipio_key"].ne("") & d["municipio_key"].ne("no identificado")].groupby(
        ["estado_key", "municipio_key"], as_index=False
    ).agg(alertas=("Nivel", "size"), severidad_max=("severidad", "max"),
          cultivos=("Cultivo", "nunique"), fuentes=("Fuente", "nunique"))
    return estados, municipios
