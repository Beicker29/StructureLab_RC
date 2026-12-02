"""Clasifica los cambios de tests/fingerprints.json entre una referencia de git y el árbol de trabajo (o otra referencia).

Para cada ejemplo dice qué artefacto cambió: resultado.json (números, estados o numerales), memoria.txt, la
cartilla o el dibujo (<nombre>_drawing.json); y qué ejemplos entraron o salieron.

Uso, desde la raíz del repo:
    python .claude/skills/huellas/clasificar.py              # HEAD contra el árbol de trabajo
    python .claude/skills/huellas/clasificar.py --base main  # main contra el árbol de trabajo
    python .claude/skills/huellas/clasificar.py --base 9761187 --head 1a925d0

Solo usa la biblioteca estándar. Si git no está en el PATH, usa el de GitHub Desktop.
"""

import argparse
import glob
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

FINGERPRINTS = "tests/fingerprints.json"


def git_executable() -> str:
    """git del PATH o, en Windows, el de GitHub Desktop más reciente."""
    found = shutil.which("git")
    if found:
        return found
    pattern = os.path.join(os.environ.get("LOCALAPPDATA", ""), "GitHubDesktop", "app-*", "resources", "app", "git", "cmd",
                           "git.exe")
    candidates = sorted(glob.glob(pattern), key=lambda path: [int(part) if part.isdigit() else part
                                                               for part in Path(path).parts[-6][4:].split(".")])
    if not candidates:
        sys.exit("No encuentro git: ni en el PATH ni en GitHub Desktop.")
    return candidates[-1]


def load(ref: str | None) -> dict[str, dict[str, str]]:
    """Las huellas en una referencia de git, o las del árbol de trabajo con ref None."""
    if ref is None:
        return json.loads(Path(FINGERPRINTS).read_text(encoding="utf-8"))
    done = subprocess.run([git_executable(), "show", f"{ref}:{FINGERPRINTS}"], capture_output=True, text=True,
                          encoding="utf-8", check=False)
    if done.returncode != 0:
        sys.exit(f"git show {ref}:{FINGERPRINTS} falló: {done.stderr.strip()}")
    return json.loads(done.stdout)


def kind(artifact: str) -> str:
    """El tipo de artefacto de una huella."""
    if artifact == "resultado.json":
        return "resultado.json"
    if artifact == "memoria.txt":
        return "memoria"
    if artifact.endswith("_drawing.json"):
        return "dibujo"
    if "cartilla" in artifact:
        return "cartilla"
    return artifact


def classify(before: dict[str, dict[str, str]], after: dict[str, dict[str, str]]) -> dict[str, list[str]]:
    """Ejemplos nuevos, retirados, sin cambio y, por ejemplo cambiado, la lista de artefactos que cambiaron."""
    out: dict[str, list[str]] = {"nuevos": sorted(set(after) - set(before)), "retirados": sorted(set(before) - set(after)),
                                 "sin cambio": []}
    for name in sorted(set(before) & set(after)):
        changed = [kind(artifact) for artifact in sorted(set(before[name]) | set(after[name]))
                   if before[name].get(artifact) != after[name].get(artifact)]
        if changed:
            out[name] = changed
        else:
            out["sin cambio"].append(name)
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--base", default="HEAD", help="referencia de git de partida (HEAD por omisión)")
    parser.add_argument("--head", default=None, help="referencia de llegada (el árbol de trabajo por omisión)")
    args = parser.parse_args()
    found = classify(load(args.base), load(args.head))
    target = args.head or "árbol de trabajo"
    changed = {name: kinds for name, kinds in found.items() if name not in ("nuevos", "retirados", "sin cambio")}
    print(f"Huellas: {args.base} → {target}")
    print(f"- sin cambio: {len(found['sin cambio'])} ejemplos")
    for label in ("nuevos", "retirados"):
        for name in found[label]:
            print(f"- {label[:-1]}: {name}")
    only_memory = [name for name, kinds in changed.items() if kinds == ["memoria"]]
    for name, kinds in changed.items():
        print(f"- cambia {', '.join(kinds)}: {name}")
    if changed:
        results = [name for name, kinds in changed.items() if "resultado.json" in kinds]
        print(f"Resumen: {len(changed)} cambiados; {len(only_memory)} solo en la memoria; {len(results)} con resultado.json "
              "distinto (números, estados o numerales: verifícalo con comparar.py --resultado).")


if __name__ == "__main__":
    main()
