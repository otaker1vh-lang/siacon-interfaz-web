"""Seguimiento histórico de señales SIACON. No modifica fuentes oficiales."""
from __future__ import annotations
import hashlib
import json
import unicodedata
from typing import Any
import pandas as pd

SEVERIDAD = {"Preventiva": 1, "Alta": 2, "Crítica": 3}
COLUMNAS_ALERTA = ["Nivel", "Tipo", "Cultivo", "Estado", "Municipio", "Fecha", "Fuente", "Indicador", "Valor", "Unidad", "Confianza", "Acción sugerida"]

def _norm(v: Any) -> str:
    if v is None or pd.isna(v):
        return ""
    s = unicodedata.normalize("NFKD", str(v).strip().casefold())
    return "".join(c for c in s if not unicodedata.combining(c))

def huella_alerta(row: dict | pd.Series) -> str:
    # No incluir severidad ni evidencia: la misma señal puede escalar y debe conservar identidad.
    campos = ["Fuente", "Tipo", "Cultivo", "Estado", "Municipio"]
    clave = "|".join(_norm(row.get(c, "")) for c in campos)
    return hashlib.sha256(clave.encode("utf-8")).hexdigest()[:20]

def actualizar_historial(alertas: pd.DataFrame, activos_previos: dict | None = None,
                         eventos_previos: list | None = None, atenciones_previas: dict | None = None,
                         fecha_evento: str | None = None):
    activos_previos = activos_previos or {}
    eventos = list(eventos_previos or [])
    atenciones = dict(atenciones_previas or {})
    ahora = fecha_evento or pd.Timestamp.now().strftime("%Y-%m-%d %H:%M:%S")
    actuales = {}
    filas = []
    if alertas is not None and not alertas.empty:
        for _, sr in alertas.iterrows():
            row = {k: (None if pd.isna(v) else v) for k, v in sr.to_dict().items()}
            fp = huella_alerta(row)
            prev = activos_previos.get(fp)
            if prev is None:
                cambio = "NUEVA"
            else:
                antes = SEVERIDAD.get(str(prev.get("Nivel", "")), 0)
                ahora_nivel = SEVERIDAD.get(str(row.get("Nivel", "")), 0)
                cambio = "ESCALÓ" if ahora_nivel > antes else ("DESESCALÓ" if ahora_nivel < antes else "VIGENTE")
            atencion = atenciones.get(fp, "Pendiente")
            item = {**row, "fingerprint": fp, "fecha_evento": ahora,
                    "estado_seguimiento": cambio, "estado_atencion": atencion,
                    "evento": cambio}
            actuales[fp] = item
            filas.append(item)
            eventos.append(item.copy())
    # La ausencia en un corte no significa resolución: se registra como no detectada.
    for fp, prev in activos_previos.items():
        if fp not in actuales:
            item = {**prev, "fingerprint": fp, "fecha_evento": ahora,
                    "estado_seguimiento": "NO DETECTADA", "evento": "NO DETECTADA",
                    "estado_atencion": atenciones.get(fp, prev.get("estado_atencion", "Pendiente"))}
            eventos.append(item)
    enriched = pd.DataFrame(filas)
    return actuales, eventos, atenciones, enriched

def cambiar_atencion(fingerprint: str, estado: str, activos: dict, atenciones: dict,
                     eventos: list, nota: str = ""):
    permitidos = {"Pendiente", "En revisión", "Atendida", "Descartada"}
    if estado not in permitidos or fingerprint not in activos:
        return atenciones, eventos
    atenciones = dict(atenciones)
    atenciones[fingerprint] = estado
    ahora = pd.Timestamp.now().strftime("%Y-%m-%d %H:%M:%S")
    base = dict(activos[fingerprint])
    base.update({"fecha_evento": ahora, "evento": "CAMBIO DE ATENCIÓN",
                 "estado_seguimiento": base.get("estado_seguimiento", "VIGENTE"),
                 "estado_atencion": estado, "nota_seguimiento": str(nota)[:1000]})
    eventos = list(eventos) + [base]
    activos[fingerprint] = {**activos[fingerprint], "estado_atencion": estado}
    return atenciones, eventos

def exportar_historial(eventos: list) -> bytes:
    df = pd.DataFrame(eventos or [])
    if df.empty:
        df = pd.DataFrame(columns=COLUMNAS_ALERTA + ["fingerprint", "fecha_evento", "evento", "estado_seguimiento", "estado_atencion", "nota_seguimiento"])
    return df.to_csv(index=False).encode("utf-8-sig")

def importar_historial(df: pd.DataFrame):
    if df is None or df.empty or not {"fingerprint", "fecha_evento", "evento"}.issubset(df.columns):
        raise ValueError("El archivo no contiene las columnas de historial requeridas.")
    eventos = df.where(pd.notna(df), None).to_dict("records")
    orden = df.copy()
    orden["fecha_evento"] = pd.to_datetime(orden["fecha_evento"], errors="coerce")
    orden = orden.sort_values("fecha_evento")
    activos, atenciones = {}, {}
    for _, r in orden.iterrows():
        fp = str(r.get("fingerprint", ""))
        if not fp:
            continue
        evento = str(r.get("evento", ""))
        estado_at = str(r.get("estado_atencion", "Pendiente"))
        atenciones[fp] = estado_at
        row = {k: (None if pd.isna(v) else v) for k, v in r.to_dict().items()}
        if evento == "NO DETECTADA":
            activos.pop(fp, None)
        elif evento in {"NUEVA", "VIGENTE", "ESCALÓ", "DESESCALÓ", "CAMBIO DE ATENCIÓN"}:
            activos[fp] = row
    return activos, eventos, atenciones
