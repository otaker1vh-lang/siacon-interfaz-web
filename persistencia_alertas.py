"""Persistencia compacta del Centro de Alertas SIACON en Supabase PostgreSQL.

Solo almacena atributos operativos resumidos de las alertas. No copia datos
oficiales SIACON/SNIIM/fitosanitarios ni modifica sus tablas.
"""
from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone
from typing import Any

import streamlit as st
from sqlalchemy import text

TABLA_EVENTOS = "public.siacon_alertas_eventos"
TABLA_ESTADO = "public.siacon_alertas_estado"
LIMITE_HISTORIAL = 1500
MAX_NOTA = 500
ESTADOS_ATENCION = {"Pendiente", "En revisión", "Atendida", "Descartada"}

# Lista blanca deliberada: evita guardar DataFrames, trazas, objetos auxiliares
# o payloads extensos de las fuentes originales.
CAMPOS_ALERTA = (
    "Nivel", "Tipo", "Cultivo", "Estado", "Municipio", "Fecha", "Fuente",
    "Indicador", "Valor", "Unidad", "Confianza", "Acción sugerida",
    "estado_seguimiento",
)


def _conexion():
    return st.connection("supabase", type="sql", ttl=300)


def _json_obj(value: Any) -> dict:
    if isinstance(value, dict):
        return value
    if isinstance(value, str):
        try:
            obj = json.loads(value)
            return obj if isinstance(obj, dict) else {}
        except (TypeError, ValueError):
            return {}
    return {}


def _compactar(item: dict | None) -> dict:
    """Conserva únicamente campos útiles para reconstruir la ficha de alerta."""
    item = item or {}
    salida = {}
    for campo in CAMPOS_ALERTA:
        valor = item.get(campo)
        if valor is None:
            continue
        if hasattr(valor, "item"):
            try:
                valor = valor.item()
            except Exception:
                pass
        if isinstance(valor, (str, int, float, bool)):
            salida[campo] = valor[:300] if isinstance(valor, str) else valor
        else:
            salida[campo] = str(valor)[:300]
    return salida


def _estado_atencion(valor: Any) -> str:
    valor = str(valor or "Pendiente").strip()
    return valor if valor in ESTADOS_ATENCION else "Pendiente"


def _evento_uuid(item: dict, analisis_id: str | None = None) -> str:
    """UUID determinista: reintentar una escritura no duplica el mismo evento."""
    base = "|".join([
        str(analisis_id or ""), str(item.get("fingerprint") or ""),
        str(item.get("evento") or item.get("estado_seguimiento") or ""),
        str(item.get("fecha_evento") or ""),
        _estado_atencion(item.get("estado_atencion")),
        str(item.get("nota_seguimiento") or "")[:MAX_NOTA],
    ])
    return str(uuid.uuid5(uuid.NAMESPACE_URL, base))


def cargar_seguimiento(limite: int = LIMITE_HISTORIAL) -> tuple[dict, list, dict]:
    """Carga el estado vigente y los últimos eventos, sin leer payloads extensos."""
    conn = _conexion()
    limite = max(1, min(int(limite), LIMITE_HISTORIAL))
    with conn.session as session:
        estados = session.execute(text(f"""
            SELECT fingerprint, payload, estado_atencion, activa
            FROM {TABLA_ESTADO}
        """)).mappings().all()
        eventos_db = session.execute(text(f"""
            SELECT evento_id, analisis_id, fingerprint, evento, fecha_evento,
                   payload, estado_atencion, nota_seguimiento
            FROM {TABLA_EVENTOS}
            ORDER BY fecha_evento DESC, evento_id DESC
            LIMIT :limite
        """), {"limite": limite}).mappings().all()

    activos: dict[str, dict] = {}
    atenciones: dict[str, str] = {}
    for row in estados:
        fp = str(row["fingerprint"])
        payload = _compactar(_json_obj(row["payload"]))
        payload["fingerprint"] = fp
        estado = _estado_atencion(row["estado_atencion"])
        payload["estado_atencion"] = estado
        atenciones[fp] = estado
        if bool(row["activa"]):
            activos[fp] = payload

    eventos = []
    for row in reversed(eventos_db):
        payload = _compactar(_json_obj(row["payload"]))
        payload.update({
            "fingerprint": str(row["fingerprint"]),
            "evento": str(row["evento"]),
            "fecha_evento": row["fecha_evento"].isoformat() if row["fecha_evento"] else None,
            "estado_atencion": _estado_atencion(row["estado_atencion"]),
            "nota_seguimiento": str(row["nota_seguimiento"] or "")[:MAX_NOTA],
        })
        eventos.append(payload)
    return activos, eventos, atenciones


def _insertar_eventos(session, eventos: list[dict], analisis_id: str | None = None) -> int:
    insert = text(f"""
        INSERT INTO {TABLA_EVENTOS}
            (evento_id, analisis_id, fingerprint, evento, fecha_evento,
             payload, estado_atencion, nota_seguimiento)
        VALUES
            (:evento_id, :analisis_id, :fingerprint, :evento,
             COALESCE(NULLIF(:fecha_evento, '')::timestamptz, NOW()),
             CAST(:payload AS jsonb), :estado_atencion, :nota_seguimiento)
        ON CONFLICT (evento_id) DO NOTHING
    """)
    insertados = 0
    for item in eventos:
        fp = str(item.get("fingerprint") or "").strip()
        evento = str(item.get("evento") or item.get("estado_seguimiento") or "").strip()
        if not fp or not evento:
            continue
        compacto = _compactar(item)
        fecha = str(item.get("fecha_evento") or "")
        params = {
            "evento_id": _evento_uuid(item, analisis_id),
            "analisis_id": analisis_id,
            "fingerprint": fp,
            "evento": evento[:80],
            "fecha_evento": fecha,
            "payload": json.dumps(compacto, ensure_ascii=False, separators=(",", ":")),
            "estado_atencion": _estado_atencion(item.get("estado_atencion")),
            "nota_seguimiento": str(item.get("nota_seguimiento") or "")[:MAX_NOTA],
        }
        result = session.execute(insert, params)
        insertados += max(0, int(result.rowcount or 0))
    return insertados


def guardar_corte(activos: dict, eventos_nuevos: list[dict], analisis_id: str) -> int:
    """Actualiza el estado vigente y agrega solo los eventos nuevos del corte."""
    conn = _conexion()
    upsert = text(f"""
        INSERT INTO {TABLA_ESTADO}
            (fingerprint, payload, nivel, estado_atencion, fecha_ultima_deteccion,
             actualizado_en, activa)
        VALUES
            (:fingerprint, CAST(:payload AS jsonb), :nivel, :estado_atencion,
             NOW(), NOW(), TRUE)
        ON CONFLICT (fingerprint) DO UPDATE SET
            payload = EXCLUDED.payload,
            nivel = EXCLUDED.nivel,
            estado_atencion = EXCLUDED.estado_atencion,
            fecha_ultima_deteccion = NOW(),
            actualizado_en = NOW(),
            activa = TRUE
    """)
    with conn.session as session:
        session.execute(text(f"UPDATE {TABLA_ESTADO} SET activa = FALSE WHERE activa = TRUE"))
        for fp, item in activos.items():
            compacto = _compactar(item)
            session.execute(upsert, {
                "fingerprint": str(fp),
                "payload": json.dumps(compacto, ensure_ascii=False, separators=(",", ":")),
                "nivel": str(compacto.get("Nivel") or "")[:40],
                "estado_atencion": _estado_atencion(item.get("estado_atencion")),
            })
        count = _insertar_eventos(session, eventos_nuevos, analisis_id)
        session.commit()
    return count


def guardar_cambio_atencion(fingerprint: str, activo: dict, evento: dict) -> int:
    """Actualiza la atención y agrega una sola entrada compacta a la bitácora."""
    conn = _conexion()
    compacto = _compactar(activo)
    estado = _estado_atencion(evento.get("estado_atencion") or activo.get("estado_atencion"))
    with conn.session as session:
        session.execute(text(f"""
            INSERT INTO {TABLA_ESTADO}
                (fingerprint, payload, nivel, estado_atencion, fecha_ultima_deteccion,
                 actualizado_en, activa)
            VALUES
                (:fingerprint, CAST(:payload AS jsonb), :nivel, :estado_atencion,
                 NOW(), NOW(), TRUE)
            ON CONFLICT (fingerprint) DO UPDATE SET
                payload = EXCLUDED.payload,
                estado_atencion = EXCLUDED.estado_atencion,
                actualizado_en = NOW()
        """), {
            "fingerprint": fingerprint,
            "payload": json.dumps(compacto, ensure_ascii=False, separators=(",", ":")),
            "nivel": str(compacto.get("Nivel") or "")[:40],
            "estado_atencion": estado,
        })
        evento_compacto = dict(evento)
        evento_compacto["fingerprint"] = fingerprint
        evento_compacto["estado_atencion"] = estado
        count = _insertar_eventos(session, [evento_compacto])
        session.commit()
    return count
