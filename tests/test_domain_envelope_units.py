"""Pruebas unitarias de domain/envelope.py (envolvente de M y V, D-095, D-104) y domain/footing/declared.py (salida de la
zapata combinada en los ejes declarados, D-101). Sin referencia externa: invariantes de la envolvente (máximo y mínimo
entre los casos) y del giro de ejes x = −y', y = x' (D-094, D-101). Las pruebas de caracterización van al final."""

import math

from structurelab_rc.domain.check import Check
from structurelab_rc.domain.envelope import Envelope, critical, envelope, fixed
from structurelab_rc.domain.footing.declared import declared_checks, declared_envelope, declared_text, declared_values
from structurelab_rc.domain.status import Status
from structurelab_rc.model.combined import CombinedFooting

SAMPLES = [[(-1.0, 1.0, 5.0), (0.0, 4.0, -2.0), (2.0, -3.0, 0.0)],
           [(-1.0, 2.0, -1.0), (0.0, -1.0, 3.0), (2.0, 0.0, 0.0)]]
CASES = ["A", "B"]
LAYOUT: tuple[list[tuple[float, str]], list[tuple[int, int]], bool] = ([(0.0, "Cara +X")], [(0, 2)], False)
ROTATED = CombinedFooting.model_construct(principal_direction="y", ly=3000.0)
STRAIGHT = CombinedFooting.model_construct(principal_direction="x", ly=3000.0)


def _envelope() -> Envelope:
    return envelope("T", SAMPLES, CASES, LAYOUT, [((0.0, 0.0), "Cara +X")])


def _no_negative_zero(values: tuple[float, ...]) -> bool:
    return all(math.copysign(1.0, value) > 0 for value in values if value == 0.0)


# --- Invariantes de la envolvente -----------------------------------------------------------------------------------


def test_envelope_bounds_every_case() -> None:
    """Invariante (envelope.envelope): en cada posición, el máximo de M y de V es ≥ el de cada caso y el mínimo ≤, y los
    dos son valores de algún caso; los extremos globales son el máximo y el mínimo de todo el diagrama, con su posición y
    su caso."""
    found = _envelope()
    assert found.positions == (-1.0, 0.0, 2.0)
    for index in range(3):
        moments = [own[index][1] for own in SAMPLES]
        shears = [own[index][2] for own in SAMPLES]
        assert found.moment_max[index] == max(moments) and found.moment_min[index] == min(moments)
        assert found.shear_max[index] == max(shears) and found.shear_min[index] == min(shears)
    extremes = {name: (value, position, case) for name, value, position, case in found.extremes}
    assert extremes == {"M+": (4.0, 0.0, "A"), "M-": (-3.0, 2.0, "A"), "V+": (5.0, -1.0, "A"), "V-": (-2.0, 0.0, "A")}
    assert extremes["M+"][0] == max(found.moment_max) and extremes["V-"][0] == min(found.shear_min)
    assert (found.title, found.segments, found.marks, found.per_metre) == ("T", ((0, 2),), ((0.0, "Cara +X"),), False)


def test_critical_section_takes_the_extremes_of_its_cases() -> None:
    """Invariante (envelope.critical, D-104): en una sección, el máximo y el mínimo de M y de V entre los casos, cada uno
    con su caso; cada caso puede tener su propia posición y la reportada es la del caso del mayor V."""
    same = critical(SAMPLES, CASES, ((0.0, 0.0), "cara"))
    assert (same.label, same.position) == ("cara", 0.0)
    assert (same.moment_max, same.moment_min, same.shear_max, same.shear_min) == ((4.0, "A"), (-1.0, "B"), (3.0, "B"), (-2.0, "A"))
    apart = critical(SAMPLES, CASES, ((-1.0, 2.0), "extremo"))
    assert apart.shear_max == (5.0, "A") and apart.position == -1.0
    assert (apart.moment_max, apart.moment_min, apart.shear_min) == ((1.0, "A"), (0.0, "B"), (0.0, "B"))
    assert _envelope().sections == (critical(SAMPLES, CASES, ((0.0, 0.0), "Cara +X")),)


def test_fixed_repeats_the_position_for_each_case() -> None:
    """envelope.fixed: una sección en la misma posición para todos los casos."""
    assert fixed(3.0, 2) == (3.0, 3.0)
    assert fixed(-1.5, 3) == (-1.5, -1.5, -1.5)


# --- Invariantes del giro de ejes (D-094, D-101) --------------------------------------------------------------------


def test_principal_x_leaves_everything_unchanged() -> None:
    """Invariante (declared.*): con la dirección principal en la X global no hay giro; los textos, los valores, las
    verificaciones y la envolvente vuelven tal cual."""
    check = Check("Flexion", Status.PASS, z=500.0, values=(("ex", 1.0), ("ey", 2.0)), note="Franja, cara +X")
    found = _envelope()
    assert declared_text(STRAIGHT, "Cara +X, eje X, en x = 3") == "Cara +X, eje X, en x = 3"
    assert declared_values(STRAIGHT, check.values) is check.values
    assert declared_checks(STRAIGHT, [check]) == [check]
    assert declared_envelope(STRAIGHT, found) is found


def test_rotated_values_follow_the_axis_turn() -> None:
    """Invariante geométrica (declared.declared_values): con x = −y' e y = x', los pares con signo (ex, ey) pasan a
    (−ey', ex'), los de magnitud (Jc x, Jc y) se intercambian, la presión de cada esquina global es la de la esquina de la
    viga (gy, −gx) y las esquinas del perímetro se giran y se ordenan por y y luego por x; lo demás no cambia."""
    values = (("ex", 10.0), ("ey", 20.0), ("Jc x", 1.0), ("Jc y", 2.0), ("phi", 0.9))
    assert declared_values(ROTATED, values) == (("ex", -20.0), ("ey", 10.0), ("Jc x", 2.0), ("Jc y", 1.0), ("phi", 0.9))
    names = ("-x-y", "+x-y", "+x+y", "-x+y")
    beam = tuple((f"p esquina {name}", float(index)) for index, name in enumerate(names, start=1))

    def beam_corner(name: str) -> str:
        gx, gy = (1.0 if name[0] == "+" else -1.0), (1.0 if name[2] == "+" else -1.0)
        bx, by = gy, -gx  # el punto de la viga cuyo giro es la esquina global (gx, gy)
        return f"{'+' if bx > 0 else '-'}x{'+' if by > 0 else '-'}y"

    expected = tuple((f"p esquina {name}", dict(beam)[f"p esquina {beam_corner(name)}"]) for name in names)
    assert declared_values(ROTATED, beam) == expected
    corners = ((-1.0, -2.0, 0.1), (1.0, -2.0, 0.2), (-1.0, 2.0, 0.3), (1.0, 2.0, 0.4))
    stresses = tuple((f"esquina {i} {key}", value) for i, corner in enumerate(corners, start=1)
                     for key, value in zip(("x", "y", "v"), corner, strict=True))
    turned = sorted(((0.0 - y, x, v) for x, y, v in corners), key=lambda corner: (corner[1], corner[0]))
    out = dict(declared_values(ROTATED, stresses))
    assert [(out[f"esquina {i} x"], out[f"esquina {i} y"], out[f"esquina {i} v"]) for i in range(1, 5)] == turned


def test_rotated_envelope_is_mirrored() -> None:
    """Invariante geométrica (declared.declared_envelope): con x = −y las posiciones se reflejan y se invierten de orden,
    M no cambia, V cambia de signo (su máximo pasa a ser el mínimo); los extremos siguen siendo el máximo y el mínimo de
    los diagramas girados y no aparece −0.0."""
    found = declared_envelope(ROTATED, _envelope())
    assert found.positions == (-2.0, 0.0, 1.0)
    assert found.moment_max == (0.0, 4.0, 2.0) and found.moment_min == (-3.0, -1.0, 1.0)
    assert found.shear_max == (0.0, 2.0, 1.0) and found.shear_min == (0.0, -3.0, -5.0)
    assert found.segments == ((0, 2),) and found.marks == ((0.0, "Cara +Y"),)
    extremes = {name: value for name, value, _, _ in found.extremes}
    assert [name for name, _, _, _ in found.extremes] == ["M+", "M-", "V+", "V-"]
    assert extremes["M+"] == max(found.moment_max) and extremes["M-"] == min(found.moment_min)
    assert extremes["V+"] == max(found.shear_max) and extremes["V-"] == min(found.shear_min)
    (section,) = found.sections
    assert (section.label, section.position, section.shear_max, section.shear_min) == ("Cara +Y", 0.0, (2.0, "A"), (-3.0, "B"))
    for values in (found.positions, found.moment_max, found.moment_min, found.shear_max, found.shear_min,
                   tuple(position for position, _ in found.marks), tuple(position for _, _, position, _ in found.extremes)):
        assert _no_negative_zero(values), values


# --- Caracterización (sin referencia independiente) ---------------------------------------------------------------


def test_caracterizacion_envelope_ties_go_to_the_first_case() -> None:
    """Fija el comportamiento actual, no valida contra norma. envelope.envelope y critical: con dos casos iguales, los
    extremos y la sección crítica toman el primer caso."""
    same = [[(0.0, 1.0, 2.0)], [(0.0, 1.0, 2.0)]]
    found = envelope("T", same, ["A", "B"], ([], [(0, 0)], True), [((0.0, 0.0), "s")])
    assert {case for _, _, _, case in found.extremes} == {"A"}
    (section,) = found.sections
    assert {section.moment_max[1], section.moment_min[1], section.shear_max[1], section.shear_min[1]} == {"A"}


def test_caracterizacion_rotated_texts_and_checks() -> None:
    """Fija el comportamiento actual, no valida contra norma. declared.declared_text y declared_checks: los rótulos de
    caras, bordes, voladizos y aletas, los ejes y «en x =» pasan a los ejes declarados; la z de las franjas se mide desde
    el otro borde (ly − z) y las demás verificaciones conservan su z."""
    text = "Cara +X de la columna, borde -Y, Voladizo −Y, Aleta +Y, eje X, en x = 120 mm"
    assert declared_text(ROTATED, text) == "Cara +Y de la columna, borde +X, Voladizo +X, Aleta -X, eje Y, en y = 120 mm"
    strip = Check("Franja: flexion", Status.PASS, z=500.0, values=(("ex", 1.0), ("ey", 2.0)), note="Franja transversal, cara +X")
    other = Check("Flexion", Status.PASS, z=500.0, note="Seccion en x = 10")
    found = declared_checks(ROTATED, [strip, other])
    assert [(check.z, check.note, check.values) for check in found] == [
        (2500.0, "Franja transversal, cara +Y", (("ex", -2.0), ("ey", 1.0))), (500.0, "Seccion en y = 10", ())]
