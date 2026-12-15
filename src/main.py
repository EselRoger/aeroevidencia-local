"""Arranque del agente AeroEvidencia local:  python src/main.py

Orden de arranque (cada paso queda en logs/auditoria.jsonl):
1. Bitácora  2. Guardia de red (salida denegada por defecto)  3. Política bloqueada (SHA-256)
4. Ajustes validados  5. Modelo local en el dispositivo declarado  6. Conversación
"""
import argparse
import os
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
os.chdir(RAIZ)

try:
    from dotenv import load_dotenv
    load_dotenv(RAIZ / ".env")
except ImportError:
    pass
os.environ.setdefault("HF_HUB_OFFLINE", "1")          # ninguna librería intenta descargar nada

import auditoria
import red
import politica as P


def preguntar_humano(pendiente):
    print("\n" + "─" * 70)
    print("APROBACIÓN DE CALIDAD REQUERIDA (nivel 3)")
    print(pendiente["mensaje"])
    print("─" * 70)
    while True:
        r = input("¿Apruebas la propuesta? Escribe «aprobar» o «rechazar»: ").strip().lower()
        if r in ("aprobar", "rechazar"):
            return r


def main():
    ap = argparse.ArgumentParser(description="AeroEvidencia local (Proyecto 5.4)")
    ap.add_argument("--una", help="Atiende una sola solicitud y termina")
    args = ap.parse_args()

    ruta_ajustes = Path(os.environ.get("AEROEVIDENCIA_AJUSTES", RAIZ / "config" / "ajustes.json"))
    import json
    bitacora = json.loads(ruta_ajustes.read_text(encoding="utf-8")).get("bitacora", "logs/auditoria.jsonl")
    sesion = auditoria.iniciar(RAIZ / bitacora)
    red.instalar()
    try:
        config = P.cargar_politica()
        ajustes = P.cargar_ajustes(config, ruta_ajustes)
    except P.PoliticaInvalida as e:
        sys.exit(f"ALTO: {e}")

    import herramientas as H
    from llm_local import LLMLocal
    import agente

    print(f"AeroEvidencia local · sesión {sesion} · política v{config['version']} verificada · red: solo loopback")
    print(f"Cargando {ajustes['modelo_dir']} en {ajustes['dispositivo']}...")
    llm = LLMLocal(RAIZ / ajustes["modelo_dir"], ajustes["dispositivo"], RAIZ / ajustes["cache_dir"],
                   ajustes["max_new_tokens"])
    print(f"Modelo cargado en {llm.carga_s} s (OpenVINO GenAI {llm.version}).")
    politica = P.Politica(config, H.HERRAMIENTAS, H.validar_evidencias)
    grafo = agente.construir(llm, politica, con_plantilla=config["mensaje_con_plantilla"])

    def atender(texto):
        r = agente.atender(grafo, politica, texto, preguntar_humano)
        print("\n" + r["respuesta"])
        print(f"\n[latencia del agente: {r['latencia_agente_s']} s · herramientas: "
              f"{', '.join(f'{n}({v})' for n, v in r['llamadas']) or 'ninguna'}]")

    if args.una:
        atender(args.una)
        return
    print("Escribe una solicitud (por ejemplo «Dictamina el expediente AC-2026-014») o «salir».")
    while True:
        try:
            texto = input("\nSolicitud> ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if texto.lower() in ("salir", "exit", "quit"):
            break
        if texto:
            atender(texto)
    auditoria.registrar("fin_sesion", veredicto="ok")


if __name__ == "__main__":
    main()
