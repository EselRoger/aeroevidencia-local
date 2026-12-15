"""empaquetar.py - Arma el paquete de entrega y su huella SHA-256.

Incluye el código, la configuración, los datos, los documentos y los resultados; EXCLUYE el entorno virtual,
el modelo (se descarga y convierte según el README), la caché, las bitácoras y el .env.
Dentro del ZIP va MANIFEST.sha256 con la huella de cada archivo.

Uso:  python scripts\\empaquetar.py
Genera dist\\aeroevidencia-local-<versión>.zip y dist\\SHA256SUMS.txt
"""
import hashlib
import zipfile
from datetime import datetime
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
VERSION = "5.4.0"
EXCLUIR_CARPETAS = {".venv", "models", "ov_cache", "logs", "dist", "__pycache__", ".git"}
EXCLUIR_ARCHIVOS = {".env"}


def sha256_bytes(datos):
    return hashlib.sha256(datos).hexdigest()


def archivos():
    for f in sorted(RAIZ.rglob("*")):
        rel = f.relative_to(RAIZ)
        if f.is_file() and not (set(rel.parts) & EXCLUIR_CARPETAS) and f.name not in EXCLUIR_ARCHIVOS:
            yield f, rel.as_posix()


def main():
    dist = RAIZ / "dist"
    dist.mkdir(exist_ok=True)
    nombre = f"aeroevidencia-local-{VERSION}.zip"
    destino = dist / nombre
    manifiesto, total = [], 0
    with zipfile.ZipFile(destino, "w", zipfile.ZIP_DEFLATED) as z:
        for f, rel in archivos():
            datos = f.read_bytes()
            manifiesto.append(f"{sha256_bytes(datos)}  {rel}")
            z.writestr(f"aeroevidencia-local/{rel}", datos)
            total += 1
        z.writestr("aeroevidencia-local/MANIFEST.sha256", "\n".join(manifiesto) + "\n")
    huella = sha256_bytes(destino.read_bytes())
    (dist / "SHA256SUMS.txt").write_text(f"{huella}  {nombre}\n", encoding="utf-8")
    print(f"{nombre}: {total} archivos · {round(destino.stat().st_size / 1024, 1)} KB")
    print(f"SHA-256: {huella}")
    print(f"Comprobación independiente en PowerShell:  Get-FileHash dist\\{nombre} -Algorithm SHA256")
    print(f"Generado {datetime.now().isoformat(timespec='seconds')}")


if __name__ == "__main__":
    main()
