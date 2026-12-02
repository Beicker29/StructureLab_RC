"""Hook PreToolUse de StructureLab_RC: protege lo congelado y evita dañar la codificación.

- Edit, Write, MultiEdit o NotebookEdit sobre lo congelado piden confirmación ("ask"): las copias de `pruebas/`, las
  huellas y los valores de referencia de los oráculos cambian solo con un cambio registrado en docs/decisions.md y
  nunca para hacer pasar un cambio (CLAUDE.md; D-098). La ruta se compara contra la raíz del repo y sin distinguir
  mayúsculas (Windows abre el mismo archivo).
- PowerShell o Bash con Set-Content o Add-Content (o sus alias sc y ac) sobre archivos .py, .md o .json se niegan
  ("deny"): en Windows PowerShell 5.1 escriben con la página de códigos ANSI y dañan los acentos. Se usa la herramienta
  Edit o Python con UTF-8.
- Si el hook no puede leer el evento o falla, pide confirmación con el motivo: nunca deja pasar en silencio.

Lee el evento por stdin (JSON) y responde por stdout; sin salida, la herramienta sigue su curso normal. Solo usa la
biblioteca estándar (Python ≥ 3.10). La raíz del repo es CLAUDE_PROJECT_DIR o, sin ella, la de este archivo.
"""

import json
import os
import re
import sys
from pathlib import Path, PurePosixPath

ROOT = Path(os.environ.get("CLAUDE_PROJECT_DIR") or Path(__file__).resolve().parents[2])
FROZEN = (
    re.compile(r"(^|/)examples/.+/pruebas/", re.IGNORECASE),  # copias congeladas de los ejemplos y de los Excel de ETABS
    re.compile(r"(^|/)tests/fingerprints\.json$", re.IGNORECASE),  # huellas
    re.compile(r"(^|/)tests/oracles/.+\.json$", re.IGNORECASE),  # valores de referencia de los oráculos
)
EDITS = {"Edit", "Write", "MultiEdit", "NotebookEdit"}
SHELLS = {"PowerShell", "Bash"}
# El cmdlet (o su alias) y un archivo .py, .md o .json antes del siguiente comando (; o salto de línea).
WRITERS = re.compile(r"(?<![\w-])(Set-Content|Add-Content|sc|ac)(?![\w-])[^;\n]*?\.(py|md|json)\b", re.IGNORECASE)


def _relative(path: str, root: Path) -> str | None:
    """La ruta relativa a la raíz del repo, con barras normales (sin distinguir mayúsculas), o None si está fuera del
    repo. Una ruta relativa se toma desde la raíz del repo."""
    candidate = Path(path)
    if not candidate.is_absolute():
        candidate = root / candidate
    text, base = str(candidate).replace("\\", "/"), str(root).replace("\\", "/").rstrip("/")
    if not text.lower().startswith(base.lower() + "/"):
        return None
    return str(PurePosixPath(text[len(base) + 1 :]))


def decide(event: dict, root: Path = ROOT) -> tuple[str, str] | None:
    """(decisión, motivo) para el evento, o None si no hay nada que decir."""
    tool, given = event.get("tool_name", ""), event.get("tool_input") or {}
    if not isinstance(given, dict):
        return "ask", f"el hook de protección no entiende la entrada de {tool or 'la herramienta'}; revisa antes de seguir."
    if tool in EDITS:
        path = given.get("file_path") or given.get("notebook_path") or ""
        relative = _relative(str(path), root)
        if relative is not None and any(pattern.search(relative) for pattern in FROZEN):
            return "ask", (f"{relative} está congelado: cambia solo con un cambio registrado en docs/decisions.md y nunca "
                           "para hacer pasar un cambio (CLAUDE.md, D-098). ¿Confirmas la edición?")
    if tool in SHELLS:
        match = WRITERS.search(str(given.get("command", "")))
        if match:
            return "deny", (f"{match.group(1)} sobre un archivo .{match.group(2)} daña los acentos en PowerShell 5.1 "
                            "(escribe en ANSI). Usa la herramienta Edit o Write, o Python leyendo y escribiendo UTF-8.")
    return None


def _answer(decision: str, reason: str) -> None:
    output = {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": decision,
                                     "permissionDecisionReason": reason}}
    sys.stdout.reconfigure(encoding="utf-8")
    json.dump(output, sys.stdout, ensure_ascii=False)


def main() -> None:
    try:
        sys.stdin.reconfigure(encoding="utf-8-sig", errors="replace")  # tolera el BOM que antepone PowerShell
        event = json.load(sys.stdin)
        if not isinstance(event, dict):
            raise ValueError("el evento no es un objeto JSON")
        verdict = decide(event)
    except Exception as error:  # noqa: BLE001 - un hook que falla pide confirmación en lugar de dejar pasar
        _answer("ask", f"el hook de protección falló ({type(error).__name__}: {error}); revisa la acción antes de seguir.")
        return
    if verdict is not None:
        _answer(*verdict)


if __name__ == "__main__":
    main()
