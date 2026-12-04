# Hoja de ruta de StructureLab_RC

Solo lista lo que falta por implementar, en el orden en que se va a trabajar. Lo implementado está en el
[README](../README.md#estado) (resumen), en [docs/formatos/](formatos/) (detalle por elemento) y en
[decisions.md](decisions.md) (el porqué, decisión por decisión). Cada fase se cierra con plan aprobado, oráculo,
pruebas y huella antes de abrir la siguiente.

**Orden vigente (prioridad del usuario, 2026-11-12):** cimentaciones (tipos nuevos y su diseño, despiece y dibujo),
luego vigas, luego columnas, losas y muros. El diseño, el despiece y el dibujo se construyen en cimentaciones con piezas
neutras que después reutilizan las vigas.

## Siguiente

Hecha y cerrada la fase B1 del diseño del muro en voladizo (D-180, ver
[Muros de contención](#muros-de-contención-d-173)): suite completa 2221 passed y 6 skipped (2026-12-04), en
`feature/muro-diseno` sin push.

En curso: **el momento invertido de la base del muro** (ver
[Pendientes del voladizo](#pendientes-del-voladizo-después-de-las-fases-a-a-d)). Está propuesta la consulta y falta la
respuesta del usuario. Libera el diseño con las situaciones de construcción mayoradas.

Después, el usuario elige entre:

1. Las etapas B2 y B3 del diseño del muro.
2. Cerrar lo pendiente de cabezales (ver [Cabezales](#cabezales-sobre-pilotes)).
3. El siguiente tipo de cimentación (ver [Tipos nuevos](#tipos-nuevos-uno-por-vez-d-052-d-055)).

## Validaciones del usuario

1. Tipos de combinadas (D-157): revisar con un proyecto real el criterio de familia (separación a 1 mm, mismas secciones,
   linderos y `combined_design`) y la rejilla de posiciones de la base.
2. `.dli` en DL-NET con elementos tipo y estribos (D-159, D-160, D-161): abrir el del diseño por tipologías desde ETABS
   y revisar que el total de cada grupo multiplique por N (`10  5  24  9  14  5  3`) y que la longitud y el peso de cada
   estribo coincidan con la cartilla (L = 2·(b + h) + 2·g; en el de una rama, L = h + 2·g).
3. DXF de cabezales (D-166): abrirlo en AutoCAD y revisar los pilotes, sus cotas, el cuadro de pilotes y que los campos
   L de los alzados (MULTILEADER) se actualicen al estirar una barra.
4. Combinadas no rectangulares (D-164, D-167, D-169, D-170): abrir en DL-NET y en AutoCAD el `.dli` y el DXF de
   `zapata_combinada_trapecio`, `_planta_l`, `_planta_t`, `_planta_i`, `_trapecio_estribos`, `zapata_t_invertida_trapecio`
   y los diseños de `diseno_combinada_formas` y `diseno_t_invertida_formas`: las marcas de las barras y los estribos de
   longitud variable (una por medida), la piel inclinada, las cotas de la planta y su ubicación en la planta de
   localización.
5. Rapidez del diseño por tipologías (D-171): correr en el PC personal `structurelab-rc run
   examples/nsr_10/zapatas/tipologias/diseno_tipologias_etabs.json --profile` y comparar `medicion.json` con los tiempos
   de este PC.
6. Alertas de tipologías atípicas (D-172): con un proyecto real, revisar si los umbrales de `typology_alerts` señalan
   las tipologías que el ingeniero considera atípicas (`tipologias_estadistica.csv`, `alertas_columnas.csv` y la sección
   final de la memoria) y ajustarlos en la plantilla.
7. Entregables del muro en voladizo (D-175), con `muros/voladizo/muro_voladizo.json`:
   - en DL-NET, que el `.dli` lea las verticales L-U y U, las horizontales y las de la base, con las cantidades y
     longitudes de la cartilla;
   - en AutoCAD, el DXF con la planta nueva;
   - en la memoria, las presiones de cada caso y los diagramas de la pantalla, la puntera y el talón.
   - los ejemplos de la fase A2 (D-176): las figuras de presiones y resultantes por caso (plano AB o AC, suelo que cuenta
     como peso, cotas), el corte acotado de la geometría y el dibujo de la pantalla variable y de la llave.
8. Sismo del muro (D-177), con `muros/voladizo/muro_sismo.json`: la tabla del empuje sísmico por caso, las flechas de
   ΔPae y de la inercia en las figuras de cada caso, los diagramas de la pantalla con la inversión y los valores contra
   un cálculo propio (p. ej. una hoja de Mononobe–Okabe).
9. Diseño del muro, etapa B1 (D-180), con `muros/voladizo/diseno_muro_voladizo.json` y `diseno_muro_sismo.json`:
   - dos convenciones tomadas sin respuesta explícita:
     - el costo de cada muro en su largo, sin multiplicar por `quantity`;
     - el control del punto 7, implementado como se propuso;
   - si los resultados son razonables: el refuerzo elegido, `resumen.json` con las geometrías probadas, y el `proyecto.json`
     diseñado con su memoria.

## Cimentaciones

### Cabezales sobre pilotes

1. Diseño de cabezales de varias columnas.
2. Cobertura de oráculo: estados límite CRSI 4 a 6 con varias columnas, valor del perímetro común, importación con
   `column_station` y desarrollo con varias columnas (pendiente de la auditoría de D-145).

### Tipos nuevos, uno por vez (D-052, D-055)

Cada tipo entra primero con su verificación (y su entrada desde ETABS si aplica); después, su diseño, despiece y dibujo.

1. Medianera con viga de amarre (pausada; las preguntas abiertas se reformulan al empezar).
2. Zapata corrida bajo un muro (los criterios se revisan al empezar).
3. Zapatas escalonadas, rotadas y con pedestal de sección distinta a la columna.
4. Losas de cimentación.

### Zapata combinada en dos direcciones

1. Comportamiento en dos direcciones (ACI 13.3.4, capítulo 8): declararlo e implementar sus verificaciones (mínimo
   0.0018·Ag en cada dirección, separación 2h y 450 mm, sin torsión de viga, Av,min ni piel, y un criterio de reparto
   entre franjas de columna y centrales). Hoy se revisa en una dirección y se avisa si B ≥ ℓn (D-091).

### Nivel freático

1. Suelo bajo nivel freático: subpresión en la base, pesos sumergidos y pasiva con γ' (D-092). Antes de implementarlo,
   consultar cómo se declara, qué revisiones afecta y con qué presión se compara qa. El pedestal no aporta pasiva por
   decisión del usuario.

## Muros de contención (D-173)

Categoría propia, como zapatas o vigas (`examples/<perfil>/muros/<tipología>/`, `docs/formatos/muros.md`). Referencia de
los ejemplos: ACI MNL-17(21), capítulo 12 (en unidades inglesas, pasados a SI); empujes según B. M. Das, *Principles of
Geotechnical Engineering* SI, 8.ª ed., 2014, capítulo 13, sin simplificaciones.

### Voladizo

1. Fase A (cerrada el 2026-11-27, revisión del usuario pendiente), verificación del muro declarado (ejemplo 2 del
   manual): empuje activo o en reposo (Ka o Ko, calculado con
   Rankine o Coulomb a partir de los datos declarados, o declarado), estabilidad al volcamiento y al deslizamiento con
   la pasiva declarada, presiones bajo la base, pantalla como losa en una dirección (flexión, cortante, mínimos,
   separaciones y retracción), talón con carga neta y factor del relleno declarado, puntera y desarrollo de los
   pasadores. Cada caso declara sus factores de carga.
2. Fase A2 hecha (D-176): talud, sobrecarga, pantalla de espesor variable, muro sin puntera o sin talón y llave de
   cortante (ejemplos 3 a 6 del manual y 13.1 de Das). Pendientes: talud con quiebre (cuña de prueba o Culmann) y
   cargas en franja o en línea (Das §12.7).
3. Fase B: diseño de menor costo, cada solución verificada (D-180), por etapas:
   - **B1, hecha (2026-12-04):** puntera, talón, espesor de la base y espesor de la pantalla (constante), y el refuerzo
     de cada pieza por metro, con los casos declarados (estáticos, sísmicos y de construcción); concreto más acero con
     los precios declarados; verticales continuas. Ejemplos `diseno_muro_voladizo.json` y `diseno_muro_sismo.json`. Este
     último deja fuera las situaciones de construcción mayoradas porque en ellas el talón queda con el momento invertido
     (BLOCKED). Mientras ese momento no se verifique, un muro con esos casos no tiene solución.
   - **B2:** el corte de las barras de la pantalla (verticales no continuas, con ℓd y las extensiones del perfil); la
     pantalla de espesor variable como variable de la búsqueda (espesor en la corona y retiro de la cara exterior); la
     llave de cortante como variable (posición, ancho y profundidad) cuando el deslizamiento gobierne.
   - **B3:** el diseño por tipologías de varios muros (como las zapatas, D-069) y la entrada desde ETABS, si hace falta.
4. Fase C: despiece. Hecho para el muro verificado (D-175): cartilla con el largo declarado, marcas y empalmes.
   Pendientes:
   - El corte de barras en la pantalla (con el diseño, etapa B2 de D-180).
5. Fase D: dibujo. Hecho para el muro verificado (D-175), en DXF y SVG y en el formato de las zapatas:
   - las láminas de geometría y de detallado del plano de muros de referencia;
   - la planta del muro;
   - las presiones de cada caso y los diagramas de V y M de la memoria.

   Con esto el muro tiene los mismos entregables que las zapatas y los cabezales.

### Pendientes del voladizo (después de las fases A a D)

1. Sismo pseudoestático (D-177), hecho: M–O y Chu rotado según la teoría y el talón, inercias de lo que entra como
   peso, escenarios 1 y 2 con ±kv, construcción sin relleno y la cara exterior de la pantalla. Pendientes:
   - **Precisar las combinaciones de carga sísmicas** (pedido del usuario). Hoy cada caso declara sus factores. Falta
     fijar, por perfil:
     - qué combinaciones se declaran (las nueve situaciones de D-177);
     - el factor de H en el escenario 2 (0.9 si es permanente y contrarresta, ACI 5.3.8 y NSR-10 C.9.2.7);
     - si ΔPae y las inercias van con E = 1.0 (C.9-5 y C.9-7) o con otro factor.

     Los FS, el contacto y qa de cada situación ya son datos declarados (tabla H.6.9-1 de la NSR-10, decisión del usuario
     en D-177).
   - **En curso: el momento invertido de la base.** El talón queda con tracción abajo en la construcción sin relleno, y
     cualquier momento invertido de la base (fase A) da hoy BLOCKED. Por eso el diseño B1 no tiene solución con las
     situaciones de construcción mayoradas, y `diseno_muro_sismo.json` las deja fuera.
     - Propuesta (alternativa A, como la pantalla en D-177): el talón con M < 0 se revisa con `base.bottom` y la puntera
       con M < 0 con `base.top` («Flexion talon, cara inferior» y «Flexion puntera, cara superior», con su deformación
       neta), sin mínimo ni separación nuevos.
     - Sin puntera, las barras inferiores se desarrollan del lado de la pantalla.
     - Va con un oráculo en `derive_wall_base.py`, `diseno_muro_sismo.json` con las nueve situaciones, el cambio de
       huellas de `muro_sismo` y una D-181.
     - Alternativas: B, A más el agrietamiento con el momento de servicio invertido; C, dejarlo BLOCKED (contradice el
       punto 5 de D-180).
   - **Por definir: el FS al volcamiento con fuerzas de signo contrario** (revisión del subagente, 2026-12-02). Hoy cada
     fuerza horizontal se clasifica por su sentido: alrededor del extremo del talón, un ΔPae horizontal negativo (Coulomb
     en el escenario 2) suma al momento volcador mientras Pa suma al resistente, en vez de restarse del empuje. Las
     verticales hacia arriba (kv hacia arriba) restan del resistente en lugar de sumar al volcador. El momento neto, la
     excentricidad y las presiones no cambian, pero el FS sí. Decidir entre:
     - clasificar por fuerza, como hoy;
     - netear primero el empuje (Pa + ΔPae) y las verticales de cada cuerpo.
   - Relleno parcial durante la construcción (1/3 y 2/3 de la altura).
   - Sismo con Ko o K declarado (Wood, 1973); hoy BLOCKED.
   - Relleno cohesivo y sobrecarga con sismo (referencia candidata: Ayman et al., 2025, J. Eng. Appl. Sci. 72:160, en
     `references/`).
2. Nivel freático en el relleno y bajo la base (subpresión y pesos sumergidos).
3. Carga axial en la pantalla (hoy se desprecia, del lado de la seguridad).
4. Relleno cohesivo (c' > 0, con la grieta de tracción); la primera fase exige relleno granular.

### Sótano

1. Muro de sótano apoyado en la losa o el entrepiso superior y en la cimentación (ejemplo 1 del manual), con su
   verificación, diseño, despiece y dibujo. Los criterios se revisan al empezar.

### Gravedad

1. Muro de gravedad con Rankine sobre el trasdós virtual o con Coulomb sobre su cara (casos 2 y 3 de la decisión 9 de
   D-173, Das 2016 §13.3, fig. 13.4b y c), con su verificación, diseño, despiece y dibujo. Sus ejemplos van en
   `examples/<perfil>/muros/gravedad/`, con los de iterar afuera y la copia congelada en `pruebas/`, como el voladizo.

## Vigas

### Verificación pendiente

1. Servicio: espesor mínimo y deflexiones; requieren cargas de servicio en la entrada (D-017, D-039). En ACI,
   fr = 0.62λ√f'c según la fe de erratas de 19.2.3.1 (D-067).
2. Torsión: reducción a φTcr en torsión de compatibilidad (ACI 22.7.3.2, NSR-10 C.11.5.2.2), Aℓ en la zona comprimida
   por flexión (ACI 9.5.4.5, NSR-10 C.11.5.3.9) y secciones huecas (ACI 22.7.7.1(b), NSR-10 C.11.5.3.1(b)); prolongación
   (bt + d) del refuerzo de torsión (ACI 9.7.5.3 y 9.7.6.3.2, NSR-10 C.11.5.6.3), desarrollo de Aℓ en los extremos (ACI
   9.7.5.4, NSR-10 C.11.5.4.3) y gancho de 135° de los estribos cerrados (ACI 25.7.1.6, NSR-10 C.11.5.4.2). Aplican a
   las vigas y a la viga larga de la zapata combinada (D-088); necesitan datos por tramo que la entrada por estaciones
   no trae.
3. Vigas de gran altura (D-089): desarrollo en los apoyos simples (ACI 9.9.4.5 y 9.9.4.6, NSR-10 C.12.10.6) y pandeo
   lateral (NSR-10 C.10.7.2). El puntal-tensor queda fuera del alcance por decisión del usuario.
4. Separación mínima del refuerzo (D-102): la separación libre entre las barras de cada capa (ACI 25.2.1, NSR-10
   C.7.6.1 y C.3.3.2(c), con `materials.max_aggregate` obligatorio) y la separación vertical libre entre capas de al
   menos 25 mm (ACI 25.2.2, NSR-10 C.7.6.2). En zapatas ya se revisa; en vigas el subcapítulo 6.2.2 de la memoria queda
   vacío hasta entonces.

### Requisitos sísmicos

Según el nivel declarado: Ve con momentos probables, zonas de confinamiento, límites de cuantía y geometría, empalmes
prohibidos y miembros que no hacen parte del sistema. Hoops (estribos de confinamiento, ganchos sísmicos en los dos
extremos) y crossties (ganchos suplementarios: gancho sísmico en un extremo y de al menos 90° en el otro) como piezas
propias, con el vocabulario del ACI 318-25 (D-161); el gancho de cada uno mide la g del estribo (D-160). Aceptación: un
ejemplo por nivel y perfil.

### Diseño

1. Piezas neutras que faltan en `design/` (ya están las barras para un As requerido, D-107, y los estribos cerrados,
   D-110): barras en varias capas a partir de la envolvente de As requerido por estación; puntos de corte con ld y las
   extensiones (d, 12db, punto de inflexión) que el perfil calcula; estribos por zona.
2. Diseño de vigas con esas piezas, los requisitos sísmicos y las secciones T; mejores soluciones ordenadas, cada una
   verificada.

### Despiece y dibujo

Sobre el despiece y el dibujo de las cimentaciones (formas, longitudes de corte, empalmes, marcas, cartilla, cantidades,
modelo de dibujo, DXF y SVG): alzado y secciones de la viga, estribos por zona, empalmes fuera de las zonas prohibidas y
secciones T. Las vigas declaran `quantity` y su tipo, y usan `detailing/units.py` para la cartilla de una unidad y de las
N unidades (D-159); sus estribos, la convención de D-160.

## Columnas, losas y muros

1. Columnas: P-M biaxial y confinamiento (el diagrama de interacción usará Pn = Pu/φ, D-024); factor ψr de estribos o
   espirales en el desarrollo (D-071). Su refuerzo transversal son ties (y hoops y crossties en zonas sísmicas), no
   stirrups (ACI 318-25 cap. 2, D-161).
2. Losas y muros, sobre el mismo `ReinforcementLayout`.
3. Interfaz web y API.

## Calidad (auditoría del 2026-12-02)

La auditoría de solo lectura (`results/auditoria.md`, local) dejó cinco problemas. El 1 (el CI no corría las pruebas
del DXF) y el 2 (el índice de decisiones) están resueltos. Quedan los problemas 3, 4 y 5:

- **Problema 3, huecos de los oráculos:**
  - El sismo del muro: resuelto el 2026-12-03 (D-177, control). `derive_wall_seismic.py` cubre ahora, en el muro
    completo, la sobrecarga, el talud, Coulomb con talón corto (AC), la llave de cortante con sismo, la pasiva solo hacia
    afuera, la base con el plano AC y la pantalla de espesor variable con su inercia.
  - Cabezales, tracción de servicio: en el caso E de `derived_pile_cap.json` (cabezal de tres pilotes), combinación
    0.6D + 0.7EX, el pilote P2 queda con R − ΔR < 0 y el programa lo reporta («Presion admisible del pilote: traccion»).
    El oráculo no lo lista y hoy solo lo fija una prueba de caracterización (`tests/test_pile_cap_units.py`). Agregarlo a
    `derive_pile_cap.py`: es estática de cabezal rígido, R = P/n ± M·x/Σx², fácil de calcular de forma independiente.
- **Problema 4, dibujos y figuras verificados sobre todo por la huella.** La huella detecta un cambio pero no dice si
  el dibujo está bien. Agregar aserciones de geometría clave:
  - en las vistas del muro (`domain/retaining_wall/drawing.py`): cotas, posición de las barras y sombreado del relleno;
  - en las figuras SVG (`reporting/figures.py`): flechas y cotas de las presiones por caso y diagramas;
  - en el contenido de la memoria (`reporting/document.py`): las tablas clave de cada elemento.
- **Problema 5, módulos grandes y funciones cerca del límite de complejidad:**
  - `reporting/document.py` (más de 1700 líneas) junta la memoria de todos los elementos;
  - `design/footing/combined.py` (unas 1700) junta el diseño de las combinadas;
  - en `engine.py`, `_detailing` y `run_plan` tienen complejidad 14 y 13 (el límite de ruff es 15).

  Separar por elemento (p. ej. `reporting/document/<elemento>.py`) y repartir `_detailing` por elemento antes de que el
  próximo elemento (sótano o gravedad) pase el límite. Sin cambiar resultados: las huellas deben quedar iguales.

Pendiente de D-179 (ACI 318-25 13.2.6.1 cubre «bearing effects»):

- **El contacto de los casos estáticos** (zapatas y muros) sigue citando `CONTACT_CLAUSE` de
  `domain/footing/service.py` («D-052, mínimo declarado por el usuario»), común a los dos perfiles. Para que en el ACI cite
  13.2.6.1, llevar el numeral del contacto a `codes/<perfil>/` (el ACI con 13.2.6.1, la NSR-10 con el suyo) y usarlo en
  `domain/footing/service.py` y en `domain/retaining_wall/stability.py`. Cambiarían los textos de numerales de todas las
  zapatas y muros ACI (y quizá de los cabezales, si comparten el contacto): huellas de muchos ejemplos, solo en textos.

Pendientes menores de la revisión del PR de `mejora/auditoria` (2026-12-02):

- **Tema del índice de decisiones** (`tools/make_decisions_index.py`): compara subcadenas, así que «en t» coincide con
  «en torsión» y «en tracción», y «ala» con «paralelo»; D-036, D-124 y D-131 quedan en un tema equivocado. Comparar por
  palabra completa (`\b…\b`), dejando como prefijo las claves que lo son (`tipolog`), y regenerar el índice.
- **Hook de protección** (`.claude/hooks/proteger.py`):
  - falsos positivos: niega un comando que solo menciona «Set-Content x.md» dentro de un texto, p. ej. un mensaje de
    commit en un here-string o un script de Python en una cadena (salida: escribir el texto con la herramienta Write);
  - evasión: una ruta guardada en una variable (`Set-Content $f`) o archivos `.toml` y `.csv` no se detectan.

  Analizar el comando con el tokenizador de PowerShell en lugar de una expresión regular, si los casos lo justifican.
- **`clasificar.py`, orden de versiones de GitHub Desktop:** mezcla números y texto en la clave de orden; una versión con
  sufijo no numérico lanzaría `TypeError`.

## Diferido

- Algoritmo genético: para la geometría de la zapata combinada y la T (con el refuerzo determinista actual y la cota de
  costo del concreto) y como mejora de la calidad del óptimo del diseño por tipologías, no del tiempo.
- Refactor del muro (revisión del subagente revisor-normativo, 2026-12-02): `heel_loads` y `wall_resultant` reciben el
  empuje estático y recalculan el del caso con `case_thrust` por dentro; `case_pressures` calcula el estático y lo pasa
  a las dos. Es idempotente y no cambia los resultados, pero repite el cálculo: pasar el empuje del caso ya calculado.
- Rendimiento (D-124): vectorizar el cálculo de las barras con NumPy si hace falta otro salto; flexión uniaxial en
  zapatas con M2 = 0 (cambia resultados en secciones asimétricas, requiere decisión).

## Referencias

- Páginas restantes de la fe de erratas del ACI 318-25 (C-016), cuando estén disponibles.
