"""Traducciones al protocolo de Creality y, si la K2 está en la red, lecturas reales.

Aquí no hay NADA que mueva la impresora: ni subir, ni imprimir, ni pausar.
"""
import pytest

import impresora as imp


def test_id_extrusor_como_creality_print():
    assert [imp.id_extrusor(e) for e in (1, 2, 4, 5, 16)] == ["T1A", "T1B", "T1D", "T2A", "T4D"]


@pytest.mark.parametrize("texto,esperado", [("1A", (1, 0)), ("1d", (1, 3)), ("T2C", (2, 2)), ("b", (1, 1))])
def test_ranuras(texto, esperado):
    assert imp.ranura_a_indices(texto) == esperado


@pytest.mark.parametrize("malo", ["1E", "A1", "", "12"])
def test_ranuras_malas(malo):
    with pytest.raises(imp.ErrorImpresora):
        imp.ranura_a_indices(malo)


def test_mapeo_legible():
    assert imp._mapeo_legible({"id": "T1A", "boxId": 1, "materialId": 3}) == {"extruder": 1, "slot": "1D"}
    assert imp._mapeo_legible({"id": "T2B", "boxId": 2, "materialId": 0}) == {"extruder": 6, "slot": "2A"}


def test_modelos_incluyen_familia_k2_y_k1():
    assert imp.MODELOS["F021"] == ("Creality K2", (260, 260, 260))
    assert imp.MODELOS["F012"][1] == (300, 300, 300)
    assert imp.MODELOS["CR-K1"][0] == "Creality K1"
    assert imp.MODELOS["K1C"][1][:2] == (220, 220)


def test_color_de_creality():
    assert imp._color("#0ffffff") == "#FFFFFF"
    assert imp._color("#0ba552a") == "#BA552A"
    assert imp._color(None) is None


try:
    K2 = imp.Impresora.detectar()
except imp.ErrorImpresora:
    K2 = None
en_red = pytest.mark.skipif(K2 is None, reason="la K2 no está en la red")


@en_red
def test_estado_real():
    e = K2.estado()
    assert e["klipper"] in ("ready", "startup", "shutdown", "error")
    assert e["state"] in ("standby", "printing", "paused", "complete", "cancelled", "error")


@en_red
def test_cfs_real():
    c = K2.cfs()
    assert [r["slot"] for r in c["slots"]][:4] == ["1A", "1B", "1C", "1D"]


@en_red
def test_archivos_real():
    assert isinstance(K2.archivos(limite=2), list)


@en_red
def test_dir_gcodes_lo_dice_moonraker():
    assert K2.dir_gcodes.endswith("/printer_data/gcodes")


def _k2_falsa(monkeypatch, respuesta, estados, objetivos_despues):
    """Impresora sin red: _ws devuelve `respuesta`, print_stats va dando `estados`."""
    k = imp.Impresora("192.0.2.1")
    k._dir_gcodes = "/mnt/UDISK/printer_data/gcodes"
    estados = iter(estados)
    objetivos = iter([{"target": 0}, objetivos_despues])

    def consultar(*objetos):
        if objetos == ("print_stats",):
            return {"print_stats": next(estados, {"state": "standby", "filename": None})}
        t = next(objetivos)
        return {"extruder": t, "heater_bed": t}

    monkeypatch.setattr(k, "consultar", consultar)
    monkeypatch.setattr(k, "_ws", lambda mensajes, esperar=3.0, hasta=None: respuesta)
    monkeypatch.setattr(imp.time, "sleep", lambda s: None)
    return k


def test_imprimir_k2_preparando_cuenta_como_arrancada(monkeypatch):
    # Lo que contestó una K2 Plus de verdad: print_stats sigue en standby durante el preprint.
    respuesta = {"err": {"errcode": 0, "key": 0}, "deviceState": 1,
                 "printFileName": "/mnt/UDISK/printer_data/gcodes/pieza.gcode"}
    k = _k2_falsa(monkeypatch, respuesta, [], {"target": 170})
    r = k.imprimir("pieza.gcode", None)
    assert r["started"] is True and r["phase"] == "preparing"


def test_imprimir_solo_calentando_cuenta_como_arrancada(monkeypatch):
    k = _k2_falsa(monkeypatch, {}, [], {"target": 70})
    assert k.imprimir("pieza.gcode", None)["phase"] == "preparing"


def test_imprimir_printing(monkeypatch):
    k = _k2_falsa(monkeypatch, {}, [{"state": "printing", "filename": "pieza.gcode"}], {"target": 0})
    r = k.imprimir("pieza.gcode", None)
    assert r["started"] is True and r["phase"] == "printing"


def test_imprimir_sin_senales_no_arranca(monkeypatch):
    respuesta = {"err": {"errcode": 1}, "printFileName": ""}
    k = _k2_falsa(monkeypatch, respuesta, [], {"target": 0})
    r = k.imprimir("pieza.gcode", None)
    assert r["started"] is False and r["phase"] is None
