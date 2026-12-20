"""Diseño de una zapata combinada rectangular de dos o más columnas alineadas (v3 Fase 3B, D-107, D-163).

El diseño no tiene fórmulas propias: propone zapatas y las aprueba con la verificación de la combinada
(`domain/footing/checks.combined_footing_checks`). Para proponer barras usa los momentos de la viga larga y de las franjas
de `domain/footing` y el As requerido de `design/bars`.

- Ubicación: el centroide de la base coincide con la resultante de las fuerzas de las columnas en el caso de servicio
  sin sismo de mayor carga (D+L), con los momentos y los cortantes llevados a la base, como en `combined_resultant`:
  así ese caso no tiene excentricidad. Un voladizo máximo declarado (columna de lindero) puede impedirlo: la base se
  corre lo necesario y queda excéntrica.
- Largo: el menor que cubre las columnas con esa ubicación, al paso de la planta; luego los mayores (la primera
  solución y _EXTRA_LENGTHS más, la heurística de D-069). Ancho: el menor, al paso, que cumple la revisión geotécnica.
- Espesor: el menor con solución, por bisección, y los mayores mientras el concreto solo no alcance el mejor costo.
- Refuerzo: cada grupo (barras inferiores y superiores x de la viga larga, continuas y sin cortes; band de cada
  columna; malla inferior y fuera de las franjas; barras superiores y; refuerzo superficial; pasadores de cada columna)
  empieza en su opción más liviana y, si una verificación suya falla, pasa a la más liviana que corrige esa falla: más
  área, menor diámetro (desarrollo), más luz libre o menor separación. Las fallas de cortante, punzonamiento, torsión o
  deformación unitaria piden más espesor; sin estribos (D-107).
- f'c: se repite para cada resistencia de la lista y gana la de menor costo.

El paquete: geometry.py (contexto, soluciones y geometría), reinforcement.py (opciones, grupos y refuerzo) y
search.py (precio, espesores, planta, largo, f'c y proyecto diseñado); aquí, los nombres que usan los demás
módulos.
"""

from structurelab_rc.design.footing.combined.geometry import (
    CombinedDesignResult,
    CombinedSolution,
    Context,
    FcOption,
    cost_basis,
    geometry_for,
    placement,
    widened,
)
from structurelab_rc.design.footing.combined.reinforcement import classify, classify_t, designed_project, priced
from structurelab_rc.design.footing.combined.search import (
    combined_result,
    design_combined,
    design_for_fc,
    design_tasks,
    ordered,
    plan_widths,
    transplanted,
    web_minimum,
)

__all__ = [
    "CombinedDesignResult", "CombinedSolution", "Context", "FcOption", "classify", "classify_t", "combined_result",
    "cost_basis", "design_combined", "design_for_fc", "design_tasks", "designed_project", "geometry_for", "ordered",
    "placement", "plan_widths", "priced", "transplanted", "web_minimum", "widened"
]
