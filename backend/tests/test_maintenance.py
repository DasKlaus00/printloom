"""Wartungszähler."""
import pytest

from app.services import maintenance as m, storage


@pytest.fixture(autouse=True)
def datei(monkeypatch, tmp_path):
    monkeypatch.setattr(m, "PATH", str(tmp_path / "maintenance.json"))


def _eintrag(**kw):
    return {"id": 1, "name": "Arm", "unit": "moves", "every": 10, **kw}


def test_ohne_abstand_wird_nur_gezaehlt():
    assert m.count(moves=4) == [] and m.count(hours=2.5) == []
    v = m.view()
    assert (v["moves"], v["hours"], v["due"]) == (4, 2.5, 0)
    assert [i["left"] for i in v["items"]] == [None, None]


def test_faellig_meldet_genau_einmal_und_nach_der_wartung_von_vorn():
    m.save_items([_eintrag()])
    assert m.count(moves=9) == []
    assert [i["name"] for i in m.count(moves=1)] == ["Arm"]
    assert m.count(moves=1) == [] and m.view()["due"] == 1
    v = m.done(1)
    assert v["due"] == 0 and v["items"][0]["left"] == 10 and v["items"][0]["done_at"] and v["moves"] == 11


def test_neuer_eintrag_beginnt_bei_null_und_alter_behaelt_seinen_stand():
    m.count(moves=100)
    v = m.save_items([_eintrag(every=500), {"name": "Greifer", "unit": "moves", "every": 50}])
    assert [i["used"] for i in v["items"]] == [100, 0]
    v = m.save_items([_eintrag(every=80), {**v["items"][1], "name": "Greifer 2"}])
    assert [(i["name"], i["used"], i["due"]) for i in v["items"]] == [("Arm", 100, True), ("Greifer 2", 0, False)]


def test_andere_einheit_beginnt_neu():
    m.count(moves=100, hours=5)
    assert m.save_items([_eintrag(unit="hours", every=3)])["items"][0]["used"] == 0


@pytest.mark.parametrize("kw", [{"name": " "}, {"name": "x" * 61}, {"unit": "km"}, {"every": 0}, {"every": -1},
                                {"every": float("nan")}, {"every": "7"}, {"every": True}])
def test_unsinn_wird_abgelehnt_und_aendert_nichts(kw):
    m.save_items([_eintrag()])
    with pytest.raises(ValueError):
        m.save_items([_eintrag(**kw)])
    assert m.view()["items"][0]["name"] == "Arm"


def test_kaputte_datei_haelt_nichts_an_und_wird_nicht_ueberschrieben():
    with open(m.PATH, "w") as f:
        f.write("{")
    assert m.count(moves=1) == []
    with pytest.raises(storage.BrokenFile):
        m.save_items([_eintrag()])
    with open(m.PATH) as f:
        assert f.read() == "{"


def test_unbekannter_eintrag():
    with pytest.raises(KeyError):
        m.done(99)
