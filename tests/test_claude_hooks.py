"""El hook de protección de Claude Code (.claude/hooks/proteger.py): pide confirmación al editar lo congelado (con la ruta
contra la raíz del repo y sin distinguir mayúsculas), niega Set-Content y Add-Content (y sus alias sc y ac) sobre .py,
.md, .json, .toml y .csv cuando son un comando (no un texto que los menciona), pide confirmación si su destino no se
puede leer y cuando no puede leer el evento, en lugar de dejar pasar en silencio."""

import importlib.util
import json
import subprocess
import sys
from pathlib import Path
from types import ModuleType

import pytest

ROOT = Path(__file__).resolve().parent.parent
HOOK = ROOT / ".claude" / "hooks" / "proteger.py"


def _hook() -> ModuleType:
    spec = importlib.util.spec_from_file_location("proteger", HOOK)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


PROTEGER = _hook()


def _edit(path: str) -> dict[str, object]:
    return {"tool_name": "Edit", "tool_input": {"file_path": path}, "cwd": str(ROOT / "tests")}


def _shell(command: str, tool: str = "PowerShell") -> dict[str, object]:
    return {"tool_name": tool, "tool_input": {"command": command}}


@pytest.mark.parametrize("path", [
    str(ROOT / "examples" / "nsr_10" / "muros" / "voladizo" / "pruebas" / "muro_sismo.json"),
    str(ROOT / "examples" / "etabs" / "zapatas" / "pruebas" / "Joint Reactions - Servicio.xlsx"),
    str(ROOT / "tests" / "fingerprints.json"),
    str(ROOT / "tests" / "oracles" / "mechanics" / "wall_seismic.json"),
    str(ROOT / "Tests" / "Fingerprints.json"),  # Windows abre el mismo archivo
    str(ROOT / "examples" / "nsr_10" / "muros" / "voladizo" / "Pruebas" / "x.json"),
    str(ROOT).lower() + "\\tests\\fingerprints.json",  # otra mayúscula en la unidad y en la raíz
    "tests/fingerprints.json",  # relativa: desde la raíz del repo, aunque el cwd del evento sea tests/
])
def test_frozen_paths_ask(path: str) -> None:
    verdict = PROTEGER.decide(_edit(path), ROOT)
    assert verdict is not None and verdict[0] == "ask"


@pytest.mark.parametrize("path", [
    str(ROOT / "examples" / "nsr_10" / "muros" / "voladizo" / "muro_sismo.json"),  # el ejemplo de iterar
    str(ROOT / "tests" / "oracles" / "derive_wall_seismic.py"),  # el derivador, no el valor de referencia
    str(ROOT / "src" / "structurelab_rc" / "engine.py"),
    str(ROOT.parent / "otro_proyecto" / "tests" / "fingerprints.json"),  # fuera del repo, absoluta en cualquier sistema
])
def test_free_paths_pass(path: str) -> None:
    assert PROTEGER.decide(_edit(path), ROOT) is None


@pytest.mark.parametrize("command", [
    "Set-Content -Path src\\x.py -Value 'a'",
    "Get-Content a.txt | Add-Content docs/decisions.md",
    "add-content -Encoding utf8 data.JSON 'x'",
    "sc x.py 'hola'",  # alias de Set-Content
    "ac README.md 'linea'",  # alias de Add-Content
    "Set-Content -Value ('a|b') -Path x.py",  # una barra dentro del valor
    "sc src/structurelab_rc/data/rebar.csv 'x'",  # datos en CSV
    "sc pyproject.toml 'x'",  # y en TOML
    "powershell -Command \"Set-Content x.py 'a'\"",  # dentro de powershell -Command
    "git status; Set-Content -LiteralPath 'docs\\a b.md' -Value 'x'",  # ruta entre comillas, en la segunda sentencia
    "foreach ($f in $files) { Add-Content x.json 'a' }",  # dentro de un bloque
])
def test_ansi_writers_on_text_files_are_denied(command: str) -> None:
    verdict = PROTEGER.decide(_shell(command), ROOT)
    assert verdict is not None and verdict[0] == "deny"
    assert PROTEGER.decide(_shell(command, "Bash"), ROOT) is not None


@pytest.mark.parametrize("command", [
    "Set-Content -Path notas.txt -Value 'a'",
    "Get-Content -Raw src\\x.py; git status",
    "Set-Content log.txt 'a'; python tests\\x.py",  # el .py es de otro comando
    "sc.exe query spooler",  # no es el alias ni hay un archivo de texto
    "python -m pytest tests/test_claude_hooks.py",
    # el cmdlet solo mencionado en un texto: no es un comando
    "grep -n \"def test\\|Set-Content\\|sc \" tests/test_claude_hooks.py",
    "git commit -m @'\nNo usar Set-Content x.py para escribir\n'@",
    "python - <<'EOF'\nimport os\n# Set-Content x.py\nprint(1)\nEOF\necho listo",
    "echo 'Set-Content x.md'",
    "python -c \"print('sc x.py')\"",
])
def test_other_commands_pass(command: str) -> None:
    assert PROTEGER.decide(_shell(command), ROOT) is None
    assert PROTEGER.decide(_shell(command, "Bash"), ROOT) is None


@pytest.mark.parametrize("command", [
    "Set-Content $f 'a'",
    "Add-Content -Path $(Join-Path src x.py) -Value 'a'",
])
def test_a_writer_to_an_unreadable_target_asks(command: str) -> None:
    """Con el destino en una variable o una expresión no se sabe el archivo: se pide confirmación."""
    verdict = PROTEGER.decide(_shell(command), ROOT)
    assert verdict is not None and verdict[0] == "ask"


def test_unreadable_input_asks() -> None:
    verdict = PROTEGER.decide({"tool_name": "Edit", "tool_input": "x"}, ROOT)
    assert verdict is not None and verdict[0] == "ask"


@pytest.mark.parametrize("stdin", ["{bad", "[1]", ""])
def test_a_failing_hook_asks_instead_of_passing(stdin: str) -> None:
    """Por stdin y stdout, como lo llama Claude Code: con un evento ilegible responde "ask" con el motivo."""
    done = subprocess.run([sys.executable, str(HOOK)], input=stdin, capture_output=True, text=True, encoding="utf-8",
                          check=True, cwd=ROOT)
    answer = json.loads(done.stdout)["hookSpecificOutput"]
    assert answer["permissionDecision"] == "ask" and "falló" in answer["permissionDecisionReason"]
