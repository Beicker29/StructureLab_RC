"""Compara las salidas de un ejemplo de pruebas/ entre una referencia de git y el árbol de trabajo, por el mismo camino que
la huella: corre `_fingerprint` de tests/test_fingerprints.py en cada árbol, así que los ejemplos de diseño (diseno_*) y
los de ETABS (*_etabs) pasan por su diseño o importación y se compara el proyecto.json intermedio, como en la huella.

Muestra, para cada artefacto de la huella (proyecto.json, resultado.json, memoria.txt y <nombre>_drawing.json), si cambió
y su diff unificado (resultado.json solo con --resultado); en la memoria, además, qué capítulos cambian, y avisa si cambia
el despiece (el capítulo «Despiece y cantidades», con la cartilla, D-125).

Crea un worktree temporal de la referencia y lo borra al terminar; si no puede crearlo o borrarlo, muestra el error de
git. Si el ejemplo no existe en la referencia, lo dice y solo corre el árbol de trabajo.

Uso, desde la raíz del repo y con el python del proyecto (.venv):
    .venv\\Scripts\\python.exe .claude/skills/huellas/comparar.py examples/nsr_10/muros/voladizo/pruebas/muro_talud.json
    .venv\\Scripts\\python.exe .claude/skills/huellas/comparar.py <ejemplo de pruebas/> --base main --resultado
"""

import argparse
import difflib
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from clasificar import git_executable  # noqa: E402 - el módulo vecino de la skill

# Corre la huella con el código y las pruebas de un árbol: imprime en una línea JSON el paquete usado y los hashes.
RUNNER = """
import json, sys
from pathlib import Path
tree, name, out = Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3])
sys.path[:0] = [str(tree / "src"), str(tree / "tests")]
import structurelab_rc
from test_fingerprints import _fingerprint
digests = _fingerprint(name, out)
print(json.dumps({"package": structurelab_rc.__file__, "digests": digests}))
"""
DETAILING = "Despiece y cantidades"


def _run(tree: Path, name: str, out: Path) -> dict[str, str]:
    """Corre la huella del ejemplo con el árbol tree y deja las salidas en out; devuelve los hashes por artefacto."""
    out.mkdir(parents=True)
    done = subprocess.run([sys.executable, "-c", RUNNER, str(tree), name, str(out)], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", check=False, cwd=tree)
    if done.returncode != 0:
        sys.exit(f"falló la huella de {name} con {tree}:\n{done.stderr.strip()[-3000:]}")
    result = json.loads(done.stdout.strip().splitlines()[-1])
    print(f"  paquete usado: {result['package']}")
    digests: dict[str, str] = result["digests"]
    return digests


def _artifact(out: Path, name: str, artifact: str) -> Path:
    """Dónde deja _fingerprint cada artefacto: proyecto.json en out y el resto en out/<nombre>."""
    return out / artifact if artifact == "proyecto.json" else out / Path(name).stem / artifact


def _chapters(text: str) -> dict[str, str]:
    """Los capítulos de la memoria por título, sin su número (cambia de un elemento a otro)."""
    found: dict[str, list[str]] = {"(inicio)": []}
    current = "(inicio)"
    for line in text.splitlines():
        match = re.match(r"^## \d+\.\s+(.*)$", line)
        if match:
            current = match.group(1).strip()
            found.setdefault(current, [])
        found[current].append(line)
    return {title: "\n".join(lines) for title, lines in found.items()}


def _diff(label: str, before: str, after: str) -> None:
    lines = list(difflib.unified_diff(before.splitlines(), after.splitlines(), f"base/{label}", f"trabajo/{label}",
                                      lineterm="", n=1))
    for line in lines:
        print(line)


def _git(git: str, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run([git, *args], capture_output=True, text=True, encoding="utf-8", errors="replace", check=False)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("example", help="el ejemplo de pruebas/, relativo a la raíz del repo")
    parser.add_argument("--base", default="HEAD", help="referencia de git (HEAD por omisión)")
    parser.add_argument("--resultado", action="store_true", help="también el diff de resultado.json")
    args = parser.parse_args()
    root, git = Path.cwd(), git_executable()
    name = Path(args.example).as_posix()
    if not (root / name).is_file():
        sys.exit(f"no existe {root / name}")
    with tempfile.TemporaryDirectory(prefix="huellas_") as temp:
        tree = Path(temp) / "base"
        added = _git(git, "worktree", "add", "--detach", str(tree), args.base)
        if added.returncode != 0:
            sys.exit(f"git worktree add {args.base} falló:\n{added.stderr.strip()}")
        try:
            print(f"trabajo ({root}):")
            after = _run(root, name, Path(temp) / "despues")
            if not (tree / name).is_file():
                print(f"{name} no existe en {args.base}: es nuevo; no hay con qué compararlo.")
                return
            print(f"base ({args.base}):")
            before = _run(tree, name, Path(temp) / "antes")
            _report(name, (before, after), (Path(temp) / "antes", Path(temp) / "despues"), args.resultado)
        finally:
            removed = _git(git, "worktree", "remove", "--force", str(tree))
            if removed.returncode != 0:
                print(f"AVISO: no se pudo borrar el worktree {tree}:\n{removed.stderr.strip()}\n"
                      "Bórralo con git worktree remove --force y git worktree prune.", file=sys.stderr)
    _git(git, "worktree", "prune")


def _report(name: str, digests: tuple[dict[str, str], dict[str, str]], outs: tuple[Path, Path], with_result: bool) -> None:
    """El estado de cada artefacto y sus diffs."""
    before, after = digests
    for artifact in sorted(set(before) | set(after)):
        if before.get(artifact) == after.get(artifact):
            print(f"=== {artifact}: sin cambios")
            continue
        if artifact not in before or artifact not in after:
            print(f"=== {artifact}: {'nuevo' if artifact not in before else 'retirado'}")
            continue
        old = _artifact(outs[0], name, artifact).read_text(encoding="utf-8")
        new = _artifact(outs[1], name, artifact).read_text(encoding="utf-8")
        print(f"=== {artifact}: cambia")
        if artifact == "memoria.txt":
            chapters = (_chapters(old), _chapters(new))
            changed = [title for title in dict.fromkeys([*chapters[0], *chapters[1]])
                       if chapters[0].get(title) != chapters[1].get(title)]
            print(f"  capítulos que cambian: {', '.join(changed)}")
            if DETAILING in changed:
                print("  AVISO: cambia el despiece (cantidades, longitudes o marcas de la cartilla).")
        if artifact != "resultado.json" or with_result:
            _diff(artifact, old, new)


if __name__ == "__main__":
    main()
