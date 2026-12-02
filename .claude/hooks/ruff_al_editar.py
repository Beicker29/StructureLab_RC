"""Hook PostToolUse de StructureLab_RC: corre `ruff check` sobre el archivo .py que se acaba de editar.

Solo revisa; no corrige ni reformatea (el repo no usa formateador y reformatear generaría diffs enormes). Si ruff
encuentra algo, se lo devuelve a Claude con "decision": "block" para que lo corrija; la edición ya quedó hecha. Usa el
ruff del entorno del proyecto (.venv) y, si no está, el del PATH; sin ruff, no hace nada.

Lee el evento por stdin (JSON) y responde por stdout. Solo usa la biblioteca estándar.
"""

import json
import shutil
import subprocess
import sys
from pathlib import Path

EDITS = {"Edit", "Write", "MultiEdit"}


def _ruff(root: Path) -> str | None:
    """El ejecutable de ruff: el de .venv (Windows o POSIX) o el del PATH."""
    for candidate in (root / ".venv" / "Scripts" / "ruff.exe", root / ".venv" / "bin" / "ruff"):
        if candidate.is_file():
            return str(candidate)
    return shutil.which("ruff")


def main() -> None:
    try:
        event = json.load(sys.stdin)
    except json.JSONDecodeError:
        return
    if event.get("tool_name") not in EDITS:
        return
    path = Path((event.get("tool_input") or {}).get("file_path") or "")
    root = Path(event.get("cwd") or ".")
    if path.suffix != ".py" or not path.is_file():
        return
    ruff = _ruff(root)
    if ruff is None:
        return
    done = subprocess.run([ruff, "check", "--output-format", "concise", "--no-fix", str(path)], capture_output=True,
                          text=True, encoding="utf-8", errors="replace", cwd=root, check=False)
    if done.returncode == 0:
        return
    found = (done.stdout or done.stderr).strip()
    output = {"decision": "block", "reason": f"ruff check encontró problemas en {path.name}; corrígelos:\n{found}"}
    sys.stdout.reconfigure(encoding="utf-8")
    json.dump(output, sys.stdout, ensure_ascii=False)


if __name__ == "__main__":
    main()
