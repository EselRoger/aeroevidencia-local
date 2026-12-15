"""
tamanos.py - Tamano en disco de cada carpeta de modelo (antes y despues de convertir).

Uso:
    python scripts\\tamanos.py models\\qwen3-1.7b-original models\\qwen3-1.7b-int8-ov models\\qwen3-1.7b-int4-ov
Guarda el resultado en resultados/tamanos.json.
"""

import json
import os
import sys


def tamano_mb(carpeta):
    total = 0
    for raiz, _, archivos in os.walk(carpeta):
        # La cache interna de descarga de Hugging Face no es parte del modelo.
        if ".cache" in raiz.split(os.sep):
            continue
        for nombre in archivos:
            total += os.path.getsize(os.path.join(raiz, nombre))
    return round(total / 1024 ** 2, 1)


def main():
    carpetas = sys.argv[1:]
    if not carpetas:
        print(__doc__)
        sys.exit(1)

    resultados = {}
    for c in carpetas:
        resultados[os.path.basename(os.path.normpath(c))] = tamano_mb(c)

    base = next(iter(resultados.values()))
    print(f"{'Carpeta':40} {'MB':>10} {'% del original':>15}")
    for nombre, mb in resultados.items():
        print(f"{nombre:40} {mb:>10} {round(100 * mb / base, 1):>14}%")

    os.makedirs("resultados", exist_ok=True)
    with open(os.path.join("resultados", "tamanos.json"), "w", encoding="utf-8") as f:
        json.dump(resultados, f, ensure_ascii=False, indent=2)
    print("\nGuardado en resultados/tamanos.json")


if __name__ == "__main__":
    main()
