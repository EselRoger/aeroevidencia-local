"""Sella la política bloqueada: escribe su SHA-256 en config/politica.lock.

Cambiar la política es una decisión de GOBIERNO, no un ajuste: se edita config/politica.json, se revisa el cambio,
se ejecuta este script y el cambio queda en el historial de Git (y en la bitácora, al siguiente arranque).
Uso:  python scripts/sellar_politica.py
"""
import hashlib
from datetime import datetime
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
politica = RAIZ / "config" / "politica.json"
digest = hashlib.sha256(politica.read_bytes()).hexdigest()
(RAIZ / "config" / "politica.lock").write_text(f"{digest}  politica.json  sellada {datetime.now().isoformat(timespec='seconds')}\n",
                                               encoding="utf-8")
print(f"Política sellada: {digest}")
