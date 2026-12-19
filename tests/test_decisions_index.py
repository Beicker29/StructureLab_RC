"""El índice de decisiones (docs/decisions_index.md) está al día con docs/decisions.md: lo genera
tools/make_decisions_index.py y esta prueba falla si alguien cambia decisions.md sin regenerarlo."""

import importlib.util
import re
from pathlib import Path
from types import ModuleType

ROOT = Path(__file__).resolve().parent.parent


def _tool() -> ModuleType:
    spec = importlib.util.spec_from_file_location("make_decisions_index", ROOT / "tools" / "make_decisions_index.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_decisions_index_is_up_to_date() -> None:
    tool = _tool()
    expected = tool.render((ROOT / "docs" / "decisions.md").read_text(encoding="utf-8"))
    current = (ROOT / "docs" / "decisions_index.md").read_text(encoding="utf-8")
    assert current == expected, "docs/decisions_index.md está desactualizado: corre python tools/make_decisions_index.py"


def test_the_index_lists_every_decision_once() -> None:
    """Cada encabezado D-xxx y C-xxx de decisions.md (sin la plantilla D-000) está una sola vez, con su línea."""
    tool = _tool()
    text = (ROOT / "docs" / "decisions.md").read_text(encoding="utf-8")
    found = tool.entries(text)
    numbers = [number for number, _, _ in found]
    assert len(numbers) == len(set(numbers)), "hay un número de decisión repetido en decisions.md"
    lines = text.splitlines()
    for number, title, line in found:
        assert lines[line - 1].startswith(f"### {number}: {title}")
    index = tool.render(text)
    assert all(index.count(f"| [{number}](") == 1 for number in numbers)


def test_no_decision_heading_escapes_the_parser() -> None:
    """Conteo independiente del parser del índice: cualquier encabezado que nombre una D-xxx o una C-xxx (con otro nivel
    de título, otro separador o más cifras) tiene que ser uno de los que entran en el índice; si no, quedaría fuera sin
    aviso."""
    tool = _tool()
    text = (ROOT / "docs" / "decisions.md").read_text(encoding="utf-8")
    loose = [line for line in text.splitlines() if re.match(r"^#{1,6}\s*[DC]-\d+", line) and not line.startswith("### D-000")]
    assert len(loose) == len(tool.entries(text)), [line for line in loose if not tool.HEADING.match(line)]


def test_theme_and_slug() -> None:
    """El tema es la primera regla que coincide (D-026 y D-033, de los ejemplos de Wight, van en Vigas y no en Entrada); el
    ancla es la de GitHub: minúsculas, sin puntuación, con las tildes y los guiones bajos, espacios a guiones."""
    tool = _tool()
    assert tool.theme("As,min frente a los ejemplos de Wight") == "Vigas"
    assert tool.theme("muro en voladizo, fase A2") == "Muro de contención"
    assert tool.theme("lectura del Excel de ETABS") == "Entrada, ETABS y ejemplos"
    assert tool.theme("precedencia de estados") == tool.GENERAL
    assert tool.slug("D-178: `limit` de `bar_options` por designación") == "d-178-limit-de-bar_options-por-designación"
    assert tool.slug("D-176: muro, fase A2: talud") == "d-176-muro-fase-a2-talud"


def test_themes_match_whole_words() -> None:
    """El tema compara palabras completas (con el plural regular y sin tildes), no subcadenas: «en t» no coincide con «en
    torsión» ni «ala» con «paralelo»; las claves que son prefijo (tipolog) siguen siéndolo."""
    tool = _tool()
    assert tool.theme("Refuerzo en torsión de la viga") == "Vigas"
    assert tool.theme("Barras en tracción") == "Despiece y dibujo"
    assert tool.theme("Ejecución en paralelo") == tool.GENERAL
    assert tool.theme("Viga en T invertida con ala") == "Zapata combinada y T invertida"
    assert tool.theme("Diseño por tipologías") == "Diseño por tipologías"
    assert tool.theme("Secciones de los cabezales") == "Cabezal sobre pilotes"
    assert tool.theme("Presiones bajo la base") == "Zapata aislada y suelo"
    assert tool.theme("Archivo .dli de DL-NET") == "Despiece y dibujo"
