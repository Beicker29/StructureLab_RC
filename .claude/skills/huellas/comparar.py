"""Compara las salidas de un ejemplo entre una referencia de git y el árbol de trabajo: el diff de la memoria en texto (y,
con --resultado, el de resultado.json).

Crea un worktree temporal de la referencia, corre el ejemplo con el código de cada lado (report_file, la misma ruta
del CLI) y muestra el diff unificado. Siempre borra el worktree, aunque algo falle. El ejemplo es la ruta relativa a la
raíz del repo; si no existe en la referencia, se usa el del árbol de trabajo en los dos lados.

Uso, desde la raíz del repo y con el python del proyecto (.venv):
    .venv\\Scripts\\python.exe .claude/skills/huellas/comparar.py examples/nsr_10/muros/voladizo/pruebas/muro_talud.json
    .venv\\Scripts\\python.exe .claude/skills/huellas/comparar.py <ejemplo> --base main --resultado
"""

import argparse
import difflib
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from clasificar import git_executable  # noqa: E402 - el módulo vecino de la skill

RUNNER = """
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from structurelab_rc.engine import report_file
report_file(Path(sys.argv[2]), Path(sys.argv[3]))
"""


def _run(source: Path, example: Path, out: Path) -> None:
    """Corre el ejemplo con el paquete de source/src y deja las salidas en out."""
    done = subprocess.run([sys.executable, "-c", RUNNER, str(source / "src"), str(example), str(out)], capture_output=True,
                          text=True, encoding="utf-8", errors="replace", check=False)
    if done.returncode != 0:
        sys.exit(f"falló el ejemplo con {source}:\n{done.stderr.strip()[-2000:]}")


def _diff(name: str, before: Path, after: Path, labels: tuple[str, str]) -> int:
    """Imprime el diff unificado de un archivo de salida; devuelve el número de líneas cambiadas."""
    old = before.read_text(encoding="utf-8").splitlines()
    new = after.read_text(encoding="utf-8").splitlines()
    lines = list(difflib.unified_diff(old, new, f"{labels[0]}/{name}", f"{labels[1]}/{name}", lineterm="", n=1))
    print(f"=== {name}: " + ("sin cambios" if not lines else f"{sum(1 for line in lines if line[:1] in '+-') - 2} líneas"))
    for line in lines:
        print(line)
    return len(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("example", help="el ejemplo, relativo a la raíz del repo")
    parser.add_argument("--base", default="HEAD", help="referencia de git (HEAD por omisión)")
    parser.add_argument("--resultado", action="store_true", help="también el diff de resultado.json")
    args = parser.parse_args()
    root, git = Path.cwd(), git_executable()
    current = root / args.example
    if not current.is_file():
        sys.exit(f"no existe {current}")
    with tempfile.TemporaryDirectory(prefix="huellas_") as temp:
        tree = Path(temp) / "base"
        subprocess.run([git, "worktree", "add", "--detach", str(tree), args.base], capture_output=True, check=True)
        try:
            old_example = tree / args.example if (tree / args.example).is_file() else current
            _run(tree, old_example, Path(temp) / "antes")
            _run(root, current, Path(temp) / "despues")
            names = ["memoria.txt", *(["resultado.json"] if args.resultado else [])]
            for name in names:
                _diff(name, Path(temp) / "antes" / name, Path(temp) / "despues" / name, (args.base, "trabajo"))
        finally:
            subprocess.run([git, "worktree", "remove", "--force", str(tree)], capture_output=True, check=False)
            subprocess.run([git, "worktree", "prune"], capture_output=True, check=False)


if __name__ == "__main__":
    main()
