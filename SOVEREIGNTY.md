# SOVEREIGNTY.md · AeroEvidencia local

> v1.1 · 14-dic-2026 (incorpora revisión crítica) · Proyecto 5.4 · Datos 100 % sintéticos.
> Pregunta que responde: **¿quién controla el agente y sus datos, y con qué evidencia?**

## 1. Afirmación
**Inferencia local y offline-capable en operación.** La tarea principal se completó con la conectividad externa deshabilitada. Durante la operación evaluada, el agente aplicó una política de denegación de comunicaciones externas mediante una guardia implementada en el código; el alcance de ese control se limita a los mecanismos de comunicación que cubre su implementación (conexiones hechas desde Python).
**No es «100 % privado» ni «totalmente soberano»:** la instalación depende de servicios externos, y el sistema operativo queda fuera del control del agente.

## 2. Inventario de componentes: 14 de 17 son locales
| # | Componente | Dónde vive | ¿Local al operar? | Quién lo controla | Si se expone o desaparece |
|---|---|---|---|---|---|
| 1 | Pesos de Qwen3-1.7B en INT4 (1,017 MB) | `models/` en disco | Sí | Nosotros (copia); el autor original es Qwen | Sin modelo no hay agente; se vuelve a descargar y convertir |
| 2 | Tokenizador (OpenVINO Tokenizers) | `models/` | Sí | Nosotros (copia) | Igual que 1 |
| 3 | Runtime OpenVINO + OpenVINO GenAI 2026.5.1 | `.venv/` | Sí | Intel (código abierto) | Se reinstala con las versiones fijadas |
| 4 | Controlador de la GPU Iris Xe | Windows | Sí | Intel (propietario) | Puede usarse la CPU como alternativa, sujeto a verificar latencia y equivalencia funcional (medida solo en la prueba de rendimiento, no con el agente completo) |
| 5 | Caché de compilación para GPU | `ov_cache/` | Sí | Nosotros | Primera carga de ~70 s en lugar de ~5 s |
| 6 | Orquestación (LangGraph 1.2.24) | `.venv/` | Sí | LangChain (código abierto) | Se reinstala |
| 7 | Código del agente | `src/` | Sí | Nosotros | Se recupera de GitHub |
| 8 | Validación de PAC-01 (`validar_evidencias`) | `src/herramientas.py` | Sí | Nosotros | Sin ella no hay dictamen (por diseño) |
| 9 | Expedientes y evidencias sintéticos | `data/expedientes.json` | Sí | Nosotros | Impacto limitado en confidencialidad (son ficticios); su pérdida o alteración afectaría la reproducibilidad de las pruebas |
| 10 | Procedimiento PAC-01 | `data/pac01.md` | Sí | Nosotros | Se recupera de GitHub |
| 11 | Tabla de feriados | `data/feriados_mx.json` | Sí | Nosotros | Plazos mal calculados; la herramienta avisa si la tabla no cubre el plazo |
| 12 | Política bloqueada y ajustes | `config/` | Sí | Nosotros (con sello SHA-256) | Si se altera, el agente no arranca |
| 13 | Bitácora de auditoría | `logs/auditoria.jsonl` | Sí | Nosotros (cadena de hashes) | Se pierde la trazabilidad de esa sesión |
| 14 | Guardia de red | `src/red.py` | Sí | Nosotros | Sin ella, la salida dependería solo de que nadie la intente |
| 15 | Hugging Face (descarga de pesos) | Nube | **No** (solo al instalar) | Hugging Face | No se podría reinstalar desde cero; la copia local sigue funcionando |
| 16 | PyPI (paquetes de Python) | Nube | **No** (solo al instalar) | Python Software Foundation | Igual que 15 |
| 17 | GitHub (código y distribución) | Nube | **No** (solo al publicar) | GitHub/Microsoft | Igual que 15 |

**Fuera del control del agente:** Windows (actualizaciones, telemetría del sistema). Lo documentamos; no lo afirmamos como controlado.

## 3. Cuatro frentes de soberanía
| Frente | Situación | Evidencia |
|---|---|---|
| **Datos** | Expedientes, prompts, respuestas y bitácora se quedan en el equipo. Licencias, teléfonos y correos se enmascaran antes de que el modelo los lea | Guardia de red (L1), 0 puertos en escucha (L2), prueba con Wi-Fi apagado |
| **Modelo** | Pesos abiertos (Apache 2.0) guardados y convertidos por nosotros. No controlamos su entrenamiento ni sus actualizaciones, y la model card no tiene sección de uso previsto ni de limitaciones | Model card revisada el 14-dic-2026; `HARDWARE_PLAN.md` |
| **Infraestructura** | Laptop propia (i7-1255U, Iris Xe, 12 GB). Sin servidor ni nube al operar. La memoria es el límite: no se ha demostrado que un modelo de 7 mil millones de parámetros sea viable con estas restricciones (solo sus pesos en INT4 ocuparían ~3.5 GB, más el runtime y el resto del sistema) | `HARDWARE_PLAN.md`; pico de 1.76 GB (HW3) |
| **Talento** | Una persona sabe operarlo, convertir el modelo y sellar la política. Es un punto único de falla | README y este documento como transferencia mínima |

## 4. Los tres estados de los datos
| Estado | Dónde | Protección actual | Falta para datos reales |
|---|---|---|---|
| **En reposo** | `data/`, `logs/`, `models/` | Solo permisos del usuario de Windows | Cifrado de disco (BitLocker) y acceso por rol |
| **En tránsito** | No se requiere transmitir expedientes fuera del equipo durante la operación evaluada | Guardia de salida + telemetría desactivada | Regla del firewall de Windows como segunda capa |
| **En uso** | Memoria del proceso y memoria compartida de la GPU | Sin mecanismos adicionales de protección de memoria implementados por el agente | Cómputo confidencial (no disponible en este equipo) |

## 5. Exposición de red
- **Entrada:** el modelo va incrustado en la aplicación (OpenVINO GenAI, sin OVMS); no se observaron puertos en escucha del proceso evaluado (prueba L2 y `netstat -ano` en el video). Es una observación puntual: no descarta comunicaciones anteriores o posteriores.
- **Salida:** **denegar por defecto**. Lista de destinos permitidos en `config/politica.json` → `"salida_permitida": []`. Cada intento bloqueado queda en la bitácora con destino y hora.
- **Qué demuestra cada evidencia (y qué no):**

| Evidencia | Permite afirmar |
|---|---|
| 0 puertos en escucha (L2, `netstat`) | No se observaron servicios en escucha del proceso en ese momento |
| Tarea completada con el Wi-Fi apagado | El agente opera sin esa conexión, siempre que no exista otra conexión externa activa |
| Guardia de red (L1) | Se bloquean los intentos de comunicación que pasan por los mecanismos que cubre |
| Bitácora | Trazabilidad de los eventos registrados, no de los que ocurran fuera del proceso |

- **Hallazgo del 13-dic-2026:** al arrancar, un componente intentó resolver `www.google-analytics.com`. La guardia lo bloqueó y lo registró; después desactivamos la telemetría de OpenVINO (`opt_in_out --opt_out`) y ya no reapareció. Lección: **local no es lo mismo que soberano**; sin la guardia, ese intento habría pasado inadvertido.

## 6. De qué seguimos dependiendo aunque no haya internet
Del autor del modelo (entrenamiento, sesgos y correcciones futuras), de su licencia, de Intel (runtime y controlador), de las librerías fijadas en `requirements.txt`, del formato OpenVINO IR y del hardware Intel para usar la GPU.

## 7. Decisión de liberación y criterio profesional

### 7.1 Criterio
Decido con base en el propósito del agente, los resultados de las pruebas, la eficacia de los controles y **la consecuencia de un dictamen incorrecto**. La peor falla no es técnica: es **proponer cerrar una acción correctiva sin evidencia suficiente**, porque da una falsa percepción de cumplimiento y deja abierta una deficiencia. Por eso la intervención humana es condición indispensable, no un trámite.

### 7.2 Resolución
| Escenario | Decisión |
|---|---|
| Prototipo académico con datos sintéticos | **Liberación autorizada** para fines académicos y experimentales |
| Expedientes reales en una organización | **No autorizada** en la versión actual |
| Cierre autónomo de acciones correctivas (sin persona) | **Fuera del alcance autorizado**, en cualquier versión |

### 7.3 Fundamento de la liberación académica
El agente superó las 17 pruebas definidas para el alcance del prototipo, en cuatro categorías. Eso respalda su funcionamiento **bajo las condiciones evaluadas**; la cobertura es insuficiente para afirmar su confiabilidad ante la diversidad de expedientes de un entorno operativo: los casos de comportamiento usan **4 expedientes sintéticos**. Los riesgos residuales de `docs/MATRIZ_RIESGOS.md` se aceptan solo para uso académico, con datos ficticios y sin consecuencias operativas.

### 7.4 Condiciones para una liberación operativa
El desempeño se evalúa por separado en las dos partes del sistema, porque fallan distinto:
- **Reglas en código** (`validar_evidencias`): deciden el dictamen. Son deterministas, pero solo tan buenas como su cobertura de PAC-01.
- **Modelo local:** interpreta la solicitud y redacta el motivo. Puede equivocarse de forma variable.

| Dimensión | Condición pendiente |
|---|---|
| **Desempeño de las reglas** | Conjunto amplio de expedientes sintéticos etiquetados (referencias con variantes de formato, fechas límite exactas, evidencias duplicadas o ambiguas) con criterio de aceptación explícito: **0 cierres improcedentes** |
| **Desempeño del modelo** | Tasa de error medida en la clasificación de intención y en la exactitud del motivo, con umbral de aceptación |
| **Eficacia de la supervisión humana** | Probar si los revisores detectan un motivo incorrecto antes de aprobar (riesgo de confianza excesiva, R13) |
| **Robustez** | Expedientes incompletos, ambiguos y entradas adversariales adicionales |
| **Protección de datos** | Validar el enmascarado con conjuntos **sintéticos** representativos (variaciones de formato, identificadores incompletos, errores tipográficos) midiendo falsos negativos; solo después, y con autorización y controles, en un entorno controlado con datos reales |
| **Confidencialidad** | Cifrado de almacenamiento y acceso por rol |
| **Comunicaciones** | Control de salida independiente del código del agente (firewall del sistema operativo) |
| **Integridad del modelo** | Fijar y verificar la huella SHA-256 de los pesos |
| **Trazabilidad** | Conservación de la bitácora fuera del dominio de control del operador (almacenamiento inmutable WORM o firma con referencia externa) |
| **Continuidad** | Capacitar a una segunda persona y reproducir la instalación desde cero |
| **Gobernanza** | Evaluación de impacto (por ejemplo, ISO/IEC 42005) y aceptación formal de los riesgos residuales por el responsable |

### 7.5 Riesgo residual principal
Que el agente presente una recomendación **aparentemente fundamentada pero incorrecta** y que el revisor la acepte sin verificarla. Ya ocurrió en pequeño: el motivo invirtió las referencias del torquímetro aunque el dictamen era correcto. La aprobación humana mitiga ese riesgo, pero **su eficacia todavía no está medida**. La responsabilidad de la decisión final permanece en el personal autorizado de Calidad.

## 8. Puente con ISO/IEC 42001 (mapeo didáctico de la facilitación, no oficial)
| Aspecto de gestión relacionado con ISO/IEC 42001 | Evidencia que este proyecto ya produce |
|---|---|
| Inventario de sistemas de IA y recursos | Sección 2 de este documento; `HARDWARE_PLAN.md` |
| Evaluación de riesgos documentada | `docs/MATRIZ_RIESGOS.md` |
| Roles: quién responde de qué | Aprobación de Calidad en nivel 3 (PAC-01 3 y 6.4) |
| Ciclo de vida: modelo, versión y validación | Model card, conversión INT4, mediciones antes y después, `requirements.txt`, SBOM |
| Registros y trazabilidad | Bitácora con cadena de hashes |
| Mejora continua | Tres casos fallidos con su ajuste y una mitigación medida |

Este ejercicio establece una correspondencia preliminar entre lo desarrollado y algunos aspectos de la gestión de sistemas de IA. No constituye una evaluación de conformidad ni acredita el cumplimiento de ISO/IEC 42001.
