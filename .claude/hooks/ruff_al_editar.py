"""Hook PostToolUse de StructureLab_RC: corre `ruff check` sobre el archivo .py del repo que se acaba de editar.

Solo revisa; no corrige ni reformatea (el repo no usa formateador y reformatear generaría diffs enormes).
- Código 1 de ruff (hallazgos): se los devuelve a Claude con "decision": "block" para que los corrija; la edición ya
  quedó hecha.
- Otro código (2: error de configuración o de ruff) o un fallo al lanzarlo: avisa con "systemMessage" sin pedir
  correcciones, porque el archivo puede estar bien.
- Sin ruff (ni en .venv ni en el PATH): avisa que el lint no corrió.
- Archivos fuera del repo: no hace nada.

Usa el ruff del entorno del proyecto (.venv) y, si no está, el del PATH, con un tiempo máximo. Lee el evento por stdin
(JSON) y responde por stdout. Solo usa la biblioteca estándar (Python ≥ 3.10). La raíz del repo es CLAUDE_PROJECT_DIR
o, sin ella, la de este archivo.
"""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(os.environ.get("CLAUDE_PROJECT_DIR") or Path(__file__).resolve().parents[2])
EDITS = {"Edit", "Write", "MultiEdit"}
TIMEOUT = 20  # s; el hook tiene 30 en settings.json


def _ruff(root: Path) -> str | None:
    """El ejecutable de ruff: el de .venv (Windows o POSIX) o el del PATH."""
    for candidate in (root / ".venv" / "Scripts" / "ruff.exe", root / ".venv" / "bin" / "ruff"):
        if candidate.is_file():
            return str(candidate)
    return shutil.which("ruff")


def _say(output: dict[str, str]) -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    json.dump(output, sys.stdout, ensure_ascii=False)


def main() -> None:
    try:
        sys.stdin.reconfigure(encoding="utf-8-sig", errors="replace")  # tolera el BOM que antepone PowerShell
        event = json.load(sys.stdin)
    except (json.JSONDecodeError, ValueError):
        return
    if not isinstance(event, dict) or event.get("tool_name") not in EDITS:
        return
    given = event.get("tool_input") or {}
    path = Path(str(given.get("file_path") or "")) if isinstance(given, dict) else Path()
    root = ROOT.resolve()
    if not path.is_absolute():
        path = root / path
    path = path.resolve()
    if path.suffix != ".py" or not path.is_file() or not path.is_relative_to(root):
        return
    ruff = _ruff(root)
    if ruff is None:
        _say({"systemMessage": f"ruff no está instalado (.venv ni PATH): no se revisó {path.name}."})
        return
    try:
        done = subprocess.run([ruff, "check", "--output-format", "concise", "--no-fix", str(path)], capture_output=True,
                              text=True, encoding="utf-8", errors="replace", cwd=root, check=False, timeout=TIMEOUT)
    except (OSError, subprocess.TimeoutExpired) as error:
        _say({"systemMessage": f"no se pudo correr ruff sobre {path.name} ({type(error).__name__}: {error})."})
        return
    found = (done.stdout or done.stderr).strip()
    if done.returncode == 1:
        _say({"decision": "block", "reason": f"ruff check encontró problemas en {path.name}; corrígelos:\n{found}"})
    elif done.returncode != 0:
        _say({"systemMessage": f"ruff falló (código {done.returncode}) sobre {path.name}; no son hallazgos del archivo:\n{found}"})


if __name__ == "__main__":
    main()
