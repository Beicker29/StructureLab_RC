"""Hook PreToolUse de StructureLab_RC: protege lo congelado y evita dañar la codificación.

- Edit, Write, MultiEdit o NotebookEdit sobre lo congelado piden confirmación ("ask"): las copias de `pruebas/`, las
  huellas y los valores de referencia de los oráculos cambian solo con un cambio registrado en docs/decisions.md y
  nunca para hacer pasar un cambio (CLAUDE.md; D-098). La ruta se compara contra la raíz del repo y sin distinguir
  mayúsculas (Windows abre el mismo archivo).
- PowerShell o Bash con Set-Content o Add-Content (o sus alias sc y ac) sobre archivos .py, .md, .json, .toml o .csv
  se niegan ("deny"): en Windows PowerShell 5.1 escriben con la página de códigos ANSI y dañan los acentos. Se usa la
  herramienta Edit o Python con UTF-8. El comando se lee por sentencias: el cmdlet cuenta solo como primera palabra de
  una sentencia, fuera de comillas, here-strings y heredocs (un texto que lo menciona, como un mensaje de commit o un
  grep, pasa), y también dentro de powershell -Command. Si su destino es una variable o una expresión ($f, $(...)) y no
  se puede leer, pide confirmación ("ask").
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
SHELL_TOOLS = {"PowerShell", "Bash"}
WRITERS = {"set-content", "add-content", "sc", "ac"}  # los cmdlets que escriben en ANSI en PowerShell 5.1 y sus alias
PROTECTED = re.compile(r"\.(py|md|json|toml|csv)$", re.IGNORECASE)
PATH_PARAMETERS = {"-path", "-literalpath", "-pspath"}
VALUED = {"-value", "-encoding", "-filter", "-include", "-exclude", "-credential", "-stream"}  # parámetros con valor
SHELLS = {"powershell", "powershell.exe", "pwsh", "pwsh.exe"}
COMMAND_PARAMETERS = {"-command", "-c"}
HEREDOC = re.compile(r"<<-?\s*(['\"]?)([\w.-]+)\1")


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


Words = list[tuple[str, bool]]  # las palabras de una sentencia: (texto, si iba entre comillas)


class _Reader:
    """Lee un comando de shell en sentencias (statements), carácter a carácter (ver statements)."""

    def __init__(self, command: str) -> None:
        self.command, self.i = command, 0
        self.out: list[Words] = [[]]
        self.word, self.quoted, self.depth = "", False, 0
        self.heredocs: list[str] = []

    def flush(self) -> None:
        if self.word or self.quoted:
            self.out[-1].append((self.word, self.quoted))
        self.word, self.quoted = "", False

    def herestring(self) -> bool:
        """Un here-string de PowerShell (@' o @" al final de la línea): su texto no entra; termina en '@ o "@."""
        text, i = self.command, self.i
        if not (text[i] == "@" and self.depth == 0 and not self.word and text[i + 1:i + 2] in {"'", '"'}
                and text[i + 2:i + 3] in {"\n", "\r"}):
            return False
        end = text.find("\n" + text[i + 1] + "@", i)
        self.i = len(text) if end < 0 else end + 3
        self.out[-1].append(("", True))
        return True

    def quote(self) -> bool:
        """Un texto entre comillas: es una palabra (o parte de ella), nunca un separador ni un comando."""
        text, i = self.command, self.i
        if text[i] not in {"'", '"'}:
            return False
        end = text.find(text[i], i + 1)
        end = len(text) if end < 0 else end
        if self.depth:
            self.word += text[i:end + 1]
        else:
            self.word += text[i + 1:end]
            self.quoted = True
        self.i = end + 1
        return True

    def heredoc(self) -> bool:
        """El inicio de un heredoc de Bash (<<EOF, <<'EOF', <<-EOF): su cuerpo se salta en el siguiente salto de línea."""
        match = HEREDOC.match(self.command, self.i) if self.depth == 0 else None
        if match is None:
            return False
        self.heredocs.append(match.group(2))
        self.i = match.end()
        return True

    def separator(self) -> bool:
        """;, |, &, saltos de línea, { y } fuera de paréntesis cierran la sentencia; tras un salto de línea, se saltan los
        cuerpos de los heredocs pendientes hasta su delimitador."""
        char = self.command[self.i]
        if self.depth or char not in "\n;|&{}":
            return False
        self.flush()
        if self.out[-1]:
            self.out.append([])
        if char == "\n":
            for delimiter in self.heredocs:
                match = re.compile(rf"^\s*{re.escape(delimiter)}\s*$", re.MULTILINE).search(self.command, self.i + 1)
                self.i = len(self.command) if match is None else match.end()
            self.heredocs = []
        self.i += 1
        return True

    def read(self) -> list[Words]:
        while self.i < len(self.command):
            if self.herestring() or self.quote() or self.heredoc():
                continue
            char = self.command[self.i]
            self.depth += (char == "(") - (char == ")" and self.depth > 0)
            if self.separator():
                continue
            if char.isspace() and self.depth == 0:
                self.flush()
            else:
                self.word += char
            self.i += 1
        self.flush()
        return [statement for statement in self.out if statement]


def statements(command: str) -> list[Words]:
    """Las sentencias del comando como listas de palabras (texto, si iba entre comillas), separadas por ;, |, &&, ||,
    saltos de línea, { y } fuera de comillas y de paréntesis. El texto de los here-strings de PowerShell y de los heredocs
    de Bash no entra: es contenido, no comandos. Un paréntesis agrupa su contenido en una sola palabra."""
    return _Reader(command).read()


def _target(words: Words) -> str | None:
    """El destino de Set-Content/Add-Content: el valor de -Path (o -LiteralPath) o el primer argumento posicional."""
    i = 1
    while i < len(words):
        text, quoted = words[i]
        lowered = text.lower() if not quoted else ""
        if lowered in PATH_PARAMETERS:
            return words[i + 1][0] if i + 1 < len(words) else None
        if lowered.startswith("-") and lowered[1:].isalpha():
            i += 2 if lowered in VALUED else 1
            continue
        return text
    return None


def shell_verdict(command: str) -> tuple[str, str] | None:
    """deny si un Set-Content/Add-Content (o sc/ac) en posición de comando escribe en un archivo protegido; ask si su
    destino es una variable o una expresión; None si no hay nada que decir. Sigue dentro de powershell -Command."""
    for words in statements(command):
        name, quoted = words[0]
        if quoted:
            continue
        lowered = name.lower()
        if lowered in SHELLS:
            for index, (text, _) in enumerate(words[1:], 1):
                if text.lower() in COMMAND_PARAMETERS and index + 1 < len(words):
                    inner = shell_verdict(" ".join(text for text, _ in words[index + 1:]))
                    if inner is not None:
                        return inner
            continue
        if lowered not in WRITERS:
            continue
        target = _target(words)
        if target is None:
            continue
        if target.startswith(("$", "(", "@", "`")):
            return "ask", (f"{name} escribe en {target}, que no se puede leer antes de correrlo; si es un .py, .md, .json, .toml o "
                           ".csv, daña los acentos en PowerShell 5.1 (escribe en ANSI). ¿Confirmas?")
        match = PROTECTED.search(target)
        if match:
            return "deny", (f"{name} sobre un archivo .{match.group(1)} daña los acentos en PowerShell 5.1 (escribe en ANSI). "
                            "Usa la herramienta Edit o Write, o Python leyendo y escribiendo UTF-8.")
    return None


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
    if tool in SHELL_TOOLS:
        return shell_verdict(str(given.get("command", "")))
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
