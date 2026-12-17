# HARDWARE_PLAN.md · AeroEvidencia Local

> **Estado:** v1.0 (16-dic-2026): mediciones reales del 13-dic, revisión de la model card y pruebas del agente completo del 14-dic. Las cifras marcadas como *estimación* salen de cálculos; todas las demás son mediciones. Ninguna cifra medida se inventa.

## 1. Carga de trabajo y afirmación de localidad

**Tarea principal:** revisar la evidencia sintética de una acción correctiva (expediente ficticio de *Aerotaller Demo*), validarla contra el procedimiento ficticio PAC-01 y proponer un dictamen (cerrar, devolver o pedir información) que una persona aprueba.

**Por qué debe correr en local:** los expedientes de una organización real contendrían hallazgos de auditoría, nombres y licencias del personal. En la versión 4.4 ese texto viajaba a la API de Gemini; aquí la inferencia se queda en el equipo.

**Afirmación de localidad:** *inferencia local y offline-capable en operación*. La instalación (pip) y la descarga del modelo sí necesitan internet; después, la tarea principal se completa con la red desactivada. No es "100 % privado": el sistema operativo, las actualizaciones y la telemetría de Windows quedan fuera del control del agente.

**Tipo de arquitectura:** totalmente local en operación; dependencias externas solo en la construcción.

## 2. Perfil de la máquina

| Componente | Valor (Administrador de tareas, 13-dic-2026) |
|---|---|
| CPU | 12th Gen Intel Core i7-1255U · 10 núcleos (2 de rendimiento + 8 de eficiencia) · 12 procesadores lógicos · base 1.70 GHz · L3 12 MB |
| GPU | Intel Iris Xe Graphics (integrada; comparte la RAM del sistema: hasta 5.9 GB de memoria de GPU compartida) · controlador 32.0.101.7088 (06/07/2026) |
| NPU | No disponible en este procesador |
| RAM | 12 GB DDR4 3200 MT/s (11.7 GB utilizables) |
| Disco | SSD NVMe |
| Sistema operativo | Microsoft Windows 11 Home Single Language · versión 10.0.26300 (compilación 26300) |

**Observación clave:** en reposo, con aplicaciones de uso diario abiertas, la RAM llegó a 98 % (199 MB libres) y Windows empezó a paginar a disco. **El cuello de botella del equipo es la memoria, no el cómputo.** Antes de cada corrida se cierran aplicaciones hasta tener al menos 4–5 GB libres.

## 3. Sistema actual y sistema propuesto

```mermaid
flowchart LR
  subgraph Actual["Proyecto 4.4 (nube)"]
    U1[Revisor] --> A1[Agente LangGraph<br/>Colab]
    A1 -->|prompt + expediente| G[API Gemini<br/>nube]
    A1 --> N[API Nager.Date<br/>nube]
    A1 --> M[Servidor MCP PAC-01<br/>Hugging Face Space]
  end
  subgraph Propuesto["Proyecto 5.4 (local)"]
    U2[Revisor] --> A2[Agente local<br/>Python]
    A2 --> T1[consultar_expediente<br/>JSON local]
    A2 --> T2[validar_evidencias<br/>código determinista]
    A2 --> T3[PAC-01 local<br/>archivo]
    A2 --> L[LLM local INT4<br/>OpenVINO GenAI · GPU Iris Xe]
    A2 --> H{Aprobación<br/>humana}
    H --> R[registrar_dictamen]
    A2 --> LOG[(audit_log.jsonl)]
  end
```

### Recorrido de una solicitud

1. El revisor pide: *"Revisa AC-2026-014"*.
2. `consultar_expediente` lee el JSON local del expediente.
3. `validar_evidencias` (código, sin modelo) compara la evidencia contra los criterios de PAC-01 y **calcula** el dictamen. El modelo no decide el resultado.
4. El LLM local redacta la justificación en español a partir del resultado y del texto de la evidencia.
5. El agente se detiene y pide aprobación humana antes de registrar.
6. `registrar_dictamen` guarda el resultado; cada paso queda en `audit_log.jsonl` (fecha, evento, herramienta, destino, permitido o bloqueado).

**Decisión de diseño:** la decisión se calcula en código porque un modelo de ~2 mil millones de parámetros es menos fiable que Gemini para elegir herramientas y clasificar. Lección heredada de la 4.4: una regla en el prompt no garantiza la conducta; una regla en código sí.

## 4. Modelo

| | Elegido | Alternativa A | Alternativa B |
|---|---|---|---|
| Modelo | **Qwen3-1.7B** | Qwen2.5-1.5B-Instruct | Qwen3-4B |
| Licencia | Apache 2.0 (model card, revisada el 14-dic-2026) | Apache 2.0 | Apache 2.0 |
| Por qué sí / por qué no | Multilingüe (español), pequeño, convertible en este equipo | No se eligió: es de una generación anterior y no hizo falta, porque Qwen3-1.7B cumplió la tarea al primer intento. Queda como respaldo | Mejor calidad esperada, pero la conversión no cabe con seguridad en 12 GB |
| Estado | Candidato principal | Respaldo si la calidad o la conversión fallan | Hipótesis de mejora; conversión en la nube |

**Model card (revisada el 14-dic-2026):** 1.7 mil millones de parámetros (1.4 sin embeddings), 28 capas, 16 cabezas de atención para Q y 8 para KV, contexto de 32,768 tokens, más de 100 idiomas. **No tiene sección de uso previsto ni de limitaciones**; advierte posible repetición sin fin y recomienda muestreo (temperatura 0.7 sin razonamiento). Aquí se usa salida determinista a propósito, por auditabilidad, con tope de 160 tokens; se registra como riesgo R12.

**Ajuste específico:** Qwen3 tiene modo de razonamiento ("thinking"). Se desactiva para reducir tokens y latencia, porque la decisión ya la calcula el código.

## 5. Precisión y compresión

Comando de conversión (se ejecuta y se graba):

```bash
optimum-cli export openvino --model Qwen/Qwen3-1.7B --weight-format int4 models/qwen3-1.7b-int4-ov
```

**Resultado de la conversión INT4 (13-dic-2026, medido):** 2 min 42 s en la laptop. Distribución de NNCF: 82 % de los parámetros (196 de 198 capas) en `int4_asym` con grupos de 128; 18 % (1 capa, la de embeddings) en `int8_asym` como respaldo; 0 % en flotante. "INT4" es en realidad una mezcla INT4/INT8.

**Costo de memoria de la conversión (medido en el Administrador de tareas):** pico de ~10.3 GB en uso de 11.7 GB (88 %), con 1.4 GB disponibles; la memoria comprometida subió a 18.9 GB y Windows amplió el archivo de paginación de 18.0 a 23.6 GB. La conversión cupo, pero con el sistema al límite.

**Conversión de control INT8 (medido):** 2 min 16 s; 100 % de los parámetros (197 de 198 capas) en `int8_asym` por canal; 0 % en flotante.

| Precisión | Tamaño en disco | Fuente |
|---|---|---|
| Original (PyTorch, BF16) | 3,890.5 MB (100 %) | `tamanos.py` |
| INT8 | 1,664.4 MB (42.8 %) | `tamanos.py` |
| **INT4 (elegida)** | **1,017.2 MB (26.1 %)** | `tamanos.py` |

**Primera medición en GPU (v1, 13-dic-2026):** carga inicial 69.7 s (incluye la compilación para GPU); latencia 11.3–12.0 s por respuesta; pico de memoria del proceso 3,022 MB; memoria de GPU compartida de 1.0 a 2.3 GB; motor «3D» de la GPU al 95 % durante la generación. Calidad 4/4 en los chequeos originales, **pero la salida no era una justificación**: repetía la instrucción y entregaba una lista con negritas, sin el motivo. Hallazgo: los chequeos eran demasiado laxos. Ajuste: se agregaron tres chequeos (explica el motivo, párrafo sin lista, máximo 80 palabras), se separó la instrucción en un mensaje de sistema y se corrigió el script para registrar TTFT y tokens por segundo (en v1 no se guardaron).

**Qué se puede perder al comprimir:** calidad de redacción y fidelidad a datos concretos (fechas, claves de expediente). **Cómo se comprueba:** los mismos casos de prueba con INT8 e INT4, verificando que la justificación cite correctamente la clave del expediente, el criterio incumplido y la fecha límite.

## 6. Runtime y dispositivo

| Decisión | Elegido | Descartado y por qué |
|---|---|---|
| Runtime | **OpenVINO GenAI** (`LLMPipeline`, modelo incrustado en la aplicación) | OVMS: un servidor tiene sentido para varios agentes; aquí hay uno solo, y el servidor gastaría memoria extra y abriría un puerto de red |
| Dispositivo | **GPU** (Iris Xe) | NPU: no existe en este equipo. CPU: se usa como respaldo y como punto de comparación |

**Consecuencia para la evidencia:** con el modelo incrustado, el agente no necesita escuchar en ningún puerto. Lo que se verifica con `netstat -ano` es que el proceso del agente no abre conexiones salientes ni puertos de escucha.

## 7. Estimación de memoria

Cálculo simple de pesos: parámetros × bytes por parámetro (método de la Unidad 5). *Estimación, no medición.*

| Concepto | Qwen3-1.7B INT4 |
|---|---|
| Pesos (~1.7 mil millones × ~0.5 bytes, con capas en INT8 de respaldo) | ~1.0–1.3 GB |
| Caché de contexto (KV) a 4,096 tokens | ~0.45 GB *(2 × capas × cabezas KV × dimensión × 2 bytes × tokens; verificar valores en `config.json`)* |
| Runtime de OpenVINO y compilación para GPU | ~0.5–1.0 GB |
| Python, LangGraph y herramientas del agente | ~0.3–0.5 GB |
| **Total estimado** | **~2.3–3.3 GB** |

**Conclusión:** cabe en 12 GB si se liberan al menos 4–5 GB antes de correr. La conversión desde el modelo original necesita más memoria (~3.4 GB solo en pesos FP16, más lo que use la herramienta); si falla en local, se hace en Colab y ese paso se declara como componente no local de la construcción.

**Uso real (medido):** pico de 1.7 GB del proceso en GPU INT4 y memoria de GPU compartida de 1.0 a 2.3 GB, dentro del rango estimado. Agente completo (LangGraph, herramientas y modelo INT4 en GPU), medido en la batería de 17 pruebas del 14-dic: pico de 1.76 GB del proceso (prueba HW3).

## 8. Opción en la nube si no cabe

Si Qwen3-1.7B no completa la tarea con calidad suficiente y se necesita un modelo de 7–8 mil millones de parámetros (~4–5 GB en INT4 más el runtime), el equipo quedaría sin margen. La alternativa sería una máquina virtual con 32 GB de RAM y CPU Intel Xeon (o GPU) dentro de una región y un proveedor aprobados, sirviendo el modelo con OVMS accesible solo por red privada. Costo y región: *por documentar si se activa esta opción.* Esa opción cambiaría la afirmación de localidad a **híbrido**.

## 9. Hipótesis a comprobar

| # | Hipótesis ("si cambio X, el agente hará Y") | Resultado (medición sin grabador, 13-dic) |
|---|---|---|
| H1 | Si paso de INT8 a INT4, la latencia baja y la justificación conserva clave, criterio y fecha | **Se cumplió en velocidad y memoria:** 12.7 vs 8.3 tokens/s en GPU (+53 %); latencia 5.4 vs 10.0 s; 1,017 vs 1,664 MB en disco; pico del proceso 1.7 vs 2.4 GB. Calidad igual (6/7 en ambos; ninguno conserva la clave) |
| H2 | Si ejecuto en GPU en lugar de CPU, la latencia baja | **Se cumplió:** primer token 126 vs 765 ms; 12.7 vs 10.6 tokens/s; latencia 5.4 vs 8.0 s; pico del proceso 1.7 vs 2.3 GB |
| H3 | Si desactivo el modo de razonamiento, la latencia baja sin cambiar el dictamen | **Sin comprobar:** el agente siempre corre con el razonamiento desactivado (`/no_think`) y no se midió la variante con razonamiento activo. El dictamen no depende del modelo (lo decide el código), así que solo afectaría a la latencia y a la redacción del motivo |
| H4 | Si separo la instrucción en un mensaje de sistema, la salida pasa de lista a justificación | **Sí, con un costo:** de lista con negritas (v1) a párrafo con el motivo (v2), pero **perdió la clave del expediente** en 21 de 21 corridas |

**Hallazgo de medición:** la primera ronda (v2) se tomó con OBS grabando; el grabador ocupaba ~45 % del motor 3D de la GPU, el mismo que usa el modelo. Con OBS, la GPU INT4 daba 7.5 tokens/s; sin OBS, 12.7 (+70 %). Con el grabador, H1 y H2 parecían no cumplirse, y la explicación provisional (límite de ancho de banda de la memoria compartida) resultó incorrecta. Consecuencia para el video: la demo grabada mostrará latencias más altas que las de esta tabla, y así se narra.

## 10. Mediciones finales (13-dic-2026, sin grabador; promedio de 3 corridas tras un calentamiento)

| Medición | INT4 · CPU | **INT4 · GPU (elegido)** | INT8 · GPU |
|---|---|---|---|
| Carga del modelo (primera vez, compila) | — | 69.7 s *(v1)* | 48.8 s *(v2)* |
| Carga del modelo (con caché) | 17.8 s | **4.6 s** | 6.0 s |
| Tiempo al primer token | 765 ms | **126 ms** | 142 ms |
| Tokens por segundo | 10.6 | **12.7** | 8.3 |
| Latencia total de la respuesta | 8.0 s (78 tokens) | **5.4 s (68 tokens)** | 10.0 s (83 tokens) |
| Pico de memoria del proceso | 2.3 GB | **1.7 GB** | 2.4 GB |
| Memoria libre del sistema antes de cargar | 5.1 GB | 5.4 GB | 5.3 GB |
| Chequeos de calidad | 6/7 | 6/7 | 6/7 |

La caché de compilación (`CACHE_DIR`) bajó la carga en GPU de 69.7 s a 4.6 s. Archivos: `resultados/mediciones.jsonl` (v1), `mediciones_v2.jsonl` (con grabador), `mediciones_sin_obs.jsonl` (finales).

**Decisión confirmada:** Qwen3-1.7B en INT4 sobre la GPU Iris Xe con OpenVINO GenAI. Gana en las cinco medidas de rendimiento y memoria; la calidad no cambia con la precisión.

## 11. Limitaciones conocidas

- 12 GB de RAM compartidos entre el sistema, la GPU integrada y el modelo: no hay margen para modelos de 7 mil millones de parámetros o más.
- La latencia en un procesador de bajo consumo (serie U) es mayor que en la nube; se documenta en lugar de ocultarse.
- Un modelo pequeño redacta peor y puede equivocar datos concretos; por eso la decisión está en código y la persona aprueba.
