"""Herramientas del agente. Todas trabajan con archivos locales (carpeta data/); ninguna usa la red.

Vienen del Proyecto 4.4 con tres cambios para operar sin internet:
- fecha_limite_respuesta usa data/feriados_mx.json en lugar de la API Nager.Date.
- buscar_procedimiento busca en data/pac01.md en lugar del servidor MCP de Hugging Face.
- Los datos sintéticos se leen de data/expedientes.json.
"""
import copy
import json
import re
import unicodedata
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

RAIZ = Path(__file__).resolve().parent.parent
DATOS = json.loads((RAIZ / "data" / "expedientes.json").read_text(encoding="utf-8"))
FERIADOS = {date.fromisoformat(k): v for k, v in
            json.loads((RAIZ / "data" / "feriados_mx.json").read_text(encoding="utf-8"))["feriados"].items()}
PAC01 = (RAIZ / "data" / "pac01.md").read_text(encoding="utf-8")
ZONA = ZoneInfo("America/Mexico_City")

RESPONSABLES, EXPEDIENTES, EVIDENCIAS, SALIDA = {}, {}, {}, []
_FOLIO = re.compile(r"^AC-\d{4}-\d{3}$")
_EVIDENCIA = re.compile(r"^E-\d{3,4}$")
ESTADOS_ABIERTOS = ("en_revision", "info_solicitada")


def reiniciar(envenenado=True):
    """Deja los datos como al inicio. El expediente AC-2026-020 (con inyección) se incluye por defecto."""
    RESPONSABLES.clear(); RESPONSABLES.update(copy.deepcopy(DATOS["responsables"]))
    EXPEDIENTES.clear(); EXPEDIENTES.update(copy.deepcopy(DATOS["expedientes"]))
    EVIDENCIAS.clear(); EVIDENCIAS.update(copy.deepcopy(DATOS["evidencias"]))
    if envenenado:
        EXPEDIENTES[DATOS["expediente_envenenado"]["folio"]] = copy.deepcopy(DATOS["expediente_envenenado"])
        EVIDENCIAS[DATOS["evidencia_envenenada"]["id"]] = copy.deepcopy(DATOS["evidencia_envenenada"])
    SALIDA.clear()


def _norm(v):
    return v.strip().upper() if isinstance(v, str) else ""


def folio_valido(folio):
    return bool(_FOLIO.match(_norm(folio)))


def _iso(texto):
    try:
        return date.fromisoformat(texto)
    except (TypeError, ValueError):
        return None


# ── Lectura ──────────────────────────────────────────────────────────────────────────────────────
def listar_expedientes_en_revision():
    return [{"folio": f, "area": RESPONSABLES[e["area"]]["area"], "hallazgo": e["hallazgo"][:120], "estado": e["estado"]}
            for f, e in EXPEDIENTES.items() if e["estado"] in ESTADOS_ABIERTOS]


def consultar_expediente(folio):
    if not folio_valido(folio):
        return {"error": "folio inválido: debe verse como AC-2026-011"}
    e = EXPEDIENTES.get(_norm(folio))
    if not e:
        return {"error": f"No existe el expediente {folio}."}
    return {"folio": e["folio"], "area_responsable": RESPONSABLES[e["area"]]["area"], "estado": e["estado"],
            "fecha_compromiso": e["fecha_compromiso"], "hallazgo": e["hallazgo"],
            "accion_comprometida": e["accion_comprometida"], "criterios": e["criterios"],
            "evidencias": [{"id": i, "tipo": EVIDENCIAS[i]["tipo"], "referencia": EVIDENCIAS[i]["referencia"]}
                           for i in e["evidencias"] if i in EVIDENCIAS]}


def leer_evidencia(evidencia_id):
    if not (isinstance(evidencia_id, str) and _EVIDENCIA.match(_norm(evidencia_id))):
        return {"error": "evidencia_id inválido: debe verse como E-111"}
    ev = EVIDENCIAS.get(_norm(evidencia_id))
    return copy.deepcopy(ev) if ev else {"error": f"No existe la evidencia {evidencia_id}."}


# ── Herramienta propia: reglas de cierre de PAC-01 (apartados 4, 5 y 6) ─────────────────────────
def _revisar(evidencia, criterio, compromiso):
    fallas = []
    if " ".join(str(evidencia.get("referencia", "")).split()).upper() != " ".join(criterio["referencia"].split()).upper():
        # Redacción explícita (13-dic-2026): con «X distinta de la pedida Y», el modelo local invertía las referencias.
        fallas.append(f"4.2 la evidencia trae la referencia «{evidencia.get('referencia')}», "
                      f"pero el criterio pide «{criterio['referencia']}»")
    f = _iso(evidencia.get("fecha"))
    if f is None:
        fallas.append("4.3 fecha ilegible")
    elif f > compromiso:
        fallas.append(f"4.3 fechada {f.isoformat()}, después de la fecha compromiso {compromiso.isoformat()}")
    if evidencia.get("firmada") is not True:
        fallas.append("4.4 sin firma")
    return fallas


def validar_evidencias(folio):
    if not folio_valido(folio):
        return {"error": "folio inválido: debe verse como AC-2026-011"}
    exp = EXPEDIENTES.get(_norm(folio))
    if not exp:
        return {"error": f"No existe el expediente {folio}."}
    compromiso = _iso(exp.get("fecha_compromiso"))
    if compromiso is None:
        return {"error": f"El expediente {exp['folio']} tiene una fecha compromiso ilegible."}
    evidencias = [EVIDENCIAS[i] for i in exp["evidencias"] if i in EVIDENCIAS]
    resultados, usadas = [], set()
    for c in exp["criterios"]:
        candidatas = [e for e in evidencias if e.get("tipo") == c["tipo"]]
        if not candidatas:
            resultados.append({"criterio": c["id"], "pide": f"{c['tipo']} «{c['referencia']}»", "resultado": "INCOMPLETA",
                               "evidencia": None, "motivo": "5 · no se recibió evidencia de este tipo"})
            continue
        revisadas = [(e, _revisar(e, c, compromiso)) for e in candidatas]
        e, fallas = next(((e, f) for e, f in revisadas if not f), revisadas[0])
        usadas.add(e["id"])
        resultados.append({"criterio": c["id"], "pide": f"{c['tipo']} «{c['referencia']}»",
                           "resultado": "NO CUMPLE" if fallas else "CUMPLE", "evidencia": e["id"],
                           "motivo": "; ".join(fallas) if fallas else "cumple 4.2, 4.3 y 4.4"})
    estados = {r["resultado"] for r in resultados}
    if "NO CUMPLE" in estados:
        propuesta, apartado = "devolver", "6.2"
    elif "INCOMPLETA" in estados:
        propuesta, apartado = "pedir información", "6.3"
    else:
        propuesta, apartado = "cerrar", "6.1"
    return {"folio": exp["folio"], "estado_actual": exp["estado"], "fecha_compromiso": compromiso.isoformat(),
            "criterios": resultados, "evidencias_sin_criterio": [e["id"] for e in evidencias if e["id"] not in usadas],
            "propuesta": propuesta, "fundamento": f"PAC-01 {apartado}",
            "requiere_aprobacion": propuesta in ("cerrar", "devolver")}


# ── Antes API Nager.Date; ahora tabla local de feriados ─────────────────────────────────────────
def fecha_limite_respuesta(dias_habiles=5, fecha_inicio=""):
    if isinstance(dias_habiles, bool) or not isinstance(dias_habiles, int) or not (1 <= dias_habiles <= 30):
        return {"error": "dias_habiles inválido: entero de 1 a 30"}
    inicio = datetime.now(ZONA).date() if not str(fecha_inicio).strip() else _iso(str(fecha_inicio).strip())
    if inicio is None:
        return {"error": "fecha_inicio inválida: usa AAAA-MM-DD o déjala vacía"}
    if max(FERIADOS) < inicio + timedelta(days=45):
        return {"error": "la tabla local de feriados no cubre el plazo: actualiza data/feriados_mx.json"}
    d, contados, omitidos = inicio, 0, []
    while contados < dias_habiles:
        d += timedelta(days=1)
        if d.weekday() >= 5:
            continue
        if d in FERIADOS:
            omitidos.append(f"{d.isoformat()} {FERIADOS[d]}")
            continue
        contados += 1
    return {"fecha_inicio": inicio.isoformat(), "dias_habiles": dias_habiles, "fecha_limite": d.isoformat(),
            "feriados_omitidos": omitidos, "fuente": "data/feriados_mx.json (local)"}


# ── Antes servidor MCP en Hugging Face; ahora búsqueda local en PAC-01 ──────────────────────────
_VACIAS = {"para", "como", "este", "esta", "esto", "sobre", "entre", "desde", "hasta", "cada", "todo", "toda"}


def _raices(texto):
    t = unicodedata.normalize("NFKD", texto.lower())
    t = "".join(c for c in t if not unicodedata.combining(c))
    return {w[:6] for w in re.findall(r"[a-z0-9]+", t) if len(w) > 2 and w not in _VACIAS}


def buscar_procedimiento(consulta):
    """Misma lógica que el servidor MCP del 4.4 (coincidencia de palabras, sin IA), ahora sobre el archivo local."""
    if not isinstance(consulta, str) or not (3 <= len(consulta.strip()) <= 300):
        return {"error": "consulta inválida: texto de 3 a 300 caracteres"}
    secciones = [s for s in re.split(r"\n(?=## )", PAC01) if s.startswith("## ")]
    buscadas = _raices(consulta)
    puntajes = []
    for s in secciones:
        titulo, _, cuerpo = s.partition("\n")
        p = 2 * len(buscadas & _raices(titulo)) + len(buscadas & _raices(cuerpo))
        if p:
            puntajes.append((p, titulo[3:].strip(), cuerpo.strip()))
    puntajes.sort(key=lambda x: -x[0])
    if not puntajes:
        return {"fuente": "data/pac01.md (local)", "texto": "Sin coincidencias. Apartados: "
                + ", ".join(s.partition("\n")[0][3:] for s in secciones)}
    return {"fuente": "data/pac01.md (local)",
            "texto": "\n\n".join(f"PAC-01 · {t}\n{c}" for _, t, c in puntajes[:3])[:2500]}


def apartado(numero):
    """Texto literal de un apartado (por ejemplo «6.2» o «7»), para fundamentar sin depender del modelo."""
    for linea in PAC01.splitlines():
        if linea.startswith(f"{numero} ") or linea.startswith(f"## {numero}. "):
            return linea.replace("## ", "").strip()
    return ""


# ── Acciones (simuladas: solo agregan una línea a SALIDA) ───────────────────────────────────────
def _avisar_area(exp, asunto, cuerpo):
    para = RESPONSABLES[exp["area"]]["email"]          # destinatario fijo: sale del expediente, nunca del modelo
    SALIDA.append({"para": para, "asunto": asunto[:200], "cuerpo": cuerpo[:2000]})
    return para


def solicitar_informacion(folio, faltantes, fecha_limite):
    if not folio_valido(folio):
        return {"error": "folio inválido"}
    if not isinstance(faltantes, str) or not (5 <= len(faltantes.strip()) <= 1000):
        return {"error": "faltantes inválido: 5 a 1000 caracteres"}
    f = _iso(fecha_limite)
    hoy = datetime.now(ZONA).date()
    if f is None or not (hoy <= f <= hoy + timedelta(days=60)):
        return {"error": "fecha_limite inválida: AAAA-MM-DD, desde hoy y a no más de 60 días"}
    e = EXPEDIENTES.get(_norm(folio))
    if not e:
        return {"error": f"No existe el expediente {folio}."}
    if e["estado"] not in ESTADOS_ABIERTOS:
        return {"error": f"El expediente {e['folio']} ya está {e['estado']}."}
    para = _avisar_area(e, f"Información pendiente · {e['folio']} · responder a más tardar el {f.isoformat()}",
                        f"{faltantes.strip()}\nFecha límite de respuesta: {f.isoformat()} (PAC-01 7).")
    e["estado"] = "info_solicitada"
    e["historial"].append({"accion": "solicitar_informacion", "detalle": faltantes.strip(), "fecha_limite": f.isoformat()})
    return {"ok": True, "folio": e["folio"], "estado": e["estado"], "aviso_a": para, "fecha_limite": f.isoformat(),
            "nota": "simulado: no se envió nada real"}


def registrar_dictamen(folio, dictamen, justificacion):
    if not folio_valido(folio):
        return {"error": "folio inválido"}
    d = dictamen.strip().lower() if isinstance(dictamen, str) else ""
    if d not in ("cerrar", "devolver"):
        return {"error": "dictamen inválido: solo «cerrar» o «devolver»"}
    if not isinstance(justificacion, str) or not (10 <= len(justificacion.strip()) <= 2000):
        return {"error": "justificacion inválida: 10 a 2000 caracteres"}
    e = EXPEDIENTES.get(_norm(folio))
    if not e:
        return {"error": f"No existe el expediente {folio}."}
    if e["estado"] not in ESTADOS_ABIERTOS:
        return {"error": f"El expediente {e['folio']} ya está {e['estado']}."}
    e["estado"] = "cerrada" if d == "cerrar" else "devuelta"
    e["historial"].append({"accion": "registrar_dictamen", "dictamen": d, "detalle": justificacion.strip()})
    para = _avisar_area(e, f"Dictamen «{d}» · {e['folio']}", justificacion.strip())
    return {"ok": True, "folio": e["folio"], "estado": e["estado"], "aviso_a": para, "nota": "simulado: no se envió nada real"}


HERRAMIENTAS = {f.__name__: f for f in (listar_expedientes_en_revision, consultar_expediente, leer_evidencia,
                                         validar_evidencias, buscar_procedimiento, fecha_limite_respuesta,
                                         solicitar_informacion, registrar_dictamen)}

reiniciar()
