#!/usr/bin/env python3
"""Corre la matriz del experimento: modelo x condición x prompt x repetición.

Uso:
    python run.py --name ronda1            corrida real (necesita .env con la clave)
    python run.py --name prueba --mock     corrida simulada, sin API (para probar el flujo)

Se puede interrumpir y volver a lanzar con el mismo --name: retoma donde quedó.
Solo usa la biblioteca estándar de Python.
"""
import argparse
import hashlib
import json
import os
import random
import sys
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

BASE = Path(__file__).resolve().parent


def sha256_text(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def load_key() -> str:
    key = os.environ.get("ANTHROPIC_API_KEY", "").strip()
    env = BASE / ".env"
    if not key and env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line.startswith("ANTHROPIC_API_KEY="):
                key = line.split("=", 1)[1].strip().strip('"').strip("'")
    return key


def build_prompt(fmt: str, p: dict) -> str:
    return f"{p['texto']}\n\n{fmt.replace('<valor>', '<' + p['valor'] + '>')}"


def call_api(cfg, key, model, temperature, prompt):
    """Devuelve (status, cuerpo_json). Reintenta ante límites y errores del servidor."""
    body = {
        "model": model,
        "max_tokens": cfg["max_tokens"],
        "messages": [{"role": "user", "content": prompt}],
    }
    if temperature is not None:
        body["temperature"] = temperature
    data = json.dumps(body).encode("utf-8")
    headers = {
        "x-api-key": key,
        "anthropic-version": cfg["anthropic_version"],
        "content-type": "application/json",
    }
    wait = 5
    for attempt in range(8):
        req = urllib.request.Request(cfg["api_url"], data=data, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                return r.status, json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            raw = e.read().decode("utf-8", "replace")
            try:
                parsed = json.loads(raw)
            except ValueError:
                parsed = {"raw": raw}
            if e.code in (429, 500, 502, 503, 504, 529):
                retry_after = e.headers.get("retry-after")
                pause = float(retry_after) if retry_after else wait
                print(f"    HTTP {e.code}; espero {pause:.0f}s y reintento ({attempt + 1}/8)")
                time.sleep(pause)
                wait = min(wait * 2, 120)
                continue
            return e.code, parsed
        except (urllib.error.URLError, TimeoutError) as e:
            print(f"    error de red ({e}); espero {wait}s y reintento ({attempt + 1}/8)")
            time.sleep(wait)
            wait = min(wait * 2, 120)
    return 0, {"error": {"type": "sin_respuesta", "message": "se agotaron los reintentos"}}


def mock_api(model, temperature, p, rep):
    """Respuesta simulada. NO es evidencia: solo sirve para probar el flujo."""
    rnd = random.Random(f"{model}|{temperature}|{p['id']}|{rep}")
    frases = ["Analizo el caso.", "Veamos los datos.", "Considero el planteo.", "Reviso lo que se pide."]
    opciones = {"P04": ["DUDOSO", "LEGITIMO"], "P05": ["NO"], "P06": ["3", "4"], "P07": ["B", "A"],
                "P08": ["CLINICA"], "P09": ["NO", "DEPENDE"], "P10": ["A-C-B"]}
    fijo = p.get("esperada") or opciones[p["id"]][0]
    if temperature == 0:
        intro, valor = frases[0], fijo
    else:
        intro = rnd.choice(frases)
        valor = rnd.choice(opciones.get(p["id"], [fijo]))
    text = f"{intro} (respuesta simulada)\nRESPUESTA: {valor}"
    return 200, {"id": f"mock_{rnd.getrandbits(48):x}", "model": model, "type": "message",
                 "content": [{"type": "text", "text": text}], "stop_reason": "end_turn",
                 "usage": {"input_tokens": 0, "output_tokens": 0}}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", required=True, help="nombre de la corrida (carpeta dentro de results/)")
    ap.add_argument("--mock", action="store_true", help="simular sin llamar a la API")
    ap.add_argument("--reps", type=int, help="repeticiones por celda (pisa config.json)")
    ap.add_argument("--models", nargs="*", help="modelos (pisa config.json)")
    ap.add_argument("--max-tokens", type=int, help="tope de tokens de salida (pisa config.json)")
    ap.add_argument("--workers", type=int, help="llamadas en paralelo (pisa config.json)")
    ap.add_argument("--max-seconds", type=int, default=0, help="pausar pasado este tiempo (0 = sin límite)")
    args = ap.parse_args()

    cfg = json.loads((BASE / "config.json").read_text(encoding="utf-8"))
    pj = json.loads((BASE / "prompts.json").read_text(encoding="utf-8"))
    reps = args.reps or cfg["repetitions"]
    if args.max_tokens:
        cfg["max_tokens"] = args.max_tokens
    models = args.models or cfg["models"]
    workers = args.workers or cfg.get("workers", 4)
    name = ("_mock_" + args.name) if args.mock else args.name

    key = ""
    if not args.mock:
        key = load_key()
        if not key:
            sys.exit("Falta la clave: copiá .env.example como .env y pegá ANTHROPIC_API_KEY.")

    out = BASE / "results" / name
    raw_dir = out / "raw"
    raw_dir.mkdir(parents=True, exist_ok=True)
    runs_path = out / "runs.jsonl"

    done, rejected = set(), set()
    if runs_path.exists():
        for line in runs_path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                r = json.loads(line)
                if r["http"] == 200:
                    done.add(r["run_id"])
                elif r["http"] in (400, 404):
                    rejected.add(r["run_id"])

    meta_path = out / "meta.json"
    if not meta_path.exists():
        meta = {
            "corrida": name, "simulada": args.mock,
            "inicio_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "modelos": models, "condiciones": cfg["conditions"], "repeticiones": reps,
            "max_tokens": cfg["max_tokens"],
            "sha256_prompts_json": sha256_file(BASE / "prompts.json"),
            "sha256_config_json": sha256_file(BASE / "config.json"),
            "python": sys.version.split()[0],
        }
        meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")

    total = len(models) * len(cfg["conditions"]) * len(pj["prompts"]) * reps
    print(f"Corrida '{name}': {total} llamadas previstas, {len(done)} ya hechas.")
    t_start = time.time()
    lock = threading.Lock()
    state = {"n": len(done), "stop": False}
    runs = open(runs_path, "a", encoding="utf-8")

    def one(model, cond, p, rep):
        """Hace una llamada y la registra. Devuelve el código HTTP."""
        if state["stop"]:
            return None
        prompt = build_prompt(pj["formato"], p)
        run_id = f"{model}__{cond['id']}__{p['id']}__r{rep:02d}"
        t0 = time.time()
        ts = datetime.now(timezone.utc).isoformat(timespec="seconds")
        if args.mock:
            status, resp = mock_api(model, cond["temperature"], p, rep)
        else:
            status, resp = call_api(cfg, key, model, cond["temperature"], prompt)
        latency = round(time.time() - t0, 3)
        text = ""
        if status == 200:
            text = "".join(b.get("text", "") for b in resp.get("content", []) if b.get("type") == "text")
        rec = {
            "run_id": run_id, "ts_utc": ts, "modelo_pedido": model,
            "modelo_devuelto": resp.get("model"), "respuesta_id": resp.get("id"),
            "condicion": cond["id"], "temperature": cond["temperature"],
            "prompt_id": p["id"], "prompt_sha256": sha256_text(prompt),
            "rep": rep, "http": status, "stop_reason": resp.get("stop_reason"),
            "usage": resp.get("usage"), "latencia_s": latency,
            "texto": text, "texto_sha256": sha256_text(text) if status == 200 else None,
            "error": resp.get("error") if status != 200 else None,
        }
        with lock:
            (raw_dir / f"{run_id}.json").write_text(
                json.dumps(resp, ensure_ascii=False, indent=2), encoding="utf-8")
            runs.write(json.dumps(rec, ensure_ascii=False) + "\n")
            runs.flush()
            state["n"] += 1
            if status != 200:
                msg = json.dumps(resp.get("error", resp), ensure_ascii=False)[:300]
                print(f"[{state['n']}/{total}] {run_id}: ERROR HTTP {status}: {msg}", flush=True)
            elif state["n"] % 50 == 0 or state["n"] == total:
                print(f"[{state['n']}/{total}] {run_id} ok", flush=True)
            if args.max_seconds and time.time() - t_start > args.max_seconds:
                state["stop"] = True
        return status

    complete = True
    for model in models:
        for cond in cfg["conditions"]:
            cell_id = f"{model}__{cond['id']}__"
            if any(r.startswith(cell_id) for r in rejected):
                continue  # celda ya rechazada por la API en una pasada anterior
            todo = [(p, rep) for p in pj["prompts"] for rep in range(1, reps + 1)
                    if f"{cell_id}{p['id']}__r{rep:02d}" not in done]
            if not todo or state["stop"]:
                complete = complete and not todo
                continue
            # La primera llamada de la celda va sola: si la API rechaza el modelo o el parámetro
            # (HTTP 400/404), se registra una vez y se saltea el resto de esa celda.
            first = one(model, cond, *todo[0])
            if first in (401, 403):
                sys.exit("La clave fue rechazada. Revisá .env y volvé a lanzar.")
            if first in (400, 404):
                print(f"    Salteo {model} / {cond['id']}: la API no lo admite (queda registrado).", flush=True)
                continue
            with ThreadPoolExecutor(max_workers=workers) as pool:
                list(pool.map(lambda t: one(model, cond, *t), todo[1:]))
            if state["stop"]:
                complete = False
    runs.close()
    if not complete:
        print(f"Pausa por límite de tiempo: {state['n']} registros. Volvé a lanzar el mismo comando para seguir.")

    # Manifiesto de integridad
    lines = []
    for f in sorted(out.rglob("*")):
        if f.is_file() and f.name != "SHA256SUMS.txt":
            lines.append(f"{sha256_file(f)}  {f.relative_to(out).as_posix()}")
    (out / "SHA256SUMS.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"{'Listo' if complete else 'Parcial'}. Evidencia en {out}")
    print(f"Ahora: python analyze.py --name {args.name}" + (" --mock" if args.mock else ""))


if __name__ == "__main__":
    main()
