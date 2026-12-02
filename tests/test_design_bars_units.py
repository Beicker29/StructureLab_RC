"""Pruebas unitarias de design/bars.py (barras para un acero requerido, D-107) y design/stirrups.py (estribos candidatos,
D-110): el ejemplo 15-3 de Wight y MacGregor (tests/oracles/<perfil>/wight_footing.json), invariantes de área, de
equilibrio de la sección y de geometría, el límite por designación de D-178 y, aparte al final, caracterización del orden
y del número de opciones."""

import json
import math
from pathlib import Path
from typing import Any

import pytest

from structurelab_rc.codes.registry import PROFILES
from structurelab_rc.design.bars import Spread, band_options, bar_count, bar_options
from structurelab_rc.design.stirrups import MIN_LEG_GAP, MIN_SPACING, StirrupFrame, stirrup_options
from structurelab_rc.model.project import Materials
from structurelab_rc.setup import load_engine

ORACLES = Path(__file__).parent / "oracles"
FOLDERS = {"aci-318-25": "aci_318_25", "nsr-10": "nsr_10"}
SPECS = {bar.designation: bar for bar in load_engine().bars}
MM_PER_IN, MM_PER_FT, KN_PER_KIP, MPA_PER_PSI = 25.4, 304.8, 4.448222, 6.894757e-3
MATERIALS = Materials(fc=28.0, fy=420.0, fyt=420.0, concrete="normalweight", coating="uncoated")


def _wight(folder: str) -> dict[str, Any]:
    data: dict[str, Any] = json.loads((ORACLES / folder / "wight_footing.json").read_text(encoding="utf-8"))
    return data


def _count(spread: Spread, option: dict[str, Any]) -> int:
    return bar_count(spread, SPECS[option["designation"]].diameter_mm, option["spacing"])


@pytest.mark.parametrize("limit", [1, 3, 5, 12])
def test_limit_counts_per_designation(limit: int) -> None:
    """D-178: limit es el máximo de opciones por designación. Cada designación aporta a lo sumo limit, ninguna queda fuera,
    las que aporta son sus más livianas (las de mayor separación) y, con limit ≥ las separaciones de cada designación, la
    lista es la misma que sin límite. Las 12 más baratas del total no cambian con limit = 12 (las búsquedas toman [:12])."""
    spread = Spread(2500.0, 600.0, 75.0, 25.0, 300.0)
    names = ["#4", "#5", "#6", "#7", "#8"]
    given = (PROFILES["nsr-10"], MATERIALS, [SPECS[name] for name in names])

    def depth_of(diameter: float) -> float:
        return 600.0 - 75.0 - diameter / 2

    demand = (450e6, 0.0018 * 2500.0 * 600.0)
    full = bar_options(given, spread, depth_of, demand)
    limited = bar_options(given, spread, depth_of, demand, limit)
    for name in names:
        own = [option for option in full if option[1]["designation"] == name]
        kept = [option for option in limited if option[1]["designation"] == name]
        assert len(kept) == min(limit, len(own)) and kept, name  # a lo sumo limit y ninguna designación fuera
        lightest = sorted(own, key=lambda option: -option[1]["spacing"])[:limit]
        assert sorted(o[1]["spacing"] for o in kept) == sorted(o[1]["spacing"] for o in lightest)
    assert [o[1] for o in limited] == [o[1] for o in sorted(limited, key=lambda option: option[0])]  # ordenadas por costo
    if limit >= max(sum(1 for o in full if o[1]["designation"] == name) for name in names):
        assert limited == full


def test_limit_twelve_cuts_without_changing_the_twelve_cheapest() -> None:
    """D-178, por qué no cambia resultados: con paso de 10 mm cada designación da más de 12 separaciones, así que limit =
    12 sí corta (la lista con límite es más corta que la completa), y aun así las 12 más baratas del total, las que toman
    las búsquedas con [:_MAT_TRIES], son las mismas que sin límite (dentro de cada designación el peso crece con el
    orden de generación)."""
    spread = Spread(2500.0, 600.0, 75.0, 10.0, 300.0)
    names = ["#4", "#5", "#6", "#7", "#8"]
    given = (PROFILES["nsr-10"], MATERIALS, [SPECS[name] for name in names])

    def depth_of(diameter: float) -> float:
        return 600.0 - 75.0 - diameter / 2

    demand = (450e6, 0.0018 * 2500.0 * 600.0)
    full = bar_options(given, spread, depth_of, demand)
    limited = bar_options(given, spread, depth_of, demand, 12)
    per_designation = [sum(1 for o in full if o[1]["designation"] == name) for name in names]
    assert max(per_designation) > 12 and len(limited) < len(full)  # el límite sí corta
    assert [o[1] for o in limited[:12]] == [o[1] for o in full[:12]]
    assert {o[1]["designation"] for o in limited} == {o[1]["designation"] for o in full}  # ninguna designación fuera


# --- Validadas contra referencias independientes ------------------------------------------------------------------


@pytest.mark.parametrize("profile", FOLDERS)
def test_bar_options_reproduce_wight_example_15_3(profile: str) -> None:
    """bars.bar_options y bar_count: zapata de 11.5 ft × 36 in, recubrimiento de 3 in, d = 32 in, Mu = 891 kip·ft y el As
    mínimo de 8.94 in² (gobierna): la opción más liviana de barras #8 son 12 barras (a 302 mm), As = 9.48 in². Fuente:
    Wight y MacGregor, 9.a ed., ejemplo 15-3, en tests/oracles/<perfil>/wight_footing.json (expected.bars, As_in2 y
    As_min_in2, Mu_kipft; data.spacing_mm)."""
    oracle = _wight(FOLDERS[profile])
    data, expected, tolerance = oracle["data"], oracle["expected"], oracle["tolerance_rel"]
    side, h, cover = data["side_ft"] * MM_PER_FT, data["h_in"] * MM_PER_IN, data["cover_in"] * MM_PER_IN
    materials = Materials(fc=data["fc_psi"] * MPA_PER_PSI, fy=data["fy_psi"] * MPA_PER_PSI, fyt=data["fy_psi"] * MPA_PER_PSI,
                          concrete="normalweight", coating="uncoated")
    spread = Spread(side, h, cover, 1.0, 450.0)
    moment = expected["Mu_kipft"] * KN_PER_KIP * MM_PER_FT * 1e3  # kip·ft → N·mm
    spec = SPECS[data["bar"]]
    options = bar_options((PROFILES[profile], materials, [spec]), spread, lambda diameter: h - cover - diameter,
                          (moment, expected["As_min_in2"] * MM_PER_IN**2))
    weight, chosen = options[0]
    assert chosen == {"designation": data["bar"], "spacing": data["spacing_mm"]}
    count = _count(spread, chosen)
    assert count == expected["bars"]
    assert count * spec.area_mm2 / MM_PER_IN**2 == pytest.approx(expected["As_in2"], rel=tolerance)
    assert weight == pytest.approx(count * spec.mass_kg_m)


# --- Invariantes -------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("designation", ["#3", "#4", "#5", "#6", "#7", "#8"])
def test_every_option_provides_the_minimum_area(designation: str) -> None:
    """Invariante de área (bars.bar_options): sin momento, cada opción da al menos el As mínimo pedido (n·Ab ≥ 1000 mm²),
    con la separación múltiplo del paso y sin pasar de la máxima; el peso es n por la masa de la barra y las opciones van
    de menor a mayor peso."""
    spec = SPECS[designation]
    spread = Spread(2000.0, 500.0, 75.0, 10.0, 300.0)
    options = bar_options((PROFILES["aci-318-25"], MATERIALS, [spec]), spread, lambda diameter: 425.0 - diameter / 2, (0.0, 1000.0))
    assert options
    for weight, option in options:
        count = _count(spread, option)
        assert count * spec.area_mm2 >= 1000.0
        assert option["spacing"] <= 300.0 and abs(option["spacing"] / 10.0 - round(option["spacing"] / 10.0)) < 1e-9
        assert weight == pytest.approx(count * spec.mass_kg_m)
    assert [weight for weight, _ in options] == sorted(weight for weight, _ in options)


@pytest.mark.parametrize("profile", FOLDERS)
def test_every_option_resists_the_moment(profile: str) -> None:
    """Invariante de equilibrio de la sección (bars.bar_options): cada opción controlada por tracción (c/d ≤ 3/8) da
    φ·As·fy·(d − a/2) ≥ Mu, con el bloque de Whitney a = As·fy/(0.85·f'c·b), β1 = 0.85 para f'c = 28 MPa y φ = 0.90,
    escrito aquí sin el paquete (las hipótesis del bloque de tests/oracles/aci_318_25/mnl17_flexure.json)."""
    spread = Spread(1000.0, 500.0, 50.0, 10.0, 300.0)
    moment = 150.0e6

    def depth(diameter: float) -> float:
        return 500.0 - 75.0 - diameter / 2

    specs = [SPECS[name] for name in ("#4", "#5", "#6")]
    options = bar_options((PROFILES[profile], MATERIALS, specs), spread, depth, (moment, 0.0))
    checked = 0
    for _, option in options:
        spec = SPECS[option["designation"]]
        area, d = _count(spread, option) * spec.area_mm2, depth(spec.diameter_mm)
        a = area * MATERIALS.fy / (0.85 * MATERIALS.fc * spread.width)
        if a / 0.85 / d > 3 / 8:
            continue
        assert 0.90 * area * MATERIALS.fy * (d - a / 2) >= moment * (1 - 1e-9), option
        checked += 1
    assert checked > 0


def test_band_options_put_the_total_area_in_the_width() -> None:
    """Invariante de área (bars.band_options, D-059): con franja central, las barras de la franja y las de fuera suman al
    menos el As total pedido; la franja lleva al menos γs·As."""
    spread = Spread(3000.0, 600.0, 75.0, 10.0, 300.0)
    for designation in ("#4", "#5", "#6"):
        spec = SPECS[designation]
        options = band_options((PROFILES["aci-318-25"], MATERIALS, [spec]), spread, lambda diameter: 525.0 - diameter / 2, (0.0, 2000.0),
                               (2000.0, 0.8))
        assert options
        for weight, option in options:
            count = round(weight / spec.mass_kg_m)
            inner = math.floor(2000.0 / option["band_spacing"] + 1e-6) + 1
            assert count * spec.area_mm2 >= 2000.0
            assert inner * spec.area_mm2 >= 0.8 * 2000.0


def test_stirrup_options_respect_their_limits() -> None:
    """Invariantes geométricas (stirrups.stirrup_options): ramas en número par desde 2 sin bajar de MIN_LEG_GAP entre
    ellas, separación múltiplo del paso entre MIN_SPACING y la máxima, Av/s = ramas·Ab/s y el peso por metro de miembro es
    el largo del estribo cerrado (ramas verticales y los dos cierres) por su masa, dividido por la separación."""
    frame = StirrupFrame(600.0, 700.0, 40.0, 25.0, 300.0)
    inner_width, inner_height = 600.0 - 80.0, 700.0 - 80.0
    specs = [SPECS["#3"], SPECS["#4"]]
    options = stirrup_options(specs, frame)
    assert {option["legs"] for option in options} == {2, 4, 6}
    for option in options:
        spec = SPECS[option["designation"]]
        legs, spacing = option["legs"], option["spacing"]
        assert legs % 2 == 0 and (legs - 1) * MIN_LEG_GAP <= inner_width
        assert MIN_SPACING <= spacing <= 300.0 and abs(spacing / 25.0 - round(spacing / 25.0)) < 1e-9
        assert option["_area"] == pytest.approx(legs * spec.area_mm2 / spacing)
        assert option["_leg"] == pytest.approx(spec.area_mm2 / spacing)
        length = legs * inner_height + 2 * inner_width
        assert option["_mass"] == pytest.approx(length / 1000 * spec.mass_kg_m / (spacing / 1000))
    assert [option["_mass"] for option in options] == sorted(option["_mass"] for option in options)


# --- Validadas contra decisiones del usuario ----------------------------------------------------------------------


def test_bar_options_without_moment() -> None:
    """bars.bar_options sin momento con As mínimo de 1000 mm² y barras #5 (199 mm², 15.9 mm, 1.552 kg/m) en 2000 mm
    (recubrimiento 75, paso 10, máxima 300), derivado a mano:
    - ancho útil = 2000 − 2·75 − 15.9 = 1834.1 mm; 1000/199 = 5.03, así que 6 barras, a 1834.1/5 = 366.8 → 360 mm por el
      paso, limitada a la máxima de 300 mm;
    - a 300 mm caben ⌊1834.1/300⌋ + 1 = 7 barras (la más liviana, 7·1.552 kg/m);
    - las separaciones bajan de 10 en 10 mientras pasen de db + paso/2 = 20.9 mm: de 300 a 30, 28 separaciones.
    Con limit = 4 salen exactamente las 4 de mayor separación, las más livianas de la designación: D-178 fija que limit es
    el máximo de opciones por designación."""
    spread = Spread(2000.0, 500.0, 75.0, 10.0, 300.0)
    given = (PROFILES["aci-318-25"], MATERIALS, [SPECS["#5"]])
    options = bar_options(given, spread, lambda diameter: 425.0 - diameter / 2, (0.0, 1000.0))
    assert len(options) == 28
    assert options[0] == (pytest.approx(7 * 1.552), {"designation": "#5", "spacing": 300.0})
    assert sorted(option["spacing"] for _, option in options) == [30.0 + 10.0 * index for index in range(28)]
    limited = bar_options(given, spread, lambda diameter: 425.0 - diameter / 2, (0.0, 1000.0), limit=4)
    assert sorted(option["spacing"] for _, option in limited) == [270.0, 280.0, 290.0, 300.0]


# --- Caracterización (sin referencia independiente) ---------------------------------------------------------------


def test_caracterizacion_band_options() -> None:
    """Fija el comportamiento actual, no valida contra norma. bars.band_options sin momento, As total 2000 mm², franja de
    2000 mm con γs = 0.8 en 3000 mm, barras #5: fuera de la franja a 200 mm y en la franja a 220, 210, 200 y 190 mm (14,
    14, 15 y 15 barras). Si la franja ocupa todo el ancho, el reparto es uniforme (D-142): las de bar_options con limit=4."""
    spread = Spread(3000.0, 600.0, 75.0, 10.0, 300.0)
    given = (PROFILES["aci-318-25"], MATERIALS, [SPECS["#5"]])
    options = band_options(given, spread, lambda diameter: 525.0 - diameter / 2, (0.0, 2000.0), (2000.0, 0.8))
    assert options == [(pytest.approx(count * 1.552), {"designation": "#5", "spacing": 200.0, "band_spacing": band})
                       for count, band in ((14, 220.0), (14, 210.0), (15, 200.0), (15, 190.0))]
    narrow = Spread(2000.0, 600.0, 75.0, 10.0, 300.0)
    uniform = band_options(given, narrow, lambda diameter: 525.0 - diameter / 2, (0.0, 1000.0), (2000.0, 0.8))
    assert uniform == bar_options(given, narrow, lambda diameter: 525.0 - diameter / 2, (0.0, 1000.0), limit=4)


def test_caracterizacion_stirrup_options_order() -> None:
    """Fija el comportamiento actual, no valida contra norma. stirrups.stirrup_options en una sección de 300 × 500 mm
    (recubrimiento 40, paso 25, máxima 200) con #3 y #4: solo dos ramas (220 mm entre ellas), seis separaciones de 200 a
    75 mm por barra y este orden por peso; el más liviano, #3 a 200 mm, pesa 1.28 m × 0.560 kg/m / 0.2 m = 3.584 kg/m."""
    options = stirrup_options([SPECS["#3"], SPECS["#4"]], StirrupFrame(300.0, 500.0, 40.0, 25.0, 200.0))
    assert [(option["designation"], option["legs"], option["spacing"]) for option in options] == [
        ("#3", 2, 200.0), ("#3", 2, 175.0), ("#3", 2, 150.0), ("#3", 2, 125.0), ("#4", 2, 200.0), ("#3", 2, 100.0),
        ("#4", 2, 175.0), ("#4", 2, 150.0), ("#3", 2, 75.0), ("#4", 2, 125.0), ("#4", 2, 100.0), ("#4", 2, 75.0)]
    assert options[0]["_mass"] == pytest.approx(3.584)
    assert options[0]["closed"] is True
