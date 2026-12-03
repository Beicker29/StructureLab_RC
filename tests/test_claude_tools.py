"""Las funciones puras de la skill /huellas (.claude/skills/huellas/): la clasificación de los cambios de las huellas
(clasificar.py: diseño, resultado.json, memoria con la cartilla y dibujo; nuevos y retirados) y la partición de la memoria
por capítulos con la que comparar.py avisa si cambia el despiece."""

import importlib.util
import sys
from pathlib import Path
from types import ModuleType

ROOT = Path(__file__).resolve().parent.parent
SKILL = ROOT / ".claude" / "skills" / "huellas"


def _load(name: str) -> ModuleType:
    sys.path.insert(0, str(SKILL))  # comparar.py importa a su vecino clasificar.py
    try:
        spec = importlib.util.spec_from_file_location(name, SKILL / f"{name}.py")
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module
    finally:
        sys.path.remove(str(SKILL))


CLASIFICAR, COMPARAR = _load("clasificar"), _load("comparar")


def test_kind_names_each_fingerprint_artifact() -> None:
    assert CLASIFICAR.kind("proyecto.json") == CLASIFICAR.DESIGN
    assert CLASIFICAR.kind("resultado.json") == "resultado.json"
    assert CLASIFICAR.kind("memoria.txt") == CLASIFICAR.MEMORY  # la cartilla va dentro de la memoria (D-125)
    assert CLASIFICAR.kind("muro_sismo_drawing.json") == "dibujo"


def test_classify_separates_new_retired_unchanged_and_changed() -> None:
    before = {"a.json": {"resultado.json": "1", "memoria.txt": "1"},
              "b.json": {"resultado.json": "1", "memoria.txt": "1"},
              "c.json": {"proyecto.json": "1", "resultado.json": "1", "memoria.txt": "1", "c_drawing.json": "1"},
              "viejo.json": {"resultado.json": "1"}}
    after = {"a.json": {"resultado.json": "1", "memoria.txt": "1"},
             "b.json": {"resultado.json": "1", "memoria.txt": "2"},
             "c.json": {"proyecto.json": "2", "resultado.json": "2", "memoria.txt": "1", "c_drawing.json": "2"},
             "nuevo.json": {"resultado.json": "1"}}
    found = CLASIFICAR.classify(before, after)
    assert found["nuevos"] == ["nuevo.json"] and found["retirados"] == ["viejo.json"] and found["sin cambio"] == ["a.json"]
    assert found["b.json"] == [CLASIFICAR.MEMORY]  # solo la memoria
    assert found["c.json"] == ["dibujo", CLASIFICAR.DESIGN, "resultado.json"]  # orden alfabético de los artefactos


def test_chapters_split_the_memory_by_title_without_number() -> None:
    """comparar._chapters: los capítulos «## N. Título» por título, sin el número (cambia de un elemento a otro), con lo
    que hay antes del primero aparte; así comparar.py puede avisar si cambia «Despiece y cantidades»."""
    text = "Encabezado\n## 1. Materiales\nfc = 28\n## 12. Despiece y cantidades\nN.° 5 c/300\n## 13. Notas\nfin"
    chapters = COMPARAR._chapters(text)
    assert list(chapters) == ["(inicio)", "Materiales", COMPARAR.DETAILING, "Notas"]
    assert chapters[COMPARAR.DETAILING] == "## 12. Despiece y cantidades\nN.° 5 c/300"
    renumbered = COMPARAR._chapters(text.replace("## 12.", "## 19."))
    assert renumbered[COMPARAR.DETAILING].splitlines()[1:] == chapters[COMPARAR.DETAILING].splitlines()[1:]
