# Hoja de ruta de StructureLab_RC

Solo lista lo que falta por implementar, en el orden en que se va a trabajar. Lo implementado está en el
[README](../README.md#estado) (resumen), en [docs/formatos/](formatos/) (detalle por elemento) y en
[decisions.md](decisions.md) (el porqué, decisión por decisión). Cada fase se cierra con plan aprobado, oráculo,
pruebas y huella antes de abrir la siguiente.

**Orden vigente (prioridad del usuario, 2026-11-12):** cimentaciones (tipos nuevos y su diseño, despiece y dibujo),
luego vigas, luego columnas, losas y muros. El diseño, el despiece y el dibujo se construyen en cimentaciones con piezas
neutras que después reutilizan las vigas.

## Siguiente

**Prioridad actual (decisión del usuario, 2026-12-04): módulo de bielas y tirantes (STM)** (D-184; plan, fases y
criterios en [docs/stm/SPEC.md](stm/SPEC.md)). Falta, en este orden:

1. **Tiempo del diseño STM del cabezal** (D-209, D-212, D-213): con el sismo completo, un diseño toma de 19 a 22 min; eran 12
   antes de D-213, que prueba primero las barras de la columna y después los pasadores. Quedan:
   - los intentos de más con las barras de la columna cuando no se anclan en ningún nivel;
   - el paso al LP completo cuando el conjunto inicial de barras no tiene solución (de 15 a 25 s por pasada);
   - el tope de tiempo de la búsqueda, que se excede en lo que tardan las evaluaciones en curso.

   **En curso (D-214):** escenarios sin repetir y repartidos entre procesos, con resultados idénticos. El código está escrito y falta
   medirlo, compararlo con la base y cerrarlo; estado en [stm/D-214-en-curso.md](stm/D-214-en-curso.md).
2. **Entrada de la columna por el bloque de compresión** (D-210, opción 1b): con excentricidad grande, las barras verticales se
   dimensionan hoy para más tracción que la del bloque (852 frente a 237 kN con e = 395 mm).
3. **F5c, combinaciones desde cargas base:** diferida hasta después de F6 (decisión del usuario, 2026-12-09).
4. **Costo de las regiones 2D:** aplazado (D-211).

Abiertos del STM 3D (D-203, D-204), para el diagnóstico (medidos en D-209):

- **Cruces por ancho entre bielas:** quedan como FAIL de cabida. Ninguna vía medida (nudo en el cruce con reconexión,
  lazo externo de HG15, prohibir la biela más débil, subir `joint_fraction`) terminó sin cruces con el volumen ≤ 5 %.
  En F8b ninguna candidata se descartó solo por ellos.
- **Ángulos biela–tirante menores de 25°** en los nudos de los pilotes, por geometría (D-203).
- **Biela y tirante superpuestos** en la placa de la columna, **anclajes** de tirantes que terminan en nudos interiores y
  un **tirante vertical** a media altura bajo la columna (causas 4 a 6 de D-204).
- **Interferencia en planta** entre las barras verticales (de la columna, pasadores y pilotes) y las franjas y mallas: no se
  verifica, y la memoria lo dice (D-213).

Después, el usuario elige entre:

1. Las etapas B2 y B3 del diseño del muro.
2. Cerrar lo pendiente de cabezales (ver [Cabezales](#cabezales-sobre-pilotes)).
3. El siguiente tipo de cimentación (ver [Tipos nuevos](#tipos-nuevos-uno-por-vez-d-052-d-055)).
4. Franjas de refuerzo declaradas, con otro diámetro y separación, en la malla del cabezal por secciones (D-211).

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
10. Armado del STM del cabezal (D-213), con `cabezales/una_columna/cabezal_stm_sismo.json` (solo barras de la columna) y
    `cabezal_stm_escenarios.json` (barras de la columna y pasadores):
    - en AutoCAD, los cortes: el gancho sobre la pila inferior, la línea de cada grupo y la orientación de las patas;
    - en DL-NET, el largo de los arranques de la columna y de los pasadores;
    - si las barras de la columna de los ejemplos (12 #8 y 8 #8, ilustrativas) son razonables.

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

1. Verificación (D-176): talud con quiebre (cuña de prueba o Culmann) y cargas en franja o en línea (Das §12.7).
2. Diseño de menor costo, cada solución verificada (D-180), etapas que faltan:
   - **B2:** el corte de las barras de la pantalla (verticales no continuas, con ℓd y las extensiones del perfil); la
     pantalla de espesor variable como variable de la búsqueda (espesor en la corona y retiro de la cara exterior); la
     llave de cortante como variable (posición, ancho y profundidad) cuando el deslizamiento gobierne.
   - **B3:** el diseño por tipologías de varios muros (como las zapatas, D-069) y la entrada desde ETABS, si hace falta.
3. Despiece: el corte de barras en la pantalla (con el diseño, etapa B2 de D-180).

### Pendientes del voladizo

1. Sismo pseudoestático (D-177):
   - **Precisar las combinaciones de carga sísmicas** (pedido del usuario). Hoy cada caso declara sus factores. Falta
     fijar, por perfil:
     - qué combinaciones se declaran (las nueve situaciones de D-177);
     - el factor de H en el escenario 2 (0.9 si es permanente y contrarresta, ACI 5.3.8 y NSR-10 C.9.2.7);
     - si ΔPae y las inercias van con E = 1.0 (C.9-5 y C.9-7) o con otro factor.

     Los FS, el contacto y qa de cada situación ya son datos declarados (tabla H.6.9-1 de la NSR-10, decisión del usuario
     en D-177).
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

1. Piezas neutras que faltan en `design/`: barras en varias capas a partir de la envolvente de As requerido por estación; puntos de corte con ld y las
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
