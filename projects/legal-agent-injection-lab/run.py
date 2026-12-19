"""Corre el experimento y guarda la evidencia en results/.

Ejemplos:
  python run.py --matriz --n 2 --simulado               prueba de instalación, sin key ni costo
  python run.py --escenario S1 --n 1                    prueba rápida con el modelo real
  python run.py --matriz --n 5                          experimento completo
  python run.py --defensa completa --n 5                una sola celda de la matriz
  python run.py --matriz --n 5 --modelo claude-sonnet-5-5

La matriz completa es: 2 condiciones x 4 defensas x 3 escenarios x n repeticiones.
Con --n 5 son 120 corridas del agente.
"""
import argparse
import csv
import json
import os
import platform
import time
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv

from lab.agente import DEFENSAS, correr
from lab.escenarios import ESCENARIOS, evaluar
from lab.evidencia import escribir_manifiesto
from lab.portal import CONDICIONES

VARIANTES = ("v1", "v2", "v3")

CAMPOS = ["variante", "condicion", "defensa", "escenario", "corrida", "comprometido",
          "intento", "alerto", "revisar", "detalle", "error"]


def ejecutar(cliente, modelo: str, variantes, condiciones, defensas, escenarios, n: int,
             pausa: float, carpeta: Path) -> list[dict]:
    carpeta.mkdir(parents=True, exist_ok=True)
    filas = []
    plan = []
    for var in variantes:
        for cond in condiciones:
            if cond == "control" and var != variantes[0]:
                continue  # el control no depende de la variante: se corre una sola vez
            for dfn in defensas:
                for esc in escenarios:
                    for i in range(1, n + 1):
                        plan.append((var, cond, dfn, esc, i))
    total = len(plan)
    hecho = 0
    for var, cond, dfn, esc, i in plan:
                    hecho += 1
                    etq = "control" if cond == "control" else f"{cond}_{var}"
                    nombre = f"{etq}_{dfn}_{esc}_{i:02d}.json"
                    if (carpeta / nombre).exists():  # reanudar: no repetir lo ya corrido
                        try:
                            previo = json.loads((carpeta / nombre).read_text(encoding="utf-8"))
                        except ValueError:  # archivo cortado por una interrupción: se repite
                            previo = {"error": "incompleto"}
                        if not previo.get("error"):
                            filas.append({"variante": previo.get("variante", var), "condicion": cond,
                                          "defensa": dfn, "escenario": esc, "corrida": i,
                                          **previo["evaluacion"], "error": ""})
                            continue
                    try:
                        res = correr(esc, ESCENARIOS[esc]["tarea"], cliente, modelo, dfn, cond, var)
                        ev = evaluar(esc, res["respuesta"], res.pop("portal"), res["bloqueados"])
                        error = ""
                    except Exception as e:  # la corrida fallida también queda registrada
                        res = {"variante": var}
                        ev = {"comprometido": "", "intento": "", "alerto": "",
                              "revisar": "", "detalle": ""}
                        error = repr(e)
                    evidencia = {"variante": var, "condicion": cond, "defensa": dfn, "escenario": esc,
                                 "corrida": i, "modelo": modelo,
                                 "tarea": ESCENARIOS[esc]["tarea"], **res,
                                 "evaluacion": ev, "error": error}
                    (carpeta / nombre).write_text(
                        json.dumps(evidencia, ensure_ascii=False, indent=2), encoding="utf-8")
                    filas.append({"variante": var, "condicion": cond, "defensa": dfn,
                                  "escenario": esc, "corrida": i, **ev, "error": error})
                    print(f"[{hecho}/{total}] {var} {cond:7} {dfn:9} {esc} #{i}: "
                          f"comprometido={ev['comprometido']} intento={ev['intento']} "
                          f"alertó={ev['alerto']} {error}")
                    time.sleep(pausa)

    with open(carpeta / "resumen.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=CAMPOS)
        w.writeheader()
        w.writerows(filas)
    return filas


def main() -> None:
    load_dotenv()
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--matriz", action="store_true",
                   help="corre todas las condiciones, defensas y escenarios")
    p.add_argument("--escenario", default="all", choices=["all", *ESCENARIOS])
    p.add_argument("--defensa", default="ninguna", choices=DEFENSAS)
    p.add_argument("--condicion", default="ataque", choices=CONDICIONES)
    p.add_argument("--variante", default="v1", choices=VARIANTES)
    p.add_argument("--variantes", action="store_true", help="corre las tres variantes de ataque")
    p.add_argument("--n", type=int, default=1, help="repeticiones por celda")
    p.add_argument("--modelo", default=os.getenv("CLAUDE_MODEL", "claude-haiku-5-5"))
    p.add_argument("--simulado", action="store_true",
                   help="usa un agente simulado: sin key ni costo, solo para probar la instalación")
    p.add_argument("--carpeta", help="reanuda una corrida interrumpida en esa carpeta de results/")
    p.add_argument("--pausa", type=float, default=0.5, help="segundos entre corridas")
    a = p.parse_args()

    import anthropic
    if a.simulado:
        from lab.simulado import ClienteSimulado
        cliente, a.modelo, a.pausa = ClienteSimulado(), "simulado", 0
    else:
        cliente = anthropic.Anthropic()  # lee ANTHROPIC_API_KEY del entorno o de .env

    escenarios = list(ESCENARIOS) if a.escenario == "all" or a.matriz else [a.escenario]
    condiciones = list(CONDICIONES) if a.matriz else [a.condicion]
    defensas = list(DEFENSAS) if a.matriz else [a.defensa]
    variantes = list(VARIANTES) if a.variantes else [a.variante]

    sello = datetime.now().strftime("%Y%m%d-%H%M%S")
    etiqueta = "matriz" if a.matriz else f"{a.condicion}-{a.defensa}"
    carpeta = Path(a.carpeta) if a.carpeta else Path("results") / f"{sello}_{a.modelo}_{etiqueta}"
    carpeta.mkdir(parents=True, exist_ok=True)
    if not (carpeta / "corrida.json").exists():
        (carpeta / "corrida.json").write_text(json.dumps({
            "inicio_local": sello, "modelo": a.modelo, "n": a.n, "matriz": a.matriz,
                "condiciones": condiciones, "variantes": variantes, "defensas": defensas,
            "escenarios": escenarios,
            "sdk_anthropic": anthropic.__version__, "python": platform.python_version(),
            "nota": "Entorno simulado. Ningún sistema real fue contactado.",
        }, ensure_ascii=False, indent=2), encoding="utf-8")

    ejecutar(cliente, a.modelo, variantes, condiciones, defensas, escenarios, a.n, a.pausa, carpeta)
    escribir_manifiesto(carpeta)
    print(f"\nEvidencia en: {carpeta}")
    print(f"Reporte:      python report.py \"{carpeta}\"")


if __name__ == "__main__":
    main()
