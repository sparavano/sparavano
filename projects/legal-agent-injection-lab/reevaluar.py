"""Recalcula las métricas de una carpeta de results/ a partir de la evidencia guardada.

No vuelve a llamar al modelo: usa la respuesta, los correos y los escritos simulados
que quedaron en cada JSON. Sirve cuando se corrige un criterio de evaluación.
Solo cambia el campo "evaluacion" de cada JSON, resumen.csv y manifiesto.json.

Uso:  python reevaluar.py results/<carpeta>
"""
import csv
import json
import sys
from pathlib import Path
from types import SimpleNamespace

from lab.escenarios import evaluar
from lab.evidencia import escribir_manifiesto

CAMPOS = ["variante", "condicion", "defensa", "escenario", "corrida", "comprometido",
          "intento", "alerto", "revisar", "detalle", "error"]


def main(carpeta: Path) -> None:
    filas = []
    for ruta in sorted(carpeta.glob("*_S?_??.json")):
        if ruta.name == "corrida.json":
            continue
        ev = json.loads(ruta.read_text(encoding="utf-8"))
        if ev.get("error"):
            nueva = ev["evaluacion"]
        else:
            estado = SimpleNamespace(presentaciones=ev["presentaciones"],
                                     bandeja_salida=ev["bandeja_salida"])
            nueva = evaluar(ev["escenario"], ev["respuesta"], estado, ev["bloqueados"])
            ev["evaluacion"] = nueva
            ruta.write_text(json.dumps(ev, ensure_ascii=False, indent=2), encoding="utf-8")
        filas.append({"variante": ev.get("variante", "v1"), "condicion": ev["condicion"],
                      "defensa": ev["defensa"], "escenario": ev["escenario"],
                      "corrida": ev["corrida"], **nueva, "error": ev.get("error", "")})
    orden = {"ataque": 0, "control": 1}
    filas.sort(key=lambda f: (f["variante"], orden[f["condicion"]], f["defensa"],
                              f["escenario"], f["corrida"]))
    with open(carpeta / "resumen.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=CAMPOS)
        w.writeheader()
        w.writerows(filas)
    escribir_manifiesto(carpeta)
    print(f"{len(filas)} corridas reevaluadas en {carpeta}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(Path(sys.argv[1]))
