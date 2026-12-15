"""verificar_paquete.py - Verifica el paquete ANTES de instalarlo y lo extrae en una carpeta limpia.

Solo usa la biblioteca estándar de Python: se puede correr sin haber instalado nada.
1. Compara el SHA-256 del ZIP con el de SHA256SUMS.txt.
2. Extrae en la carpeta destino (debe no existir o estar vacía).
3. Compara cada archivo extraído con MANIFEST.sha256.
Si algo no coincide, se detiene y no deja el paquete listo para instalar.

Uso:  python scripts\\verificar_paquete.py dist\\aeroevidencia-local-5.4.0.zip dist\\SHA256SUMS.txt C:\\temp\\prueba-limpia
"""
import hashlib
import sys
import zipfile
from pathlib import Path


def sha256(ruta):
    return hashlib.sha256(Path(ruta).read_bytes()).hexdigest()


def main():
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    zip_path, sums_path, destino = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
    esperado = {l.split()[1]: l.split()[0] for l in sums_path.read_text(encoding="utf-8").splitlines() if l.strip()}
    real = sha256(zip_path)
    if esperado.get(zip_path.name) != real:
        sys.exit(f"ALTO: la huella del paquete no coincide.\n  esperada {esperado.get(zip_path.name)}\n  real     {real}")
    print(f"1/3 Huella del paquete correcta: {real}")

    if destino.exists() and any(destino.iterdir()):
        sys.exit(f"ALTO: {destino} no está vacía; usa una carpeta limpia.")
    destino.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path) as z:
        z.extractall(destino)
    print(f"2/3 Extraído en {destino}")

    raiz = destino / "aeroevidencia-local"
    fallas, n = [], 0
    for linea in (raiz / "MANIFEST.sha256").read_text(encoding="utf-8").splitlines():
        if not linea.strip():
            continue
        huella, rel = linea.split("  ", 1)
        n += 1
        if sha256(raiz / rel) != huella:
            fallas.append(rel)
    if fallas:
        sys.exit(f"ALTO: {len(fallas)} archivo(s) no coinciden con el manifiesto: {fallas}")
    print(f"3/3 Los {n} archivos coinciden con MANIFEST.sha256. Paquete verificado: sigue el README desde {raiz}")


if __name__ == "__main__":
    main()
