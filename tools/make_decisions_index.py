"""Genera docs/decisions_index.md, el índice de docs/decisions.md: número, título, elemento o tema y línea de cada
decisión (D-xxx) y de cada consulta abierta (C-xxx). No modifica decisions.md.

El elemento o tema se asigna por palabras clave del título, en un orden fijo (la primera regla que coincide), así que es
una guía para buscar, no una clasificación oficial. Se comparan palabras completas, con el plural regular (-s, -es) y
sin tildes; una clave terminada en «*» es un prefijo. El índice es generado: no se edita a mano.

Uso, desde la raíz del repo:
    python tools/make_decisions_index.py           # reescribe el índice
    python tools/make_decisions_index.py --check   # sale con 1 si el índice está desactualizado (a mano o en un CI;
                                                   # tests/test_decisions_index.py compara render() directamente)
"""

import argparse
import re
import sys
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DECISIONS = ROOT / "docs" / "decisions.md"
INDEX = ROOT / "docs" / "decisions_index.md"
HEADING = re.compile(r"^### ((?:D|C)-\d{3}): (.+?)\s*$")

# (tema, palabras clave del título en minúsculas; «*» al final, prefijo): gana la primera que coincide.
THEMES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("Muro de contención", ("muro", "voladizo", "pantalla", "talón", "contención")),
    ("Cabezal sobre pilotes", ("cabezal", "pilote")),
    ("Diseño por tipologías", ("tipolog*",)),
    ("Zapata combinada y T invertida", ("combinada", "t invertida", "en t", "franja", "viga larga")),
    ("Zapata aislada y suelo", ("zapata", "pedestal", "presión", "suelo", "pasiva", "punzonamiento", "pasador", "freático",
                                "medianera")),
    ("Despiece y dibujo", ("despiece", "dxf", "dibujo", "plano", "cartilla", "dl-net", ".dli", "estribo", "gancho", "barra",
                           "marca", "empalme", "svg")),
    ("Memoria y resultados", ("memoria", "capítulo", "reporte", "resultado", "glosario", "pdf")),
    ("Vigas", ("viga", "flexión", "cortante", "torsión", "as,min", "ala", "wight", "εty", "fluencia", "sección")),
    ("Entrada, ETABS y ejemplos", ("etabs", "excel", "entrada", "json", "ejemplo", "carpeta", "plantilla")),
)
GENERAL = "General y arquitectura"


def _plain(text: str) -> str:
    """En minúsculas y sin tildes (la ñ y la ü también pierden la marca; basta para comparar)."""
    return "".join(c for c in unicodedata.normalize("NFD", text.lower()) if not unicodedata.combining(c))


def _pattern(word: str) -> re.Pattern[str]:
    """La clave como palabra completa (no pegada a otra letra o cifra), con el plural -s o -es; con «*», como prefijo."""
    if word.endswith("*"):
        return re.compile(rf"(?<!\w){re.escape(_plain(word[:-1]))}")
    return re.compile(rf"(?<!\w){re.escape(_plain(word))}(?:s|es)?(?!\w)")


_PATTERNS = tuple((name, tuple(_pattern(word) for word in words)) for name, words in THEMES)


def theme(title: str) -> str:
    plain = _plain(title)
    return next((name for name, patterns in _PATTERNS if any(p.search(plain) for p in patterns)), GENERAL)


def slug(title: str) -> str:
    """El ancla que GitHub da a un encabezado: minúsculas, sin puntuación (conserva letras con tilde) y espacios a guiones."""
    text = re.sub(r"[^\w\- ]", "", title.lower().replace("`", ""))
    return text.replace(" ", "-")


def entries(text: str) -> list[tuple[str, str, int]]:
    """(número, título, línea) de cada D-xxx y C-xxx, en el orden del archivo, sin la plantilla D-000."""
    found = []
    for number, line in enumerate(text.splitlines(), 1):
        match = HEADING.match(line)
        if match and match.group(1) != "D-000":
            found.append((match.group(1), match.group(2), number))
    return found


def _row(number: str, title: str, line: int) -> str:
    shown = title.replace("|", "\\|")
    return f"| [{number}](decisions.md#{slug(f'{number}: {title}')}) | {shown} | {theme(title)} | {line} |"


def render(text: str) -> str:
    """El índice completo: las decisiones por número, la lista por tema y las consultas abiertas."""
    found = entries(text)
    decisions = sorted((item for item in found if item[0].startswith("D-")), key=lambda item: item[0])
    queries = [item for item in found if item[0].startswith("C-")]
    lines = [
        "# Índice de decisiones",
        "",
        "Generado por `tools/make_decisions_index.py` a partir de [decisions.md](decisions.md); no se edita a mano. Para",
        "actualizarlo: `python tools/make_decisions_index.py`. El tema sale de palabras clave del título: es una guía para",
        "buscar, no una clasificación oficial. La línea es la del encabezado en decisions.md.",
        "",
        f"{len(decisions)} decisiones y {len(queries)} consultas abiertas.",
        "",
        "## Decisiones por número",
        "",
        "| Decisión | Título | Elemento o tema | Línea |",
        "| --- | --- | --- | --- |",
        *(_row(*item) for item in decisions),
        "",
        "## Decisiones por tema",
        "",
    ]
    names = [name for name, _ in THEMES] + [GENERAL]
    for name in names:
        numbers = [number for number, title, _ in decisions if theme(title) == name]
        if numbers:
            lines.append(f"- **{name}** ({len(numbers)}): {', '.join(numbers)}")
    lines += ["", "## Consultas abiertas", "", "| Consulta | Título | Elemento o tema | Línea |", "| --- | --- | --- | --- |",
              *(_row(*item) for item in queries), ""]
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="no escribe; sale con 1 si el índice está desactualizado")
    args = parser.parse_args()
    expected = render(DECISIONS.read_text(encoding="utf-8"))
    if args.check:
        current = INDEX.read_text(encoding="utf-8") if INDEX.exists() else ""
        if current != expected:
            print("docs/decisions_index.md está desactualizado: corre python tools/make_decisions_index.py", file=sys.stderr)
            return 1
        return 0
    INDEX.write_text(expected, encoding="utf-8", newline="\n")
    print(f"escrito {INDEX.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
