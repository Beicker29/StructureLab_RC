"""Hook PreToolUse de StructureLab_RC: protege lo congelado y evita dañar la codificación.

- Edit, Write, MultiEdit o NotebookEdit sobre lo congelado piden confirmación ("ask"): las copias de `pruebas/`, las
  huellas y los valores de referencia de los oráculos cambian solo con un cambio registrado en docs/decisions.md y
  nunca para hacer pasar un cambio (CLAUDE.md; D-098).
- PowerShell o Bash con Set-Content o Add-Content sobre archivos .py, .md o .json se niegan ("deny"): en Windows
  PowerShell 5.1 escriben con la página de códigos ANSI y dañan los acentos. Se usa la herramienta Edit o Python con
  UTF-8.

Lee el evento por stdin (JSON) y responde por stdout; sin salida, la herramienta sigue su curso normal. Solo usa la
biblioteca estándar, para correr con cualquier Python 3.
"""

import json
import re
import sys
from pathlib import PurePosixPath

FROZEN = (
    re.compile(r"(^|/)examples/.+/pruebas/"),  # copias congeladas de los ejemplos y de los Excel de ETABS
    re.compile(r"(^|/)tests/fingerprints\.json$"),  # huellas
    re.compile(r"(^|/)tests/oracles/.+\.json$"),  # valores de referencia de los oráculos
)
EDITS = {"Edit", "Write", "MultiEdit", "NotebookEdit"}
SHELLS = {"PowerShell", "Bash"}
WRITERS = re.compile(r"\b(Set-Content|Add-Content)\b[^|;\n]*?\.(py|md|json)\b", re.IGNORECASE)


def _relative(path: str, root: str) -> str:
    """La ruta con barras normales y, si está dentro del proyecto, relativa a él."""
    path, root = path.replace("\\", "/"), root.replace("\\", "/").rstrip("/")
    if root and path.lower().startswith(root.lower() + "/"):
        path = path[len(root) + 1 :]
    return str(PurePosixPath(path))


def decide(event: dict) -> tuple[str, str] | None:
    """(decisión, motivo) para el evento, o None si no hay nada que decir."""
    tool, given = event.get("tool_name", ""), event.get("tool_input") or {}
    if tool in EDITS:
        path = given.get("file_path") or given.get("notebook_path") or ""
        relative = _relative(path, event.get("cwd", ""))
        if any(pattern.search(relative) for pattern in FROZEN):
            return "ask", (f"{relative} está congelado: cambia solo con un cambio registrado en docs/decisions.md y nunca "
                           "para hacer pasar un cambio (CLAUDE.md, D-098). ¿Confirmas la edición?")
    if tool in SHELLS:
        match = WRITERS.search(given.get("command", ""))
        if match:
            return "deny", (f"{match.group(1)} sobre un archivo .{match.group(2)} daña los acentos en PowerShell 5.1 "
                            "(escribe en ANSI). Usa la herramienta Edit o Write, o Python leyendo y escribiendo UTF-8.")
    return None


def main() -> None:
    try:
        event = json.load(sys.stdin)
    except json.JSONDecodeError:
        return
    verdict = decide(event)
    if verdict is None:
        return
    decision, reason = verdict
    output = {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": decision,
                                     "permissionDecisionReason": reason}}
    sys.stdout.reconfigure(encoding="utf-8")
    json.dump(output, sys.stdout, ensure_ascii=False)


if __name__ == "__main__":
    main()
