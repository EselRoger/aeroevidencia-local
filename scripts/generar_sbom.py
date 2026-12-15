"""generar_sbom.py - SBOM (lista de materiales de software) en formato CycloneDX 1.5, sin dependencias extra.

Inventaría lo que de verdad está instalado en el entorno activo, más el modelo, los datos y la política,
cada uno con su huella SHA-256. Distingue lo que se necesita para OPERAR (requirements.txt) de lo que
solo se usó para CONVERTIR el modelo.

Uso (con el entorno activo, desde la raíz del proyecto):
    python scripts\\generar_sbom.py
Genera sbom.json (CycloneDX) y docs/SBOM_resumen.md (tabla legible para el video).
"""
import hashlib
import json
import re
import sys
import uuid
from datetime import datetime, timezone
from importlib import metadata
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
MODELO = RAIZ / "models" / "qwen3-1.7b-int4-ov"
VERSION_PROYECTO = "5.4.0"


def norm(nombre):
    return re.sub(r"[-_.]+", "-", nombre).lower()


def sha256(ruta, bloque=1 << 20):
    h = hashlib.sha256()
    with open(ruta, "rb") as f:
        for trozo in iter(lambda: f.read(bloque), b""):
            h.update(trozo)
    return h.hexdigest()


def licencia(dist):
    md = dist.metadata
    expr = md.get("License-Expression")
    if expr:
        return expr
    lic = (md.get("License") or "").strip()
    if lic and len(lic) < 80 and "\n" not in lic:
        return lic
    clasif = [c.split("::")[-1].strip() for c in md.get_all("Classifier") or [] if c.startswith("License ::")]
    return "; ".join(clasif) or "no declarada"


def nombres_requeridos(archivo):
    """Paquetes de un requirements.txt y todas sus dependencias instaladas (cierre transitivo)."""
    try:
        from packaging.requirements import Requirement
    except ImportError:
        Requirement = None
    pendientes = []
    for linea in Path(archivo).read_text(encoding="utf-8").splitlines():
        linea = linea.split("#")[0].strip()
        if linea:
            pendientes.append(re.split(r"[\[=<>!~; ]", linea, maxsplit=1)[0])
    vistos = set()
    while pendientes:
        n = norm(pendientes.pop())
        if n in vistos:
            continue
        try:
            dist = metadata.distribution(n)
        except metadata.PackageNotFoundError:
            continue
        vistos.add(n)
        for req in dist.requires or []:
            if Requirement:
                r = Requirement(req)
                if r.marker and not r.marker.evaluate({"extra": ""}):
                    continue
                pendientes.append(r.name)
            elif "extra ==" not in req:
                pendientes.append(re.split(r"[\[=<>!~; (]", req, maxsplit=1)[0])
    return vistos


def main():
    operar = nombres_requeridos(RAIZ / "requirements.txt")
    componentes, filas = [], []
    for dist in sorted(metadata.distributions(), key=lambda d: norm(d.metadata["Name"])):
        nombre, version = dist.metadata["Name"], dist.version
        uso = "operación" if norm(nombre) in operar else "conversión / otros"
        componentes.append({
            "type": "library", "bom-ref": f"pkg:pypi/{norm(nombre)}@{version}", "name": nombre, "version": version,
            "purl": f"pkg:pypi/{norm(nombre)}@{version}", "scope": "required" if uso == "operación" else "optional",
            "licenses": [{"license": {"name": licencia(dist)}}],
            "properties": [{"name": "aeroevidencia:uso", "value": uso}]})
        filas.append((uso, nombre, version, licencia(dist)))

    # Modelo: huella de cada archivo del IR de OpenVINO
    hashes_modelo = []
    if MODELO.exists():
        for f in sorted(MODELO.iterdir()):
            if f.is_file() and f.suffix in (".bin", ".xml", ".json"):
                hashes_modelo.append({"archivo": f.name, "sha256": sha256(f)})
    componentes.append({
        "type": "machine-learning-model", "bom-ref": "modelo:qwen3-1.7b-int4-ov", "name": "Qwen3-1.7B (INT4, OpenVINO IR)",
        "version": "convertido 2026-12-13", "supplier": {"name": "Qwen (pesos originales)"},
        "licenses": [{"license": {"id": "Apache-2.0"}}],
        "externalReferences": [{"type": "website", "url": "https://huggingface.co/Qwen/Qwen3-1.7B"}],
        "hashes": [{"alg": "SHA-256", "content": h["sha256"]} for h in hashes_modelo if h["archivo"] == "openvino_model.bin"],
        "properties": [{"name": f"aeroevidencia:sha256:{h['archivo']}", "value": h["sha256"]} for h in hashes_modelo]
        + [{"name": "aeroevidencia:conversion",
            "value": "optimum-cli export openvino --weight-format int4 (82 % int4_asym g128, 18 % int8_asym)"}]})

    # Datos, política y código propio
    propios = [("data", RAIZ / "data"), ("file", RAIZ / "config"), ("file", RAIZ / "src")]
    for tipo, carpeta in propios:
        for f in sorted(carpeta.glob("*")):
            if f.is_file() and f.suffix in (".json", ".md", ".lock", ".py"):
                componentes.append({"type": tipo, "bom-ref": f"archivo:{f.relative_to(RAIZ).as_posix()}",
                                    "name": f.relative_to(RAIZ).as_posix(),
                                    "hashes": [{"alg": "SHA-256", "content": sha256(f)}]})

    sbom = {
        "bomFormat": "CycloneDX", "specVersion": "1.5", "serialNumber": f"urn:uuid:{uuid.uuid4()}", "version": 1,
        "metadata": {"timestamp": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                     "tools": [{"name": "scripts/generar_sbom.py"}],
                     "component": {"type": "application", "name": "aeroevidencia-local", "version": VERSION_PROYECTO},
                     "properties": [{"name": "python", "value": sys.version.split()[0]}]},
        "components": componentes}
    (RAIZ / "sbom.json").write_text(json.dumps(sbom, ensure_ascii=False, indent=2), encoding="utf-8")

    n_op = sum(1 for f in filas if f[0] == "operación")
    sin_lic = [f[1] for f in filas if f[3] == "no declarada"]
    md = [f"# Resumen del SBOM · {datetime.now().strftime('%Y-%m-%d %H:%M')}", "",
          f"- Paquetes instalados: **{len(filas)}** · necesarios para operar: **{n_op}** · solo conversión u otros: **{len(filas) - n_op}**",
          f"- Modelo: Qwen3-1.7B INT4 · Apache-2.0 · SHA-256 de `openvino_model.bin`: "
          f"`{next((h['sha256'] for h in hashes_modelo if h['archivo'] == 'openvino_model.bin'), 'no encontrado')}`",
          f"- Paquetes sin licencia declarada en sus metadatos: {', '.join(sin_lic) or 'ninguno'}", "",
          "| Uso | Paquete | Versión | Licencia declarada |", "|---|---|---|---|"]
    md += [f"| {u} | {n} | {v} | {l} |" for u, n, v, l in sorted(filas)]
    (RAIZ / "docs").mkdir(exist_ok=True)
    (RAIZ / "docs" / "SBOM_resumen.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print(f"sbom.json: {len(componentes)} componentes ({n_op} paquetes de operación, {len(filas) - n_op} de conversión u otros)")
    print("docs/SBOM_resumen.md listo")


if __name__ == "__main__":
    main()
