# Reglas de trabajo de StructureLab_RC

## Propósito

StructureLab_RC verifica, diseña, despieza y dibuja elementos de concreto reforzado. Es un paquete de Python con una
CLI (`structurelab-rc`): recibe un proyecto en JSON (o las fuerzas de ETABS en Excel) y entrega `resultado.json`, la
memoria de cálculo en texto y PDF, la cartilla de despiece, el `.dli` de DL-NET y los planos en DXF y SVG.

- Lo implementado está en el [README](README.md#estado); los demás elementos se incorporan en el orden de la
  [hoja de ruta](docs/ROADMAP.md), uno por vez.
- Decisiones y consultas abiertas: [docs/decisions.md](docs/decisions.md). Para consultarlas, empezar por el índice
  [docs/decisions_index.md](docs/decisions_index.md) (número, título, elemento o tema y línea) y leer solo la sección
  que haga falta: decisions.md es demasiado grande para leerlo entero. El índice es generado: después de cambiar
  decisions.md, correr `python tools/make_decisions_index.py` (una prueba falla si queda desactualizado).

## Normas

- Dos perfiles normativos: `aci-318-25` (ACI CODE-318-25) y `nsr-10` (NSR-10 Título C; los títulos H y A solo donde
  aplican, p. ej. la estabilidad de muros). Cada proyecto declara un solo perfil y todo su cálculo sale de él. Nunca
  se mezclan.
- Fuente normativa: los PDF locales en `references/` (ignorada por Git; no versionar PDF). Ecuaciones en unidades SI.
  Si un PDF trae solo unidades inglesas, consultar antes de convertir constantes.
- Referencias de apoyo: ACI MNL-17(21) (ejemplos), J. K. Wight (Wight y MacGregor, *Reinforced Concrete: Mechanics and
  Design*) para flexión, cortante, torsión y zapatas (oráculos `tests/oracles/<perfil>/wight_*.json`), B. M. Das para
  empujes y cimentaciones, y la guía CRSI para cabezales.
- El nivel sísmico es un hecho declarado por el usuario en el vocabulario de su perfil (`DMI`/`DMO`/`DES`;
  `none`/`ordinary`/`intermediate`/`special`), con una justificación textual que sale en la memoria. La app no lo
  deriva; solo valida que exista en el perfil.

### Jerarquía de autoridad

1. Las decisiones del usuario en `docs/decisions.md` (D-xxx): prevalecen sobre las referencias de apoyo.
2. El texto de la norma del perfil (ACI 318-25 o NSR-10).
3. Las referencias de apoyo.

Reglas:

- Si el código sigue una D-xxx que difiere de una referencia de apoyo, no se cambia; como mucho, se señala.
- Si una D-xxx se aparta del texto de la norma, debe decirlo explícitamente con su justificación. Si no lo dice,
  preguntar al usuario antes de tocar nada.
- Si no hay D-xxx y hace falta un criterio que la norma no resuelve inequívocamente, no se inventa. Se consulta al
  usuario (problema, referencia, alternativas, consecuencias, recomendación) y la respuesta se registra en
  `docs/decisions.md`.
- Para cambiar una regla, identificar numeral, ecuación, condiciones y unidades; distinguir norma y comentario.

## Unidades

- Entrada en mm, MPa, kN y kN·m. En zapatas, además, presión admisible en kPa, sobrecargas en kN/m² y pesos unitarios
  en kN/m³ (D-055, D-057). En muros, presiones en kPa, pesos unitarios en kN/m³ y ángulos en grados (D-173).
- Interno en N, mm, MPa y radianes.
- La conversión ocurre solo al cargar (`model/`) y al presentar (`reporting/`, con `kN()` y `kNm()`). Nada de factores
  `1e3`/`1e6` sueltos en `domain/`, `mechanics/` ni `codes/`.
- Los campos de entrada llevan la unidad en el nombre donde ya la llevan (`allowable_pressure_kPa`). Los campos nuevos
  del muro no la llevan (decisión del usuario); la unidad queda en `docs/formatos/`.
- `float` en el cálculo; redondeo solo para presentación.

## Estructura de carpetas

```text
src/structurelab_rc/
  cli.py, engine.py      CLI y orquestación (engine solo orquesta; no calcula capacidades)
  model/                 entrada validada con pydantic y conversión de unidades
  codes/<perfil>/        fórmulas y constantes de cada norma, funciones puras con el nombre de su numeral
  mechanics/             neutro: equilibrio, compatibilidad, fibras, Icr, polígonos, empujes (sin φ ni numerales)
  domain/<elemento>/     elección de cláusula y armado de cada Check (beam, footing, pile_cap, retaining_wall)
  design/                búsqueda de soluciones de menor costo, cada una verificada por domain/
  detailing/, drawing/   neutros: despiece, cartilla, modelo de dibujo, DXF y SVG
  reporting/             resultado.json, memoria (texto y PDF), figuras y glosario
  io/                    importación de ETABS y exportación a DL-NET
  data/                  tablas (rebar.csv) y la plantilla DXF, cargadas por setup.py
docs/                    architecture.md, decisions.md (con su índice generado decisions_index.md), ROADMAP.md y
                         formatos/<elemento>.md
examples/<perfil>/<elemento>[/<tipología>]/   ejemplos para iterar, LEEME.md y la copia congelada pruebas/
examples/etabs/<elemento>/                    Excel de ETABS compartidos, con su pruebas/
tests/                   pruebas; oracles/<perfil>/ y oracles/mechanics/ con los oráculos independientes
tools/                   utilidades (make_dxf_template.py, make_decisions_index.py, dxf_inspect.py)
references/              PDF y DXF de referencia (ignorada por Git)
results/                 salida generada (ignorada), con la misma estructura de examples/
.claude/                 hooks, skills y subagentes de Claude Code del proyecto
```

Los contratos de import (`lint-imports`, en `pyproject.toml`) fijan las capas: `cli` → `engine` → `reporting | io |
setup` → `domain : design : detailing : drawing` → `codes | mechanics` → `model` → `errors`. Los dos perfiles son
independientes entre sí.

## Cómo correr las pruebas

Con el entorno del proyecto (`python -m venv .venv` y `pip install -e ".[dev,pdf,opt,cad]"`, como el CI: sin `cad`, las
pruebas del DXF se omiten en silencio), desde la raíz:

```console
pytest -n auto -rs    # suite completa en paralelo (D-124), unos 12 minutos; incluye las huellas; -rs lista las omitidas
ruff check .
mypy
lint-imports
```

- Un subconjunto: `pytest -k muro` o `pytest tests/test_retaining_wall_seismic.py`.
- Huellas: `tests/test_fingerprints.py`. Se regeneran con `STRUCTURELAB_UPDATE_FINGERPRINTS=1`, y solo con un cambio
  registrado en `docs/decisions.md`.
- Un ejemplo: `structurelab-rc run examples/<perfil>/<elemento>/<ejemplo>.json` (deja la salida en `results/`).

## Flujo de trabajo

- Antes de trabajar, registrar rama/SHA y cambios locales. No borrar trabajo del usuario ni archivos no versionados
  desconocidos; no cambiar permisos.
- Se trabaja solo en `main`, sin ramas (decisión del usuario, 2026-12-04). Los commits van directo a `main`, con la suite
  completa (`/cierre`) antes de cada push. Push solo cuando el usuario lo pida. Mensajes de commit descriptivos.
- Durante el trabajo, correr solo el subconjunto de pruebas afectado. La suite completa, con ruff, mypy, lint-imports y
  las huellas, se corre al cerrar (`/cierre`).
- Avisar al usuario antes de cualquier corrida que tome más de 2 minutos (la suite completa, las huellas, los diseños
  por tipologías, los worktrees de comparación), con lo que se corre y cuánto tarda, y no encadenar corridas largas sin
  su visto bueno.
- Cerrar cada tarea con: cambios, pruebas reales (comando y resultado), diferencias numéricas, riesgos y pendientes.
- Automatizaciones de Claude Code (`.claude/`):
  - Hook de protección: pide confirmación antes de editar lo congelado (`examples/**/pruebas/**`,
    `tests/fingerprints.json`, `tests/oracles/**/*.json`, sin distinguir mayúsculas) y niega `Set-Content`/`Add-Content`
    (y sus alias `sc`/`ac`) sobre `.py`, `.md` y `.json`; si falla, pregunta en lugar de dejar pasar.
  - Hook de ruff: corre `ruff check` sobre cada `.py` del repo editado y devuelve los hallazgos; avisa si no hay ruff.
  - `/cierre`: los controles de cierre y el reporte.
  - `/huellas`: regenera, clasifica y explica las huellas.
  - Subagente `revisor-normativo`: revisa un diff contra estas reglas.

## Módulo STM (bielas y tirantes)

Plan y estado en [docs/stm/SPEC.md](docs/stm/SPEC.md); decisiones en D-184. Además de las reglas generales:

- Por fases (F1 a F7 de la SPEC). No se pasa a la siguiente sin que pasen las pruebas de la anterior y sin aprobación
  del usuario.
- En cada fase: plan → pruebas (verificar que fallen) → implementación. No se modifican las pruebas para que pasen.
- Cada función con docstring que cite la ecuación y el artículo o la norma de donde sale.
- Fuente de verdad de los artículos: [docs/stm/NOTES.md](docs/stm/NOTES.md). No releer los PDF de `references/stm/`
  salvo que el usuario lo pida.
- Al cerrar cada fase, actualizar el checklist de la SPEC.

## Convenciones de código

- Python ≥ 3.12, tipado completo. mypy estricto en `codes/`, `mechanics/` y `domain/`.
- ruff con línea de 140 caracteres y las reglas de `pyproject.toml` (complejidad máxima 15). No hay formateador: no
  reformatear archivos.
- Identificadores en inglés; docstrings, comentarios, mensajes, memoria y documentación en español. Los nombres de las
  verificaciones (`Check.name`) van en español sin tildes (p. ej. «Flexion pantalla») y los glosa
  `reporting/glossary.py`.
- Los docstrings citan la decisión (`D-xxx`) y el numeral o la ecuación que implementan.
- Archivos en UTF-8. En Windows PowerShell no escribir código ni documentación con `Set-Content` o `Add-Content`: escriben
  en ANSI y dañan los acentos.
- Dependencias fijadas a versión exacta en `pyproject.toml`; no añadir ninguna sin necesidad demostrada.

## Arquitectura

Una fuente de verdad por concepto ([arquitectura](docs/architecture.md)).

- Fórmulas y constantes en `codes/<perfil>/<tema>.py`: funciones puras con el nombre de su ecuación o numeral. Sin
  lectura de archivos, sin imports de otras capas del paquete y sin imports del otro perfil.
- Ambos perfiles exponen los mismos módulos y nombres públicos. Una prueba de conformidad lo verifica.
- Elección de cláusula y armado de cada `Check` en `domain/<elemento>/`. `engine.py` solo orquesta. Las interfaces
  (CLI, futura web) llaman a `engine`; nunca calculan capacidades.
- `mechanics/` es neutro: equilibrio, compatibilidad, fibras, Icr. No conoce φ ni numerales.
- `model/ReinforcementLayout` es el contrato central: lo produce `design/`, lo evalúa `domain/` y lo consumen
  `detailing/` y `drawing/`.
- `detailing/` y `drawing/` son neutros: usan límites ya calculados por el perfil (ld, ganchos, separaciones) y no
  contienen fórmulas normativas.
- Sin respaldo cruzado: lo no implementado en un perfil devuelve `BLOCKED` ("no implementado en NSR-10"); nunca se usa
  la fórmula del otro perfil.
- No fusionar ecuaciones por parecido algebraico. NSR-10 deriva de ACI 318-08: aunque una ecuación coincida, cada
  perfil la define con su numeral.
- Las fuerzas llegan mayoradas (JSON o ETABS). No se generan combinaciones. En zapatas llegan además las cargas de
  servicio, en un Excel aparte, para la presión admisible y el contacto (D-052). En muros, cada caso declara sus
  factores (D-173, D-177).
- Lo que se importa de ETABS se liga y se nombra por el Unique Name, nunca por el Label, que puede repetirse entre pisos
  (D-182).
- Las propiedades que se derivan de las dimensiones (área, inercias, módulos, pesos) se calculan; nunca se declaran.
- Tablas (barras, ganchos, materiales) en `src/structurelab_rc/data/` como CSV o TOML, cargadas por
  `setup.load_engine()`. Nada de Excel versionado en `data/`; la excepción son los ejemplos reales de ETABS en
  `examples/etabs/`. Otra excepción es `data/plantilla.dxf`, la plantilla del DXF, sin datos de ningún proyecto: se
  carga con `setup.dxf_template()` y se rehace con `tools/make_dxf_template.py` (D-150).
- No añadir clases, servicios, registros o dependencias sin necesidad demostrada.
- Eliminar el código sustituido en la misma tarea; sin fachadas sin consumidores.

## Estados y exactitud normativa

- Estados: `PASS`, `FAIL`, `INCOMPLETE`, `BLOCKED`. Una sola agregación, en `domain/status.py`: `FAIL` prevalece sobre
  `INCOMPLETE`, este sobre `BLOCKED` y este sobre `PASS`.
- `PASS` solo para el alcance declarado, con todas las obligaciones cumplidas.
- No suponer valores por ausencia de datos: `INCOMPLETE` con error estructurado.
- Lo no implementado, o una fórmula que no vale para el caso, devuelve `BLOCKED` con su motivo.
- Los factores φ se leen del resultado, nunca como literal en la memoria ni en `reporting/`.

## Ejemplos, resultados y verificación

- `examples/<perfil>/<elemento>/*.json` versionados (en los elementos con varias tipologías, en
  `examples/<perfil>/<elemento>/<tipología>/`, D-146), entradas válidas y documentadas, con los mismos ejemplos y datos
  para los dos perfiles (solo cambian el perfil y el nivel sísmico equivalente). Las plantillas de ETABS van en la
  carpeta de su perfil y los Excel compartidos en `examples/etabs/<elemento>/`. Cada carpeta tiene un `LEEME.md` corto
  (ejemplos, sus comandos y lo propio del perfil); el README no lleva comandos. Los campos de entrada y salida se
  documentan una sola vez, en `docs/formatos/<elemento>.md`. `results/` es salida generada e ignorada, con la misma
  estructura de carpetas (D-058, D-121).
- Nombres: `<tipo>.json` con cargas declaradas y `<tipo>_etabs.json` con cargas de los Excel de ETABS (D-098).
- Los ejemplos de cada carpeta (y sus Excel) son del usuario para iterar: no se usan en pruebas y no se commitean sus
  cambios locales sin pedirlo. Pruebas, huellas y CI leen solo la copia congelada `pruebas/` de cada carpeta
  (`examples/<perfil>/<elemento>[/<tipología>]/pruebas/` y `examples/etabs/<elemento>/pruebas/`; en las pruebas, por
  `tests/frozen_examples.py`).
- Lo congelado cambia solo con un cambio registrado en `docs/decisions.md` (D-098): las copias de `pruebas/`, las
  huellas (`tests/fingerprints.json`) y los valores de referencia de los oráculos (`tests/oracles/**/*.json`).
- La huella de los ejemplos se calcula sobre el JSON de resultado, la memoria en texto, la cartilla y
  `<nombre>_drawing.json`, sin fecha. Nunca sobre el DXF ni el PDF.
- Cambios de cálculo requieren casos en el oráculo independiente (`tests/oracles/<perfil>/` o
  `tests/oracles/mechanics/`). Los oráculos no importan el paquete.
- No modificar valores de referencia para hacer pasar un cambio.
