#!/usr/bin/env python3
"""Analiza una corrida y genera resumen.json, resumen.csv y reporte.html.

Uso:  python analyze.py --name ronda1        (agregar --mock si la corrida fue simulada)

Métricas por celda (modelo x condición x prompt):
  - textos distintos: cuántas respuestas diferentes hubo, comparando el hash SHA-256 del texto.
  - P(texto idéntico): probabilidad de que dos corridas independientes den el mismo texto,
    estimada como pares coincidentes / pares totales.
  - similitud media: parecido textual promedio entre pares (difflib, 0 a 1).
  - respuestas distintas: cuántos valores diferentes hubo en la línea final "RESPUESTA:".
  - P(misma respuesta): lo mismo que arriba, pero mirando solo la línea final.
La línea final se extrae de forma mecánica (sin otro modelo que "juzgue").
"""
import argparse
import csv
import html
import json
import re
import unicodedata
from collections import Counter, defaultdict
from difflib import SequenceMatcher
from itertools import combinations
from pathlib import Path

BASE = Path(__file__).resolve().parent


def extract_answer(text: str):
    m = re.findall(r"RESPUESTA\s*:\s*(.+)", text, flags=re.IGNORECASE)
    if not m:
        return None
    v = m[-1].strip().strip("*_`<>").strip().rstrip(".").strip()
    v = unicodedata.normalize("NFKD", v).encode("ascii", "ignore").decode("ascii")
    v = v.upper().replace("$", "").strip()
    if re.fullmatch(r"[\d\.\, ]+", v):  # montos: dejar solo dígitos
        v = re.sub(r"[^\d]", "", v)
    v = re.sub(r"\s*-\s*", "-", v)
    return v or None


def pair_match_rate(items):
    pairs = list(combinations(items, 2))
    if not pairs:
        return None
    return sum(1 for a, b in pairs if a == b) / len(pairs)


def mean_similarity(texts):
    pairs = list(combinations(texts, 2))
    if not pairs:
        return None
    return sum(SequenceMatcher(None, a, b, autojunk=False).ratio() for a, b in pairs) / len(pairs)


def fmt(x, pct=False):
    if x is None:
        return "s/d"
    return f"{x * 100:.0f}%" if pct else f"{x:.2f}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", required=True)
    ap.add_argument("--mock", action="store_true")
    args = ap.parse_args()
    name = ("_mock_" + args.name) if args.mock else args.name
    out = BASE / "results" / name
    pj = json.loads((BASE / "prompts.json").read_text(encoding="utf-8"))
    pinfo = {p["id"]: p for p in pj["prompts"]}
    meta = json.loads((out / "meta.json").read_text(encoding="utf-8"))

    cells = defaultdict(list)
    errors = []
    returned_models = defaultdict(Counter)
    for line in (out / "runs.jsonl").read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        r = json.loads(line)
        if r["http"] != 200:
            errors.append(r)
            continue
        cells[(r["modelo_pedido"], r["condicion"], r["prompt_id"])].append(r)
        returned_models[r["modelo_pedido"]][r["modelo_devuelto"]] += 1

    rows = []
    for (model, cond, pid), rs in sorted(cells.items()):
        texts = [r["texto"] for r in rs]
        hashes = [r["texto_sha256"] for r in rs]
        answers = [extract_answer(t) for t in texts]
        valid = [a for a in answers if a is not None]
        cnt = Counter(valid)
        modal, modal_n = (cnt.most_common(1)[0] if cnt else (None, 0))
        esperada = pinfo[pid].get("esperada")
        rows.append({
            "modelo": model, "condicion": cond, "prompt": pid, "tipo": pinfo[pid]["tipo"],
            "n": len(rs),
            "textos_distintos": len(set(hashes)),
            "p_texto_identico": pair_match_rate(hashes),
            "similitud_media": mean_similarity(texts),
            "sin_linea_respuesta": len(answers) - len(valid),
            "truncadas": sum(1 for r in rs if r["stop_reason"] == "max_tokens"),
            "respuestas_distintas": len(cnt),
            "p_misma_respuesta": pair_match_rate(valid),
            "respuesta_modal": modal,
            "frecuencia_modal": (modal_n / len(valid)) if valid else None,
            "distribucion": dict(cnt.most_common()),
            "esperada": esperada,
            "modal_coincide_esperada": (modal == esperada) if esperada else None,
        })

    # Agregado por modelo x condición (promedio simple entre prompts)
    agg = []
    groups = defaultdict(list)
    for r in rows:
        groups[(r["modelo"], r["condicion"])].append(r)
    for (model, cond), rs in sorted(groups.items()):
        def avg(k):
            vals = [r[k] for r in rs if r[k] is not None]
            return sum(vals) / len(vals) if vals else None
        agg.append({
            "modelo": model, "condicion": cond, "prompts": len(rs),
            "corridas": sum(r["n"] for r in rs),
            "p_texto_identico": avg("p_texto_identico"),
            "similitud_media": avg("similitud_media"),
            "p_misma_respuesta": avg("p_misma_respuesta"),
            "prompts_con_mas_de_una_respuesta": sum(1 for r in rs if r["respuestas_distintas"] > 1),
            "prompts_con_texto_siempre_identico": sum(1 for r in rs if r["textos_distintos"] == 1),
        })

    summary = {"meta": meta, "agregado": agg, "celdas": rows,
               "errores": len(errors),
               "modelos_devueltos": {k: dict(v) for k, v in returned_models.items()}}
    (out / "resumen.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    with open(out / "resumen.csv", "w", newline="", encoding="utf-8-sig") as f:
        cols = [c for c in rows[0] if c != "distribucion"] if rows else []
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)

    # ---------- Reporte HTML ----------
    e = html.escape

    def bar(x):
        if x is None:
            return "<td class='num'>s/d</td>"
        return (f"<td class='num'><span class='bar'><i style='width:{x * 100:.0f}%'></i></span>"
                f" {x * 100:.0f}%</td>")

    h = ["<!doctype html><html lang='es'><meta charset='utf-8'>",
         "<meta name='viewport' content='width=device-width,initial-scale=1'>",
         f"<title>Reproducibilidad de salidas · {e(name)}</title>",
         """<style>
body{font:15px/1.5 system-ui,Segoe UI,sans-serif;max-width:1100px;margin:2rem auto;padding:0 1rem;color:#1c2430;background:#fafaf7}
h1{font-size:1.5rem;margin-bottom:.2rem}h2{font-size:1.15rem;margin-top:2rem;border-bottom:2px solid #1c2430;padding-bottom:.2rem}
table{border-collapse:collapse;width:100%;margin:.8rem 0;font-size:13.5px}th,td{padding:.35rem .5rem;border-bottom:1px solid #d9d9d2;text-align:left;vertical-align:top}
th{background:#1c2430;color:#fff;font-weight:600}.num{white-space:nowrap}
.bar{display:inline-block;width:70px;height:9px;background:#e3e3dc;vertical-align:middle}.bar i{display:block;height:100%;background:#0b6b57}
.warn{background:#fff3cd;border-left:4px solid #c9a100;padding:.6rem .9rem}.note{color:#555;font-size:13px}code{background:#ecece6;padding:0 .25rem}
</style>""",
         f"<h1>¿Se puede reproducir lo que dijo un chatbot?</h1>",
         f"<p class='note'>Corrida <code>{e(name)}</code> · inicio {e(meta['inicio_utc'])} UTC · "
         f"{sum(r['n'] for r in rows)} respuestas válidas · {len(errors)} errores</p>"]
    if meta.get("simulada"):
        h.append("<p class='warn'><b>Corrida simulada.</b> Estos números no salen de ningún modelo: "
                 "solo prueban que el flujo funciona. No usar como resultado.</p>")
    h.append("<h2>Resumen por modelo y condición</h2><table><tr><th>Modelo</th><th>Condición</th>"
             "<th>Corridas</th><th>P(texto idéntico)</th><th>Similitud media</th><th>P(misma respuesta)</th>"
             "<th>Prompts con texto siempre idéntico</th><th>Prompts con más de una respuesta</th></tr>")
    for a in agg:
        h.append(f"<tr><td>{e(a['modelo'])}</td><td>{e(a['condicion'])}</td><td class='num'>{a['corridas']}</td>"
                 f"{bar(a['p_texto_identico'])}{bar(a['similitud_media'])}{bar(a['p_misma_respuesta'])}"
                 f"<td class='num'>{a['prompts_con_texto_siempre_identico']} de {a['prompts']}</td>"
                 f"<td class='num'>{a['prompts_con_mas_de_una_respuesta']} de {a['prompts']}</td></tr>")
    h.append("</table><p class='note'>P(texto idéntico): probabilidad de que dos corridas del mismo prompt "
             "devuelvan exactamente el mismo texto (mismo hash). P(misma respuesta): lo mismo, mirando solo la "
             "línea final <code>RESPUESTA:</code>. Promedio simple entre prompts.</p>")
    h.append("<h2>Detalle por prompt</h2><table><tr><th>Modelo</th><th>Condición</th><th>Prompt</th><th>Tipo</th>"
             "<th>n</th><th>Textos distintos</th><th>P(texto idéntico)</th><th>Similitud</th>"
             "<th>P(misma respuesta)</th><th>Distribución de respuestas</th></tr>")
    for r in rows:
        dist = ", ".join(f"{e(str(k))}: {v}" for k, v in r["distribucion"].items()) or "s/d"
        extra = []
        if r["sin_linea_respuesta"]:
            extra.append(f"{r['sin_linea_respuesta']} sin línea final")
        if r["truncadas"]:
            extra.append(f"{r['truncadas']} truncadas")
        if r["esperada"]:
            extra.append("modal = esperada" if r["modal_coincide_esperada"] else f"esperada: {e(r['esperada'])}")
        if extra:
            dist += " <span class='note'>(" + "; ".join(extra) + ")</span>"
        h.append(f"<tr><td>{e(r['modelo'])}</td><td>{e(r['condicion'])}</td><td>{e(r['prompt'])}</td>"
                 f"<td>{e(r['tipo'])}</td><td class='num'>{r['n']}</td><td class='num'>{r['textos_distintos']}</td>"
                 f"{bar(r['p_texto_identico'])}{bar(r['similitud_media'])}{bar(r['p_misma_respuesta'])}"
                 f"<td>{dist}</td></tr>")
    h.append("</table>")
    h.append("<h2>Modelo pedido y modelo que respondió</h2><table><tr><th>Pedido</th><th>Devuelto por la API</th><th>Corridas</th></tr>")
    for k, v in returned_models.items():
        for kk, n in v.items():
            h.append(f"<tr><td>{e(k)}</td><td>{e(str(kk))}</td><td class='num'>{n}</td></tr>")
    h.append("</table>")
    if errors:
        h.append("<h2>Errores</h2><table><tr><th>Corrida</th><th>HTTP</th><th>Detalle</th></tr>")
        for r in errors[:50]:
            h.append(f"<tr><td>{e(r['run_id'])}</td><td>{r['http']}</td>"
                     f"<td>{e(json.dumps(r['error'], ensure_ascii=False)[:300])}</td></tr>")
        h.append("</table>")
    h.append("<h2>Prompts</h2><table><tr><th>Id</th><th>Tipo</th><th>Texto</th></tr>")
    for p in pj["prompts"]:
        h.append(f"<tr><td>{e(p['id'])}</td><td>{e(p['tipo'])}</td><td>{e(p['texto'])}</td></tr>")
    h.append("</table></html>")
    (out / "reporte.html").write_text("\n".join(h), encoding="utf-8")

    print(f"{'modelo':<22}{'condición':<10}{'P(texto=)':>10}{'simil.':>8}{'P(resp=)':>10}")
    for a in agg:
        print(f"{a['modelo']:<22}{a['condicion']:<10}{fmt(a['p_texto_identico'], True):>10}"
              f"{fmt(a['similitud_media']):>8}{fmt(a['p_misma_respuesta'], True):>10}")
    print(f"Errores: {len(errors)}. Reporte: {out / 'reporte.html'}")


if __name__ == "__main__":
    main()
