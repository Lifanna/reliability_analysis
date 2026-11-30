"""Интеграционные тесты API с тестовой БД: миграции, заполнение данными диссертации, сценарии.

По умолчанию — временная БД SQLite в памяти; с переменной окружения TEST_DATABASE_URL — тестовая база PostgreSQL
(она очищается перед тестами).
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.api.main import create_app
from app.config import Settings, get_settings
from app.infrastructure.db.uow import make_engine

DATA = Path(__file__).resolve().parents[3] / "data"


@pytest.fixture(scope="module")
def client() -> Iterator[TestClient]:
    url = os.environ.get("TEST_DATABASE_URL") or get_settings().test_database_url or "sqlite://"
    engine = make_engine(url)
    if url.startswith("postgresql"):
        with engine.begin() as conn:
            conn.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public"))
    st = Settings(database_url=url, data_dir=DATA, frontend_dir=Path("нет"))
    app = create_app(st, engine=engine, sync_jobs=True)
    with TestClient(app) as c:
        yield c


def _ok(r: Any) -> Any:
    assert r.status_code == 200, r.text
    return r.json()


@pytest.fixture(scope="module")
def ids(client: TestClient) -> dict[str, int]:
    projects = _ok(client.get("/api/projects"))
    frag = next(p for p in projects if p["name"].startswith("Фрагмент"))
    sets = {s["name"]: s["id"] for s in _ok(client.get("/api/param-sets"))}
    return {"project": frag["id"], "version": frag["versions"][0]["id"],
            "ch3": sets["Глава 3: выключатели отказывают"]}


def test_health(client: TestClient) -> None:
    assert _ok(client.get("/api/health"))["status"] == "ok"


def test_bootstrap_and_network(client: TestClient, ids: dict[str, int]) -> None:
    projects = _ok(client.get("/api/projects"))
    assert len(projects) == 2
    net = _ok(client.get(f"/api/versions/{ids['version']}/network"))
    assert len(net["elements"]) == 15 and len(net["load_points"]) == 4
    sv = next(s for s in net["switches"] if s["name"] == "СВ-10")
    assert sv["abr"] and not sv["normally_closed"] and sv["lam_per_year"] == pytest.approx(0.01)
    line7 = next(e for e in net["elements"] if e["id"] == 7)
    assert line7["lam_per_year"] == pytest.approx(0.065 * 4.5) and line7["wire"] == "АС-95/16"


def test_param_sets(client: TestClient) -> None:
    d = _ok(client.get("/api/param-sets/dissertation"))
    assert d["is_dissertation"] and d["params"]["u_bus_pu"] == 1.05 and d["params"]["q_bad"] == 0.5
    r = client.put(f"/api/param-sets/{d['id']}", json={"name": "x", "params": {}})
    assert r.status_code == 403  # «значения диссертации» не меняются
    new = _ok(client.post("/api/param-sets", json={"name": "Мой набор", "params": {**d["params"], "t_switch_h": 0.5}}))
    assert new["params"]["t_switch_h"] == 0.5 and not new["is_dissertation"]


def test_positions(client: TestClient, ids: dict[str, int]) -> None:
    v = ids["version"]
    net = _ok(client.get(f"/api/versions/{v}/network"))
    assert not net["layout_saved"]
    auto = {x["id"]: x for x in net["vertices"]}
    assert auto[1]["y"] < auto[2]["y"] < auto[5]["y"] < auto[8]["y"] < auto[10]["y"]  # источник сверху
    assert auto[5]["y"] == auto[6]["y"] and auto[10]["y"] == auto[14]["y"]  # секции и концы фидеров рядом
    _ok(client.put(f"/api/versions/{v}/positions", json=[{"vertex": 8, "x": 10, "y": 20}]))
    net = _ok(client.get(f"/api/versions/{v}/network"))
    v8 = next(x for x in net["vertices"] if x["id"] == 8)
    assert net["layout_saved"] and (v8["x"], v8["y"]) == (10, 20) and v8["kind"] == "load_node"


def test_save_network_version(client: TestClient, ids: dict[str, int]) -> None:
    """Правка данных сети: новая версия, исходная не меняется; ошибка структуры — отказ."""
    v = ids["version"]
    net = _ok(client.get(f"/api/versions/{v}/network"))
    body = {k: net[k] for k in ("name", "source_vertex", "elements", "switches", "load_points", "type_reliability")}
    for e in body["elements"]:
        if e["id"] == 7:
            e["length_km"] = 6.0
    nv = _ok(client.post(f"/api/versions/{v}/network", json={**body, "label": "уч. 7 — 6 км"}))
    assert nv["number"] == 2
    new = _ok(client.get(f"/api/versions/{nv['id']}/network"))
    assert next(e for e in new["elements"] if e["id"] == 7)["lam_per_year"] == pytest.approx(0.065 * 6)
    assert new["layout_saved"]  # расположение перенесено из исходной версии
    old = _ok(client.get(f"/api/versions/{v}/network"))
    assert next(e for e in old["elements"] if e["id"] == 7)["length_km"] == 4.5
    bad = {**body, "source_vertex": 999}
    assert client.post(f"/api/versions/{v}/network", json=bad).status_code == 422


def test_simulation(client: TestClient, ids: dict[str, int]) -> None:
    """Отказ участка [7] 10 января в 18 ч в непогоду: перевод узла 10 недопустим по напряжению."""
    res = _ok(client.post(f"/api/versions/{ids['version']}/simulate",
                          json={"failure": {"kind": "element", "id": 7}, "month": 1, "day": 11, "hour": 18,
                                "bad_weather": True}))
    nodes = {n["node"]: n for n in res["nodes"]}
    assert nodes[8]["category"] == "C3" and nodes[10]["category"] == "C2" and nodes[12]["category"] == "C0"
    assert nodes[10]["transferred"] is False
    steps = {s["key"]: s for s in res["steps"]}
    assert list(steps) == ["normal", "protection", "localization", "transfer", "repair", "restored"]
    names = {s["id"]: s["name"] for s in _ok(client.get(f"/api/versions/{ids['version']}/network"))["switches"]}
    assert [names[i] for i in steps["protection"]["changed"]] == ["Q 5–7"]  # защита отключает Q-10 Ф-1
    assert steps["protection"]["elements"]["7"] == "fault" and steps["protection"]["nodes"]["8"] == "off"
    assert [names[i] for i in steps["localization"]["changed"]] == ["QS 8–9"]
    tr = steps["transfer"]
    assert tr["changed"] == [] and tr["regime"]["violations"] and not tr["regime"]["admissible"]
    assert steps["repair"]["elements"]["7"] == "repair"
    summer = _ok(client.post(f"/api/versions/{ids['version']}/simulate",
                             json={"failure": {"kind": "element", "id": 7}, "month": 7, "day": 1, "hour": 3}))
    assert {n["node"]: n for n in summer["nodes"]}[10]["transferred"] is True
    tr = next(s for s in summer["steps"] if s["key"] == "transfer")
    assert tr["nodes"]["10"] == "reserve" and tr["elements"]["15"] == "reserve" and tr["regime"]["admissible"]
    abr = _ok(client.post(f"/api/versions/{ids['version']}/simulate", json={"failure": {"kind": "element", "id": 3}}))
    s1a = next(s for s in abr["steps"] if s["key"] == "abr")
    assert s1a["nodes"]["8"] == "momentary" and abr["totals"]["momentary_nodes"] == [8, 10]
    r = client.post(f"/api/versions/{ids['version']}/simulate", json={"failure": {"kind": "switch", "id": 10}})
    assert r.status_code == 404  # в главе 2 выключатели не отказывают


def test_indices_and_cache(client: TestClient, ids: dict[str, int]) -> None:
    body = {"kind": "indices", "version_id": ids["version"]}
    run = _ok(client.post("/api/runs", json=body))
    assert run["status"] == "done" and not run["cached"]
    s = run["result"]["system"]
    assert s["U"]["saidi"] == pytest.approx(2.48, abs=0.006) and s["U0"]["saidi"] == pytest.approx(3.16, abs=0.006)
    assert run["result"]["kr_system"] == pytest.approx(0.71, abs=0.006)
    assert any(m["node"] == 10 and m["failure"] == "element:7" for m in run["result"]["transfer_maps"])
    again = _ok(client.post("/api/runs", json=body))
    assert again["cached"] and again["id"] == run["id"]
    tables = _ok(client.get(f"/api/runs/{run['id']}/tables"))
    assert len(tables["system"]) == 3 and len(tables["nodes"]) == 12
    net = _ok(client.get(f"/api/versions/{ids['version']}/network"))
    assert net["version"]["frozen"]  # по версии есть расчёт


def test_k4(client: TestClient, ids: dict[str, int]) -> None:
    run = _ok(client.post("/api/runs", json={"kind": "k4", "version_id": ids["version"],
                                             "options": {"years": [2030], "delta_r": True}}))
    assert run["status"] == "done", run["error"]
    b = run["result"]["base"]["saidi"]
    assert b["mean"] == pytest.approx(2.486, rel=0.02) and b["r"] == pytest.approx(0.228, abs=0.01)
    assert run["result"]["delta_r"][0]["failure"] == "element:11"
    assert [f["year"] for f in run["result"]["forecast"]] == [2025, 2030]


def test_bayes(client: TestClient, ids: dict[str, int]) -> None:
    obs = _ok(client.get(f"/api/projects/{ids['project']}/observations"))[0]
    run = _ok(client.post("/api/runs", json={"kind": "bayes", "version_id": ids["version"], "param_set_id": ids["ch3"],
                                             "options": {"observation_id": obs["id"], "draws": 20}}))
    assert run["status"] == "done", run["error"]
    assert run["result"]["theta"]["lines"] == pytest.approx(0.247, rel=0.02)
    assert run["result"]["k4_plugin"]["r"] == pytest.approx(0.051, abs=0.003)
    g = {x["group"]: x for x in run["result"]["groups"]}
    assert len(g["lines"]["prior_pdf"]) == len(g["lines"]["posterior_hist"]["x"]) == 40
    for name in ("bayes_dists", "bayes_exceedance"):
        r = client.get(f"/api/runs/{run['id']}/figures/{name}.png")
        assert r.status_code == 200 and r.content[:4] == b"\x89PNG"
    import io as _io

    from openpyxl import load_workbook
    wb = load_workbook(_io.BytesIO(client.get(f"/api/report.xlsx?runs={run['id']}").content))
    assert {"Байес — группы", "Байес — К4", "Рисунки"} <= set(wb.sheetnames)


def test_import_files(client: TestClient) -> None:
    d = DATA / "fragment"
    files = [("files", (p.name, p.read_bytes(), "text/csv")) for p in sorted(d.iterdir())
             if p.suffix in (".csv", ".toml")]
    v = _ok(client.post("/api/projects/import", data={"name": "Загруженная сеть"}, files=files))
    net = _ok(client.get(f"/api/versions/{v['id']}/network"))
    assert len(net["switches"]) == 15
    bad = client.post("/api/projects/import", data={"name": "x"}, files=[("files", ("readme.txt", b"1", "text/plain"))])
    assert bad.status_code == 422


def test_not_found(client: TestClient) -> None:
    assert client.get("/api/versions/9999/network").status_code == 404
    assert client.get("/api/runs/9999").status_code == 404


@pytest.mark.slow
def test_measures(client: TestClient, ids: dict[str, int]) -> None:
    theta = {"lines": 0.247, "breakers": 0.900, "trafos": 0.873, "other": 0.919}
    ms = _ok(client.get(f"/api/projects/{ids['project']}/measures"))
    assert [m["code"] for m in ms] == ["M1", "M2", "M3", "M4", "M5", "M6"]
    assert sum(m["cost"] for m in ms) == pytest.approx(122.0)
    run = _ok(client.post("/api/runs", json={"kind": "measures", "version_id": ids["version"],
                                             "param_set_id": ids["ch3"], "theta": theta,
                                             "options": {"programs": [["M1", "M4"]]}}))
    assert run["status"] == "done", run["error"]
    m5 = next(m for m in run["result"]["measures"] if m["codes"] == ["M5"])
    assert m5["d_saidi"] == pytest.approx(0.2417, abs=0.003)
    assert run["result"]["rank_e_r"][0] == "M1"
    assert client.get(f"/api/runs/{run['id']}/figures/measures.png").status_code == 200
    import io as _io

    from openpyxl import load_workbook
    wb = load_workbook(_io.BytesIO(client.get(f"/api/report.xlsx?runs={run['id']}").content))
    assert {"Мероприятия", "Программы мероприятий"} <= set(wb.sheetnames)


def test_export(client: TestClient, ids: dict[str, int]) -> None:
    """Рисунки PNG 300 dpi и отчёт Excel по выполненным расчётам (показатели и К4)."""
    import io

    from openpyxl import load_workbook
    from PIL import Image

    runs = {r["kind"]: r["id"] for r in _ok(client.get(f"/api/runs?version_id={ids['version']}"))
            if r["status"] == "done"}
    for kind, name in (("indices", "node_u"), ("k4", "exceedance"), ("k4", "delta_r"), ("k4", "forecast")):
        r = client.get(f"/api/runs/{runs[kind]}/figures/{name}.png")
        assert r.status_code == 200 and r.headers["content-type"] == "image/png"
        img = Image.open(io.BytesIO(r.content))
        assert round(img.info["dpi"][0]) == 300
    r = client.get(f"/api/runs/{runs['indices']}/figures/transfer_map.png?failure=element:7&node=10")
    assert r.status_code == 200
    assert client.get(f"/api/runs/{runs['indices']}/figures/exceedance.png").status_code == 422
    rep = client.get(f"/api/report.xlsx?runs={runs['indices']},{runs['k4']}")
    assert rep.status_code == 200
    wb = load_workbook(io.BytesIO(rep.content))
    assert {"Параметры", "Показатели узлов", "Показатели сети", "К4", "Вклад ΔR", "Рисунки"} <= set(wb.sheetnames)
    one = client.get(f"/api/report.xlsx?runs={runs['indices']}&table=Показатели сети")
    assert load_workbook(io.BytesIO(one.content)).sheetnames == ["Показатели сети"]
