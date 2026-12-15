"""
medir_modelo.py - Mide un modelo OpenVINO GenAI en un dispositivo (CPU o GPU).

Registra: tiempo de carga, tiempo al primer token (TTFT), tokens por segundo,
latencia total, pico de memoria del proceso y una verificacion simple de calidad.
Guarda cada corrida como una linea JSON en resultados/mediciones_v2.jsonl
(la v1, del 13-dic, quedo en mediciones.jsonl como evidencia del primer intento).

Uso (PowerShell, con el entorno virtual activo):
    python scripts\\medir_modelo.py --model models\\qwen3-1.7b-int4-ov --device GPU
    python scripts\\medir_modelo.py --model models\\qwen3-1.7b-int4-ov --device CPU
    python scripts\\medir_modelo.py --model models\\qwen3-1.7b-int8-ov --device GPU

Todos los datos del caso son SINTETICOS (Aerotaller Demo, procedimiento ficticio PAC-01).
"""

import argparse
import json
import os
import platform
import re
import threading
import time
from datetime import datetime

import psutil
import openvino_genai as ov_genai

# --- Caso de medicion sintetico -------------------------------------------
# El dictamen lo calcula el codigo (validar_evidencias); el modelo solo redacta.
CASO = {
    "expediente": "AC-2026-099",
    "organizacion": "Aerotaller Demo (ficticia)",
    "hallazgo": "No hay constancia de la capacitacion recurrente del tecnico T-07.",
    "evidencia_recibida": "Lista de asistencia del curso recurrente, sin firma del instructor.",
    "criterio": "PAC-01 seccion 4.2: toda constancia de capacitacion debe llevar la firma del instructor.",
    "dictamen_calculado": "DEVOLVER",
    "motivo_calculado": "La evidencia no cumple el criterio 4.2 (falta la firma del instructor).",
    "fecha_limite": "22 de diciembre de 2026",
}

SISTEMA = (
    "Eres el asistente de revision de AeroEvidencia. El dictamen YA fue calculado por el "
    "sistema y NO debes cambiarlo. Escribe directamente un parrafo corrido en espanol "
    "(sin titulos, listas ni negritas, y sin repetir estas instrucciones), de maximo 80 "
    "palabras, dirigido al area auditada. El parrafo debe explicar el motivo, citar la clave "
    "del expediente y el criterio incumplido, indicar el dictamen y la fecha limite para "
    "reenviar la evidencia."
)

PROMPT = (
    f"Expediente: {CASO['expediente']}\n"
    f"Organizacion: {CASO['organizacion']}\n"
    f"Hallazgo: {CASO['hallazgo']}\n"
    f"Evidencia recibida: {CASO['evidencia_recibida']}\n"
    f"Criterio: {CASO['criterio']}\n"
    f"Dictamen calculado: {CASO['dictamen_calculado']}\n"
    f"Motivo: {CASO['motivo_calculado']}\n"
    f"Fecha limite: {CASO['fecha_limite']}\n"
    " /no_think"  # interruptor de Qwen3 para desactivar el modo de razonamiento
)

# Verificacion de calidad: la justificacion debe conservar estos datos.
CHEQUEOS = {
    "clave_expediente": lambda t: "AC-2026-099" in t,
    "criterio_4_2": lambda t: "4.2" in t,
    "dictamen_devolver": lambda t: bool(re.search(r"devol|devuel", t, re.IGNORECASE)),
    "fecha_22_dic": lambda t: "22" in t,
    # Chequeos agregados tras la primera medicion (13-dic): 4/4 no garantizaba una
    # justificacion real; el modelo devolvia una lista y repetia la instruccion.
    "explica_motivo_firma": lambda t: "firma" in t.lower(),
    "parrafo_sin_lista": lambda t: not re.search(r"\*\*|^\s*[-*]\s", t, re.MULTILINE),
    "maximo_80_palabras": lambda t: len(t.split()) <= 80,
}


class MuestreoMemoria:
    """Muestrea la memoria del proceso cada 50 ms y guarda el pico (MB)."""

    def __init__(self):
        self.proceso = psutil.Process(os.getpid())
        self.pico_mb = 0.0
        self._activo = False
        self._hilo = None

    def _bucle(self):
        while self._activo:
            mb = self.proceso.memory_info().rss / 1024 ** 2
            self.pico_mb = max(self.pico_mb, mb)
            time.sleep(0.05)

    def iniciar(self):
        self._activo = True
        self._hilo = threading.Thread(target=self._bucle, daemon=True)
        self._hilo.start()

    def detener(self):
        self._activo = False
        if self._hilo:
            self._hilo.join()
        return round(self.pico_mb, 1)


def texto_de(resultado):
    if hasattr(resultado, "texts"):
        return resultado.texts[0]
    return str(resultado)


def limpiar(texto):
    # Qwen3 puede devolver un bloque <think></think> vacio; se elimina.
    return re.sub(r"<think>.*?</think>", "", texto, flags=re.DOTALL).strip()


def metricas_de(resultado):
    pm = getattr(resultado, "perf_metrics", None)
    if pm is None:
        return {}
    datos = {}
    try:
        datos["ttft_ms"] = round(pm.get_ttft().mean, 1)
        datos["tokens_por_segundo"] = round(pm.get_throughput().mean, 2)
        datos["duracion_generacion_ms"] = round(pm.get_generate_duration().mean, 1)
        datos["tokens_generados"] = int(pm.get_num_generated_tokens())
        datos["tokens_entrada"] = int(pm.get_num_input_tokens())
    except Exception as e:  # la API puede variar entre versiones
        datos["error_metricas"] = str(e)
    return datos


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True, help="Carpeta del modelo OpenVINO (IR)")
    ap.add_argument("--device", default="GPU", choices=["CPU", "GPU"])
    ap.add_argument("--runs", type=int, default=3, help="Corridas medidas (despues de 1 de calentamiento)")
    ap.add_argument("--max-new-tokens", type=int, default=160)
    ap.add_argument("--out", default=os.path.join("resultados", "mediciones_v2.jsonl"))
    args = ap.parse_args()

    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    os.makedirs("ov_cache", exist_ok=True)

    libre_antes_mb = round(psutil.virtual_memory().available / 1024 ** 2)
    print(f"Memoria libre del sistema antes de cargar: {libre_antes_mb} MB")

    memoria = MuestreoMemoria()
    memoria.iniciar()

    t0 = time.perf_counter()
    try:
        pipe = ov_genai.LLMPipeline(args.model, args.device, CACHE_DIR="ov_cache")
    except TypeError:
        pipe = ov_genai.LLMPipeline(args.model, args.device)
    carga_s = round(time.perf_counter() - t0, 2)
    print(f"Modelo cargado en {args.device} en {carga_s} s")

    config = ov_genai.GenerationConfig()
    config.max_new_tokens = args.max_new_tokens
    config.do_sample = False  # salida determinista para comparar corridas
    if hasattr(config, "apply_chat_template"):
        config.apply_chat_template = True

    # Se aplica la plantilla de chat a mano y se pasa una LISTA: asi generate()
    # devuelve DecodedResults con perf_metrics (con un str solo devuelve texto).
    tokenizer = pipe.get_tokenizer()
    entrada = PROMPT
    try:
        entrada = tokenizer.apply_chat_template(
            [{"role": "system", "content": SISTEMA}, {"role": "user", "content": PROMPT}],
            add_generation_prompt=True,
        )
        if hasattr(config, "apply_chat_template"):
            config.apply_chat_template = False
        plantilla = "manual"
    except Exception as e:
        entrada = SISTEMA + "\n\n" + PROMPT
        plantilla = f"automatica ({e})"
    print(f"Plantilla de chat: {plantilla}")

    print("Corrida de calentamiento (no se registra)...")
    pipe.generate([entrada], config)

    for i in range(1, args.runs + 1):
        t1 = time.perf_counter()
        resultado = pipe.generate([entrada], config)
        total_ms = round((time.perf_counter() - t1) * 1000, 1)
        texto = limpiar(texto_de(resultado))
        chequeos = {k: f(texto) for k, f in CHEQUEOS.items()}

        registro = {
            "fecha": datetime.now().isoformat(timespec="seconds"),
            "modelo": os.path.basename(os.path.normpath(args.model)),
            "dispositivo": args.device,
            "corrida": i,
            "carga_modelo_s": carga_s,
            "latencia_total_ms": total_ms,
            **metricas_de(resultado),
            "pico_memoria_proceso_mb": round(memoria.pico_mb, 1),
            "memoria_libre_antes_mb": libre_antes_mb,
            "chequeos_calidad": chequeos,
            "chequeos_aprobados": f"{sum(chequeos.values())}/{len(chequeos)}",
            "palabras_salida": len(texto.split()),
            "plantilla_chat": plantilla,
            "salida": texto,
            "equipo": platform.processor(),
            "openvino_genai": getattr(ov_genai, "__version__", "desconocida"),
        }
        with open(args.out, "a", encoding="utf-8") as f:
            f.write(json.dumps(registro, ensure_ascii=False) + "\n")

        print(f"\n--- Corrida {i} ---")
        print(texto)
        print(
            f"Latencia total: {total_ms} ms | TTFT: {registro.get('ttft_ms')} ms | "
            f"tokens/s: {registro.get('tokens_por_segundo')} | "
            f"calidad: {registro['chequeos_aprobados']}"
        )

    pico = memoria.detener()
    print(f"\nPico de memoria del proceso: {pico} MB")
    print(f"Resultados agregados a {args.out}")


if __name__ == "__main__":
    main()
