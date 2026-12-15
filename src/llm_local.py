"""Modelo local: Qwen3-1.7B en INT4 con OpenVINO GenAI (incrustado en el proceso, sin servidor ni puertos).

Lo que aprendimos al medir (HARDWARE_PLAN.md):
- Se pasa una LISTA a generate() para recibir métricas (con un texto suelto solo devuelve el texto).
- La plantilla de chat se aplica a mano, con la instrucción como mensaje de sistema.
- «/no_think» desactiva el modo de razonamiento de Qwen3.
- CACHE_DIR guarda la compilación para GPU: la carga baja de ~70 s a ~5 s.
"""
import re
import time

import auditoria


class LLMLocal:
    def __init__(self, modelo_dir, dispositivo="GPU", cache_dir="ov_cache", max_new_tokens=160):
        import openvino_genai as ov_genai
        self.ov_genai = ov_genai
        self.dispositivo = dispositivo
        self.modelo = str(modelo_dir)
        self.max_new_tokens = max_new_tokens
        t0 = time.perf_counter()
        try:
            self.pipe = ov_genai.LLMPipeline(str(modelo_dir), dispositivo, CACHE_DIR=str(cache_dir))
        except TypeError:
            self.pipe = ov_genai.LLMPipeline(str(modelo_dir), dispositivo)
        self.carga_s = round(time.perf_counter() - t0, 2)
        self.tokenizer = self.pipe.get_tokenizer()
        self.version = getattr(ov_genai, "__version__", "desconocida")
        auditoria.registrar("modelo_cargado", herramienta="openvino_genai.LLMPipeline", destino="local",
                            veredicto="ok", detalle={"modelo": self.modelo, "dispositivo": dispositivo,
                                                     "carga_s": self.carga_s, "openvino_genai": self.version})

    def generar(self, sistema, usuario, max_new_tokens=None, etiqueta="generar"):
        """Devuelve (texto, métricas). Salida determinista (sin muestreo) para que las pruebas se puedan repetir."""
        config = self.ov_genai.GenerationConfig()
        config.max_new_tokens = max_new_tokens or self.max_new_tokens
        config.do_sample = False
        if hasattr(config, "apply_chat_template"):
            config.apply_chat_template = False
        prompt = self.tokenizer.apply_chat_template(
            [{"role": "system", "content": sistema}, {"role": "user", "content": usuario + " /no_think"}],
            add_generation_prompt=True)
        t0 = time.perf_counter()
        res = self.pipe.generate([prompt], config)
        latencia_ms = round((time.perf_counter() - t0) * 1000, 1)
        texto = res.texts[0] if hasattr(res, "texts") else str(res)
        texto = re.sub(r"<think>.*?</think>", "", texto, flags=re.DOTALL).strip()
        m = {"dispositivo": self.dispositivo, "latencia_ms": latencia_ms}
        pm = getattr(res, "perf_metrics", None)
        if pm is not None:
            try:
                m.update({"ttft_ms": round(pm.get_ttft().mean, 1), "tokens_por_segundo": round(pm.get_throughput().mean, 2),
                          "tokens_generados": int(pm.get_num_generated_tokens())})
            except Exception:
                pass
        auditoria.registrar("inferencia", herramienta=etiqueta, destino=f"local:{self.dispositivo}", veredicto="ok",
                            detalle=m)
        return texto, m
