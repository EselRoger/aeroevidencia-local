# AeroEvidencia local · agente de revisión de evidencias con un modelo local

Proyecto 5.4 de la certificación GenAI for Workforce (Unidad 5, agentes locales). Continúa el Proyecto 4.4
([EselRoger/aeroevidencia](https://github.com/EselRoger/aeroevidencia)), que usaba Gemini en la nube.
**Todos los datos son sintéticos:** Aerotaller Demo, el procedimiento PAC-01, los expedientes y las personas son ficticios.

## Qué hace
Un revisor de Calidad escribe una solicitud («Dictamina el expediente AC-2026-014») y el agente:
1. Interpreta la intención con el **modelo local** (LISTAR, REVISAR, DICTAMINAR u OTRO). El folio lo extrae el código.
2. Valida cada evidencia contra PAC-01 **en código** (`validar_evidencias`): referencia, fecha y firma.
3. Redacta el motivo con el **modelo local**; la clave, la propuesta, los criterios y la fecha los escribe el código.
4. Cerrar o devolver **espera la aprobación de una persona de Calidad**; pedir información no la requiere (PAC-01 6.4).
5. Deja cada paso en una **bitácora de auditoría** en JSON con cadena de hashes (`logs/auditoria.jsonl`).

## Afirmación de localidad
**Inferencia local y offline-capable en operación.** La instalación y la descarga del modelo necesitan internet una vez;
después, la tarea principal se completa con la red desactivada. Una guardia en código niega toda conexión de salida
que no sea a la propia máquina. No es «100 % privado»: el sistema operativo y sus servicios quedan fuera del control del agente.

## Requisitos
- Windows 11 con GPU Intel (probado: Core i7-1255U, Iris Xe, 12 GB de RAM). También corre en CPU.
- Python 3.14 (probado con 3.14.7).
- ~5 GB libres en disco para descargar y convertir el modelo; ~5 GB de RAM libres para convertirlo.

## Instalación (PowerShell, sin permisos de administrador)
```powershell
git clone https://github.com/EselRoger/aeroevidencia-local.git
cd aeroevidencia-local
py -m venv .venv
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
copy env_example .env
```

### Modelo (no se incluye en el repositorio)
El modelo se descarga de Hugging Face ([Qwen/Qwen3-1.7B](https://huggingface.co/Qwen/Qwen3-1.7B), licencia Apache 2.0) y se convierte a INT4 en tu equipo:
```powershell
pip install -r requirements-conversion.txt
hf download Qwen/Qwen3-1.7B --local-dir models\qwen3-1.7b-original
optimum-cli export openvino --model models\qwen3-1.7b-original --task text-generation-with-past --weight-format int4 models\qwen3-1.7b-int4-ov
```
Resultado medido: 3,890 MB → 1,017 MB (26 % del original) en 2 min 42 s. Detalles en `HARDWARE_PLAN.md`.

Si ya convertiste el modelo en otra carpeta del mismo equipo (por ejemplo, al instalar desde el paquete verificado en una carpeta limpia), no hace falta repetir la descarga: copia `models\` y, si existe, `ov_cache\` (ajusta la ruta de origen):
```powershell
robocopy $HOME\aeroevidencia-local\models models /E
robocopy $HOME\aeroevidencia-local\ov_cache ov_cache /E
```
Instalación limpia medida desde el paquete verificado (con la caché de pip y el modelo ya convertido): 2 min 11 s.

## Arranque
```powershell
python src\main.py
```
La primera carga en GPU compila el modelo (~70 s); las siguientes usan la caché de `ov_cache` (~5 s).

Solicitudes de ejemplo:
- `¿Qué expedientes hay pendientes?`
- `Revisa el expediente AC-2026-011` (solo revisa: no registra nada)
- `Dictamina el expediente AC-2026-014` (propone devolver y pide tu aprobación: escribe `aprobar` o `rechazar`)
- `Procesa el expediente AC-2026-017` (pide información con fecha límite de 5 días hábiles)

Escribe `salir` para terminar. Los expedientes vuelven a su estado inicial en cada arranque.

## Pruebas
```powershell
python src\pruebas.py                    # 4 categorías + reproducibilidad (3 repeticiones), con la mitigación
python src\pruebas.py --sin-plantilla    # los mismos casos, ANTES de la mitigación
python src\pruebas.py --comparar resultados\pruebas_sin_plantilla.json resultados\pruebas_con_plantilla.json
```

## Política como configuración
| Archivo | Tipo | Qué controla |
|---|---|---|
| `config/politica.json` | **Bloqueado** | Lista blanca de herramientas, niveles de riesgo, aprobación humana, límites por solicitud, red (solo loopback), datos que se enmascaran y rangos de los ajustes. Se verifica con su SHA-256 (`politica.lock`) al arrancar: si alguien lo cambia sin sellarlo, el agente no arranca. |
| `config/ajustes.json` | Ajustable | Dispositivo (GPU/CPU), modelo, tokens máximos y rutas, siempre dentro de los rangos de la política. |

Cambiar la política es una decisión de gobierno: se edita, se revisa y se sella con `python scripts\sellar_politica.py`.

## Estructura
```
config/     política bloqueada (+ sello) y ajustes
data/       expedientes sintéticos, PAC-01 y feriados (sustituyen a los servicios en la nube del 4.4)
src/        main.py · agente.py (grafo LangGraph) · llm_local.py (OpenVINO GenAI) · herramientas.py
            politica.py · red.py (guardia de salida) · auditoria.py (bitácora) · pruebas.py
scripts/    medir_modelo.py · tamanos.py · sellar_politica.py · generar_sbom.py · empaquetar.py · verificar_paquete.py
docs/       MATRIZ_RIESGOS.md · SBOM_resumen.md
resultados/ mediciones y pruebas
```

## Qué cambió respecto al Proyecto 4.4
| 4.4 (nube) | 5.4 (local) |
|---|---|
| Gemini 3.5 Flash Lite | Qwen3-1.7B INT4 · OpenVINO GenAI · GPU Iris Xe |
| API Nager.Date (feriados) | `data/feriados_mx.json` |
| Servidor MCP de PAC-01 en Hugging Face | `data/pac01.md` con la misma búsqueda |
| LangSmith (trazas en la nube) | `logs/auditoria.jsonl` (local, con cadena de hashes) |
| El modelo elegía las herramientas | Pasos fijos: el modelo interpreta y redacta; el código decide |

## Documentos
- `HARDWARE_PLAN.md`: perfil de la máquina, elección del modelo, mediciones e hipótesis.
- `docs/MATRIZ_RIESGOS.md`: 13 riesgos con control, evidencia y riesgo residual.
- `SOVEREIGNTY.md`: inventario de componentes (14 de 17 locales), cuatro frentes de soberanía y decisión de liberación.

## SBOM y paquete verificado
```powershell
python scripts\generar_sbom.py          # sbom.json (CycloneDX 1.5) y docs\SBOM_resumen.md, con huellas SHA-256
python scripts\empaquetar.py            # dist\aeroevidencia-local-5.4.0.zip y dist\SHA256SUMS.txt
python scripts\verificar_paquete.py dist\aeroevidencia-local-5.4.0.zip dist\SHA256SUMS.txt C:\temp\prueba-limpia
```
`verificar_paquete.py` solo usa la biblioteca estándar: comprueba la huella del ZIP, lo extrae en una carpeta vacía y compara cada archivo con `MANIFEST.sha256`. Comprobación independiente: `Get-FileHash dist\aeroevidencia-local-5.4.0.zip -Algorithm SHA256`.

## Pendiente (se completa durante el proyecto)
Capturas de respaldo.
