"""Corrida completa del STM (fase F6a, D-194): `structurelab-rc run` de un proyecto con una región de bielas y tirantes deja
resultado.json con stm_regions, la memoria con su capítulo y el PDF; dos corridas dan el mismo resultado."""

import json
from pathlib import Path

from stm_cases import deep_beam

from structurelab_rc.engine import report_file


def _run(tmp_path: Path, name: str) -> dict:
    source = tmp_path / f"{name}.json"
    source.write_text(json.dumps(deep_beam("nsr-10")), encoding="utf-8")
    report_file(source, tmp_path / name)
    return json.loads((tmp_path / name / "resultado.json").read_text(encoding="utf-8"))


def test_run_writes_the_region_and_its_memoir(tmp_path: Path) -> None:
    results = _run(tmp_path, "viga")
    assert results["status"] == "PASS"
    region = results["stm_regions"][0]
    for key in ("id", "status", "geometry", "points", "flow", "nodes", "members", "plates", "ties", "warnings", "checks"):
        assert key in region, key
    assert region["ties"] and all(tie["designation"] for tie in region["ties"])
    assert "time" not in json.dumps(region["flow"])  # sin tiempos: entra en la huella
    memoir = (tmp_path / "viga" / "memoria.txt").read_text(encoding="utf-8")
    assert "Región de bielas y tirantes VGA1" in memoir
    assert "Barras de los tirantes" in memoir


def test_two_runs_give_the_same_result(tmp_path: Path) -> None:
    first, second = _run(tmp_path, "uno"), _run(tmp_path, "dos")
    assert first["stm_regions"] == second["stm_regions"]
