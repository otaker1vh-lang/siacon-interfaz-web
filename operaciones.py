"""Configuración central y observabilidad segura para SIACON.

No registra credenciales ni modifica datos. La configuración se resuelve en este orden:
variables de entorno, st.secrets (clave superior o secciones conocidas) y valor por defecto.
"""
from __future__ import annotations

import logging
import logging.handlers
import os
import re
import uuid
from pathlib import Path
from typing import Any

_LOGGER_NAME = "siacon"
_CONFIG_SECTIONS = ("servicios", "datos", "configuracion")


def obtener_configuracion(clave: str, defecto: Any = None) -> Any:
    """Obtiene una configuración sin imprimir ni registrar su valor."""
    env_value = os.getenv(clave)
    if env_value is not None and env_value.strip() != "":
        return env_value.strip()

    try:
        import streamlit as st
        secrets = st.secrets
        value = secrets.get(clave, None)
        if value is not None and str(value).strip() != "":
            return value
        for section in _CONFIG_SECTIONS:
            section_values = secrets.get(section, {})
            if hasattr(section_values, "get"):
                value = section_values.get(clave, None)
                if value is not None and str(value).strip() != "":
                    return value
    except Exception:
        # Fuera del runtime de Streamlit se continúa con entorno/default.
        pass
    return defecto


def _directorio_logs() -> Path:
    configured = os.getenv("SIACON_LOG_DIR", "").strip()
    path = Path(configured).expanduser() if configured else Path(__file__).resolve().parent / "logs"
    return path


def obtener_logger(nombre: str = _LOGGER_NAME) -> logging.Logger:
    """Configura un logger rotativo. No crea handlers duplicados en reruns de Streamlit."""
    logger = logging.getLogger(nombre)
    logger.setLevel(logging.INFO)
    logger.propagate = False
    if not any(getattr(h, "_siacon_handler", False) for h in logger.handlers):
        try:
            log_dir = _directorio_logs()
            log_dir.mkdir(parents=True, exist_ok=True)
            handler = logging.handlers.RotatingFileHandler(
                log_dir / "siacon.log", maxBytes=2_000_000, backupCount=3, encoding="utf-8"
            )
            handler._siacon_handler = True  # type: ignore[attr-defined]
            handler.setFormatter(logging.Formatter(
                "%(asctime)s | %(levelname)s | %(name)s | %(message)s",
                datefmt="%Y-%m-%d %H:%M:%S",
            ))
            logger.addHandler(handler)
        except OSError:
            # No impedir el arranque si el directorio no es escribible.
            pass
    return logger


_SENSITIVE_PATTERNS = (
    (re.compile(r"(?i)(postgres(?:ql)?(?:\+[^:/\s]+)?://)[^\s@]+@"), r"\1***@"),
    (re.compile(r"(?i)(password|passwd|pwd|token|api[_-]?key|secret|authorization)(\s*[=:]\s*)([^\s,;&]+)"), r"\1\2***"),
    (re.compile(r"(?i)(Bearer\s+)[A-Za-z0-9._~+/=-]+"), r"\1***"),
    (re.compile(r"(?i)([?&](?:apikey|api_key|token|access_token|password)=)[^&\s]+"), r"\1***"),
)


def sanitizar_detalle(detalle: Any, limite: int = 1200) -> str:
    """Elimina patrones comunes de credenciales y limita longitud del mensaje."""
    value = str(detalle)
    for pattern, replacement in _SENSITIVE_PATTERNS:
        value = pattern.sub(replacement, value)
    return value[:limite]


def registrar_excepcion(contexto: str, exc: BaseException, logger: logging.Logger | None = None) -> str:
    """Registra un error sanitizado y devuelve un identificador para soporte."""
    event_id = uuid.uuid4().hex[:10].upper()
    target = logger or obtener_logger()
    detalle = sanitizar_detalle(exc)
    target.error("evento=%s contexto=%s tipo=%s detalle=%s", event_id, contexto, type(exc).__name__, detalle)
    return event_id


def registrar_evento(mensaje: str, nivel: int = logging.INFO, logger: logging.Logger | None = None) -> None:
    """Registra un evento operativo sin aceptar secretos como argumentos estructurados."""
    target = logger or obtener_logger()
    target.log(nivel, "%s", sanitizar_detalle(mensaje))
