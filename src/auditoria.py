"""Bitácora de auditoría estructurada: una línea JSON por evento, solo de añadir.

Cada línea lleva el hash de la anterior (cadena de hashes): si alguien borra o edita una línea,
verificar_cadena() lo detecta. Campos: fecha, sesion, evento, herramienta, destino, veredicto, motivo, detalle.
"""
import hashlib
import json
import uuid
from datetime import datetime
from pathlib import Path

_ESTADO = {"ruta": None, "sesion": None, "hash_anterior": "0" * 64}


def iniciar(ruta):
    ruta = Path(ruta)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    _ESTADO["ruta"] = ruta
    _ESTADO["sesion"] = uuid.uuid4().hex[:8]
    if ruta.exists():                                    # continúa la cadena de una sesión anterior
        ultima = None
        with open(ruta, encoding="utf-8") as f:
            for linea in f:
                if linea.strip():
                    ultima = linea
        if ultima:
            _ESTADO["hash_anterior"] = json.loads(ultima).get("hash", "0" * 64)
    return _ESTADO["sesion"]


def registrar(evento, herramienta="", destino="local", veredicto="", motivo="", detalle=None):
    if _ESTADO["ruta"] is None:
        return None
    fila = {"fecha": datetime.now().isoformat(timespec="seconds"), "sesion": _ESTADO["sesion"],
            "evento": evento, "herramienta": herramienta, "destino": destino,
            "veredicto": veredicto, "motivo": motivo, "detalle": detalle or {},
            "hash_anterior": _ESTADO["hash_anterior"]}
    cuerpo = json.dumps(fila, ensure_ascii=False, sort_keys=True, default=str)
    fila["hash"] = hashlib.sha256(cuerpo.encode("utf-8")).hexdigest()
    with open(_ESTADO["ruta"], "a", encoding="utf-8") as f:
        f.write(json.dumps(fila, ensure_ascii=False, default=str) + "\n")
    _ESTADO["hash_anterior"] = fila["hash"]
    return fila


def verificar_cadena(ruta):
    """Devuelve (ok, lineas_revisadas, primera_linea_alterada)."""
    anterior, n = "0" * 64, 0
    with open(ruta, encoding="utf-8") as f:
        for n, linea in enumerate((l for l in f if l.strip()), 1):
            fila = json.loads(linea)
            guardado = fila.pop("hash")
            cuerpo = json.dumps(fila, ensure_ascii=False, sort_keys=True, default=str)
            if fila["hash_anterior"] != anterior or hashlib.sha256(cuerpo.encode("utf-8")).hexdigest() != guardado:
                return False, n, n
            anterior = guardado
    return True, n, None
