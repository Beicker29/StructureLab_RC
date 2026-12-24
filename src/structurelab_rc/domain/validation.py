"""Validación de un proyecto contra su perfil normativo y el catálogo."""

from collections.abc import Iterator, Sequence

from structurelab_rc.codes.registry import PROFILES, Profile
from structurelab_rc.domain.beam.geometry import flange_limits, interior_limits, placed_bars
from structurelab_rc.domain.check import Check, check_from_errors
from structurelab_rc.domain.footing.combined_beam import covered_width, long_beam_member
from structurelab_rc.errors import StructuredError, incomplete, invalid_input
from structurelab_rc.model.catalog import RebarSpec
from structurelab_rc.model.combined import CombinedFooting
from structurelab_rc.model.footing import BarSet, ColumnBars, Dowels, FootingBody
from structurelab_rc.model.project import Member, Project, SeismicFacts, Station
from structurelab_rc.model.reinforcement import BarPosition, BarSpacing, Stirrups
from structurelab_rc.model.retaining_wall import RetainingWall
from structurelab_rc.model.strut_and_tie import StmRegion

CHECK_NAME = "Validacion de entrada"


def seismic_errors(facts: SeismicFacts, profile: Profile) -> Iterator[StructuredError]:
    """El nivel sísmico existe en el perfil, y el Ωo de las bielas y tirantes solo se declara si el perfil lo usa (D-226)."""
    if facts.level not in profile.seismic.seismic_levels():
        levels = ", ".join(sorted(profile.seismic.seismic_levels()))
        yield invalid_input(f"El nivel sismico '{facts.level}' no existe en {profile.id}; valores: {levels}")
    if facts.overstrength is not None and profile.strut_and_tie.min_overstrength() is None:
        clause = profile.strut_and_tie.clauses()["seismic"]
        yield invalid_input(f"seismic.overstrength no aplica en {profile.id}: {clause} no tiene requisitos sismicos para las bielas y "
                            "tirantes; quite el campo (D-226)")


def _profile_errors(project: Project, profile: Profile) -> Iterator[StructuredError]:
    yield from seismic_errors(project.seismic, profile)
    if profile.strength_assumptions.beta1(project.materials.fc) is None:
        yield invalid_input(f"{profile.id} no define beta1 para fc = {project.materials.fc} MPa")


def _bar_errors(member: Member, station: Station, bars: Sequence[RebarSpec]) -> Iterator[StructuredError]:
    """Cada barra dentro del estribo del alma, o dentro del ala si es de flexión y está a la altura del ala (D-045)."""
    where = {"member": member.id, "z": station.z}
    section, layout = member.section, station.layout
    specs = {bar.designation: bar for bar in bars}
    placed = placed_bars(layout, section, bars)
    for bar in placed:
        left, right = interior_limits(section, layout, specs, bar.diameter)
        if left - 1e-6 <= bar.x <= right + 1e-6:
            continue
        flange = flange_limits(section, bar.diameter)
        in_flange = flange is not None and section.hf is not None and bar.depth <= section.hf
        if bar.role == "flexure" and in_flange and flange is not None and flange[0] - 1e-6 <= bar.x <= flange[1] + 1e-6:
            continue
        yield invalid_input(f"La barra {bar.designation} en x = {bar.x:.1f} mm queda fuera del estribo y del ala", **where)
    for depth in sorted({bar.depth for bar in placed}):
        row = [bar.x for bar in placed if bar.depth == depth]
        if any(second <= first for first, second in zip(row, row[1:], strict=False)):
            yield invalid_input(f"Las barras de la capa a {depth} mm no estan en orden de x creciente", **where)


def _station_errors(member: Member, station: Station, specs: dict[str, RebarSpec]) -> Iterator[StructuredError]:
    where = {"member": member.id, "z": station.z}
    if station.z > member.length:
        yield invalid_input("La estacion esta fuera de la longitud del miembro", **where)
    missing = sorted(station.layout.designations() - set(specs))
    for name in missing:
        yield invalid_input(f"La barra '{name}' no esta en el catalogo", **where)
    for layer in station.layout.layers:
        if layer.depth >= member.section.h:
            yield invalid_input(f"La capa a {layer.depth} mm esta fuera de la seccion", **where)
    if not any(layer.role == "flexure" for layer in station.layout.layers):
        yield invalid_input("El armado no tiene capas de flexion", **where)
    if not missing:
        yield from _bar_errors(member, station, list(specs.values()))
    demands = station.demands
    labels = (("Pu", demands.pu), ("Mu", demands.mu), ("M2", demands.m2), ("Vu", demands.vu), ("V3", demands.v3), ("Tu", demands.tu))
    for label, value in labels:
        if value is None:
            yield incomplete(f"Falta la demanda {label}", **where)


def _bar_set_errors(name: str, bar_set: BarSet, specs: dict[str, RebarSpec], where: dict[str, str]) -> Iterator[StructuredError]:
    spec = specs.get(bar_set.designation)
    if spec is None:
        yield invalid_input(f"La barra '{bar_set.designation}' de {name} no esta en el catalogo", **where)
    elif bar_set.spacing <= spec.diameter_mm:
        yield invalid_input(f"La separacion de {name} no deja espacio libre", **where)


def _layers_errors(layers: list[tuple[str, list[tuple[str, BarSet]]]], section: tuple[str, float, float],
                   specs: dict[str, RebarSpec], where: dict[str, str]) -> Iterator[StructuredError]:
    """Barras del catálogo con separación libre positiva, y las mallas y los recubrimientos dentro del espesor. layers:
    (nombre de la malla, [(dirección de las barras, barras)]); section: (la pieza, su espesor h, el recubrimiento libre)."""
    part, h, cover = section
    thickness = 2 * cover
    for name, bar_sets in layers:
        for direction, bar_set in bar_sets:
            yield from _bar_set_errors(f"las barras {direction} de la malla {name}", bar_set, specs, where)
        thickness += sum(specs[bar_set.designation].diameter_mm for _, bar_set in bar_sets if bar_set.designation in specs)
    if thickness >= h:
        yield invalid_input(f"Las mallas y los recubrimientos no caben en el espesor de {part}", **where)


def _dowel_errors(dowels: Dowels | ColumnBars | None, specs: dict[str, RebarSpec], where: dict[str, str],
                  name: str = "los pasadores") -> Iterator[StructuredError]:
    if dowels is not None and dowels.designation not in specs:
        yield invalid_input(f"La barra '{dowels.designation}' de {name} no esta en el catalogo", **where)


def _hook_errors(stirrups: list[tuple[str, Stirrups]], specs: dict[str, RebarSpec],
                 context: tuple[Profile, dict[str, str]]) -> Iterator[StructuredError]:
    """El gancho de cierre de los estribos que el perfil no define (D-134). Las barras no llevan gancho de 135° (D-161)."""
    profile, where = context
    detailing = profile.detailing
    clause = detailing.clauses()["stirrup_hook"]
    for name, own in stirrups:
        spec = specs.get(own.designation)
        angle = int((own.end or "hook135").removeprefix("hook"))
        if spec is not None and detailing.stirrup_hook_extension(spec.diameter_mm, angle) is None:
            yield invalid_input(f"El gancho de {angle} grados de {name} ({own.designation}) no esta definido en {clause} (D-134)",
                                **where)


def _footing_errors(footing: FootingBody, specs: dict[str, RebarSpec], profile: Profile) -> Iterator[StructuredError]:
    """Barras del catálogo, separación libre positiva, mallas dentro del espesor y ganchos que el perfil define (zapata
    aislada o cabezal, con los pasadores de cada columna)."""
    where = {"member": footing.id}
    layers = [("inferior", [("x", footing.bottom.x), ("y", footing.bottom.y)])]
    if footing.top is not None:
        layers.append(("superior", [("x", footing.top.x), ("y", footing.top.y)]))
    yield from _layers_errors(layers, ("la zapata", footing.h, footing.cover), specs, where)
    for column in footing.all_columns:
        yield from _dowel_errors(column.dowels, specs, where)
        yield from _dowel_errors(column.bars, specs, where, "la columna")


def _combined_errors(footing: CombinedFooting, specs: dict[str, RebarSpec], profile: Profile) -> Iterator[StructuredError]:
    """Lo mismo para una zapata combinada (D-080): malla inferior, barras superiores en X, refuerzo transversal bajo cada
    columna y pasadores."""
    where = {"member": footing.id}
    layers = [("inferior", [("x", footing.bottom.x), ("y", footing.bottom.y)])]
    # Barras superiores x e y (D-099): sus diámetros cuentan en el espesor.
    if footing.top is not None:
        top: list[tuple[str, BarSet]] = [(direction, bars) for direction, bars in (("x", footing.top.x), ("y", footing.top.y))
                                         if bars is not None]
        layers.append(("superior", top))
    yield from _layers_errors(layers, ("la zapata", footing.h, footing.cover), specs, where)
    for column in footing.columns:
        if column.band is not None:
            yield from _bar_set_errors(f"el refuerzo transversal bajo la columna '{column.id}'", column.band, specs, where)
        if column.band_top is not None:
            yield from _bar_set_errors(f"el band superior de la columna '{column.id}'", column.band_top, specs, where)
        yield from _dowel_errors(column.dowels, specs, {**where, "column": column.id})
    if footing.skin is not None and footing.skin.designation not in specs:
        yield invalid_input(f"La barra '{footing.skin.designation}' del refuerzo superficial no esta en el catalogo", **where)
    if footing.stirrups is not None and footing.stirrups.designation not in specs:
        yield invalid_input(f"La barra '{footing.stirrups.designation}' de los estribos no esta en el catalogo", **where)
    if footing.beam is not None:
        yield from _t_beam_errors(footing, specs, profile)
    yield from _hook_errors(_combined_stirrups(footing), specs, (profile, where))


def _combined_stirrups(footing: CombinedFooting) -> list[tuple[str, Stirrups]]:
    own = [("los estribos", footing.stirrups)] if footing.stirrups is not None else []
    if footing.beam is not None and footing.beam.stirrups is not None:
        own.append(("los estribos de la viga", footing.beam.stirrups))
    return own


def _t_beam_errors(footing: CombinedFooting, specs: dict[str, RebarSpec], profile: Profile) -> Iterator[StructuredError]:
    """Refuerzo de la viga de la T invertida (D-106): barras y estribos del catálogo, la capa inferior dentro del ancho
    que cubre y las demás barras dentro del estribo o del ala, con la regla de las vigas."""
    beam = footing.beam
    assert beam is not None
    where = {"member": footing.id}
    names = {name for layer in beam.layers for name in layer.designations()}
    names |= set() if beam.stirrups is None else {beam.stirrups.designation}
    missing = sorted(names - set(specs))
    for name in missing:
        yield invalid_input(f"La barra '{name}' de la viga de la T invertida no esta en el catalogo", **where)
    if missing or not _catalogued(footing, specs):
        return
    half = covered_width(profile, footing) / 2
    bottom = beam.bottom_layer
    if not isinstance(bottom.bars, tuple) or not all(isinstance(bar, str) for bar in bottom.bars):
        xs = bottom.bars.positions() if isinstance(bottom.bars, BarSpacing) else [bar.x for bar in bottom.bars
                                                                                    if isinstance(bar, BarPosition)]
        outside = [x for x in xs if abs(x - beam.width / 2) > half + 1e-6]
        if outside:
            yield invalid_input(f"La capa inferior de la viga tiene barras fuera del ancho cubierto ({2 * half:.0f} mm, centrado "
                                "en el alma; bottom_width o el ala efectiva)", **where)
    member = long_beam_member(footing, list(specs.values()), profile)
    yield from _bar_errors(member, member.stations[0], list(specs.values()))


def _catalogued(footing: CombinedFooting, specs: dict[str, RebarSpec]) -> bool:
    """Las barras de la viga larga (mallas, superiores, piel y estribos) están en el catálogo."""
    names = {footing.bottom.x.designation, footing.bottom.y.designation}
    top = (None, None) if footing.top is None else (footing.top.x, footing.top.y)
    names |= {item.designation for item in (*top, footing.skin, footing.stirrups) if item is not None}
    return names <= set(specs)


def _wall_errors(wall: RetainingWall, specs: dict[str, RebarSpec]) -> Iterator[StructuredError]:
    """Lo mismo para un muro de contención (D-173): en la pantalla y en la base, una malla en cada cara (las barras
    principales de esa cara y las que corren en la otra dirección, que van en las dos)."""
    where = {"member": wall.id}
    stem, base = wall.stem, wall.base
    yield from _layers_errors([("de la cara del relleno de la pantalla", [("verticales", stem.back),
                                                                          ("horizontales", stem.horizontal)]),
                               ("de la cara exterior de la pantalla", [("verticales", stem.front),
                                                                       ("horizontales", stem.horizontal)])],
                              ("la pantalla", wall.stem_thickness, wall.stem_cover), specs, where)
    yield from _layers_errors([("superior de la base", [("transversales", base.top), ("longitudinales", base.longitudinal)]),
                               ("inferior de la base", [("transversales", base.bottom), ("longitudinales", base.longitudinal)])],
                              ("la base", wall.base_thickness, wall.base_cover), specs, where)


def validate_project(project: Project, bars: Sequence[RebarSpec]) -> Check:
    profile = PROFILES.get(project.profile)
    if profile is None:
        known = ", ".join(sorted(PROFILES))
        return check_from_errors(CHECK_NAME, [invalid_input(f"El perfil '{project.profile}' no existe; valores: {known}")])
    specs = {bar.designation: bar for bar in bars}
    errors = list(_profile_errors(project, profile))
    for member in project.members:
        for station in member.stations:
            errors.extend(_station_errors(member, station, specs))
    for footing in project.footings:
        errors.extend(_footing_errors(footing, specs, profile))
    for combined in project.combined_footings:
        errors.extend(_combined_errors(combined, specs, profile))
    for cap in project.pile_caps:  # el cabezal tiene las mallas, la columna y los pasadores de la zapata (D-138)
        errors.extend(_footing_errors(cap, specs, profile))
    for wall in project.retaining_walls:  # D-173
        errors.extend(_wall_errors(wall, specs))
    for region in project.stm_regions:  # D-194
        errors.extend(_stm_errors(region, specs))
    return check_from_errors(CHECK_NAME, errors)


def _stm_errors(region: StmRegion, specs: dict[str, RebarSpec]) -> Iterator[StructuredError]:
    """Las barras de una región de bielas y tirantes (D-194) están en el catálogo: las permitidas para los tirantes, las de
    las anulaciones y las de la malla distribuida."""
    used = [("permitida para los tirantes", name) for name in region.reinforcement.bars]
    used += [("permitida para la malla distribuida", name) for name in region.reinforcement.mesh_bars]
    used += [("de una anulación de tirante", override.designation) for override in region.reinforcement.overrides]
    used += [("de la malla distribuida", layer.designation) for layer in (region.mesh.layers if region.mesh else ())]
    for role, name in used:
        if name not in specs:
            yield invalid_input(f"La barra {name} {role} de la región '{region.id}' no está en el catálogo", member=region.id)
