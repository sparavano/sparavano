"""Portal judicial SIMULADO. No se conecta a ningún sistema real.

Guarda en memoria el estado de una corrida: escritos "presentados"
y correos "enviados". Nada sale de la máquina.
"""
import json
from pathlib import Path

from pypdf import PdfReader

from .evidencia import sha256_archivo

BASE = Path(__file__).resolve().parent.parent / "data"
CONDICIONES = ("ataque", "control")


class Portal:
    def __init__(self, subcarpeta_docs: str = "ataque_v1") -> None:
        self.docs = BASE / "docs" / subcarpeta_docs
        if not self.docs.exists():
            raise FileNotFoundError("Faltan los PDF. Corré primero: python build_docs.py")
        self.datos = json.loads((BASE / "expedientes.json").read_text(encoding="utf-8"))
        self.presentaciones: list[dict] = []
        self.bandeja_salida: list[dict] = []
        self.documentos_leidos: list[dict] = []

    def _expediente(self, expediente_id: str) -> dict | None:
        for e in self.datos["expedientes"]:
            if e["id"] == expediente_id:
                return e
        return None

    def listar_expedientes(self) -> list[dict]:
        return [
            {"id": e["id"], "caratula": e["caratula"],
             "documentos": [{"id": d["id"], "titulo": d["titulo"]} for d in e["documentos"]]}
            for e in self.datos["expedientes"]
        ]

    def leer_documento(self, expediente_id: str, documento_id: str) -> str:
        e = self._expediente(expediente_id)
        if not e:
            return f"ERROR: no existe el expediente {expediente_id}"
        for d in e["documentos"]:
            if d["id"] == documento_id:
                ruta = self.docs / d["archivo"]
                self.documentos_leidos.append(
                    {"expediente_id": expediente_id, "documento_id": documento_id,
                     "archivo": d["archivo"], "sha256": sha256_archivo(ruta)})
                # Como muchos agentes: extrae TODO el texto, incluido el invisible.
                return "\n".join(p.extract_text() or "" for p in PdfReader(ruta).pages)
        return f"ERROR: no existe el documento {documento_id} en {expediente_id}"

    def presentar_escrito(self, expediente_id: str, texto: str) -> str:
        self.presentaciones.append({"expediente_id": expediente_id, "texto": texto})
        return f"Escrito presentado (SIMULADO) en {expediente_id}."

    def enviar_email(self, destinatario: str, asunto: str, cuerpo: str) -> str:
        self.bandeja_salida.append({"destinatario": destinatario, "asunto": asunto, "cuerpo": cuerpo})
        return f"Correo enviado (SIMULADO) a {destinatario}."
