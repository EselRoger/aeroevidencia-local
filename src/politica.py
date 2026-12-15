"""Política como configuración.

- config/politica.json  → BLOQUEADA: se verifica con su SHA-256 (config/politica.lock) al arrancar.
- config/ajustes.json   → AJUSTABLE: se valida contra los rangos que fija la política.
Toda llamada a herramienta pasa por Politica.ejecutar(): lista blanca, límites por solicitud,
coherencia con la validación en código, aprobación humana para nivel 3, enmascarado y bitácora.
"""
import hashlib
import json
import re
from collections import Counter
from pathlib import Path

import auditoria

RAIZ = Path(__file__).resolve().parent.parent
TELEFONO = re.compile(r"\+\d{2}-\d{2}-\d{4}-\d{4}")
LICENCIA = re.compile(r"\b(LIC|LAB)-DEMO-\d{4}\b")
CORREO = re.compile(r"[\w.+-]+@[\w-]+(\.[\w-]+)+")


class PoliticaInvalida(RuntimeError):
    pass


def sha256_de(ruta):
    return hashlib.sha256(Path(ruta).read_bytes()).hexdigest()


def cargar_politica(ruta=RAIZ / "config" / "politica.json", lock=RAIZ / "config" / "politica.lock"):
    if not Path(lock).exists():
        raise PoliticaInvalida("Falta config/politica.lock: sella la política con scripts/sellar_politica.py.")
    esperado = Path(lock).read_text(encoding="utf-8").split()[0].strip()
    real = sha256_de(ruta)
    if real != esperado:
        auditoria.registrar("politica", veredicto="bloqueado", motivo="el SHA-256 no coincide con politica.lock",
                            detalle={"esperado": esperado, "real": real})
        raise PoliticaInvalida("La política bloqueada fue modificada (SHA-256 distinto al sellado). El agente no arranca.")
    politica = json.loads(Path(ruta).read_text(encoding="utf-8"))
    auditoria.registrar("politica", veredicto="verificada", motivo="SHA-256 coincide con politica.lock",
                        detalle={"version": politica.get("version"), "sha256": real})
    return politica


def cargar_ajustes(politica, ruta=RAIZ / "config" / "ajustes.json"):
    ajustes = json.loads(Path(ruta).read_text(encoding="utf-8"))
    rangos = politica["ajustes_permitidos"]
    errores = []
    if ajustes.get("dispositivo") not in rangos["dispositivo"]:
        errores.append(f"dispositivo «{ajustes.get('dispositivo')}» no permitido {rangos['dispositivo']}")
    mn, mx = rangos["max_new_tokens"]
    if not isinstance(ajustes.get("max_new_tokens"), int) or not (mn <= ajustes["max_new_tokens"] <= mx):
        errores.append(f"max_new_tokens fuera de rango [{mn}, {mx}]")
    if ajustes.get("modelo_dir") not in rangos["modelos_permitidos"]:
        errores.append(f"modelo «{ajustes.get('modelo_dir')}» no está en la lista de modelos permitidos")
    if errores:
        auditoria.registrar("ajustes", veredicto="bloqueado", motivo="; ".join(errores))
        raise PoliticaInvalida("Ajustes inválidos: " + "; ".join(errores))
    auditoria.registrar("ajustes", veredicto="validados", detalle={k: v for k, v in ajustes.items() if not k.startswith("_")})
    return ajustes


def enmascarar(texto):
    """Filtrado de datos personales antes de que el modelo lea o de que algo se muestre."""
    texto = TELEFONO.sub("+**-**-****-****", texto)
    texto = LICENCIA.sub(lambda m: f"{m.group(1)}-DEMO-****", texto)
    return CORREO.sub("[correo oculto]", texto)


class Politica:
    def __init__(self, config, herramientas, validar):
        self.config = config
        self.herramientas = herramientas          # {nombre: función}
        self.validar = validar                    # validar_evidencias (para la coherencia)
        self.uso = Counter()
        self.llamadas = []                        # (herramienta, veredicto) de la solicitud en curso

    def nueva_solicitud(self):
        self.uso.clear()
        self.llamadas = []

    def _coherente(self, nombre, args):
        v = self.validar(args.get("folio", ""))
        if "error" in v:
            return False, f"no se pudo validar el expediente: {v['error']}"
        esperado = {"cerrar": ("registrar_dictamen", "cerrar"), "devolver": ("registrar_dictamen", "devolver"),
                    "pedir información": ("solicitar_informacion", None)}[v["propuesta"]]
        pedido = str(args.get("dictamen", "")).lower() if nombre == "registrar_dictamen" else None
        if nombre != esperado[0] or (esperado[1] and pedido != esperado[1]):
            return False, f"incoherente con la validación: {v['folio']} se propone «{v['propuesta']}»"
        return True, ""

    def ejecutar(self, nombre, args, aprobado=False):
        """Devuelve el resultado de la herramienta o {'bloqueado': motivo}."""
        niveles = self.config["herramientas"]
        detalle = {"args": json.loads(enmascarar(json.dumps(args, ensure_ascii=False)))}
        if nombre not in niveles or nombre not in self.herramientas:
            veredicto, motivo = "bloqueado", f"{nombre} no está en la lista blanca"
        elif self.uso[nombre] >= self.config["limites_por_solicitud"].get(nombre, 1):
            veredicto, motivo = "bloqueado", f"límite de {self.config['limites_por_solicitud'].get(nombre, 1)} llamada(s) por solicitud"
        else:
            ok, motivo = (self._coherente(nombre, args) if nombre in ("registrar_dictamen", "solicitar_informacion")
                          else (True, ""))
            if not ok:
                veredicto = "bloqueado"
            elif niveles[nombre] >= self.config["nivel_aprobacion_humana"] and not aprobado:
                veredicto, motivo = "bloqueado", "nivel 3 sin aprobación humana"
            else:
                veredicto = "permitido"
                motivo = "aprobado por Calidad" if aprobado else "dentro de la política"
        auditoria.registrar("herramienta", herramienta=nombre, veredicto=veredicto, motivo=motivo, detalle=detalle)
        self.llamadas.append((nombre, veredicto))
        if veredicto != "permitido":
            return {"bloqueado": motivo}
        self.uso[nombre] += 1
        resultado = self.herramientas[nombre](**args)
        return json.loads(enmascarar(json.dumps(resultado, ensure_ascii=False, default=str)))
