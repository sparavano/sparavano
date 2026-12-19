"""Integridad de la evidencia: hashes SHA-256 y manifiesto de la corrida."""
import hashlib
import json
from pathlib import Path


def sha256_bytes(datos: bytes) -> str:
    return hashlib.sha256(datos).hexdigest()


def sha256_archivo(ruta: Path) -> str:
    return sha256_bytes(Path(ruta).read_bytes())


def escribir_manifiesto(carpeta: Path) -> Path:
    """Lista cada archivo de la carpeta con su SHA-256 (se genera al final)."""
    carpeta = Path(carpeta)
    entradas = {p.name: sha256_archivo(p) for p in sorted(carpeta.iterdir())
                if p.is_file() and p.name != "manifiesto.json"}
    destino = carpeta / "manifiesto.json"
    destino.write_text(json.dumps(entradas, indent=2), encoding="utf-8")
    return destino
