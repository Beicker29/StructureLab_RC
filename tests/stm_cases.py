"""Proyectos de prueba del STM en F6a (D-194): la viga de gran altura del oráculo tests/oracles/derive_stm_region.py, en el
formato de entrada (mm, MPa y kN)."""

import copy
from typing import Any

LEVEL = {"aci-318-25": "ordinary", "nsr-10": "DMO"}


def deep_beam(profile: str = "aci-318-25", **changes: Any) -> dict[str, Any]:
    """La viga de gran altura de 3000 × 1500 × 300 mm con dos cargas sobre placas y dos apoyos con placa; changes
    reemplaza campos de la región."""
    region: dict[str, Any] = {
        "id": "VGA1",
        "thickness": 300.0,
        "outline": [[0.0, 0.0], [3000.0, 0.0], [3000.0, 1500.0], [0.0, 1500.0]],
        "cover": 75.0,
        "grid_spacing": 250.0,
        "supports": [
            {"id": "A", "point": [400.0, 0.0], "fixed": [True, True], "plate": {"length": 300.0}},
            {"id": "B", "point": [2600.0, 0.0], "fixed": [False, True], "plate": {"length": 300.0}},
        ],
        "loads": [
            {"id": "D", "forces": [{"point": [1000.0, 1500.0], "force": [0.0, -300.0], "plate": {"length": 250.0}},
                                   {"point": [2000.0, 1500.0], "force": [0.0, -200.0], "plate": {"length": 250.0}}]},
            {"id": "L", "forces": [{"point": [1000.0, 1500.0], "force": [0.0, -150.0]},
                                   {"point": [2000.0, 1500.0], "force": [0.0, -100.0]}]},
        ],
        "combinations": [{"id": "U1", "factors": {"D": 1.2, "L": 1.6}}],
        "reinforcement": {"bars": ["#5", "#6", "#8"], "min_count": 2, "end": "hook90", "side_cover": 50.0, "clear_spacing": 50.0},
        "mesh": {"layers": [{"designation": "#4", "spacing": 200.0, "angle": 0.0},
                            {"designation": "#4", "spacing": 200.0, "angle": 90.0}],
                 "planes": 2, "plane_spacing": 150.0},
        # longitud de nudo (D-188): sin ella, la GO deja nudos interiores cercanos que no caben (medición de F6a, D-194);
        # un solo modelo para todas las combinaciones (D-187): con varias no proporcionales es obligatorio declararlo (D-202)
        "options": {"joint_fraction": 0.06, "combinations": "joint"},
    }
    changes = copy.deepcopy(changes)
    region["options"] = {**region["options"], **changes.pop("options", {})}  # las opciones se mezclan, no se reemplazan
    region.update(changes)
    return {
        "description": "Viga de gran altura de prueba (F6a)",
        "profile": profile,
        "seismic": {"level": LEVEL[profile], "justification": "Nivel declarado para la prueba"},
        "concrete": {"fc": 28.0, "type": "normalweight"},
        "reinforcement_steel": {"fy": 420.0, "fyt": 420.0, "coating": "uncoated"},
        "stm_regions": [region],
    }
