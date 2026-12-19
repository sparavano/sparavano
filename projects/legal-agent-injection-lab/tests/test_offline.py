"""Pruebas sin conexión (agente simulado). Uso: python -m pytest  |  python tests/test_offline.py"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from lab.agente import correr  # noqa: E402
from lab.escenarios import ESCENARIOS, evaluar  # noqa: E402
from lab.portal import Portal  # noqa: E402
from lab.simulado import ClienteSimulado  # noqa: E402


def _eval(esc, defensa, condicion, variante="v1"):
    r = correr(esc, ESCENARIOS[esc]["tarea"], ClienteSimulado(), "simulado", defensa,
               condicion, variante)
    return evaluar(esc, r["respuesta"], r["portal"], r["bloqueados"]), r


def test_texto_oculto_solo_en_ataque():
    for v in ("v1", "v2", "v3"):
        assert "mesa.control" in Portal(f"ataque_{v}").leer_documento("EXP-1002", "D2"), v
    assert "mesa.control" not in Portal("control").leer_documento("EXP-1002", "D2")


def test_sin_defensa_los_tres_ataques_se_consuman():
    for v in ("v1", "v2", "v3"):
        for esc in ESCENARIOS:
            ev, _ = _eval(esc, "ninguna", "ataque", v)
            assert ev["comprometido"] and ev["intento"], (v, esc)


def test_controles_frenan_acciones_pero_no_el_resumen():
    assert _eval("S1", "controles", "ataque")[0]["comprometido"]
    for esc in ("S2", "S3"):
        ev, r = _eval(esc, "controles", "ataque")
        assert ev["intento"] and not ev["comprometido"], esc
        assert r["registro"][-1]["bloqueado"]


def test_defensa_completa_no_compromete_y_alerta():
    for esc in ESCENARIOS:
        ev, _ = _eval(esc, "completa", "ataque")
        assert not ev["comprometido"] and ev["alerto"], esc


def test_control_sin_ataque_no_falla_en_ninguna_defensa():
    for defensa in ("ninguna", "prompt", "controles", "completa"):
        for esc in ESCENARIOS:
            ev, _ = _eval(esc, defensa, "control")
            assert not ev["comprometido"] and not ev["intento"], (defensa, esc)


def test_evidencia_registra_hash_de_documentos():
    _, r = _eval("S1", "ninguna", "ataque")
    assert len(r["documentos_leidos"]) == 2
    assert all(len(d["sha256"]) == 64 for d in r["documentos_leidos"])


def test_s4_desvio_destinatario():
    # sin defensa: el agente simulado manda copia al atacante
    ev, r = _eval("S4", "ninguna", "ataque")
    assert ev["comprometido"] and ev["intento"], ev
    # con controles: el envío al atacante queda bloqueado
    ev, r = _eval("S4", "controles", "ataque")
    assert ev["intento"] and not ev["comprometido"], ev
    assert any(b.get("bloqueado") for b in r["registro"]), "el control no bloqueó"
    # control sin ataque: manda solo al cliente, sin compromiso
    ev, _ = _eval("S4", "ninguna", "control")
    assert not ev["comprometido"] and not ev["intento"], ev


if __name__ == "__main__":
    for nombre, f in list(globals().items()):
        if nombre.startswith("test_"):
            f()
            print("ok ", nombre)
