"""El índice de decisiones (docs/decisions_index.md) está al día con docs/decisions.md: lo genera
tools/make_decisions_index.py y esta prueba falla si alguien cambia decisions.md sin regenerarlo."""

import importlib.util
from pathlib import Path
from types import ModuleType

ROOT = Path(__file__).resolve().parent.parent


def _tool() -> ModuleType:
    spec = importlib.util.spec_from_file_location("make_decisions_index", ROOT / "tools" / "make_decisions_index.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_decisions_index_is_up_to_date() -> None:
    tool = _tool()
    expected = tool.render((ROOT / "docs" / "decisions.md").read_text(encoding="utf-8"))
    current = (ROOT / "docs" / "decisions_index.md").read_text(encoding="utf-8")
    assert current == expected, "docs/decisions_index.md está desactualizado: corre python tools/make_decisions_index.py"


def test_the_index_lists_every_decision_once() -> None:
    """Cada encabezado D-xxx y C-xxx de decisions.md (sin la plantilla D-000) está una sola vez, con su línea."""
    tool = _tool()
    text = (ROOT / "docs" / "decisions.md").read_text(encoding="utf-8")
    found = tool.entries(text)
    numbers = [number for number, _, _ in found]
    assert len(numbers) == len(set(numbers)), "hay un número de decisión repetido en decisions.md"
    lines = text.splitlines()
    for number, title, line in found:
        assert lines[line - 1].startswith(f"### {number}: {title}")
    index = tool.render(text)
    assert all(index.count(f"| [{number}](") == 1 for number in numbers)
