# Decisiones y consultas abiertas

## Plantilla

```markdown
### D-000: título

- **Fecha:** AAAA-MM-DD
- **Problema:** qué hay que resolver.
- **Referencia:** numeral, ecuación o documento.
- **Alternativas:** opciones consideradas.
- **Consecuencias:** qué implica la opción elegida.
- **Decisión:** qué se resolvió y quién lo confirmó.
```

## Decisiones

### D-001: un perfil por proyecto

- **Fecha:** 2026-11-02
- **Decisión:** cada proyecto declara `aci-318-25` o `nsr-10`, y todo su cálculo sale de ese perfil. Los perfiles nunca se mezclan.

### D-002: nivel sísmico declarado por el usuario

- **Fecha:** 2026-11-02
- **Decisión:** el usuario declara el nivel en el vocabulario de su perfil, con una justificación textual que sale en la memoria. La app no lo deriva; solo valida que exista en el perfil.

### D-003: fuerzas mayoradas de entrada en la v1

- **Fecha:** 2026-11-02
- **Decisión:** las fuerzas llegan mayoradas desde JSON o ETABS. La v1 no genera combinaciones.

### D-004: sin respaldo cruzado entre perfiles

- **Fecha:** 2026-11-02
- **Decisión:** lo no implementado en un perfil devuelve `BLOCKED`. Nunca se usa la fórmula del otro perfil.

### D-005: la v1 cubre solo vigas

- **Fecha:** 2026-11-02
- **Decisión:** los demás elementos se incorporan después, en el orden de la [hoja de ruta](ROADMAP.md).

### D-006: precedencia de estados y agregación vacía

- **Fecha:** 2026-11-02
- **Decisión:** `FAIL` prevalece sobre `INCOMPLETE`, este sobre `BLOCKED` y este sobre `PASS`. `aggregate([])` devuelve `INCOMPLETE`, porque sin verificaciones no hay obligaciones cumplidas.

### D-007: valores de `data/rebar.csv`

- **Fecha:** 2026-11-02
- **Problema:** el catálogo de barras necesita valores confirmados antes de usarse en cálculo.
- **Referencia:** valores nominales propuestos a partir de ASTM A615/A615M y A706/A706M; el cotejo con NSR-10 y NTC 2289 lo hizo el usuario.
- **Consecuencias:** el área nominal de la #4 (129 mm²) difiere 1.8 % de la geométrica (126.7 mm²). Se conserva el valor nominal.
- **Decisión:** se aceptan los valores del archivo. Confirmado por el usuario.

### D-008: `Check` vive en `domain/`

- **Fecha:** 2026-11-02
- **Problema:** la hoja de ruta ponía `Check` en `model/`, pero `Check` necesita `Status`, que vive en `domain/status.py`, y `model` no puede importar `domain`.
- **Alternativas:** mover `Check` a `domain/`, o mover `Status` a `model/`. La segunda contradice que la agregación esté en `domain/status.py`, salvo que se separe el enum de la función.
- **Consecuencias:** `model` queda libre de estados y el contrato de capas no cambia. `AGENTS.md` ya ubica el armado de `Check` en `domain/`.
- **Decisión:** `Check` se define en `domain/`. Confirmado por el usuario.

### D-009: fuentes del oráculo de flexión

- **Fecha:** 2026-11-02
- **Problema:** `mechanics` necesita referencias que no salgan del propio código.
- **Referencia:** ACI MNL-17(21), vol. 1, cap. 7, ejemplos 2, 3 y 5 (basado en ACI 318-19).
- **Alternativas:** usar solo el manual, que no cubre la T con bloque en el alma ni el acero a compresión, o completarlo con derivaciones.
- **Consecuencias:** el manual valida la mecánica, no ACI 318-25 ni NSR-10. No hay caso del manual para el momento nominal Mn: lo validan solo los casos derivados.
- **Decisión:** usar el manual donde cubre y casos derivados con solución cerrada donde no, marcados como tales. Confirmado por el usuario.

### D-010: β1 entre 55 y 56 MPa en NSR-10

- **Fecha:** 2026-11-02
- **Problema:** a 55 MPa, ACI da 0.65 y el texto de NSR-10 da 0.657. El comentario CR10.2.7 de NSR-10 habla de 0.65 para más de 55 MPa.
- **Referencia:** ACI CODE-318-25, Tabla 22.2.2.4.3; NSR-10 C.10.2.7.3 y CR10.2.7.
- **Alternativas:** seguir el texto del reglamento o el comentario.
- **Consecuencias:** los perfiles difieren hasta 1.1 %, solo en ese tramo.
- **Decisión:** seguir el texto del reglamento; el comentario no es norma. Confirmado por el usuario.

### D-011: unidades y tolerancia del oráculo del manual

- **Fecha:** 2026-11-02
- **Problema:** el manual está en unidades inglesas y redondea en pasos intermedios.
- **Alternativas:** convertir constantes normativas o solo los datos de los ejemplos.
- **Consecuencias:** el mayor desvío frente al manual es 0.74 %. Una tolerancia de 1 % no distinguiría errores menores.
- **Decisión:** convertir solo datos y resultados de los ejemplos (25.4 mm/in, 6.894757e-3 MPa/psi), con β1 = 0.80 del manual, y comparar con ±1 % sobre el valor impreso. Confirmado por el usuario.

### D-012: concreto desplazado y raíz del equilibrio

- **Fecha:** 2026-11-02
- **Problema:** una capa de acero dentro del bloque de compresión desplaza concreto. Al descontarlo, la fuerza salta cuando el bloque alcanza la capa, y puede haber más de una raíz de equilibrio.
- **Referencia:** las normas exigen equilibrio y compatibilidad (ACI 22.2.1, NSR-10 C.10.2.1), sin tratar este detalle numérico.
- **Alternativas:** no descontar el concreto desplazado, lo que sobrestima la compresión, o descontarlo.
- **Consecuencias:** solo cambia el resultado con acero a compresión dentro del bloque.
- **Decisión:** descontarlo y tomar la menor raíz. Confirmado por el usuario.

### D-013: límites de la validación de entrada

- **Fecha:** 2026-11-02
- **Problema:** hay que decidir qué capa valida contra la norma y qué pasa fuera de sus rangos.
- **Alternativas:** validar en `model`, que no puede importar `codes`, o en `domain`.
- **Consecuencias:** por debajo de 17 MPa ningún perfil define β1 y la entrada se rechaza, en lugar de suponer un valor. Una demanda ausente da `INCOMPLETE`.
- **Decisión:** `model` valida la forma y `domain` la coherencia con el perfil. El usuario declara el perfil y el nivel; εcu, β1, 0.85 y Es salen del perfil. Confirmado por el usuario.

### D-014: referencias de NSR-10 para la Fase 2

- **Fecha:** 2026-11-04
- **Problema:** la Fase 2 pide ejemplos de referencia en ambos perfiles, y no hay una fuente con ejemplos resueltos de NSR-10.
- **Referencia:** Wight, *Reinforced Concrete: Mechanics and Design*, 9.ª ed. (`references/`). Se basa en ACI CODE-318-25 y trae la mayoría de sus ejemplos en unidades inglesas.
- **Alternativas:** conseguir una fuente publicada de NSR-10, usar casos derivados a mano, o tomar los resultados de Wight.
- **Consecuencias:** Wight no aplica NSR-10. Donde NSR-10 difiere de ACI 318-25 (por ejemplo φ, β1 entre 55 y 56 MPa o Vc), sus resultados no tienen por qué coincidir con el perfil.
- **Decisión:** tomar los resultados de Wight como referencia del perfil `nsr-10`. Si un resultado no coincide, se reporta al usuario con la cláusula, el valor del libro y el valor del perfil, antes de modificar código o casos para hacerlo coincidir. Confirmado por el usuario.

### D-015: unidades y tolerancia de los ejemplos de Wight

- **Fecha:** 2026-11-04
- **Problema:** la mayoría de los ejemplos de Wight están en unidades inglesas.
- **Referencia:** D-011 y D-014.
- **Decisión:** igual que D-011: convertir solo datos y resultados de cada ejemplo (25.4 mm/in, 6.894757e-3 MPa/psi), sin convertir constantes normativas, y comparar con ±1 % sobre el valor impreso. Confirmado por el usuario.

### D-016: la Fase 2 se entrega en subfases

- **Fecha:** 2026-11-04
- **Decisión:** dividir la Fase 2 en 2A (flexión), 2B (cortante), 2C (torsión), 2D (servicio), 2E (ETABS) y 2F (memorias y huella). Cada subfase se cierra con su oráculo y la CI en verde. La huella empieza en 2F, sobre el JSON de resultados y la memoria en texto. Confirmado por el usuario.

### D-017: deflexiones pendientes

- **Fecha:** 2026-11-04
- **Problema:** las deflexiones requieren momentos de servicio, y la entrada solo trae fuerzas mayoradas.
- **Alternativas:** ampliar la entrada con momentos de servicio, o dejar las deflexiones para después.
- **Decisión:** dejarlas pendientes y anotarlas en la hoja de ruta. 2D cubre solo control de fisuración y espesor mínimo. Confirmado por el usuario.

### D-018: el archivo de ETABS llega en Excel

- **Fecha:** 2026-11-04
- **Decisión:** la importación de 2E lee el archivo de ETABS en formato Excel, porque es el formato en que el usuario siempre lo tiene. Confirmado por el usuario.

### D-019: tope de fy en As,min de ACI

- **Fecha:** 2026-11-04
- **Problema:** el PDF de ACI CODE-318-25, que está en SI, limita fy en 9.6.1.2 a "80,000 psi".
- **Alternativas:** convertir a 551.6 MPa, o usar 550 MPa, el valor que el mismo documento usa en SI en sus demás límites.
- **Decisión:** 550 MPa. Confirmado por el usuario.

### D-020: deformación de fluencia εty

- **Fecha:** 2026-11-04
- **Referencia:** ACI 21.2.2.1; NSR-10 C.10.3.3.
- **Decisión:** εty = fy/Es en ambos perfiles, que es la regla general. No se usa el valor 0.002 que ambas normas permiten para acero de 420 MPa. Confirmado por el usuario.

### D-021: viga isostática con el ala a tracción

- **Fecha:** 2026-11-04
- **Referencia:** ACI 9.6.1.2; NSR-10 C.10.5.2.
- **Decisión:** el miembro declara de forma opcional si es isostático. Solo se exige en vigas T con momento negativo; si falta en ese caso, As,min queda `INCOMPLETE`. Confirmado por el usuario.

### D-022: excepción del tercio adicional de As,min

- **Fecha:** 2026-11-04
- **Referencia:** ACI 9.6.1.3; NSR-10 C.10.5.3.
- **Decisión:** no se implementa por ahora y queda pendiente en la hoja de ruta. Si As < As,min, la verificación devuelve `BLOCKED` ("no implementado"), porque la excepción podría levantar el incumplimiento. Confirmado por el usuario.
- **Resuelta por D-081 (2026-11-10):** la excepción se implementa en el acero mínimo de vigas (M3 y M2).

### D-023: lectura del Excel de ETABS

- **Fecha:** 2026-11-04
- **Decisión:** leer el `.xlsx` con la biblioteca estándar (`zipfile` y `xml`), sin añadir dependencias. Se versiona `examples/etabs/Element Forces - Beams.xlsx` como ejemplo real de entrada, y `AGENTS.md` aclara que la regla "Nada de Excel versionado" aplica a las tablas de `data/`. Confirmado por el usuario.

### D-024: carga axial en la flexión de vigas

- **Fecha:** 2026-11-04
- **Problema:** cómo incluir la carga axial mayorada en la resistencia a flexión de una viga.
- **Referencia:** ACI 9.5.1.1, 9.5.2.1, 21.2.2 y 22.2.1.1; NSR-10 C.10.3.1 y C.10.3.5.
- **Alternativas:** Pn = Pu/φ, iterando φ, o Pn = Pu.
- **Consecuencias:** con tracción axial, Pn = Pu sobrestima Mn frente a Pu/φ (cerca de 2 % en el ejemplo revisado); con compresión, lo subestima un poco.
- **Decisión del usuario:** en vigas, el equilibrio usa Pn = Pu, porque se busca el momento resistente del miembro sometido a la carga P. No se itera φ. Se aplica en ambos perfiles. Pu siempre es dato (si falta, `INCOMPLETE`); compresión positiva en el JSON (ETABS se invierte al importar); los momentos se toman respecto al centroide de la sección bruta, donde ETABS aplica P. Si Pu ≥ 0.10 f'c·Ag, la estación queda `BLOCKED`, porque el miembro no puede tratarse como viga. Cada miembro declara su tipo (`beam`, `column`, `footing`, `wall` o `slab`); los tipos distintos de viga quedan `BLOCKED` hasta que se implementen.
- **Para columnas (v2):** el diagrama de interacción usará Pn = Pu/φ, por indicación del usuario.

### D-025: refuerzo de tracción para As,min

- **Fecha:** 2026-11-04
- **Problema:** con el eje neutro muy alto (vigas T a momento positivo), las barras cercanas a la cara comprimida quedan a tracción y bajarían la d usada en As,min.
- **Referencia:** ACI 9.6.1.2; NSR-10 C.10.5.1. Ambas usan d, la distancia al centroide del refuerzo de tracción.
- **Alternativas:** contar solo las capas a tracción de la mitad traccionada, o todo el acero a tracción.
- **Decisión del usuario:** para As,min cuenta todo el acero a tracción en el estado nominal, y d es su centroide, pero no menor que 0.8h (D-043). En la viga T de ejemplo a momento positivo, As = 1928 mm², el centroide queda a 361.5 mm y d = 0.8h = 400 mm, así que As,min = 400 mm².
- **Revisada por D-081 (2026-11-10):** As,min cuenta solo el acero a tracción más allá de la mitad de la altura desde la cara comprimida; d sigue sin bajar de 0.8h.

### D-026: As,min frente a los ejemplos de Wight

- **Fecha:** 2026-11-04
- **Problema:** cuando rige la expresión 1.4·bw·d/fy, As,min difiere de +1.1 % a +1.8 % de Wight (ejemplos 4-1, 4-3 vigas 1 y 3, 4-4, 4-6 y 5-3).
- **Causa:** Wight usa 200 psi (1.379 MPa) y la versión SI de ambas normas usa 1.4 MPa, más el redondeo del libro.
- **Decisión del usuario:** la diferencia es aceptable. El oráculo de Wight compara As,min con 2 % y el resto de magnitudes con 1 % (D-015).

### D-027: el refuerzo longitudinal de torsión no es As de flexión

- **Fecha:** 2026-11-04
- **Problema:** en 2C aparecerán barras longitudinales de torsión (Al), que no deben confundirse con el refuerzo de flexión.
- **Referencia:** ACI 9.5.4.3 (el refuerzo de torsión se suma al requerido por Vu, Mu y Pu) y 9.5.4.5 (reducción de Al en la zona comprimida por flexión). El numeral equivalente de NSR-10 se verificará en 2C.
- **Decisión del usuario:** las barras de Al no cuentan como As en ninguna verificación de flexión (φMn, εt y As,min). Se implementa en 2C: cada capa del armado declarará su función (flexión o torsión) y la flexión solo usará las capas de flexión.

### D-028: tipo de concreto y factor λ

- **Fecha:** 2026-11-05
- **Referencia:** ACI 19.2.4; NSR-10 C.8.6.1.
- **Decisión:** los materiales declaran de forma obligatoria el tipo de concreto (`normalweight` o `lightweight`). En la v1 solo se verifica concreto de peso normal (λ = 1); con concreto liviano, el cortante queda `BLOCKED`, sin suponer λ. Confirmado por el usuario.

### D-029: Vc en ACI con Av ≥ Av,min

- **Fecha:** 2026-11-05
- **Referencia:** ACI Tabla 22.5.5.1, filas (a) y (b), que la norma permite usar indistintamente.
- **Decisión:** se toma la mayor de las dos expresiones y se informa Vc. Con Av < Av,min se usa la fila (c), con el efecto de tamaño λs. Además, sin tracción axial neta, Vc no se toma menor que 0.083λ√f'c·bw·d, como permite 22.5.5.1.1. Confirmado por el usuario.

### D-030: Vc en NSR-10

- **Fecha:** 2026-11-05
- **Referencia:** NSR-10 C.11.2.1 (método simple) y C.11.2.2 (método detallado, con ρw, Vu·d/Mu y carga axial).
- **Decisión del usuario:** se calculan ambos métodos y se toma el mayor. Con tracción axial, el método simple da Vc = 0 (C.11.2.1.3) y rige el detallado (C.11-8); así no hace falta juzgar si la tracción es "significativa".

### D-031: coeficiente de ACI 9.6.3.1

- **Fecha:** 2026-11-05
- **Problema:** el PDF en SI escribe la condición como "Vu > φλ√f'c·bw·d", sin coeficiente, que es la forma de la versión en psi.
- **Alternativas:** usar 1.0 literal, o 0.083, el equivalente en SI que el mismo documento usa en 22.5.5.1.1 y en el umbral de torsión.
- **Decisión:** Av,min se exige si Vu > φ·0.083λ√f'c·bw·d. Confirmado por el usuario.

### D-032: alcance del cortante en 2B

- **Fecha:** 2026-11-05
- **Decisión:**
  - El umbral de torsión (ACI 9.5.4.1 y Tabla 22.7.4.1(a); NSR-10 C.11.5.1) se adelanta a 2B. Si Tu ≥ φTth, el cortante de la estación queda `BLOCKED` hasta 2C. El umbral se calcula con la sección del alma (bw·h), que nunca da un valor mayor que el de la norma con alas.
  - La excepción de Av,min para viga integral con losa solo se aplica a vigas T, porque su ala da el espesor de la losa.
  - La sección crítica la elige el usuario con sus estaciones (ACI 9.4.3.2, NSR-10 C.11.1.3); la aplicación no la reubica.
  - d y ρw salen del acero a tracción del estado nominal a flexión (D-025).
  - fyt se limita a 420 MPa (ACI Tabla 20.2.2.4(a) para estribos de barra; NSR-10 C.11.4.2).
  - El recubrimiento libre a los estribos (`cover`) es dato de la sección; ACI lo usa para la separación de ramas a lo ancho y 2C para la torsión.

  Confirmado por el usuario.

### D-033: Vc y Av,min frente a los ejemplos de cortante de Wight

- **Fecha:** 2026-11-05
- **Problema:** Vc difiere de +1.7 % a +2.4 % de Wight, la separación requerida por resistencia de +1.0 % a +3.7 % y la separación máxima por Av,min −4.8 % (6-1M) y −1.7 % (6-1).
- **Causa:** el libro usa 2√f'c en psi (0.166√f'c en MPa) o 1/6 para Vc, y 1/3 MPa o 50 psi para Av,min; la versión SI de ambas normas usa 0.17 y 0.35.
- **Decisión del usuario:** la diferencia es aceptable. El oráculo de cortante de Wight compara Vc y la separación por resistencia con 4 %, la separación por Av,min con 5 % y el resto con 1 % (D-015).

### D-034: entrada para torsión

- **Fecha:** 2026-11-05
- **Decisión:**
  - Cada capa del armado declara su función (`role`: `flexure` o `torsion`). La flexión solo usa las capas de flexión, y Aℓ solo las de torsión (D-027).
  - Cada estribo declara si es cerrado (`closed`). La torsión exige estribos cerrados (ACI 9.7.6.3.1, NSR-10 C.11.5.4.1); si no lo son, la verificación transversal da `FAIL`.
  - θ = 45° en ambos perfiles (ACI 22.7.6.1.2, NSR-10 C.11.5.3.6).
  - Las reducciones permitidas (Tu a φTcr en torsión de compatibilidad, y Aℓ en la zona comprimida) y las secciones huecas quedan pendientes en la hoja de ruta.

  Confirmado por el usuario.

### D-035: barras de esquina y área de Aℓ

- **Fecha:** 2026-11-05
- **Problema:** ACI 9.7.5.1 y NSR-10 C.11.5.6.2 piden al menos una barra longitudinal en cada esquina de los estribos, y con D-027 esas barras suelen ser de flexión.
- **Alternativas:** (A) cumplir las esquinas con cualquier barra longitudinal y contar para Aℓ solo las barras de torsión; (B) acreditar a Aℓ el sobrante de As en las esquinas; (C) exigir barras de torsión en las esquinas, lo que es físicamente imposible.
- **Decisión del usuario:** opción A. La distribución se verifica con todas las capas: al menos dos barras en las capas extremas, separación ≤ 300 mm en esas capas y entre capas consecutivas. El diámetro mínimo se exige a las barras de torsión.

### D-036: alas en torsión

- **Fecha:** 2026-11-05
- **Referencia:** ACI 9.2.4.4; NSR-10 C.11.5.1.1 y C.13.2.4.
- **Decisión:**
  - Las secciones con ala declaraban `flange_sides` (1 para viga L, 2 para viga T); desde D-045 declaran los salientes a cada lado.
  - Acp y pcp se calculan con el saliente efectivo por lado, el menor entre el saliente real, h − hf y 4hf. Las alas se ignoran si reducen Acp²/pcp.
  - Así se calculan el umbral de torsión, que reemplaza el umbral solo con el alma de D-032, y Aℓ,min.
  - Aoh y ph salen solo del alma, porque los estribos cerrados están en ella.

  Confirmado por el usuario.

### D-037: combinación de cortante y torsión en los estribos

- **Fecha:** 2026-11-05
- **Referencia:** ACI 9.5.4.3 y 22.7.6.1; NSR-10 C.11.5.3.8 y CR11.5.3.8.
- **Decisión:**
  - Si Tu ≥ φTth, la resistencia a cortante, Av,min y la separación de 2B se reemplazan por sus versiones combinadas.
  - Se exige Av/s + 2At/s ≤ n·Ab/s, y At/s ≤ Ab/s, porque solo las ramas exteriores resisten torsión.
  - La separación es la menor entre la de cortante y la de torsión (ph/8 y 300 mm).
  - Aℓ requerido usa la formulación de cada perfil: ACI 22.7.6.1(b) y NSR-10 (C.11-22), que coinciden con θ = 45°.
  - Aℓ,min usa el At/s requerido, como Wight.

  Confirmado por el usuario.

### D-038: Aℓ,min frente al ejemplo 7-2 de Wight

- **Fecha:** 2026-11-05
- **Problema:** Aℓ,min sale 0.526 in² frente a 0.51 in² del libro (+3.2 %).
- **Causa:** el libro usa 5√f'c (psi), que equivale a 0.415√f'c en MPa; ambas normas en SI usan 0.42√f'c, y la resta de At/s·ph amplía la diferencia relativa.
- **Decisión del usuario:** la diferencia es aceptable. El oráculo de torsión de Wight compara Aℓ,min con 4 %.

### D-039: orden de las subfases

- **Fecha:** 2026-11-05
- **Decisión del usuario:** después de 2C siguen 2E (ETABS) y 2F (memorias y huella). La subfase 2D (servicio) queda pendiente.

### D-040: formato de las barras de cada capa

- **Fecha:** 2026-11-06
- **Problema:** una capa debe admitir diámetros distintos y posiciones libres, y el eje débil necesita la posición horizontal de cada barra.
- **Decisión:**
  - Cada capa lista sus barras de izquierda a derecha en `bars`, con dos formas.
  - Forma corta: solo las designaciones, repartidas de forma uniforme entre las esquinas interiores del estribo, a recubrimiento + estribo + db/2 de cada cara. Una barra sola va centrada.
  - Forma explícita: cada barra con su `z`, la distancia de la cara izquierda del alma a su centro.
  - Una capa usa una sola forma. Desaparecen `designation` y `count`.
  - `depth` es la profundidad de los centros de la capa.
  - La validación exige barras dentro del estribo y en orden.
  - La distribución de Aℓ (D-035) usa ahora las posiciones reales. Una barra ocupa la esquina si su centro está a no más de un diámetro de la posición de esquina.

  Confirmado por el usuario.

### D-041: eje débil (M2 y V3)

- **Fecha:** 2026-11-06
- **Decisión del usuario:**
  - Se verifican también M2 y V3.
  - La flexión se resuelve con un análisis biaxial por fibras: el polígono real de la sección, con sus alas, y el bloque equivalente con el eje neutro inclinado (c perpendicular al eje neutro, ACI 22.2.2.4.2 y NSR-10 C.10.2.7.2). Se verifica a carga axial constante (Pn = Pu, D-024), en la dirección del momento demandado. El mismo motor servirá para columnas.
  - El cortante V3 usa ancho h, d hasta el acero a tracción del estado girado y las ramas horizontales del estribo (2 si es cerrado, 1 si es abierto). En ACI se aplica la interacción de 22.5.1.10 y 22.5.1.11; NSR-10 verifica cada dirección por separado.
  - Con torsión, las ramas horizontales cumplen Av3/s + 2At/s ≤ (ramas horizontales)·Ab/s.
  - Las estaciones llevan `M2_kNm` y `V3_kN`, obligatorios como Pu (0 si no hay).
  - Se implementa en 2E.2, después de la importación desde ETABS (2E.1).

### D-042: importación desde ETABS

- **Fecha:** 2026-11-06
- **Decisión del usuario:**
  - Comando `import-etabs`: genera el JSON del proyecto a partir del Excel de ETABS y de una plantilla con perfil, nivel sísmico, materiales, secciones y tramos de armado.
  - Cada viga se identifica por su Unique Name.
  - Se usan todas las filas de tipo "Combination", con la opción de dar una lista; otros tipos de caso se rechazan.
  - Las filas "Max" y "Min" de las combinaciones con envolvente se tratan como dos estados de carga, como en el diseño de ETABS.
  - Las unidades se leen de la fila de unidades de la tabla, y se exigen m, kN y kN-m.
  - P se invierte para que la compresión sea positiva, y m se convierte a mm.
  - Toda estación debe quedar dentro de un tramo de armado de la plantilla; si no, la importación da error.

### D-043: d no menor que 0.8h

- **Fecha:** 2026-11-06
- **Problema:** con tracción axial y momento pequeño, casi toda la sección queda a tracción. Con D-025, d es el centroide de las barras superiores e inferiores juntas: en el ejemplo de ETABS, 192 mm en lugar de 440 mm. Eso reducía a la mitad el límite de separación d/2, y también Vc y el límite de la sección.
- **Referencia:** ACI 22.5 y NSR-10 C.11 definen d hasta el centroide del refuerzo a tracción, sin tratar secciones casi toda a tracción. ACI 22.5.2.1(a) permite d = 0.8h en columnas rectangulares.
- **Alternativas:** d de las barras de la mitad opuesta a la cara comprimida; mantener D-025; o d no menor que 0.8h.
- **Decisión del usuario:** en As,min, en el cortante y en la torsión, d es el centroide del acero a tracción del estado a flexión, pero no menor que 0.8h, en secciones rectangulares, T y L y en ambos perfiles. ρw usa esa misma d. El acero que cuenta sigue siendo todo el acero a tracción (D-025).

### D-044: ejes y signos de ETABS

- **Fecha:** 2026-11-06
- **Decisión del usuario:**
  - Se usan los ejes locales de ETABS: Y = eje 2 (vertical, hacia arriba), X = eje 3 (horizontal) y Z = eje 1 (eje del miembro), con Z = Y × X por la regla de la mano derecha de 2 a 3.
  - La posición de una estación a lo largo del miembro es `z`. La posición horizontal de una barra es `x`, medida sobre el eje 3 desde la cara del alma del lado −3; `depth` sigue midiéndose desde la cara superior.
  - M3 (`Mu_kNm`) positivo comprime la cara +2 (superior), comprobado con los datos del usuario. M2 (`M2_kNm`) positivo comprime la cara +3 (x = bw), comprobado por el usuario en ETABS.
  - Vu es V2 y `V3_kN` es el cortante horizontal. M2 y V3 son obligatorios como Pu (0 si no hay).
  - La importación pasa M2 y V3 con el signo de ETABS; solo P cambia de signo.

### D-045: salientes del ala y barras en el ala

- **Fecha:** 2026-11-06
- **Decisión del usuario:**
  - Una sección con ala declara `hf`, `overhang_x_neg` (saliente hacia −3) y `overhang_x_pos` (hacia +3), con 0 en el lado sin ala; reemplazan a `bf` y `flange_sides` (D-036).
  - La torsión aplica el saliente efectivo, el menor entre el real, h − hf y 4hf, a cada lado por separado.
  - Una barra de flexión puede quedar fuera del alma si está a la altura del ala (depth ≤ hf) y dentro de ella, con el recubrimiento en sus bordes. Las barras de torsión van dentro de los estribos.
  - Nueva forma de capa por separación, para la malla del ala: `{"designation": "#4", "spacing": 200, "from": x0, "to": x1}`.
  - Las barras del ala con `role: flexure` cuentan como As.

### D-046: flexión y cortante en los dos ejes

- **Fecha:** 2026-11-06
- **Decisión del usuario:**
  - La resistencia a flexión se verifica siempre con un motor biaxial por fibras: el polígono real de la sección, con sus alas, y las barras en su posición, con Pn = Pu (D-024), en la dirección de (Mu3, Mu2).
  - La εt mínima se verifica en tres estados: M3 solo, M2 solo y el biaxial.
  - As,min se verifica en los dos ejes. En el eje débil el ancho es h y d es el del estado girado, no menor que 0.8 veces el ancho total en esa dirección (bw, o bw más los salientes).
  - El cortante se verifica en las dos direcciones: V2 con ancho bw y ramas verticales, y V3 con ancho h y ramas horizontales. En ACI se aplica la interacción de 22.5.1.10 y 22.5.1.11; NSR-10 verifica cada dirección por separado.
  - La separación del eje débil se compara con su propia d. En ACI, la separación vertical entre ramas horizontales se compara con esa d.
  - Con torsión, las ramas horizontales cumplen Av3/s + 2At/s ≤ (ramas horizontales)·Ab/s.

### D-047: d del cortante V3

- **Fecha:** 2026-11-06
- **Problema:** con la regla de As,min del eje débil (d ≥ 0.8 veces el ancho total), una viga T con salientes grandes tendría una d del cortante V3 mucho mayor que la real, porque los estribos solo están en el alma. Eso aumentaría Vs, del lado inseguro.
- **Decisión:** en el cortante V3, d es el centroide del acero a tracción del estado de M2 solo, no menor que 0.8bw (el alma). As,min del eje débil mantiene 0.8 veces el ancho total (D-046), que solo aumenta el acero exigido. Confirmado por el usuario.

### D-048: separación de estribos en el eje débil

- **Fecha:** 2026-11-06
- **Problema:** con d del eje débil cercana a 0.8bw, el límite d/2 es de unos 120 mm en una viga de 300 mm de ancho. Aplicarlo siempre haría fallar casi cualquier viga aunque V3 sea 0.
- **Referencia:** ACI 9.7.6.2.2 y NSR-10 C.11.4.5 limitan la separación del refuerzo a cortante.
- **Decisión:** la separación y el Av,min del eje débil se verifican solo si V3 exige refuerzo, es decir, si |V3| supera el umbral de Av,min de esa dirección. Confirmado por el usuario.

### D-049: orientación del eje neutro cuando hay varias soluciones

- **Fecha:** 2026-11-06
- **Problema:** con M2 casi nulo, varias orientaciones del eje neutro, separadas menos de 0.3°, dan la misma dirección de momento. Ocurre por los saltos de fuerza cuando el bloque alcanza o deja una barra. La resistencia es la misma, pero εt del estado biaxial cambia un poco: en el ejemplo de ETABS, 0.01529 o 0.01560.
- **Decisión:** la búsqueda parte de la orientación estimada (θ = 90° − dirección del momento) y toma la solución que encuentra al avanzar desde ella, en pasos de 5° y con refinamiento por regula falsi. Si no encuentra un cambio de signo, recorre media vuelta. Así la búsqueda es 19 veces más rápida (94 s → 5 s en las 638 estaciones de ETABS) y elige la solución más cercana en los casos casi uniaxiales.

### D-050: memorias y resultados

- **Fecha:** 2026-11-06
- **Decisión del usuario:**
  - El comando `report` escribe en la carpeta de salida `resultado.json` (todo el detalle), `memoria.txt` y `memoria.pdf`.
  - El JSON y la memoria usan unidades de presentación (kN, kN·m, mm, MPa) y redondean a 6 cifras significativas; el cálculo interno no se redondea.
  - La memoria tiene datos y supuestos (con el nivel sísmico y su justificación), un resumen por miembro con la estación crítica de cada verificación, el detalle de todo lo que no cumple y el detalle de las estaciones críticas; `--full` agrega todas las estaciones.
  - La memoria se construye solo desde el resultado, así que φ, las capacidades y los numerales no se escriben como literales.
  - El PDF requiere el extra `pdf` (fpdf2); si no está, se generan los otros dos archivos con un aviso. Sus fuentes básicas solo admiten Latin-1, así que los caracteres fuera de ese rango se escriben con equivalentes en ASCII.

### D-051: huella de los ejemplos

- **Fecha:** 2026-11-06
- **Decisión del usuario:** la huella es el SHA-256 de `resultado.json` y `memoria.txt`, sin fecha, para los ejemplos de `examples/<perfil>/` y para el proyecto importado de ETABS. Se guarda en `tests/fingerprints.json` y la compara `tests/test_fingerprints.py`. Solo se actualiza (`STRUCTURELAB_UPDATE_FINGERPRINTS=1 pytest tests/test_fingerprints.py`) después de reportar un cambio de cálculo intencional.

### D-052: alcance y criterios de la v3 (zapatas)

- **Fecha:** 2026-11-07
- **Referencias:** ACI 318-25 cap. 13 (13.2.6, 13.2.7, 13.3) y NSR-10 C.15; presión del suelo según Bellos y Bakas (2017), `references/bellos2017.pdf`.
- **Decisión del usuario:**
  1. Alcance: zapata aislada rectangular de espesor constante sobre suelo, con una columna rectangular (las circulares o poligonales como cuadradas de igual área, ACI 13.2.7.3 y NSR-10 C.15.3), que puede ir desplazada del centro. Quedan pendientes las zapatas combinadas, medianeras con viga de amarre, losas de cimentación, pilotes, zapatas escalonadas y muros.
  2. Las cargas de servicio llegan en un Excel de ETABS distinto del de cargas mayoradas. Las de servicio se usan para la presión admisible y el contacto (ACI 13.3.1.1, NSR-10 C.15.2.2); las mayoradas, para el diseño estructural. No se generan combinaciones.
  3. En resistencia, la presión neta sale de las cargas de la columna: el peso de la zapata y del relleno se cancela con la reacción uniforme que produce. En servicio se suman; el usuario declara el peso unitario del concreto y del relleno y la altura del relleno, sin valores por defecto.
  4. Las fuerzas se declaran en la base de la columna y se trasladan al centroide de la base: M_base = M + V·(h + altura del pedestal) + P·desplazamiento de la columna. Convención global de ETABS: Z hacia arriba, ex = My/P y ey = −Mx/P.
  5. El contacto se verifica solo con las cargas de servicio: se reportan la región de Bellos y la fracción de contacto, y la verificación es FAIL si no hay equilibrio (la resultante sale de la base) o si la fracción de contacto es menor que el mínimo declarado por el usuario, que es un dato obligatorio. Gobierna la condición más exigente.
  6. El punzonamiento incluye la fracción γv·Msc del momento en los dos ejes (ACI 8.4.4.2 y 22.6, NSR-10 C.11.11.7); Msc es el momento de la columna menos el de la presión dentro del perímetro crítico.
  7. La presión para resistencia también sigue la distribución de Bellos con las cargas mayoradas, con levantamiento si lo hay (ACI R13.2.6.3, NSR-10 CR15.2), no la presión uniforme P/A.
  8. La malla superior se incluye desde la v3.

### D-053: implementación de la presión del suelo

- **Fecha:** 2026-11-07
- **Decisión:** `mechanics/soil_pressure.py` aplica las Ecs. 8 y 13 a 31 de Bellos y Bakas (2017) y describe la presión como el plano p0 + gx·x + gy·y recortado en cero, con origen en el centroide de la base. Usa 1/xn y 1/yn en lugar de los interceptos, que son infinitos cuando el eje neutro es paralelo a un lado. En la región B, la Ec. 28 se resuelve con Newton (1 a 4 iteraciones) en lugar de la iteración directa del artículo, que cerca del borde con la región C no llega a 10⁻⁶ en 500 pasos. `mechanics/polygon.py` reúne el recorte y las integrales exactas que usan la sección y la presión del suelo.
- **Verificación:** las fórmulas de las cinco regiones coinciden con un equilibrio resuelto por Newton, independiente del paquete, con error relativo de 10⁻¹¹ (`tests/oracles/derive_soil_pressure.py`), y con los casos frontera 1 a 5 del artículo.
- **Erratas del artículo, reportadas al usuario:**
  - En la Ec. 25 aparece (1/2 − |ex|/ly); por simetría con la Ec. 21 es (1/2 − |ex|/lx), y así se implementa.
  - La Tabla 1 no se usa como oráculo: en la combinación B, ey = −0.003 m no corresponde a las presiones de las esquinas, que implican |ey| ≈ 0.022 m (probablemente 0.023).

### D-054: peso propio en la presión mayorada y casos sin equilibrio (C-010)

- **Fecha:** 2026-11-07
- **Problema:** con la malla superior (D-052, punto 8), el momento negativo lo produce el peso de la zapata y del relleno sobre la zona sin contacto. Ese peso entra en la presión mayorada con el factor de carga muerta de cada combinación, que la aplicación no genera.
- **Decisión del usuario:**
  - La plantilla declara, para cada combinación mayorada, su factor de carga muerta; es un dato obligatorio. La presión mayorada sale de las cargas de la columna más el peso factorado de la zapata y del relleno. Con contacto total, el resultado en la malla inferior es el mismo que con la presión neta (D-052, punto 3), porque el peso uniforme se cancela.
  - Un caso mayorado cuya resultante sale de la base, o cuya carga total no es de compresión, es FAIL ("la resultante mayorada sale de la base").

### D-055: entrada de zapatas e importación de ETABS

- **Fecha:** 2026-11-07
- **Decisión del usuario:**
  1. La presión admisible se declara en kPa y los pesos unitarios en kN/m³; se convierten a MPa y N/mm³ al cargar.
  2. Las filas Max y Min de una combinación con envolvente son estados de carga distintos, como en vigas (D-042).
  3. lx va a lo largo de X global y ly a lo largo de Y global; las zapatas rotadas quedan pendientes.
  4. La plantilla agrupa los nudos en tipos de zapata: cada tipo lista sus Unique Name y declara dimensiones, columna, relleno, pedestal y mallas. El importador crea una zapata por nudo, con id `<tipo>-<Label de ETABS>` (reemplazado por D-182: `<tipo>-<Unique Name>`).
  5. Las propiedades que se derivan de las dimensiones (área, inercias, módulos de sección, núcleo central, volúmenes y pesos) se calculan y se reportan; nunca se declaran.
- **Implementación:**
  - Las tablas "Joint Reactions" dan la fuerza del apoyo sobre la estructura; la acción sobre la zapata es la opuesta: P = FZ, Vx = −FX, Vy = −FY, Mx = −MX y My = −MY, en la base de la columna.
  - El pedestal tiene la sección de la columna y el relleno ocupa el área de la base menos la de la columna en toda su altura.
  - Cada malla declara qué dirección va más cerca de la cara (`first`), porque eso define la d de cada dirección.
  - Mientras no existan V3C y V3D, cada zapata devuelve una verificación `BLOCKED`.

### D-056: verificación geotécnica de zapatas (V3C)

- **Fecha:** 2026-11-07
- **Referencias:** ACI 318-25 13.3.1.1 y NSR-10 C.15.2.2 (área de la base con cargas sin mayorar y presión admisible); Bellos y Bakas (2017) para la presión.
- **Implementación de D-052 (puntos 2 a 5):**
  - Por cada caso de servicio, la resultante en el centroide de la base suma la columna y los pesos sin mayorar: Mx_base = Mx − P·oy − H·Vy y My_base = My + P·ox + H·Vx, con H = h + altura del pedestal. El pedestal pesa en el eje de la columna y desplaza el relleno de esa área. ex = My_base/N y ey = −Mx_base/N.
  - "Presion admisible del suelo": pmax ≤ qa. Como los pesos de la zapata y del relleno están incluidos, pmax es la presión bruta y qa se compara como presión admisible bruta.
  - "Contacto con el suelo": la fracción de la base en contacto debe ser al menos el mínimo declarado. La razón que se reporta es el mínimo sobre la fracción, de modo que cumple con razón ≤ 1. La nota indica la región de Bellos.
  - Sin equilibrio (N ≤ 0 o resultante fuera de la base), las dos verificaciones del caso son FAIL.
  - Sin casos de servicio, la verificación es INCOMPLETE. Los casos mayorados no se usan para el contacto.
- **Oráculo:** `tests/oracles/derive_footing_service.py` calcula el momento como suma de r × F de cada fuerza, sin importar el paquete; 8 casos por perfil.

### D-057: sobrecargas superimpuestas y factores de carga por combinación

- **Fecha:** 2026-11-07
- **Decisión del usuario:** cada zapata declara una sobrecarga superimpuesta muerta y otra viva, en kN/m², sobre el relleno. qa es una presión admisible bruta (confirma D-056).
- **Consecuencia:** la carga viva no está en todas las combinaciones (SERVICIO 2 es D+EX+EZ) y su factor cambia entre las mayoradas (1.6, 1.0 o 0). Por eso cada caso, de servicio o mayorado, declara `dead_factor` y `live_factor`. En la plantilla de ETABS, `load_factors` da `{"dead", "live"}` para cada combinación de las dos tablas, y reemplaza a `dead_load_factors` (D-054).
- **Implementación:** las sobrecargas actúan sobre el área de la base menos la de la columna, como el relleno. dead_factor multiplica los pesos propios y la sobrecarga muerta; live_factor, la sobrecarga viva. En servicio los factores son los de la combinación (por ejemplo 1 y 1 en D+L, 1 y 0 en D+E).

### D-058: estructura de ejemplos y resultados

- **Fecha:** 2026-11-07
- **Decisión del usuario:**
  - `examples/` y `results/` se organizan por perfil (`aci_318_25`, `nsr_10`) y dentro de cada uno por tipo de elemento (`vigas`, `zapatas`); ETABS va aparte, en `etabs/<elemento>/`.
  - Los campos de entrada y de salida se documentan una sola vez por elemento, en `docs/formatos/` (`vigas.md`, `zapatas.md`, `etabs.md`), porque el formato no depende del perfil. Cada carpeta de ejemplos tiene un `LEEME.md` corto con sus ejemplos, cómo correrlos y lo propio del perfil; `examples/README.md` es el índice.
  - Los archivos de ejemplo se nombran en español, como las carpetas: `viga_rectangular.json`, `viga_t.json`, `zapata_aislada.json`. Los valores del JSON (por ejemplo `"type": "beam"`) siguen en inglés, como el código.
- **Implementación:** Git guarda solo el esqueleto de `results/` (`.gitkeep`). La plantilla de vigas de ETABS se renombró a `plantilla_vigas_nsr10.json`. La huella conserva los mismos hashes de las vigas con las rutas nuevas.

### D-059: criterios de la verificación estructural de zapatas (V3D)

> El momento negativo sin malla superior ya no queda BLOCKED: ver D-072.

- **Fecha:** 2026-11-07
- **Referencias:** ACI 318-25 13.2.6, 13.2.7, 13.3, 8.6.1, 8.7.2.2, 22.6, 8.4.4.2, 22.8, 25.4; NSR-10 C.15.4 a C.15.8, C.10.5.4, C.7.12, C.11.11, C.10.14, C.12.
- **Hallazgo:** la Tabla 22.6.5.2 del ACI 318-25 escribe (b) y (c) como (0.17 + 0.33/β) y (0.17 + 0.083αs·d/b0), distintas de la NSR-10 (C.11.11.2.1), que conserva 0.17(1 + 2/β) y 0.083(αs·d/b0 + 2). Cada perfil usa su ecuación.
- **Decisión del usuario:**
  1. El acero mínimo adicional de ACI 8.6.1.2 (si vuv > φ0.17√f'c·λs·λ) aplica a las zapatas, con λs = 1 (13.2.6.2(b)). La NSR-10 no tiene ese requisito.
  2. As,min = 0.0018Ag lo cumple la malla inferior completa. La malla superior lo cumple solo si hay momento negativo.
  3. Un momento negativo en una zapata sin malla superior se resistiría como concreto simple (ACI cap. 14, NSR-10 C.22), que no está implementado: la verificación sale BLOCKED. El diseño en concreto simple queda pendiente en la hoja de ruta.
  4. La dirección corta de una zapata rectangular admite una separación propia en la franja central de ancho igual al lado corto (ACI 13.3.3.3, NSR-10 C.15.4.4.2); se verifica que el acero de la franja sea al menos γs·As requerido.
  5. Punzonamiento: el perímetro crítico a d/2 se recorta con la base. Con los cuatro lados dentro, αs = 40; con un lado fuera, αs = 30; con dos lados fuera, αs = 20 (ACI 22.6.5.3 y R22.6.5.3; NSR-10 C.11.11.2.1). b0 cuenta solo los lados dentro de la base.
  6. Aplastamiento: en la v3 se verifica solo la cara de la zapata (A2 del tronco de pirámide 1:2). El lado de la columna se verificará con las columnas.
  7. Pasadores (C-011, aprobado): en la v3, `column.dowels` (designación y cantidad) es obligatorio y su ausencia da INCOMPLETE. Se verifican el área ≥ 0.005Ag de la columna (ACI 16.3.4.1, NSR-10 C.15.8.2.1), el anclaje a compresión ldc dentro del espesor de la zapata (ACI 25.4.9, NSR-10 C.12.3) y que los pasadores tomen la compresión que excede el aplastamiento de la cara de la zapata (ACI 16.3.3.4, NSR-10 C.15.8.1.2(a)). El aplastamiento del lado de la columna, el empalme con sus barras y la tracción a través de la interfaz quedan para las columnas.
  8. Cada malla declara si sus barras terminan rectas o con gancho estándar; se verifica ld o ldh desde la cara de la columna.

### D-060: flexión común a todos los elementos

- **Fecha:** 2026-11-07
- **Decisión del usuario:** el código se mantiene DRY: el momento resistente nominal de una zapata se calcula igual que el de una viga, con el mismo código.
- **Implementación:** `domain/flexure_strength.py` reúne lo que no es propio de un elemento: modelos de material del perfil, φ según εt, la resistencia de una sección rectangular sobre el motor de `mechanics`, el As requerido para un Mu (por bisección) y la verificación de εt mínima. `domain/beam/flexure.py` lo usa y se eliminó su copia. En `codes/<perfil>`, `beam_min_net_tensile_strain` pasó a `min_net_tensile_strain`, porque vale igual para vigas, losas y zapatas (ACI 9.3.3.1, 7.3.3.1 y 8.3.3.1; NSR-10 C.10.3.5); cada elemento cita su numeral. La huella de las vigas no cambió.

### D-061: implementación de la flexión de zapatas (V3D.1)

- **Fecha:** 2026-11-07
- **Implementación:**
  - Carga neta por caso mayorado: presión de Bellos con la resultante factorada (D-054, D-057) menos las cargas uniformes sobre el voladizo, fd·(γc·h + γf·hf + qD) + fl·qL.
  - Momento en las cuatro caras de la columna con todo el ancho (ACI 13.2.6.6, NSR-10 C.15.4.1): positivo tracciona la malla inferior y negativo la superior. La resistencia es la de la sección rectangular del ancho total con la capa de esa dirección y su propia d (la segunda capa de la malla tiene d menor).
  - Barras: n = ⌊(ancho − 2·recubrimiento − db)/s⌋ + 1, centradas en el ancho útil. Con band_spacing, la franja central (lado corto, centrada en la columna) lleva su separación y fuera rige spacing desde la última barra de la franja. Sin band_spacing, la franja cuenta las barras uniformes que caen en ella.
  - εt, As,min, separación máxima, franja γs y altura mínima se verifican una vez por zapata. As,min de la malla superior y su franja, solo si algún caso produce momento negativo en esa dirección. La franja exige γs·As, con As el mayor entre el requerido por el momento y As,min.
  - Altura mínima: ACI 13.3.1.2 mide la d del refuerzo inferior (se toma la de la segunda capa); NSR-10 C.15.7 mide la altura sobre el refuerzo inferior (desde la cara superior de la malla).
- **Oráculo:** `tests/oracles/derive_footing_flexure.py`, sin importar el paquete: momentos por integración exacta sobre el voladizo y resistencia con el bloque de Whitney; 5 casos por perfil.

### D-062: ejemplo 15-3 de Wight y cuantía mínima de NSR-10 por tramos (C-012)

- **Fecha:** 2026-11-07
- **Diferencias reportadas:** Mu = 891.3 kip·ft frente a 891 (0.03 %) y As,min ACI = 8.94 in² (igual). φMn = 1357.7 (barras x, d = 32.5 in) y 1315.1 kip·ft (barras y, d = 31.5 in) frente a 1340 de Wight, que usa d promedio = 32 in: +1.3 % y −1.9 %.
- **Decisión del usuario:**
  1. Se mantiene la d de cada capa y φMn se compara con Wight con ±2 % (`tests/oracles/<perfil>/wight_footing.json`); Mu, As,min y el número de barras, con ±1 % (D-015).
  2. NSR-10 C.7.12.2.1 se lee por tramos de fy: 0.0020 con fy ≤ 350 MPa (grados 280 y 350), 0.0018 con 350 < fy ≤ 420 MPa (grado 420) y 0.0018·420/fy con fy > 420 MPa, no menor que 0.0014. Así el Grado 60 convertido (413.7 MPa) usa 0.0018.

### D-063: cortante en una dirección y punzonamiento de zapatas (V3D.2)

- **Fecha:** 2026-11-07
- **Implementación, con la regla DRY (D-060):**
  - `domain/footing/loads.py` reúne la carga neta de cada caso mayorado y su integración a un lado de un plano; la usan la flexión (plano en la cara) y el cortante en una dirección (plano a d de la cara, con la d de las barras de esa dirección, ACI 13.2.7.2 y NSR-10 C.15.5.2).
  - Vc en una dirección: NSR-10 usa la misma función de vigas (`codes/nsr_10/shear.concrete_shear`, D-030) con Vu y Mu de la sección y ρw de la malla; ACI tiene su propia ecuación de zapatas (13.2.6.2(a), 0.17λ√f'c·b·d). El límite √f'c ≤ 8.3 MPa se toma de `limited_sqrt_fc`, ahora pública en los dos perfiles.
  - `mechanics/perimeter.py` calcula el perímetro crítico a d/2 recortado con la base (lados fuera: αs = 30 o 20, D-059), su centroide y Jc a partir de los lados que quedan; para la columna interior coincide con ACI R8.4.4.2.3. d es el promedio de las dos capas de la malla inferior (ACI 22.6.2.1).
  - `domain/shear_strength.py` evalúa el cortante en dos direcciones para cualquier elemento: vu = Vu/(b0·d) + γv·Msc·c/Jc en los dos ejes, máximo en los extremos de los lados, frente a φvc del perfil (ACI Tabla 22.6.5.2 con λs = 1 por 13.2.6.2(b); NSR-10 C.11.11.2.1). Vu y Msc son la fuerza y el momento, respecto al centroide de los lados, de la carga neta fuera del área crítica. γf = 1/(1 + (2/3)√(b1/b2)) con b1 y b2 del área crítica.
  - ACI 8.6.1.2: cuando vuv > φ0.17√f'c, se exige As,min = 5vuv·bslab·b0/(φαs·fy) con las barras de la malla inferior dentro de bslab = c + 3h, en cada dirección.
  - La presión de los casos mayorados se calcula una sola vez por zapata y la comparten flexión y cortante.
- **Oráculo:** `tests/oracles/derive_footing_shear.py`, sin importar el paquete: integración exacta y Jc por cuadratura numérica; 6 casos por perfil (interior, con momento, borde, esquina, columna alargada con β = 3 y zapata delgada).

### D-064: cortante del ejemplo 15-3 de Wight (C-013)

- **Fecha:** 2026-11-07
- **Diferencias reportadas:** punzonamiento dentro de ±1 % (Vu = 712.4 frente a 712 kips, b0 = 200 in, vu = 111.3 frente a 111 psi, φvc = 176.3 frente a 177 psi). Una dirección: Vu = 163.4 y 169.35 kips frente a 166 (−1.6 % y +2.02 %) y φVc = 407.4 y 394.9 kips frente a 392 (+3.9 % y +0.7 %). Causas: la d de cada capa frente a la d promedio (D-062); el ACI en SI usa 0.17√f'c (MPa) y Wight 2√f'c (psi) = 0.166√f'c (+2.4 %; D-015 no convierte constantes); y Wight imprime 166 kips aunque su cálculo da 166.37.
- **Decisión del usuario:** el ejemplo se compara en `tests/oracles/<perfil>/wight_footing.json` con ±1 % en el punzonamiento, ±2.5 % en Vu de una dirección y ±4 % en φVc de una dirección. El valor impreso del libro no se modifica.

### D-065: desarrollo, aplastamiento y pasadores de zapatas (V3D.3)

- **Fecha:** 2026-11-07
- **Decisión del usuario (recomendaciones aprobadas):**
  1. ld con la ecuación detallada (ACI 25.4.2.4, NSR-10 C.12.2.3) y Ktr = 0; cb es el menor entre la distancia del centro de la barra a la superficie más cercana y la mitad de la separación.
  2. Sin reducciones opcionales en la v3: ni As requerido/As suministrado (ACI 25.4.10.1, NSR-10 C.12.2.5) ni los factores de gancho por recubrimiento o confinamiento (ACI ψcc = ψr = 1.0, permitido por 25.4.3.2; NSR-10 sin C.12.5.3). Quedan pendientes en la hoja de ruta.
  3. Longitud disponible: la menor distancia de una cara de la columna al borde, menos el recubrimiento del extremo; malla superior solo con momento negativo en esa dirección y ψt = 1.3 si hay más de 300 mm de concreto debajo.
  4. La compresión que excede φBn la toman los pasadores: As ≥ (Pu − φBn)/(φ·fy) con φ = 0.65.
  5. Los pasadores llegan a la malla inferior: espacio para ldc = h − recubrimiento − db1 − db2; el gancho no cuenta a compresión.
- **Implementación (DRY):** las longitudes de desarrollo están en `codes/<perfil>/development.py` y el aplastamiento en `codes/<perfil>/bearing.py`, reutilizables por vigas y columnas; `domain/development.py` elige la ecuación (recta, gancho o compresión) y arma el Check; `domain/footing/connection.py` solo calcula longitudes disponibles, A2 y los pasadores. A2 es la base del tronco de pirámide 1:2 bajo la columna contenido en la zapata: (cx + 2k)(cy + 2k), con k el menor entre 2h y las distancias de la columna a los bordes. El refuerzo se toma sin recubrimiento epóxico (ψe = 1); la entrada aún no lo declara.
- **Oráculo:** `tests/oracles/derive_footing_connection.py`, sin importar el paquete; 6 casos por perfil.

### D-066: constante de la ecuación de ganchos del ACI 318-25 (C-014)

- **Fecha:** 2026-11-07
- **Problema:** el PDF de `references/` imprime en 25.4.3.1(a) ldh = fy·ψe·ψs·ψcc·ψr/(21λ√f'c)·db, que en SI da 3.8db (96 mm para una barra #8), cinco veces menos que el ACI 318-19 y que la NSR-10 C.12.5.2. El comentario R25.4.3.1 dice que la expresión restaura la del ACI 318-14 con modificaciones menores; en SI, esa ecuación es (0.24ψe·fy/(λ√f'c))·db = fy/(4.17λ√f'c)·db.
- **Decisión del usuario:** se usa ldh = fy·ψe·ψs·ψcc·ψr/(4.2λ√f'c)·db (constante `_HOOK_CONSTANT` en `codes/aci_318_25/development.py`). Con ella, una barra #8 da 480 mm (NSR-10: 484 mm).

### D-067: revisión de la fe de erratas del ACI 318-25 (SI), parte disponible (C-015)

- **Fecha:** 2026-11-07
- **Fuente:** fe de erratas del ACI Committee 318 al 14 de mayo de 2026, 6 imágenes en `references/Fe de erratas aci 318-25/` (sin versionar).
- **Revisado:** la tabla de conversiones faltantes (2.2, R7.6.3.1, R8.3.1.1, 8.3.1.2, 8.6.2.1, R8.6.2.1, 8.6.2.3, 8.7.6.3, 8.7.7.1.2, 9.6.1.2, 9.8.1.2, 10.7.5.2.1, 17.6.1.2, R17.7.3.1, R18.7.5.2, 18.8.3.2, R22.2.2.4.3, R22.4.2.1, 22.9.4.2, R23.4.3, 24.2.3.5, R24.3.1, R24.3.2.1, 25.4.6.1(b), R25.6.2.1, 25.7.1.8.3(c), R25.7.2.3, 25.7.3.1(a)) y las correcciones de 8.7.4.1.3, 9.6.3.1, R11.8.4.1, R17.1.9, 17.6.5.5.1, R17.7.2.1.2, 18.10.3.3, 18.10.6.2, 18.10.6.4, R18.10.6.5, 18.12.7.6, 18.12.12.1, 19.2.3.1, R25.9.4.4.6 y 27.4.6.2.
- **Efecto en lo implementado:** ninguno.
  - 9.6.1.2 (80 000 psi → 550 MPa): el As,min de vigas ya limita fy a 550 MPa (D-019).
  - 9.6.3.1: solo quita una unidad sobrante del texto de la tabla; el Av,min (Tabla 9.6.3.4) no cambia.
  - 19.2.3.1: el módulo de rotura es fr = 0.62λ√f'c (el PDF imprime 0.062). No se usa todavía; aplicará en la subfase 2D (fisuración y deflexiones).
  - Las demás son de capítulos no implementados (losas en dos direcciones, anclajes, sísmico, muros, evaluación de estructuras existentes) o del comentario.

### D-068: memoria de cálculo con el formato de StructureLab_HFS (V3E)

- **Fecha:** 2026-11-07
- **Decisión del usuario:** la memoria de cálculo sigue el formato y estilo de StructureLab_HFS, adaptado a este repositorio. Reemplaza el formato de memoria de D-050 (las salidas `resultado.json`, `memoria.txt` y `memoria.pdf` se mantienen).
- **Implementación (DRY):**
  - `reporting/document.py` construye, solo a partir de `resultado.json`, una memoria por elemento como bloques neutros (título, resumen, capítulos, tablas, pares, notas y alertas); `reporting/text.py` y `reporting/pdf.py` dibujan los mismos bloques. `reporting/glossary.py` da el capítulo, los símbolos y el nombre en palabras de cada verificación y de cada valor. Vigas y zapatas comparten la verificación gobernante, el detalle de cada revisión, la tabla de requisitos y los índices DCR.
  - Un archivo por proyecto con la memoria de cada elemento, como el `multi_member` de StructureLab_HFS. Arriba, `RESULTADO: <estado> (<CUMPLE…>)` y el DCR máximo; después, la revisión de mayor DCR de cada capítulo.
  - Capítulos fijos de viga: materiales, geometría y armado por estación, solicitaciones, requerimientos técnicos, servicio (falta implementación), flexión, cortante, torsión, índices DCR, notas y limitaciones. De zapata: materiales, geometría, suelo y armado, solicitaciones de servicio y mayoradas, revisión geotécnica, requerimientos técnicos, flexión, cortante en una dirección, punzonamiento, desarrollo, aplastamiento y pasadores, índices DCR, notas y limitaciones. Lo que no corresponde dice "No aplica"; lo que no está programado, "Falta implementación".
  - `resultado.json` trae lo que la memoria imprime: las propiedades del perfil que usa el cálculo (β1, εcu, 0.85, Es, εty, λ), las solicitaciones y el armado de cada estación, los casos de carga y las mallas de cada zapata, y el caso de cada verificación de zapata.
  - Texto con Unicode (φ, ², ·, —), en lugar de la regla Latin-1 de D-050. El PDF usa una fuente TrueType del sistema (Segoe UI, Arial o DejaVu); sin ninguna, escribe equivalentes en ASCII. Las 65 zapatas de ETABS generan su PDF en unos 4 s.
  - La huella de todos los ejemplos cambió por el formato nuevo (cambio intencional); el cálculo no cambió.

### D-069: diseño de zapatas por tipologías (V3F)

- **Fecha:** 2026-11-07
- **Decisión del usuario:**
  1. El diseño busca un número dado de tipologías iguales (dimensiones y mallas) que cubran todas las columnas; el f'c es una variable de diseño entre los valores comerciales 21, 24.5, 28, 31.5, 35, 42 y 48 MPa, con un solo f'c para todas las zapatas del proyecto.
  2. Formas en planta disponibles: cuadrada (por defecto), voladizos iguales y relación lx/ly fija.
  3. Las soluciones se ordenan por costo: precio del concreto por m³ para cada f'c permitido y del acero por kg (excavación y formaleta fuera).
  4. Con ETABS, un número dado de zapatas tipo para todas las columnas: la plantilla trae el bloque design y las secciones de las columnas; la asignación la hace el diseño.
  5. Si nada cumple dentro de los límites, el resultado es FAIL con el motivo; los límites no se amplían.
  6. Dentro de una tipología, cada columna se verifica con su propia sección, sus cargas y sus pasadores, que se diseñan por columna.
- **Implementación (DRY):** el diseño no tiene fórmulas propias. `design/footing/typology.py` propone zapatas (planta, espesor, mallas a partir del As requerido de `domain/flexure_strength`, pasadores con el aplastamiento de `codes`) y las aprueba con `domain/footing/checks.footing_checks`; después de la primera planta viable explora dos más y se queda con la más barata, y elige los pasadores de menor área que aprueban área, anclaje y exceso de aplastamiento. `design/footing/grouping.py` parte la lista ordenada en N tramos continuos por programación dinámica (óptima para ese orden); `design/footing/typologies.py` diseña cada columna, las ordena por costo, agrupa y prueba cada f'c. El proyecto diseñado es un proyecto de verificación normal (`proyecto.json`), que `report` verifica y documenta.
- **Rendimiento:** el As requerido se memoiza (una columna pasó de más de una hora a 0.6 s); un algoritmo genético se descartó porque necesitaría miles de verificaciones donde la búsqueda usa unas pocas y no garantiza el óptimo. Los diseños individuales, las coberturas y los diseños de tramo se reparten entre procesos (`design-footings --workers N`, por defecto los núcleos del equipo); el resultado es idéntico con cualquier número de procesos (ETABS, 65 columnas: 8 min con 32 hilos; medición E0 del 2026-11-09: 73 columnas, 16 hilos, 35 min con NSR-10 y 39 min con ACI 318-25, el 92 % en los rediseños de tramo; la referencia vigente es la de D-077, con −67 % y −69 % de tiempo; el informe de E0 queda en el historial de Git). Una partición perezosa con cota inferior del concreto se probó y se descartó: con la cota a ~30 % del costo real tuvo que diseñar el 75 % de los tramos.

### D-070: deslizamiento y volcamiento de zapatas

- **Fecha:** 2026-11-08
- **Problema:** ACI 318-25 13.2.6.1 exige dimensionar las zapatas para los efectos de apoyo sobre el suelo, el
  volcamiento y el deslizamiento en la interfaz suelo–zapata "de acuerdo con el código general de construcción", sin
  método ni factores. Texto (captura del usuario, corregido el 2026-12-03 en D-179, que agregó «bearing effects»):
  "Foundations shall be proportioned for bearing effects, stability against overturning and sliding at the
  soil-foundation interface in accordance with the general building code." NSR-10 remite al Título H, que no estaba en
  `references/`.
- **Decisión del usuario:**
  1. Los factores de seguridad los declara el usuario en `soil`: deslizamiento y volcamiento, cada uno con un valor para
     casos sin sismo y otro para casos con sismo.
  2. Cada caso de carga puede marcarse `seismic: true` (en ETABS, por combinación en `load_factors`); sin marca, el caso
     se revisa con los factores sin sismo.
  3. Se revisan los casos de servicio tal como llegan, con sus factores de carga muerta y viva (como V3C); las
     combinaciones favorables las define el usuario.
  4. Deslizamiento: resistencia = μ·N + c_a·A_contacto + f_p·P_p, con μ y c_a declarados, A_contacto el área en contacto
     de Bellos y Bakas y P_p el empuje pasivo afectado por el factor f_p (por defecto 0.5), porque la fricción y la
     pasiva no se movilizan por completo a la vez. La pasiva usa Kp declarado por el usuario, actúa solo sobre el
     espesor h de la zapata con la sobrecarga del relleno encima (de Kp·γ·D₁ a Kp·γ·(D₁ + h), γ del relleno, D₁ la
     altura del relleno) e incluye la cohesión declarada (2c·√Kp). Con cortante en los dos ejes se revisan la dirección
     de la resultante, con P_p(θ) = P_p,x·|cos θ| + P_p,y·|sin θ|, y cada eje por separado; gobierna el menor factor.
  5. Volcamiento: alrededor de cada borde, factor = momento resistente / momento volcador = (L/2)/|e| en cada eje, con
     la resultante en la base (momento de la columna más el cortante por h + pedestal); la pasiva no se cuenta.
  6. Los datos nuevos son obligatorios; los ejemplos y plantillas se actualizan (las huellas cambian).
  7. El diseño por tipologías (D-069) incluye ambas revisiones en su búsqueda.

### D-071: reducciones del desarrollo y refuerzo con recubrimiento epóxico

- **Fecha:** 2026-11-08
- **Referencias:** ACI 318-25 25.4.2.5 (Tabla), 25.4.3.2 (Tabla), 25.4.9.3 y 25.4.10; NSR-10 C.12.2.1, C.12.2.4(b),
  C.12.2.5, C.12.3.3, C.12.5.2 y C.12.5.3 (leídos del PDF escaneado).
- **Decisión del usuario (recomendaciones aprobadas):**
  1. `materials.coating` obligatorio: `uncoated`, `galvanized`, `epoxy` o `zinc_epoxy` (los dos últimos con el mismo ψe).
     Tracción: ψe = 1.5 con recubrimiento libre < 3db o separación libre < 6db, 1.2 en otro caso, ψt·ψe ≤ 1.7; ganchos:
     ψe = 1.2; compresión: sin ψe.
  2. As requerido de una malla = el mayor entre el As de flexión de los casos mayorados y el As,min (el factor no aplica
     al refuerzo de retracción y temperatura, R25.4.10.1).
  3. El factor As requerido/As suministrado se aplica solo con nivel sísmico `DMI` (NSR-10) o `none`/`ordinary` (ACI);
     con niveles mayores no se aplica y la memoria dice por qué. NSR-10 C.12.2.5 remite a "C.21.2.1.6", que no existe en
     NSR-10 (C.21.2.1 es el alcance de los pórticos DMI); ACI 25.4.10.2(e) excluye el sistema sísmico en categorías C a F.
     El resultado sigue limitado por los mínimos (300 mm a tracción).
  4. En NSR-10 el factor también se aplica a los ganchos (C.12.5.3(d)); en ACI no (25.4.10.2(d)).
  5. Los pasadores a compresión no usan el factor: su área mínima es prescriptiva.
  6. ψcc = 0.7 en ganchos de barras hasta la No. 36 con recubrimiento lateral libre ≥ 65 mm (barra extrema de la fila a la
     cara lateral) y, en ganchos de 90°, recubrimiento sobre la extensión ≥ 50 mm (recubrimiento del extremo).
  7. ψr = 1.0 (zapatas sin estribos); se incorporará con vigas y columnas.
- **Implementación (DRY):** los factores son funciones públicas de `codes/<perfil>/development.py`
  (`tension_coating_factor`, `hook_coating_factor`, `hook_cover_factor`, `excess_factor_permitted`); `domain/development.py`
  describe la barra con `BarAnchorage`, elige ecuación y factores y arma el Check, para cualquier elemento; `domain/basis.py`
  lleva el nivel sísmico hasta la verificación. El As requerido de las mallas sale de `required_mat_area`, la misma función
  de la franja central. El modelo de zapata no distingue gancho de 90° y de 180°: se usa la condición del de 90°, que exige
  además el recubrimiento sobre la extensión.
- **Oráculo:** `tests/oracles/derive_footing_connection.py` con 8 casos nuevos por perfil (epóxico, tope de 1.7, refuerzo
  en exceso con nivel bajo y alto, mínimo de 300 mm, ganchos con ψcc y recubrimiento corto). El caso existente de ganchos
  cambia porque ahora le corresponde ψcc = 0.7.

### D-072: momento negativo de zapatas como concreto simple y lista de f'c del diseño

- **Fecha:** 2026-11-08
- **Referencias:** ACI 318-25 14.1.3, 14.3.2.1, 14.4.3.2.1, 14.5.1.6, 14.5.1.7, 14.5.2.1 y Tabla 21.2.1(f); NSR-10
  C.9.3.5, C.22.4.5, C.22.4.7, C.22.5.1, C.22.7.4, C.22.7.5 y C.22.10.1 (leídos del PDF escaneado).
- **Decisión del usuario (recomendaciones aprobadas):**
  1. El momento negativo en una cara sin malla superior se revisa como concreto simple: φMn = 0.60·0.42λ√f'c·Sm ≥ Mu,
     Sm = b·(h − 50)²/6 (concreto vaciado contra el suelo) con b el ancho completo; reemplaza el BLOCKED de D-059. El
     cortante sigue revisándose como concreto reforzado.
  2. Se permite con NSR-10 DMI y DMO (C.22.10.1 lo prohíbe con DES) y con ACI none, ordinary e intermediate (14.1.3 lo
     restringe en categorías D a F; special se toma como tales). Si no se permite, FAIL "requiere malla superior".
  3. La excepción de viviendas de una o dos familias de hasta tres pisos no se implementa: en este repositorio no se
     aplican excepciones (decisión del usuario, 2026-11-11, D-092).
  4. El diseño por tipologías prueba primero sin malla superior y la agrega solo si hace falta.
  5. No se agrega la verificación de espesor mínimo de 200 mm: la altura mínima del concreto reforzado ya la supera.
  6. El diseño evalúa una lista explícita de f'c (`design.fc_options`), comerciales y con precio en `concrete_per_m3`;
     la tabla de precios puede traer más resistencias.
- **Implementación (DRY):** `codes/<perfil>/plain.py` (φ, 0.42λ√f'c, reducción de 50 mm, niveles permitidos) y
  `domain/plain_strength.py` (sección rectangular), reutilizables en muros y pedestales; `domain/footing/flexure.py` solo
  arma la verificación "Flexion concreto simple".
- **Ejemplo de ETABS (pedido del usuario):** la plantilla de diseño toma cada Unique Name de los Excel como columna de
  500 × 800 mm (cx × cy) con la zapata centrada. Los Excel de ETABS se actualizaron (73 apoyos en 4 niveles); la plantilla
  de verificación quedó con los 57 apoyos que siguen existiendo.
- **Oráculo:** `tests/oracles/derive_footing_flexure.py` con nivel sísmico por caso y tres casos de concreto simple.

### D-073: los mismos ejemplos para los dos perfiles

- **Fecha:** 2026-11-08
- **Decisión del usuario:** los ejemplos de ACI 318-25 y de NSR-10 son el mismo caso con los mismos datos, para poder
  comparar resultados; solo cambian el perfil y el nivel sísmico equivalente (`ordinary` ↔ DMI, `intermediate` ↔ DMO,
  `special` ↔ DES). Las plantillas de ETABS (`plantilla_*_etabs.json`) van en la carpeta de su perfil y leen los Excel
  compartidos de `examples/etabs/<elemento>/`, que solo guarda los Excel. Se conservan los ejemplos pequeños de
  `diseno_tipologias.json` (rápidos, en la huella) y el diseño desde los Excel (73 apoyos, varios minutos).
- **Cambios:** el diseño por tipologías de NSR-10 pasa a 6 tipologías como el de ACI; las vigas de ACI pasan a
  `intermediate`, equivalente a DMO; se crean las plantillas de ETABS de ACI, gemelas de las de NSR-10. Reemplaza la
  ubicación de las plantillas de D-058.

### D-074: tipologías repetidas y reasignación en el diseño por tipologías (E1)

- **Fecha:** 2026-11-09
- **Contexto:** la medición E0 (2026-11-09; su informe queda en el historial de Git) encontró en NSR-10 una solución de N = 6
  con dos tipologías idénticas (Z4 = Z5) y, en los dos perfiles, columnas que otra tipología elegida cubre más barato
  (2.2 % del costo en NSR-10, 7.9 a 8.3 % en ACI 318-25).
- **Decisión del usuario:**
  1. Se permiten tipologías repetidas, pero se marcan. Iguales: coinciden f'c, lx, ly, h, malla inferior y malla
     superior (los pasadores son de cada columna). No hay FAIL ni se descarta el f'c: se elige el f'c más barato.
     La primera propuesta (FAIL en modo `dp`, descartar el f'c) se cambió por esta.
  2. `tipologias.json` trae `distinct_count`, `duplicates` (grupos de tipologías idénticas: nombres y `at_limit`, los
     límites de diseño `plan_max` o `h_max` en que está la tipología, cuando el paso siguiente los supera) y, por cada
     f'c evaluado, su costo y su `distinct_count`. La memoria muestra una advertencia visible cuando hay repetidas.
     Las repetidas, junto con el ahorro marginal de la curva costo–N, servirán como indicador de saturación de N.
  3. Reasignación que conserva las N: en orden de id, cada columna pasa a la tipología elegida más barata que la
     cubre si baja el costo y su grupo de origen conserva al menos una columna; se repite hasta que nada cambie. Las
     tipologías no se rediseñan. Va antes de comparar los f'c. Salida: `cost_before_reassignment` y `reassigned`
     (`column`, `from`, `to`, `saving`).
  4. En E2, la verificación `C_MILP ≤ C_DP` se exige solo cuando la DP no tiene repetidas; si las tiene, se reportan
     los dos costos con su `distinct_count` y una nota. En la curva costo–N los puntos con repetidas se marcan.
- **Seguridad:** la reasignación solo mueve una columna a una tipología que la cubre según `covers()` (todas las
  verificaciones de la columna con sus pasadores), y el proyecto diseñado se reverifica completo con `report`.
- **Resultado (E1, 2026-11-09, proyecto de ETABS, 73 columnas, N = 6, 16 procesos):** huella de los ejemplos idéntica
  (6 columnas y N = 6: nada que reasignar). La reasignación cuesta 1.3 a 1.9 s por f'c (365 coberturas).

  | Perfil | E0: f'c, costo | E1: f'c, costo antes → después | Reasignadas | Distintas | `report` |
  | --- | --- | --- | --- | --- | --- |
  | NSR-10 | 21 MPa, 644 701 163 (5 distintas) | 24.5 MPa, 649 544 544 → 624 266 644 (−3.2 % frente a E0) | 15 | 6 | PASS |
  | ACI 318-25 | 21 MPa, 811 203 293 | 21 MPa, 811 203 293 → 746 988 349 (−7.9 %) | 43 | 6 | PASS |

  En NSR-10 la reasignación cambia el f'c elegido: 21 MPa baja a 630 730 196 (exactamente lo estimado en E0) y
  sigue con 5 distintas; 24.5 MPa queda más barato, sin repetidas. En ACI 318-25 el ahorro coincide con la estimación
  de E0 que conserva las 6 tipologías. En los dos queda una sola columna reasignable, bloqueada porque es la única de
  su grupo.

### D-075: segundo solucionador del diseño por tipologías: MILP sobre el catálogo de la DP (E2)

- **Fecha:** 2026-11-09
- **Decisión del usuario:** E2 con la matriz completa de cobertura (E0: ≈1 % del tiempo), tal como la planteó el plan de
  tipologías (cerrado; en el historial de Git); el modo `dp` conserva la huella de E1.
- **Implementación:**
  1. La tabla de tramos ya no depende de N: se diseñan todos los tramos de la lista ordenada (n(n+1)/2). La DP da el
     mismo resultado: los tramos que se agregan no entran en ninguna partición en N tramos.
  2. El costo de una tipología en una columna (`typology.column_cost`: concreto, mallas y pasadores) es el costo por
     par; el de un grupo es la suma del de sus columnas, y la DP lo reutiliza. La huella no cambió.
  3. `design/footing/assignment.py`: MILP con highspy (extra opcional `opt`, `highspy==1.15.1`): cada columna una
     tipología, cada tipología elegida con al menos una columna, exactamente N, solo pares que `covers()` aprueba.
     Brecha 0, un hilo, semilla fija; costos en pesos enteros y acero en gramos enteros; desempate en tres pasos (costo;
     con ese costo fijo, acero; con los dos fijos, el orden del catálogo).
  4. Flujo con `design.method = "milp"` o `--method milp`, por f'c: DP con la reasignación de D-074 → catálogo (diseños
     individuales y de tramo, sin repetidas) → matriz completa con `covers()` en el pool → MILP con arranque desde la
     DP si no tiene repetidas. Se exige `C_MILP ≤ C_DP` en pesos enteros cuando la DP no tiene repetidas; si no se
     cumple, el f'c se rechaza (error interno). Si el MILP no tiene solución (no hay N tipologías distintas en el
     catálogo), queda la DP con sus repetidas marcadas y una nota. Se elige el f'c de menor costo del método pedido.
  5. Límite de tiempo por f'c `design.milp_time_limit_s`, 120 s por defecto, compartido por los tres pasos; si se
     agota, queda la mejor solución y el estado `time_limit` (sin certificar).
  6. Sin highspy, pedir `milp` es FAIL con "instale structurelab-rc[opt]"; nunca una DP silenciosa. La CI instala el
     extra `opt`.
- **Seguridad:** el MILP solo elige entre pares aprobados por `covers()`, y el proyecto diseñado se reverifica completo.
- **Resultado (E2, 2026-11-09, proyecto de ETABS, 73 columnas, N = 6, 16 procesos):** huella de los ejemplos idéntica
  con `dp` y con `milp`. Óptimo certificado en todos los f'c; `report` PASS.

  | Perfil | E1 (DP): f'c, costo | E2 (MILP): f'c, costo | Por f'c: DP → MILP | MILP por f'c |
  | --- | --- | --- | --- | --- |
  | NSR-10 | 24.5 MPa, 624 266 644 | 21 MPa, 605 443 055 (−3.0 %) | 21: 630.73 M (5 distintas) → 605.44 M; 24.5: 624.27 → 609.74 M; 28: 629.54 → 622.55 M | 57–76 candidatos; 18–23 s |
  | ACI 318-25 | 21 MPa, 746 988 349 | 21 MPa, 712 419 298 (−4.6 %) | 21: 746.99 → 712.42 M; 24.5: 770.44 → 736.76 M; 28: 801.51 → 766.61 M | 36–37 candidatos; 13–14 s |

  `C_MILP ≤ C_DP` se exigió y se cumplió en los cinco f'c cuya DP no tiene repetidas; en NSR-10 21 MPa la DP tiene
  repetidas y la nota lo dice. El MILP agrega 13 a 23 s por f'c (matriz de cobertura; el solucionador tarda ≈1 s) y la
  tabla completa de tramos 15 rediseños más; el diseño tardó 2338 s (NSR-10) y 2539 s (ACI 318-25).
- **Método por defecto:** `milp`, por decisión del usuario al cumplirse la aceptación de E2. `dp` sigue disponible con
  `--method dp`. La prueba del wheel en la CI instala `[pdf,opt]`.

### D-076: espesor y mallas de menor costo en `design_group` (E3a)

- **Fecha:** 2026-11-09
- **Problema:** `design_group` tomaba el menor espesor con solución de cada planta, no el de menor costo (E0: en ACI
  318-25 una zapata más gruesa sin malla superior resultó más barata), y en cada espesor devolvía la primera
  combinación de mallas que pasaba, con una sola malla superior candidata. Es un defecto frente a D-069 (la tipología
  más económica).
- **Decisión del usuario e implementación** (`design/footing/typology.py`; las verificaciones no cambian):
  1. Mallas: las verificaciones de la malla inferior y de la superior son separables (las de la superior, o del
     concreto simple sin ella, dependen solo de ella; la altura efectiva de la inferior, el cortante, el punzonamiento
     y el anclaje de los pasadores no dependen de la superior). Se busca la inferior de menor costo con sus pasadores
     (su anclaje depende de los diámetros de la inferior), de menor a mayor peso y hasta que su acero más los
     pasadores mínimos no pueda ganar; con ella, la superior más liviana que pasa entre todas las candidatas (ninguna
     primero si el perfil permite concreto simple, D-072). El par se confirma con una verificación completa; si no
     pasara, se enumeran todas las combinaciones.
  2. Espesor: desde el menor con solución (bisección), se recorren los mayores hasta `h_max` y se elige el de menor
     costo. Un espesor que no cumple el suelo se salta y el barrido sigue.
  3. Poda exacta: se deja de subir cuando la cota inferior alcanza el mejor costo: concreto más la malla inferior
     mínima con `min_reinforcement_ratio` del perfil (la misma del chequeo de As,min), las longitudes de `_mat_mass` y
     la menor masa por área de las barras candidatas; sin pasadores ni malla superior. La cota crece con h.
  4. La búsqueda de plantas (la primera viable y dos más) no cambia y **sigue siendo heurística**.
- **Control:** enumerador independiente en las pruebas (no reutiliza `_at_height`): todos los espesores, incluidos los
  menores que el de la bisección, y todas las combinaciones de mallas candidatas, en casos sin momento negativo, con
  momento negativo en DES (malla superior obligatoria) y en DMO (concreto simple permitido). El resultado es el mínimo
  y nunca se usa el respaldo conjunto. La poda no cambia el resultado frente al barrido completo.
- **Multiplicador de tiempo** (diseños individuales del proyecto de ETABS, 73 columnas × 3 f'c, 16 procesos): 0.99 a
  1.10 en el tiempo de las tareas (1.03 a 1.17 en tiempo de pared). Ningún diseño individual sube de costo; mejoran 1
  (NSR-10, 28 MPa) o 2 (ACI 318-25) de 73 columnas, con −0.06 a −0.08 % del costo de los individuales, siempre con
  una zapata más gruesa. Huella de los ejemplos idéntica.
- **Diagnóstico (2026-11-09):** 18 tramos reales de la tabla de la DP (ETABS NSR-10, f'c 24.5, 3 por rango de longitud),
  con la búsqueda de E2 y la de E3a. Ningún tramo se dispara (el más lento, 40 s), pero todos cuestan unas 3 veces más
  (CPU de la tabla por f'c: 3.6 h con E2 y 13.8 h con E3a): el barrido de espesores subía unos 12 espesores sobre el
  mejor porque la cota (concreto y malla inferior mínima) era holgada. La hipótesis de la malla superior no se confirmó
  (unas 2 verificaciones por espesor). Los costos de los 18 tramos fueron idénticos a los de E2. El final con 2 de 16
  procesos se debía al reparto: los últimos lotes juntaban los tramos más largos.
- **Ajustes aprobados por el usuario:**
  1. La cota suma los pasadores mínimos de cada columna y, si la malla superior es obligatoria (momento negativo sin
     concreto simple permitido), su acero mínimo en las direcciones con momento negativo; todo está en cualquier
     solución, así que sigue siendo exacta. Con ella la tabla quedó en 1.43 veces E2 (NSR-10), pero ETABS ACI 318-25
     tardó 5 759 s (E2: 2 539 s) con el mismo costo.
  2. Los tramos más largos se reparten primero (el resultado no cambia).
  3. El barrido de espesores se aplica solo donde decide el resultado: los diseños individuales y el refinamiento de
     cada grupo elegido por la DP o el MILP (`_refine`: rediseño con barrido sobre exactamente sus columnas, que se
     reemplaza solo si baja de costo). La tabla de tramos usa la búsqueda rápida (`design_group(..., sweep=False)`:
     el menor espesor con solución, con las mallas de menor costo).
  4. La consola del CLI reemplaza los caracteres que no tiene (el "≤" de la nota del MILP interrumpía el comando en
     cp1252 con la salida redirigida, aunque los resultados ya estaban escritos).
- **Resultado (ETABS, 73 columnas, N = 6, `milp`, 16 procesos):**

  | Perfil | E2: costo, tiempo | E3a cerrada: costo, tiempo |
  | --- | --- | --- |
  | NSR-10 | 21 MPa, 605 443 055; 2 338 s | 21 MPa, 605 443 055; 1 560 s (−33 %) |
  | ACI 318-25 | 21 MPa, 712 419 298; 2 539 s | 21 MPa, 712 419 298; 1 717 s (−32 %) |

  Mismas tipologías que con el barrido en toda la tabla; óptimo certificado; `report` PASS. Huella de los ejemplos
  idéntica. En estos proyectos E3a no baja el costo (sus mejoras de −0.06 a −0.08 % en 1 o 2 diseños individuales no
  cambian las tipologías finales); la búsqueda de plantas sigue siendo heurística.
- **Pruebas:** la poda no pierde el óptimo y la cota no supera el costo de una solución real (sin negativo, DES y DMO);
  el refinamiento nunca sube el costo; la tabla usa la búsqueda rápida y el refinamiento el barrido; la consola cp1252
  no interrumpe el CLI.

### D-077: diseño por tipologías iterativo sin tabla de tramos: `milp_iter` (E3b)

- **Fecha:** 2026-11-10
- **Problema:** con `milp`, el 92 % del tiempo se va en diseñar los 2402 tramos de la tabla de la DP (E0), aunque el
  MILP solo usa unos pocos.
- **Decisión del usuario:** método `design.method = "milp_iter"` (`--method milp_iter`), con `design.iter_max` (10 por
  defecto) y `design.iter_time_limit_s` (600 s por f'c por defecto). Al cumplirse la aceptación, el usuario decidió que
  `milp_iter` sea el método por defecto (2026-11-10); `milp` y `dp` siguen disponibles con `--method`.
- **Implementación** (`design/footing/typologies.py`, `_iterative` y `_proposals`; las verificaciones no cambian):
  1. Catálogo inicial: los diseños individuales y un diseño de todas las columnas (con él siempre hay N tipologías que
     cubren todo: esa y N − 1 individuales). Cobertura con `covers()` solo de los candidatos nuevos.
  2. En cada iteración, MILP desde la solución anterior (el catálogo solo crece: el costo nunca sube) y rediseños de lo
     propuesto: cada grupo de dos o más columnas sobre exactamente sus columnas, con el barrido de espesores (D-076), y,
     con la búsqueda rápida, el reparto de cada par de grupos: la unión de sus columnas, ordenada por el costo de su
     diseño individual, cortada en dos en cada posición.
  3. Para cuando el costo no baja, cuando los rediseños no agregan candidatos, a las `iter_max` iteraciones o al pasar
     `iter_time_limit_s`. Los grupos finales se refinan con el barrido (la misma función que `milp`).
  4. La matriz de costos por par y el armado de los grupos se comparten con `milp` (`_pair_costs`, `_chosen`).
  5. La medición `--profile` (E0) registra con `milp_iter` cada lote por el tipo de sus tareas (`single`, `design`, `covers`, `refine`) y agrega las iteraciones por f'c; antes deducía las etapas por el orden de los lotes de la tabla de tramos y fallaba con `milp_iter` (corregido el 2026-11-10).
- **Intentos medidos antes del reparto de pares:** solo rediseñar los grupos propuestos se detenía en la primera
  iteración (el rediseño repetía la tipología) y NSR-10 quedaba +0.28 %; los subgrupos de cada grupo y el reparto de
  pares consecutivos no bastaron: la tipología que faltaba juntaba columnas de dos grupos no consecutivos.
- **Resultado (ETABS, 73 columnas, N = 6, 16 procesos):**

  | Perfil | `milp`: costo, tiempo | `milp_iter`: costo, tiempo | Por f'c: `milp` → `milp_iter` |
  | --- | --- | --- | --- |
  | NSR-10 | 21 MPa, 605 443 055; 1 560 s | 21 MPa, 605 443 055; 510 s (−67 %) | 21: igual; 24.5: 609.74 → 608.84 M; 28: 622.55 → 621.86 M |
  | ACI 318-25 | 21 MPa, 712 419 298; 1 717 s | 21 MPa, 712 419 298; 533 s (−69 %) | 21, 24.5 y 28: iguales |

  Dos o tres iteraciones por f'c; óptimo certificado del MILP en cada una; `report` PASS. `milp_iter` puede mejorar a
  `milp` porque sus grupos no tienen que ser tramos continuos de la lista ordenada. Huella de los ejemplos idéntica
  con los dos métodos (también con `milp_iter` por defecto).
- **Pruebas:** costo de las iteraciones no creciente y mismo costo que `milp` con 1, 2 y 3 tipologías; mismo resultado
  con 1 y 2 procesos (el tiempo de cada iteración no entra en la comparación); límite de iteraciones; el proyecto
  diseñado pasa la verificación completa.

### D-078: curva costo–N del diseño por tipologías

- **Fecha:** 2026-11-10
- **Decisión del usuario:** comando `typology-curve` con N por defecto de 1 a 12 (o hasta el número de columnas) y
  `--n` para elegir otros; lo que no depende de N se conserva entre valores de N; la gráfica en SVG y en la memoria.
- **Implementación:** `typology_curve` (`design/footing/typologies.py`) diseña con cada N reutilizando por f'c el
  catálogo y su cobertura (`milp_iter`, que siguen creciendo: un punto puede salir igual o más barato que el diseño
  suelto con ese N) o la tabla de tramos (`milp` y `dp`: cada punto igual al diseño suelto). Cada punto lleva el f'c,
  el costo, el ahorro frente al N anterior, si el costo sube, la certificación del MILP del f'c elegido, las tipologías
  distintas y las repetidas (con `at_limit`). `reporting/curve.py` arma `resultado.json`, `curva.csv`, `curva.svg` y los
  bloques de la memoria (`memoria.txt` y `.pdf`; hasta el 2026-11-11 `curva.json` y `memoria_curva.*`, renombrados para
  usar los nombres de las demás salidas); los renderizadores tienen el bloque `image` (el PDF incrusta
  el SVG). La saturación no tiene umbral automático: repetidas y ahorro marginal pequeño se muestran para el ingeniero.
- **Resultado (ETABS, 73 columnas, N = 1 a 12, `milp_iter`, 16 procesos):** NSR-10 en 1 355 s y ACI 318-25 en
  1 434 s; óptimo certificado en todos los puntos, sin repetidas y sin subidas; N = 6 coincide con el diseño suelto.

  | N | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11 | 12 |
  | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
  | NSR-10 (M) | 912.9 | 702.0 | 647.1 | 622.0 | 612.1 | 605.4 | 599.0 | 592.6 | 589.3 | 586.2 | 583.4 | 581.4 |
  | ahorro (%) | – | 23.1 | 7.8 | 3.9 | 1.6 | 1.1 | 1.1 | 1.1 | 0.6 | 0.5 | 0.5 | 0.3 |
  | ACI 318-25 (M) | 1 077.1 | 827.1 | 760.9 | 734.7 | 723.2 | 712.4 | 706.3 | 702.5 | 698.9 | 696.0 | 693.6 | 692.1 |
  | ahorro (%) | – | 23.2 | 8.0 | 3.4 | 1.6 | 1.5 | 0.9 | 0.5 | 0.5 | 0.4 | 0.3 | 0.2 |

  El ahorro marginal cae bajo 2 % desde N = 5 en los dos perfiles; el f'c elegido es 21 MPa en todos los puntos salvo
  NSR-10 con N = 3 (24.5 MPa).
- **Pruebas:** cada punto igual (`milp`) o igual o menor (`milp_iter`) que el diseño suelto; mismo resultado con 1 y 2
  procesos; ahorro y costo que sube; CSV, SVG y memoria; el CLI escribe los archivos y rechaza N mayor que las columnas.

### D-079: aumento de la presión admisible en combinaciones con sismo

- **Fecha:** 2026-11-10
- **Problema:** con sismo, la capacidad portante del suelo puede aumentarse por un factor que fija el estudio de suelos;
  la verificación comparaba siempre con qa.
- **Decisión del usuario:** dato opcional `soil.seismic_bearing_factor` (1.0 por defecto, sin aumento; no menor que 1.0).
  Se usa la marca `seismic` que ya llevan los casos de carga y las combinaciones de ETABS (D-070); no se dividen los
  Excel. En los ejemplos y plantillas, 1.33 como dato supuesto.
- **Implementación:** `Soil.bearing_capacity(seismic)` da qa o qa × factor; la verificación de presión admisible de cada
  caso de servicio la usa y, con sismo y factor distinto de 1, muestra qa, el factor y la nota. El contacto, el
  deslizamiento y el volcamiento no cambian. El diseño por tipologías lo toma de la misma verificación, y la cota de
  planta usa la capacidad de cada caso.
- **Oráculo:** `derive_footing_service.py` con el factor 1.33 y dos casos con sismo (306.5 kPa cumple con 332.5 kPa;
  441.9 kPa no cumple); la prueba compara además la capacidad.
- **Efecto en los ejemplos:** la capacidad de los casos con sismo de `zapata_aislada` pasa de 250 a 332.5 kPa sin
  cambiar estados; los `diseno_tipologias` dan las mismas tipologías y el mismo costo. La curva costo–N agrega el ahorro
  acumulado frente al primer N en la tabla de la memoria, el JSON y el CSV (pedido del usuario).

### D-080: zapatas combinadas (verificación) e imagen de presiones en planta

- **Fecha:** 2026-11-10
- **Referencias:** ACI 318-25 13.2.6.4, 13.3.2, 13.3.4 (y 13.2.6.2 para el cortante); NSR-10 C.15.10.1 a C.15.10.4 (leídos
  del PDF escaneado); Wight, ejemplo 15-6; ACI MNL-17(21), volumen 1, capítulo 11, ejemplo de cimentaciones 5 (compañero
  de ACI 318-19: lo que cambió en 318-25 se compara con cuidado).
- **Decisión del usuario:**
  1. Solo verificación (sin diseño por tipologías); dos columnas; solo rectangular (otras formas, pendientes).
  2. Zapata rígida con la presión lineal de Bellos y Bakas; todas las solicitaciones internas salen de esa presión.
  3. Refuerzo: malla inferior en las dos direcciones, malla superior en la dirección larga (opcional; sin ella, concreto
     simple según D-072) y refuerzo transversal adicional bajo cada columna (opcional).
  4. Viga en la dirección larga con las cargas y momentos de las columnas y la presión neta mayorada integrada a lo largo:
     flexión en las caras de las columnas y en el máximo entre ellas; cortante a d de cada cara.
  5. Franjas transversales de ancho columna + d/2 a cada lado (en la columna de borde, d/2 hacia el interior), en
     voladizo desde la cara de la columna, cargadas con la carga mayorada de la columna (Pu y Mx) repartida en el ancho B
     con la forma de la presión de Bellos en la posición de la columna; con presión uniforme en Y da Pu/B, como Wight y
     el manual (revisado en V3J.2: la opción b inicial, solo la presión bajo la franja, omitía los cortantes de la viga
     en los bordes de la franja y daba ≈55 % menos momento en el ejemplo del manual).
  6. Acero mínimo (revisado en V3J.2): en la dirección larga, el de vigas en los dos perfiles, ACI 9.6.1.2 con la
     exención 9.6.1.3 (13.3.2.1 remite las zapatas combinadas al capítulo 9) y NSR-10 C.10.5.1 con la exención C.10.5.3,
     como Wight y el manual; en las franjas transversales, 0.0018·Ag (ACI 7.6.1.1, NSR-10 C.10.5.4 y C.7.12.2.1). La
     separación máxima, la del perfil.
  6b. Cortante en una dirección de la viga larga sin estribos (el modelo no los tiene): Vu ≤ φVc a d de las caras, con
     ACI 13.2.6.2(a) y NSR-10 C.15.5 → C.11, como en las aisladas y como el manual; si no alcanza, FAIL.
  6c. Frente al manual se esperan diferencias: usa la presión bruta uniforme (con pesos propios) aunque su resultante
     está 0.2 ft fuera del centro; aquí la presión neta de Bellos. Se compara con explicación y tolerancia (D-064).
  6d. Separación máxima de las barras x de la viga larga (V3J.2): ACI, el menor de 3h y 450 mm (7.7.2.3) y del límite
     de fisuración de la Tabla 24.3.2 con fs = (2/3)·fy (24.3.2.1), por la remisión de 13.3.2.1 a los capítulos 7 y 9
     (más exigente que el manual, que no aplica 24.3: con 75 mm de recubrimiento da ≈190 mm); NSR-10, C.10.5.4 (3h y
     450 mm) y, por decisión del usuario (la combinada se revisa como viga), el control de agrietamiento de vigas
     C.10.6.4, ecuación (C.10-4), con fs = (2/3)·fy: la misma forma que 24.3.2.
  7. Se reutilizan la revisión geotécnica (con la resultante de las dos columnas), el punzonamiento por columna con el
     perímetro truncado y γv·Msc, el desarrollo, el aplastamiento y los pasadores.
  8. Oráculos: Wight 15-6 y el ejemplo 5 del manual, en SI con la tolerancia de D-064, más un oráculo independiente.
  9. Imagen en planta de la presión del suelo en cada esquina, para zapatas aisladas y combinadas: el caso de servicio
     que gobierna la presión admisible, con una tabla de las esquinas de todos los casos de servicio; las presiones las
     calcula la revisión geotécnica y la memoria solo las dibuja.
- **Subfases (todas hechas; D-081 a D-083):** V3J.1 modelo, entrada y revisión geotécnica; V3J.2 viga en la dirección larga; V3J.3 franjas
  transversales, punzonamiento, desarrollo, aplastamiento y pasadores; V3J.4 memoria, ejemplos y documentación. La
  imagen de presiones de las zapatas aisladas va primero, por separado.
- **V3J.1 (hecha):** `model/combined.py` (`CombinedFooting`, `CombinedColumn`; bloque `combined_footings` del proyecto);
  `combined_resultant` en `domain/footing/base.py`; la revisión geotécnica recibe la resultante ya calculada y una
  geometría común (`FootingBase`), así sirve igual para las dos zapatas (la aislada da el mismo resultado: huella
  idéntica). La verificación estructural de la combinada queda BLOCKED hasta V3J.3. Oráculo
  `derive_combined_service.py`: 6 casos por perfil (uniforme, excéntrica, borde con pedestal y momentos, sismo,
  deslizamiento y sin equilibrio); 3 de 3 mutaciones de la resultante detectadas.
- **V3J.2 (hecha):** `domain/footing/combined_beam.py`. Cuerpo libre a la izquierda de cada sección con la carga neta
  de Bellos integrada en todo el ancho, la fuerza de cada columna (`column_vertical`, compartida con la resultante) y su
  par My + (h + pedestal)·Vx en el plano de la base, para que V y M cierren en cero en los extremos. Momentos en las
  cuatro caras y donde V = 0; cortante a d de cada cara hacia su tramo. `effective_min_reinforcement` (9.6.1.3,
  C.10.5.3) y `combined_max_bar_spacing` en los dos perfiles. Las franjas, el punzonamiento, el desarrollo y los
  pasadores siguen BLOCKED; sin casos mayorados, INCOMPLETE. Oráculo `derive_combined_beam.py`: 8 casos por perfil
  (extremos por barrido y sección áurea, no por las raíces de V); 5 de 5 mutaciones detectadas, y encontró que el
  paquete saltaba el extremo cuando V = 0 caía en un punto del muestreo (corregido).
- **Referencias (decisión del usuario, V3J.2):** `tests/oracles/<perfil>/references_combined_beam.json`. Wight 15-6 con
  la presión neta de las columnas: Mu⁻ 2112 frente a 2100 kip·ft, φMn 2225 frente a 2220, Vu 307.5 frente a 307 (±1 %);
  φVc 294.7 (ACI, +2.3 %, 0.17√f'c en SI) y 298.2 (NSR-10, +3.5 %, gobierna C.11.2.2) frente a 288 (±3 % y ±4 %); As,min
  11.86 frente a 11.7 in² (±2 %); el cortante sin estribos es FAIL (Wight pone estribos). Wight toma el momento positivo
  de la columna interior en su eje (≈516 kip·ft); aquí en la cara, 13.2.7.1 (318 kip·ft). Del manual solo As,min (10.20
  frente a 10.0 in², ±2.5 %: el libro imprime 10.0 por 10.03) y el momento en la cara exterior de la columna de borde
  (2.1 frente a 2 kip·ft): sus diagramas no se reproducen con sus propios datos (con wu = 68.2 k/ft el máximo da 507
  kip·ft, no 576). Nuestros valores: 548 kip·ft entre columnas y 154 kip·ft en la cara interior de la exterior (159).
- **Pendiente (decisión del usuario, 2026-11-10):** incorporar Vy y las columnas desplazadas en Y en la verificación
  estructural. Hoy entran en la resultante y en la presión de Bellos (revisión geotécnica y carga neta), pero la viga
  larga no considera la torsión que producen, y en las franjas transversales (V3J.3) solo cuentan a través de la forma
  de la presión; el cortante Vy en la base de la columna no se lleva a las franjas.

### D-081: la dirección larga de la zapata combinada se revisa con el código de vigas

- **Fecha:** 2026-11-10
- **Referencias:** ACI 318-25 13.3.2.1, 9.6.1.2, 9.6.1.3, 7.6.3.1, 7.7.2.3, 13.2.6.2(a), Tabla 24.3.2 y 24.3.2.1;
  NSR-10 C.10.5.1, C.10.5.3, C.10.5.4, C.10.6.4 (ecuación C.10-4), C.11.4.6.1(a), C.15.5.
- **Decisión del usuario:** como la dirección larga se trata como viga, se reutiliza el código de vigas (sus
  verificaciones y requisitos normativos) en lugar de un código propio.
  1. La viga larga es un `Member` de tipo viga: sección B × h con el recubrimiento de la zapata, las barras inferiores y
     superiores x como capas con posición y los estribos opcionales (`stirrups` de la zapata combinada, como en vigas).
     Cada caso mayorado da estaciones en las secciones críticas: el mayor momento positivo y el mayor negativo, si los
     hay (caras de las columnas y puntos con V = 0, sin los ceros de V pegados a un borde libre, que son ruido), y las
     secciones a d de cada cara hacia su tramo. `station_checks` da la flexión con las dos capas, εt, As,min, la
     fisuración, el cortante, el eje débil (trivial: M2 = V3 = 0) y la interacción V2-V3.
  2. Cortante en modo cimentación: Vc de las cimentaciones superficiales (ACI 13.2.6.2(a); NSR-10 C.15.5 → C.11) y
     Av,min solo donde Vu > φVc en ACI (13.3.2.1 remite al capítulo 7: 7.6.3.1); NSR-10 no lo exige en zapatas
     (C.11.4.6.1(a)). Con estribos, Vs como en vigas.
  3. Excepción de 4/3 en el código de vigas (resuelve D-022): As provisto ≥ min(As,min, 4/3·As por análisis), con el As
     por análisis de la estación: el acero a tracción del estado nominal escalado hasta φMn = |Mu|. Si el provisto no
     alcanza el momento, FAIL.
  4. Control de fisuración en vigas y en la viga larga: la separación entre barras vecinas de la capa más cercana a la
     cara en tracción frente a 380·(280/fs) − 2.5·cc, no mayor que 300·(280/fs), con fs = (2/3)·fy y cc la menor
     distancia libre de la barra a esa cara (ACI Tabla 24.3.2; NSR-10 C.10.6.4). Con una sola barra en la capa, s es el
     ancho de la cara en tracción: lo dice NSR-10 C.10.6.4; en ACI, que no lo dice, la misma lectura (decisión del
     usuario). Se adelanta esta parte de la fase 2D.
  5. Propio de la zapata: sin barras superiores y M < 0, la flexión es de concreto simple (D-072); la separación de 3h
     y 450 mm (ACI 7.7.2.3, NSR-10 C.10.5.4) por capa.
  6. As,min y su excepción cuentan solo el acero a tracción del lado en tracción de la sección, más allá de la mitad de
     la altura desde la cara comprimida (ajusta D-025, en vigas y en la viga larga, los dos ejes; decisión del usuario):
     con c pequeño, las barras cercanas a la cara comprimida quedan a tracción pero no son refuerzo de tracción por
     flexión. Contarlas bajaba d (D-043) y dejaba el As,min del manual (ejemplo 5) en 9.26 in² frente a 10.0. El cortante
     sigue con D-043 (todo el acero a tracción, d ≥ 0.8h).
- **Consecuencias:** las reglas de vigas D-043 (d ≥ 0.8h) y D-025 (con el ajuste del punto 6) aplican a la viga
  larga. Sin barras superiores y M < 0, las barras inferiores quedan a tracción cerca de la cara comprimida y el
  cortante usa d = 0.8h. Los ejemplos de vigas solo ganan el check de fisuración (todos PASS; 638 por perfil en las
  plantillas de ETABS); ninguno tenía As < As,min. Oráculo `derive_combined_beam.py` rehecho con las reglas de vigas
  escritas aparte (compatibilidad de deformaciones con las dos capas); 9 casos por perfil; 5 de 5 mutaciones
  detectadas.

### D-082: franjas transversales, punzonamiento y conexión de la zapata combinada (V3J.3)

- **Fecha:** 2026-11-10
- **Referencias:** ACI 318-25 13.2.7.2, 9.4.3.2, 22.6, 8.4.4.2, 8.6.1.2, 22.8.3.2, 16.3, 25.4; NSR-10 C.15.5, C.11.1.3,
  C.11.11, C.10.14, C.15.8, C.12; Wight 15-6; ACI MNL-17(21) ejemplo 5.
- **Decisión del usuario:**
  1. Las franjas transversales se revisan con el código de vigas en modo cimentación, como la viga larga (D-081): As,min
     de vigas (como Wight: bw = columna + d), fisuración y cortante en las caras y a d de ellas. Esto reemplaza el
     0.0018·Ag de D-080 punto 6 para las franjas. La carga es la de D-080 punto 5; las barras, las y de la malla
     inferior que caen en la franja y el `band` de la columna, en una capa.
  2. El cortante en una dirección en el sentido transversal se incluye (por la misma vía de vigas), aunque ni Wight ni
     el manual lo revisan.
  3. Desarrollo de las barras x desde la sección de mayor momento de su signo hasta el extremo más cercano, como el
     manual; barras y de cada franja desde la cara de la columna hasta el borde. As requerido/As suministrado: el mayor
     entre el de análisis y el mínimo de vigas efectivo.
- **Reglas propias (no ambiguas en la norma):** en una estación en la cara de una columna, el cortante es el de la
  sección a d (ACI 9.4.3.2 y 13.2.7.2): sin esto, el código de vigas revisaba el cortante en la cara. Aplica a la viga
  larga y a las franjas. La malla y fuera de las franjas cumple el mínimo de losa (ACI 13.3.2.1 y 7.6.1.1, NSR-10
  C.10.5.4) y la separación de 3h y 450 mm. El tipo de extremo (rectas o con gancho estándar, que cambia ld por ldh en
  el desarrollo): las barras de la malla inferior y el `band` usan el `end` de la malla; las superiores declaran el
  suyo (`top.end`, decisión del usuario).
- **Reutilización:** `transferred_load` (carga que atraviesa la sección crítica: la acción de la columna como carga
  neta equivalente menos la carga neta dentro del área crítica), `punching_checks`, `bar_anchorage`, `bearing_area`,
  `bearing_checks` y `dowel_checks` salen de la zapata aislada sin cambiar sus resultados (huella idéntica); la acción
  de cada columna es F = `column_vertical` con ∫x·q = F·x + My + H·Vx y ∫y·q = F·y − Mx + H·Vy.
- **Oráculo:** `derive_combined_columns.py`, 5 casos por perfil (interiores con band, columna de borde, momentos y dos
  casos, ganchos con pasadores que toman el exceso de aplastamiento y sin pasadores, zapata delgada con A2/A1 < 4);
  resistencia de las franjas con un cálculo biaxial propio (con las barras asimétricas en la franja el eje neutro se
  inclina, D-046); 7 de 7 mutaciones detectadas.
- **Referencias:** Wight: Mu de la franja interior 405 kip·ft y As,min de las franjas 7.04 y 3.99 in² (±1 % y ±2 %).
  Manual: franjas 286.3 y 458.6 frente a 286 y 460 kip·ft; φvc 188.5 frente a 189.7 psi; φBn 1768 kip; pasadores
  2.0 in² y ldc 16.39 frente a 16.6 in (ACI, −1.25 %: fy/(4.2√f'c) en SI frente a fy/(50√f'c), D-015; ±2 %). El Vu de
  punzonamiento del manual (459.4 kips) no se compara: resta la presión bruta; aquí la neta (478.7 kips).
- **Consecuencia:** con el control de fisuración de vigas, las franjas con recubrimiento de 75 mm y la malla y en
  segunda capa piden separaciones de ≈120 mm; el armado transversal del manual (#7 @ 6 in) no cumpliría.
  Decisión del usuario: se conserva el control de fisuración en las franjas.

### D-083: refuerzo superficial y esfuerzos de punzonamiento por esquina

- **Fecha:** 2026-11-10
- **Referencias:** ACI 318-25 9.7.2.3 y 24.3.2; NSR-10 C.10.6.7 y C.10.6.4.
- **Decisión del usuario:** aplicar el refuerzo superficial y reportar en las memorias los esfuerzos de punzonamiento.
  1. Refuerzo superficial en el código de vigas, con un rol de capa nuevo, `skin`, que no cuenta como As (como la
     torsión, D-027). Con h mayor que 900 mm, en cada cara lateral debe haber barras de piel en la zona de h/2 desde la
     cara en tracción, y la mayor separación entre la capa en tracción, las barras de piel (de la más cercana a la más
     lejana) y el límite h/2 no excede el control de agrietamiento con fs = (2/3)·fy y cc la distancia libre de la barra
     de piel a la cara lateral. Sin barras de piel en una cara, FAIL. Lectura propia de "uniformemente distribuido en h/2"
     (la norma no fija cómo medirlo): cuenta también el tramo de la última barra al límite h/2.
  2. En la zapata combinada aplica a la viga larga, cuyas caras laterales son las caras largas de la zapata (campo
     `skin`: barra y separación vertical, al recubrimiento de la cara, desde la capa inferior hacia arriba sin llegar a
     la superior). No aplica a las franjas transversales: sus caras laterales quedan dentro del concreto.
  3. El punzonamiento reporta, además de vu, el esfuerzo en cada esquina del perímetro crítico (cortante directo más el
     del momento transferido en los dos ejes, con la carga neta de Bellos dentro del área crítica), Msc, Jc y el
     centroide del perímetro; gobierna la esquina de mayor esfuerzo. Valores `esquina i x`, `esquina i y`, `esquina i v`,
     ordenadas por y y luego por x. Aplica a las zapatas aisladas y a las combinadas.
- **Pendiente anotado:** vigas de gran altura (ACI 9.9, NSR-10 C.11.7).
- **V3J.4 (hecha):** resultado `combined_footings` y memoria propia (viga larga y franjas por separado, planta de
  presiones con las dos columnas y tabla de esfuerzos de punzonamiento por esquina, también en las zapatas aisladas);
  en modo cimentación las estaciones no llevan las verificaciones del eje débil (M2, V3 e interacción V2-V3), que no
  aplican; ejemplo `zapata_combinada.json` igual en los dos perfiles; propiedades derivadas de la base comunes
  (`RectangularBase`).

### D-084: zapatas combinadas desde los Excel de ETABS (V3K)

- **Fecha:** 2026-11-10
- **Decisión del usuario:**
  1. Cada columna de una zapata combinada se identifica por el Unique Name de su nudo de ETABS.
  2. Por zapata, `loads_source` dice si las cargas de servicio y las mayoradas salen de los Excel (`etabs`) o de la
     plantilla (`json`, en `columns[].loads`); así sirve solo el Excel de servicio, solo el de últimas o ambos.
  3. En la línea de comandos se conserva el orden `SERVICIO ULTIMAS PLANTILLA` y un `-` omite un Excel; si una zapata lo
     pide, la importación falla con un error claro.
- **Reglas:** la convención de signos y los factores por combinación son los de la zapata aislada (D-055); la plantilla
  puede traer zapatas aisladas, combinadas o ambas, sin repetir Unique Names. Un tipo de carga que viene de ETABS no
  puede traer casos escritos en la plantilla, ni uno que viene de la plantilla dejarlos vacíos. Con un solo Excel, las
  combinaciones del otro que estén en `load_factors` no se reclaman.
- **Ejemplo:** `plantilla_combinadas_etabs.json` en los dos perfiles con los mismos datos (ZC-A desde ETABS, ZC-B con las
  mayoradas escritas); entra en la huella. El diseño por tipologías sigue pidiendo los dos Excel.

### D-085: franja transversal sin presión en la línea de la columna (Etapa 2.1)

- **Fecha:** 2026-11-10
- **Problema:** la carga de la franja se reparte en el ancho con la forma de la presión de Bellos en la línea de la
  columna (D-080 punto 5); si la columna cae en la zona sin contacto, esa forma no existe y la franja quedaba BLOCKED. La
  norma y las referencias no tratan el caso.
- **Decisión del usuario (respaldo en dos pasos):** si en la línea de la columna hay presión, nada cambia; si es nula, la
  forma de la presión integrada en el ancho de la franja; si también es nula, la carga uniforme F/B, que equilibra el
  cortante de la viga larga (repartido en todo el ancho por la teoría de vigas). La nota de cada verificación de la
  franja dice qué forma se usó. La franja ya no queda BLOCKED.
- **Oráculo:** dos casos nuevos en `derive_combined_columns.py` (columna sin presión con la franja en contacto parcial,
  con Mx para que la forma en Y no sea uniforme, y columna con toda la franja sin contacto); la mutación que salta el paso
  intermedio se detecta. Sin momento en un lado de la franja, la capacidad biaxial no está definida y no se compara.

### D-086: punzonamiento con perímetros críticos traslapados (Etapa 2.2)

- **Fecha:** 2026-11-10
- **Referencias:** ACI 318-25 R13.2.7.2 y NSR-10 CR15.5.2 (comentario, no articulado): si los perímetros de cortante se
  traslapan, b0 es la porción de la menor envolvente de los perímetros individuales que resiste el cortante del grupo.
- **Decisión del usuario:**
  1. Envolvente: el menor rectángulo que contiene los dos perímetros, recortado con la base. Es el perímetro a d/2 de la
     caja que contiene las dos columnas; exacto con las columnas alineadas en Y y el mismo cy, un poco mayor que la
     envolvente convexa si no.
  2. Se agrega la revisión del grupo y se conservan las individuales (cumple solo si pasan todas).
- **Reglas:** hay traslapo si los perímetros sin recortar se cruzan en X y en Y. Carga: la suma de las acciones de las
  dos columnas menos la carga neta de Bellos dentro de la envolvente, con los momentos respecto a su centroide; β, el de
  la caja de las dos columnas; αs, por los lados fuera de la base; esfuerzo en cada esquina como en D-083. Nota del
  check: "Columnas C1 y C2 (perimetro comun)".
- **Oráculo:** caso `columnas-juntas` (350 mm entre caras, menos que d), donde el grupo gobierna; las mutaciones que
  omiten el grupo o una de las columnas en su carga se detectan.

### D-087: revisión de ACI 8.6.1.2 y 13.3.2 a 13.3.4; transferencia de momento por flexión

- **Fecha:** 2026-11-10
- **Revisión pedida por el usuario:** 8.6.1.2 estaba implementado; 13.3.2 (cimentaciones en una dirección, caps. 7 y 9)
  y 13.3.3.2 se cumplen; 13.3.4 (presión acorde al suelo, sin método directo) se cumple en lo aplicable. Hallazgos y
  decisiones:
  1. En la combinada, el refuerzo `band` dentro de bslab ahora cuenta en 8.6.1.2 (antes solo la malla, conservador).
  2. **Transferencia de momento por flexión** (ACI 8.4.2.2 por la remisión de 13.3.3.1 al cap. 8; NSR-10 C.11.11.7.1 →
     C.13.5.3, porque C.15.5.1 remite el cortante de zapatas a C.11.11): en cada dirección, γf·|Msc| (γf = 1 − γv, con
     el Msc del punzonamiento) frente a φMn de la malla inferior (más el band en la combinada) dentro de bslab = c + 1.5h a
     cada lado. Es una revisión de la capacidad de transferencia y de concentración de refuerzo: γf·Msc **no se suma** al
     momento de flexión de la zapata (decisión del usuario).
  3. **Parte negativa de γf·Msc** (decisión del usuario): la resiste la malla superior dentro de bslab (en la combinada,
     solo en X); si no la hay, el concreto simple en bslab si el nivel sísmico lo permite (D-072); si no alcanza, la debe
     tomar la viga de cimentación, que el programa no diseña. La verificación cumple con aviso, sin razón
     demanda/capacidad; el momento se reporta en `foundation_beam_moments` del resultado (caso, columna, dirección de la
     viga y M en kN·m), en una tabla "Momentos para la viga de cimentación" del capítulo de punzonamiento y en un aviso al
     comienzo de la memoria, para llevarlo fácilmente al diseño de la viga.
  4. Zapatas aisladas rectangulares: nueva verificación de que fuera de la franja central quede al menos (1 − γs)·As
     (ACI 13.3.3.3(b), NSR-10 C.15.4.4.2); antes solo se revisaba γs·As dentro de la franja.
  5. **8.6.1.2 en la combinada: decisión de criterio del usuario.** 13.3.2.1 remite las combinadas a los capítulos 7 y 9,
     que no lo piden; se conserva porque cubre el comportamiento en dos direcciones alrededor de cada columna. Queda en la
     nota de la verificación y en las convenciones de la memoria.
  6. Criterio de una o dos direcciones para la combinada (13.3.2 frente a 13.3.4): pendiente en la hoja de ruta; la norma
     no lo define.
- **Sin cambios en el punzonamiento:** vu, φvc, b0, αs, γv y Jc son los mismos (oráculo idéntico).
- **Oráculos:** transferencia (positiva y negativa) en `derive_footing_shear.py` y `derive_combined_columns.py`; fuera
  de la franja y `band_spacing` en `derive_footing_flexure.py`, con un caso de franja concentrada que no cumple fuera de
  ella; las mutaciones γv en lugar de γf y sin malla superior en la parte negativa se detectan.

### D-088: torsión de la viga larga por Vy y columnas desplazadas en Y (v3 Fase 1.1)

- **Fecha:** 2026-11-11
- **Referencias:** ACI 318-25 13.3.2.1 (combinadas con los capítulos 7 y 9), 9.5.4.1 (la torsión se desprecia si
  Tu < φTth) y 9.4.4.3 (Tu en la sección a d de la cara); NSR-10 C.15.10.1 (las zapatas que soportan más de una
  columna se diseñan para las cargas mayoradas con los requisitos del reglamento, entre ellos C.11.5), C.11.5.1 y
  C.11.5.2.4, verificados en la imagen del PDF (C-184 a C-195 y C-297).
- **Decisiones del usuario:**
  1. La torsión de la viga larga se calcula por equilibrio y se verifica con el código de torsión de vigas.
  2. Las franjas transversales se mantienen (forma de la presión, momentos desde los bordes libres); el par de la
     columna que la franja no equilibra lo lleva la viga larga como torsión; Vy como fuerza axial de la franja se
     desprecia. La columna desplazada en Y ya entraba en las franjas (caras en su `y`).
  3. Solo verificación, con código común: la torsión de vigas (`domain/beam/torsion.py`) y
     `shear_and_torsion_checks` de `domain/beam/station.py` sirven a las vigas y a la viga larga. Sin propuesta de
     refuerzo; el diseño queda para la v3 Fase 3.
- **Reglas:** T(x) = ∫y·q dA de la carga neta a la izquierda − Σ (F·y − Mx + (h + hp)·Vy) de las columnas a la
  izquierda; cierra en cero en los dos extremos por el equilibrio global. Tu se toma donde se toma el cortante (a d de
  la cara). Acp = B·h. En modo cimentación la rama de torsión no agrega el cortante del eje débil, y sin barras
  superiores con momento negativo también se revisa la torsión (antes solo el cortante).
- **Entrada:** `torsion_layers`, capas de Aℓ con el formato de las vigas y `role: "torsion"` (x desde la cara −Y,
  profundidad desde la superior), validadas como en las vigas (catálogo y barras dentro del estribo); sin ellas,
  Aℓ = 0. La memoria tiene el capítulo "Viga en la dirección larga: torsión" y la fila "Capas de torsión (Aℓ)".
- **Ejemplo:** C2 de `zapata_combinada.json` pasa a y = +150 mm: Tu máx. 171.3 kN·m < φTth 209.6 kN·m, las
  verificaciones no cambian. La ZC-A de la plantilla de ETABS: 438.1 < 587.3 kN·m.
- **Revisión de la torsión contra la norma (pedida por el usuario):** ACI 318-25 9.2.4.4, 9.4.4.3, 9.5.4, 9.6.4, 9.7.5,
  9.7.6.3, 22.5.5.1 y 22.7, y NSR-10 C.11.5.1 a C.11.5.6 (imágenes del PDF, C-184 a C-195). Correctos: umbral con Nu y
  alas, √f'c ≤ 8.3 MPa, fy y fyt ≤ 420 MPa, θ = 45°, A0 = 0.85Aoh, At/s y Aℓ (22.7.6.1(b) y C.11-22 coinciden con
  θ = 45°), solo ramas exteriores, estribos cerrados, (Av + 2At)min, Aℓ,min (las dos formas son equivalentes),
  límite de la sección con el Vc de 22.5 (o de cimentación), separación ph/8 y 300 mm, y Aℓ en el perímetro con
  barras en las esquinas. Decisiones del usuario:
  1. Diámetro mínimo de Aℓ de 9.5 mm en los dos perfiles: NSR-10 C.11.5.6.2 admite la barra No. 3 (3/8") o 10M; el
     "10 mm" de ACI 9.7.5.2 se toma como la barra No. 10 del ACI en SI (9.5 mm). Antes, 10 mm rechazaba la #3.
  2. Zapata combinada con estribos: el recubrimiento es al estribo; las mallas, las barras superiores y la piel quedan
     por dentro de él (antes d quedaba sobrestimado en un diámetro de estribo y Aoh ya suponía el recubrimiento al
     estribo). Sin estribos no cambia nada.
  3. Prolongación (bt + d), desarrollo de Aℓ en los extremos y gancho de 135° de los estribos: a la hoja de ruta (v1
     Fase 2) y a las limitaciones de las memorias de vigas y de zapatas combinadas.
  Se conserva el criterio conservador de D-027: Aℓ solo cuenta las capas `torsion` (9.5.4.3 y C.11.5.3.8 permiten
  sumarlo al acero de flexión). En el ACI, la fila de la Tabla 22.5.5.1 con torsión se elige comparando el refuerzo
  transversal total con (Av + 2At)min.
- **Oráculo:** `derive_combined_beam.py` calcula T(x) y la verificación combinada aparte; casos `torsion-con-estribos`
  (cumple At, Aℓ y sección) y `torsion-sin-superior` (concreto simple y torsión sin estribos), y `momentos-sismo`
  pasa a revisar torsión. Se detectan las mutaciones sin ∫y·q, con el signo de Mx cambiado y con Tu en la cara. Con
  estribos, el oráculo ubica las barras por dentro del estribo; la mutación que lo omite se detecta.

### D-089: vigas de gran altura (v3 Fase 1.2)

- **Fecha:** 2026-11-11
- **Referencias:** ACI 318-25 9.9 (texto del PDF) y NSR-10 C.11.7 (imagen del PDF, C-200 y C-201) y C.10.7.
- **Decisiones del usuario:**
  1. La condición de viga alta (ACI 9.9.1.1, NSR-10 C.11.7.1) la declara el usuario en el JSON: `deep_beam: true` en el
     miembro o en la zapata combinada (su viga larga), también en las plantillas de ETABS; por defecto `false`.
  2. No se implementa el puntal-tensor. Se verifican los criterios de vigas altas: límites de sección, de refuerzo y
     detallamiento del refuerzo.
  3. Opción B: la flexión y el cortante seccionales se mantienen; la memoria avisa al comienzo que no consideran la
     distribución no lineal de deformaciones (ACI 9.9.1.2, NSR-10 C.11.7.2) y que el análisis no lineal o el
     puntal-tensor quedan a cargo del analista.
- **Verificaciones** (`domain/beam/deep.py`, comunes a vigas y a la viga larga; fórmulas en `codes/<perfil>/deep_beam.py`),
  en cada estación de un miembro declarado alto:
  - límite de sección Vu ≤ φ·0.83√f'c·bw·d, con el φ y el d del cortante (ACI 9.9.2.1; NSR-10 C.11.7.3, √f'c ≤ 8.3 MPa
    por C.11.1.2);
  - refuerzo distribuido transversal: ramas·Ab/s ≥ 0.0025·bw (ACI 9.9.3.1(a); NSR-10 C.11.7.4.1);
  - refuerzo distribuido longitudinal: cada capa intermedia (todas menos la superior y la inferior, de cualquier
    función) frente a 0.0025·bw por su altura tributaria; sin capas intermedias no cumple (ACI 9.9.3.1(b); NSR-10
    C.11.7.4.2);
  - separación: la de los estribos y el mayor salto vertical entre capas frente a la menor entre d/5 y 300 mm (ACI
    9.9.4.3; NSR-10 C.11.7.4.1 y C.11.7.4.2);
  - cortinas (solo ACI 9.9.4.4, con bw > 200 mm): las ramas de los estribos, una cerca de cada cara, a no más de
    600 mm a lo ancho; NSR-10 C.11.7.4 pide el refuerzo en las dos caras sin ese límite;
  - As,min (ACI 9.9.3.2, NSR-10 C.10.7.3): la verificación de vigas que ya existe.
- **Sin verificar** (limitaciones de las memorias): la resistencia no lineal o por puntal-tensor, el desarrollo en los
  apoyos simples (ACI 9.9.4.5 y 9.9.4.6, NSR-10 C.12.10.6) y el pandeo lateral (NSR-10 C.10.7.2).
- **Referencia:** ACI MNL-17(21), volumen 2, ejemplo de puntal-tensor 1, paso 11 (p. 210), solo sus criterios de 9.9:
  Av/(bw·s) y Avh/(bw·s2) = 0.00287 (±1 %, el #5 del catálogo tiene 199 mm² frente a 0.31 in²), s = 9 in frente a d/5 y
  300 mm (el libro, 12 in) y la capacidad nominal 0.83√f'c·bw·d con d = 82.5 in (±0.2 %). **Diferencia del libro:**
  aplica φ = 0.85 en 9.9.2.1 (1064 kip); ACI 318 da φ = 0.75 para cortante (Tabla 21.2.1), que el paquete conserva
  (939 kip); la prueba compara la capacidad nominal. El libro usa además d = 83.5 in para d/5 y 82.5 in en 9.9.2.1.
- **Ejemplo:** `viga_alta.json` (los dos perfiles), la viga del manual en SI (600 × 2300 mm, 12 #9 en dos capas, malla #5
  c/200 mm en cada cara); cumple. La primera versión ponía tres capas de 4 #9 y la piel no cumplía ACI 9.7.2.3
  (D-083 cuenta solo las barras `skin`); se ajustó el ejemplo, no el código.
- **Oráculo:** `derive_deep_beam.py` (seis casos: cumple, límite de sección, distribuido escaso, cortinas, sin capas
  intermedias y no declarada); se detectan las mutaciones de la altura tributaria, la separación vertical y las capas
  extremas.

### D-090: el refuerzo de piel sirve como Aℓ de torsión y la torsión como piel

- **Fecha:** 2026-11-11
- **Decisión del usuario:** el refuerzo de piel puede usarse como refuerzo longitudinal de torsión y para cumplir el
  refuerzo superficial (ACI 318-25 9.7.2.3, NSR-10 C.10.6.7). El texto de 9.7.2.3 no lo dice expresamente (solo permite
  incluir la piel en la resistencia con un análisis de compatibilidad); queda como criterio del usuario.
- **Regla, común a vigas y viga larga** (`SIDE_ROLES` en `domain/beam/flexure.py`): Aℓ provisto suma las capas `torsion`
  y `skin`; el refuerzo superficial cuenta las barras `skin` y `torsion` dentro de h/2 desde la cara en tracción, con su
  recubrimiento lateral; el diámetro mínimo de Aℓ (9.5 mm, D-088) se exige a las dos. Las capas de flexión siguen sin
  contar como Aℓ (D-027). El refuerzo distribuido de las vigas altas ya contaba todas las capas intermedias (D-089).
- **Oráculo:** casos `piel-como-torsion` y `torsion-como-piel` en `derive_combined_beam.py`; las mutaciones que vuelven a
  separar los roles se detectan. Ningún ejemplo combinaba piel y torsión: sus verificaciones no cambian.

### D-091: zapata combinada en una o en dos direcciones

- **Fecha:** 2026-11-11
- **Problema:** ACI 318-25 13.3.2 (cimentaciones en una dirección, capítulos 7 y 9) y 13.3.4 (combinadas y losas de
  cimentación en dos direcciones, capítulo 8; sin método directo; presión acorde con el suelo) no dicen cuándo una
  zapata combinada trabaja en una u otra forma; NSR-10 C.15.10 remite a los requisitos apropiados del reglamento.
- **Decisión del usuario:**
  1. Se sigue revisando en una dirección (viga larga y franjas transversales, D-080 a D-083) y se avisa cuando la
     zapata es ancha: **B ≥ ℓn**, la luz libre entre las caras de las dos columnas a lo largo de X.
  2. La revisión en dos direcciones (declarar el comportamiento e implementar el capítulo 8: mínimo 0.0018·Ag,
     separación 2h, sin torsión de viga ni Av,min ni piel, reparto entre franjas de columna y centrales) queda pendiente
     en la hoja de ruta.
- **Implementación:** `two_way_warning` en `domain/footing/combined_beam.py`; el resultado trae `two_way_warning` (B, ℓn y
  B/ℓn, o null) y la memoria un aviso al comienzo y una limitación. El aviso no cambia el estado. El ejemplo ZC1
  (B = 2600, ℓn = 4475 mm) no avisa.

### D-092: empuje pasivo sobre el pedestal y nivel freático

- **Fecha:** 2026-11-11
- **Decisión del usuario:**
  1. El pedestal no aporta empuje pasivo: el pasivo del deslizamiento sigue actuando solo sobre el espesor h de la
     zapata (D-070). Queda fuera de la hoja de ruta.
  2. El nivel freático queda pendiente de implementar. Mientras tanto, la presión, el contacto, el deslizamiento, el
     volcamiento y la revisión estructural se calculan sin agua (sin subpresión ni pesos sumergidos). Al implementarlo
     se consultarán: cómo se declara (obligatorio con null por debajo de la base, u opcional), qué revisiones afecta
     (solo las geotécnicas o también la estructural, con el factor de carga de la subpresión) y si qa se compara con la
     presión efectiva.
- **Reportado en:** las limitaciones de las memorias de zapatas aisladas y combinadas, el README y la hoja de ruta
  (v3 Fase 2).
- **Fuera del alcance (decisión del usuario):**
  - las excepciones normativas, como la de viviendas de una o dos familias para el concreto simple en cimentaciones con
    sismo alto (D-072), no se aplican en este repositorio;
  - el diseño por tipologías con apoyos en distintos niveles de cimentación no se implementará; todas las zapatas del
    diseño usan el relleno y el pedestal del bloque `design`.

### D-093: zapata combinada en T invertida de dos columnas (v3 Fase 5.3a)

- **Fecha:** 2026-11-11
- **Decisiones del usuario:**
  1. Se declara con un bloque `beam: {"width": bw, "height": H}` en `combined_footings`: h es el espesor de la zarpa y H
     la altura total; la viga va centrada en Y, las columnas caben en su ancho, `band` no aplica y las barras superiores
     son obligatorias. Las cargas de las columnas salen del Excel de ETABS o se declaran (la plantilla acepta `beam`).
  2. Dirección larga con el código de vigas y la sección T volteada (profundidades desde la cara inferior, momento con
     el signo cambiado, el ala arriba). **Ala de viga aislada** (ACI 318-25 6.3.2.2, NSR-10 C.8.12.4, verificados en el
     PDF): bf = min(4bw, B) y solo si h ≥ 0.5bw; si no, solo el alma. La tabla de 6.3.2.1 (8h, sw/2, ℓn/8) es para vigas
     con losa y almas vecinas: no aplica.
  3. Las barras x inferiores cuentan dentro de bf; la viga es estáticamente determinada (sus fuerzas salen de la
     estática con la presión de Bellos), así que As,min con el ala a tracción usa min(bf, 2bw) (ACI 9.6.1.2, NSR-10
     C.10.5.2). Reparto del ala a tracción (ACI 24.3.4 con ℓn/10; NSR-10 C.10.6.6 con la luz entre centros / 10): si
     el ancho de reparto es menor que bf debe haber barras en las zonas exteriores.
  4. Aletas: voladizos por metro desde la cara de la viga; m(x) y v(x) con la presión de Bellos integrada en Y y la
     carga uniforme de la zarpa, el relleno y las sobrecargas; se barre X y gobierna el mayor (como las franjas de la
     combinada). Flexión y εt con la malla y, cortante en una dirección con el Vc de cimentación, mínimo de losa y
     separación de 3h y 450 mm, desarrollo de las barras y desde la cara de la viga; con momento negativo, concreto
     simple (D-072).
  5. Sin punzonamiento, franjas transversales ni transferencia γf·Msc: la carga de la columna la toma la viga.
     Aplastamiento con A2 dentro de la cara superior de la viga (lx × bw, altura H) y pasadores anclados en H.
- **Pesos:** la zarpa y el alma (carga lineal bw·(γc·(H − h) − γf·min(H − h, D1)) a lo largo de X); el relleno sobre la
  zarpa menos el alma y, sobre la viga, menos las columnas; el cortante horizontal actúa a H + pedestal.
- **Otros ajustes:** las barras superiores de la T van en el ancho de la viga; los estribos no recortan lateralmente
  las barras de la zarpa; el desarrollo de las barras x no se reduce por As requerido / As provisto (la sección no es
  rectangular) y el de las superiores usa la altura total para el factor de posición; la separación de las barras
  superiores la controla la fisuración de vigas.
- **Ejemplo:** `plantilla_t_invertida_etabs.json` (los dos perfiles): ZT-1 con los nudos 15 y 1659 del Excel, viga de
  1000 × 1700 mm sobre zarpa de 9.0 × 3.6 × 0.6 m; cumple (máxima razón 0.98, refuerzo superficial). Con alma de 800 o
  900 mm aparecía torsión por los casos con EY y mandaba Aℓ,min con el Acp de la T; se ajustó el ejemplo.
- **Oráculo:** `derive_inverted_t.py` (cumple, ala delgada, aleta escasa y momento positivo); se detectan las mutaciones
  del ala igual a B, sin el límite hf ≥ 0.5bw, sin el peso del alma, sin la regla isostática, aletas sin la carga
  uniforme y A2 sobre la base.

### D-094: dirección principal de las zapatas combinadas y en T invertida

- **Fecha:** 2026-11-11
- **Problema:** la zapata combinada (D-080) y la T invertida (D-093) se modelan como una viga a lo largo de X, con las
  cargas en ejes globales de ETABS y sin rotarlas. Una zapata cuyas columnas están alineadas en la Y global no se podía
  declarar: intercambiar X e Y en la plantilla dejaba las fuerzas mal asignadas, y rotarlas en los Excel ensucia el
  flujo de trabajo con ETABS.
- **Decisión del usuario:** cada zapata combinada o en T invertida declara su dirección principal, la de la viga,
  con `principal_direction`: `x` (por defecto, el comportamiento anterior) o `y`. El JSON se escribe en ejes globales,
  como está la zapata en planta: con `y`, `ly` es la dimensión paralela a la viga y las columnas van a distintas `y`.
  Los Excel de ETABS no se modifican. Los resultados y la memoria quedan en ejes de la viga, con una nota que explica
  el giro (recomendación aceptada por el usuario).
- **Implementación:**
  1. El cálculo trabaja en ejes de la viga (X a lo largo de ella). Con `y`, `model/combined.py` pasa la zapata a esos
     ejes al cargar el proyecto, donde ya se hacen las conversiones: giro de +90° alrededor de Z (X de la viga = +Y
     global, Y de la viga = −X global). Se intercambian lx y ly; las columnas pasan a x' = y, y' = −x, con cx' = cy y
     cy' = cx; las mallas x e y (y `first`) se intercambian; las cargas, como vectores: Vx' = Vy, Vy' = −Vx, Mx' = My,
     My' = −Mx (P no cambia). `top`, estribos, refuerzo superficial, capas de torsión, `band` y la viga de la T no
     tienen dirección propia. `domain/`, `mechanics/` y los perfiles no cambian.
  2. La plantilla de ETABS acepta el campo y pasa al proyecto la geometría y las fuerzas tal cual.
  3. Con `y`, `resultado.json` trae `principal_direction` en `geometry [mm]` y la memoria nombra las dimensiones
     ("Largo de la viga (ly declarado)") y advierte el giro; con `x` la salida no cambia.
- **Control:** la misma zapata con la viga en X y girada en planta con la viga en Y (escrita en ejes globales) da las
  mismas verificaciones, valor por valor, en la combinada y en la T invertida; la importación conserva geometría y
  fuerzas y el modelo las rota; caso `viga-en-y` en `derive_combined_service.py`, con su propia matriz de giro, escrito
  en ejes globales. Los ejemplos declaran `principal_direction: "x"` de forma explícita; la huella no cambia.

### D-095: momento positivo y negativo en las dos direcciones y diagramas de la zapata combinada

- **Fecha:** 2026-11-11
- **Problema:** la viga larga ya revisaba el momento positivo y el negativo, pero la memoria mostraba una sola flexión (la de
  mayor DCR); las franjas transversales solo tenían momento positivo, porque su carga era la fuerza de la columna
  repartida con la forma de la presión (D-080, D-085), sin los pesos; y no había diagramas de momento ni de cortante.
- **Decisiones del usuario:**
  1. Franja transversal con la carga neta real, como las aletas de la T invertida (D-093): q(y) = s·forma(y) − w·b, con w
     la carga uniforme mayorada (zapata, relleno y sobrecargas: la misma `net_load` del caso), b el ancho de la franja y
     s tal que ∫q dy = F de la columna. Con la forma uniforme es F/B, como antes; donde la presión baja o se anula, la
     carga uniforme manda y aparece el momento negativo. Se revisa además, en cada voladizo, la sección del mayor momento
     negativo (64 puntos entre la cara y el borde) si no está en la cara. Sin barras superiores transversales, el
     negativo es de concreto simple en el ancho de la franja (D-072); si el nivel sísmico no lo permite, es FAIL.
  2. Diagramas: la envolvente de todos los casos mayorados (máximo y mínimo en cada punto) con el caso de cada extremo.
- **Implementación:**
  - `combined_columns.strip_load` y `strip_cantilever` (franja), `flexure.plain_strip_check` (concreto simple con el ancho
    de la franja). Cada sección de la viga larga y de las franjas lleva en su nota el signo del momento físico ("momento
    positivo" o "momento negativo"); la memoria separa por él (y por "concreto simple" en el nombre) los capítulos
    "momento positivo" y "momento negativo" de la viga larga y de la dirección transversal; si un signo no aparece, lo
    dice.
  - `domain/footing/combined_diagrams.py`: envolventes con las funciones de las verificaciones (sin fórmulas nuevas):
    M(x) y V(x) de la viga larga (con el salto en el eje de cada columna), los voladizos de cada franja y, en la T
    invertida, las aletas por metro en la sección x que gobierna cada caso. El motor los calcula, `resultado.json` los
    trae en `combined_footings[].diagrams` y `figures.diagram_figures` los dibuja en
    `diagrama_<zapata>_longitudinal.svg` y `diagrama_<zapata>_transversal.svg`; la memoria (texto y PDF) los muestra en el
    capítulo "Diagramas de momento y cortante" con la tabla de los extremos.
  - Correcciones de paso: la verificación de concreto simple no permitido conserva la nota de la sección (antes quedaba
    sin ubicación) y, entre verificaciones sin razón, gobierna la de mayor demanda.
- **Control:** oráculo `derive_combined_columns.py` con la carga neta escrita aparte y el caso `negativo-transversal` (Mx
  grande: la presión se anula hacia −Y y aparece el negativo de concreto simple); los diagramas cierran en cero en los
  bordes libres y, en la cara de la columna, dan el momento de la sección revisada; en la sección que gobierna la
  flexión positiva de la viga larga, la envolvente vale lo mismo que la revisión (el pico cae en el eje de la columna,
  modelada como carga puntual, y no se revisa ahí: la norma revisa en las caras).
- **Diferencias en los ejemplos:** `zapata_combinada.json` (los dos perfiles): 370 verificaciones PASS antes y después;
  cambian 72 valores de las franjas transversales entre −3 % y +2 % (efecto de la carga neta con presión variable); no
  aparece momento negativo. Huellas actualizadas de `zapata_combinada.json` y de las plantillas de combinadas y T
  invertida (estas, con las plantillas y los Excel del commit).

### D-096: un solo comando por ejemplo (`run`)

- **Fecha:** 2026-11-11
- **Decisión del usuario:** cada ejemplo del repositorio se corre con un solo comando que deja en una carpeta el
  `resultado.json`, las memorias PDF y TXT y las figuras. Las plantillas de ETABS declaran sus Excel (`etabs_files`,
  rutas relativas a la plantilla). El diseño por tipologías y la curva costo-N son ejemplos distintos, cada uno con su
  archivo: la curva es `curva_tipologias.json`, el mismo proyecto de `diseno_tipologias.json` con un bloque
  `curve: {"n": "1-6"}`.
- **Implementación:** `engine.run_plan` reconoce el ejemplo por su contenido (plantilla de ETABS: `load_factors`, o
  miembros con `etabs_unique_name`; diseño: `design` y `columns`, curva si trae `curve`; si no, proyecto de
  verificación), resuelve los Excel y la salida por defecto `results/<perfil>/<elemento>/<ejemplo>/` (D-058). La CLI
  `run` encadena los pasos que ya existían (importar, diseñar, `report`, `typology-curve`); con una carpeta corre todos
  sus ejemplos y resume. Los comandos de cada paso siguen disponibles. Las importaciones no copian `etabs_files` al
  proyecto. Los `LEEME` y el README quedan con un comando por ejemplo.
- **Huella:** la curva (`curva_*.json`) no entra: repite el diseño para cada N y tarda minutos con un proceso.

### D-097: band exclusivo, barras superiores transversales, retracción y temperatura por zona y datos de resistencia

- **Fecha:** 2026-11-11
- **Problema:** en la zapata combinada, el band se sumaba a la malla inferior y dentro de su franja; no había forma de
  declarar barras superiores en la dirección transversal (el negativo de las franjas era siempre de concreto simple,
  D-095); el mínimo fuera de las franjas era el de losa solo con la malla inferior; y la memoria no mostraba los datos
  con que se calcula cada resistencia (por ejemplo, el ancho de la franja).
- **Decisiones del usuario:**
  1. El band es el único refuerzo inferior transversal en su zona, que es la franja de la columna (columna + d/2 a cada
     lado, D-080); la malla inferior y va solo fuera de las zonas de band.
  2. `top_transverse`: barras superiores paralelas a Y, uniformes en todo el largo, debajo de las superiores x.
  3. Retracción y temperatura por zona, con el refuerzo inferior más el superior de cada dirección, por metro. Reemplaza
     el mínimo de losa fuera de las franjas. Por ahora solo en la zapata combinada; queda pendiente evaluar si aplica a
     los demás elementos y a las aletas de la T invertida.
  4. Datos de resistencia en la memoria de vigas y zapatas: los valores que entran al cálculo (por ejemplo, β1), no su
     procedimiento.
- **Norma (PDF en `references/`):**
  - ACI 318-25 24.4.3.2 (tabla): ρ ≥ 0.0018 sobre el área bruta, para todo fy. 24.4.3.3: separación ≤ min(5h, 450 mm).
    R24.4.3.2 permite repartir el área entre las dos caras.
  - NSR-10 C.7.12.2.1: 0.0020 con fy ≤ 350 MPa; 0.0018 con 420 MPa; 0.0018·420/fy ≥ 0.0014 si es mayor (por grado,
    D-062). C.7.12.2.2: separación ≤ 5 veces el espesor y ≤ 450 mm. CR7.12.2 permite repartir entre las caras.
  - CR7.12.1 aclara que estas disposiciones son para losas estructurales, no para losas sobre el terreno. Aplicarlas a
    la zapata combinada es criterio del usuario, no exigencia de la norma.
- **Implementación:**
  - `codes/<perfil>/footing.py`: `shrinkage_temperature_ratio(fy)` y `shrinkage_temperature_max_spacing(h)`, con el
    numeral `shrinkage_temperature`. En NSR-10, `min_reinforcement_ratio` usa la misma cuantía.
  - `model/combined.py`: `top_transverse` (opcional). Si la zapata tiene viga (T invertida), se rechaza: pendiente para
    las aletas.
  - `combined_columns`:
    - `transverse_bottom` quita de la malla y las barras que caen en las zonas de band, para punzonamiento, transferencia
      y franjas.
    - `strip_member` arma la franja con el band (o la malla y) abajo y las superiores transversales arriba. Con barras
      superiores en la franja, el momento negativo lo revisan las reglas de vigas; sin ellas, sigue siendo de concreto
      simple (D-095).
    - En la transferencia de momento, la parte negativa en Y usa las superiores transversales en bslab.
    - Desarrollo: el band (o la malla y) con el mayor momento positivo de las caras, y las superiores transversales con
      el mayor momento negativo de la franja.
    - `shrinkage_checks`: zonas X en todo el ancho (malla x + top), Y fuera de las zonas de band (malla y +
      top_transverse) y cada zona de band (band + top_transverse); cuantía por zona y separación por capa. Se conserva
      la separación de la malla y de 3h y 450 mm (flexión en una dirección).
  - Datos de resistencia:
    - Flexión de vigas y franjas: b, h, d, As, f'c, fy, β1, a.
    - Flexión de zapatas: además c y εt.
    - Cortante: bw, d, ρw, λ, f'c.
    - Concreto simple de la franja: b y f'c.
- **Control:** oráculo `derive_combined_columns.py`. El band es exclusivo en las franjas, el punzonamiento y la
  transferencia; la retracción se revisa por zona; el nuevo caso `superior-transversal` tiene band solo en C1 y momento
  negativo tomado por las barras superiores (resistencia biaxial con la sección reflejada).
- **Diferencias en los ejemplos:**
  - `zapata_combinada.json` (los dos perfiles): ningún estado cambia (PASS antes y después).
    - En las franjas, el acero baja de 4631 a 2840 mm² (C1) y de 5114 a 3124 mm² (C2) porque la malla ya no se suma
      al band; φMn baja alrededor del 37 %.
    - La mayor relación sube de 0.941 a 0.974 (acero mínimo de la franja de C1).
    - El mínimo fuera de las franjas se reemplaza por 9 verificaciones de retracción y temperatura, todas PASS.
  - Vigas y zapata céntrica: los mismos valores; solo se agregan datos de resistencia.
  - Por pedido del usuario, `zapata_combinada.json` y `plantilla_combinadas_etabs.json` (los dos perfiles) declaran
    `top_transverse` #5 c/300 recto. En `zapata_combinada.json` sigue todo en PASS (380 verificaciones, mayor relación
    0.974); la retracción en Y sube a 2194 mm²/m fuera del band y a 3030 mm²/m en cada zona de band; las franjas no
    tienen momento negativo, así que esas barras no se desarrollan como refuerzo a tracción.
  - Huellas actualizadas; las plantillas de zapatas se calcularon con las plantillas y los Excel del commit.

### D-098: ejemplos para iterar, copia congelada para las pruebas y nombres estandarizados

- **Fecha:** 2026-11-11
- **Problema:** el usuario itera cambiando los ejemplos y los Excel de ETABS, y esos mismos archivos alimentaban las
  pruebas, las huellas y la CI: cada cambio local rompía pruebas, y cada commit obligaba a separar sus datos de los del
  cambio.
- **Decisiones del usuario:**
  1. En cada carpeta de ejemplos, una subcarpeta `pruebas/` con la copia que usan las pruebas; afuera, los archivos para
     iterar. Los dos quedan versionados en Git.
  2. Nombres: `<tipo>.json` con las cargas declaradas y `<tipo>_etabs.json` con las cargas de los Excel. Cambian
     `plantilla_vigas_etabs` → `viga_rectangular_etabs` (B34 y B37, 300 × 500), `plantilla_zapatas_etabs` →
     `zapata_centrica_etabs`, `plantilla_combinadas_etabs` → `zapata_combinada_etabs`, `plantilla_t_invertida_etabs` →
     `zapata_t_invertida_etabs` y `plantilla_diseno_zapatas_etabs` → `diseno_tipologias_etabs`. Las decisiones
     anteriores conservan los nombres de su época.
- **Implementación:**
  - `examples/<perfil>/<elemento>/pruebas/` y `examples/etabs/<elemento>/pruebas/`: copia del commit 544d440 (no de
    los cambios locales del usuario). Las plantillas de `pruebas/` leen los Excel de `examples/etabs/<elemento>/pruebas/`.
  - Pruebas, huellas (`tests/fingerprints.json`, con las rutas de `pruebas/`) y CI leen solo `pruebas/`; las plantillas
    se reconocen por el sufijo `_etabs`.
  - `run` sobre una carpeta salta las subcarpetas `pruebas/` (se corren pidiéndolas); su salida por defecto es
    `results/<perfil>/<elemento>/pruebas/<ejemplo>/`.
- **Diferencias:** ninguna de cálculo: las 18 huellas calculadas desde `pruebas/` son iguales a las anteriores.

### D-099: barras superiores de la zapata combinada con la estructura de la malla inferior

- **Fecha:** 2026-11-11
- **Decisión del usuario:** el refuerzo superior de la zapata combinada se declara con una estructura como la de
  `bottom`, en lugar de `top` (barras x) y `top_transverse` (barras y, D-097) por separado.
- **Formato:** `top: {"first", "end", "x", "y"}`.
  - `x` (paralelas a X) e `y` (paralelas a Y, uniformes en todo el largo) son `{designation, spacing}`. Cada una es
    opcional, pero se exige al menos una, porque una zapata puede necesitar barras superiores en una sola dirección.
  - `first` es la dirección más cercana a la cara superior; es obligatoria si se declaran las dos.
  - `end` aplica a las dos direcciones, como en `bottom`.
  - Con `principal_direction: "y"` se intercambian x, y y `first`, como en `bottom` (D-094).
  - En la T invertida, `top.x` es obligatorio (va en la viga) y `top.y` se rechaza; las aletas siguen pendientes.
- **Implementación:**
  - `model/combined.TopMat` reemplaza a `TopBars` y a `top_transverse`.
  - `mesh.top_rows` reemplaza a `top_row` y `top_transverse_row`: la dirección de `first` queda por dentro del estribo
    y la otra va debajo de ella. Con `first: "x"`, la geometría es la de antes.
  - La plantilla de ETABS, la validación, `resultado.json` y la memoria (fila "Barras superiores") usan el formato nuevo.
- **Control:**
  - Oráculos de la viga larga, de las columnas y de la T invertida con la entrada nueva; sus valores esperados son los
    mismos.
  - Caso nuevo `superior-primero-y` (`top.first = y`).
  - Los ejemplos de combinadas y de T invertida (`pruebas/` y los de iterar) quedaron convertidos.
- **Diferencias:** ninguna de cálculo. Las verificaciones de los 6 ejemplos de combinadas y T invertida son idénticas,
  valor por valor, a las del formato anterior. Sus huellas cambian solo porque cambia cómo se escribe `top` en
  `resultado.json` y en la memoria.

### D-100: capítulo de requisitos técnicos en subcapítulos y separaciones con el máximo como lo exigido

- **Fecha:** 2026-11-11
- **Problema:** en la tabla de requisitos, la columna "Exigido" mostraba la demanda y "Suministrado" la capacidad. En las
  separaciones eso queda al revés de lo que se lee: la demanda es la separación dispuesta y la capacidad el máximo.
  Una separación de 150 mm frente a un máximo de 145 mm aparecía como "Exigido 150 mm, Suministrado 145 mm, NO CUMPLE".
- **Decisiones del usuario:**
  1. Corregir la presentación.
  2. Organizar el capítulo en subcapítulos, con una tabla del refuerzo mínimo superior e inferior en las direcciones
     principal y secundaria.
- **Implementación (solo presentación; el cálculo y `resultado.json` no cambian):**
  - En las verificaciones cuyo límite es un máximo (símbolo de capacidad "…máx"), lo exigido es "≤ máximo" y lo
    suministrado la separación. En las demás, lo exigido es "≥ mínimo". El signo, el número y la unidad van unidos por
    espacios de no separación.
  - Subcapítulos, en este orden: refuerzo mínimo, separación del refuerzo, deformación neta de tracción y otros
    requisitos. Un subcapítulo sin verificaciones no se muestra.
  - Zapata combinada:
    - El refuerzo mínimo abre con una tabla por dirección (principal X: viga larga; secundaria Y: franjas o aletas) y
      capa: inferior (acero mínimo de flexión con momento positivo), superior (con momento negativo) y retracción y
      temperatura (inferior + superior por metro, por zona). Cada fila va en su ubicación gobernante.
    - Una nota dice qué combinación de dirección y capa no tiene acero mínimo de flexión.
    - Los demás mínimos (cortante, punzonamiento, pasadores) van en una tabla aparte.
  - PDF: cada columna conserva al menos el ancho de su palabra más larga y el resto del ancho se reparte entre las
    columnas largas, para que no se partan palabras como "CUMPLE".
- **Diferencias:** en las 18 huellas cambia solo `memoria.txt`; `resultado.json` es igual.

### D-101: dirección principal y secundaria en la zapata combinada y salida en los ejes declarados

- **Fecha:** 2026-11-11
- **Problema:** con `principal_direction: "y"`, el JSON se escribe en ejes globales (D-094), pero la memoria y
  `resultado.json` salían en ejes de la viga (X a lo largo de ella). Lo mostrado no coincidía con lo declarado.
  Además, la nomenclatura mezclaba "viga larga", "dirección larga", "franjas transversales" y barras "x"/"y".
- **Verificación pedida por el usuario:** en las franjas transversales, Vu en la cara de la columna es el de la sección
  a d de esa cara (ACI 9.4.3.2 y 13.2.7.2; NSR-10 C.11.1.3; `strip_demands`). Lo comprueban el oráculo independiente y
  el ejemplo: con d = 794.85 mm, la sección a d queda 795 mm más allá de la cara y Vu es igual en las dos.
- **Decisiones del usuario:**
  1. Salida en los ejes declarados. El cálculo sigue en ejes de la viga; la memoria, `resultado.json` y las figuras
     vuelven a los ejes globales que se escribieron. El formato del JSON de entrada no cambia.
  2. Nomenclatura: dirección principal y secundaria, con el eje global entre paréntesis en títulos y tablas (por
     ejemplo, "Dirección principal (Y global)"). También cambian los nombres de las verificaciones en `resultado.json`.
- **Implementación:**
  - **Nombres** (al crear las verificaciones): las barras se nombran por su dirección, no por un eje.
    - "Direccion principal: separacion maxima (barras inferiores)" (antes "Viga larga: … (barras inferiores x)").
    - "Desarrollo barras inferiores, direccion principal".
    - "Desarrollo barras superiores, direccion secundaria (franja de la columna …)".
    - "Retraccion y temperatura: cuantia (direccion secundaria, …)".
    - "Transferencia de momento por flexion (direccion principal)" y "Acero minimo por punzonamiento (…)", con
      `PunchedColumn.labels`.
    - "Flexion concreto simple (cara superior, direccion principal)".
    - "Direccion secundaria: separacion maxima (malla inferior)".
    - Las aletas de la T: "(direccion secundaria)".
    - La zapata aislada conserva "barras x/y", porque ya está en ejes globales.
  - **Ejes:** `domain/footing/declared.py` convierte, con el giro inverso del de la carga (x = −y', y = x'):
    - las verificaciones (`declared_checks`): los rótulos de caras, bordes y ejes de las notas; la z de las franjas,
      desde el borde −X global; y los valores con eje (ex/ey, Mx/My en la base, pasiva, centroide, Msc, Jc y γv del
      punzonamiento, esquinas del perímetro y presiones en las esquinas);
    - los diagramas de la dirección secundaria (`declared_envelope`): posiciones reflejadas, V con el signo cambiado.
    - `results.combined_footing_data` devuelve la geometría (lx, ly), las columnas (x, y, cx, cy), las cargas, las
      mallas (`bottom`, `top`) y las propiedades con eje (Ix/Iy, Sx/Sy, núcleo) como se declararon.
    - `geometry [mm]` trae siempre `principal_direction`.
  - **Memoria:**
    - Capítulos "Dirección principal (X|Y global): …" y "Dirección secundaria (Y|X global), franjas transversales: …".
    - Ubicaciones "dirección principal en z = … mm desde −Y" y franjas "(z = … mm desde −X)".
    - Geometría con la dirección principal como dato y una nota de los ejes.
    - La tabla de mínimos (D-100) va con el eje de cada dirección.
  - **Diagramas:** `diagrams.principal` y `diagrams.secondary` (antes `longitudinal` y `transverse`); figuras
    `diagrama_<zapata>_principal.svg` y `diagrama_<zapata>_secundaria.svg`.
  - **Tildes:** el glosario las pone también a palabras precedidas de paréntesis ("(dirección").
- **Control:**
  - Los oráculos de la viga, las columnas y la T invertida cambian solo en los nombres; los valores esperados son
    iguales.
  - La prueba de D-094 compara la zapata en X con la misma girada en Y. Exige iguales nombres, estados, demandas y
    capacidades; y notas, z, valores con eje, diagramas, geometría, columnas, cargas y mallas convertidos con una
    conversión escrita aparte en la prueba.
- **Diferencias:** ninguna de cálculo. Las huellas de las zapatas combinadas y en T cambian por los nombres, las notas,
  la geometría y la memoria. Las de vigas y zapatas aisladas no cambian.

### D-102: bslab limitado por la geometría, separación mínima y capítulo de requisitos por tipo de refuerzo

- **Fecha:** 2026-11-11
- **Decisiones del usuario:**
  1. bslab (ACI 8.4.2.2.3: el ancho de la columna más 1.5h a cada lado; NSR-10 C.13.5.3.2, igual) es el menor entre
     el de la norma y el que permite la geometría. A cada lado se toma el menor entre 1.5h y la distancia de la cara
     al borde de la zapata. La norma no habla del borde; el recorte es criterio del usuario. El ancho de las franjas
     transversales (columna + d/2 a cada lado) ya se recortaba con la base (D-080); se verificó.
  2. El capítulo de índices DCR solo reporta las revisiones de resistencia. Los requisitos (cuantías, separaciones,
     deformación neta y otros) se revisan en su capítulo.
  3. El capítulo de requisitos técnicos se organiza así:
     - refuerzo mínimo;
     - separación del refuerzo, con dos apartados: separación máxima y separación mínima;
     - deformación neta de tracción;
     - otros requisitos.
     Cada requisito va por tipo de refuerzo: las revisiones de flexión, por cara en tracción y, en la zapata
     combinada, por dirección.
  4. Las tablas de ese capítulo tienen solo las columnas requisito, exigido, suministrado, referencia normativa y
     resultado.
  5. Separación mínima: el tamaño del agregado es obligatorio. Sin `materials.max_aggregate`, la verificación queda
     INCOMPLETE.
- **Norma (PDF en `references/`):**
  - ACI 318-25 25.2.1: separación libre entre barras paralelas de una capa ≥ el mayor de 25 mm, db y (4/3)dagg.
  - NSR-10 C.7.6.1: separación libre ≥ db, pero no menor de 25 mm. C.3.3.2(c): el agregado no supera 3/4 de la
    separación libre mínima, es decir, separación libre ≥ (4/3)·agregado. NSR-10 permite omitir ese límite a juicio
    del profesional; no se omite, por la decisión 5.
- **Implementación:**
  - `shear.slab_limits`: bslab recortado. Se usa en el acero mínimo por punzonamiento (también su As requerido), en la
    transferencia por flexión y en su parte negativa. Si el borde lo recorta, el valor `bslab sin recortar` da c + 3h.
  - `codes/<perfil>/development.min_clear_spacing` y el numeral `min_spacing`.
  - `domain/footing/spacing`: revisa cada refuerzo declarado con su separación. En la aislada, cada malla y dirección
    y la franja central; en la combinada, las barras inferiores y superiores de cada dirección y el band de cada
    columna.
  - `materials.max_aggregate` (mm) en el proyecto y en el diseño por tipologías, que lo pasa al proyecto diseñado. Los
    ejemplos de zapatas declaran 19 mm (dato ilustrativo).
  - Memoria:
    - Capítulo de requisitos en subcapítulos, con un nivel de título nuevo (`h3`).
    - Cada fila es un requisito por tipo de refuerzo; la tabla de mínimos por dirección y capa de D-100 queda dentro
      de la tabla general.
    - El capítulo DCR omite los requisitos.
- **Pendiente:** la separación mínima en vigas (posiciones de cada capa y separación vertical entre capas, ACI 25.2.2,
  NSR-10 C.7.6.2).
- **Control:**
  - Oráculos independientes de punzonamiento (aislada y combinada) con el recorte de bslab: cambian los casos de borde
    y esquina de la aislada y los de la combinada (c + 3h = 2700 mm > 2400 mm de ancho).
  - Separación mínima en el oráculo de combinadas, con el caso `band-apretado`: separación libre de 24.6 mm frente a
    25.4 mm, FAIL.
  - Prueba del INCOMPLETE sin agregado.
- **Diferencias en los ejemplos:**
  - Ningún estado cambia; todos siguen en PASS.
  - En `zapata_combinada.json`, bslab baja de 2900 a 2600 mm en las transferencias; en `zapata_combinada_etabs.json`,
    de 3900 a 3800 mm.
  - Las zapatas que elige el diseño por tipologías son las mismas.
  - Las memorias de vigas cambian solo por el capítulo DCR.

### D-103: datos y avisos de la memoria; cortante de franja que excede φVc

- **Fecha:** 2026-11-11
- **Pedido del usuario** (revisión de la memoria de la zapata combinada):
  1. En la tabla de presión por caso, las excentricidades ex/lx y ey/ly (fracción de su dimensión, ejes declarados) y la
     región de Bellos y Bakas (2017). Se aplica también a la zapata aislada (la tabla es la misma).
  2. En la revisión de contacto, la combinación con la menor área en contacto (la gobernante: mayor razón fracción
     mínima / fracción) y la comparación de áreas Ac ≥ Ac,mín = fracción mínima × A. La verificación agrega los valores
     `A contacto` y `A minima` (en m² en `resultado.json`).
  3. Los esfuerzos de punzonamiento por esquina, como una matriz por columna o grupo: una fila por combinación, una
     columna por esquina con sus coordenadas en el encabezado, vu,máx y la esquina crítica; el máximo de cada fila en
     negrilla (entre asteriscos en el texto).
  4. **Cortante de las franjas de la dirección secundaria con Vu > φVc** (sin estribos en la franja): **decisión del
     usuario**: el excedente lo debe asumir el refuerzo transversal de la viga de cimentación. La verificación queda
     CUMPLE con demanda = φVc (DCR = 1), con los valores `Vu` y `excedente para la viga` (Vu − φVc) y una nota; el Av,min
     que la franja exigiría también queda a cargo de la viga. No se verifica aquí. `resultado.json` los reúne en
     `foundation_beam_shears` (caso, columna, sección, V) y la memoria trae una tabla en el capítulo de cortante de la
     dirección secundaria y un aviso al comienzo.
  5. Los avisos de la viga de cimentación (momentos de D-087 y cortantes del punto 4) en rojo y negrilla en el PDF
     (bloque `alert` con `tone: "danger"`); en el texto, con "‼ ATENCIÓN:".
- **Control:** oráculo `derive_combined_columns.py` con la misma regla escrita aparte (`_beam_shear`); cambian a CUMPLE
  con DCR = 1 las franjas que no cumplían cortante en los casos `delgada`, `negativo-transversal`,
  `superior-transversal` y `superior-primero-y`, y el excedente se compara con el del paquete; la mutación que quita la
  regla se detecta.
- **Otros:** se corrigieron 6 errores de `mypy` que ya estaban en HEAD en `derive_combined_columns.py` y
  `test_combined_footing.py` (tipos opcionales sin acotar y una variable reutilizada); `AGENTS.md` se unió en `CLAUDE.md`
  (pedido del usuario).

### D-104: capítulos de la memoria de la zapata combinada en subcapítulos y solicitaciones internas por elemento

- **Fecha:** 2026-11-11
- **Pedido del usuario:**
  - Capítulo 1: 1.1 concreto estructural, 1.2 acero de refuerzo y 1.3 suelo.
  - Capítulo 2: 2.1 zapata combinada, 2.2 acero de refuerzo, 2.3 suelo y 2.4 columnas.
  - Capítulo 3, que une los antiguos 3 (solicitaciones) y 4 (diagramas): 3.1 sobrecargas, 3.2 combinaciones de esfuerzos
    admisibles (ASD), 3.3 combinaciones de resistencia última (LRFD), 3.4 presión sobre el suelo y 3.5 solicitaciones
    internas: cortante y momento de la dirección principal y de la franja de cada columna, cada diagrama con la tabla de
    sus secciones críticas.
- **Decisión del usuario:** 3.5.1 cortante y 3.5.2 momento de la dirección principal; luego cortante y momento de la franja
  de cada columna en el orden declarado (en la T invertida, de las aletas por metro). Las tablas dan, en cada sección
  crítica, el máximo y el mínimo de la envolvente y su caso.
- **Implementación (solo presentación; ninguna verificación cambia):**
  - `combined_diagrams`: cada envolvente trae `sections` (`CriticalValues`): en la dirección principal, las caras de las
    columnas, las secciones a d hacia cada tramo (`moment_sections`, `shear_sections`) y las posiciones del momento
    positivo y del negativo máximos; en las franjas, las caras de la columna y a d; en las aletas, las caras de la viga y
    a d. Son puntos de muestreo: el valor de la tabla es exacto. `declared_envelope` las lleva a los ejes declarados.
  - `figures.diagram_figures`: un SVG de un panel por magnitud y elemento, `diagrama_<zapata>_<elemento>_cortante.svg` y
    `_momento.svg`; desaparecen `diagrama_<zapata>_principal.svg` y `_secundaria.svg`.
  - `document`: `_combined_materials`, `_combined_geometry` y `_combined_actions` arman los capítulos 1 a 3; el peso
    unitario del concreto pasa a 1.1. Se quitan `_combined_demands`, `_diagrams` y la tabla de extremos. Los capítulos
    siguientes se renumeran (geotecnia pasa al 4). La zapata aislada y las vigas no cambian.
- **Diferencias:** en las huellas de las zapatas combinadas y en T cambian `resultado.json` (las `sections` de los
  diagramas) y `memoria.txt`. En las vigas, la zapata aislada y el diseño por tipologías cambia solo `memoria.txt`: la
  tabla de materiales lista primero las filas del concreto y luego las del acero (los mismos valores).

### D-105: estilo de la memoria y de las figuras

- **Fecha:** 2026-11-11
- **Pedido del usuario:** una presentación más moderna sin perder la formalidad, y figuras con rótulo y leyenda.
  Aprobó la muestra (`zapata_combinada`, NSR-10) con el ajuste de la planta de presiones.
- **PDF** (`reporting/pdf.py`):
  - encabezado con el elemento y la norma desde la segunda página, y pie con el número de página; márgenes de 15 mm;
  - título con "Memoria de cálculo" y el elemento en azul oscuro (31, 56, 100), regla, datos en dos columnas y un cuadro
    de resultado a todo el ancho en el color del estado (verde, rojo, ámbar o gris) con el DCR máximo;
  - capítulos en azul con regla, subcapítulos en azul, tercer nivel en gris; un título no queda solo al pie de página;
  - tablas con encabezado azul y texto blanco, filas alternas sombreadas, bordes grises tenues y el encabezado repetido
    al cambiar de página; notas en gris.
- **Figuras:**
  - numeradas por capítulo ("Figura 3.3", en `document._assemble`), con el rótulo debajo en el PDF y en el texto;
  - leyenda en un recuadro debajo del dibujo, sin tapar las curvas: máximo y mínimo en los diagramas; zapata, columna,
    presión en la esquina y esquina sin contacto en la planta; títulos internos en el azul de la memoria;
  - la planta de presiones sigue la proporción de la zapata (`figures.pressure_aspect`): sin franjas en blanco en las
    zapatas alargadas.
- **Diferencias:** ninguna de cálculo. En las huellas cambia `memoria.txt` (rótulos numerados de las figuras).

### D-106: refuerzo principal de la viga de la T invertida declarado como en las vigas

- **Fecha:** 2026-11-11
- **Decisiones del usuario:**
  1. El refuerzo principal superior e inferior de la viga de la T invertida se declara como en las vigas: `beam.layers`
     (depth, role, bars) y `beam.stirrups`; además `beam.end` (tipo de extremo de sus barras, obligatorio: el desarrollo
     lo necesita y no se supone). `top`, `stirrups`, `skin` y `torsion_layers` de la zapata se rechazan en la T.
  2. El refuerzo de la aleta sigue como en la zapata combinada (`bottom: {first, end, x, y}`), sin band.
  3. La capa inferior de la viga (la de flexión más profunda) puede salir del alma, sobre la zarpa, hasta el ancho
     efectivo o hasta un ancho declarado (`beam.bottom_width`); donde no cubre van las barras x de la malla de la zarpa.
- **Reglas:** la viga cuenta sus capas y las barras x de la malla que caen dentro del ala efectiva bf (D-093); las barras
  de la capa inferior fuera de bf existen pero no cuentan. Los estribos de la viga no encierran la malla de la zarpa. El d
  de la viga es la profundidad de su capa inferior. El desarrollo de las barras de la viga usa sus capas (separación
  mínima entre barras de la capa y `beam.end`). Se revisa la separación libre mínima de cada capa de flexión de la viga
  con posiciones o separación declaradas (D-102).
- **Error corregido de D-093:** la fila de barras inferiores de la T medía su profundidad desde la zarpa, pero el
  desarrollo usaba la altura total de la viga, así que veía más de 300 mm de concreto debajo y aplicaba ψt = 1.3 (barras
  superiores) a las barras inferiores. Ahora la fila sale de la capa de la viga y ψt = 1.0.
- **Ejemplos:** `pruebas/zapata_t_invertida_etabs.json` (los dos perfiles), convertidos con el mismo refuerzo: barras
  superiores en sus posiciones, la capa inferior con las barras #8 c/100 dentro del ala, la piel como capas `skin` y los
  estribos en la viga; la malla de la zarpa pasa a `first: "y"` (las barras de las aletas, las más bajas, debajo de la
  capa inferior de la viga). Siguen en PASS. Diferencias: desarrollo de las barras inferiores 0.598 → 0.460 (el error
  corregido); aletas 0.596 → 0.546 en flexión y 0.597 → 0.522 en cortante (ACI; d de la malla y mayor); fisuración de la
  viga 0.655 → 0.691 (recubrimiento de la capa inferior). La copia de iterar del usuario también se convirtió.
- **Presentación:** las capas se describen con cantidad y designación ("9 #8") y las de piel como "piel" (antes
  "flexión"); por eso cambia también `memoria.txt` de las vigas, sin otra diferencia.
- **Oráculo:** `derive_inverted_t.py` con la entrada por capas y el caso `capa-angosta` (bottom_width = 1200 mm: las
  barras de la malla fuera de la capa cuentan dentro del ala); se detectan las mutaciones que cuentan la malla bajo la
  capa y que omiten las barras de la capa fuera del alma.

### D-107: diseño de la zapata combinada rectangular de dos columnas (v3 Fase 3B)

- **Fecha:** 2026-11-12
- **Decisiones del usuario:** retomar la v3 Fase 3 antes de la Fase 5; el diseño propone dimensiones (largo, ancho,
  posición, espesor) y todo el refuerzo, al menor costo, cada solución aprobada por la verificación existente, como en
  D-069; el centroide de la base va sobre la resultante de las cargas de servicio D+L (si una columna está en un lindero,
  el voladizo de ese lado se limita a lo declarado); las barras de la viga larga van continuas, sin cortes (los puntos de
  corte quedan para las vigas, v1); f'c variable entre los de la lista, con sus precios, como en D-069.
- **Entrada:** `diseno_combinada.json` con `columns` (dos, con su eje en ejes globales y cualquier origen), `principal_direction`
  y el bloque `combined_design`, que comparte con el diseño por tipologías los límites de búsqueda (`DesignLimits`) y añade
  `max_cantilever_start` y `max_cantilever_end`. Formato en [formatos/zapatas.md](formatos/zapatas.md).
- **Reglas** (`design/footing/combined.py`; sin fórmulas propias):
  - D+L es el caso de servicio sin sismo de mayor carga total. La resultante usa la fuerza vertical de cada columna
    (`column_vertical`) y sus momentos y cortantes llevados a la base, como `combined_resultant`: con el centroide en
    ella, ese caso no tiene excentricidad.
  - Largo mínimo que cubre las columnas, al paso; luego los mayores (el primero con solución y dos más, la heurística de
    D-069). Ancho mínimo, al paso, que cumple la revisión geotécnica. Espesor mínimo con solución por bisección y los
    mayores mientras el costo del concreto solo (cota inferior: el ancho mínimo no decrece con el espesor) no alcance el
    mejor.
  - Refuerzo por grupos (barras inferiores y superiores x, `band` de cada columna, malla y, barras superiores y, piel y
    pasadores). Cada uno empieza en la opción más liviana que ya cumple los límites del perfil que la verificación revisa
    en él y, ante una falla suya, pasa a la más liviana que no la repetiría: menos o igual área total y por metro
    (resistencia y cuantías), diámetro mayor o igual con separación menor o igual (desarrollo: ld crece con db y decrece
    con cb), menos luz libre (separación mínima) o mayor separación (separaciones máximas y fisuración). Las fallas de
    cortante, punzonamiento, torsión y deformación unitaria piden más espesor.
  - Costo: concreto por m³ según f'c y acero por kg, con las posiciones de barras de la verificación.
- **Desviaciones del plan aprobado:** no se diseñan estribos (el cortante lo resuelve el espesor) ni refuerzo por torsión
  (si la torsión supera el umbral se sube el espesor; si no alcanza, FAIL), y la pieza 3A de estribos queda pendiente.
  Se exploran además dos largos mayores que el mínimo: con el mínimo una columna puede quedar al ras del borde y el
  desarrollo de sus barras no tener dónde cumplir.
- **Piezas 3A:** `design/bars.py` (`bar_options`, `Spread`, `bar_count`): las barras para un As requerido, que antes
  estaban dentro del diseño por tipologías; este la usa ahora sin cambiar sus resultados (huellas iguales).
- **Ejemplo:** `diseno_combinada.json` en los dos perfiles (las columnas y cargas de `zapata_combinada.json`, con origen
  en C1). NSR-10 (DES): f'c = 28 MPa, base de 6700 × 1700 × 800 mm con el centroide en (2955.1, 91.4) mm, 9.11 m³ y
  503 kg. ACI 318-25 (special): f'c = 21 MPa, 6700 × 1700 × 900 mm, 10.25 m³ y 537 kg. Las dos memorias de la zapata
  diseñada salen CUMPLE. `run` lo diseña con un proceso por f'c (unos 70 s).
- **Oráculo:** `derive_combined_design.py`: la resultante de D+L, el largo y el ancho mínimos, con el voladizo máximo 0
  (lindero) y con la viga en la Y global. Las pruebas verifican entera la solución del ejemplo y que ninguna opción más
  liviana de las barras de la viga larga ni de cada `band` también cumpla (con el resto igual); esta prueba encontró dos
  errores de la búsqueda, corregidos antes de cerrar: dos fallas del mismo grupo en una ronda descartaban la opción
  siguiente, y una falla de cuantía por metro descartaba opciones con el mismo número de barras y menor separación.

### D-108: caso de carga que ubica la base de la zapata combinada

- **Fecha:** 2026-11-12
- **Problema:** D-107 ubica la base con el caso de servicio sin sismo de mayor carga total. Con varias combinaciones de
  servicio sin sismo (D, D+L, D+0.75L+0.75Lr), o con una combinación con sismo sin marcar, la regla puede elegir una que
  el ingeniero no considera la sostenida. Afecta también a las cargas que vendrán de ETABS (3C), cuyas combinaciones se
  declaran en `load_factors` de la plantilla.
- **Decisión del usuario (opción A):** el caso se declara en `combined_design.placement_case` (por ejemplo
  `"SERVICIO 1 (D+L)"` con ETABS). Debe existir en las dos columnas, ser de servicio y no tener sismo; si no, la entrada
  es inválida. Sin él se aplica la regla de D-107, y la descripción de `proyecto.json` (que la memoria muestra) y
  `resumen.json` dicen qué caso ubicó la base y cómo se eligió.
- **Ejemplos:** `diseno_combinada.json` declara `"placement_case": "D+L"` (el mismo caso que elegía la regla: la base no
  cambia; cambian la descripción y, por ella, las huellas de proyecto.json, resultado.json y memoria.txt).
- **Oráculo:** `derive_combined_design.py`, caso `caso-declarado` (placement_case = D: la base se corre hacia la resultante
  de D, distinta de la de mayor carga).

### D-109: alcance de lo pendiente de la v3 Fase 3 (estribos, torsión, T invertida y 3C)

- **Fecha:** 2026-11-12
- **Decisiones del usuario** (definiciones para planear; la implementación de cada punto lleva su plan y su decisión):
  1. **Estribos de la viga larga:** decide el costo. Para cada espesor se prueba sin estribos y con estribos (Vs
     requerido, Av,min y separación máxima del perfil, con la pieza 3A de estribos) y gana la solución más barata, aunque
     resulte una zapata más delgada con estribos. Reemplaza la regla de D-107 de resolver el cortante solo con el espesor.
  2. **Torsión de la viga larga:** refuerzo, decide el costo. Si Tu supera φTth se diseñan estribos cerrados (At/s) y Aℓ
     en las caras laterales (la piel cuenta como Aℓ, D-090) y se compara con subir el espesor; gana la más barata.
  3. **T invertida:** el diseño decide todo con alma mínima. El ancho del alma parte de la columna más ancha (más un
     margen declarado) y crece al paso; se buscan el alto de la viga, el espesor de la zarpa, el ancho y el largo de la
     base, las capas de la viga, la malla de la zarpa y los estribos, al menor costo. Si el alto propuesto vuelve la viga
     de gran altura (luz libre / alto ≤ 4, ACI 9.9.1.1, NSR-10 C.10.7.1), la propuesta se declara `deep_beam` y se revisa
     con los criterios de D-089 (límites de sección, refuerzo mínimo y detallamiento), con el aviso de que no hay
     puntal-tensor (decisión del usuario, 2026-11-12).
  4. **3C, pares de columnas desde ETABS:** declarados en la plantilla (Unique Name de los dos nudos, dirección principal,
     `placement_case` y voladizos máximos); el resto va a las tipologías aisladas.
- **Enfoques del diseño de combinadas** (aclaración del usuario, 2026-11-12): (1) a partir de dos columnas declaradas se
  diseña su zapata combinada, rectangular o en T invertida; (2) como las tipologías de las zapatas aisladas, se toman
  todos los nudos y se busca la configuración por tipologías más económica. Por ahora se trabaja solo el enfoque 1; el
  2 (que incluye el punto 4, 3C) queda pendiente.

### D-111: nudos de ETABS que entran al diseño por tipologías

- **Fecha:** 2026-11-12
- **Pedido del usuario:** declarar qué Unique Name entran al diseño por tipologías desde ETABS, porque algunos apoyos no
  son zapatas céntricas.
- **Estado previo:** ya entraban solo los Unique Name listados en `columns[].etabs_unique_names` de la plantilla; los demás
  nudos de los Excel se ignoraban sin aviso.
- **Decisión del usuario:** agregar `exclude_unique_names` (quita nudos listados sin borrarlos de su grupo; cada uno debe
  estar en `columns[]` y no puede quitarlos todos) y avisar los Unique Name de los Excel que no entran (no listados o
  excluidos): en la importación (`FootingImportSummary.omitted` y un aviso en la consola) y al final de la descripción del
  proyecto de diseño, que llega a la memoria. Sin cambios de cálculo; el ejemplo lista los 73 nudos y no cambia.

### D-110: estribos y torsión en el diseño de la zapata combinada (enfoque 1)

- **Fecha:** 2026-11-12
- **Decisiones del usuario (D-109, puntos 1 y 2; plan aprobado):** el costo decide entre estribos y espesor; la torsión
  sobre el umbral la toman estribos cerrados y Aℓ (la piel cuenta, D-090), comparados por costo con subir el espesor.
- **Entrada:** `combined_design.stirrup_bars` (opcional). Sin ella no se proponen estribos y todo sigue como en D-107.
- **Pieza 3A:** `design/stirrups.py` (`stirrup_options`, `StirrupFrame`): estribos cerrados de menor a mayor peso por metro
  (ramas en número par hasta 100 mm entre ramas, separaciones al paso entre la máxima del perfil con Vs = 0 y 75 mm). La
  reutilizarán las vigas.
- **Búsqueda:** los estribos son un grupo opcional: entran solo si falla el cortante o la torsión de la viga larga, así
  que cada espesor da primero la solución sin estribos y el barrido de espesores (cota del concreto) compara costos.
  Clasificación de fallas: resistencia a cortante, Av,min, separación de estribos, refuerzo transversal y mínimo de
  torsión → estribos; refuerzo longitudinal y distribución de torsión → piel; dimensiones de la sección (cortante o
  torsión), punzonamiento, deformación unitaria y el cortante de las franjas → espesor. Tipos nuevos: la separación
  que falla por las ramas a lo ancho pide más ramas (ACI 9.7.6.2.2; NSR-10 no la limita); At/s mayor que el área de una
  rama sobre la separación pide barra mayor o separación menor (más ramas no ayudan); Aℓ salta a la proporción
  requerida/provista que falta.
- **Ancho por desarrollo:** si un band o las barras y se agotan por desarrollo (su largo disponible crece con el ancho,
  no con el espesor), se prueba el ancho siguiente hasta plan_max. Lo reveló el caso de torsión: con Mx en C2, el band de
  C1 tenía 291 mm para desarrollarse y el mínimo es 300 mm.
- **Costo:** estribos con dos ramas verticales por estribo más las intermedias y el cierre a lo ancho, en todo el largo.
- **Ejemplos:** `diseno_combinada.json` declara `"stirrup_bars": ["#3", "#4"]`. NSR-10: antes f'c = 28 MPa, 6700 × 1700
  × 800 mm, costo 8 360 336; ahora f'c = 28 MPa, 6600 × 1700 × 700 mm con estribos #3 de 4 ramas c/280, costo 8 114 759
  (−2.9 %). ACI 318-25: antes f'c = 21 MPa, 6700 × 1700 × 900 mm, costo 8 657 562; ahora f'c = 28 MPa, 6600 × 1700 × 700
  mm con #3 de 6 ramas c/280 (más ramas por la separación a lo ancho), costo 8 206 420 (−5.2 %). Las dos memorias salen
  CUMPLE. Cambian sus huellas.
- **Pruebas:** con estribos el ejemplo sale más delgado y más barato que el mejor sin estribos con el mismo f'c; ninguna
  opción de estribos más liviana también cumple; caso de torsión (C2 con Mx = −300 kN·m de servicio): con h = 800 mm la
  toman estribos cerrados #4 de 4 ramas c/220 y piel #7 c/100, con ancho 1800 mm, y la verificación entera cumple.
- **Limitación:** Aℓ solo se toma con la piel; las barras de flexión no cuentan como Aℓ (D-027), así que una torsión que
  la piel no alcance sube el espesor.

### D-112: diseño de la zapata combinada con las cargas de ETABS (enfoque 1)

- **Fecha:** 2026-11-12
- **Decisión del usuario:** el enfoque 1 (dos columnas declaradas) toma también las cargas de los Excel de ETABS, con
  `placement_case` igual al nombre de la combinación de `load_factors`.
- **Entrada:** plantilla con `combined_design` (`EtabsCombinedDesignTemplate`): las dos columnas con su Unique Name, sección
  y posición, `load_factors`, `loads_source` y `etabs_files`, como la plantilla de verificación de la combinada (D-084);
  sin `dowels` ni `band`, que propone el diseño. La revisión de `loads_source` es una sola función para las dos plantillas.
- **Flujo:** `import-etabs-footings` (o `run`) escribe el proyecto de diseño, que se valida como `CombinedDesignProject`
  (con `placement_case` entre los casos importados), y `run` lo diseña y genera la memoria.
- **Ejemplo:** `diseno_combinada_etabs.json` en los dos perfiles (columnas C15 y C1659 de ZC-A). NSR-10 y ACI 318-25:
  f'c = 28 MPa, 6800 × 3100 × 1100 mm, centroide en (276.4, 7.2) mm de los ejes de las columnas, costo 21 393 042;
  memoria CUMPLE. La copia de iterar de NSR-10 sale de la `zapata_combinada_etabs.json` de iterar del usuario
  (columnas C_Ext y C_Int).
- **Huellas:** entra en la huella con importación, diseño y verificación. Al registrarla apareció un error de la prueba:
  el nombre empieza por `diseno_` y tomaba la rama del diseño por tipologías, que fallaba sin aviso y registraba un
  proyecto vacío; se corrigió la rama y la prueba exige ahora que el diseño devuelva un proyecto.

### D-113: diseño de la zapata combinada en T invertida (enfoque 1)

- **Fecha:** 2026-11-12
- **Decisiones del usuario (D-109, punto 3, y plan aprobado):** el diseño decide todo con alma mínima (la columna más
  ancha más un margen declarado, creciendo al paso); si el alto la vuelve de gran altura, se declara `deep_beam` y se
  revisa con D-089.
- **Entrada:** `combined_design.shape = "inverted_t"` con `web_margin`, `web_step` y `beam_h_min/step/max`; `h_min/step/max`
  pasan a ser los de la zarpa. Se rechazan sin la T o incompletos.
- **Código normativo nuevo:** `deep_beam.max_span_to_depth()` en los dos perfiles (4; ACI 9.9.1.1(a), NSR-10 C.11.7.1),
  con su numeral en `clauses()["definition"]`.
- **Búsqueda** (`design/footing/combined.py`, con los grupos, la clasificación y el costo de la rectangular): el alto de
  la viga recorre la bisección y el barrido; para cada alto la zarpa crece si fallan las aletas y el alma si fallan las
  dimensiones de la sección (cortante, torsión o límite de viga alta). Grupos: capa superior de la viga (en el alma,
  As requerido con el ala a compresión), capa inferior (en el alma por dentro del estribo y en el ala, As con el alma a
  compresión; su área y su peso salen de las barras que se colocan), barras x de la zarpa fuera del ancho cubierto,
  barras y de las aletas (con su mayor momento), piel, estribos y pasadores. La separación del refuerzo distribuido de
  viga alta se asigna a los estribos o a la piel según cuál exceda. Las capas se colocan con el mayor diámetro de
  `stirrup_bars`, así sus posiciones no cambian con el estribo elegido.
- **Validación de entrada como condición:** la primera corrida del ejemplo salió NO CUMPLE en la memoria: con la zarpa
  menor que 0.5bw el ala no cuenta y la capa inferior quedaba en las caras del alma, fuera del estribo; la verificación
  estructural no lo revisa pero la validación de entrada sí. Se corrigió la colocación y el diseño exige ahora que la
  solución pase `validate_project`, la misma validación que corre `run`.
- **Ejemplo:** `diseno_t_invertida.json` en los dos perfiles (las columnas y cargas de `diseno_combinada.json`). NSR-10:
  f'c = 21 MPa, base de 7300 × 1900 × 300 mm, viga de 800 × 700 mm, estribos #4 de 6 ramas c/230, costo 7 998 309 (la
  rectangular con estribos: 8 114 759). ACI 318-25: f'c = 21 MPa, 7300 × 1900 × 250 mm, viga de 800 × 700 mm, #4 de 6
  ramas c/210, costo 7 874 576. Las dos memorias salen CUMPLE; no son de gran altura.
- **Pruebas:** la T del ejemplo pasa la validación y la verificación entera; ninguna opción más liviana de las capas de
  la viga ni de los estribos también cumple (encontró que la capa inferior se comparaba con un área estimada en todo el
  ancho, distinta de la colocada; corregido); con columnas alineadas y alto 1300 mm la viga se declara `deep_beam`, la
  revisan los criterios de D-089 y la verificación entera cumple; clasificación de las fallas propias de la T.

### D-114: DCR de 0.99 en el cortante de franja que toma la viga, memoria vertical y plantilla de ETABS de la T

- **Fecha:** 2026-11-12
- **Decisiones del usuario:**
  1. El cortante de franja de la dirección secundaria con Vu > φVc (D-103) se reporta con DCR = 0.99 (antes 1), con la
     demanda en 0.99·φVc. En la propia revisión, además del aviso al comienzo y de la tabla de D-103, la memoria dice
     en rojo y negrilla que el cortante excedente (Vu − φVc, en el valor `excedente para la viga`) lo debe asumir el
     refuerzo transversal de la viga de cimentación.
  2. Las hojas de la memoria en PDF van en orientación vertical (antes horizontal).
  3. Plantilla de ETABS para el diseño de la T invertida: un ejemplo propio con su huella.
  4. T invertida: `top` se declara como `bottom` (`first`, `end`, `x`, `y`) y es la malla superior de la zarpa. El
     refuerzo de la viga sigue en `beam.layers`. D-106 rechazaba `top` en la T; D-097 dejaba pendientes las barras
     superiores de las aletas.
  5. Las capas de la viga de la T se pueden declarar solo con sus barras, sin x (`"bars": ["#6", "#6"]`), como en las
     vigas.
- **Reglas:**
  - Con `top.y`, el momento negativo de cada aleta se revisa por metro con esas barras ("Aleta: flexion, barras
    superiores"), con d medida desde la cara inferior, y se revisa su desarrollo desde la cara de la viga. Sin `top.y`,
    sigue el concreto simple (D-072).
  - La capa inferior declarada solo con barras se reparte a igual separación en el ancho cubierto (`bottom_width` o el
    ala efectiva): al recubrimiento si llega al borde de la base, y por dentro del estribo si el ala no cuenta. Las
    demás capas siguen la regla de las vigas, entre las esquinas del estribo. La separación mínima de cada capa usa
    esas posiciones.
- **Control:**
  - El oráculo `derive_combined_columns.py` reporta la demanda en 0.99·φVc, y una prueba revisa el DCR y el aviso en la
    memoria del caso `delgada`.
  - Oráculo `derive_inverted_t.py`, caso `aleta-superior` (Mx grande y `top.y` #5 c/200): momento negativo de
    14.9 kN·m/m frente a φMn = 115.9 kN·m/m. Como ese Mx tuerce la viga por encima del umbral, en este caso solo se
    comparan las aletas.
  - La T de `pruebas/zapata_t_invertida_etabs.json`, con las capas declaradas solo con sus barras, importa, valida y
    verifica en CUMPLE.

### D-115: sin la excepción de 4/3 del As,min en las zapatas combinadas y en T

- **Fecha:** 2026-11-12
- **Decisión del usuario:** en las zapatas combinadas (la viga de la dirección principal y las franjas) y en la T
  invertida no se aplica la excepción del acero mínimo de flexión: ACI 318-25 9.6.1.3 y NSR-10 C.10.5.3 dicen que, si
  el As provisto en cada sección es al menos un tercio mayor que el requerido por análisis, no hace falta cumplir 9.6.1.1
  y 9.6.1.2. Allí se exige siempre As ≥ As,min. Reemplaza lo que D-081 adoptaba para la viga larga. En las vigas sigue
  la excepción (D-022, D-081). La zapata aislada usa el mínimo de losa, que no tiene esta excepción.
- **Implementación:**
  - `beam/flexure.flexure_checks` recibe el `StationInput`; con `foundation`, el As,min no busca el As de análisis y
    queda "Sin la excepción de 9.6.1.3" en la nota.
  - El As requerido de la reducción de la longitud de desarrollo (`steel_excess`) es el mayor entre el de análisis y el
    As,min completo.
  - El diseño de la combinada parte del As,min completo (sin 4/3) al proponer barras.
- **Control:** los oráculos de la viga (`derive_combined_beam.py`, que también usan las franjas) y de la T exigen
  As ≥ As,min. En los casos del oráculo NSR-10 pasan de CUMPLE a NO CUMPLE 22 secciones de la viga, 47 de las franjas
  y 3 de la T, que antes cumplían por la excepción.

### D-116: sin acero mínimo por flexión en las secciones de franja con momento negativo

- **Fecha:** 2026-11-12
- **Decisión del usuario:** en las franjas de la dirección secundaria, el momento negativo no exige acero mínimo por
  flexión, porque lo toma la viga de cimentación. Las barras superiores de esa dirección cumplen el mínimo de retracción
  y temperatura (D-097), y la memoria lo dice en la nota de la sección. Con D-115, un momento negativo diminuto exigía
  el As,min completo y bloqueaba el diseño.
- **Implementación:** `combined_columns._negative_minimum`: en una sección de franja con Mu < 0, "Flexion: acero minimo
  (M3)" queda CUMPLE, sin demanda, con la nota. La resistencia a flexión negativa sigue revisándose: con las barras
  superiores si las hay, o si no de concreto simple.
- **Control:** el oráculo `derive_combined_columns.py` aplica la misma regla.

### D-117: la búsqueda del diseño de la combinada y la T corrige cada falla de detallado en su grupo

- **Fecha:** 2026-11-12
- **Problema:** con D-115, el As,min completo lleva la búsqueda a barras más densas. Tres fallas de detallado iban a un
  grupo que no las corrige, lo agotaban y terminaban en "h":
  - "Torsion: distribucion del refuerzo longitudinal" se trataba como falta de área de la piel.
  - La separación mínima de las capas de la viga de la T se trataba como falla de las barras y de las aletas.
  - La barra de esquina de torsión no depende de la separación, sino de dónde queda la barra extrema.
- **Reglas:** no cambia ninguna verificación. Cambian dos textos y la clasificación de las fallas.
  - La nota de la distribución del refuerzo de torsión (ACI 9.7.5.1, NSR-10 C.11.5.6.2) nombra la capa: "la capa
    superior/inferior a … mm". La etiqueta de la separación mínima de las capas de la viga de la T nombra su posición:
    "capa inferior/superior/intermedia a … mm de la viga".
  - Cada problema de la nota de torsión va a su grupo:
    - capas separadas en altura → menor separación de la piel;
    - barras de torsión delgadas → piel de mayor diámetro;
    - una fila sin barras de esquina → en esa capa, una separación que deje la barra extrema a no más de un diámetro
      de la esquina (`_corner` de cada opción, con las barras centradas como en `mesh`);
    - una fila con barras separadas más de 300 mm → menor separación en esa capa.
  - La viga de la T se revisa volteada (D-093), así que su capa "superior" es la inferior de la entrada.
  - La separación mínima de una capa de la viga de la T va a esa capa, `bottom_x` o `top_x`.
  - Una falla de la rama exterior a torsión (At/s > Ab/s) descarta solo los estribos de igual o mayor diámetro con
    Ab/s menor o igual. Con un estribo más delgado, Ao crece y el At/s requerido baja, así que esa opción puede cumplir.
  - T invertida, con las cargas del ejemplo de ETABS (M⁻ ≈ 3420 kN·m):
    - Si la capa superior o inferior de la viga se queda sin opciones, o no tiene ninguna, la señal es "web": un alma
      más ancha, con el mismo alto. Antes subía el alto hasta el límite y no había solución.
    - El diseño propone la malla superior de la zarpa (`top.y`, D-114) como grupo opcional. Se activa si el momento
      negativo de las aletas no lo toma el concreto simple, o si este no se permite (D-072). Sus fallas (flexión,
      desarrollo, separación) van a ese grupo; antes "Aleta: concreto simple" engrosaba la zarpa.
    - El refuerzo distribuido de la viga alta (transversal y longitudinal) descarta, como Aℓ de torsión, las opciones
      que no llegan a la proporción que falta. Antes subía una opción por ronda y se agotaban las rondas.
- **Control:** `test_torsion_is_taken_by_closed_stirrups_and_skin` y `test_tall_t_beam_is_declared_deep_and_checked`
  vuelven a encontrar solución con D-115.

### D-118: torsión de placa (Wood-Armer) en la zapata combinada rectangular

- **Fecha:** 2026-11-12
- **Estado:** implementada.
- **Problema:** la torsión T(x) de la zapata combinada rígida se revisaba como torsión de vigas (ACI 318-25 22.7,
  NSR-10 C.11.5; D-088, D-090, D-110), con estribos cerrados y Aℓ. Una zapata es una placa: la torsión de placa no se
  diseña como la de una viga.
- **Referencia:** Wood (1968) y Armer (1968). Ninguna de las dos normas trae el método. Se apoya en la libertad de
  análisis que cumpla equilibrio y compatibilidad (ACI 318-25 4.4 y 6.2; NSR-10 C.8.3).
- **Decisiones del usuario:**
  1. mxy = T(x)/B, uniforme en el ancho B. Es conservador: no cuenta con el cortante de borde de Kirchhoff.
  2. Se aplica solo a la combinada rectangular. El alma de la T invertida es una viga y conserva la torsión de vigas.
  3. Wood-Armer completo en las dos direcciones. Las barras y, inferiores y superiores, se revisan en todo el largo con
     my\* por metro. Donde |mxy| > 0, esto reemplaza "momento cero → solo retracción y temperatura".
  4. Las revisiones de torsión de vigas se eliminan en la combinada rectangular. Los estribos quedan solo para el
     cortante (D-103, D-110) y `torsion_layers` se rechaza en la entrada.
- **Reglas (Wood-Armer completo):**
  - Inferior: mx\* = mx + |mxy| y my\* = my + |mxy|. Si mx\* < 0: mx\* = 0 y my\* = my + |mxy²/mx|. Si my\* < 0:
    my\* = 0 y mx\* = mx + |mxy²/my|.
  - Superior: lo mismo con los signos opuestos.
  - mx = M(x)/B. my es el de las franjas dentro de cada band y 0 fuera de ellas.
- **Implementación:**
  - Desacople conservador. Las barras x usan Wood-Armer con my = 0 y las barras y con mx = 0. Con my = 0, mx\* es el
    mayor posible: my solo reduce mx\*, en la rama my\* < 0. Lo mismo vale para my\* con mx = 0. Los dos pares juntos
    cumplen el criterio de Wood-Armer, (mx\* − mx)(my\* − my) ≥ mxy², así que la dirección x no depende de las franjas.
    Quedan formas cerradas: abajo máx(m + |mxy|, 0) y arriba mín(m − |mxy|, 0).
  - **Viga larga** (`combined_beam`):
    - las secciones candidatas siguen siendo las caras y los puntos con V = 0;
    - se eligen la del mayor Mu inferior y la del mayor Mu superior;
    - cada cara con momento es una estación de flexión. El cortante se revisa una vez, sin torsión de vigas.
    - La nota de la flexión trae M, T y mxy.
  - **Franjas:** |mxy| es el mayor |T|/B en los dos bordes de la franja, a cada lado del par de la columna. Las reglas
    son las mismas, con D-116 en la cara superior.
  - **Fuera de las franjas:** la sección de mayor |mxy| de cada caso (64 tramos y los bordes de las franjas), por metro:
    - "Direccion secundaria: torsion de placa (barras inferiores)", con la malla y;
    - "(barras superiores)", con `top.y`;
    - sin `top.y`, el concreto simple de D-072.
    - No se exige As,min de flexión, porque el mínimo de la zapata es el de losa.
  - **Desarrollo:** el de las barras x y el de las franjas usan los momentos de Wood-Armer.
  - **Entrada:** `torsion_layers` se rechaza, y la memoria y el resultado ya no lo muestran.
  - **Diseño:** las barras x, los band y las barras y fuera de las franjas parten de los momentos de Wood-Armer. Los
    estribos quedan solo para el cortante.
- **Control:**
  - `tests/test_plate.py` revisa cada rama de `mechanics/plate.py` con valores calculados a mano.
  - Oráculo `derive_combined_beam.py`. Los casos de torsión de vigas pasan a ser de placa: `torsion-placa`,
    `torsion-placa-alta` y `torsion-sin-superior`. `torsion-como-piel` se retira, porque D-090 ya no aplica.
  - Oráculo `derive_combined_columns.py`: las franjas y las barras y fuera de ellas.
  - En las pruebas, la clave de cada estación lleva la cara.
- **Memoria:** la tabla de mx, my, mxy, mx\* y my\* está en el capítulo de solicitaciones (3.6, D-119).

### D-119: band superior, cortante de placa fuera de las franjas, memoria por zona y Vu en valor absoluto

- **Fecha:** 2026-11-12
- **Decisiones del usuario:**
  1. Cada columna de la combinada puede declarar un band superior (`band_top`): las barras superiores transversales de
     su franja, para el momento negativo de la franja y el de la torsión de placa. Donde lo hay, `top.y` va solo fuera
     de esa zona, como la malla inferior frente al `band` (D-097). El diseño también lo propone.
  2. La memoria trae capítulos propios para la dirección secundaria fuera de las franjas band: momento positivo,
     momento negativo y fuerza cortante.
  3. El cortante fuera de las franjas es el de placa. Con my = 0, el equilibrio da qy = ∂mxy/∂x = (dT/dx)/B.
  4. Vu de cortante en una y dos direcciones: gobierna el mayor valor absoluto en las secciones críticas.
  5. El índice DCR reporta cada verificación por dirección y por signo de momento, por ejemplo "Cortante: resistencia
     dirección principal momento negativo".
  6. En cada franja, Vu = V por flexión + V por torsión. El V por torsión es el salto de T entre los bordes de la franja
     repartido en su ancho, |T(x1) − T(x0)|/B. El par de la columna no está en el my de la franja, que se carga solo con
     F repartida con la forma de la presión, así que no se cuenta dos veces.
  7. **Memoria:**
     - las franjas se reportan por columna, un subcapítulo por franja, con Mu = M flexión + M torsión y
       Vu = V flexión + V torsión;
     - fuera de las franjas, M flexión = 0 y V flexión = 0, con la misma composición;
     - una tabla de Wood-Armer (3.6) con mx, my, mxy y mx\*, my\* de cada cara en la sección gobernante de cada
       revisión de flexión.
- **Reglas:**
  - **Band superior:**
    - Se coloca en el ancho de la franja (columna + d/2 a cada lado), como `top.y`: debajo de `top.x` si esa dirección
      va más cerca de la cara.
    - Es la capa superior de la franja (si no lo hay, `top.y`), y se usa en su desarrollo y en su separación mínima.
    - En la retracción por zona es la capa superior de la zona de band. Sin `band`, abajo cuenta la malla y.
    - En el punzonamiento, la parte negativa en bslab suma `top.y` fuera de las zonas y el band superior de cada
      columna.
    - Sin `top`, termina como la malla inferior. La T no lo usa, y la plantilla de diseño no lo acepta declarado.
  - **Cortante de placa:**
    - dT/dx en una sección es ∫y·p dy de la presión del suelo en esa línea. La carga uniforme es simétrica en el
      ancho y no aporta.
    - Se revisa por metro, en la sección de mayor qy fuera de las franjas (64 tramos y los bordes de las franjas),
      frente a φVc de cimentación con la malla y inferior y Mu = |mxy| en esa sección. Solo se revisa si hay torsión de
      placa.
    - Si falla, el diseño pide espesor.
  - **Vu en valor absoluto.** Se revisó cada cortante:
    - la viga de la combinada, sus franjas, la viga alta y la zapata aislada ya usaban |Vu|, la última en las dos
      caras;
    - en el punzonamiento gobierna el mayor esfuerzo de las esquinas;
    - las aletas de la T tomaban solo el mayor cortante positivo. Ahora `Flanges.governing("shear")` busca el mayor
      |V| a lo largo de X en las dos aletas. En los casos actuales del oráculo no cambia ningún valor.
  - **Etiqueta de franja.** La sección "mayor momento negativo hacia el borde" pasa a llamarse "mayor M negativo hacia
    el borde". Con Wood-Armer esa sección puede tener también un momento de diseño positivo, y la frase se confundía con
    el signo de la estación.
- **Control:**
  - Oráculo `derive_combined_columns.py`, con dos casos nuevos:
    - `band-superior`: band superior en C1, `top.y` solo fuera de su zona, torsión de placa y cortante fuera de las
      franjas;
    - `band-superior-sin-top`: band superior sin `top`, la cara superior fuera de las franjas en concreto simple.
  - Oráculo `derive_inverted_t.py`: el cortante de las aletas con el mayor |V|.

### D-120: en la combinada, la parte negativa del momento transferido no pasa a la viga de cimentación

- **Fecha:** 2026-11-12
- **Decisión del usuario:** con el band superior (D-119), la zapata combinada tiene barras superiores en las franjas.
  Por eso, la parte negativa de γf·Msc (ACI 8.4.2.2, NSR-10 C.11.11.7.1 y C.13.5.3) ya no la toma la viga de
  cimentación, como en D-087:
  - la resisten las barras superiores dentro de bslab (top fuera de las zonas de band superior más el band superior de
    cada columna) o, sin ellas, el concreto simple si el nivel sísmico lo permite (D-072);
  - si no alcanzan, la verificación NO CUMPLE.
  - La zapata aislada conserva D-087.
- **Implementación:**
  - `domain/footing/shear._negative_transfer_checks`: en la combinada, CUMPLE o NO CUMPLE con demanda y capacidad, sin
    el valor `para la viga`.
  - El resultado de la combinada ya no trae `foundation_beam_moments`. La memoria ya no tiene la tabla "Momentos para
    la viga de cimentación" ni su aviso.
  - En el diseño, la falla pide `top_x` en la dirección principal y el band superior de la columna en la secundaria.
- **Control:** el oráculo `derive_combined_columns.py` aplica la misma regla.

### D-121: solo examples/ dentro de la sincronización con GitHub

- **Fecha:** 2026-11-12
- **Decisión del usuario:** se versiona `examples/` (como siempre) y se ignora `results/`, que guarda solo su esqueleto
  (`.gitkeep`, D-058). Primero se pidió versionar también `results/` y se aplicó en `.gitignore`; el usuario lo revirtió
  el mismo día: los resultados son salida generada y se regeneran en cada máquina con `structurelab-rc run`.
- **Estado:** en GitHub `results/` nunca tuvo más que el esqueleto; ningún resultado local se subió.

### D-122: band superior en C2 del ejemplo de pruebas de la zapata combinada

- **Fecha:** 2026-11-12
- **Problema:** al cerrar D-114 a D-120, `pruebas/zapata_combinada.json` salía NO CUMPLE en los dos perfiles. Con la
  torsión de placa (D-118, mxy ≈ 71.5 kN·m/m), la franja de C2 tiene momento negativo en las secciones a d de las caras
  ±Y (Mu = 76 kN·m frente a φMn = 289 kN·m en 1.2D+1.6L), y la separación por fisuración de sus barras superiores
  (`top.y` #5 c/300) superaba el límite de 137 mm (ACI 24.3.2, NSR-10 C.10.6.4, fs = 2/3 fy, cc ≈ 97 mm bajo las
  `top.x`) en 1.2D+1.6L, 1.2D+L+EX y 0.9D+EX.
- **Alternativas consultadas:** (a) corregir el ejemplo, con un band superior en C2 (a1) o `top.y` más denso en todo el
  largo (a2); (b) cambiar la regla: eximir la cara superior de las franjas (b1, se aparta de 24.3) o calcular fs con el
  momento de servicio (b2, ACI 24.3.2.1 y NSR-10 C.10.6.4 lo permiten, pero requiere momentos de servicio por sección).
- **Decisión del usuario:** a1. La copia congelada de los dos perfiles declara en C2 `band_top` #5 c/130, solo en el
  ancho de su franja (D-119); `top.y` sigue a 300 fuera de las franjas. La regla no cambia. La copia de iterar del
  usuario no se tocó.
- **Resultado:** las 425 verificaciones del ejemplo cumplen en los dos perfiles.
- **Ampliación (mismo día, decisión del usuario):** otros dos ejemplos de pruebas habían pasado a NO CUMPLE con D-115 y
  D-118 sin que ninguna prueba lo detectara (la huella solo compara hashes). Se corrigieron en los dos perfiles con el menor
  acero que hace cumplir todas las verificaciones:
  - `zapata_combinada_etabs.json`: `band_top` #5 c/120 en C15 y C1659 de ZC-A (fisuración de la cara superior de sus
    franjas, DCR 2.33; c/130 no alcanza) y la malla inferior x de ZC-A y ZC-B de #8 c/150 a c/140 (As,min de la viga larga
    sin la excepción de 4/3, DCR 1.006). Cumplen las 1810 verificaciones.
  - `zapata_t_invertida_etabs.json`: la capa superior de la viga de #8 a #9 en las mismas posiciones, con la profundidad
    (105.3 mm) y las barras de esquina por dentro del estribo (As,min de la viga con momento negativo, DCR 1.16). Cumplen
    las 454 verificaciones.
- **Pendiente:** b2 (fs con el momento de servicio) queda en la hoja de ruta como mejora, junto con las cargas de
  servicio de las vigas (D-017).

### D-123: la excepción de 4/3 del As,min se declara en cada elemento

- **Fecha:** 2026-11-12
- **Decisión del usuario:** en lugar de quitar la excepción en las zapatas combinadas y en T (D-115) y aplicarla siempre
  en las vigas (D-022, D-081), cada elemento declara si la usa: `min_steel_exception` (sí/no), obligatorio, en cada viga
  (`members[]`), en cada zapata combinada o T (`combined_footings[]`), en el bloque `combined_design` del diseño y en las
  plantillas de ETABS. Sin el campo, la entrada es inválida (no se suponen valores por ausencia de datos). Reemplaza la regla
  de D-115.
- **Alcance:** la excepción de ACI 9.6.1.3 y NSR-10 C.10.5.3 (As ≥ 4/3 del requerido por análisis en lugar de As,min) en
  todo refuerzo de flexión revisado con el As,min de vigas: los dos ejes de las vigas, la viga de la dirección principal y
  las franjas de la combinada, y la viga de la T. No aplica a las mallas de las zapatas ni a las aletas de la T, que usan
  el mínimo de losa, ni a la sección de franja con momento negativo (D-116). La reducción de la longitud de desarrollo por
  exceso de refuerzo usa el mismo mínimo (con la excepción, el menor entre As,min y 4/3 del de análisis).
- **Ejemplos:** todos declaran el campo con el valor que conserva su resultado: `true` en las vigas (como D-022) y `false`
  en las zapatas combinadas, la T y los diseños de combinada (como D-115). Se agregó también a las copias de iterar del
  usuario, porque sin él dejarían de validar.
- **Oráculos:** `derive_combined_beam.py` vuelve a calcular la excepción por bisección cuando se declara (la de antes de
  D-115) y sus casos `minimo-excepcion` y `minimo-no-cumple` la declaran; `derive_combined_columns.py` aplica el mismo
  mínimo en el desarrollo. Las demás entradas declaran el campo sin cambiar sus resultados.

### D-124: tiempo de cálculo: Brent, estados de sección guardados y pruebas en paralelo

- **Fecha:** 2026-11-12
- **Problema:** la suite pasó de 12 a 47 min con D-114 a D-120. Medición (cProfile del diseño de `diseno_combinada`,
  NSR-10, f'c 28): 86 % en verificaciones completas (≈ 250 por f'c, 0.9 s cada una) y 14 % en el As requerido de las
  barras; por dentro, ≈ 90 % en `mechanics/section.section_state`, que buscaba el eje neutro por bisección (≈ 49
  iteraciones sobre todas las barras, 129 815 llamadas por diseño); la flexión biaxial, ≈ 75 % de ese tiempo (busca la
  rotación cuando las barras son algo asimétricas). Las secciones repetidas eran pocas (2.2× por verificación, 1.8× por
  diseño).
- **Decisión del usuario:** reducir el costo de cada verificación antes de pensar en otro algoritmo de búsqueda: un
  algoritmo genético evaluaría más verificaciones, no menos (queda como posible mejora de la calidad del óptimo).
  1. Brent (código propio, `mechanics/roots.find_root`; sin SciPy, para no agregar una dependencia compilada que no
     acelera la función evaluada) en todas las búsquedas continuas, con las mismas tolerancias: el eje neutro, la
     orientación de la flexión biaxial (antes regula falsi de Illinois), el As requerido (`required_area`), el acero de
     análisis de la excepción de 4/3 y el cortante cero de la viga larga. Sirve a vigas y zapatas.
  2. `section_state` guarda sus estados (`lru_cache`, 8192): son inmutables y el diseño repite secciones entre rondas.
  3. `pytest-xdist` en el extra `dev`: `pytest -n auto`. La regeneración de huellas va en un solo proceso.
- **Resultados:** el diseño de `diseno_combinada` (f'c 28) pasó de 266 s a 23 s con la misma solución y las mismas 254
  verificaciones (cada verificación, de 0.9 a 0.07 s). Comparado contra la bisección anterior en vigas (viga T, viga
  alta con la excepción, viga rectangular), la zapata aislada y la combinada, no cambia ningún valor real: solo el
  ruido numérico de Mn2 ≈ 1e-13 kN·m (que la memoria mostraba como −0.0 y ahora 0.0, o al revés) y el cortante en la
  sección "V = 0" de la viga larga, que con bisección dejaba un residuo de 1e-6 kN y ahora es 0. Por eso cambian las
  huellas sin diferencias numéricas; los seis diseños de las huellas dan el mismo `proyecto.json` que antes.
- **Suite:** 2 min en paralelo (`pytest -n auto`, 32 hilos; antes 47 min en un proceso). Lo más lento son las huellas de
  los diseños de la T desde ETABS (≈ 65 s cada una) y de la T y la combinada (≈ 30 s).
- **Ejemplo `diseno_t_invertida_etabs.json` (D-114, punto 3):** con los rangos amplios tarda ≈ 30 min por perfil aun con
  Brent. Decisión del usuario: acotar la copia de `pruebas/` (un f'c, 21 MPa; alto de viga 1400 mm y zarpa 500 mm, los
  de la solución con rangos acotados: base 6800 × 2900 × 500 mm, viga de 1000 × 1400 mm de gran altura, estribos #4 de
  4 ramas c/200, costo 19 279 941; CUMPLE). Así tarda ≈ 1 min por perfil y sigue probando la T desde ETABS de punta a
  punta (planta, alma y todo el refuerzo); la copia de iterar conserva los rangos amplios.
- **Error encontrado al comparar:** Brent pedía el valor de la función en el extremo de área 0, donde la sección sin
  acero no tiene equilibrio; ese extremo usa ahora su valor conocido (φMn = 0) sin evaluar la sección.
- **Pendiente:** vectorizar el cálculo de las barras (NumPy) si hace falta otro salto; la flexión uniaxial en zapatas con
  M2 = 0 (cambia resultados en secciones asimétricas, requiere decisión); acotar los rangos de los ejemplos de diseño de
  `pruebas/` más pesados.

### D-125: despiece de zapatas (v3 Fase 4A)

- **Fecha:** 2026-11-13
- **Decisiones del usuario:** longitud comercial declarada por proyecto (`detailing.stock_length_mm`; sin ella no se
  despieza); clase del empalme calculada por la norma; longitudes redondeadas hacia arriba a 50 mm; marcas por elemento y
  consecutivo. Plan aprobado; el tramo del pasador que entra en la columna es el empalme a compresión del propio pasador
  (las barras de la columna no están en el modelo).
- **Normas** (leídas de los PDF): ACI 318-25 Tablas 25.3.1 y 25.3.2, 25.5.2.1 (Tabla 25.5.2.1) y 25.5.5.1; NSR-10 C.7.1,
  C.7.2 (Tabla C.7.2), C.12.15.1, C.12.15.2 y C.12.16.1. Diferencias entre perfiles: el gancho de 135° de estribo pide en
  ACI el mayor de 6db y 75 mm y en NSR-10 6db sin mínimo; ACI define además el gancho de 90° de estribo con 75 mm de
  mínimo y el de 180°; con fy > 550 MPa el empalme a compresión de ACI (25.5.5.1(c)) exige ℓst y no se calcula.
- **Código:** `codes/<perfil>/detailing.py` (ganchos, doblados y empalmes), `tension_development_length(minimum=False)`
  para el ℓd de los empalmes, `domain/development.lap_splice`, `domain/footing/detailing.py` (las barras de cada zapata
  con sus límites) y `detailing/schedule.py` (neutro: longitudes de corte, empalmes escalonados por longitud comercial,
  marcas y cartilla). `engine` agrega la cartilla al resultado y escribe `cartilla.csv`; la memoria lleva el capítulo
  "Despiece y cantidades".
- **Simplificaciones declaradas:** la clase del empalme usa el As requerido solo en las barras x de la combinada (con el
  mayor momento de su cara, del lado conservador); en las demás barras es clase B. La fracción empalmada es la mitad por
  el escalonamiento. Los estribos de más de dos ramas son estribos de dos ramas anidados. El costo del diseño todavía no
  usa la cartilla.
- **Ejemplos:** la copia de pruebas de `zapata_centrica` y `zapata_t_invertida_etabs` declara 12 m y la de
  `zapata_combinada` 6 m (para cubrir los empalmes: las barras x de 6.85 m se parten en dos tramos con traslapo clase B de
  833 mm abajo y 1083 mm arriba). Cambian sus huellas, por la cartilla en el resultado y en la memoria.
- **Control:** oráculo `derive_detailing.py` (ganchos, doblados, barra en U, estribo cerrado, tramos de una barra
  empalmada, empalmes a tracción y a compresión) y pruebas de coherencia de la cartilla.

### D-126: dibujo del refuerzo de zapatas (v3 Fase 4B)

- **Fecha:** 2026-11-13
- **Decisiones del usuario:** capas por tipo de objeto (concreto, refuerzo, refuerzo cortado, cotas, textos, ejes y
  cartilla) con color y grosor fijos; escala de impresión declarada por proyecto (`drawing.scale`, requiere
  `detailing`); cartilla como tabla con el croquis de cada forma. La memoria lleva las figuras del refuerzo en el capítulo
  "Despiece y cantidades" (pedido del usuario al aprobar el plan).
- **Modelo:** `drawing/model.py` (neutro): vistas con líneas, polilíneas, círculos, textos y cotas en mm reales, en las
  capas fijas; textos de 2.5 y 2.0 mm de papel por la escala. Se guarda como `<nombre>_drawing.json` (en la huella) y
  se escribe como SVG (`drawing/svg.py`, sin dependencias) y DXF (`drawing/dxf.py`, extra `cad`, ezdxf).
- **Una fuente de la geometría:** cada corrida del despiece (`BarRun`) lleva su ubicación (`Placement`: dirección,
  posiciones, nivel y tramo, o las estaciones de los estribos y el centro de los pasadores), tomada de las mismas filas de
  barras que revisa la verificación (`domain/footing/detailing.py`). `run_marks` da las marcas de la cartilla de cada
  corrida. Las vistas genéricas (planta, corte, cartilla) están en `drawing/views.py`; los contornos y los cortes de cada
  tipo de zapata, en `domain/footing/drawing.py`. La piel de la combinada pasa a una corrida por nivel (la cartilla las
  reúne en la misma marca: no cambia).
- **Simplificaciones declaradas:** los pasadores se dibujan en dos caras de la columna a un recubrimiento de ellas
  (su disposición no está en la entrada); en un corte, una barra paralela al plano se dibuja si hay una a menos de una
  separación; las vistas de la combinada van en los ejes de la viga. Falta la planta de localización de las tipologías
  con las coordenadas de ETABS.
- **Ejemplos:** las copias de pruebas de `zapata_centrica`, `zapata_combinada` y `zapata_t_invertida_etabs` declaran
  `drawing.scale = 50`. Cambian su `memoria.txt` (las figuras del capítulo de despiece) y entra `<nombre>_drawing.json` en
  su huella; `resultado.json` no cambia.
- **Control:** `tests/test_drawing.py`: vistas de cada tipo, barras de la planta y del corte frente a las posiciones del
  despiece, capas, alturas de texto, marcas de la cartilla en las vistas, SVG, DXF leído con ezdxf y figuras en la memoria.

### D-127: el costo del diseño sale de la cartilla

- **Fecha:** 2026-11-13
- **Decisión del usuario (plan 4C aprobado):** con `detailing` en el proyecto de diseño, el acero del costo es el de la
  cartilla (D-125): ganchos, empalmes por la longitud comercial y longitudes redondeadas. Sin `detailing`, sigue el
  estimado de barras rectas.
- **Entrada:** `detailing` y `drawing` opcionales en los proyectos de diseño (`FootingDesignProject` y
  `CombinedDesignProject`) y en sus plantillas de ETABS. `drawing` requiere `detailing`, como en la verificación.
- **Cálculo (una fuente de cantidades):**
  - **Combinada y T:** `priced()` es el único que precia cada candidata (antes `priced()` y `_priced_t()`). Con
    `detailing`, el acero sale de `combined_runs` + `schedule`; sin él, de `_estimated_steel`. Así, todas las
    comparaciones de la búsqueda usan el costo real.
  - **Tipologías:** `column_cost()`, que arma la tabla de la DP y del MILP y el costo de cada tipología, usa
    `footing_runs` + `schedule`. La malla dentro de cada tamaño de zapata (`_cheapest_bottom` y `_jointly`) se sigue
    eligiendo con el estimado (`estimate=True`), rápido y suficiente para ordenarlas.
- **Salida:** el proyecto diseñado lleva `detailing` y `drawing`, así que `run` genera su cartilla, sus planos y su
  memoria. La descripción del proyecto diseñado y los resúmenes (`cost_basis`, también en la CLI) dicen la base del
  costo: `cartilla` o `estimado (barras rectas, sin ganchos ni traslapos)`.
- **Experimento** (copias de `pruebas/`, misma búsqueda, en los dos perfiles):

  | Ejemplo | Acero | NSR-10: solución | NSR-10: acero / costo | ACI 318-25: acero / costo |
  | --- | --- | --- | --- | --- |
  | `diseno_combinada` | estimado | 6600 × 1600 × 600, f'c 28 | 890.1 kg / 9 161 742 | 902.6 kg / 9 239 514 |
  | `diseno_combinada` | cartilla 12 m | la misma | 949.2 kg / 9 528 147 | 968.0 kg / 9 644 806 |
  | `diseno_combinada` | cartilla 6 m | la misma | 1057.9 kg / 10 202 471 | 1076.8 kg / 10 319 130 |
  | `diseno_t_invertida` | estimado | 6700 × 1900, viga 800 × 800, f'c 21 | 707.0 kg / 7 763 155 | 709.9 kg / 7 589 329 |
  | `diseno_t_invertida` | cartilla 12 m | la misma | 758.3 kg / 8 081 185 | 766.4 kg / 7 939 757 |
  | `diseno_t_invertida` | cartilla 6 m | 6500 × 1900, viga 800 × 1000 | 829.0 kg / 8 959 480 | 828.2 kg / 8 768 285 |

  - La zarpa de la T es de 300 mm en NSR-10 y de 250 mm en ACI 318-25.
  - Con 6 m, la ganadora del estimado preciada con su cartilla costaría 9 284 181 (NSR-10) y 9 142 753 (ACI): la
    nueva ganadora es un 3.5 % y un 4.1 % más barata.
  - El diseño tarda casi lo mismo: la combinada, 29 a 34 s; la T, de 33–39 s con el estimado a 37–44 s con la
    cartilla.
- **Ejemplos (cambio registrado):** las copias de `pruebas/` de `diseno_combinada` (12 m) y `diseno_t_invertida` (6 m)
  llevan `detailing`. Sus costos suben y la T cambia de solución. Los demás diseños (`diseno_tipologias` y los de
  ETABS) no cambian ningún valor: solo la descripción del proyecto diseñado (la base del costo), `cost_basis` en el
  resumen y `"detailing": null` en el `diseno.json` intermedio de las plantillas.
- **Control:** pruebas en `test_combined_design.py`:
  - con `detailing`, el costo es concreto × precio + acero de la cartilla × precio, y la cartilla de la verificación
    del proyecto diseñado pesa lo mismo;
  - sin él, el acero es el estimado;
  - en la T con barras de 6 m, la elegida es la más barata por cartilla entre todas las candidatas que aprobaron.

  Y en `test_footing_design.py`: `column_cost` con la cartilla y, con `estimate`, el estimado de siempre.
- **Riesgo:** la búsqueda del refuerzo dentro de cada geometría y la malla dentro de cada tamaño de zapata siguen
  ordenadas por el peso estimado. La cartilla decide entre geometrías, f'c y tipologías.

### D-128: cálculo del equilibrio con cargas mayoradas y presiones de las combinaciones últimas en la memoria

- **Fecha:** 2026-11-13
- **Pedido del usuario:** la memoria solo mostraba "la resultante mayorada sale de la base" sin el cálculo; y la tabla de
  presiones (3.4 en la combinada) traía solo las combinaciones de servicio.
- **Decisión:** la regla de D-054 no cambia. Se reporta así:
  - **Verificación:** "Zapata: equilibrio con cargas mayoradas" se emite en cada caso mayorado, cumpla o no. Antes solo
    se emitía la que fallaba.
    - Demanda: máx(|ex|/lx, |ey|/ly), con e = M/N de la resultante en el centroide de la base. Capacidad: 1/2, la
      resultante en el borde.
    - Valores: N, Mx y My en la base, ex, ey, |ex|/lx y |ey|/ly; con equilibrio, también la presión de Bellos y Bakas en
      las esquinas y la región en la nota.
    - Si N no es de compresión, FAIL sin demanda.
    - En la combinada girada, |ex|/lx y |ey|/ly se intercambian como las demás magnitudes por eje (D-101).
  - **Memoria:** la tabla de presiones se divide en dos, las combinaciones de servicio (ASD) y las mayoradas (LRFD).
    La segunda sale de esas verificaciones. Una combinación sin equilibrio aparece sin presiones y con "sale de la base"
    o "sin compresión". En la zapata aislada el título pasa a "Presión del suelo en las esquinas".
- **Una fuente:** las funciones que usan los casos mayorados (`factored_cases`, `combined_factored_cases`) siguen
  devolviendo solo las fallas; las verificaciones completas salen de `equilibrium_checks`, con el mismo cálculo
  (`_equilibrium`).
- **Huellas (D-128):** cambian los 18 ejemplos de zapatas solo por las verificaciones agregadas y el texto de la memoria. Sin
  ellas, cada `resultado.json` es igual al de HEAD: ninguna solución ni costo del diseño cambia.

### D-129: clase del empalme con el As requerido de cada grupo de barras (v3 Fase 4A)

- **Fecha:** 2026-11-13
- **Decisiones del usuario:**
  - El As requerido se evalúa con la envolvente del grupo: el mayor momento que lo tracciona en todos los casos.
    El empalme puede caer en cualquier parte, así que es el lado conservador.
  - Solo por análisis, sin el acero mínimo. NSR-10 C.12.15.2(a) dice "el doble que el requerido por análisis";
    ACI Tabla 25.5.2.1 y R25.5.2 dicen lo mismo.
- **Regla (sin cambio):** clase A si As provisto / As requerido ≥ 2 y se empalma la mitad o menos (el escalonamiento
  de `detailing/`); si no, clase B.
- **Momento de cada grupo:** el de su verificación, sin fórmulas nuevas.

  | Zapata | Grupo de barras | Momento | Sección |
  | --- | --- | --- | --- |
  | Aislada | Malla inferior / superior, en x o y | Mayor momento positivo / negativo en las caras de la columna | Ancho total |
  | Combinada | Barras x inferiores / superiores | `extreme_moments` (Wood-Armer) | Ancho B |
  | Combinada | Band / band superior (o barras y que pasan por una franja sin band de esa cara) | `strip_envelope` (Wood-Armer) | Ancho de la franja |
  | Combinada | Malla y y superiores y fuera de las franjas | `outside_twist_envelope`, \|mxy\| por metro | 1 m |
  | T | Capas de la viga, mitad inferior / superior | `extreme_moments` de la viga | Rectangular del alma (conservador con M negativo) |
  | T | Aletas, malla y inferior / superior | `flange_envelope` | 1 m |

  En las barras y de la combinada gobierna la menor razón entre fuera de las franjas y las franjas por las que pasan.
  Sin demanda por análisis (la malla x de la zarpa fuera del ala, la piel) o sin casos mayorados en equilibrio, el
  empalme queda en clase B, con la nota "sin As requerido por analisis en la zona del empalme".
- **Antes:** solo las barras x de la combinada usaban el As requerido, y con el mínimo (`steel_excess`). El desarrollo
  sigue con `steel_excess` (otra cláusula).
- **Código:**
  - `splice_ratio` en `domain/footing/detailing.py`.
  - Las envolventes `strip_envelope` y `outside_twist_envelope` salen de la verificación (`_y_development` usa la
    primera); `flange_envelope` va en `inverted_t.py`.
  - `footing_runs` recibe `soil`.
  - La nota de la cartilla dice la clase y la razón.
- **Ejemplos** (huellas regeneradas, los dos perfiles):
  - **`zapata_combinada`:** las barras x inferiores pasan a clase A (5.53) y su traslapo baja de 833 a 641 mm. Los
    segundos tramos pasan de 1700 a 1500 mm y de 4700 a 4500 mm (46.5 → 41.1 kg y 114.4 → 109.5 kg).
  - **`diseno_t_invertida` (6 m):** la misma solución. El acero baja de 829.0 a 823.1 kg en NSR-10 (costo de
    8 959 480 a 8 922 531) y de 828.2 a 822.2 kg en ACI (de 8 768 285 a 8 731 337).
  - **Cambian solo notas:** `zapata_centrica`, `zapata_t_invertida_etabs` y `diseno_combinada`.
  - **Sin cambios:** `diseno_tipologias` y los diseños desde ETABS, que no tienen `detailing`.
  - Los tiempos de corrida no cambian.
- **Control:**
  - Oráculo `derive_detailing.py`: el As por análisis con el bloque de Whitney, la razón y la clase de tres casos.
  - Pruebas: la razón de la malla de la aislada y la del band salen del mayor Mu de su verificación; la malla x de la
    zarpa de la T queda en clase B.

### D-130: planta de localización de las zapatas (v3 Fase 4B)

- **Fecha:** 2026-11-13
- **Decisiones del usuario:**
  - Las coordenadas salen de la tabla de ETABS "Point Object Connectivity", exportada a Excel y declarada en
    `etabs_files.locations`.
  - Una planta por nivel de cimentación, con el contorno y el rótulo del tipo de cada zapata, más el cuadro de
    tipologías.
  - Solo en SVG y DXF, no en la memoria, que es por elemento.
  - El ejemplo de la huella es `zapata_centrica_etabs`. En `zapata_combinada_etabs` los pares de columnas son
    ilustrativos (15/1659 a unos 50 m en ETABS, 1273/1601 a unos 37 m, en niveles distintos) y la planta sale con el
    aviso.
- **Entrada:**
  - Se leen `UniqueName`, `Story`, `X` e `Y` (m, a mm al importar). Un nudo usado que falte, o X o Y en otra unidad,
    es error.
  - `location` (`x`, `y`, `story`, `joint`) es opcional en la zapata aislada, en las columnas de la combinada (en ejes
    globales, sin rotar con la viga) y en las columnas del diseño por tipologías. `typology` es opcional en la zapata
    aislada.
  - El importador llena `location` y, en la aislada, `typology` con el grupo de la plantilla. El proyecto diseñado
    pasa la ubicación de cada columna y su tipología a la zapata. El cálculo no usa ninguno de los dos.
  - `import-etabs-footings --locations` hace lo mismo que `etabs_files.locations` en `run`. El diseño de una zapata
    combinada no lo usa.
- **Dibujo** (`domain/footing/drawing.location_views`, con `drawing/views.table_view`):
  - El elemento `localizacion` tiene una vista por nivel y el cuadro de tipologías.
  - La aislada se dibuja centrada en su nudo menos el desplazamiento de la columna.
  - La combinada se ubica por sus dos columnas (centro = promedio). Con la viga en la Y global, sus dimensiones,
    columnas y barras vuelven a ejes globales (D-094, D-101). Si las dos columnas ubican la base a más de 10 mm entre
    sí, el plano lo avisa.
  - Usa la escala del proyecto (`drawing.scale`).
- **Ejemplo (cambio registrado):**
  - La copia congelada `examples/etabs/zapatas/pruebas/Joint Location.xlsx` y las copias de `pruebas/` de
    `zapata_centrica_etabs` (los dos perfiles) con `locations`, `detailing` (12 m) y `drawing` (1:50).
  - Esa plantilla entra en la huella: 57 zapatas Z1 (15), Z2 (18) y Z3 (24) en el nivel CIM_SOT1_N-3.53, unos 28 s por
    perfil. Las demás huellas no cambian.
- **Control:** `tests/test_drawing.py`.
  - Importación: nudo, nivel, posición en mm y tipo de cada zapata contra la tabla; nudo faltante y unidades como error.
  - Planta: contorno de cada zapata en su nudo, una vista por nivel y cantidades del cuadro.
  - Combinada: ubicación por sus columnas y el aviso cuando no cuadran.
  - `run`: los SVG de la planta y la memoria sin ella.

### D-131: d reportado en la flexión como centroide de las fuerzas del acero en tracción

- **Fecha:** 2026-11-13
- **Problema:** la memoria de la flexión reportaba d como el centroide de **áreas** de las barras con deformación
  positiva. Con barras superiores apenas traccionadas, bajo un eje neutro muy alto, d bajaba aunque esas barras casi no
  trabajen. En la franja de C_Ext de `zapata_combinada_etabs_m` daba d = 545 mm, contra 699.5 mm del band. Mn no estaba
  mal: se calcula barra por barra, con su deformación, su esfuerzo y su brazo.
- **Decisión de ingeniería del usuario:** d es el centroide de las **fuerzas** del acero en tracción,
  d = Σ(Ai·fsi·di)/Σ(Ai·fsi), con fsi el esfuerzo de cada barra en el estado nominal y di desde la fibra extrema
  comprimida. As sigue siendo el área total de esas barras.
- **Alcance (pedido del usuario: "aplica para todo", una sola fuente):** toda d que se define como centroide del acero
  en tracción de un estado sale de `mechanics.section.force_centroid`. Hoy aplica en vigas y en zapatas (viga larga,
  franjas y viga de la T); los elementos futuros usan la misma función:
  - el d que reporta la resistencia a flexión (`domain/beam/flexure._strength_data`);
  - As,min del eje fuerte y del eje débil, con el acero que cuenta según D-025/D-081 y d no menor que 0.8h o 0.8 veces
    el ancho (D-043, D-046);
  - el cortante (y con él la torsión) y el cortante V3, con d no menor que 0.8h o 0.8bw (D-043, D-047).

  No cambia Mn, que se calcula barra por barra. La clase del empalme de la viga de la T (D-129) usa el centroide
  geométrico de las capas, porque allí no hay un estado de esfuerzos: no aplica.
- **Huellas** (comparadas contra HEAD; ningún estado y ninguna solución de diseño cambian):

  | Ejemplo | d antes (mm) | d ahora (mm) | Otros cambios |
  | --- | --- | --- | --- |
  | `viga_t` (una estación) | 361.6 | 377.6 | Vc 389.9 → 408.9 kN, φVn 420.2 → 440.7 kN |
  | `zapata_combinada` | 417.4 / 382.6 | 593.6 / 552.3 | solo el d reportado |
  | `diseno_combinada` | 207.9 | 295.1 | solo el d reportado |
  | `diseno_t_invertida` | 407.8 | 831.4 | cortante de la viga: Vc 498.6 → 518.2 kN, razones menores |

  En las franjas de la combinada, el d del cortante suele quedar en 0.8h, que no cambia. También cambian las
  plantillas de ETABS combinadas, que tienen las mismas secciones.
- **Oráculos** (con la nueva definición, sin importar el paquete; fs = mín(Es·εs, fy)):
  - `derive_combined_beam.force_centroid`, que usan `derive_combined_beam`, `derive_inverted_t` y
    `derive_deep_beam`. `derive_combined_columns` lo toma de `derive_combined_beam`.
  - Cambian el cortante de las franjas del caso `superior-primero-y` (Vu a d de la cara y φVn, unos +0.3 %) y, en el
    último decimal, valores de una sola capa (los dos centroides coinciden).
  - `derive_deep_beam` no cambia.
- **Control:**
  - `test_strip_flexure_d_is_the_centroid_of_the_tension_forces`, en `tests/test_combined_footing.py`: recalcula cada
    capa con εs = 0.003·(di − c)/c y fs = mín(Es·εs, fy) en las franjas del caso `band-superior`.
  - `test_shear_depth_is_not_less_than_0_8h` pasa a Pu = −500 kN, con las dos capas en fluencia, para que el mínimo de
    0.8h siga gobernando. El valor esperado, 400 mm, no cambia.

### D-132: plantas de refuerzo al estilo de los planos de despiece, planta de geometría y una capa por diámetro

- **Fecha:** 2026-11-14
- **Pedido del usuario** (con un croquis de una zapata combinada): mejorar el dibujo que se exporta al DXF.
- **Decisiones del usuario:**
  - En las plantas de refuerzo, una barra representativa por zona con su número en un círculo y una leyenda por número
    ("① 1#8 @ 15 cm"); el número es por grupo de barras y la leyenda nombra además sus marcas de la cartilla.
  - Las plantas de las zapatas alargadas siguen con el lado largo horizontal (los ejes de la viga, D-094).
  - Las cotas de la posición de las columnas (la distancia del borde a la cara de la columna del croquis) no van en las
    plantas de refuerzo, sino en una planta de geometría nueva con la base, las columnas, su posición y el recubrimiento.
  - Una capa por diámetro de barra.
- **Código:**
  - `drawing/views.py`: `numbered` (número por grupo y designación), `legend_text`, `zones` (un grupo se parte donde el
    hueco supera 1.5 separaciones), la barra representativa con los ganchos abatidos, la línea de distribución y los
    tramos empalmados (`detailing/schedule.splice_spans`, que comparte con `_spliced` el cálculo de los cortes),
    `geometry_view` y los cortes rotulados con el número y la leyenda.
  - `drawing/model.py`: capas `REFUERZO_<barra>` con un color fijo por el número de la barra (`bar_layer`,
    `layer_style`), capa `COLUMNAS` (amarillo), y `Circle.filled` (los números van en círculos sin relleno). Salen
    `REFUERZO` y `REFUERZO_CORTE`; las barras cortadas son círculos rellenos (con sombreado en el DXF) en la capa de
    su diámetro. `EJES` pasa a usarse en la planta de geometría.
  - `domain/footing/drawing.py`: la planta de geometría de cada tipo y las columnas en `COLUMNAS`.
- **Ejemplos:** sin cambios de entrada. Cambian `<nombre>_drawing.json` de las copias de pruebas con `drawing` y su
  `memoria.txt` (la planta de geometría entra en el capítulo de despiece); `resultado.json` no cambia.
- **Control:** `tests/test_drawing.py`: una barra por zona y tramo, una capa por diámetro, un número por grupo con su línea
  de leyenda, tres zonas en la malla y de la combinada, los dos tramos traslapados de la barra x de la combinada, las
  cotas de la planta de geometría y las capas y el sombreado del DXF.

### D-133: cartilla DL-NET (.dli) para el pedido de acero figurado

- **Fecha:** 2026-11-14
- **Pedido del usuario:** además de la memoria, el DXF y la cartilla, generar un `.dli` que DL-NET (PazdelRío) abra
  directamente, con el prototipo de lector y escritor validado y dos archivos guardados por DL-NET (`n_12.dli` y
  `PRUEBA_StructureLab.dli`, que el usuario confirmó que abre bien).
- **Decisiones del usuario:**
  - Una sola función para todos los elementos: el exportador traduce la cartilla del despiece (`detailing/schedule`),
    el mismo modelo de las zapatas, las vigas y lo que venga. `Piece` gana el ángulo de cada gancho, para que el
    exportador distinga 90° (`L`) de lo que DL-NET no representa; la cartilla no cambia.
  - La plantilla (un `.dli` real) lleva la licencia de DL-NET del usuario: queda local, fuera de Git
    (`references/dlnet/plantilla.dli` o la variable `STRUCTURELAB_DLNET_TEMPLATE`; las pruebas con los archivos reales,
    en `tests/fixtures/dlnet/`, ignorada, se saltan si no están).
  - Se escribe siempre que el proyecto tenga `detailing` y haya plantilla; sin plantilla, `run` lo avisa.
- **Formato** (ingeniería inversa; detalle en `docs/formatos/dlnet.md`): registros con puntero float64, largo uint16,
  texto latin-1 y cola de 2 bytes; el bloque de elementos entre las librerías y la cola. Hallazgos al integrar: la cola
  del archivo no es fija (la pertenencia de cada grupo lleva `" 1 "` por elemento) y se rehace con el número de
  elementos; DL-NET deja residuo después de `FINALDEARCHIVORANDOM` al guardar encima de un archivo más largo (se
  ignora).
- **Código:** `io/dlnet.py` (en la capa `io`, junto al importador de ETABS: registros, lectura y escritura, mapa de
  barras desde la librería de la plantilla, líneas, `schedule_dli` y `find_template`); `engine` escribe `<caso>.dli`
  (con el nombre de la carpeta de salida) y `Report.notes` lleva el aviso si falta la plantilla.
- **Por confirmar en DL-NET** (constantes con `TODO D-133`; ver la validación del usuario abajo): longitud total desarrollada, patas y estribo con
  dimensiones exteriores, `U` como gancho de 180°, el campo `F0/90` del estribo y la pertenencia de los grupos.
- **Control:** `tests/test_dlnet.py`: round-trip byte a byte de `n_12.dli`, punteros de un archivo generado, líneas
  iguales a las guardadas por DL-NET, formato numérico, mapa de diámetros, grupos, errores ante lo no soportado y la
  salida de `report`.
- **Validación del usuario (2026-11-21):** los `.dli` generados abren en DL-NET sin errores. Con `ESTRIBOS.dli` (guardado por
  DL-NET con la figura del estribo de ganchos de 135°) se confirma:
  - b × h del estribo son sus dimensiones exteriores, con dos decimales (1 cm), como la cartilla del DXF;
  - la figura de 135° escribe `F0/45`. El `F0/90` de `n_12.dli` era otra figura de la librería. `STIRRUP_FIELD` pasa
    a `F0/45`, y la prueba compara con `ESTRIBOS.dli` (en `tests/fixtures/dlnet/`, fuera de Git).

  Queda abierto el número de la pertenencia de los grupos: en `ESTRIBOS.dli`, con un elemento, es 3. Parece la
  cantidad del elemento en el grupo; se sigue escribiendo 1 por elemento.

### D-134: extremos de las barras declarados por grupo (recta, gancho de 90°, 180° o 135°)

- **Fecha:** 2026-11-14
- **Pedido del usuario:** declarar en todos los refuerzos cómo terminan, sin dejar rectas por defecto: `straight`,
  `hook90`, `hook135` o `hook180`.
- **Decisiones del usuario:**
  - Por grupo de barras, obligatorio y sin valor por defecto: `bottom.x`, `bottom.y`, `top.x`, `top.y`, `band` y
    `band_top` de cada columna, la piel, cada capa de la viga de la T, el pie de los pasadores y el gancho de cierre de
    los estribos (`hook90`, `hook135` o `hook180`).
  - El gancho de 135° en una barra (que la norma no define como gancho estándar de desarrollo: ACI Tabla 25.3.1, NSR-10
    C.7.1) se permite y la barra se desarrolla como recta, con una nota.
  - Las vigas lo declararán con su despiece (v1 Fase 5); hoy `BarLayer.end` y `Stirrups.end` son opcionales en el
    modelo compartido y la zapata los exige.
  - El plan proponía, y se aprobó: en el diseño, `ends` por clase de grupo (`bottom`, `top`, `dowels`, `stirrups`,
    `skin`); en el despiece del gancho de 135° de una barra, la extensión del gancho de 135° de estribos del perfil (ACI
    Tabla 25.3.2, NSR-10 C.7.1.3) con el doblado del gancho estándar, y error de entrada en las barras fuera de esa
    tabla.
- **Normas:** ℓdh de ACI 25.4.3 y NSR-10 C.12.5 para 90° y 180°. El factor ψcc (ACI Tabla 25.4.3.2) / C.12.5.3(a) pide
  el recubrimiento sobre la extensión (≥ 50 mm) solo en ganchos de 90°, como dicen sus docstrings: hoy se exigía siempre;
  `hook_cover_factor` recibe el ángulo. NSR-10 C.7.1.3 no define gancho de estribo de 180°: un estribo `hook180` en
  NSR-10 es error de entrada.
- **Código:** `model/reinforcement.py` (`BarEnd`, `StirrupEnd`), `BarSet.end`, `Dowels.end`, `SkinBars.end`,
  `BarLayer.end`, `Stirrups.end`; `domain/development.developed_end` y `END_TEXT` (una sola fuente de cómo se desarrolla
  y cómo se nombra cada extremo); cada verificación de desarrollo toma el extremo de su grupo; el despiece arma los
  ganchos de cada grupo, de los pasadores y de los estribos; `domain/validation` rechaza los ganchos que el perfil no
  define; la memoria muestra el extremo de cada grupo; la cartilla DL-NET avisa en lugar de detener la salida ante un
  gancho sin sintaxis.
- **Migración (cambio registrado):** `hook` → `hook90` y cada `end` baja a sus grupos en todos los ejemplos de zapatas
  (los de iterar y las copias de `pruebas/`, los dos perfiles, plantillas de ETABS y diseños); pasadores `hook90` y
  estribos `hook135` (lo que estaba fijo), piel `straight`; las capas de piel o torsión de la T, `straight` (no llevaban
  gancho). Los oráculos se migraron y, regenerados, son idénticos a sus versiones anteriores migradas: ningún valor de
  referencia cambió.
- **Control:** `tests/test_bar_ends.py`: obligatoriedad y vocabulario, ψcc con 90° y 180°, ecuación de desarrollo por
  extremo (135° como recta), ganchos del despiece (135° en malla, 180° en pasadores), errores de entrada (135° en #9,
  estribo de 180° en NSR-10) y el aviso de DL-NET.

### D-135: precios de concreto y acero actualizados en los ejemplos de diseño

- **Fecha:** 2026-11-14
- **Datos del usuario:** concreto de 3000, 4000 y 5000 psi a $711.357, $747.582 y $779.082 por m³ (f'c 21, 28 y 35
  MPa); acero de refuerzo a $4.385 por kg. El de 24.5 MPa (3500 psi), que la tabla no trae, se interpola linealmente
  entre 21 y 28 MPa por decisión del usuario: $729.470 por m³.
- **Ejemplos (cambio registrado):** los ejemplos de diseño para iterar y sus copias de `pruebas/`, en los dos perfiles.
- **Efecto en las huellas:** las 10 de diseño. Las combinadas y las tipologías eligen la misma zapata y bajan de costo;
  la T invertida pasa de f'c 21 con viga de 1000 mm a f'c 28 con viga de 800 mm y planta 6600 × 1800 (ACI: $8.731.337
  → $8.408.621; NSR-10: $8.922.531 → $8.649.192), porque el acero quedó más barato frente al concreto.

### D-136: búsqueda del diseño de la T invertida sin pasos inútiles (cierre de la v3 Fase 3B)

- **Fecha:** 2026-11-14
- **Problema medido:** el diseño amplio de la T desde ETABS (`diseno_t_invertida_etabs.json` de iterar, NSR-10) tardaba
  22 min. Una traza de cada geometría probada mostró que más del 90 % del tiempo se iba en altos de viga y largos sin
  solución: la separación del refuerzo distribuido de la viga alta (s ≤ d/5 y 300 mm) se corregía de 10 en 10 mm por
  ronda, la capa inferior se agotaba antes y la búsqueda respondía "alma insuficiente", ensanchaba el alma de 900 a 4100
  mm y, en cada paso del alma, volvía a empezar el ancho de la base desde el mínimo del suelo (3075 de 3804
  verificaciones).
- **Cambios (plan aprobado):**
  1. La separación del refuerzo distribuido de la viga alta escala en los estribos: su límite depende solo de la
     geometría y la separación revisada es la del estribo, así que se descartan de una vez las opciones con separación
     mayor que s/DCR. La razón de separación va aparte de la de área (una por grupo y tipo de falla). La piel no escala:
     su separación vertical revisada es el mayor hueco real entre capas, que puede exceder la nominal (al compararlo se
     vio que descartaba una opción que cumple). En el área se conserva la razón de la última verificación que falla:
     tomar la mayor de varias estaciones cambiaba la piel elegida, porque su área no es lineal en la separación.
  2. El ancho de la base no reinicia al crecer el alma o la zarpa: el que piden el suelo y el desarrollo de las aletas,
     (B − bw)/2, no baja (monótono).
  3. `combined_design.web_max`, obligatorio con la T (decisión del usuario): el ancho máximo del alma que prueba la
     búsqueda, como `beam_h_max`; los ejemplos declaran 1500 mm. Ensanchar el alma no resuelve la capa inferior agotada
     (el As,min crece con bw y el desarrollo depende del largo), pero no se puede probar que nunca lo haga: el límite es
     un dato del usuario, no una regla de la búsqueda.
  4. Cota entre largos: con una solución, el largo cuyo concreto mínimo (menor espesor, alto de viga y alma, y ancho del
     suelo) ya cuesta más se descarta, y con él los mayores.
- **Resultado:** el ejemplo amplio baja de 1332 s a 105 s con la misma solución (f'c 21, 6900 × 2900 × 500, viga 1000 ×
  1400, costo 18 153 792). Los cambios 1, 2 y 4 solo podan: los diseños de todas las huellas salen idénticos (se
  compararon contra el código anterior).
- **Además (pedido del usuario):** el modelo de dibujo y el DXF llevan el nombre del caso (la carpeta de salida), como el
  `.dli`: con una plantilla de ETABS salían como `proyecto_drawing.json` y `proyecto.dxf`. La prueba de huellas escribe
  cada ejemplo en una carpeta con su nombre: en las 8 huellas con dibujo cambia solo el nombre del archivo del modelo
  de dibujo (`<caso>_drawing.json`); su contenido, la memoria y el resultado no cambian.

### D-137: Excel de combinaciones para las cimentaciones

- **Pedido del usuario:** los factores de carga que hoy van en `load_factors` de las plantillas de zapatas, zapatas
  combinadas y T invertida (y de los cabezales) vienen de un Excel, para tener control explícito de qué combinaciones
  se usan: el Excel de Joint Reactions puede traer combinaciones que no se quieren en la verificación o el diseño.
- **Formato (aprobado):** hoja `Combinaciones` con `Combinacion | Tipo (Servicio/Última) | Factor D | Factor L | Sismo
  (Sí/No) | Usar (Sí/No)`. Solo entran las filas con `Usar = Sí`; cada combinación se lee solo de la tabla de su tipo.
- **Reglas:**
  1. Una combinación listada que no está en la tabla de su tipo es un error (como antes una del bloque).
  2. Las combinaciones de las tablas que no están listadas (o con otro tipo, o con `No`) se ignoran y el importador las
     nombra. Antes, una combinación sin factores era un error.
  3. Errores del libro reunidos: columnas faltantes, nombre vacío o repetido, tipo, sismo o usar inválidos, factores no
     numéricos o negativos, ninguna fila con `Usar = Sí`.
- **Plantillas:** se quita `load_factors` y `etabs_files.combinations` es obligatorio (ruta relativa a la plantilla);
  `import-etabs-footings --combinations` lo pasa o lo reemplaza. Una plantilla de zapatas de ETABS sin `etabs_files`
  sigue siendo un error claro de `run`.
- **Ejemplos:** `examples/etabs/zapatas/Combinaciones.xlsx` y su copia en `pruebas/`, con las 11 combinaciones que traían
  las plantillas (mismos factores y marca de sismo). Se migraron las plantillas de los dos perfiles, las de iterar y las
  de `pruebas/`. Los proyectos importados son los mismos: las huellas no cambian.

### D-138: verificación de cabezales sobre pilotes (v3 Fase 5)

- **Alcance (plan aprobado):** cabezal de una columna sobre pilotes declarados por coordenadas, en los dos perfiles;
  primero la verificación. El modelo hereda de la zapata aislada y reutiliza sus mallas, flexión, desarrollo,
  pasadores, aplastamiento, despiece y dibujo; lo propio va en `domain/pile_cap/` y `codes/<perfil>/pile_cap.py`.
- **Cargas (decisión del usuario):** de la columna o de cada pilote, declaradas o desde ETABS: cuatro ejemplos por perfil.
  Con cargas de los pilotes se declara por cabezal si sus reacciones incluyen el peso (si no, se suma repartido). Desde
  ETABS, los pilotes salen de "Element Forces - Columns" en la estación declarada (`etabs_station`); entran P, V y M
  (decisión del usuario), opuestos a la fuerza interna, con el eje local 2 a un ángulo declarado de X (0 por omisión).
- **Fuente de las cargas (decisión del usuario):** cada cabezal declara `loads_from` (`column` o `piles`), obligatorio, en
  el proyecto y en la plantilla, para que no haya ambigüedad; las cargas y los Unique Name deben ser coherentes con él.
- **Mala ubicación (decisión del usuario):** tolerancia obligatoria en los dos perfiles; con ACI, menor que 75 mm no
  cumple (13.4.1.4). Siempre aumenta los brazos del lado desfavorable. Con cargas de la columna, la excentricidad
  accidental (la tolerancia, en la dirección más desfavorable para cada pilote) aumenta además las reacciones, y con
  ella la capacidad sube 10 % en ACI. Con cargas de los pilotes la tolerancia solo afecta la geometría del cabezal
  (decisión del usuario, 2026-11-14).
- **Guía CRSI:** límites en la cara de la columna (estados límite 4 a 6) con las constantes en √psi pasadas a √MPa con
  0.083 (decisión del usuario); el estado límite 4 usa el perímetro real, bs = 2(cx + cy), c = (cx + cy)/2 (decisión
  del usuario). El As mínimo es la interpretación de la guía (4.5), dada por el usuario: As requerido =
  máx(As, mín(ηbd, 4/3·As), mín(ηbd, ρt·b·D)), que reproduce sus cuatro casos (en la imagen del caso 1 se lee "hbd";
  la guía dice ηbd). η y 4/3 son los de ACI 9.6.1.2 y 9.6.1.3 (NSR-10 C.10.5.1 y C.10.5.3); ρt el de retracción de
  cada perfil. d es el de las mallas, el mismo de zapatas y vigas (decisión del usuario).
- **Cortante:** ACI 13.4.6.5 remite a 22.5 (con λs y ρw) y 22.6; el 13.2.6.2 de las zapatas sobre el suelo no aplica.
  Con pilotes a 4 diámetros o menos, 13.4.6.8 permite en una dirección Vc = 0.17λ√f'c·bw·d (el PDF en SI escribe
  2λ√f'c, la forma en √psi; la ecuación en SI es decisión del usuario, C-017 resuelta) y se toma el mayor con el de
  22.5; en dos direcciones, λs = 1 (13.4.6.8(b)). NSR-10 C.15.5.3 permite el método por
  secciones en todos los cabezales (C.11.11 con C.15.5.4). Un perímetro de pilote que pierde más de dos lados (cabezal
  angosto) no se revisa: ahí gobierna el cortante a todo el ancho.
- **No incluido:** puntal-tensor, cabezales de varias columnas, requisitos sísmicos de los pilotes y el diseño.
- **Grupos de más de dos pilotes (decisiones del usuario, 2026-11-14):** la guía no da fórmula; se generaliza P2 sin
  cambiarlo: b0 = perímetro de la envolvente convexa de los centros + π(dp + d) (con dos pilotes, 2L + π(dp + d)), la suma
  de las reacciones mayoradas y el vc de la norma con αs = 40 y β del rectángulo que encierra el grupo; los bordes no
  recortan el perímetro. Se revisan los grupos de 3 o más pilotes conexos (L < π(dp + d)/2) cuyo perímetro es más corto
  que el de los aislados y no alcanza el perímetro crítico de la columna; se reporta el que gobierna en cada caso. La
  geometría se calcula una vez por cabezal; hasta 16 pilotes (con más, BLOQUEADO). Oráculo: caso D (dos filas de tres).
- **P2 y P4 de la guía CRSI (decisiones del usuario, 2026-11-14):** P2, el punzonamiento de dos pilotes vecinos cuando
  la falla conjunta es más corta, L < π(dp + d)/2, con b0 = π(dp + d) + 2L, la suma de sus reacciones mayoradas y el vc
  de la norma (ACI 22.6.5.2, NSR-10 C.11.11.2.1) con β = (L + dp)/dp y αs = 40; P4, el cortante en una dirección en la
  esquina, con la reacción mayorada del pilote de esquina, b = 2s, s = (Ex + Ey)/√2 + dp/2 + d (proyección sobre la
  diagonal; d ≤ 330 mm solo en b) y vc = 0.166λ√f'c (2√f'c). Pilotes cuadrados como redondos de igual área.
- **Suelo y revisiones geotécnicas (decisión del usuario):** el JSON sigue el formato de las zapatas: un bloque `soil`
  con los pesos unitarios y los datos geotécnicos de los pilotes (capacidades a compresión, tracción y lateral, aumento
  con sismo, eficiencia de grupo y excentricidad máxima); cada cabezal lleva geometría, pilote (sección y
  empotramiento), pilotes y armado. Las revisiones se presentan como en las zapatas: presión admisible del pilote a
  compresión y a tracción, deslizamiento (carga lateral), capacidad del grupo y, en las combinaciones de servicio sin
  sismo (D+L), la excentricidad de la resultante respecto al centroide del grupo (|e| = √(ex² + ey²)).
- **Ubicación (decisión del usuario):** los Excel "Joint Location" (en `columna/` y en `pilotes/`, que reemplaza a
  "Column Location") dan la ubicación de las columnas. Cada cabezal declara siempre el Unique Name de su columna (`column_unique_name`,
  obligatorio): con cargas de la columna, de él salen sus reacciones; y, con la tabla de
  coordenadas, recibe su ubicación para la planta de localización y el DXF (su uso completo queda para después). Los
  pilotes del cabezal se declaran con sus coordenadas y su Unique Name.
- **Ejemplos:** `cabezal_columna`, `cabezal_pilotes` y sus `_etabs` en los dos perfiles, con `pruebas/`; los Excel en
  `examples/etabs/cabezales/columna/` y `pilotes/`, cada uno con su Excel de combinaciones. Los factores de las 16
  combinaciones de pilotes son supuestos por el nombre (aprobados para revisar). El oráculo es
  `tests/oracles/derive_pile_cap.py`. Las huellas existentes no cambian.
- **Revisión del código (pedida por el usuario, 2026-11-14):**
  1. La mala ubicación se aplica del lado de cada revisión: +ΔR para la compresión y −ΔR para la tracción y el momento
     negativo. Con cargas de la columna, cada caso mayorado da dos juegos de momentos de cara, «(+ΔR)» y «(−ΔR)»;
     antes el momento negativo con pilotes en tracción quedaba subestimado.
  2. Un mismo criterio para la tolerancia: un pilote cuenta si, mal ubicado, queda más allá de la sección o la cara (su
     distancia más la tolerancia), en la flexión y en los límites CRSI. La w de la guía se mide desde los pilotes que ya
     están afuera, así la tolerancia solo la aumenta.
  3. Se mantiene la franja central γs en los cabezales rectangulares (decisión del usuario).
  4. Nombres neutros: "Altura minima" y "Aplastamiento" (antes "… de la zapata" / "… en la zapata") en todos los
     elementos; en las zapatas solo cambian esos nombres y el ancho de las tablas de la memoria.
  5. `domain/pile_cap/` sigue la organización de `domain/footing/`: `loads.py` (reacciones, solicitaciones y el
     análisis), `service.py` (geotécnicas), `flexure.py`, `shear.py`, `checks.py` (geometría y orquestación) y
     `drawing.py`. El análisis de cada cabezal se calcula una vez y el motor lo reutiliza en el resultado y el despiece.
  6. El oráculo agrega un caso simétrico con reacciones parcialmente interpoladas, el punzonamiento de la columna y el
     de esquina (P3).
- **Riesgo:** la convención de signos de M2 y M3 de ETABS (momento sobre la cara positiva, regla de la mano derecha) se
  validará con el modelo del usuario. Validada en D-144.

### D-139: bloques concrete, reinforcement_steel y soil en los JSON de entrada

- **Pedido del usuario:** reorganizar `materials` y `soil` en tres bloques y reasignar cada dato donde pertenece, en
  todos los JSON (proyectos, diseños y plantillas de ETABS de vigas, zapatas y cabezales). Los precios quedan en el
  diseño.
- **Asignación (aprobada):** `concrete` = `fc` (no en los diseños), `type` (antes `materials.concrete`),
  `max_aggregate` y `unit_weight_kNm3` (antes `soil.unit_weight_concrete_kNm3`; solo con `soil`); `reinforcement_steel`
  = `fy`, `fyt`, `coating`; `soil` = peso del relleno y datos geotécnicos.
- **Implementación:** `model/layout.py` es la única traducción: `internal()` pasa la entrada a la estructura interna
  (materials y el peso del concreto en soil) en los modelos de entrada, y `public()` hace lo inverso al escribir un
  proyecto importado o diseñado. El cálculo no cambia. `materials` y `soil.unit_weight_concrete_kNm3` ya no se aceptan
  (error claro). Se convirtieron todos los ejemplos (de iterar y de `pruebas/`, cambio registrado) y las pruebas.
- **Huellas:** `resultado.json` y la memoria no cambian; solo el `proyecto.json` de los 6 diseños, que sale en el
  formato nuevo.

### D-140: momento negativo de las mallas superiores (concreto simple primero) y retracción repartida en cabezales

- **Zapata aislada (decisión del usuario):** el momento negativo lo resiste primero el concreto simple, si el nivel
  sísmico lo permite (D-072). Con malla superior declarada, si φMn del concreto simple alcanza, la malla superior de esa
  dirección no se exige (ni resistencia, ni acero mínimo, ni franja, ni desarrollo) y la memoria muestra la revisión de
  concreto simple; si no alcanza, se revisa la malla como antes. Antes, con malla superior, se exigían resistencia y
  acero mínimo completo ante cualquier momento negativo. Oráculo: dos casos nuevos en `derive_footing_flexure.py`
  (el concreto simple alcanza y no alcanza con malla superior y nivel bajo). Los ejemplos de zapatas no cambian.
- **Cabezales:** la norma no admite concreto simple (ACI 14.1.4, literal; NSR-10 C.22.2.1, por alcance: el cabezal se
  apoya en pilotes, no de forma continua), así que el momento negativo lo toma la malla superior. Su acero mínimo es
  solo el de flexión, máx(As, mín(ηbd, 4/3·As)); la retracción ρt·b·h se revisa con las dos mallas sumadas en cada
  dirección (ACI R24.4.3.2, NSR-10 CR7.12.2; opción a, decisión del usuario).
- **Zapata combinada y T invertida (decisión del usuario):** el mismo criterio con `plain_resists` (una sola función): la
  viga de la combinada rectangular (ancho ly), cada franja transversal (su ancho), la torsión de placa fuera de las
  franjas (por metro) y las aletas de la T (por metro); si el concreto simple alcanza, se muestra su revisión y no se
  exigen las barras superiores ni su desarrollo. La viga de la T invertida queda fuera: su sección es la del alma y sus
  barras superiores son de la viga. Oráculos actualizados con la misma regla (`derive_combined_beam.py`,
  `derive_combined_columns.py`, `derive_inverted_t.py`); los ejemplos no cambian (usan DES o special).
- **Niveles sísmicos:** el concreto simple solo entra donde la norma lo permite (D-072): ACI none, ordinary e
  intermediate (14.1.3; special se toma como categorías D a F) y NSR-10 DMI y DMO (C.22.10.1); nunca en cabezales.

### D-141: cabezales de tres pilotes con esquinas recortadas (verificación) y diseño de cabezales

- **Pedido del usuario:** verificar cabezales con esquinas recortadas (los de tres pilotes de la guía CRSI), con un
  ejemplo propio, y diseñar cabezales incluyéndolos.
- **Entrada:** `clipped_corners` en el cabezal (proyecto y plantilla), cada recorte con su esquina y lo que quita de cada
  borde; el contorno es el rectángulo menos los triángulos (`PileCap.outline`) y su área reemplaza la del rectángulo.
- **Cálculo con el contorno (`domain/pile_cap/outline.py`, una sola fuente):** el peso uniforme en el centroide del
  contorno (corrige los momentos del reparto rígido con las cargas de la columna), el peso más allá de cada sección por
  recorte del polígono, el ancho real y las barras que cruzan cada sección (flexión en las caras, cortante a d y en la
  cara), el perímetro de punzonamiento recortado con el contorno (`mechanics/perimeter.polygon_perimeter`; en un
  rectángulo coincide con el recortado por los bordes), la distancia a los bordes y P4 en cada recorte con la sección
  paralela al recorte; P3 solo en esquinas sin recortar. Despiece con barras de largo variable (una marca por largo) y
  dibujo con el contorno. Los cabezales rectangulares siguen por el camino anterior: sus resultados no cambian.
- **Aproximaciones:** el recubrimiento en un recorte se mide a lo largo de la barra; el As mínimo, la separación y la
  franja central usan las mallas completas.
- **Oráculo:** caso E (tres pilotes con dos recortes y la columna desplazada), con contorno, centroide, reparto rígido
  con la matriz completa respecto al centroide del grupo, cuerdas, barras que cruzan, perímetro recortado (otro método)
  y P4 de los recortes. Ejemplo `cabezal_tres_pilotes` en los dos perfiles.
- **Corrección:** `cartilla.csv` no incluía los cabezales (desde D-138); ahora sí. Una sección a d sin barras que la
  crucen se revisa con ρw = 0 (antes se omitía).
- **Diseño de cabezales (decisiones del usuario):** con cargas de la columna diseña pilotes y cabezal; con cargas de los
  pilotes, solo el cabezal (arreglo declarado, coordenadas desde el eje de la columna). Costo: concreto, acero y pilotes
  (`prices.pile_each`). L (separación entre centros) y E (centro del pilote al borde) declarados. Familias generadas en
  lugar de los 26 patrones de la guía CRSI: mallas nx × ny, triángulo de tres con las esquinas superiores recortadas
  paralelas a sus lados a E, malla con pilote central (a L·√2) y filas desplazadas (a L·√3/2), cada una girada 90°;
  distancias irracionales redondeadas hacia arriba al milímetro (ningún par queda a menos de L). Sin cabezales de varias
  columnas ni recortes fuera del triángulo.
- **Diseño, implementación (`design/pile_cap/`):** `patterns.py` genera los arreglos y `search.py` busca sin fórmulas
  propias: número de pilotes desde la cota de capacidad del grupo, arreglos de menor área, espesores ascendentes con poda
  por cota inferior (pilotes, concreto y retracción mínima), malla inferior más liviana que cumple lo que no depende de la
  superior y luego la superior (momento negativo y retracción de las dos mallas, D-140). La franja central de la
  dirección corta (decisión de D-138) se diseña con `design/bars.band_options` (neutra, reutilizable por las zapatas).
  Los pasadores salen de `design/footing/typology.dowel_choices` (compartida con el diseño por tipologías). Un proyecto
  declara un solo f'c: se diseñan todos los cabezales con cada f'c y gana el de menor costo total, como en el diseño por
  tipologías. Cada candidato lo aprueba `pile_cap_checks`. Salida: `proyecto.json` (verificación) y `resumen.json`.
  Comando `design-pile-caps` y detección en `run` por `pile_cap_design`.
- **Diseño, oráculo y ejemplos:** `derive_pile_cap_design.py` (arreglos de 2 a 13 pilotes con los recortes del triángulo
  por triángulos semejantes, cota del número de pilotes y aritmética del costo); `diseno_cabezal_columna` (dos cabezales)
  y `diseno_cabezal_pilotes` en los dos perfiles, con su copia en `pruebas/` y su huella.
- **Diseño desde ETABS (entrega 2):** `EtabsPileCapDesignTemplate` (`pile_cap_design` y `caps` con `column_unique_name`;
  con cargas de los pilotes, sus Unique Name y `etabs_station`); `io/etabs/pile_caps.py` lee las cargas con la misma
  función que la plantilla de verificación y arma el proyecto de diseño, con la ubicación de la columna (D-130). `run`
  la detecta (`etabs_pile_cap_design`): importa, diseña y verifica. Ejemplos `diseno_cabezal_columna_etabs` y
  `diseno_cabezal_pilotes_etabs` en los dos perfiles, con huella. Corrección: la malla inferior se propone con su As
  mínimo aunque la dirección no tenga momento positivo (antes, As = 0 y ningún candidato cumplía); los ejemplos
  anteriores no cambian.

### D-142: franja central que cubre todo el ancho útil

- **Problema:** en una base casi cuadrada (el triángulo de tres pilotes del diseño, 2200 × 2040 mm) la franja central
  de ancho igual al lado corto deja, a cada lado, menos espacio que el recubrimiento más media barra: no cabe ninguna
  barra fuera de ella, y la revisión "Fuera de la franja central" exigía (1 − γs)·As que ningún armado puede dar.
- **Referencia:** ACI 13.3.3.3(b) y NSR-10 C.15.4.4.2 piden γs·As uniforme en la franja y el resto uniforme fuera de
  ella; no tratan el caso sin espacio fuera de la franja.
- **Decisión del usuario (opción a):** si la franja cubre todo el rango útil de las barras (ancho/2 − recubrimiento −
  db/2 a cada lado del centro), todo As va en ella con reparto uniforme: "Franja central" se revisa contra As y "Fuera de
  la franja central" no se emite. Es el límite del caso cuadrado. Aplica a zapatas y cabezales.
- **Implementación:** `domain/footing/flexure._band_checks`; en el diseño, `design/bars.band_options` propone barras
  uniformes en ese caso.
- **Oráculo:** caso `franja-sin-espacio` (2500 × 2400 mm) en `derive_footing_flexure.py`.
- **Diferencias:** ningún ejemplo de verificación cambia. En `diseno_cabezal_columna` el diseño ahora elige el
  triángulo de tres pilotes con esquinas recortadas: con ACI 318-25 en CP1 (h = 1300 mm) y CP2 (h = 1100 mm); con
  NSR-10 en CP2 (h = 1100 mm), y CP1 sigue en malla 2 × 2 (antes, mallas 2 × 2 de cuatro pilotes en todos); f'c = 28 MPa. El motivo de un arreglo sin solución distingue "falta espesor y con más espesor el peso ya no cumple lo
  geotécnico".

### D-143: cabezales de varias columnas (verificación)

- **Decisiones del usuario:**
  - alcance: primero la verificación (despiece, dibujo y ETABS); el diseño de varias columnas, después;
  - formato: todo cabezal lleva la lista `columns` (una o varias), cada una con `id`, sección, ubicación, pasadores y
    cargas; se eliminan `column` y `loads` del cabezal;
  - flexión por secciones de cuerpo libre;
  - con cargas de los pilotes, la carga de cada columna se declara (o se lee de ETABS con `column_station`) para el
    aplastamiento y lo que la necesita; si falta, INCOMPLETE (no se reparte);
  - franja de cada columna en vez de la franja central γs, definida como las franjas transversales de la zapata
    combinada y revisada como viga en voladizo, cargada con la reacción de los pilotes que caen en ella (fracción de
    13.4.6.7 según la distancia al borde de la franja) menos el peso;
  - estados límite CRSI 4 a 6 por columna; `column_station` en el cabezal de la plantilla.
- **Criterio de cuerpo libre (una sola regla):** en cada sección, el lado con menos columnas; si empatan, los dos y
  gobierna el mayor. Con una columna coincide con lo anterior (el lado sin la columna).
- **Implementación:**
  - `model/footing.FootingBody` reúne lo común a la zapata aislada y al cabezal; `Footing` agrega su columna y sus cargas
    y `PileCap` sus `columns` (`CapColumn`);
  - las revisiones compartidas (mallas, flexión, conexión, despiece, dibujo, validación) reciben el cuerpo y la lista de
    columnas (`all_columns`); `FaceMoments` lleva sus secciones (plano, rótulo, nota);
  - `domain/pile_cap/loads.py`: resultante de todas las columnas, columnas más allá de cada plano y secciones cada 50 mm;
  - `domain/pile_cap/shear.py`: cortante y CRSI por columna, punzonamiento por columna y perímetro común;
  - `domain/pile_cap/strips.py`: la franja de cada columna. De la viga se toman la resistencia y εt; el As mínimo es el
    del cabezal (D-140) en el ancho de la franja; la separación por fisuración (24.3.2) no aplica (con el recubrimiento
    inferior sobre los pilotes no puede cumplirse; la separación es la de las mallas, 3h y 450 mm); el cortante usa el
    Vc del cabezal (13.4.6.5 y 13.4.6.8), no el de cimentaciones superficiales (13.2.6.2 no aplica a cabezales);
  - plantilla de ETABS con `columns[].column_unique_name` y `column_station`; el diseño (D-141) sigue siendo de una
    columna y escribe el formato nuevo.
- **Oráculo y ejemplos:** `derive_pile_cap_columns.py` (caso F: dos columnas sobre seis pilotes, con reacciones,
  momentos en las caras y entre columnas, cortante a d, franjas y punzonamiento); `cabezal_dos_columnas` en los dos
  perfiles, con su copia en `pruebas/` y su huella.
- **Diferencias:** los ejemplos de una columna dan las mismas verificaciones, reacciones y cartilla (comparadas contra
  el código anterior); cambian el formato de entrada y de `resultado.json` y dos líneas de la memoria (convenciones y
  limitaciones), y por eso sus huellas.

### D-144: convención de ejes y signos de "Element Forces - Columns" de ETABS (validada por el usuario)

- **Convención del modelo (dato del usuario):** en pilotes y columnas el eje local 2 es paralelo a X global y con su
  sentido, el 3 paralelo a Y y con su sentido, y el 1 = 2 × 3 (regla de la mano derecha), hacia arriba. V2 y V3 son los
  cortantes en la dirección y el sentido de los ejes 2 y 3; M2 y M3, los momentos alrededor de ellos.
- **Validación:** en un pilote vertical empotrado abajo con FX = +10 kN en el nudo de arriba, ETABS da V2 = +10 en la
  cabeza (y la reacción de la base, negativa). Las fuerzas internas se reportan sobre la cara positiva del corte (la del
  tramo de abajo): la conversión de D-138 (pilotes, la acción opuesta) y de D-143 (columnas con `column_station`, la
  misma) es correcta; el código no cambia.
- **Decisión del usuario:** se conserva `angle` en pilotes y columnas de la plantilla, para elementos con los ejes locales
  rotados.

### D-145: franjas de columna por secciones y consistencia del bloque de cabezales

- **Pedido del usuario:** resolver la franja con otra columna más allá de la cara (antes BLOQUEADO) y auditar la
  consistencia de todo el bloque de cabezales, con la filosofía DRY del repositorio.
- **Franjas (decisión del usuario):** se analizan por secciones de cuerpo libre dentro de su ancho, con el criterio de
  D-143 (lado con menos columnas de la franja, los dos si empatan): caras de las columnas que tocan la franja y secciones
  cada 50 mm fuera de ellas. Con las columnas alineadas, la franja va en la dirección perpendicular; si no, en las dos. Se
  revisan la sección de mayor momento positivo y la de mayor negativo (resistencia y εt de vigas, As mínimo del cabezal)
  y el cortante a d de las caras. Con columnas alineadas reproduce los voladizos de D-143.
- **Decisiones del usuario sobre la auditoría:**
  1. La fracción con que un pilote carga la franja suma la tolerancia de mala ubicación, como en las secciones y el
     punzonamiento.
  2. Esquinas recortadas con varias columnas: se rechazan hasta implementarlas en las franjas.
  3. Una columna que toca la franja entra completa, aunque su eje quede afuera.
  4. Los estados límite CRSI 5 y 6 usan la regla de cuerpo libre de D-143 (gobierna el mayor; INCOMPLETE solo si ningún
     lado se puede calcular). Con una columna no cambian.
- **Consistencia y DRY (sin cambio de resultados):** la acción de la cabeza de los pilotes y de las columnas en un cuerpo
  libre (`FactoredCap.pile_head`, `column_head`, `column_action`), las caras de una columna (`column_faces_along`) y el
  lado del cuerpo libre (`free_sides`, con `members`) tienen una sola fuente en `domain/pile_cap/loads.py`, usada por las
  secciones, el cortante, el punzonamiento y las franjas; λ y la cercanía de los pilotes, en `shear.cap_strength`; la
  razón que elige la revisión que gobierna, en `shear.check_ratio`; las barras dentro de un rango, en
  `mesh.positions_within` (también para la zapata combinada y su despiece). El cortante de la franja se revisa con +ΔR,
  como el del cabezal. Las revisiones de la franja llevan un solo prefijo ("Franja de la columna: resistencia",
  "…: deformacion neta de traccion", "…: acero minimo", "…: cortante"); las INCOMPLETE de secciones llevan su numeral; el
  INCOMPLETE del punzonamiento nombra solo las columnas sin carga. Textos y documentación en plural donde aplican a varias
  columnas; el formato aclara que el diseño (D-141) es de una columna.
- **Oráculo y ejemplos:** `derive_pile_cap_grid.py` (caso G: cuatro columnas en cuadrícula 2 × 2 sobre nueve pilotes, con
  franjas en las dos direcciones y la columna vecina dentro de la franja); el caso F se ajusta a la tolerancia en la
  franja y a la sección gobernante. Ejemplo `cabezal_cuatro_columnas` en los dos perfiles, con su copia en `pruebas/`.
- **Diferencias:** los cabezales de una columna no cambian en sus verificaciones (sí dos líneas de las convenciones de la
  memoria); `cabezal_dos_columnas` cambia en las franjas (tolerancia, una revisión por signo y sección gobernante, nombres
  y cortante solo con +ΔR).
- **Pendiente de la auditoría:** cobertura de oráculo para los estados límite CRSI 4 a 6 con varias columnas, el valor
  del perímetro común, la importación con `column_station` y el desarrollo con varias columnas.

### D-146: ejemplos por tipología y README enfocado en su propósito

- **Pedido del usuario:** organizar las carpetas de ejemplos, que tenían muchos archivos, y dejar los comandos en el
  `LEEME.md` de cada carpeta de ejemplos, con un README enfocado en su propósito y no como directorio de comandos.
- **Organización (decisión del usuario):** `examples/<perfil>/<elemento>/<tipología>/`, con la verificación, la
  plantilla de ETABS y el diseño de cada tipología juntos y su copia congelada en `pruebas/` dentro de ella. Un elemento
  se divide solo si tiene más de una tipología: `zapatas/{aislada, combinada, t_invertida}` y
  `cabezales/{una_columna, varias_columnas}`; `vigas/` queda plana. Los Excel compartidos de `examples/etabs/<elemento>/`
  no cambian; las rutas `etabs_files` de las plantillas ganan un nivel. `results/` sigue la misma estructura.
- **Documentación:** cada tipología tiene un `LEEME.md` con sus ejemplos y el `run` de cada uno, de la carpeta y de su
  `pruebas/`; el `LEEME.md` de cada elemento queda como índice con los pasos por separado y lo propio del perfil. El
  README dice qué es la herramienta, su estado, cómo instalarla, el comando `run` en general y dónde está cada cosa; los
  supuestos de las zapatas pasan a `docs/formatos/zapatas.md`.
- **Pruebas:** `tests/frozen_examples.py` es la única fuente de las rutas de las copias congeladas (`frozen`,
  `frozen_all`, `profile_of`, `element_of`); `pyproject.toml` agrega `tests` a `pythonpath` de pytest y a `mypy_path`.
  Las claves de la huella cambian a las rutas nuevas con los mismos valores: ningún resultado cambia.

### D-147: longitudes de las barras con la convención de DL-NET

- **Problema:** DL-NET rechazó la línea `12 7/8'' 3.75 U.2 U.2` ("gancho de 0.2 < 0.250"). El `.dli` escribía en `U` el
  ancho del gancho de 180° y una longitud de corte desarrollada por el eje, mientras que DL-NET entiende la longitud total
  como tramo horizontal + L o U por gancho (tramo = Ltotal − 2L o Ltotal − 2U), con U = mitad del perímetro del doblez
  + parte recta.
- **Decisión del usuario:** adoptar la convención de DL-NET en todo el despiece: cartilla, peso, costo y `.dli`.
  - Longitud total = tramo horizontal exterior + L o U por gancho, a 1 cm. El tramo va a 1 cm.
  - L (90°) = 12db + π·(D + 0.5db)/8; U (180°) = parte recta + 0.5π·(D + 0.5db) − 0.5·(D + 0.5db). D es el diámetro
    interior de doblado del perfil; las dos se redondean hacia arriba a 50 mm.
  - El gancho de 135° de una barra y los estribos siguen midiéndose por el eje, con la longitud total a 1 cm.
- **Cumplimiento:** la norma (ACI 318-25 25.3.1, NSR-10 C.7.1 y C.7.2) fija el diámetro de doblado y la extensión
  recta, no una fórmula de la longitud de corte. Con la barra cortada a tramo + L o U y doblada conservando el tramo
  exterior, la extensión resultante supera 12db (90°) y 4db ≥ 65 mm (180°) en las barras #3 a #10. El usuario confirmó
  que en obra se corta a la longitud total y se dobla conservando el tramo (la pata exterior resulta mayor que L; para
  #7, unos 406 mm con L = 350). Medir la pata exterior hasta L dejaría corta la extensión de 90° (de 2 mm en #3 a unos
  50 mm en #10); no es la práctica declarada.
- **Consecuencias:** cambian la cartilla, los pesos y el costo de los diseños, sin cambiar la solución elegida de
  ninguno. El oráculo `derive_detailing.py` usa las fórmulas del usuario y agrega un gancho de 180°.

### D-148: cortante de las franjas solo a d de la cara y revisión gobernante por el mayor excedente

- **Fecha:** 2026-11-18
- **Problema:**
  - Las franjas de la combinada revisaban el cortante también en la cara de la columna, con el Vu de la sección a d
    (D-082) pero con el Mu de la cara. En NSR-10 Vc depende de Vu·d/Mu (C.11.2.2.1), así que la cara daba un Vc menor
    y un excedente para la viga de cimentación mayor que la sección a d, con el mismo Vu (173.0 frente a 144.8 kN en
    un caso del usuario).
  - Todas las secciones con excedente se reportan con DCR = 0.99 (D-114): en el empate, la memoria mostraba como
    gobernante la primera, no la de mayor excedente (92.8 kN frente a 459.0 kN en la tabla).
- **Decisión del usuario:** el cortante de las franjas se revisa solo en la sección crítica a d de la cara y en las
  que están más allá (el mayor momento negativo hacia el borde), cada una con su Vu y su Mu (NSR-10 C.11.1.3.1, ACI
  9.4.3.2). La cara queda solo para la flexión. Sustituye la regla de D-082 para el cortante en la cara.
- **Presentación:** entre revisiones con el mismo estado y la misma razón, gobierna la de mayor excedente para la viga
  (`reporting/document._severity`). Una sección sin excedente con razón real mayor que 0.99 sigue gobernando. El aviso
  del comienzo de la memoria da el mayor excedente que debe suministrar la viga en cada columna, con su caso y su
  sección (pedido del usuario), en lugar de un solo máximo de la zapata.
- **Viga larga:** tenía el mismo patrón; lo resuelve D-149.
- **Consecuencias:** las franjas pierden las revisiones de cortante en la cara y la tabla del excedente sus filas
  "cara". En las copias de pruebas de la combinada (comparadas contra HEAD) ningún estado ni solución de diseño cambia.
  Las revisiones bajan, por ejemplo de 427 a 379 en `zapata_combinada` NSR-10. En `diseno_combinada` desaparece todo
  el excedente para la viga (221.7 kN en NSR-10 y 249.4 kN en ACI): sus cuatro filas eran de la cara. El oráculo
  `derive_combined_columns.py` aplica la misma regla y solo pierde las revisiones de cortante en la cara.
  En el ejemplo del usuario (`zapata_combinada_etabs_j`), el mayor excedente pasa de 459.0 kN (cara) a 409.3 kN (a d de
  la cara, COMB4B Max, C_Int).

### D-149: cortante en una dirección solo a d de la cara, también en la viga larga y en la viga de la T

- **Fecha:** 2026-11-18
- **Decisión del usuario:**
  - El cortante en una dirección se revisa solo en la sección a d de la cara, con el Vu y el Mu de esa misma sección
    (ACI 9.4.3.2 y 13.2.7.2, NSR-10 C.11.1.3.1 y C.15.5.2).
  - La estación de la cara (y la de V = 0, la del mayor momento entre columnas) queda solo para la flexión.
  - Excepción: si la viga larga es de gran altura (`deep_beam`), en la cara se revisan los dos límites de la sección
    con el Vu de la cara:
    - el de vigas, Vu ≤ φ(Vc + 0.66√f'c·bw·d): "Cortante: dimensiones de la seccion" (ACI 22.5.1.2, NSR-10
      C.11.4.7.9);
    - el de viga alta, Vu ≤ φ·0.83√f'c·bw·d: "Viga alta: limite de seccion" (ACI 9.9.2.1, NSR-10 C.11.7.3).
  - Antes de implementar se le consultó si se refería al 0.66 o al 0.83, porque el límite de viga alta es el 0.83;
    eligió los dos.
- **Antes:** en la cara del mayor momento se revisaban el cortante y la torsión con el Vu y la T de la sección a d y el
  Mu de la cara (`CriticalSection.shear_x`, D-082). Sustituye esa regla. Con D-148, la misma regla rige en las franjas.
- **Código:**
  - `combined_beam.CriticalSection` lleva `sheared` (las secciones a d) y `face`, en lugar de `shear_x`.
  - Si una sección de momento cae justo a d de una cara, conserva el cortante.
  - `_face_limits` arma los dos límites de la viga alta en la cara.
  - Aplica a la combinada rectangular y a la viga de la T invertida. Las aisladas, las aletas de la T y los cabezales ya
    revisaban el cortante a d de la cara.
- **Oráculos:** `derive_combined_beam` (`sheared`) y `derive_inverted_t` aplican la misma regla. Solo pierden las
  revisiones de cortante y torsión de las secciones de cara y de V = 0.
- **Huellas** (comparadas contra HEAD junto con D-148): ningún estado ni solución de diseño cambia en las combinadas ni
  en las T. Solo bajan las revisiones, por ejemplo de 427 a 355 en `zapata_combinada` NSR-10 y de 186 a 153 en
  `diseno_t_invertida`.
- **Control:** `test_long_beam_shear_only_at_d_and_deep_beam_limits_at_the_face`, en `tests/test_combined_footing.py`.
  En las caras no hay cortante y en las secciones a d sí. Con `deep_beam`, en la cara salen los dos límites con el Vu
  de la cara.

### D-150: DXF sobre la plantilla de los planos de despiece, rótulos con la longitud de la cartilla y forma por sus extremos

- **Fecha:** 2026-11-19
- **Pedido del usuario:** validación 3 de la hoja de ruta: el plano objetivo del DXF (`references/zapatas.dxf`, local) y
  una herramienta que extraiga a JSON sus capas, estilos de texto y de cota, bloques y entidades por capa, para comparar
  con la salida y usar una plantilla con los estilos del objetivo.
- **Hallazgos** (`tools/dxf_inspect.py`): el objetivo está dibujado en metros aunque declare mm; trae capas por papel
  (`0`, `DIM`, `TEXTO`, `TXT TITULO`, `TXT ESCALA`, `PROYECCIONES`, `ACH ESTRUCTURA`, `Borde_#n`), estilos de cota
  por escala (`DIM-20` a `DIM-125`), cotas `DIMENSION` reales, rótulos `MULTILEADER` con el formato `#5c/.15 L=3.75`,
  barras cortadas como un bloque de tamaño fijo y, por zapata, las plantas inferior y superior, el alzado y el título
  `CIM COMB.5 h=0.85` con la escala. Sin cartilla, planta de geometría ni cortes transversales.
- **Decisiones del usuario:**
  1. El DXF en metros, con `$INSUNITS` en metros (el modelo interno sigue en mm).
  2. La plantilla, un DXF limpio y versionado en `data/` (excepción registrada en CLAUDE.md).
  3. En el DXF quedan la planta de geometría, las plantas del refuerzo, el alzado y la cartilla; los cortes
     transversales de la combinada y la T, solo en el SVG y la memoria (en la aislada y los cabezales siguen los cortes
     X-X e Y-Y, que son sus alzados).
  4. Rótulo en el DXF, el SVG y la memoria: `22#6 C/.15 L=6.65 (ZC_m-01)`: sin número en círculo; la marca queda como
     vínculo con la cartilla. Un grupo empalmado nombra la longitud de cada marca (`L=6.00+3.25`).
  5. Las barras #4 a #8 toman los colores del objetivo; las demás conservan los de D-132.
  6. La barra cortada, un punto de tamaño fijo en papel (radio 0.293 mm, los 14.7 mm del objetivo a 1:50).
  7. Consistencia con la cartilla: el plano (cotas, rótulos y tabla de la cartilla) en metros; la memoria y
     `cartilla.csv` en mm. La forma se nombra por sus extremos con la notación de DL-NET (`recta`, `L`, `L-L`, `U-U`,
     `L-U`, `135`, `E`): antes "U" era cualquier barra con dos ganchos, y en DL-NET U es el gancho de 180°.
- **Consistencia con las decisiones de la cartilla:** la L del rótulo es la longitud de corte de la fila de la cartilla
  (D-147), la misma del `.dli`, del peso y del costo (D-127, D-133); no se recalcula en el dibujo. Las marcas siguen
  D-125. De D-132 se reemplazan el número en círculo y la leyenda; siguen la barra representativa por zona, la línea de
  distribución, la planta de geometría y la capa por diámetro.
- **Corrección de D-147:** el texto del capítulo "Despiece y cantidades" de la memoria todavía decía "longitud de corte por
  el eje, redondeadas hacia arriba a 50 mm"; ahora describe la convención de DL-NET.
- **Código:**
  - `tools/dxf_inspect.py` (inspección y comparación) y `tools/make_dxf_template.py` (arma la plantilla desde el plano:
    quita entidades, layouts, bloques anónimos e historia del archivo, con rutas y usuario; agrega las capas del modelo
    y el bloque `BARRA`; punto decimal y `dimrnd` de 0.1 mm, porque ezdxf toma `dimrnd = 0` como redondear al entero).
  - `drawing/model.py`: capas de la plantilla (fuente de los colores), `Text.rotation`, `Polyline.filled`, `Leader`,
    `View.dxf`, `Drawing.titles` y `metres`.
  - `drawing/views.py`: `label_text` (rótulo), llamadas en los cortes, cotas y cartilla en metros, croquis por extremos y
    punto de tamaño fijo. `numbered` recibe la cartilla.
  - `drawing/dxf.py`: escribe sobre la plantilla (`setup.dxf_template()`), en metros, con `DIMENSION`, `MULTILEADER`,
    el bloque `BARRA`, el sombreado de las columnas y la composición por elemento.
  - `detailing/schedule.py`: `_shape` por extremos (`HOOK_SHAPE`, `STIRRUP_SHAPE`); `io/dlnet.py` usa esos nombres.
- **Diferencias:** ningún cálculo cambia: los `resultado.json` de los 20 ejemplos congelados son iguales a los de HEAD salvo
  `shape` (comparados). Cambian `resultado.json` (la forma), `memoria.txt` (la forma y el texto del despiece) y
  `<nombre>_drawing.json` (capas, rótulos, metros, títulos). El DXF no entra en la huella.
- **Control:** `tests/test_drawing.py` (rótulos por zona con la longitud de la cartilla, grupo empalmado, `metres`,
  punto de tamaño fijo, DXF sobre la plantilla: unidades, capas, estilos, cotas que miden lo del modelo, `MULTILEADER`,
  bloque `BARRA`, título y sin cortes transversales; capas de la plantilla iguales a las del modelo) y
  `tests/test_detailing.py` (nombres de la forma).

### D-151: cortante de las franjas con ancho efectivo columna + d, V de torsión con signo y sección a la d de D-131

- **Fecha:** 2026-11-19
- **Pedido del usuario:** revisar el Vu de las franjas en la dirección secundaria, que daba razones cercanas a 1.
- **Auditoría:** el Vu reproduce el método de D-080, D-085, D-095 y D-119 (cálculo a mano: F·L/B = 659 kN uniforme, 742.5 kN
  con la forma de la presión, más 23.3 kN de torsión, en C_Int de `zapata_combinada_etabs_m`), y la suma del cortante de
  las dos franjas es el cortante de toda la sección a d en el largo de la zapata (equilibrio). Las razones altas venían de
  que la franja (columna + d/2 a cada lado) resistía con ese ancho todo el cortante de su columna. Hallazgos menores: el V
  de torsión se sumaba en valor absoluto en los dos voladizos, y la sección a d se ubicaba con la d geométrica de las
  barras inferiores mientras Vc usaba la d de D-131 (699.55 frente a 643.7 mm).
- **Discusión del modelo (consultada):** el usuario propuso cargar la franja solo con la presión de su ancho. Se le explicó
  que la carga de la franja (la fuerza de la columna repartida en B) es la del equilibrio con la viga larga de ancho B: el
  cortante de la viga entra por los costados de la franja y debe cruzar la sección a d para llegar a la columna (Wight
  15-6, manual ACI). Decidió mantener la carga y el Vu como están.
- **Decisiones del usuario:**
  1. La flexión de la franja sigue con su ancho (columna + d/2 a cada lado, D-080).
  2. El cortante de la franja sigue con el mismo Vu, pero Vc se calcula con un ancho efectivo de cortante: la columna más
     d a cada lado, limitado por la geometría (el borde de la base y la mitad del espacio libre hasta la columna vecina,
     y nunca menor que el de flexión), con las barras que caen en él: el band y el band superior en sus zonas y la malla
     y y `top.y` fuera de ellas. La d del ancho es la de la malla y inferior, como el ancho de flexión.
  3. El V de torsión de la franja va con su signo (Vu = |V flexión + V torsión|): la viga equilibra el salto
     T(x1) − T(x0) con un par que alivia un voladizo y carga el otro; antes se sumaba en los dos.
  4. La sección a d de la cara se ubica con la d del cortante de esa misma sección (D-131: centroide de fuerzas del acero
     a tracción, no menor que 0.8h), la misma de Vc, en las franjas, la viga larga y la viga de la T (uniformidad de
     criterios). Como esa d depende del momento de la sección, se busca por iteración desde la d de la cara.
- **Decisión de ingeniería del usuario (robustez de la iteración):**
  - Con |Mu| menor que 1 N·m en un paso, la d no se define (no hay estado de flexión) y queda la anterior; el paquete y
    los oráculos aplican la misma regla.
  - Si la iteración no converge (20 pasos, tolerancia de 0.5 mm), se usa la d geométrica de las barras, como antes de
    D-151.
  - Una prueba unitaria fija los tres comportamientos (convergencia, paso sin d y oscilación) y el caso
    `momentos-sismo` del oráculo de la viga larga cubre una sección a d cerca del borde. En los ejemplos no cambia ningún
    resultado.
- **Código:** `domain/beam/shear.shear_depth` y `section_at_depth` (una sola fuente); `combined_columns.shear_limits`,
  `strip_rows`, `strip_shear_member`, `strip_depth_at`, `torsion_side`; `combined_beam.beam_depth_at` y `shear_sections`
  con `depth_at`; los diagramas (D-104) ubican la sección a d de cada caso con la misma función (reportan la posición del
  caso del mayor V). La memoria escribe "|V flexión + V torsión|".
- **Oráculos:** `derive_combined_columns.py` (ancho de cortante con sus barras, V de torsión con signo, sección a la d de
  D-131), `derive_combined_beam.py` y `derive_inverted_t.py` (sección a la d de D-131, con su propio centroide de fuerzas).
- **Efecto en el ejemplo del usuario** (`zapata_combinada_etabs_m`, C_Int, COMB4A Max, a d de la cara −X): la sección pasa
  de 699.55 a 640 mm de la cara (d = 0.8h, D-043), Vu de 765.8 a 822.7 kN, φVc de 767.0 a 1045.4 kN (bw de 1799.6 a
  2499.1 mm); razón de 1.00 a 0.79, y desaparece el excedente para la viga de cimentación.

### D-152: alcance de los cabezales: hasta 16 pilotes y esquinas recortadas solo con una columna

- **Fecha:** 2026-11-19
- **Decisiones del usuario:**
  1. Las esquinas recortadas con varias columnas no son del alcance del repositorio (antes, "falta implementación",
     D-145): el modelo las sigue rechazando, ahora como fuera del alcance.
  2. El repositorio se limita a cabezales de hasta 16 pilotes: un cabezal con más se rechaza al cargar, y `max_piles`
     del diseño no puede pasar de 16 (16 si no se declara; antes 30).
- **Consecuencias:** el punzonamiento de grupos (D-138) enumera siempre todos los subconjuntos: desaparece la rama
  BLOCKED para más de 16 pilotes (`domain/pile_cap/shear._groups`). El límite vive en `model/pile_cap.MAX_PILES`, que
  usa también el modelo de diseño. Ningún ejemplo tiene más de 16 pilotes y las plantillas de diseño ya declaraban
  `max_piles` = 16: no cambia ningún resultado; cambia la frase de los grupos en la memoria de los cabezales. La hoja de
  ruta pasa los dos puntos a "fuera del alcance".
- **Control:** `test_more_than_16_piles_are_out_of_scope`, `test_design_template_rejects_more_than_16_piles` y
  `test_clipped_corners_with_several_columns_are_rejected`.

### D-153: zapatas combinadas dentro del diseño por tipologías (enfoque 2 de D-109)

- **Fecha:** 2026-11-19
- **Pedido del usuario:** avanzar en la integración de la zapata combinada con el diseño por tipologías, pendiente desde
  D-109 (enfoque 2 y punto 4, pares de columnas desde ETABS).
- **Decisiones del usuario:**
  1. Los pares se declaran en la plantilla de diseño por tipologías (`combined_pairs`): los dos Unique Name, la dirección
     principal y lo propio del par (por ejemplo `placement_case`); un bloque `combined_design` común. Los nudos de los
     pares salen de las tipologías aisladas.
  2. Las posiciones de las columnas de cada par salen de la tabla de coordenadas de ETABS (`etabs_files.locations`), que
     entonces es obligatoria.
  3. Una zapata combinada por par (agruparlos en tipologías combinadas queda en la hoja de ruta).
  4. Un solo f'c para toda la cimentación: cada combinada se diseña en todos los f'c y gana el f'c de menor costo total
     (aisladas más combinadas). `combined_design` no declara `fc_options` ni `prices`: se toman de `design`.
- **Reglas propias:** la planta de localización avisa si dos zapatas del mismo nivel se traslapan (el diseño no revisa la
  interacción entre vecinas; queda en la hoja de ruta). Una combinada sin solución en un f'c deja ese f'c sin solución
  para toda la cimentación, sin diseñar las aisladas en él.
- **Código (sin fórmulas nuevas):** `model/template.TemplateCombinedPair` y `combined_design`/`combined_pairs` en la
  plantilla; `model/design.DesignPair`, `PairColumn`, `pair_project` (el proyecto de la combinada de un par con los
  modelos ya validados; las reglas de la combinada, en `_combined_rules`) y `combined_footings` en el proyecto de diseño;
  `io/etabs/footings._design_pairs`; `design/footing/mixed.py` (diseña los pares y pasa su costo por f'c al diseño por
  tipologías, `design_typologies(extra=...)`); `engine` y la CLI (resumen con las combinadas, su costo y el total);
  `domain/footing/drawing._overlaps`.
- **Ejemplo:** `diseno_tipologias_combinadas_etabs.json` en `zapatas/aislada/` y su copia en `pruebas/`, en los dos
  perfiles: los 6 apoyos de CIM_ST1''_N-2.918 de los Excel de pruebas, el par 12-20 en ZC1 (Y global) y 4 aisladas en 2
  tipologías, método `dp`. Entra en la huella (se importa, se diseña y se verifica: PASS).
- **Efecto en los ejemplos existentes:** el aviso de traslapo aparece en la planta de `zapata_centrica_etabs` (pruebas,
  los dos perfiles): las zapatas Z3-566 y Z3-565 de la plantilla se traslapan. Cambia solo su `_drawing.json`; ningún
  resultado ni otra huella cambian.
- **Control:** `tests/test_typology_combined.py`: el importador arma el par con las posiciones de ETABS; el diseño
  integrado da las mismas tipologías que las aisladas solas con el f'c elegido y la misma combinada que su diseño con
  ese f'c, y ese f'c es el de menor costo total; validaciones de la plantilla y del proyecto; la tabla de coordenadas es
  obligatoria con pares; aviso de traslapo en la planta. No hay oráculo nuevo: no hay cálculo nuevo, y los de la
  combinada (`derive_combined_design.py`) y de las tipologías siguen cubriendo cada parte.

### D-154: linderos (medianería) de la zapata combinada en el diseño, por columna

- **Fecha:** 2026-11-20
- **Pedido del usuario:** limitar el contorno de las zapatas combinadas por medianería; hoy solo había voladizos máximos a
  lo largo de la viga (`max_cantilever_start` y `max_cantilever_end`, D-107), sin uso en los ejemplos, y nada en la
  dirección transversal (el ancho crecía hacia los dos lados).
- **Decisiones del usuario:**
  1. Los linderos se declaran **en cada columna** (`property_lines`), en ejes globales (`-x`, `+x`, `-y`, `+y`), y cada
     valor es el voladizo máximo de la base más allá de **la cara de esa columna** en ese lado (0: al ras). Reemplaza a
     `max_cantilever_*` (una entrada que los traiga recibe un error que remite a `property_lines`).
  2. Solo en el diseño: en la verificación los linderos los controlan las dimensiones de la zapata y la posición de las
     columnas (una plantilla de verificación que los declare es un error).
  3. Ejemplos: `diseno_combinada` con C1 al ras en −x y a 600 mm en −y; `diseno_combinada_etabs` solo con la columna
     exterior al ras en la dirección principal (con un lindero lateral no hay solución hasta `h_max`); los dos con las
     barras inferiores y superiores en gancho de 90°, para que el desarrollo use ℓdh (ya implementado y compartido,
     D-134: `codes/<perfil>/development.hook_development_length`, `domain/development.required_length`).
- **Aclaración:** en el diseño, `x` e `y` de las columnas tienen cualquier origen (solo cuenta la posición relativa); el
  proyecto diseñado las da respecto al centro de la base. Por eso el lindero se declara respecto a la cara de la columna.
- **Reglas propias:** el largo y el ancho se centran en la resultante (longitudinal y transversal) y se corren hacia
  dentro hasta el lindero que pasen; con linderos en los dos lados de una dirección, el tamaño no pasa de la distancia
  entre ellos. Al crecer el ancho, crece hacia el lado libre; con un lado al ras de su lindero, el ancho solo crece por
  desarrollo mientras el voladizo libre sea menor que el del lindero (después lo que falla es el lado del lindero; sin
  este corte, el diseño probaba todos los anchos hasta `plan_max` en cada largo y espesor). La base excéntrica la revisan
  las verificaciones de siempre; no hay fórmulas nuevas.
- **Hallazgos al probar** (diseno_combinada, NSR-10, f'c = 28 MPa): con el lindero lateral a 300 mm y barras rectas no hay
  solución (las barras transversales no se desarrollan en 300 mm); con ganchos sí, pero 6500 × 6000 × 1200 mm, porque al
  ensancharse solo hacia el lado libre la base se aleja de la resultante. Con 600 mm, 6500 × 1800 × 700 mm.
- **Código:** `model/design.CombinedDesignColumn.property_lines`, `face`, `side_limits` y la validación en
  `_combined_rules`; `TemplateCombinedColumn.property_lines` (rechazado en la verificación) y
  `TemplateCombinedPair.property_lines` (D-153, por Unique Name); `design/footing/combined._fit`, `geometry_for`,
  `widened`, `_widening_helps`, `property_gaps` (en `CombinedSolution`, la descripción y `resumen.json`).
- **Oráculo:** `derive_combined_design.py` con los linderos por columna y casos `lindero`, `lindero-lateral`,
  `linderos-opuestos` y `lindero-viga-en-y`; los casos anteriores dan la misma geometría.
- **Huellas:** cambian los diseños de `diseno_combinada` y `diseno_combinada_etabs` (copia de pruebas, dos perfiles: cambio
  registrado de los ejemplos, con linderos y ganchos). En `diseno_t_invertida` y `diseno_t_invertida_etabs` cambia solo la
  descripción (coordenadas de entrada y columnas respecto al centro de la base): geometría, refuerzo y costo idénticos a
  HEAD (comparado).

### D-155: carpeta de ejemplos de tipologías y ejemplos de diseño de zapatas céntricas

- **Fecha:** 2026-11-20
- **Pedido del usuario:**
  1. Una carpeta `tipologias/` al nivel de `aislada/`, `combinada/` y `t_invertida/` (dentro de
     `examples/<perfil>/zapatas/`) con todos los ejemplos de tipologías, incluida la curva costo-N.
  2. Ejemplos de diseño de zapatas céntricas con las cargas declaradas y desde ETABS.
- **Decisiones del usuario:** el diseño de zapatas céntricas es una zapata por columna (sin agrupar): con el motor actual,
  el diseño por tipologías con `design.typologies` igual al número de columnas; ejemplos pequeños (6 columnas) que entran
  en la huella.
- **Cambio de ejemplos (registrado):**
  - Se mueven a `tipologias/` (y su `pruebas/`), en los dos perfiles: `diseno_tipologias.json`,
    `diseno_tipologias_etabs.json`, `diseno_tipologias_combinadas_etabs.json` y `curva_tipologias.json`. Sus rutas a los
    Excel no cambian (la carpeta está al mismo nivel). En la huella cambian las claves (las rutas), no los valores.
  - Nuevos en `aislada/` (y su `pruebas/`), en los dos perfiles: `diseno_centrica.json` (las 6 columnas de
    `diseno_tipologias.json`) y `diseno_centrica_etabs.json` (los 6 apoyos de CIM_ST1''_N-2.918 con la tabla de
    coordenadas), una zapata por columna, método `dp`; los dos verifican PASS (NSR-10: f'c 24.5 MPa, zapatas de 1900 a
    3100 mm; ETABS: f'c 28 MPa, de 3000 a 3600 mm). El de ETABS entra en la huella con el flujo de importar, diseñar y
    verificar.
  - LEEME: `tipologias/` nuevo; `aislada/` queda con la verificación y el diseño de céntricas; índice de `zapatas/` y
    árbol de `examples/README.md` actualizados.

### D-156: separación mínima entre zapatas, grupos de aisladas y combinadas declarados por el usuario y ejemplos unificados

- **Fecha:** 2026-11-20
- **Pedido del usuario:** antes de las tipologías de combinadas, un espacio para declarar la separación libre mínima entre
  zapatas e informar los nudos de las que quedan más cerca; el usuario decide qué nodos unir con combinadas; un ejemplo
  de tipologías por fuente de cargas con el espacio para los nudos aislados, los pares combinados y el número de tipos
  de cada grupo, permitiendo cero de cualquiera de los dos.
- **Decisiones del usuario:**
  1. `min_clear_spacing` (mm, opcional) en el diseño y en la verificación (y en sus plantillas de ETABS); solo avisa,
     no cambia el estado: `resultado.json` (`close_footings`), las notas de `run`, el resumen del diseño
     (`tipologias.json`) y la planta de localización listan los pares del mismo nivel más cercanos (o traslapados, aun sin
     mínimo; el aviso de D-153 pasa a ser este caso), con sus nudos.
  2. Los nudos aislados (`columns`) y los pares (`combined_pairs`) los declara el usuario; cualquiera de los dos puede
     quedar vacío. Sin aisladas, el diseño elige el f'c de menor costo de las combinadas.
  3. Ejemplos de `tipologias/`: uno por fuente, `diseno_tipologias.json` (cargas declaradas, `combined_footings` vacío) y
     `diseno_tipologias_etabs.json` (73 apoyos aislados y ningún par para iterar; la copia de pruebas, los 6 apoyos de
     CIM_ST1''_N-2.918 con el par 12-20 y `min_clear_spacing` = 500 mm); sale `diseno_tipologias_combinadas_etabs.json`.
     La curva costo-N se queda. El número de tipos de las combinadas (`combined_typologies`) entra con D-157.
  4. La base de un tipo de combinada se busca en las dos direcciones y el tipo debe cumplir con todos sus pares (D-157).
- **Separación libre:** entre los rectángulos de las plantas, alineados con los ejes globales: con huecos dx y dy,
  √(dx² + dy²) si los dos son positivos, el positivo si solo uno lo es y el mayor (negativo, traslapo) si ninguno.
- **Código:** `domain/footing/neighbors.py` (una sola fuente de la planta de cada zapata: `Footprint`,
  `isolated_footprint`, `combined_footprint`, `clear_distance`, `close_neighbors`, `neighbor_text`), que usa también la
  planta de localización; `min_clear_spacing` en `Project`, `FootingDesignProject` y las plantillas; el proyecto diseñado
  lo lleva; `engine._close_footings` y `close_footings_of`; `mixed._only_pairs`; la CLI imprime los avisos.
- **Ejemplo de verificación:** la copia de pruebas de `zapata_centrica_etabs` declara `min_clear_spacing` = 500 mm
  (cambio registrado): su resultado lista los pares cercanos (entre ellos el traslapo de Z3-565 y Z3-566).
- **Alcance (decisión del usuario, 2026-11-21):** la interacción entre zapatas vecinas se queda en el aviso de
  `min_clear_spacing`; no se revisa en el cálculo y sale de la hoja de ruta. El traslapo de Z3-565 y Z3-566 del
  ejemplo se queda como está.

### D-157: tipologías de zapatas combinadas

- **Fecha:** 2026-11-20
- **Decisiones del usuario** (D-156 y la consulta anterior): `design.combined_typologies` = N tipos de combinadas (sin
  él, una por par, D-153); comparten tipo los pares con la misma dirección principal, la misma separación entre columnas
  (a 1 mm, en orden), las mismas secciones y linderos en ese orden y el mismo combined_design, sin volteo; error si hay más
  familias que N; la base del tipo se busca en las dos direcciones y el tipo debe cumplir con todos sus pares.
- **Implementado:** `design/footing/mixed.py` (familias, `merged_project` con los casos de todos los pares marcados con su
  par, `anchors` en una rejilla cada plan_step entre las resultantes de los pares, `group_designs`, programación dinámica
  por familia y reparto de los N tipos, un solo f'c); `combined.Context.anchor`, `ordered`, `transplanted` (la solución
  del tipo bajo las columnas de cada par, con el refuerzo de cada columna por orden);
  `CombinedFooting.typology` (rotula la planta y el cuadro); el resumen y la pantalla dan el tipo de cada combinada.
- **Prueba manual:** los pares 150-1599, 28-1604 y 6-19 de CIM_SOT1_N-3.53 (4.34 m en Y) con N = 1 comparten ZCT1
  (6100 × 3700 × 900 mm, f'c = 28 MPa) y el proyecto diseñado verifica PASS con las cargas de cada par.
- **Rendimiento** (antes unos 6 minutos en esa prueba):
  - Cada búsqueda es independiente: un par en un f'c, o un grupo en un f'c y una posición de la base. Las de cada etapa
    se reparten entre los procesos de `--workers` (`combined.design_tasks`, que usa también `design_combined`), sin
    cambiar el resultado. El tiempo es el de la búsqueda más lenta.
  - La programación dinámica ya no diseña grupos que no usa: con m = N solo el último fin, y un solo grupo empieza en el
    primer par.
  - `_zero_shear` evalúa V una vez por punto de muestreo; antes, dos veces cada punto interior. Los valores son los
    mismos, y las huellas no cambian.
  - El error por más familias que N sale antes de diseñar.
  - Se quita la cota `bound` de `design_for_fc`, que no ahorraba tiempo.
  - En la prueba de tres pares, unos 2.3 minutos con 32 procesos, con el mismo resultado.
- **Pruebas** (`tests/test_combined_typologies.py`):
  - La agrupación contra todas las particiones, con costos simulados (el par más exigente más un recargo), para varias
    familias y cada N.
  - El error con más familias que N, sin diseñar.
  - Dos pares reales de la misma familia: la copia del par 12-20 de la plantilla congelada, corrida 40 m, con las cargas
    al 80 % y las columnas al revés.
    - Con N = 2 da lo mejor entre el tipo común y el diseño de cada par (D-153).
    - Con N = 1, el tipo cuesta al menos lo del par más exigente y se traslada con la misma geometría y el refuerzo de
      cada columna en orden.
    - La verificación da PASS.
- **Ejemplo:** `diseno_tipologias_etabs.json` de `tipologias/`, el único de ETABS (D-156), en los dos perfiles.
  - Declara los pares 150-1599, 28-1604 y 6-19 con `combined_typologies` = 1. Las 67 aisladas salen en 6 tipos y las
    tres combinadas en ZCT1 (6100 × 3700 × 900 mm, f'c = 28 MPa); verifica PASS.
  - Tarda minutos, como antes, y no entra en la huella. La copia de `pruebas/` no cambia.

### D-158: DXF de zapatas aisladas y combinadas como el plano DESPIECE ZAPATAS COMBINADAS

- **Fecha:** 2026-11-20
- **Pedido del usuario:** ajustar el DXF de las zapatas aisladas y combinadas siguiendo fielmente el plano de referencia
  `references/DESPIECE ZAPATAS COMBINADAS.dxf` (local), "incluyendo cotas, campos, etc.", con consistencia con la
  cartilla y el `.dli`.
- **Hallazgos en la referencia** (inventario con `tools/dxf_inspect.py` y por entidad):
  - Por zapata: refuerzo inferior y superior arriba, el alzado debajo y el título `CIM COMB.5 h=0.85` con la escala.
    No trae cartilla ni planta de geometría.
  - Planta en ejes globales: la combinada tiene la viga vertical.
  - Una barra representativa por zona, con sus patas: un tramo de 3.25 con patas de .35 da L=3.95, es decir, tramo + L
    de DL-NET.
  - Rótulos `MTEXT` en `TEXTO`.
  - Cada L es un **campo de AutoCAD** ligado a la longitud de la polilínea de la barra:
    `\AcObjProp Object(...).Length \f "%lu2%pr2"`. Hay 108 objetos FIELD.
  - Las líneas de distribución son cotas sin texto `DIM-75` en `PROYECCIONES`, con flechas cerradas (`dimsah`).
  - Marca de la barra: un punto relleno en la capa de su diámetro y un círculo en `DIM`.
  - Divisiones de zona a trazos, con color 252.
  - Cotas `DIM-50`: el total, la cadena de zonas, cada pata, y el tamaño y la posición de cada columna.
  - Alzado:
    - arranques de columna con símbolo de corte;
    - barras longitudinales con sus patas acotadas;
    - barras cortadas por zona, con un `MULTILEADER` por zona arriba y abajo;
    - cadena de columnas arriba y de zonas abajo.
  - Títulos en `ARIAL`.
  - En el alzado de la referencia todos los rótulos dicen L=3.65, aunque en planta las mismas barras dicen 3.95, 3.75 o
    4.25: son campos ligados a otra polilínea. Aquí se usa siempre la de la cartilla.
- **Decisiones del usuario:**
  1. El rótulo sigue el de D-150: `22#6 C/.15 L=6.65 (ZC1-01)`, no el de la referencia (`#7c/.11 L=3.95`).
  2. La L es un campo real de AutoCAD ligado a la polilínea de la barra, como la referencia.
  3. La cartilla y la planta de geometría quedan en el DXF, a la derecha de cada zapata.
  4. Las plantas de la combinada van en los ejes globales del proyecto.
  5. Debe haber consistencia con la cartilla y el `.dli`.
- **Consistencia (punto 5):**
  - Cada barra se dibuja con las dimensiones A, B y C de su fila de la cartilla. Para las barras rectas y las de
    ganchos de 90° o 180°, la polilínea mide la longitud de corte (D-147): la misma del `.dli`, del peso y del costo,
    que es lo que muestra el campo.
  - Las patas acotadas son las B y C de la cartilla.
  - Las barras que se miden por el eje (135° y estribos) y las empalmadas llevan texto fijo con la longitud de la
    cartilla, para no mostrar un valor distinto.
  - Los pasadores del corte también toman su pata de la cartilla.
- **Ajustes pedidos en la revisión:**
  - Los rótulos `MULTILEADER` llevan flecha. ezdxf no copiaba el tamaño de la flecha del estilo al contexto de la
    entidad: quedaba en 4.0 mientras la entidad decía 0.125. Ahora los dos usan el del estilo (0.125 m), con la flecha
    cerrada por defecto, como la referencia. En el SVG, la llamada lleva una flecha rellena.
  - El gancho del pie de los pasadores se dibuja hacia dentro de la columna, no hacia afuera.
  - Todos los tamaños siguen la escala elegida (`drawing.scale`): alturas de texto, flechas, puntos, separaciones, trazos.
    - El modelo de dibujo y el SVG ya estaban en papel × escala.
    - En el DXF, lo que viene de la plantilla (pensada para 1:50) se multiplica por escala/50:
      - los estilos de cota (`DIM-<escala>` desde `DIM-50` y `DIM-<1.5·escala>` desde `DIM-75`). Un estilo de la
        plantilla con ese nombre se rehace, porque `DIM-20`, `DIM-25` y `DIM-125` no son proporcionales a `DIM-50`:
        `DIM-125` trae `dimexo` = 0.625 y `DIM-25` un `dimfxl` de 0.1. A 1:75, las cotas se llaman como la base de
        distribución.
      - la escala del tipo de línea de cada entidad (`ltscale`, para `HIDDEN2`);
      - la flecha (2.5 mm de papel, `PAPER_ARROW`, la misma del SVG), la separación del texto y el quiebre de los
        `MULTILEADER`.
- **Código:**
  - `drawing/model.py`: `Text.fields`, `Polyline.color`, `PAPER_MARK`, `PAPER_STUB`, `ZONE_COLOR`.
  - `drawing/views.py`:
    - `Marked.pieces`, `piece_legs`, `drawn_is_cut`;
    - la planta: barra representativa, rótulo en el tramo libre de columnas, distribución, marca, divisiones, cadenas,
      cotas de patas y de columnas, título `REFUERZO INFERIOR/SUPERIOR`;
    - el corte y alzado: barras paralelas con patas y cotas, barras cortadas por zona con un rótulo cada una, cadenas.
  - `domain/footing/drawing.py`:
    - arranque de columna con dos caras y símbolo de corte;
    - rotación de las plantas de la combinada a ejes globales (`_rotated_marked`, que intercambia los extremos y B/C);
    - el refuerzo superficial (`SKIN`) fuera de las plantas.
  - `drawing/dxf.py`:
    - composición como la referencia;
    - estilo de distribución (`DIM-75` escalado) con flechas;
    - `MTEXT` con campos (`_length_fields`: los objetos FIELD se escriben con sus etiquetas, porque ezdxf no trae API);
    - títulos en `ARIAL`;
    - cotas con el texto derecho;
    - punto medio del texto en las cotas sin texto.
  - `drawing/svg.py`: la línea de distribución con flechas y el gris de las divisiones.
- **Diferencias:**
  - Ningún cálculo cambia. Los `resultado.json` de los ejemplos con dibujo son iguales a los de HEAD.
  - En la memoria cambian solo los pies de figura de la combinada (sin "(ejes de la viga)").
  - Cambian los `<nombre>_drawing.json` de las zapatas y los cabezales. El DXF no entra en la huella.
- **Riesgo:**
  - Los campos se escriben a mano. ezdxf los lee y su auditoría no da errores, pero no se probaron en AutoCAD. Si
    AutoCAD los rechazara, muestra el texto guardado, que es la longitud de la cartilla.
  - El formato `%lu2%pr2` de la referencia escribe `0.95` donde el modelo escribe `.95`, en barras de menos de 1 m.
- **Control** (`tests/test_drawing.py`):
  - el rótulo ligado a una barra que mide la longitud de corte de su marca;
  - distribución, marcas, divisiones y cadena de zonas;
  - plantas de la combinada en ejes globales;
  - el campo en el DXF (`ACAD_FIELD`, `.Length`, la polilínea ligada mide la L del texto, sin errores de auditoría);
  - las líneas de distribución con `DIM-75` y flechas;
  - las cotas de las columnas en las plantas;
  - la flecha de los `MULTILEADER`, del mismo tamaño en la entidad y en el contexto;
  - el gancho de los pasadores hacia dentro de la columna;
  - los tamaños según la escala:
    - en el modelo, a 1:100 el doble que a 1:50;
    - en el DXF, a 1:100 el doble y a 1:25 la mitad: textos, flechas, rótulos, estilos de cota, trazos y puntos.

### D-159: elementos tipo con N unidades en la cartilla, el DXF y el `.dli`

- **Fecha:** 2026-11-21
- **Pedido del usuario:** un elemento tipo puede construirse n veces, y el acero se pide n veces. En la verificación y el
  diseño de un elemento, n se declara; en las tipologías y la curva N, es el número de zapatas del tipo. Las cartillas
  del DXF y del `.dli` deben llevarlo: una tabla para una unidad y otra para las N unidades. Debe servir después para
  vigas, columnas y los demás elementos. En `ESTRIBOS.dli`, el 3 de los grupos es esa cantidad.
- **Decisiones del usuario:**
  - `quantity` es obligatorio; en los ejemplos vale 1.
  - Los elementos del mismo tipo con cartillas distintas no se unen: cada uno sale con su cartilla y un aviso.
  - Un despiece (plantas, cortes y cartilla) por tipo, no por zapata. La planta de localización sigue mostrando todas las
    zapatas.
- **Entrada:**
  - `quantity` (entero ≥ 1) en `footings[]`, `combined_footings[]` y `pile_caps[]` de la verificación, en el proyecto
    de diseño de una combinada o una T y en `caps[]` del diseño de cabezales. También en las plantillas de ETABS
    (`footings[]`, `combined_footings[]`, `pile_caps[]`, `caps[]` y la del diseño de la combinada). En la plantilla de
    zapatas aisladas, la `quantity` es por apoyo.
  - El diseño por tipologías no la declara: cada columna o par es una zapata, y el proyecto diseñado escribe `quantity`
    1 y `typology` en cada una, con o sin coordenadas (antes `typology` salía solo con coordenadas). El importador de ETABS
    hace lo mismo: cada zapata generada lleva `typology` = su grupo.
- **Regla:**
  - El tipo de un elemento es su `typology` o, sin ella, su `id`. Su cartilla se calcula con el nombre del tipo, así que
    las marcas son las del tipo (`Z3-01`).
  - N es la suma de `quantity` de los elementos del tipo.
  - Los elementos se unen si sus cartillas coinciden en marca, barra, forma, dimensiones, longitud de corte, cantidad y
    ganchos. El grupo y la nota no cuentan, porque nombran las columnas de cada uno; el tipo toma los del primero.
  - La verificación sigue siendo por elemento, con sus cargas y su posición. Solo la cartilla, el despiece y el `.dli`
    van por tipo.
- **Salida:**
  - `resultado.json`: el `detailing` de cada elemento es el de su tipo. Lleva `element`, `members` y `units`, y `total`
    con las filas (cantidad y peso por N), el acero por designación, el acero total y el concreto de las N unidades.
  - `cartilla.csv`: una vez por tipo, con las columnas `unidades`, `cantidad total` y `peso total (kg)`.
  - Memoria: "Despiece y cantidades" dice el tipo, N y sus elementos. Con N > 1 agrega la tabla y los totales de las N
    unidades. Las vistas son las del tipo.
  - Dibujo y DXF: un despiece por tipo, con la cartilla de una unidad y, si N > 1, la de las N unidades debajo. El cuadro
    de tipologías de la planta de localización suma `quantity`.
  - `.dli`: un elemento por tipo, con la cartilla de una unidad. En cada grupo de la cola entra con sus N unidades
    (`" N "`), como `ESTRIBOS.dli`. Se quita la constante `GROUP_MEMBER` (`TODO D-133`).
- **Código:**
  - `detailing/units.py` (nuevo, neutro, para todos los elementos): `Member`, `Unit`, `units` y `scaled`.
  - `engine._detailing` arma la cartilla de cada elemento con el nombre de su tipo, los une con `units` y dibuja una
    vez por tipo. `io/dlnet.schedule_dli` recibe las unidades.
  - `drawing/views.cartilla_view` dibuja las dos tablas. `reporting/results.detailing_data` y `detailing_csv` y el
    capítulo de la memoria muestran las N unidades.
  - Un elemento nuevo (vigas, columnas) solo entrega su cartilla con su tipo y su `quantity`.
- **Pruebas:**
  - Oráculos: `quantity` se agrega como dato de entrada en los oráculos de zapatas y cabezales y en sus scripts. Ningún
    valor de referencia cambia; los scripts regeneran los mismos JSON.
  - `tests/test_units.py`:
    - la agrupación por tipo y la suma de N;
    - un elemento que no coincide con su tipo;
    - la cartilla de N unidades;
    - de extremo a extremo, dos zapatas del mismo tipo (cantidades 2 y 3, N = 5): resultado, CSV, dibujo, memoria y
      `.dli`.
  - `tests/test_dlnet.py`: N en los grupos, comparado con `ESTRIBOS.dli`.
- **Diferencias:**
  - Ninguna verificación cambia. Los resultados sin el despiece y las filas de la cartilla de una unidad son iguales a
    los de HEAD.
  - En la huella cambian `resultado.json` (los campos nuevos de `detailing` y `quantity` en el proyecto) y
    `memoria.txt` (el párrafo del tipo). Cambian también los `proyecto.json` diseñados (`quantity` y `typology`) y
    `zapata_centrica_etabs_drawing.json`, que pasa de un despiece por apoyo a uno por tipo.
  - Las copias congeladas `pruebas/` llevan `quantity` 1 (cambio registrado aquí, D-098).

### D-160: longitud del estribo cerrado con la convención de DL-NET

- **Fecha:** 2026-11-21
- **Problema:** el estribo se medía por el eje, y la C de la cartilla (la G del `.dli`) era solo la extensión recta.
  DL-NET calcula L = 2·(b + h) + 2·g con b × h exteriores. La captura del usuario lo muestra: 3/8", 0.30 × 0.50, g = 0.15
  da L = 1.90 m. Así, la cartilla, el peso y el costo no coincidían con el pedido (#3 de 0.30 × 0.50: 1.71 m en la
  cartilla y 1.72 m en DL-NET con G.06). Los g estándar de DL-NET son 10, 13, 15 y 20 cm para #3 a #6.
- **Decisión del usuario:**
  - g = extensión recta + arco del doblez por el eje − 0.5·(D + 0.5·db), redondeado hacia arriba a 10 mm. D es el
    diámetro interior de doblado del estribo del perfil.
  - L = 2·(b + h) + 2·g, con b × h exteriores a 10 mm. Es la misma longitud de DL-NET, la cartilla, el peso, el costo, el
    DXF y el `.dli`.
- **Valores** (0.30 × 0.50; los dos perfiles con máx(6db, 75 mm)):

  | Barra | g NSR-10 | g ACI | L NSR-10 | g estándar DL-NET |
  |---|---|---|---|---|
  | #3 | 110 | 110 | 1820 | 100 |
  | #4 | 130 | 130 | 1860 | 130 |
  | #5 | 160 | 160 | 1920 | 150 |
  | #6 | 220 | 220 | 2040 | 200 |

  En el #6, g sin redondear vale 210.04 mm y sube a 220.

- **Cumplimiento:** g contiene la extensión recta de la norma (ACI Tabla 25.3.2; NSR-10 C.7.1.3) y el doblez con el
  diámetro del perfil. La norma no fija una fórmula de longitud de corte (como en D-147).
- **Extensión en NSR-10 (decisión de ingeniería del usuario, 2026-11-21):** C.7.1.3(c) pide 6db. C.7.1.4 pide gancho
  sísmico de 135° con 6db, pero no menos de 75 mm, en los estribos de confinamiento de C.21 en DMO y DES (texto aportado
  por el usuario). El usuario decide aplicar ese mínimo de 75 mm a todos los estribos de NSR-10, con cualquier nivel
  sísmico. Solo cambia el #3 (6db = 57 mm). Es más exigente que la norma fuera de DMO y DES y no la contradice.
- **Código:**
  - `detailing/schedule.py`: `stirrup_hook_length` (g) y `_stirrup_length` (L y A, B, C = b, h, g).
  - El gancho de 135° de una barra suelta sigue por el eje.
  - La memoria y `docs/formatos/` describen la convención.
- **Control:**
  - El oráculo independiente `derive_detailing.py` da g y L del estribo (#4 de 851 × 1550: g = 130, L = 5080).
  - `tests/test_detailing.py` los compara con la cartilla.
- **Diferencias:**
  - Cambian las longitudes, los pesos y la C de los estribos de la combinada y la T, y sus `.dli` y dibujos.
  - Los diseños de la combinada y la T eligen la misma solución que en HEAD; su costo sube de 0.1 a 0.3 %.
  - La memoria de todos los ejemplos con despiece cambia por el párrafo de la convención.

### D-161: sin gancho de 135° en las barras; estribo de una rama con la g del estribo; vocabulario del ACI 318-25

- **Fecha:** 2026-11-22
- **Decisiones del usuario:**
  - Las barras (mallas, band, pasadores, piel y capas de la viga) no llevan gancho de 135°. Se elimina la posibilidad:
    `hook135` en una barra es error de entrada.
  - En un estribo de una rama o un crosstie, cada gancho mide la g del estribo (D-160).
  - Desde ahora se distinguen stirrup, tie, hoop y crosstie según el ACI 318-25.
- **Vocabulario** (ACI 318-25, capítulo 2, y su nombre en el código y en la cartilla):

  | ACI 318-25 | Definición (resumen) | Aquí |
  |---|---|---|
  | stirrup | Refuerzo de cortante y torsión de un miembro; de una rama o en forma de L, U o rectángulo | `Stirrups`, "estribos" (cerrado, forma `E`) y "estribos de una rama" (`single_leg`) |
  | tie | Barra que encierra el refuerzo longitudinal (columnas); "ver también stirrup, hoop" | Sin implementar: llegará con las columnas |
  | hoop | Tie cerrado o continuo con ganchos sísmicos en los dos extremos | Sin implementar: confinamiento sísmico de vigas y columnas |
  | crosstie | Barra con gancho sísmico en un extremo y gancho de al menos 90° con 6db en el otro, que abraza barras longitudinales perimetrales | Sin implementar como pieza propia: llegará con los requisitos sísmicos. Su gancho medirá la g del estribo |

  NSR-10 usa "estribo", "estribo de confinamiento" y "gancho suplementario" (C.7.1.4). El código no usa `tie` para otra
  cosa (antes se llamaba así el estribo de una rama).
- **Hallazgo:** los estribos de ramas impares se despiezaban solo con sus estribos cerrados de dos ramas, y la rama
  impar faltaba en la cartilla. La T de NSR-10 de los ejemplos de iteración declara 3 ramas.
- **Regla:**
  - La rama impar es un estribo de una rama, con el alto exterior de los estribos y sus ganchos de cierre.
  - L = A + 2·g, con A a 10 mm y g = extensión + arco del doblez por el eje − 0.5·(D + 0.5·db), hacia arriba a 10 mm.
  - Forma `135-135` (`L-L` con ganchos de 90°).
- **DL-NET** (captura del usuario):
  - La pieza es la figura `g`. `4 g 3/8'' 0.5 f45/45` con h = 0.50 y g estándar 0.10 da L = 0.70 = h + 2g; `f45/45`, los
    dos ganchos a 135°.
  - Con la g declarada, DL-NET la escribe con un solo valor, como en el estribo cerrado: `4 g 3/8'' 0.5 G0.15 f45/45` da
    L = 0.80, y con G0.20, L = 0.90 (segunda captura del usuario). Se escribe `N  g  "barra"  h   G<g>   F45/45`.
  - Con ganchos de 90° va como barra con dos L iguales a g; DL-NET reconstruye el tramo como Ltotal − 2L.
- **Código:**
  - `model/reinforcement.BarEnd` sin `hook135`. Se quitan el desarrollo de `hook135` (`domain/development.py`) y su
    validación en barras (`domain/validation.py`).
  - `detailing/schedule.py`: `BarRun.single_leg` y `Piece.single_leg`; `hook_length` rechaza 135°.
  - `domain/footing/detailing._stirrup_runs` agrega el estribo de una rama. `io/dlnet.py`: `_single_leg_line`.
- **Control:**
  - Oráculo `derive_detailing.py`: estribo de una rama #3 de 642 mm, g = 110 y L = 870.
  - Pruebas del estribo de una rama, del rechazo de `hook135` en barras y de las líneas de DL-NET.
- **Diferencias:** ninguna en la huella. Ningún ejemplo congelado usa `hook135` en barras ni estribos de ramas impares.

### D-162: columnas por posición en la cartilla de un tipo y salidas sin restos de la corrida anterior

- **Fecha:** 2026-11-22
- **Problema:**
  - La cartilla de un tipo (D-159) tomaba el grupo y la nota de su primer elemento, que nombran sus columnas por su `id`
    (`columns[].id`; desde ETABS, la etiqueta del nudo). Por ejemplo, "band columna 150" en una ZCT que va también bajo
    otras columnas.
  - `run` no borraba los archivos de una corrida anterior: al pasar de un despiece por zapata a uno por tipo quedaban
    los SVG viejos.
- **Decisión del usuario** (las recomendaciones):
  - En un elemento con `typology`, el grupo y la nota nombran cada columna por su posición: "band columna 1", "band
    superior columna 2", "columna 1: empotramiento…". En la combinada y la T, en orden a lo largo de la viga (x), el mismo
    con que el tipo se traslada a cada par (D-157). En un cabezal, en el orden declarado. En la aislada, "columna 1".
    Sin `typology` sigue el `id` de la columna (con una sola columna, el del elemento).
  - `report` y `run` borran antes de escribir lo que generan en la carpeta de salida: los SVG, el modelo de dibujo, el
    DXF y el `.dli` del caso, la cartilla, la memoria y el resultado. No tocan `proyecto.json` ni otros archivos.
- **Código:** `domain/footing/detailing.column_labels` y `engine._clear_outputs`.
- **Control:** `tests/test_units.py` (rótulos del tipo, orden en la combinada, limpieza de la salida).
- **Diferencias:** cambian las notas y los grupos de la cartilla de los elementos con `typology`: los diseños por
  tipologías y las zapatas importadas de ETABS, que llevan `typology` desde D-159. Ningún cálculo cambia.

### D-163: zapata combinada y T invertida con dos o más columnas alineadas (fase A)

- **Fecha:** 2026-11-22
- **Problema:** la combinada rectangular y la T invertida admitían exactamente dos columnas. El usuario pidió más columnas,
  sin límite si no cuesta mucho más, y después las otras formas (fase B: trapecio y planta en T).
- **Decisión del usuario** (las recomendaciones):
  - N ≥ 2 columnas alineadas a lo largo de la viga, sin tope, en verificación, ETABS, diseño, despiece y dibujo. Los
    pares del diseño por tipologías (D-153, D-157) siguen siendo de dos columnas.
  - La presión del suelo sigue siendo la de Bellos y Bakas con la resultante de las N columnas: la base es rectangular.
  - Tramos de la viga: voladizo −X, los N − 1 tramos entre columnas vecinas y voladizo +X. Con dos columnas el tramo se
    sigue llamando "entre columnas"; con más, "entre columnas C1 y C2".
  - Franjas que se montan (punto 1): cada una llega hasta el punto medio entre las caras enfrentadas, para no contar dos
    veces la misma presión. Aplica también a dos columnas.
  - Perímetro común (punto 2): uno por cada grupo de columnas cuyos perímetros se traslapan, directamente o en cadena
    (C1 con C2 y C2 con C3: un solo perímetro, el rectángulo que contiene los tres). Es la extensión de D-086.
  - Aviso de dos direcciones (punto 3, D-091): si B ≥ ℓn de cualquier tramo interior; se reporta el más corto y en
    `resultado.json` se agrega `tramo` cuando hay más de dos columnas.
  - Diseño (punto 4): el ejemplo de prueba es de tres columnas y la rapidez queda en el punto ya abierto de la hoja de
    ruta. La base cubre todas las columnas y se ubica en su resultante. Es de gran altura si lo es el tramo interior más
    corto. En la T, el reparto del ala a tracción (ACI 24.3.4, NSR-10 C.10.6.6) usa el tramo que da el menor ancho.
- **Código:** `model/combined.py`, `model/design.py` y `model/template.py` (validación por pares vecinos);
  `combined_beam._regions`, `span_label` y `two_way_warning`; `combined_columns.strip_limits`, `punching_groups` y
  `_group_punching`; `inverted_t._tension_flange`; `design/footing/combined.placement_loads`, `_is_deep` y `width_for`.
- **Control:**
  - oráculos con casos nuevos: tres y cuatro columnas en `derive_combined_beam.py`, tres columnas separadas y tres
    juntas (perímetro común encadenado y franjas cortadas) en `derive_combined_columns.py`, tres columnas en
    `derive_combined_service.py` y en `derive_inverted_t.py`. El oráculo escribe aparte el corte de las franjas y los
    grupos encadenados;
  - pruebas de los tramos, los grupos, el corte de las franjas y la validación.
- **Diferencias:**
  - Oráculo "columnas-juntas" (dos columnas a 350 mm de cara a cara): sus franjas se montaban y ahora se cortan en el
    punto medio. La franja de C2 cuenta menos barras y su flexión pasa de CUMPLE a NO CUMPLE (φMn de 471.8 a
    404.7 kN·m con Mu ≈ 429 kN·m). La torsión de placa fuera de las franjas sube de 7.3 a 15.5 kN·m, porque el borde
    común queda en el punto medio.
  - Huella: cambia el texto de la memoria de las combinadas y las T (convenciones). Ningún resultado de los ejemplos
    congelados cambia, porque sus franjas no se montan.

### D-164: zapata combinada trapezoidal y en planta T o L, fase B de D-163

- **Fecha:** 2026-11-22
- **Problema:** la combinada solo admitía planta rectangular. Bellos y Bakas resuelven en forma cerrada solo el
  rectángulo (C-017).
- **Decisión del usuario:**
  - Presión (C-017): las mismas ecuaciones de equilibrio de Bellos y Bakas, resueltas con Newton sobre el polígono.
    El rectángulo conserva la forma cerrada.
  - Trapecio: puede ser asimétrico, con un lado recto (junto a un lindero).
  - Planta en T o en L (dos rectángulos de anchos distintos). El usuario declara la geometría y la ubicación de las columnas confirma si es de
    lindero, como en la rectangular.
  - Volcamiento respecto a cada lado del polígono, incluidos los oblicuos.
  - Despiece: una marca por cada longitud distinta de las barras de longitud variable.
  - Sin refuerzo adicional en la esquina entrante.
  - Aviso de dos direcciones (D-091): ℓn de cada tramo contra el mayor ancho dentro de ese tramo.
  - Coordenadas: ejes globales con `principal_direction`, como la combinada rectangular (D-094, D-101). Origen en el
    borde negativo a lo largo de la dirección principal, sobre la línea de referencia transversal del usuario; el
    centroide se calcula. Planta: `trapezoid` (largo y, en cada extremo, `low` y `high` transversales) o `stepped` (dos o
    más tramos, cada uno con su largo, `low` y `high`).
  - Punzonamiento: perímetro rectangular a d/2 de las caras de la columna; cada lado se recorta con el contorno de la
    planta y b0 suma los tramos que quedan dentro (el borde libre no cuenta), como hoy en la rectangular. αs por las
    esquinas del perímetro que quedan dentro de la planta: 4 → 40 (interior), 3 → 30 (un borde oblicuo corta una
    esquina: un lado menos), 2 → 30 (borde, un lado entero afuera), 1 → 20 (esquina). En el rectángulo da lo mismo que
    hoy. Los tramos siguen paralelos a x o y: γv y Jc con el código actual.
  - Viga longitudinal: ancho local B(x) y solo las barras x que pasan por la sección; mxy = T/B(x). Es la regla de la
    rectangular, donde B es constante y todas las barras x son continuas. El desarrollo de cada barra x, hasta su
    extremo real.
  - Franjas: voladizos desde las caras de la columna hasta los bordes locales, en el eje de la columna; si la franja
    cruza un escalón, con el ancho menor.
  - Sin estribos ni refuerzo superficial en planta no rectangular (`BLOCKED` si se declaran; pendiente en la hoja de
    ruta).
  - Pasiva del deslizamiento con el ancho proyectado de la planta normal a cada dirección.
  - Alcance: N ≥ 2 columnas, entrada desde ETABS en la verificación y sin T invertida trapezoidal (queda en la hoja de
    ruta). Primero la verificación; el diseño, el despiece y el dibujo, después.
- **Parte B1 (presión, `mechanics/`):** `soil_pressure.polygon_pressure(outline, P, ex, ey)`.
  - Con contacto total es la fórmula lineal con los momentos de área de la planta.
  - Si no, Newton cuyo jacobiano son los momentos de área de la parte en contacto, con paso amortiguado. Las ecuaciones
    son el gradiente de una función convexa, así que la solución es única.
  - `NoEquilibrium` si la resultante no cae dentro de la envolvente convexa de la planta.
  - `SoilPressure` gana `outline` y `vertices()`; `pmax` es la mayor presión en un vértice y `contact_fraction`
    divide por el área de la planta (en el rectángulo, lo mismo de antes). `polygon.moments`, `convex_hull` y
    `strictly_inside` son las piezas nuevas.
- **Control B1:**
  - Oráculo `derive_polygon_pressure.py`, independiente: piezas convexas en triángulos con la regla de los puntos
    medios y Newton con jacobiano por diferencias.
  - Planta trapecio simétrico, trapecio con lado recto, T y L, con seis excentricidades cada una (contacto total y
    parcial, uniaxial y biaxial).
  - El trapecio con la resultante sobre su eje se compara además con su forma cerrada (eje neutro paralelo a los lados
    paralelos, c por bisección).
  - En el rectángulo, la solución general es la de Bellos en las cinco regiones (400 casos al azar; 3000 al
    desarrollarla, error relativo máximo 6·10⁻¹²).
- **Diferencias B1:** ninguna. El rectángulo sigue por `footing_pressure`.
- **Parte B2 (verificación):**
  - Entrada: `plan` en `CombinedFooting` y en la plantilla de ETABS. `lx` y `ly` se calculan (la caja). Las columnas
    pasan del sistema de la planta al centroide y después se rotan como toda la zapata. `outline`, `x_range`, `y_range`
    y `across(x0, x1)` dan el contorno en ejes de la viga y los bordes locales; el área, las inercias, los módulos y el
    núcleo son los del polígono.
  - Geotecnia: `service.base_pressure`, presión por vértice (`p vertice i`) y contacto total o parcial; volcamiento por
    los lados de la envolvente convexa; el equilibrio mayorado sin razón e/l (la condición es la envolvente).
  - Estructural: `BeamCase` integra sobre la planta recortada en x' ≤ x, con B(x) en Wood-Armer. `member_at` da la
    sección de cada x (ancho local y barras que pasan). `strip_edges` da los bordes de las franjas. `plan_perimeter`
    recorta el perímetro con el contorno, sea convexo o no (`polygon.segment_inside` y `contains`), con αs por esquinas.
    `transferred_load` recorta el área crítica con la planta. El desarrollo de las barras x usa `bar_extent`; el de las
    barras y, los bordes locales. El aplastamiento usa los bordes más estrechos en el largo del tronco. Las mallas se
    centran en la caja de la planta.
  - Estribos y piel en planta no rectangular: `BLOCKED` ("Estribos y refuerzo superficial en planta no rectangular") y
    la viga se revisa sin ellos. T invertida con `plan`: entrada inválida. Despiece y dibujo: no se generan; la corrida
    lo avisa en las notas.
  - Memoria: la planta declarada, su caja y su centroide; la tabla de presiones por vértice; la planta de presiones con
    el polígono y el número de cada vértice.
- **Control B2:**
  - Oráculo `derive_combined_plan.py`: trapecio con lado recto y tres columnas (C3 junto al lado oblicuo, con una
    esquina del perímetro afuera), trapecio simétrico, planta en L y planta en T de tres tramos con una columna sobre el
    escalón.
  - Compara centroide y área, plano de presión, V, M y T de la viga en las caras y cada 700 mm, límites y bordes de las
    franjas con el momento en cada cara, b0 y lados descontados del punzonamiento, y el volcamiento que rige.
  - `tests/test_combined_plan.py`: la misma planta con la viga en la Y global (reflejada en t, con las cargas
    reflejadas) da las mismas verificaciones; además, el rechazo de `lx`/`ly` con `plan`, la columna fuera de la planta y
    los estribos `BLOCKED`.
- **Diferencias B2:** ninguna en las combinadas rectangulares (la huella no cambia).
- **Parte B3 (despiece, dibujo y ejemplos), decisiones del usuario:**
  - Desarrollo de las barras x (opción A): la regla de la barra más corta hacía fallar casi todo trapecio (en el ejemplo,
    259 mm disponibles frente a 833 mm). Desde la sección de mayor momento cuentan solo las barras que alcanzan a
    desarrollarse hasta el extremo real de su tramo (con su ld sin la reducción por exceso de acero, `developed`). Deben
    bastar para el As requerido de esa sección; si no, la revisión no cumple. La flexión de las demás secciones cuenta,
    como en la rectangular, las barras que pasan.
  - Se mantiene una marca por cada longitud distinta: en el trapecio la cartilla queda larga (127 filas en el ejemplo).
- **Código B3:**
  - Despiece: `detailing.plan_chords` y `_plan_runs`, de borde a borde menos el recubrimiento, como en D-141. Una barra
    que cruza un tramo angosto entre dos anchos queda en dos.
  - Dibujo: el contorno real, el recubrimiento con `polygon.inset`, las cotas de `_plan_dimensions`, el alzado con el
    largo real, los cortes con el ancho local y la línea de reparto dentro del tramo de la barra.
  - La planta de localización todavía no ubica estas zapatas.
- **Ejemplos:** `zapata_combinada_trapecio.json`, `zapata_combinada_planta_l.json` y `zapata_combinada_planta_t.json`
  (este con la viga en la Y global), en los dos perfiles y en `pruebas/`, con su huella. Cumplen y generan la memoria, la
  cartilla, el `.dli`, el DXF (sin errores en la auditoría de ezdxf) y los SVG.

### D-165: más rapidez en el diseño de las combinadas y en la memoria PDF

- **Fecha:** 2026-11-22
- **Pedido del usuario:** punto 6 de la hoja de ruta, empezando por la rapidez de la búsqueda de cada combinada (6.2).
  Para la curva costo–N con combinadas (6.1), el usuario eligió la opción a: N es el número de tipos de aisladas y las
  combinadas suman su costo con su `combined_typologies` declarado.
- **Diagnóstico:** durante la búsqueda, una misma geometría (planta, espesor, posición) se verifica muchas veces, una por
  candidata de refuerzo. La presión del suelo, los casos de la viga, su cuerpo libre, los máximos de las aletas de la T y
  el barrido del momento negativo de las franjas no dependen del refuerzo.
- **Cambios (sin cambiar resultados):**
  - `CombinedFooting.geometry_key` es todo lo que fija la presión y la viga, sin el refuerzo. `outline`, `x_range` y
    `y_range` se calculan una vez por zapata.
  - `loads.remembered` es una memoria acotada por proceso (256 entradas). La usan `combined_factored_cases` (por
    geometría y suelo), `beam_case` (por geometría, suelo y presión del caso), `Flanges.governing` (por geometría,
    presión, d y tipo) y el barrido del momento negativo de las franjas.
  - `BeamCase.memo` guarda el cuerpo libre de cada x: V, M y T de la misma x lo comparten.
  - PDF (`reporting/pdf.py`): los anchos de texto y los renglones de cada celda se miden una vez por fuente y texto, y la
    altura de cada fila de tabla se calcula una vez, no dos.
- **Medición** (mismos resultados que HEAD: `resumen.json`, `proyecto.json`, `resultado.json`, memoria, cartilla, SVG y
  `.dli` iguales; el PDF igual salvo la fecha de creación y su identificador):

  | Ejemplo | Antes | Ahora |
  | --- | --- | --- |
  | `diseno_combinada` (1 proceso) | 15.3 s | 11.0 s |
  | `diseno_t_invertida` (1 proceso) | 31.9 s | 14.1 s |
  | `diseno_combinada` (32 procesos) | 8.1 s | 6.3 s |
  | `diseno_t_invertida` (32 procesos) | 16.3 s | 8.0 s |
  | `diseno_tipologias_etabs` de `pruebas/` (32 procesos) | 14.4 s | 10.4 s |
  | `diseno_tipologias_etabs` de tres pares y 67 aisladas (32 procesos) | 237 s | 222 s |
  | Memoria del proyecto diseñado de tres pares (70 zapatas) | 23.2 s | 16.9 s |

- **Hallazgo:** en el diseño de tres pares las combinadas ya no fijan el tiempo: sus búsquedas toman unos 30 s (pares
  7 s, grupos 23 s, medidos con el perfilador). El resto es la búsqueda de las tipologías aisladas (unos 99 s) y la
  escritura de la memoria.
- **Control:** la suite (1548 pruebas) y la huella sin cambios; la suite baja de unos 105 s a 79 s.
- **Curva costo–N con combinadas (6.1):**
  - Los pares se declaran como en el diseño por tipologías (`combined_footings`, o `combined_pairs` desde ETABS); la
    curva no decide qué columnas van en combinada.
  - `mixed.combined_part` diseña las combinadas una vez: pares, costo por f'c y tipos. La usan `design_with_pairs` y la
    curva. `typology_curve(..., extra)` suma ese costo en el f'c de cada punto; `CurvePoint.total` es la cimentación.
  - La salida separa `isolated_cost` y `combined_cost` (JSON, CSV y memoria).
  - La plantilla de ETABS acepta `curve` (`run` la corre como `etabs_curve`: importa y corre la curva).
  - Dos ejemplos desde ETABS, por pedido del usuario, en los dos perfiles y en `pruebas/`; como toda curva, no entran en
    la huella:
    - `curva_tipologias_aisladas_etabs.json`: todos los nudos en zapatas aisladas (`columns`);
    - `curva_tipologias_combinadas_etabs.json`: los nudos de las aisladas en `columns` y los de cada par en
      `combined_pairs`, con el tipo de combinada declarado en `combined_design.shape`.
    En `tipologias/` usan los Excel de `examples/etabs/zapatas/` (N = 4 a 8) y en `pruebas/` los 6 apoyos de pruebas
    (N = 1 a 4).
  - Tipo de combinada (pedido del usuario): `combined_design.shape` admite además `trapezoid` y `stepped` (D-164) para
    declararlos desde ya. Su diseño no existe: `combined_part` responde "no implementado" antes de diseñar, y
    `design_for_fc` también si se llega por otra vía.
  - Prueba: el punto N = 2 de la curva cuesta lo mismo que el diseño por tipologías con N = 2 (aisladas 36 454 589.61
    más combinada 19 317 402.21 = 55 771 991.82 en la copia de `pruebas/` del ACI).

### D-166: dibujo completo del cabezal, campos L en los alzados y capas del concreto

- **Fecha:** 2026-11-23
- **Pedido del usuario:**
  - El dibujo del cabezal que faltaba en la hoja de ruta: cotas de los pilotes, cuadro de pilotes, empotramiento y
    recubrimiento inferior en los cortes, cotas de los recortes y pilotes en la planta de localización.
  - Guiarse por el plano de despiece de cabezales de referencia (`references/Despiece de cabezales.dxf`, local) en cómo
    se muestran y acotan los pilotes, sin cambiar la presentación del refuerzo, que sigue igual a la de las zapatas
    (D-158). No dibujar el refuerzo de los pilotes.
  - En los alzados de zapatas y cabezales, el campo L ligado a la polilínea, como en las plantas.
  - Una capa `ZAPATA` para el contorno del concreto de las zapatas (aislada y variantes de la combinada) y otra para los
    cabezales; hasta ahora iban en la capa `0`.
- **Hallazgos en la referencia:**
  - Pilotes a trazos con una marca en el centro; cota de diámetro (`Ø.50`, DIMENSION de diámetro) en un pilote.
  - Cadenas de los centros (`.50 1.25 .50`) y de los bordes de los pilotes (`.25 .50 .75 .50 .25`); cotas del eje de la
    columna al centro de los pilotes (`.625`).
  - El corte pasa por una fila de pilotes y los muestra bajo el cabezal con corte ondulado, con las dos cadenas dentro
    de la franja de los pilotes, y acota el recubrimiento `.075`.
  - Sus rótulos de alzado (MULTILEADER) llevan el campo como el MTEXT de la planta: `ACAD_FIELD/TEXT` con un hijo
    `AcObjProp .Length`. En el plano de zapatas los 24 apuntan a la misma polilínea, un error de copia.
  - No trae cuadro de pilotes ni cabezales con recortes.
- **Decisiones del usuario (consulta del 2026-11-23):**
  1. Los cortes siguen por las columnas (arranque y pasadores, como las zapatas) y los pilotes de esa dirección se ven
     en proyección bajo el cabezal, con el empotramiento a trazos dentro del concreto.
  2. Cuadro de pilotes con nombre, x, y (respecto al centroide del cabezal), sección y empotramiento, en el DXF, el SVG
     y la memoria.
  3. Pilotes a trazos en todas las plantas, con nombre solo en la de geometría.
- **Capas (fase 0):** `ZAPATA` y `CABEZAL` en el modelo de dibujo y en la plantilla, regenerada con
  `tools/make_dxf_template.py` (la única diferencia con la anterior son esas dos capas). La capa `0` queda para las
  columnas y sus arranques.
- **Campos L en los alzados (fase 1):**
  - El ligado pasa de índices dentro de la vista (`Text.fields`) a marcas: `Polyline.mark` se llena cuando la polilínea
    mide la longitud de corte de su marca (`measured_mark`), y `Text.marks` y `Leader.marks` llevan la marca de cada L.
  - El DXF liga los campos al terminar cada elemento: a la polilínea de la misma vista o, para las barras cortadas de
    un corte, a la de la planta.
  - Las barras paralelas al corte y los pasadores se dibujan ahora con la A de la cartilla, como en planta, para que
    midan la longitud de corte. Antes usaban el tramo exacto, hasta 1 cm distinto por el redondeo de D-147.
  - Quedan con texto fijo las barras empalmadas y los estribos.
- **Cabezal (fases 2 a 5):** lo descrito en [cabezales.md](formatos/cabezales.md#dibujo-d-138-d-166).
  - Ajuste del usuario (2026-11-23): en una sola planta de geometría la cadena de los centros de los pilotes y la de sus
    bordes se montaban. Se parte en dos plantas: a bordes (caras de columnas, bordes de pilotes, diámetro y recortes) y
    a ejes (ejes de columnas, centros de pilotes y cotas del eje de la columna a los pilotes).
  - El modelo de dibujo suma `Circle.dashed` y `Dimension.kind` (`diameter`, que el DXF escribe como DIMENSION de
    diámetro con `%%c` y el SVG como línea con flechas).
  - El prefijo es `Ø` (Latin-1), porque la memoria PDF usa las fuentes base, que no tienen `∅` ni `□`; el pilote
    cuadrado se escribe `.40x.40`.
  - `section_view` baja la cadena de las zonas, el largo total y los rótulos inferiores por debajo de lo que se dibuja
    bajo la base. En las zapatas no hay nada debajo y no cambian.
  - `footing_views` conserva su firma y el cabezal entra por `isolated_views` con su capa y los pilotes de cada corte.
- **Diferencias:**
  - Ningún cálculo cambia; los `resultado.json` son iguales.
  - Cambian los `drawing.json`:
    - de zapatas y cabezales, por la capa, las marcas y las barras de los cortes;
    - de los cabezales, además, por los pilotes, las cotas y el cuadro.
  - Cambia la memoria de los cabezales por la figura del cuadro de pilotes.
- **Riesgos:**
  - El campo en el MULTILEADER se escribe a mano, como el del MTEXT; ezdxf lo lee sin errores de auditoría, pero no se
    probó en AutoCAD.
  - En los cabezales con recortes, las plantas del refuerzo siguen cargadas (una marca por longitud). No se tocó, por
    el pedido de no cambiar la presentación del refuerzo.
- **Control** (`tests/test_drawing.py`):
  - capas del contorno en zapatas, combinadas, trapecio, T y cabezal;
  - cada rótulo de planta y de corte ligado a una polilínea que mide su L;
  - campos en MTEXT y MULTILEADER en el DXF de zapatas y cabezales;
  - pilotes en las plantas, la cota de diámetro y las cadenas;
  - cotas de los recortes y recubrimiento corrido;
  - pilotes en los cortes, el empotramiento y el recubrimiento inferior, con las cotas de abajo debajo de los pilotes;
  - cuadro de pilotes;
  - planta de localización con el contorno recortado y los pilotes.

### D-167: T invertida con zarpa trapezoidal o en planta T/L (pendiente de D-164)

- **Fecha:** 2026-11-24
- **Decisiones del usuario** (las recomendaciones):
  - La zarpa con planta trapezoidal o en T/L y el alma de ancho constante a todo lo largo.
  - `beam.axis`: la coordenada t del eje del alma en el sistema de la planta; sin ella, el centroide. Se valida que las
    columnas quepan en el alma y el alma en la planta en todo su largo.
  - Aletas: voladizos de las caras del alma a los bordes locales en cada x, en la x que gobierna. Ala efectiva: la regla
    del perfil (ACI 6.3.2.2, NSR-10 C.8.12.4) sin pasar del ancho local, centrada en el alma, en cada sección.
  - Alcance: verificación, despiece, dibujo y ejemplos; el diseño de las formas no rectangulares sigue pendiente.
- **Código:**
  - `CombinedFooting.web_axis` y `web_faces`.
  - El peso del alma va en (centro del largo, eje del alma): da momento en la resultante (`combined_resultant`) y
    torsión en la viga (`BeamCase.line_y`) si el alma no está en el centroide.
  - `flange_width(..., at)` limita el ala con el ancho local. `_t_beam_member` arma la sección de cada x. `Flanges` mide
    las aletas hasta los bordes locales y guarda su largo; el desarrollo de las barras y usa el de la x donde rige el
    momento. El aplastamiento toma la columna respecto al centro del alma. El ala a tracción se mide desde el eje del alma.
  - Despiece: las barras de la viga y los estribos centrados en el largo real y en el eje del alma; la malla de la zarpa
    de borde a borde (D-164). Dibujo: las caras del alma, el corte en T con los bordes locales y el alzado por el eje.
  - El desarrollo de la opción A (D-164) no compara el As requerido en la T: su sección es una T y su flexión ya se
    revisa con ella.
- **Error corregido (anterior, D-114):** con la capa inferior de la viga declarada solo con sus barras, el despiece y el
  dibujo las ponían dentro del alma (separación de 26 mm en el ejemplo), aunque el cálculo las reparte en el ancho
  cubierto. Ahora `_t_runs` usa `spread_bottom_layer`, como el cálculo. Los ejemplos anteriores declaran posiciones
  explícitas y no cambian.
- **Control:**
  - Oráculo `derive_combined_plan.py`, caso "t-invertida-trapecio": trapecio con el lado −y recto y el alma en t = 0, fuera
    del centroide. Compara el peso del alma en la resultante, el plano de presión, V, M y T de la viga (con la torsión
    del alma), el momento de cada aleta en la cara del alma en varias x y el volcamiento.
  - La misma T con la viga en la Y global da las mismas verificaciones.
  - Las T rectangulares no cambian (la huella de sus ejemplos es la misma; la salida omite `axis` si no se declara).
- **Ejemplo:** `zapata_t_invertida_trapecio.json` en `t_invertida/` y `pruebas/`, en los dos perfiles: zarpa de 9.0 m de
  3.6 a 2.6 m, alma de 1.0 × 1.7 m con `beam.axis` = 0 y la capa inferior declarada solo con sus barras. Cumple y genera
  la memoria, la cartilla, el `.dli`, el DXF (sin errores en ezdxf) y los SVG.
- **Estribos y refuerzo superficial en la combinada trapezoidal o en planta T/L** (decisiones del usuario, dudas 1 a 3):
  - Cada estribo cerrado mide el ancho local en su abscisa, con las ramas declaradas; la viga revisa el cortante con
    ellos en el ancho local de cada sección (se quita el `BLOCKED` de D-164).
  - Una marca por cada medida distinta, "porque son distintos y se deben pedir diferente; de lo contrario no se pueden
    armar" (`_plan_stirrup_runs`: los estribos de la misma medida van juntos).
  - La piel va por cada cara larga con su largo real, inclinada en el trapecio; las caras de los escalones no llevan
    (`_plan_skin_runs`). `Placement.slope` dibuja la barra inclinada en su y en cada corte.
  - Dibujo: en cada corte, solo el grupo de estribos más cercano, con su rótulo (antes, todos los anchos).
  - Prueba: los estribos miden el ancho local en cada abscisa y hay varias medidas; la piel tiene el largo de cada cara
    larga. Ejemplo `zapata_combinada_trapecio_estribos.json` en `combinada/` y `pruebas/`, en los dos perfiles (h = 1.0 m,
    estribos #4 de 4 ramas c/250, piel #4 c/150): cumple y genera memoria, cartilla, `.dli`, DXF (sin errores) y SVG.

### D-168: los Unique Name de las zapatas aisladas de ETABS van en la columna

- **Fecha:** 2026-11-24
- **Pedido del usuario:** en la plantilla de verificación de zapatas aisladas desde ETABS, `etabs_unique_names` va dentro
  de `column`, como en la zapata combinada (cada columna con su `etabs_unique_name`).
- **Cambio de formato, sin respaldo del anterior:** `footings[].column.etabs_unique_names` (`TemplateFootingColumn`). La
  lista al nivel de la zapata se rechaza diciendo dónde va. El importador lee los nudos de la columna y no los pasa al
  proyecto.
- **Ejemplos:** los cuatro `zapata_centrica_etabs.json` de `aislada/` (los dos perfiles y su copia de `pruebas/`, cambio
  registrado aquí). Las salidas son las mismas: la huella no cambia. El ejemplo ya daba FAIL con el formato anterior
  (datos supuestos).
- **Consulta del usuario sobre `loads_source` en la aislada:** no existe porque el tipo de zapata agrupa muchos nudos y
  sus cargas salen siempre de los Excel (D-055); `loads_source` es de la combinada (D-084), donde cada columna es una.
  El usuario propuso uniformar la fuente de cargas en todas las plantillas (un solo `loads_source` y validador, con
  `loads_overrides` previsto en la aislada); tras el inventario decidió no implementarlo.

### D-169: diseño de la combinada trapezoidal y en planta T, L o I; formas permitidas (`shapes`)

- **Fecha:** 2026-11-24
- **Decisiones del usuario:**
  - Largos: el mínimo que cubre las columnas y los siguientes, y gana el de menor costo, como en la rectangular.
  - T/L: varias posiciones del límite entre tramos y gana la de menor costo.
  - Lo demás, las recomendaciones:
    - los anchos ponen el centroide de la planta en la resultante, con el área que pide el suelo;
    - la forma es simétrica y se corre dentro de los linderos;
    - el proyecto diseñado declara la planta en `plan`, con t = 0 en la resultante transversal;
    - funciona dentro de las tipologías y de la curva.
  - También la planta en I (pregunta del usuario): dos límites, el tramo central más angosto.
  - Elección de la forma (opción B): `combined_design.shapes` es la lista de formas permitidas; el diseño busca cada una
    y se queda con la de menor costo. `stepped` prueba la T/L y la I. `shapes` reemplaza a `shape`, sin las dos claves.
- **Anchos:**
  - Trapecio: A = L·(B1 + B2)/2 y x̄ = L·(B1 + 2B2)/(3·(B1 + B2)).
  - Dos tramos con el límite en s: A = b1·s + b2·(L − s) y A·x̄ = b1·s²/2 + b2·(L − s)·(L + s)/2.
  - I: el tramo central con el ancho que cubre las columnas; los extremos, de las mismas dos condiciones. Sin I si un
    extremo no queda más ancho que el centro.
  - Cada ancho cubre las columnas, al paso de la planta, hasta `plan_max`. El ancho medio empieza en el del suelo
    (ΣP/qa/L) y crece de a un paso hasta que pasan la revisión geotécnica y el refuerzo.
- **Posiciones de los límites:** T/L al 25, 50 y 75 % de la luz libre entre las columnas extremas; I al 20 y 35 % desde
  cada una. Al paso de la planta.
- **Linderos:** la planta es simétrica respecto a su eje, que se corre lo mínimo para quedar dentro de los linderos
  transversales (D-154). Si aun así cruza uno, ese lado queda recto en él. El primer intento, con el lado recto por
  extremo, corría el centroide y daba anchos de 9.4 m.
- **Código:**
  - `design/footing/combined.py`: `_plan_sized`, `_plan_geometry`, `plan_widths`. Poda por el costo del concreto solo,
    como en el espesor (D-136).
  - `design_tasks` reparte cada forma como una búsqueda aparte entre los procesos y se queda la de menor costo
    (`_cheapest`); con una sola forma, igual que antes.
  - El resumen agrega `shape` y `plan`, y cada f'c su `shape`.
  - `model/design.py`: `shapes` (lista no vacía, sin repetidos). El campo `shape` se rechaza diciendo que se reemplazó.
    Los campos de la T se exigen si `inverted_t` está en `shapes`.
  - Se quita la respuesta "no implementado" de D-165 en el diseño, las tipologías y la curva.
- **Control:**
  - Oráculo `derive_plan_widths.py` (`tests/oracles/mechanics/plan_widths.json`). Plantea ∫dA = A y ∫x dA = A·x̄ como
    sistema lineal con las integrales de cada pieza (trapecio como dos triángulos, tramos como rectángulos), sin las
    fórmulas cerradas. Casos: trapecio, trapecio muy inclinado, dos tramos, dos tramos con el límite cerca de un
    extremo, e I.
  - Pruebas: la I sin extremos más anchos no existe; con varias formas gana la de menor costo y, sin solución, salen
    los motivos de cada forma.
- **Ejemplos:**
  - `diseno_combinada_formas.json` en `combinada/` y `pruebas/`, en los dos perfiles: el de `diseno_combinada.json`
    con f'c = 21 MPa y `shapes` = rectangular, trapezoid y stepped. En NSR-10 gana la planta en T o L (3.9 m de 1.7 m
    y 2.5 m de 1.8 m, h = 700 mm). Costo 10.54 millones, frente a 10.56 del trapecio y 10.93 de la rectangular. Cumple.
  - `shape` → `shapes` en los ejemplos de la T invertida y de la curva de tipologías (carpeta y `pruebas/`, cambio de
    formato registrado aquí). Sus salidas no cambian.
  - Verificación (D-164): el `zapata_combinada_planta_t.json` anterior era una I (tres tramos). Pasa a llamarse
    `zapata_combinada_planta_i.json` (ZCI1). Se agrega una T real de dos tramos (2.6 m bajo C1 y 2.0 m bajo C2, ZCT2).
- **Tiempo:** cada planta escalonada cuesta lo de un trapecio, unas cinco veces la rectangular. El ejemplo usa un solo
  f'c.
- **Pendiente:** el diseño de la T invertida con zarpa no rectangular (D-167) y la ubicación de estas formas en la planta
  de localización. Resueltos en D-170.

### D-170: combinadas no rectangulares en la planta de localización y diseño de la T invertida no rectangular

- **Fecha:** 2026-11-25
- **Pedido del usuario:** cerrar las combinadas no rectangulares (opción A): su ubicación en la planta de localización y
  el diseño de la T invertida trapezoidal o escalonada, que D-169 dejó pendientes.
- **Decisiones del usuario (consulta del 2026-11-25, las recomendaciones):**
  1. Formas nuevas en `combined_design.shapes`: `inverted_t_trapezoid` e `inverted_t_stepped`. Cada una es su propia
     búsqueda y el diseño se queda con la más barata de las permitidas. Los límites del alma (`web_*`, `beam_h_*`) se
     exigen si hay alguna forma con alma.
  2. El eje del alma va sobre la línea de las columnas, que quedan dentro de ella; la planta sigue a la resultante y el
     alma puede quedar excéntrica, como verifica D-167.
  3. La separación mínima entre zapatas vecinas (D-156) se mide entre los contornos reales.
  4. En el cuadro de tipologías, la forma, el largo, los anchos y h (`trapecio 6.00 x 1.80-3.00 x 0.80`); con alma,
     además la viga.
- **Planta de localización:**
  - `Footprint` lleva el contorno en ejes globales: el rectángulo, el recortado del cabezal (`PileCap.outline`) o la
    planta de la combinada (`CombinedFooting.outline`, origen en el centroide, girado si la viga va en la Y global).
    Cada zapata se dibuja con su contorno.
  - `mechanics/polygon.separation`: distancia mínima entre los bordes de dos polígonos simples (convexos o no). Hay
    traslapo si un vértice o el punto medio de un lado de uno queda en el interior del otro, o si dos lados se cruzan;
    entonces el valor es negativo, el menor traslapo de las cajas en un eje. En dos rectángulos alineados con los ejes
    da lo mismo que la fórmula anterior, así que las salidas existentes no cambian.
  - Corrección de paso: `combined_footprint` suponía dos columnas y fallaba con tres o más (D-163). La diferencia entre
    columnas es ahora la mayor distancia entre los centros que da cada una.
  - El motor ya no excluye las combinadas no rectangulares de la planta de localización ni del aviso de vecinas.
  - Cuadro de tipologías: en la T invertida rectangular, las dimensiones pasan de `lx x ly x alto total` a
    `lx x ly x h; viga b x h`, como en la no rectangular.
- **Diseño de la T invertida no rectangular:**
  - `_at_beam_height` recorre el alto de la viga, la zarpa y el alma como en la T rectangular (D-113). Con planta,
    cada zarpa y alma se dimensionan con `_plan_sized` (D-169), que recibe el alma.
  - `_plan_geometry` no deja ningún ancho por debajo del alma más el recubrimiento a cada lado. La planta que no
    contiene el alma se descarta por la validación de D-167.
  - `web_minimum` cubre las columnas respecto a su línea (en la rectangular, respecto a la resultante transversal, como
    antes).
  - El proyecto diseñado declara `plan` y `beam.axis` (la línea de las columnas en el sistema de la planta, t desde la
    resultante transversal). La descripción dice la forma ("en T invertida en planta T o L con viga de … sobre la línea
    de las columnas").
- **Ejemplo:** `diseno_t_invertida_formas.json` en `t_invertida/` de los dos perfiles y en `pruebas/`. Usa los datos
  de `diseno_t_invertida.json` con el lindero de C1 de `diseno_combinada_formas.json` y `shapes` con las tres formas con
  alma. En NSR-10 elige la T invertida en planta T/L: 6.1 m con tramos de 1.4 y 1.9 m, alma de 800 × 1000 mm, zarpa
  de 300 mm, f'c = 21 MPa; costo 8.05 millones; PASS. Tarda unos 50 s con los dos f'c.
- **Control:**
  - `tests/test_typology_combined.py`: la separación entre contornos (la muesca de una L, una esquina, un traslapo);
  - `tests/test_drawing.py`: trapecio, L e I ubicados en la planta de localización con su contorno real y su texto en
    el cuadro;
  - `tests/test_combined_design.py`:
    - los límites del alma exigidos;
    - las dos formas con alma con solución, el alma sobre la línea de las columnas y las columnas dentro de ella;
    - la zapata diseñada aprueba todas las revisiones de D-167, verificadas aparte con `combined_footing_checks`.
  - El reparto de anchos sigue cubierto por el oráculo de D-169 (`derive_plan_widths.py`) y la T no rectangular por el
    de D-167.
- **Diferencias:**
  - Ningún cálculo de verificación cambia.
  - Cambia el texto del cuadro de tipologías de la T rectangular ubicada.
  - Se suma el ejemplo nuevo a la huella.

### D-171: medición por etapas y rapidez del diseño por tipologías sin cambiar resultados

- **Fecha:** 2026-11-25
- **Pedido del usuario:** bajar los tiempos del diseño por tipologías (opción C de la hoja de ruta) y completar
  `--profile` con las etapas de las combinadas, **sin perder la capacidad de encontrar la mejor opción** en el diseño por
  tipologías y en la curva costo–N.
- **Criterio:** solo cambios que dejan los resultados idénticos (la huella sin regenerar es el control). Una mejora que
  cambie un número, o que pode candidatos, se consulta antes.
- **Medición (fase 1):**
  - `profiling.stage_times` cronometra, mientras dura un bloque, las funciones de cada etapa en el proceso principal
    (llamadas y tiempo de pared) y las restaura al salir.
  - `design-footings --profile` corre ahora el mismo diseño que sin el flag (antes medía solo las aisladas e ignoraba
    los pares) y agrega `stages`.
  - `run --profile` escribe `medicion.json` con todas las etapas de la corrida (importación, diseño, verificación,
    despiece, dibujo, memoria TXT y PDF, `.dli`).
- **Lo que mostró** (`diseno_tipologias_etabs`, 67 aisladas, N = 6, tres f'c, tres pares en un tipo; 16 procesos; 574 s):
  - la búsqueda de las aisladas, 462 s; dentro de ella, los rediseños con barrido de los grupos que propone el MILP
    (tareas `refine`), unos 375 s de pared y unos 1 700 a 2 200 s de CPU por f'c;
  - los tipos de los grupos de pares, 74 s;
  - la memoria PDF, 21 s;
  - el costeo de los pares columna–candidato, 26 s en serie: `milp_iter` recalculaba la matriz completa en cada
    iteración aunque el catálogo solo crece.
- **Cambios (fase 2):**
  1. **Registro de costos:** `_Catalog.costs` guarda el costo de cada par (columna, candidato) y `_pair_costs` lo reusa.
     Cada par se costea una vez en todas las iteraciones y en todos los N de la curva, que conserva el catálogo.
  2. **Pares nuevos en los procesos:** la tarea `cost` (`_cost_new_pairs`) costea en el pool solo los pares que aún no
     tienen costo. Es el mismo `column_cost`.
  3. **Cota por planta en `design_group`** (`_plan_floor`): si la cota de una planta con su espesor inicial supera el
     mejor costo por más de una tolerancia relativa (1e-6), su búsqueda se salta y la planta cuenta como explorada.
     - El reemplazo exige un costo estrictamente menor y con empate no se salta, así que una planta saltada nunca habría
       ganado y se exploran las mismas plantas; la tolerancia evita que un redondeo en el último decimal descarte un
       empate.
     - La cota se usa para todos los espesores desde el inicial, así que solo suma términos que crecen con h: el concreto,
       la malla inferior mínima (cuantía·ancho·h, la misma de `footing_rules`) y los pasadores mínimos.
     - No suma la malla superior obligatoria de la cota de D-076: lo es solo si hay momento negativo con ese espesor, y
       no se puede garantizar que siga siéndolo al crecer h. En el modelo el momento negativo no bajó con h en ningún
       caso probado (con contacto total el peso nuevo y la presión se compensan; con contacto parcial crece), pero la
       cota no depende de eso.
  4. **Corrección de la cota de D-076 (`_lower_bound`), término de los pasadores.** Tomaba el largo h − recubrimiento.
     - El largo que se costea con la cartilla es empotramiento + pedestal + empalme a compresión, con empotramiento =
       h − recubrimiento − db_x − db_y. Ese cálculo está bien y no cambia.
     - Si el perfil no define el empalme a compresión y el pie es recto, ese largo es solo el empotramiento, menor que
       h − recubrimiento, y la cota dejaba de ser un límite inferior.
     - La cota toma ahora h − recubrimiento − 2·db_máx (los dos diámetros mayores de las mallas permitidas), que no pasa
       del empotramiento en ninguna solución y sigue creciendo con h. Vale para las dos cotas (función común
       `_floor_steel`).
     - Solo puede podar menos, nunca de más. Ningún ejemplo cambia (huella sin regenerar).
- **Resultado** (mismo ejemplo, este PC, 16 procesos), con `proyecto.json`, `resultado.json`, `memoria.txt` y
  `cartilla.csv` idénticos:

  | Etapa | Antes (s) | Después (s) |
  | --- | --- | --- |
  | Aisladas: búsqueda de los tipos | 461.9 | 338.6 |
  | — costeo columna–candidato | 25.9 (serie) | 4.1 (procesos) |
  | — refinado de los grupos | 5.7 | 1.6 |
  | Combinadas: diseño de cada par | 12.6 | 12.5 |
  | Combinadas: tipos de los grupos | 73.5 | 72.5 |
  | Memoria PDF | 21.3 | 20.8 |
  | **Total** | **573.7** | **448.4 (−22 %)** |

  - Solo cambia el tiempo de las iteraciones guardado en el resumen del diseño.
  - Con la primera versión de la cota por planta, que sumaba la malla superior obligatoria, el total era 343 s. La
    diferencia es el precio de la cota rigurosa.
- **Lo que queda** (el usuario decidió el 2026-11-25 no seguir por ahora con la rapidez del diseño por tipologías y
  quitarlo de la hoja de ruta; queda aquí como registro):
  - los rediseños con barrido de los grupos (tareas `refine`), los tipos de combinadas (~72 s), el catálogo inicial
    (~48 s) y la memoria PDF (~21 s);
  - el área requerida por raíces (`required_area`) ya está guardada en memoria (D-124) y sus llamadas restantes son
    distintas; la fórmula cerrada del bloque cambiaría los últimos decimales y se consulta antes.
- **Control:**
  - la huella sin regenerar y la suite completa;
  - `tests/test_footing_design.py`:
    - `stage_times` cuenta y restaura;
    - un par costeado no se vuelve a costear y da el mismo costo;
    - `run --profile` escribe las etapas sin cambiar las salidas;
    - en las cuatro primeras plantas de dos columnas del ejemplo de tipologías de los dos perfiles, y en todos sus
      espesores, la cota por planta y la de D-076 no pasan del costo de ninguna solución, y la cota crece con h;
    - la cota por planta no pide los momentos negativos;
    - la parte de los pasadores de la cota no pasa del empotramiento.
  - las pruebas de la medición existentes y la equivalencia del diseño en uno y varios procesos.

### D-172: alertas de tipologías atípicas en el diseño por tipologías

- **Fecha:** 2026-11-25
- **Pedido del usuario:** algunas zapatas, aun céntricas, crecen mucho por el momento de volcamiento, y al agrupar
  por tipologías salen tipologías muy grandes para pocas columnas. Tomar el resultado de la corrida del diseño por
  tipologías y, con unas métricas, reportar y alertar en la memoria qué tipologías parecen atípicas.
- **Alcance (decisión del usuario):**
  - solo el diseño por tipologías de zapatas; no la curva costo–N, la combinada suelta ni los cabezales;
  - solo alerta: no cambia el diseño ni vuelve a diseñar. La solución la decide el analista en el `.json`: declarar las
    columnas en `combined_pairs` (D-153) o quitarlas con `exclude_unique_names` (D-111) y tratarlas aparte;
  - sin alternativas calculadas (costo sin momento, zapata rectangular, vecinas, combinada del par ni costo de la viga
    centradora), y sin fase posterior para ellas en la hoja de ruta.
- **Configuración:** sección opcional `typology_alerts`, con claves en inglés como el resto de la entrada (decisión del
  usuario): `fa_threshold`, `eccentricity_threshold`, `min_relative_p`, `tukey_k`, `z_threshold`,
  `small_typology_max_columns`, `min_typologies_for_statistics` y `pareto_fraction`, todos obligatorios y validados.
  - Sin la sección no se calcula nada y ninguna salida cambia; el importador de ETABS la pasa al proyecto de diseño solo
    si se declara.
  - Con `curve` es error: la curva no entrega un diseño elegido sobre el cual alertar.
- **Métricas** (`design/footing/alerts.py`):
  - Lee las tipologías elegidas y los diseños individuales de cada columna en el f'c elegido, que la búsqueda ya
    calculaba y descartaba: ahora quedan en `DesignResult.singles`, sin recalcular.
  - Por columna, con su zapata individual:
    - e/B = |ex|/lx y |ey|/ly máximos de los casos de servicio y la menor fracción en contacto, con la misma revisión
      del suelo (`service_checks`);
    - FA = A(P, M)/A(P, 0). Es el único cálculo extra: la planta por suelo (`soil_plan`, la primera de la búsqueda de
      `design_group` que cumple `_soil_ok`) con los casos de la columna y con Mx = My = 0 (Vx y Vy se conservan), en el
      espesor del diseño individual. No diseña mallas;
    - candidata si FA ≥ umbral, si e/B > umbral en alguna dirección, si un caso de servicio no tiene equilibrio, si
      P ≤ 0 (levantamiento) o si P_min < `min_relative_p`·P_max de servicio.
  - Por tipología aislada (los tipos de combinadas no entran):
    - área y volumen de una zapata, columnas, costo y candidatas;
    - atípica por Tukey (Q3 + k·IQR, cuartiles inclusivos) o por z robusto ((x − mediana)/(1.4826·MAD)), en área y en
      volumen, solo la cola alta. Con menos tipologías que el mínimo no se calcula ninguno; con MAD = 0 no hay z. La
      memoria dice por qué;
    - pequeña: atípica y con pocas columnas; sobrecosto por agrupación: su costo menos la suma de los diseños
      individuales de sus columnas; señalada: atípica y con al menos una candidata.
  - Concentración: la parte del concreto y del costo de las aisladas que consume la fracción de columnas que más consume
    (hacia arriba, al menos una), con el costo de cada columna en su tipología (`column_cost`).
- **Salidas:** `tipologias_estadistica.csv`, `alertas_columnas.csv` (columnas candidatas, con el nudo de ETABS para
  editar el `.json`), `alertas_tipologias.json` y, con `run`, una sección al final de la memoria TXT y PDF
  (`reporting/alerts.py`) con las tres notas del usuario, los parámetros, el resumen, las tipologías señaladas y las
  candidatas. `resultado.json` no cambia. Una corrida sin la sección borra las alertas de una anterior en la misma
  carpeta.
- **Comprobación:**
  - `run --profile` de `diseno_tipologias_etabs` (NSR-10, 67 aisladas, este PC, 16 procesos) con la sección: 446.9 s
    en total, de los que las alertas toman 0.3 s. `proyecto.json`, `resultado.json` y `cartilla.csv` son idénticos byte a
    byte a los de la corrida sin la sección (D-171), el modelo de dibujo difiere solo en el nombre de la carpeta y la
    memoria es la misma con la sección al final. Con los datos supuestos del ejemplo no hay columnas candidatas ni
    tipologías atípicas (límite de Tukey del área 17.8 m², la mayor tipología 15.2 m²; mayor z robusto 1.4);
  - el proyecto diseñado y la verificación son idénticos con y sin la sección;
  - la huella no cambia: la copia de `pruebas/` no trae la sección;
  - `tests/test_typology_alerts.py`: columna con momento grande (candidata por FA y su tipología señalada), sin momentos
    (ninguna candidata y FA = 1), estabilidad, Tukey y z con valores conocidos, MAD = 0, pocas tipologías, sobrecosto y
    concentración, memoria y CSV, validación, `run` con y sin la sección e importación de ETABS.

### D-173: muro de contención en voladizo, una categoría nueva

- **Fecha:** 2026-11-26
- **Pedido del usuario:** empezar por el muro de contención en voladizo. Los muros de contención son una categoría propia,
  como zapatas o vigas. Plan antes de cambiar código, con los ejemplos del «Manual ACI» de `references/` como referencia.
- **Referencias:**
  - ACI MNL-17(21), *ACI Reinforced Concrete Design Handbook*, capítulo 12 (escaneado, en unidades inglesas, con el
    ACI 318-19). Ejemplo 1: muro de sótano; ejemplo 2: voladizo con relleno horizontal; 3: relleno inclinado; 4:
    sobrecarga; 5: sobrecarga y llave de cortante; 6: muro en el lindero, sin puntera.
  - B. M. Das, *Principles of Geotechnical Engineering* SI, 8.ª ed., 2014, capítulo 13: Ko (§13.3, ec. 13.5 de Jaky y
    13.7 de Mayne y Kulhawy con OCR), Rankine (§13.5, §13.6 y, con relleno inclinado, §13.8, ec. 13.23) y Coulomb
    (§13.10, ec. 13.54, y §13.12).
  - B. M. Das, *Principles of Foundation Engineering*, 8.ª ed., 2016 (en `references/` como «Fundamentos de Ingeniería de
    Cimentaciones», pero es la edición en inglés): capítulo 12, presión lateral de tierras (Rankine §12.3; Rankine
    generalizado de Chu, con trasdós θ y relleno α, §12.4, ec. 12.15; c'–φ' §12.5; Coulomb §12.6; Mononobe–Okabe §12.8;
    pasiva §12.10 a §12.12), y capítulo 13, muros de contención (aplicación de las teorías al diseño §13.3; estabilidad
    §13.4 a §13.7).
  - ACI 318-25: 13.1.1(j); 13.3.6.1 (la pantalla, losa en una dirección del capítulo 7); 13.3.6.1.1 (Vc =
    0.17λ√f'c·bw·d, propio de los muros en voladizo); 13.3.6.3 (sección crítica en la unión pantalla–zapata); 13.3.2.1
    (la zapata, losa en una dirección). NSR-10: C.14.1.2 (flexión según C.10, refuerzo horizontal mínimo de C.14.3.3),
    cortante según C.11 y zapata según C.15. Cada perfil con su numeral; no se fusionan.
- **Decisiones del usuario:**
  1. Factores de carga declarados en cada caso, como en las zapatas (D-057): peso propio (D), peso del relleno sobre el
     talón (su propio factor), empuje (H). Servicio para la estabilidad y las presiones; mayorados para la resistencia.
  2. El usuario declara qué coeficiente se usa, el activo Ka o el de reposo Ko, y cómo se obtiene: Ka por Rankine o por
     Coulomb a partir de los datos declarados, Ko por Jaky (ec. 13.5) o por Mayne y Kulhawy con el OCR declarado
     (ec. 13.7), o el valor declarado.
  3. Las ecuaciones de Rankine y Coulomb de Das, sin simplificaciones (el ejemplo 3 del manual usa Ka de relleno
     horizontal con la altura en el talón; aquí no).
  4. Pasiva frente a la puntera declarada: si cuenta y con qué coeficiente. El manual la desprecia salvo con llave.
  5. Talón con carga neta: las cargas hacia abajo mayoradas (relleno con su factor declarado, concreto) menos la presión
     del suelo del mismo caso mayorado, con la misma distribución que la puntera. Más económico que el manual, que
     desprecia la presión bajo el talón; el talón no coincidirá con él.
  6. Pendientes en la hoja de ruta: sismo (Mononobe–Okabe, la inercia de la masa de la pantalla y cómo combinarlas; pasó
     a D-177), nivel freático, carga axial en la pantalla (hoy se desprecia, del lado de la seguridad) y relleno cohesivo.
  7. Ejemplos y oráculo como en zapatas y vigas: los datos del manual pasados a SI (no las constantes), comparados con
     tolerancia y con cada diferencia anotada (redondeo de la conversión, Vc de 13.3.6.1.1 frente al 318-19).
  8. Datos geotécnicos declarados, sin valores por defecto (qa, μ, factores de seguridad, pesos unitarios, ángulos).
  9. Teoría de presión lateral y plano de empuje (Das 2016, §12.3–12.6, §12.8 y §13.3–13.7; ajustes del usuario del
     2026-11-26). Historia: la primera versión usaba Coulomb sobre el trasdós virtual del voladizo con el δ' declarado
     (incorrecto: ese plano está dentro del relleno); después el plano se asignó por tipo de muro (incorrecto: en un muro
     de gravedad con talón la cuña atravesaría el concreto del talón); después Rankine con talón corto quedaba BLOCKED y
     Coulomb con talón corto usaba AC con δ = φ'. Los ajustes finales reemplazan todo lo anterior sobre el talón corto:
     - **Principio general.** La teoría (Rankine o Coulomb) se declara por muro y se usa en todos sus cálculos
       (estabilidad, pantalla y, cuando exista, sismo); el programa nunca cambia de teoría. Cualquier teoría puede
       declararse para cualquier tipo de muro. **El plano de empuje lo define el talón, no el tipo de muro:** la misma
       regla vale para gravedad, semigravedad y voladizo, en una sola función. El programa solo reporta como no válida
       (BLOCKED) la verificación que sale del rango de validez de la fórmula, sin sustituir la teoría: c' > 0 con Coulomb
       (la ec. 12.26 es para c' = 0), α > φ' (no hay solución con ninguna teoría) y Ko con talud.
     - **Definiciones**, iguales para todo muro. A: extremo del talón, en la cara inferior de la base. B: el punto de la
       superficie del relleno sobre A; AB es el trasdós virtual vertical, de altura H'. C: la corona de la cara del muro
       en contacto con el relleno (la pantalla en el voladizo; la cara trasera en gravedad). θ_v: inclinación de AC
       respecto a la vertical, atan(Δx_AC/Δy_AC). η (ec. 13.1) = 45° + α/2 − φ'/2 − ½·asin(sin α / sin φ'). **Talón
       largo: θ_v ≥ η; talón corto: θ_v < η.** α: inclinación del relleno respecto a la horizontal; φ' y γ: ángulo de
       fricción interna efectivo y peso unitario del relleno. β (`beta_coulomb`): ángulo del plano de empuje respecto a la
       horizontal, medido abajo, del lado del muro (fig. 12.12). θ de Chu (`theta_chu`): inclinación respecto a la
       vertical, positiva como en la fig. 12.8; es otra variable y no se comparte con β.
     - **Rankine:**

       | Talón | Plano | Qué se hace | Pesos |
       | --- | --- | --- | --- |
       | Largo | AB vertical | Ka de Rankine (con α); P_a inclinado α, a H'/3 | W_s (el suelo entre el muro y AB) y W_c |
       | Corto | AC | Rankine generalizado de Chu (Das §12.4, ec. 12.13 a 12.17) con θ = +θ_v (el relleno apoyado sobre AC, como en la fig. 12.8); P_a inclinado β'_a (ec. 12.15) respecto a la normal a AC, es decir, θ_v + β'_a respecto a la horizontal; H = altura vertical de AC, a H/3 | W_cuña (el suelo entre AC y el muro) y W_c |

       - Justificación: con θ_v ≤ η se cumple β'_a ≤ φ', así que el campo de Rankine es admisible sobre AC; la pantalla
         queda del lado del muro respecto a AC y no obstruye el campo. Con θ_v = η, β'_a = φ'.
       - Propiedad: Chu en AC más W_cuña equivale exactamente a Rankine en AB más W_s (el triángulo ABC está en
         equilibrio dentro del campo de Rankine). Por eso el ejemplo 2 del manual ACI (θ_v = 16.99° < η = 27.5°) se
         reproduce por la ruta normal, sin excepciones: P_h = 70.48 kN/m, N = 225.5 kN/m, FS = 2.94 y 1.60, q_max ≈
         131.5 kPa. Rankine es continuo en θ_v = η. Para que la equivalencia sea exacta (decisiones del usuario del
         2026-11-26):
         - **opción 2:** como A está en la cara inferior de la base, AC atraviesa el concreto del talón cerca de A. La
           cuña de concreto entre AC y AB, por debajo de la cara superior del talón (área ½·h_base·(talón − x_AC), con
           x_AC la abscisa de AC en esa cara), está del lado del relleno: P_a ya la cuenta como suelo y W_c como
           concreto. Se descuenta γ·(esa cuña), en su centroide, del peso del lado del muro (con W_c completo, el
           ejemplo del manual daba N 0.98 kN/m más alto, +0.43 %);
         - **opción (b):** el suelo sobre el talón lleva siempre el factor del relleno declarado (`fill_factor`). La
           parte que P_a contiene con Chu (el triángulo ABC, ½·talón·H', con centroide a 2/3 del talón) va con el factor
           del empuje dentro de P_a y se corrige con (fill_factor − earth_factor) en su centroide. Con factores distintos
           (por ejemplo 0.9 y 1.0) la ruta de Chu daba N 3.9 % más alto que la de AB.
       - Se eliminan el BLOCKED de Rankine con talón corto y la separación entre núcleo y producción que se había creado
         para ese caso.
     - **Coulomb** (decisión del usuario del 2026-11-26, a la vista del estudio de continuidad; Ka con la ec. 12.26,
       P_a = ½·Ka·γ·H², a H/3, formando con la horizontal el ángulo 90° − β + δ):

       | Talón | Plano | β | δ | Pesos | Trazabilidad |
       | --- | --- | --- | --- | --- | --- |
       | Sin talón | La cara real del muro | El de la cara (fig. 12.12) | δ' declarado (suelo–concreto) | Solo W_c | Das §13.3, fig. 13.4c |
       | Corto (θ_v < η) | AC, dentro del suelo | 90° − θ_v | φ' (rotura suelo contra suelo) | W_cuña (con el descuento de la cuña de concreto de la opción 2) y W_c | Extensión aprobada, no está en Das |
       | Largo (θ_v ≥ η) | AB vertical | 90° | α | W_s y W_c; se reduce exactamente a Rankine | Extensión aprobada, no está en Das |

       - Se probó tratar el talón corto como sin talón (la cara con δ', H = H', sin el suelo del talón): el suelo sobre el
         talón, el mayor peso estabilizador del voladizo, quedaba sin sumar. En el muro del manual el FS al volcamiento
         era 1.13 y el de deslizamiento 0.89 (con Rankine, 2.94 y 1.60), y en θ_v = η el FS al volcamiento saltaba de
         1.66 a 6.02 con 2 mm de talón. Se descartó.
       - La cuña de concreto del talón entre AC y AB, por debajo de la cara superior del talón, se descuenta como en
         Rankine (opción 2): P_a la cuenta como suelo y W_c como concreto. El triángulo ABC no se corrige al factor del
         relleno (opción b): con Coulomb, P_a no se descompone en el de AB más el peso del triángulo.
       - Con el talón largo, la ec. 12.26 con β = 90° y δ = α da Ka = cos α·(cos α − √(cos²α − cos²φ'))/(cos α +
         √(cos²α − cos²φ')), el de Rankine.
     - **Continuidad de Coulomb** (estudio del 2026-11-26; muro del ejemplo 2, φ' = 35°, δ' = 20°, por metro; el talón
       largo empieza en 2856.4 mm; sin talón, con la puntera alargada a 2600 mm para que el muro se sostenga):

       | Talón (mm) | Plano | δ | P_h (kN/m) | P_v (kN/m) | FS volcamiento | FS deslizamiento | q_max (kPa) |
       | --- | --- | --- | --- | --- | --- | --- | --- |
       | 2855.4 | AC | 35° | 70.49 | 135.37 | 6.012 | 2.425 | 99.5 |
       | 2857.4 | AB | 0° | 70.49 | 0.00 | 6.018 | 2.426 | 99.4 |
       | 1676.4 (el del manual) | AC | 35° | 67.18 | 85.96 | 3.201 | 1.727 | 125.1 |
       | 0 (puntera de 2600 mm) | cara | 20° | 59.90 | 21.80 | 2.291 | 0.905 | 50.0 |
       | 1 (puntera de 2600 mm) | AC | 35° | 53.22 | 37.28 | 3.054 | 1.164 | 51.8 |

       En θ_v = η el paso de AC a AB es continuo (FS 0.1 %). Entre sin talón y corto queda un salto (P_h −11 %, FS al
       volcamiento +33 %) que viene del cambio de δ' a φ' y no se reduce al crecer la proyección. Sin tolerancia: el
       voladizo de la fase A exige talón, y el salto se revisa con los muros de gravedad.
     - **Pesos, una sola regla.** El suelo del lado del relleno respecto al plano de empuje ya está en P_a y no se suma;
       el del lado del muro se suma como peso, con W_c.
     - **Sin cambios.** La pantalla, con la teoría declarada sobre su cara (con Coulomb, δ'). La teoría declarada nunca
       se sustituye. La clasificación del talón y el plano, en una sola función, independiente del tipo de muro.
     - **Precisiones del usuario (2026-11-26):** la teoría, el coeficiente y el δ' declarado se declaran en cada muro
       (`retaining_walls[].earth_pressure`); en el suelo quedan φ', γ y los demás datos del relleno. Con Coulomb se
       declara la cohesión c' del relleno (`cohesion`, en kPa; el nombre no lleva la unidad); con c' ≠ 0 el método no la
       soporta. Con Rankine, c' > 0 queda «relleno cohesivo no implementado» hasta su fase. Una verificación no válida
       queda BLOCKED con el motivo (FAIL diría que el muro falla). Ko actúa sobre el plano AB, horizontal (δ = 0), y solo
       con relleno horizontal (las ec. 13.5 y 13.7 son para α = 0).
     - **Pendientes de este punto:**
       - el salto de Coulomb entre sin talón y talón corto, con los muros de gravedad;
       - sismo (Mononobe–Okabe) con talón: η sísmico por deducir y validar; mientras tanto, «no implementado»;
       - referencias que respalden Coulomb con talón (por ejemplo, Clayton et al., *Earth Pressure and Earth-Retaining
         Structures*, y AASHTO LRFD §3.11.5.3), por verificar antes de citarlas.
  10. Relleno granular (c' = 0) en la primera fase (ver las precisiones del punto 9 sobre `cohesion`).
  11. Ko calculado por Jaky o por Mayne y Kulhawy, con el método y el OCR declarados.
  12. **Pantalla (etapa 3), como el ejemplo 2 del manual ACI** (decisión del usuario del 2026-11-26): losa en una
      dirección por franja de 1 m, con Mu y Vu en la unión con la base (ACI 13.3.6.3; en la NSR-10, la misma sección,
      como el manual), del empuje sobre la cara de la pantalla por el factor del empuje; la carga axial se desprecia.
      - As mínimo de flexión: 0.0018·Ag como el manual (ACI 7.6.1.1; NSR-10 C.10.5.4, que remite a C.7.12.2.1, y no
        C.10.5.1, el de vigas). Separación máxima 3h y 450 mm (ACI 7.7.2.3; NSR-10 C.10.5.4) y de agrietamiento (ACI
        24.3.2; NSR-10 C.10.6.4).
      - Cortante sin refuerzo de cortante, coherente con todo el capítulo de cortante de cada perfil por separado
        (decisión del usuario del 2026-11-26): Vn = Vc con Vs = 0 y φVc ≥ Vu.
        - ACI: 22.5.1.1, λ de 19.2.4 (22.5.1.5), √f'c ≤ 8.3 MPa (22.5.3.1), sin refuerzo de cortante Vu ≤ φVc (7.6.3.1).
          Vc es el mayor de los dos procedimientos permitidos (decisión del usuario): 0.17λ√f'c·bw·d de 13.3.6.1.1 y la
          Tabla 22.5.5.1 sin Av,min (fila (c), con λs y ρw, sin carga axial; 22.5.1.3), con `shear.concrete_shear`, la de
          las vigas. En las pantallas usuales gobierna 13.3.6.1.1; la tabla gobierna solo con ρw ≳ 0.017 (λs = 1). El
          manual usa la fórmula del 318-19, por eso su φVc es mayor.
        - NSR-10, por separado y con el mismo criterio: el mayor de C.11.2.1.1 (ec. C.11-3) y C.11.2.2.1 (ec. C.11-5,
          con Vu·d/Mu ≤ 1), la Vc de vigas que ya usan las zapatas (D-030). C.11.1.1 (ec. C.11-2), √f'c ≤ 8.3 MPa
          (C.11.1.2); como losa no exige Av,min (C.11.4.6.1(a)), pero con Vu > φVc lo necesitaría (C.11.4.7.1).
        - Más el límite de dimensiones de la sección, el mismo de las vigas: Vu ≤ φ(Vc + 0.66√f'c·bw·d) (ACI 22.5.1.2;
          NSR-10 C.11.4.7.9), con `profile.shear.max_steel_shear`.
        - Se desprecian la carga axial de la pantalla y la tracción por flujo plástico y retracción (ACI 22.5.1.8).
  13. **Base (etapa 4)** (decisiones del usuario del 2026-11-26): zapata en una dirección por franja de 1 m, con las cargas
      de la estabilidad del caso mayorado y la presión de Bellos con su resultante mayorada (como D-057).
      - Talón con la carga neta de la decisión 5 (su concreto, el suelo que cuenta como peso, con la corrección de la
        opción b, y Pv, menos la presión). Momento y cortante en la cara de la pantalla, como el manual (la junta se abre,
        ACI R13.3.6.3).
      - Puntera con la presión del caso mayorado menos su concreto: momento en la cara y cortante a d (ACI 13.2.7.1 y
        13.2.7.2; NSR-10 C.15.4.2 y C.15.5.2). El manual usa la presión de servicio por 1.6 y no coincide.
      - Vc de las zapatas (ACI 13.2.6.2(a); NSR-10 el mayor de C.11.2.1 y C.11.2.2, D-030): ACI R13.3.6.1.1 dice que
        13.3.6.1.1 no aplica a la zapata del muro. Más el límite de la sección (22.5.1.2; C.11.4.7.9).
      - Mínimos y separaciones de la zapata en una dirección, altura mínima, longitudinal de retracción sobre la sección
        de la base (las barras de `base.longitudinal` en cada cara) y desarrollo como el manual: las barras de la pantalla
        dentro de la base (espesor − recubrimiento); las superiores del talón y las inferiores de la puntera a cada lado de
        la cara (el lado más corto − recubrimiento). Las funciones de desarrollo son las de las zapatas.
      - Agrietamiento con fs calculado (también en la pantalla): fs = Ms/(As·j·d), sección fisurada elástica con
        n = Es/Ec (Ec = 4700√f'c, ACI 19.2.2.1(b); NSR-10 C.8.5.1) y el mayor momento de servicio de los casos declarados;
        sin ellos, 2/3·fy (ACI 24.3.2.1; NSR-10 C.10.6.4). Con 2/3·fy la puntera del ejemplo no cumplía (228.6 > 195 mm);
        el manual calcula fs (5858 psi) y su separación permitida es 95 in. `crack_control_spacing` recibe fs opcional.
      - Un momento de signo contrario al de la pieza queda BLOCKED (fuera de la fase A).
      - Ejemplo 2: ℓd de las barras superiores del talón 779 mm (manual 30.5 in = 775 mm) y de las inferiores de la puntera
        600 mm (23.5 in = 597 mm); longitudinal requerido 3094 mm² (4.8 in²). ℓdh de los ganchos de arranque 275 mm frente a
        15.0 in del manual (318-19; aquí la ecuación del 318-25, D-066). Talón: Vu = 112.2 kN/m y Mu = 115.3 kN·m/m con la
        carga neta (el manual, sin la presión: 17 470 lb/ft = 255 kN/m y 48 000 ft·lb/ft = 213.5 kN·m/m). Puntera: Vu = 40.4
        kN/m y Mu = 46.8 kN·m/m (manual: 3148 lb/ft = 45.9 kN/m y 11 930 ft·lb/ft = 53.1 kN·m/m).
      - Oráculo `tests/oracles/<perfil>/derived_wall_base.json` (ejemplo 2, Coulomb con talón corto y contacto parcial).
  14. **Memoria (etapa 5):** `resultado.json` trae `retaining_soil` y `retaining_walls` (geometría, teoría declarada, los
      empujes de la estabilidad y de la pantalla que el motor ya calculó, refuerzo, casos y verificaciones con su caso) y la
      memoria del muro tiene los capítulos de las zapatas más el del empuje y los casos de carga y la tabla de la
      resultante, las presiones y los FS de cada caso de servicio. Todo por franja de 1 m: las revisiones de estabilidad,
      que se calculaban y reportaban por mm de muro, ahora se reportan por franja de 1 m como la pantalla y la base (el
      cálculo no cambia; las pruebas pasan sus escalas de kN/m a N por franja). Formato en `docs/formatos/muros.md`
      (Salida). El dibujo con el despiece y la cartilla, como las zapatas y los cabezales, sigue después de la fase A con
      `references/Despiece muros voladizo.dxf` como guía (decisión del usuario: las dos láminas, geometría y detallado).
  15. **Cierre de la fase A (2026-11-27):** el usuario la da por cerrada con su revisión pendiente. Cada etapa dejó su
      oráculo (`derived_wall_stability`, `derived_wall_stem`, `derived_wall_base` y las pruebas del empuje) y la huella del
      ejemplo está al día; la etapa 6 no agregó nada más.
      - Refuerzo horizontal repartido por partes iguales entre las dos caras, como el manual: cada cara con la mitad de
        la cuantía del perfil (ACI 24.4.3.2, separación 24.4.3.3; NSR-10 C.14.3.3, separación C.14.3.5). No se aplica la
        regla de dos capas de C.14.3.4: C.14.1.2 remite el voladizo solo a C.10 y C.14.3.3.
      - Verticales de la cara exterior: la mitad del refuerzo de retracción y temperatura del perfil (ACI 24.4.3.2;
        NSR-10 C.7.12.2.1), con su separación (24.4.3.3; C.7.12.2.2), como el manual las compara con lo de cada cara.
      - Lo que coincide con otras piezas del perfil se toma de ellas (el mínimo y la separación de la losa de las
        zapatas, la retracción, el agrietamiento de las vigas); `codes/<perfil>/retaining_wall.py` define solo el Vc de la
        pantalla y el refuerzo horizontal de la NSR-10.
      - Oráculo `tests/oracles/<perfil>/derived_wall_stem.json`: el ejemplo 2 da Mu = 144.83 kN·m/m (manual: 32 560 ft·lb/ft),
        Vu = 89.10 kN/m (6105 lb/ft) y φMn = 192.8 kN·m/m con N.° 7 cada 9 in (manual: 517 in·kip/ft, con d redondeado a
        12.5 in). Con la NSR-10, el refuerzo horizontal del manual (N.° 5 cada 18 in) no cumple C.14.3.3: fy = 413.7 MPa
        (60 ksi) es menor que 420, así que la cuantía es 0.0025 y no 0.0020.
- **Organización:** `examples/<perfil>/muros/voladizo/`, `docs/formatos/muros.md`, `model/retaining_wall.py`,
  `codes/<perfil>/retaining_wall.py` (los dos perfiles, con los mismos nombres), los empujes en `mechanics/earth_pressure.py`,
  el cálculo en `domain/retaining_wall/` y la memoria en `reporting/`. Fases: A (verificación del muro declarado, ejemplo
  2), A2 (ejemplos 3 a 6), B (diseño), C (despiece), D (dibujo); el muro de sótano, después.
- **Ejemplos y huella:** `examples/<perfil>/muros/voladizo/` con los de iterar afuera y la copia congelada en `pruebas/`
  (decisión del usuario; los muros de gravedad irán igual en `gravedad/`). `muro_voladizo.json` es el ejemplo 2 del
  manual en SI. Mientras la fase A está en construcción, el muro queda BLOCKED (nunca PASS sin verificarse) y la huella
  de su copia congelada cambia en cada etapa que agrega verificaciones; cada cambio se registra aquí. Etapa 1 (modelo,
  validación y empuje): huella inicial, solo las dos entradas nuevas. Etapa 2 (estabilidad y presiones): la huella no
  cambió (`resultado.json` aún no lista las verificaciones del muro, solo el estado). Etapa 3 (pantalla): cambian las
  dos entradas del muro. Las separaciones de 18 in del manual (horizontal y vertical exterior) quedan en 450 mm en los
  ejemplos: pasadas a SI eran 457.2 mm y el ACI 318M fija 450 mm (24.4.3.3), el equivalente métrico de las 18 in; con ellas
  el ejemplo ACI cumple como en el manual y el NSR-10 da FAIL solo por la cuantía horizontal de C.14.3.3 (fy = 413.7 MPa
  < 420). Etapa 4 (base): el muro ya no queda BLOCKED por etapas pendientes; cambia la entrada ACI del muro (de BLOCKED a
  PASS); la NSR-10 no cambia (sigue FAIL por C.14.3.3 y la memoria aún no lista las verificaciones del muro). Etapa 5
  (memoria): cambian las dos entradas del muro (el resultado y la memoria ya traen el muro).
- **Supuestos de la fase A, como el manual:** pantalla de espesor constante (la variable, después; 13.3.6.3 pide revisarla
  en toda la altura); el peso del suelo sobre la puntera no estabiliza (puede erosionarse o retirarse); la pasiva, si
  cuenta, actúa sobre el espesor de la base, desde su cara superior; cálculo por metro de muro.

### D-177: sismo pseudoestático en el muro en voladizo

- **Fecha:** 2026-12-02 (diseño aprobado e implementado; las consultas del Título H, al final, resueltas).
- **Pedido del usuario:** incorporar el sismo pseudoestático de forma coherente con la decisión 9 de D-173 (plano según el
  talón, teoría declarada, regla de pesos): el sismo solo agrega inercias y cambia el coeficiente.
- **Referencias:**
  - Das 2016 §12.8: ec. 12.42 a 12.49 y tabla 12.8. Incluye Seed y Whitman (1970), ec. 12.45.
  - η_s: Kloukinas y Mylonakis (2024). No está en `references/`; la deducción se verificó aquí.
  - Factores de carga: ACI 5.3.8 y NSR-10 C.9.2.7 (factor de H) y NSR-10 C.9.2.1 (C.9-5 y C.9-7).
  - kh, kv y los FS sísmicos son datos. NSR-10 Título H: los numerales H.5.2.5, H.6.7, H.6.8 y H.6.9 (tabla H.6.9-1)
    salen de las capturas del usuario del 2026-12-02 (consultas, abajo). El PDF está en `references/`
    (`TITULO G-H-I-J-K_TOMO 4-166-377.pdf`), pero sus 212 páginas no se pudieron leer completas en este PC.
- **Verificaciones del pedido (hechas):**
  - Tabla 12.8 (β = 90°, kv = 0, δ' = 0, α = 0, φ' = 30°): Kae = 0.397, 0.473 y 0.569 con kh = 0.1, 0.2 y 0.3.
  - Escenario 2 (kh = −0.2): Kae = 0.235.
  - η_s con φ' = 30°, α = 0 y kh = 0.2: θ' = 11.31°, η(11.31°, 30°) = 24.11° (Das, ec. 13.1) y η_s = 12.80°.
- **Decisiones:**
  1. **Principio:** es el problema estático rotado θ' = tan⁻¹[kh/(1 − kv)], con β' = β − θ' y α' = α + θ'.
  2. **Signos:** kh > 0 hacia afuera del relleno y kv > 0 hacia arriba (factor 1 − kv). El mismo par actúa en el relleno
     (por θ') y en todo lo que se mueve con el muro; muro y relleno van en fase.
  3. **Inercias:** lo que entra como peso (concreto de la pantalla, la base y la llave; suelo y sobrecarga del lado del
     muro) recibe kh·W horizontal y W·(1 − kv) vertical en su centroide. El suelo del lado del relleno no las recibe: su
     inercia está en Pae.
  4. **Escenarios:**
     - 1: todo hacia afuera.
     - 2: todo hacia el relleno, con el activo sísmico reducido (θ' < 0), no el pasivo. Gobierna la inversión de la
       pantalla y la presión bajo el talón.
     - Cada uno con ±kv; los desfases quedan dentro de su envolvente.
     - Construcción sin relleno: solo inercias, en los cuatro sentidos.
  5. **Casos declarados por el usuario, sin generar combinaciones (duda 1):** cada situación es un caso (por `kind`), con
     sus factores y el sentido de sus inercias. Los ejemplos traen las nueve situaciones.
  6. **Empuje según teoría y talón.** El talón se clasifica con η_s = η(α + θ', φ') − θ'; con θ' < 0, η_s > η.
     - Rankine con talón largo y Coulomb con talón largo: Chu rotado sobre AB, con θ' en lugar de θ.
     - Rankine con talón corto: Chu sobre AC con θ_v + θ'.
     - Coulomb con talón corto (duda 2): sobre AC con δ = φ' y la cuña, como la estática de la decisión 9.
     - Coulomb sin talón: M–O sobre la cara, con el δ' declarado.
     - El factor de Seed y Whitman, sin²β'/(cos θ'·sin²β), se aplica igual en todas las rutas.
     - Pae = ½γH²(1 − kv)Kae.
     - BLOCKED si α + θ' > φ' (sin solución) y con relleno cohesivo.
     - BLOCKED con Ko o K declarado (duda 3): «sismo con Ko o K declarado no implementado». Wood (1973) queda en la hoja
       de ruta.
  7. **Distribución (duda 4):**
     - Pa, triangular, a H/3.
     - ΔPae = Pae − Pa, lineal, con la resultante exactamente a 0.6H (la presión arriba es 4 veces la de abajo).
     - La presión neta negativa sobre la pantalla se toma como cero.
  8. **Sobrecarga (duda 5):**
     - Escenario 1: su empuje con Kae (el término de q, también por 1 − kv) y su inercia kh·q sobre la superficie del lado
       del muro.
     - Escenario 2: se quita con `surcharge_factor = 0` en el caso.
  9. **Factores (duda 6):**
     - Pa estático es H: 1.6 si suma (escenario 1) y 0.9 si es permanente y contrarresta (escenario 2, ACI 5.3.8 y
       NSR-10 C.9.2.7).
     - ΔPae y las inercias son E, con el `seismic_factor` del caso: 1.0 en C.9-5 y C.9-7.
     - Los factores recomendados van en la documentación y en los ejemplos, no en el código.
  10. **Pantalla:**
      - M(z) y V(z) en las diez secciones, con Pa, ΔPae y la inercia de la pantalla por encima de z.
      - Con M < 0, la flexión y el cortante de la cara exterior (las barras de `stem.front` en tracción).
  11. **Construcción:**
      - `kh_construction` y `kv_construction` son datos, sin reducción por omisión (duda 7).
      - El volcamiento se revisa alrededor del borde hacia el que van las inercias (puntera o extremo del talón).
      - El relleno parcial (1/3, 2/3) queda previsto, sin implementar (duda 8): el empuje recibe la altura del relleno.
  12. **Estabilidad de los casos de servicio con sismo:**
      - FS sísmicos y qa·`seismic_bearing_factor` (los nombres de las zapatas, D-079).
      - Deslizamiento en el sentido de la resultante horizontal.
- **Entrada:**
  - `RetainingWall.seismic`: `kh`, `kv` y, opcionales, `kh_construction` y `kv_construction`.
  - `WallCase`:
    - `seismic`: `{"horizontal": "out" | "in", "vertical": "up" | "down"}`;
    - `seismic_factor`;
    - `backfill` (`true` por omisión).
  - `RetainingSoil`: `sliding_safety_factor_seismic`, `overturning_safety_factor_seismic` y
    `min_contact_fraction_seismic`, obligatorios si algún caso tiene sismo; `sliding_safety_factor_construction` y
    `overturning_safety_factor_construction`, obligatorios si algún caso de construcción no tiene sismo (consulta 2, abajo).
  - `seismic_bearing_factor` (en `BearingSoil`): opcional, 1.0 por omisión (sin aumento) y no menor que 1.0, como en las
    zapatas (D-079). Corregido el 2026-12-02 por la revisión del subagente revisor-normativo: este texto lo daba como
    obligatorio, mientras el código y muros.md lo tratan como opcional.
- **Numerales de los casos con sismo y de construcción** (decisión del usuario, 2026-12-02, revisión del subagente):
  - La estabilidad (deslizamiento y volcamiento) y el contacto citan los del muro, aunque los mínimos sean declarados:
    `seismic_stability`, `seismic_contact`, `construction_stability` y `construction_contact` en
    `codes/<perfil>/retaining_wall.py`.
  - En la NSR-10, la tabla H.6.9-1 (seudoestático o construcción). En el ACI, que no fija mínimos geotécnicos, 13.2.6.1 con
    la nota de los mínimos declarados.
  - Los casos estáticos y la presión admisible no cambian: los numerales de las zapatas.
  - Cambia la huella de `muro_sismo.json` en los dos perfiles (solo los textos `clause` del resultado y de la memoria).
- **Implementación:**
  - `mechanics/earth_pressure.py`: `seismic_inclination`, `seed_whitman_factor` y `mononobe_okabe_coefficient` (Coulomb en
    el marco rotado por el factor; igual a la ec. 12.43).
  - `thrust.py`: `case_thrust` (el empuje de un caso a partir del estático: sin sismo, el mismo; sin relleno, ninguno; con
    sismo, Pa sobre el plano de η_s y `SeismicThrust`) y `thrust_plane` con θ'.
  - `stability.py`: `wall_forces` (las fuerzas una por una) y `wall_resultant`, que clasifica cada fuerza por su sentido
    alrededor de la puntera o del extremo del talón.
  - `stem.py`: `stem_section` con la presión lineal recortada en cero y la inercia de la pantalla, y la cara exterior.
  - `base.py`: `heel_loads` y `toe_section` con (factor − kv·E) y ΔPv.
  - `BearingSoil`: `seismic_bearing_factor` y `bearing_capacity` pasan de `Soil` a la clase común.
  - Las presiones por caso suman las flechas de ΔPae y de la inercia (una resultante: las de todos los cuerpos son
    paralelas).
  - Resultado: `seismic_thrust` y `seismic`. Memoria: la tabla del empuje sísmico, el sentido y el factor E de los casos, y
    los FS sísmicos del suelo.
- **Control:**
  - Oráculo independiente `derive_wall_seismic.py` (`tests/oracles/mechanics/wall_seismic.json`): M–O escrita como la
    ec. 12.43, Chu rotado y la igualdad Chu rotado = M–O con δ' = β'_a; la matriz de 24 casos; la estabilidad de dos casos
    sísmicos y de dos de construcción; la pantalla en tres casos (uno Coulomb con la parte alta invertida); y la base.
  - Ampliación del oráculo (2026-12-03, problema 3 de la auditoría): el muro completo por configuración, con seis casos
    de estabilidad más (sobrecarga con Kae y 1 − kv y la inercia de su peso; talud de 10°; Coulomb con talón corto sobre
    AC con δ = φ'; llave de cortante con sismo; la pasiva hacia afuera y no hacia el relleno), la base con el plano AC y
    la pantalla de espesor variable con su inercia. El oráculo exige equilibrio con el suelo en sus casos. Los valores
    anteriores no cambian (diferencias de redondeo de hasta 3e-15); `base` gana la clave `plane`.
  - `tests/test_retaining_wall_seismic.py`: todo a 1e-9, más las validaciones y el BLOCKED con Ko.
- **Huellas:**
  - Sin sismo los números no cambian: el resultado, la cartilla y el dibujo conservan su huella.
  - Cambia la memoria de todos los muros: la convención del sismo y las limitaciones, que estaban desactualizadas desde
    D-176.
  - Entran las de `muro_sismo.json`, en los dos perfiles.
- **Hallazgos al implementar:**
  1. Con Rankine, el Ka de Chu con el talud rotado α + θ' no depende del signo de θ' (el de Rankine es par en el talud).
     Sobre AB, el escenario 2 no reduce el componente horizontal: solo invierte el vertical. La reducción aparece con
     Coulomb (M–O) o cuando el talón pasa a corto. Es consecuencia de la teoría aprobada; queda documentado en muros.md.
  2. En la construcción mayorada sin relleno, el talón queda con el momento invertido (tracción abajo) y queda BLOCKED,
     como todo momento invertido de la base en la fase A. Pendiente en la hoja de ruta.
- **Consultas del Título H (capturas del usuario del 2026-12-02), resueltas por el usuario el mismo día:**
  1. **Pasiva.** H.6.7(b): «la estabilidad contra deslizamiento deberá ser garantizada sin tomar en cuenta el empuje
     pasivo que puede movilizarse frente al pie del muro».
     - Decisión: queda como está (la pasiva declarada cuenta en los dos perfiles).
     - El analista debe conocer ese numeral de la NSR-10 y garantizarlo: con NSR-10, no declarar la pasiva.
  2. **Mínimos por situación.** Tabla H.6.9-1: construcción y estática, deslizamiento 1.60, volcamiento ≥ 3.00 y
     e/B ≤ 1/6; seudoestático, 1.05, ≥ 2.00 y e/B ≤ 1/4.
     - Decisión: todos como datos declarados en `retaining_soil`.
     - Se agregan `min_contact_fraction_seismic` (obligatoria con casos sísmicos; e/B ≤ 1/4 equivale a 0.75) y
       `sliding_safety_factor_construction` y `overturning_safety_factor_construction` (obligatorios con casos de
       construcción sin sismo, que usan la fracción de contacto estática).
     - Los casos de construcción con sismo usan los mínimos sísmicos (`RetainingSoil.case_minimums`).
  3. **Coeficientes sísmicos.** H.6.8 y H.5.2.5: KST ≤ a_max, con KST/a_max mínimo según el material (0.80 en suelos sin
     análisis de amplificación).
     - Decisión: kh y kv se declaran, sin verificarlos contra a_max.
     - El analista garantiza el cumplimiento de la norma.

### D-176: muro en voladizo, fase A2: talud, sobrecarga, pantalla variable, sin puntera o sin talón y llave de cortante

- **Fecha:** 2026-12-01
- **Pedido del usuario:**
  - la fase A2 de D-173 (ejemplos 3 a 6 del manual ACI MNL-17(21));
  - la pantalla de espesor variable, con la cara del relleno, la exterior o ambas inclinadas linealmente;
  - formulaciones basadas en las referencias, con funciones únicas (DRY), dejando solo las ecuaciones necesarias, porque
    algunas son casos particulares de otras.
- **Decisiones del usuario:**
  1. Sobrecarga uniforme sobre el relleno, por área horizontal, con dos factores por caso: `surcharge_factor` (su empuje)
     y `surcharge_weight_factor` (su peso sobre el talón).
  2. Pantalla variable declarada con `stem_thickness` (base), `stem_thickness_top` (corona) y `stem_front_batter` (el
     retiro de la cara exterior en la corona).
  3. Cara del relleno inclinada: con lo definido en D-173 (talón corto y largo) es suficiente. C es la corona de la cara en
     contacto con el relleno y solo cambian la geometría y el suelo que cuenta como peso; no se fuerza otra regla. En la
     pantalla, el empuje de hoy sobre el plano vertical por el pie de su cara del relleno, y el suelo sobre una cara
     inclinada se desprecia en ella (la carga axial ya se desprecia). Respaldo: Das 2016, §13.3, fig. 13.4b.
  4. Llave de cortante como el manual (ejemplo 5), con su verificación estructural, despiece y dibujo.
  5. Talud infinito desde la corona de la cara del relleno (los dos ejemplos y las teorías lo suponen).
  6. Sobrecarga como altura equivalente de relleno, para todas las teorías (Das 2016, ec. 12.27 y 12.28).
  7. Ejemplos: los 3 a 6 del manual en SI y el 13.1 de Das (2016).
  8. Figuras (pedido durante la fase):
     - en el esquema de presiones de cada caso, el empuje en su plano (AB o AC según el talón, con las líneas AB y AC)
       y solo el suelo que cuenta como peso;
     - en el de resultantes, cotas que las ubiquen;
     - en la memoria, el corte acotado junto a la geometría.
- **Ecuaciones (DRY):**
  - El Ka de Rankine con talud se elimina: es el de Chu (Das 2016, ec. 12.17) con θ = 0; se comprobó la igualdad a 1e-12.
  - El empuje es una sola ecuación con sus dos términos (12.27–12.28): ½·K·γ·H² y K·q·cos α·[sen β/sen(β + α)]·H (q por
    área horizontal, q' = q·cos α); con q = 0 queda la de siempre. Con β = 90° y α = 0 da el K·q·H del manual. Con Chu
    sobre AC el factor vale 1/(1 + tan θ·tan α), que es exactamente el empuje de la sobrecarga del campo de Rankine sobre
    AC. Por eso la equivalencia de Chu en AC con Rankine en AB (D-173) se conserva con la sobrecarga: su componente
    vertical sobre AC es el peso de la sobrecarga sobre CB.
  - Pesos, centroides y cargas sobre la base salen de polígonos (`domain/retaining_wall/section.py`, `area_centroid` y
    la altura vertical por tramos `columns`): la pantalla trapecial, la llave, el suelo hasta AB con el talud y la cuña
    sobre la cara inclinada, su recorte por AC (`side`, con `clip`) y la cuña de concreto. Las fórmulas de rectángulo,
    cuña y triángulo se borran. El ejemplo 2 da los mismos resultados (diferencias de 1e-15).
- **Plano y pesos:**
  - **Punto C y talón:** C está en la cara del relleno a la altura del relleno, y θ_v = atan((x_A − x_C)/z_C). El talón
    es nulo si el extremo del talón coincide con el pie de la cara.
  - **Coulomb sin talón:** el plano es la cara prolongada hasta la cara inferior de la base.
  - **Peso de la sobrecarga:** cuenta de C a B con AB. Con Chu, la de CB está en P_a y se corrige al factor del peso,
    como la opción b.
- **Talud con talón corto:** Chu sobre AC y Rankine sobre AB dan la misma N, la misma H, la misma línea de la resultante
  y las mismas presiones. Mr y Mo por separado, y por eso el FS al volcamiento, dependen de la ruta (con relleno
  horizontal coincidían porque Pv sobre AB es nulo). Se usa la ruta de D-173. Das, ejemplo 13.1: FS de 3.12 frente a
  2.98 (Das usa AB).
- **Pantalla:**
  - **Sobrecarga:** K·q·H a H/2, con su factor.
  - **Espesor variable:** la flexión y el cortante se revisan en la unión y en cada décimo de la altura del relleno, con
    el espesor y la d de esa altura (ACI 13.3.6.3 pide revisarla en toda la altura). Queda la sección de mayor razón,
    con su altura en la nota.
  - **Mínimos y separaciones:** con el espesor de la base; el gancho de la corona, con el de la corona.
  - **Despiece y dibujo:** las verticales y horizontales siguen la inclinación de su cara (`Placement.slope`, dx/dz).
- **Sin puntera o sin talón:**
  - se admite uno de los dos nulo (no ambos);
  - se omiten las verificaciones y el desarrollo de la parte que falta;
  - sin puntera, el gancho del pie de las verticales del relleno va hacia el talón.
- **Llave de cortante** (`shear_key`: posición, ancho, profundidad, μ' suelo–suelo, barras y recubrimiento):
  - **Peso:** cuenta con la base.
  - **Pasiva:** hasta su fondo, sin el suelo sobre la puntera.
  - **Fricción:** μ' sobre ∫q entre el borde de la puntera y la llave, y μ sobre el resto.
  - **Empuje en el deslizamiento:** llega hasta el fondo de la llave, con el mismo K y la misma dirección.
  - **Verificación estructural:** voladizo bajo Kp·γ·z de hb a hb + hk, por el factor del empuje (V y M cerrados), con la
    flexión, el cortante, los mínimos, las separaciones y el agrietamiento de la losa de las zapatas, y el desarrollo de
    sus barras en la base.
  - **Sin pasiva declarada:** el deslizamiento y la llave quedan INCOMPLETE.
- **Figuras y memoria:**
  - `geometria_<id>.svg` (el corte acotado, en el capítulo de la geometría, con las filas de la corona, el retiro, el
    talud, la sobrecarga y la llave);
  - `cargas_<id>_<n>_<caso>.svg`, con dos esquemas: las presiones (el empuje sobre AB o AC con los puntos A, B y C y el
    otro plano punteado, el suelo que cuenta como peso, el peso propio, la sobrecarga y la presión del suelo) y las
    resultantes Pa, Pq, Wp, Wb, Ws, Wq y N, con cotas de x y de z y su lista;
  - el empuje sobre la pantalla queda en sus diagramas.
  - `case_pressures` cambia de forma: plano, intensidades, polígonos, pesos y fuerzas.
- **Control:**
  - **Oráculo `derive_wall_stability.py`:** casos de talud, sobrecarga, pantalla variable con talud y sobrecarga, sin
    puntera, llave, y talón corto con talud y factores distintos (este último compara N, H, Mr − Mo, e y presiones). Usa
    el modelo físico sobre AB con fórmulas cerradas: trapecio de la pantalla en dos triángulos, rectángulo, cuña y
    triángulo del talud, y Ka de Rankine con talud.
  - **Oráculo `derive_wall_stem.py`:** caso de talud y sobrecarga.
  - **Pruebas:** la llave como voladizo (V y M cerrados, sin pasiva INCOMPLETE), la sección que gobierna de la pantalla
    variable, las validaciones nuevas del modelo y las presiones por caso en equilibrio y iguales a la estabilidad.
  - **Huellas:** cambian las del ejemplo 2 (la forma de `case_pressures` y las figuras) y entran las de los ejemplos
    nuevos.
- **Ejemplos:** `muro_talud`, `muro_sobrecarga`, `muro_llave`, `muro_lindero` (manual 3 a 6) y `muro_pantalla_variable`
  (Das 13.1), en los dos perfiles, carpeta y `pruebas/`. Las comparaciones con la referencia y las diferencias están en
  los LEEME. El refuerzo que la referencia no da es supuesto.

### D-175: despiece y dibujo del muro en voladizo

- **Pedido del usuario (2026-11-27):** el despiece y el dibujo del muro verificado (el refuerzo declarado), con
  `references/Despiece muros voladizo.dxf` como referencia pero en el formato de las zapatas, los cabezales y la T
  invertida: marcas, cartilla, `.dli`, plano DXF, SVG y capítulo de la memoria.
- **Decisiones del usuario:**
  1. Cantidades con el largo declarado del muro (`length`, obligatorio con `detailing`); la memoria sigue por metro.
  2. Verticales de la pantalla continuas desde la malla inferior hasta la corona, con el extremo declarado al pie y
     empalmes por longitud comercial; sin cortes (quedan para el diseño, fase B).
  3. Corona con el gancho declarado (`stem.crown_end`, 90° o 180°). La verificación revisa que quepa (su pata, la de la
     cartilla, entre los recubrimientos de la pantalla) y el diseño probará el de 90° y, si no cabe, el de 180°. Con
     180° el código medía 8db hasta D-207, que lo corrige y revisa también los ganchos de la base.
  4. Las dos láminas de la referencia: geometría (con el relleno sombreado) y detallado (corte con rótulos, barras
     despiezadas y alzado de la cara del relleno), más la cartilla.
- **Implementación:** `domain/retaining_wall/detailing.py` (las corridas, con los ganchos, el empalme y la clase de las
  zapatas: `bar_hook`, `class_note`, `splice_ratio`, `lap_splice`), `domain/retaining_wall/drawing.py` (las vistas, con las
  piezas neutras de `drawing/views.py`) y el motor (`_detailing`). Los momentos de la clase del empalme son los de la
  verificación (`stem_moment`, `base_moments`). Modelo de dibujo: capas opcionales `MURO` y `RELLENO` (también en la
  plantilla DXF) y `Polyline.pattern` (sombreado EARTH en el DXF, rayado en el SVG). `Placement` suma `"vertical"` y
  `vertical` para las barras de la pantalla.
- **Ejemplos:** `muro_voladizo.json` (de iterar y `pruebas/`, los dos perfiles) con 10 m de largo, la corona a 180° (la de
  90° del N.° 7 mide .35 y no cabe en .279), despiece con 12 m de longitud comercial y dibujo a 1:50. Cambian las huellas
  del muro.
- **Control:** `tests/test_retaining_wall_detailing.py` con las cantidades, las dimensiones y las longitudes de corte
  calculadas a mano (Tabla 25.3.1 y la convención de DL-NET) y la revisión del gancho de la corona.
- **`cartilla.csv` y `.dli` del muro (2026-11-30):** con la plantilla de DL-NET del PC personal, el `.dli` del muro sale
  con un elemento y una línea por marca (verticales L-U y U, horizontales y barras de la base). `cartilla.csv` salía
  vacía: `detailing_csv` no recorría `retaining_walls`. Se corrige. Pruebas: el `.dli` del muro con la plantilla
  sintética (`test_dlnet.py`) y las filas de `cartilla.csv`. La huella no incluye el CSV. La lectura en DL-NET queda
  como validación del usuario.
- **Los mismos entregables que las zapatas y los cabezales (2026-11-30).** Pedido del usuario. Decisiones, todas las
  recomendaciones salvo la planta:
  1. Presiones: primero, una figura con la presión bajo la base del caso que gobierna. Después el usuario pidió
     reemplazarla por una figura por combinación, de servicio y mayorada (`cargas_<id>_<n>_<caso>.svg`). Cada una muestra
     todas las presiones que actúan sobre el muro con los factores del caso:
     - el empuje lateral sobre la pantalla (el de `stem_thrust`, triangular);
     - las cargas del relleno y de Pv sobre el talón (las de `heel_loads`, sin el concreto);
     - la presión del suelo de Bellos y Bakas bajo la base (`case_pressure`, lineal en el largo en contacto);
     - la resultante N.

     Luego el usuario pidió dos esquemas lado a lado en cada figura, e incluir el peso propio:
     - las presiones, también el peso propio del concreto como presión (γc·altura sobre la corona de la pantalla y
       γc·espesor sobre la base);
     - la resultante de cada presión como flecha, con su punto de aplicación, dirección y sentido: el empuje sobre la
       pantalla, los pesos de la pantalla y de la base, el peso del suelo, Pv y N, con los valores y puntos de la
       estabilidad.

     Van en el capítulo del empuje y los casos de carga, y en el resultado como `case_pressures`, con `concrete` y
     `forces` (`domain/retaining_wall/pressures.py`).
  2. Diagramas de V y M de la pantalla, la puntera y el talón (envolvente de los casos mayorados, por metro), con la
     tabla de las secciones críticas, como las combinadas (D-104), en un capítulo «Solicitaciones internas».
  3. Planta: una vista en planta del muro en el DXF y su SVG (el largo, la base, la pantalla y el relleno), sin
     coordenadas globales.
  4. Talón: las cargas según su geometría:
     - el concreto, uniforme;
     - el suelo como la altura de relleno sobre cada x (el rectángulo con AB; con AC, la cuña menos la cuña de concreto
       entre AC y AB, y el triángulo ABC);
     - Pv triangular a lo largo de AC proyectado en planta, o puntual en AB.

     Sus totales y centroides son los de la estabilidad, así que en la cara da lo mismo que antes. Con Rankine y relleno
     horizontal equivale, en cada x, al suelo uniforme sobre el talón.
- **Implementación:**
  - `domain/envelope.py`, con `Envelope` y su armado. Sale de `combined_diagrams.py` y lo usan las dos.
  - `stem_section`: V y M de la pantalla a cualquier altura, con el empuje triangular del relleno que queda encima.
  - `heel_loads` y `heel_section`: el talón a cualquier x. `_heel` de la verificación es `heel_section` en la cara: los
    valores son iguales, salvo diferencias de 1e-15.
  - `toe_section` y `case_pressure`: antes `_toe` y `_pressure`; `toe_shear_section`: la sección a d.
  - `domain/retaining_wall/diagrams.py`: las tres envolventes.
  - Reporte:
    - `diagrams` en el resultado del muro;
    - `wall_load_figures` (una figura por caso) y los diagramas del muro en `figures.py`, con su nota de signos;
    - `Figures` agrupa las figuras de `report_documents`;
    - `_envelope_blocks`, común a las combinadas y al muro, en la memoria;
    - la vista `planta` en `drawing.py`.
- **Control:**
  - Oráculo `derive_wall_diagrams.py` (`tests/oracles/mechanics/wall_diagrams.json`), sin el paquete, con tres casos:
    - el ejemplo 2 (Rankine; el oráculo usa el suelo uniforme y el paquete Chu sobre AC);
    - talón corto con Coulomb;
    - K declarado con contacto parcial.

    En cada uno, la pantalla, la puntera y el talón en varias secciones, a 1e-9.
  - Pruebas:
    - las secciones críticas iguales a las demandas de las verificaciones;
    - V y M nulos en la corona, el borde de la puntera y el extremo del talón;
    - las presiones de cada caso iguales a las de las verificaciones: el empuje lateral, el total del talón y la presión
      del suelo de servicio;
    - las resultantes de los pesos, de Pv y de N en equilibrio vertical;
    - las figuras y el capítulo de la memoria.
  - Cambian las huellas del muro (el resultado, la memoria y el dibujo con la planta). Las de las combinadas no cambian.

### D-174: control de agrietamiento con fs calculado

- **Pedido del usuario (2026-11-26):** donde se revise el agrietamiento, usar fs calculado con el momento sin mayorar y no
  solo el estimado 2/3·fy. Las vigas quedan como están: reciben solo fuerzas mayoradas y no hay momento de servicio.
- **Referencia:** ACI 24.3.2.1 y NSR-10 C.10.6.4: fs se calcula con el momento no mayorado o se permite tomarlo como
  2/3·fy. Los dos están permitidos.
- **Decisiones del usuario:**
  1. Verificación: la mayor de las dos separaciones máximas (con fs calculado y con 2/3·fy). La revisión dice cuál
     gobernó y, si hay momento de servicio, lleva Ms y el fs calculado. Aplica a la fisuración y a la piel de las vigas de
     las zapatas combinadas (viga larga y franjas) y a la pantalla, el talón y la puntera del muro. Sin momento de servicio
     del signo de Mu (las vigas), 2/3·fy.
  2. Diseño de combinadas (también el de tipologías, que usa la misma búsqueda): se corre con los dos fs como tope de la
     separación de las opciones y se queda el de menor costo; la descripción del proyecto diseñado (en la memoria) dice
     cuál se usó. Con fs calculado, el tope usa el As requerido del grupo (el mayor fs que puede tener una opción). La piel
     ya no se topa al proponer: la decide la verificación.
- **Cálculo:** sección fisurada elástica (concreto lineal sin tracción, acero transformado n·As, el acero comprimido no
  cuenta, del lado de la seguridad): `mechanics.flexure.cracked_steel_stress` con franjas y capas, fs en la capa más
  alejada de la cara comprimida; n = Es/Ec con Ec = 4700√f'c (ACI 19.2.2.1(b); NSR-10 C.8.5.1), concreto de peso normal.
  Momento de servicio: el de los casos de servicio declarados con el mismo procedimiento que el mayorado (Wood-Armer en
  la combinada rectangular, el momento volteado en la T, la carga de la franja en las franjas), el mayor del signo de Mu
  en la misma sección. Helpers únicos: `domain.flexure_strength.service_steel_stress` y `crack_limit`.
- **Control:** oráculo `tests/oracles/mechanics/cracked_section.json` (rectangular del manual con fs = 5858 psi, T con el
  eje en el ala y en el alma); el muro (`derived_wall_base.json`) con la mayor de las dos separaciones; la prueba de que la
  viga larga lleva el momento de servicio de su sección.
- **Diferencias:** en los ejemplos de verificación ningún estado cambia; la separación permitida crece (de 1 a miles de
  veces con momentos de servicio pequeños) y nunca baja. En los diseños se eligió 2/3·fy en los dos ejemplos ACI revisados:
  `diseno_combinada` 11 105 453 (antes 11 092 302, +0.12 %, por el camino de la búsqueda heurística: el diseño anterior
  sigue cumpliendo) y `diseno_t_invertida` 8 414 611 (antes 8 418 484, −0.05 %). Con fs calculado como tope salían
  11 212 394 y 8 665 152. El diseño corre las dos búsquedas: tarda cerca del doble.
- **Huellas:** cambian las de las combinadas, las T invertidas y las tipologías (verificación y diseño) en los dos
  perfiles; las de vigas no cambian (sin momento de servicio, la revisión y su nota quedan como estaban).
- **Prueba de tipologías (decisión del usuario):** `test_type_of_two_pairs_passes_for_both` ya no exige que el tipo común
  cueste al menos lo del par más exigente diseñado solo. Con este cambio el tipo halló 18 097 588 y el par solo
  18 150 724: el tipo cumple bajo ese par, pero la búsqueda heurística del par solo no halló esa solución. La desigualdad
  no está garantizada; sí que el tipo cumple con los dos pares y que la agrupación con N = 2 es la menor.
- **Corrección de presentación (con la etapa 5 de D-173):** `Ms` y `fs calculado` de las revisiones de fisuración de las
  combinadas salían en `resultado.json` sin unidad (N·mm y MPa crudos); ahora `Ms [kN-m]` y `fs calculado [MPa]`, con su
  descripción en la memoria. Cambian otra vez las huellas de las combinadas, las T invertidas y las tipologías; el
  cálculo no cambia.

### D-178: `limit` de `bar_options` por designación

- **Fecha:** 2026-12-02
- **Problema** (auditoría del 2026-12-02, encontrado por el agente test-engineer):
  - `design/bars.py` cortaba con `len(options) > limit` después de agregar la opción, y el `break` solo salía del ciclo
    de las separaciones. `limit` se contaba sobre todas las designaciones.
  - En la práctica, la primera designación aportaba `limit + 1` opciones y cada una de las demás solo una (la más
    barata).
  - El docstring decía «limit corta la lista».
  - En los ejemplos congelados no cortaba nunca: los llamadores pasaban 12 × designaciones y, con sus pasos y anchos, una
    designación da como mucho unas 11 separaciones (con un paso de 10 mm pueden ser más de 12). El respaldo uniforme de
    `band_options` (`limit=4`, una designación) devolvía 5.
- **Alternativas evaluadas:**
  - V1: las `limit` más baratas en total. Puede dejar designaciones enteras fuera de la búsqueda.
  - V2: corte estricto en el orden de generación. Deja fuera las designaciones del final del catálogo.
  - V3: hasta `limit` opciones por designación, ordenadas por costo.
  - V1 y V2 se probaron en un worktree: las 86 huellas no cambiaron.
- **Decisión del usuario:** V3.
  - `limit` es el máximo de opciones por designación: las de mayor separación, que son las más livianas de esa
    designación.
  - Las búsquedas pasan `_MAT_TRIES` (12) en lugar de `_MAT_TRIES × n.º de designaciones` (`design/footing/typology.py`,
    `design/pile_cap/search.py`).
  - El respaldo uniforme de `band_options` pasa 4 (`_BAND_TRIES`), como las 4 separaciones de la franja.
- **Por qué no cambia resultados:** dentro de cada designación el peso crece con el orden de generación, así que con 12
  por designación las 12 más baratas del total son las mismas que sin límite. Las búsquedas toman `[:12]` de la lista ya
  ordenada por costo (comprobado en `typology.py` y `search.py`). El único cambio posible es el respaldo de
  `band_options`, de 5 a 4 opciones; con V1 (el mismo cambio en ese punto) las huellas no cambiaron.
- **Control:**
  - `test_limit_counts_per_designation`: cada designación con a lo sumo `limit`, ninguna designación fuera, las más
    livianas de cada una, ordenadas por costo e iguales a la lista sin límite cuando `limit` alcanza.
  - `test_limit_twelve_cuts_without_changing_the_twelve_cheapest` (agregada tras la revisión del PR): con paso de 10 mm,
    `limit` = 12 sí corta y las 12 más baratas del total no cambian. La versión anterior del control usaba datos en los
    que el límite no cortaba, así que no probaba la equivalencia.
  - `test_bar_options_without_moment` (antes `test_caracterizacion_bar_options_without_moment`, de caracterización):
    con `limit` = 4 salen 4 opciones (antes 5); ahora valida esta decisión.
  - Huellas: las 86 pasan sin regenerar (`pytest tests/test_fingerprints.py`, 2026-12-02); ningún resultado cambia.

### D-179: el contacto del muro cita ACI 318-25 13.2.6.1 («bearing effects»)

- **Fecha:** 2026-12-03
- **Problema** (revisión del PR de `mejora/auditoria`, hallazgo 8): en el ACI, D-177 y `docs/formatos/muros.md` decían
  que la estabilidad *y el contacto* de los casos con sismo y de construcción citan 13.2.6.1, pero el código citaba solo
  D-177 o D-052 en el contacto. Faltaba saber si 13.2.6.1 cubre el contacto.
- **Texto de la norma** (captura del usuario): ACI 318-25 13.2.6.1, "Foundations shall be proportioned for bearing
  effects, stability against overturning and sliding at the soil-foundation interface in accordance with the general
  building code."
- **Decisión del usuario:** 13.2.6.1 cubre también el contacto («bearing effects»).
  - En `codes/aci_318_25/retaining_wall.py`, `seismic_contact` y `construction_contact` citan 13.2.6.1 («bearing
    effects»). El método y los límites siguen en D-052 y D-177: la fracción mínima en contacto la declara el usuario.
  - D-070 se corrige para incluir «bearing effects» con la cita textual.
  - Con esto, lo que decían D-177 y `muros.md` sobre el contacto en el ACI queda correcto, sin cambiar su texto.
- **Alcance:** solo los numerales del contacto del muro en los casos con sismo y de construcción, los que viven en el
  perfil. El contacto de los casos estáticos (zapatas y muro) usa `CONTACT_CLAUSE` de `domain/footing/service.py`, común
  a los dos perfiles («D-052, mínimo declarado por el usuario»); no cambia (ver la consulta en el cierre de esta tarea); resuelto en D-206.
- **Control:** `test_each_situation_cites_its_clauses` comprueba que en el ACI los cuatro numerales por situación empiezan
  por 13.2.6.1.
- **Huellas:** se espera que cambie solo `examples/aci_318_25/muros/voladizo/pruebas/muro_sismo.json` (los textos
  `clause` del contacto en el resultado y la memoria), el único ejemplo ACI con casos con sismo o de construcción.

### D-180: diseño del muro en voladizo, fase B1

- **Fecha:** 2026-12-03
- **Pedido del usuario:** la fase B de D-173, el diseño de menor costo del muro en voladizo, cada solución verificada con
  la verificación vigente (estática, sismo de D-177, pantalla y base).
- **Decisiones del usuario (sobre la propuesta del 2026-12-03):**
  1. **Qué busca la etapa B1:** la puntera, el talón, el espesor de la base y el espesor de la pantalla (constante), y el
     refuerzo de cada pieza. Son datos fijos: la altura de la pantalla y del relleno, el talud, la sobrecarga, el suelo,
     la teoría de empuje, el sismo, los casos y los recubrimientos. Las siguientes etapas quedan en la hoja de ruta.
  2. **Pasos y límites:** los declara el usuario en el bloque `retaining_wall_design`, como en las zapatas: mínimo,
     máximo y paso de cada dimensión, los f'c que se prueban y las barras disponibles.
  3. **Qué minimiza:** el costo del concreto (por f'c) más el del acero (por kg), con los precios declarados, como las
     zapatas (D-069); sin excavación, formaleta ni relleno.
  4. **Refuerzo:** las barras para el As requerido de cada pieza, por metro de muro (la pantalla con el momento de la
     unión y de las secciones donde se revisa; el talón y la puntera con el de su cara). En B1 las verticales van
     continuas, sin cortes (D-175); el corte de barras queda pendiente (B2).
  5. **Casos sísmicos y de construcción:** sin trato especial. La solución tiene que pasar todas las revisiones de todos
     los casos declarados, con sus FS y mínimos declarados (D-177).
  6. **Cómo busca:** recorre las geometrías de menor a mayor costo de concreto, filtra primero por estabilidad y
     presiones (lo barato), arma el refuerzo de las que pasan, verifica todo y se queda con la más barata que da PASS;
     se detiene cuando la cota inferior del costo ya no puede ganar. Reporta las alternativas probadas.
  7. **Control** (propuesto; el usuario no lo respondió, queda para su revisión):
     - un oráculo independiente del costo (volúmenes y kilos);
     - pruebas de que la solución verificada da PASS y de que, en una rejilla chica, ninguna geometría más barata pasa
       (con la verificación del propio paquete: es consistencia, no un oráculo independiente);
     - ejemplos de diseño en los dos perfiles, a partir de `muro_voladizo` y `muro_sismo`.
- **Convenciones que se heredan sin decisión nueva:**
  - el gancho de la corona: primero el de 90° y, si no cabe, el de 180° (D-175);
  - el acero del costo: el de la cartilla si el proyecto declara despiece y, si no, el estimado (D-127);
  - un solo f'c por proyecto: gana el de menor costo total con solución para todos los muros (como los cabezales,
    D-141);
  - el costo de cada muro es el de su largo (`length`; sin él, el de 1 m), sin multiplicar por `quantity`, como el
    costo de cada cabezal (D-141).
- **Fuera de B1:** la llave de cortante y la pantalla variable no se admiten en el proyecto de diseño (B2 las busca).
- **Implementación:** `model/retaining_wall_design.py` (el bloque `retaining_wall_design` y los muros sin lo que se
  diseña), `design/retaining_wall/search.py` (la búsqueda), `engine.design_retaining_walls_file` y el comando
  `design-retaining-walls`, que deja `proyecto.json` (el proyecto de verificación con los muros diseñados) y
  `resumen.json` (las geometrías probadas por f'c).
- **Control (hecho como se propuso en el punto 7, 2026-12-04):**
  - el oráculo independiente del costo, `tests/oracles/derive_wall_cost.py` → `tests/oracles/mechanics/wall_cost.json`
    (concreto, acero estimado y costo por metro de tres muros);
  - `tests/test_retaining_wall_design.py`: la solución diseñada verifica en PASS, y en una rejilla chica, sin poda,
    ninguna geometría más barata pasa (consistencia con la verificación del paquete);
  - ejemplos `diseno_muro_voladizo.json` y `diseno_muro_sismo.json` en los dos perfiles, con sus copias congeladas en
    `pruebas/` y sus cuatro huellas nuevas (las demás no cambian).
- **Límite conocido (resuelto por D-181):** en las situaciones de construcción mayoradas de `muro_sismo.json` el talón
  quedaba con el momento invertido, que la fase A dejaba en BLOCKED, y ninguna geometría pasaba. Con D-181
  `diseno_muro_sismo.json` lleva sus nueve situaciones.

### D-181: momento invertido de la base del muro en voladizo

- **Fecha:** 2026-12-04
- **Problema:** en la construcción sin relleno el talón solo carga su concreto y la presión del suelo lo flexiona hacia
  arriba: la tracción queda abajo. Lo mismo puede pasarle a la puntera, con la tracción arriba. La fase A (D-173) dejaba
  todo momento de signo contrario de la base en BLOCKED, y el diseño B1 (D-180) no tenía solución con esos casos.
- **Norma:** la flexión es la de siempre (ACI 22.3; NSR-10 C.10) en la cara de la pantalla (ACI 13.2.7.1; NSR-10
  C.15.4.2). Es criterio qué barras toman ese momento y qué revisiones se agregan.
- **Decisión del usuario (alternativa B de la consulta del 2026-12-04):** como la pantalla en D-177, punto 10, el momento
  invertido se revisa con las barras transversales de la otra cara, que van de la puntera al talón (D-175):
  1. El talón con M < 0, con `base.bottom` («talon, cara inferior»). La puntera con M < 0, con `base.top` («puntera, cara
     superior»).
  2. Con esos casos mayorados se revisan la flexión, la deformación neta y el cortante. Cada caso va con la cara que
     tracciona según el signo de su momento: en la cara de la pantalla para la flexión y en la sección del cortante para
     el cortante.
  3. El agrietamiento de esas barras con el mayor momento invertido de servicio (la regla de D-174).
  4. El desarrollo de esas barras a cada lado de la cara de la pantalla, con el lado más corto menos el recubrimiento.
     En el muro sin puntera queda el espesor de la pantalla menos el recubrimiento.
  5. No hay mínimo ni separación nuevos: esas barras ya los cumplen en su propia pieza.
- **Observación del usuario:** la construcción sin relleno puede tener sismo. Esa combinación ya existe desde D-177
  (`kh_construction` y `kv_construction`, en los cuatro sentidos, de servicio y mayorada), y la revisión nueva aplica a
  todas las situaciones sin relleno, con sismo y sin él.
- **Implementación:** `domain/retaining_wall/base.py` (`HEEL_BOTTOM`, `TOE_TOP`, `inverted_moments` y las verificaciones
  nuevas en `_strength_checks`, `_detailing_checks` y `_development_checks`). En el diseño
  (`design/retaining_wall/search.py`), las verificaciones nuevas avanzan la opción de las barras inferiores o superiores.
- **Oráculo:** `derive_wall_seismic.py` calcula el talón y la puntera en la construcción sin relleno (solo el concreto,
  con el kv de construcción). Agrega la sección `base_construction` con dos situaciones mayoradas, ambas con el talón
  invertido (−1.24 y −23.74 kN·m/m). Los valores anteriores no cambian. Las pruebas, en `test_retaining_wall_seismic.py`:
  el talón contra el oráculo, las verificaciones nuevas con el As de `base.bottom` y sin BLOCKED, y el desarrollo sin
  puntera.
- **Ejemplos y huellas (cambio registrado):**
  - `muro_sismo.json`: el talón invertido de las tres situaciones de construcción mayoradas que lo invierten pasa de
    BLOCKED a PASS («Flexion talon, cara inferior», con φMn = 320.8 kN·m/m frente a Mu de hasta 20.6). Se suman el
    cortante, el agrietamiento con el momento de servicio invertido y el desarrollo de las barras inferiores (599.5 ≤
    1066.8 mm).
  - `diseno_muro_sismo.json`, de iterar y su copia congelada: vuelve a llevar las nueve situaciones. La solución no
    cambia (f'c 21 MPa; puntera de 800, talón de 2200, pantalla de 300 y base de 400 mm).
  - Cambian las huellas de `muro_sismo` y `diseno_muro_sismo` en los dos perfiles; las demás no cambian.

### D-182: los nudos de ETABS se nombran por su Unique Name, no por su Label

- **Fecha:** 2026-12-04
- **Problema:** la importación de zapatas nombraba cada zapata aislada `<tipo>-<Label>` (D-055) y cada columna del
  diseño por tipologías (y de sus pares en combinada) con el Label del nudo. En ETABS el Label puede repetirse entre
  pisos (el mismo punto en dos niveles), así que dos apoyos de un mismo tipo podían salir con el mismo nombre. El Unique
  Name no se repite, y es con el que el importador ya busca las cargas.
- **Decisión del usuario (criterio del repo):** todo nombre que salga de un nudo de ETABS usa su Unique Name; el Label
  no se usa. Las zapatas aisladas importadas se llaman `<tipo>-<Unique Name>` (reemplaza el id de D-055), y las columnas
  del diseño por tipologías y de los pares en combinada (D-153), `<Unique Name>`. La columna `Label` deja de ser
  obligatoria en los Excel de *Joint Reactions*. Las plantillas ya ligaban los nudos por Unique Name
  (`etabs_unique_names`, `etabs_unique_name`, `column_unique_name`) y los cabezales nombran sus pilotes y columnas
  con lo declarado, así que no cambian.
- **Implementación:** `io/etabs/footings.py` (`_Joint` sin `label`; los tres nombres con `unique_name`;
  `REQUIRED_COLUMNS` sin `Label`). Pruebas: `test_footings_input.py` (la zapata del nudo con Unique Name 10 y Label 7 se
  llama `Z1-10`) y `test_footing_design.py` (las columnas `10` y `11`). Formato: `docs/formatos/etabs.md`.
- **Huellas (cambio registrado):** cambian solo en los ejemplos que importan zapatas de ETABS: los nombres de las
  zapatas y las columnas en la memoria, la cartilla, el dibujo y la planta de localización. No cambia ningún cálculo.
- **Regla para lo que venga:** un elemento nuevo que se importe de ETABS (vigas, columnas, muros) toma su nombre del
  Unique Name.

### D-183: FS al volcamiento del muro con el empuje sísmico como una sola fuerza

- **Fecha:** 2026-12-04
- **Problema:** con sismo (D-177), cada fuerza horizontal se clasificaba por su sentido. En el escenario 2 (inercias hacia
  el relleno) el volcamiento es alrededor del extremo del talón y el empuje estático Pa resiste. Cuando el incremento
  ΔPae sale negativo (con Coulomb, o con el talón corto sobre AC), se clasificaba aparte y sumaba al momento volcador,
  como si fuera otra fuerza. Pero Mononobe–Okabe da un solo Pae = Pa + ΔPae; la separación solo sirve para ubicar el
  punto de aplicación (Seed y Whitman). El momento neto, la excentricidad y las presiones no dependen de la
  clasificación; el FS sí. Pendiente «por definir» del ROADMAP (revisión del 2026-12-02).
- **Norma:** ni el ACI 318-25 ni la NSR-10 (Título H) definen cómo se reparten las fuerzas entre Mr y Mo. Es criterio,
  con Das (2016, §12.8 y §13.5) como apoyo.
- **Decisión del usuario (alternativa B de la consulta del 2026-12-04):**
  1. El empuje del relleno y su incremento sísmico (Pa + ΔPae) son un solo cuerpo, y lo mismo el de la sobrecarga
     (Pq + ΔPq). Su momento horizontal neto alrededor del pivote va a Mo si vuelca y a Mr si restituye.
  2. Las verticales siguen como en D-177: todas en Mr con su signo (equivale a W·(1 − kv), como Das).
  3. Cada inercia horizontal kh·W se clasifica sola.
- **Consecuencia de implementación:** cada cuerpo se clasifica por el signo de su momento horizontal alrededor del pivote,
  no por el sentido de la fuerza. Las dos cosas coinciden salvo para una fuerza aplicada por debajo del pivote (z < 0).
  El único caso es la inercia de la llave de cortante: hacia afuera y por debajo del borde de la puntera, restituye.
  Antes entraba en Mo con signo negativo; ahora va a Mr. Es una corrección menor (0.15 kN·m/m en el caso del oráculo).
- **Implementación:** `domain/retaining_wall/stability.py` (`wall_resultant`, con `_THRUST_BODY`) y el texto de método de
  la memoria (`reporting/document.py`). Los casos sin sismo no cambian: allí Pa y Pq son cuerpos solos.
- **Oráculo (cambio registrado de `tests/oracles/mechanics/wall_seismic.json`):** `derive_wall_seismic.py` agrupa
  Pa + ΔPae y Pq + ΔPq con la misma regla. Cambian dos casos:
  - «D+H+E escenario 2, kv abajo» (talón sobre AB, ΔPae < 0): FS al volcamiento de 9.37 a 10.75 (Mo de 113.74 a
    97.58 kN·m/m);
  - «llave», el escenario 1 con llave: de 2.9973 a 2.9966, por la inercia de la llave.

  Los demás valores no cambian.
- **Ejemplos y huellas (cambio registrado):**
  - `muro_sismo` (los dos perfiles): el FS al volcamiento de «D+H+E escenario 2, kv arriba» pasa de 4.72 a 5.20
    (Mr 304.5 → 297.1 y Mo 64.6 → 57.1 kN·m). La excentricidad, las presiones y los estados no cambian.
  - `diseno_muro_sismo` (los dos perfiles): los mismos valores en su resultado; el diseño elegido no cambia.
  - Los demás muros cambian solo en el texto de método de la memoria. Las demás huellas no cambian.

### D-184: módulo de bielas y tirantes (STM): método, alcance y fases

- **Fecha:** 2026-12-04
- **Contexto:** módulo nuevo que genera el modelo de bielas y tirantes automáticamente (ground structure y LP), a partir
  de los artículos de `references/stm/`, resumidos en `docs/stm/NOTES.md`. Plan, API y criterios de aceptación en
  `docs/stm/SPEC.md`.
- **Decisiones del usuario:**
  1. Método: ground structure con el LP de volumen mínimo (Xia et al. 2024, ec. 1; He, Gilbert y Song 2019). Varias
     combinaciones en un solo LP (aᵢ ≥ |qᵢ,k|/σ para toda combinación k); MOST (Xia et al. 2022) solo para comparar.
  2. Solver: `highspy` detrás de una interfaz `solve_lp()`, con `scipy.optimize.linprog` de respaldo. HiGHS también
     para el MILP opcional (F4c).
  3. Objetivo: el de Xia et al. (2024), Σ l·(q⁺/σt + q⁻/σc), con `w_steel` (1 por omisión) solo para sensibilidad. Sin
     precios en el LP; el costo, en una fase F8 (ciclo externo sobre las dimensiones, con el acero real del despiece y
     las verificaciones de F5), con prioridad en cabezales.
  4. Tensiones del LP: σc = φ·0.85·βs·f'c con βs = 0.75 por omisión (supone el refuerzo distribuido de ACI 23.5),
     σt = φ·fy, φ = 0.75, todo parametrizable. Las verificaciones normativas (F5) siguen siendo obligatorias.
  5. Fases: F1 ground structure, F2 LP con una carga (con *member adding*), F3 combinaciones, F4a costo por nudo, F4b
     optimización geométrica, F4c MILP sin cruces (opcional), F5 verificaciones ACI 318-25 cap. 23 y NSR-10 Apéndice
     C-A, F6 SVG y memoria, F7 3D y cabezales, F8 costo. Primero 2D; F1–F3 son la prioridad actual.
  6. Cargas distribuidas y placas como tramos repartidos en varios nudos desde F2; el ancho de placa, para los nudos en F5.
  7. Nombres: carpeta `stm/` y tipo de proyecto `strut_and_tie`.
  8. Sin NLFEA; validación contra lo publicado. NOTES.md versionado con palabras propias; los PDF, solo en `references/`.
  9. Reglas de trabajo del módulo en CLAUDE.md («Módulo STM»).
- **Norma:** los valores de βs, βn, φ y las demás reglas del capítulo 23 del ACI 318-25 y del Apéndice C-A de la NSR-10
  se leen de los PDF de cada perfil en F5; [M-3] usa los de ACI como valores por omisión del LP y se revisan entonces
  por perfil.
- **Abiertas (SPEC):** el respaldo de scipy en `pyproject.toml`, la formulación de `w_steel` con una o dos áreas por
  barra y el solver de F4b.

### D-185: STM, fase F1: dominio efectivo, malla y ground structure

- **Fecha:** 2026-12-04
- **Alcance:** `mechanics/stm/domain.py` y `mechanics/stm/ground.py` (sin entrada, engine ni LP todavía); plan aprobado
  con ajustes del usuario.
- **Criterios (decisiones del usuario en el plan y en la consulta de F1):**
  1. Recubrimiento: `cover` es la distancia de la cara al centroide del tirante (recubrimiento libre + estribo + db/2).
     El dominio efectivo es el contorno corrido `cover` hacia adentro y las aberturas corridas `cover` hacia afuera
     (Xia et al. 2024). Error claro si el contorno degenera o si una abertura ampliada toca o sale del contorno
     retranqueado.
  2. Puntos de carga y apoyo: el declarado en una cara se proyecta `cover` perpendicular a esa cara (no al punto más
     cercano); en una esquina, al vértice retranqueado; uno interior no se mueve. Se guardan el original, el proyectado
     y el desplazamiento; F5 revisa el nudo en la cara real con el original y el ancho de placa.
  3. Malla: origen en la esquina inferior izquierda de la caja del dominio retranqueado, ajustada por eje
     (n = ⌈L/spacing⌉, s = L/n; `spacing` es la separación máxima), para que las filas y columnas extremas caigan en las
     líneas de tirante. Con cover = 0 y dimensiones múltiplos de `spacing`, es la malla de He, Gilbert y Song (2019).
  4. Tolerancia geométrica explícita: 1e-9 × la separación de la malla (o el tamaño del dominio) en colinealidad,
     coincidencias y «sobre el borde».
  5. Barras: todos los pares dentro del dominio (pueden ir por el borde de una abertura); sin solapes por omisión (mcd de
     los índices de la malla, más las barras que pasan por un punto extra); un punto extra a menos de la tolerancia de un
     nudo se ajusta a él; `overlapping=True` conserva los solapes (F4a, F4c).
  6. B genérica en `dim` (forma dim·n × m) y tipos con coordenadas en tuplas, para F7.
- **Oráculo:** `tests/oracles/derive_stm_ground.py` → `tests/oracles/mechanics/stm_ground.json`, conteos por fuerza
  bruta que reproducen los publicados por He, Gilbert y Song (2019, Tabla 1): 231 / 861 / 1891 nudos y 16 290 / 225 848
  / 1 086 938 barras; HGS-6 (40 × 20 con hueco): 690 nudos y 69 450 barras (114 448 con solapes).
- **Pruebas:** `tests/test_stm_ground.py` (20). 60 × 30 en 1.9 s en Python puro: no hace falta numpy en F1.
- **Pendientes registrados:** en contornos no rectangulares, las caras interiores pueden no coincidir con filas o
  columnas de la malla (se revisa con F4b). Para F2: el STM requiere el extra `opt` (decisión preliminar) y hay que
  anular f en los grados restringidos (o quitar esas filas de B) para que una carga sobre un nudo apoyado no vuelva
  infactible el LP.

### D-186: STM, fase F2: LP de volumen mínimo con dos áreas y member adding

- **Fecha:** 2026-12-05
- **Alcance:** `mechanics/stm/solver.py`, `loads.py` y `layout.py` (neutros, sin φ ni numerales; sin entrada, engine ni
  memoria todavía), el extra `opt` de `pyproject.toml` y la SPEC; plan aprobado con ajustes del usuario.
- **Criterios (decisiones del usuario):**
  1. scipy entra al extra `opt` fijado con ==, como highspy: `scipy==1.18.1` (requiere numpy ≥ 2.0 y < 2.8; el que trae
     highspy es 2.5.4). El STM requiere `opt`: sin él, `SolverUnavailable` con «El modelo de bielas y tirantes necesita
     el extra opt: pip install structurelab-rc[opt]».
  2. Dos áreas por barra: q_k ≤ σt·a_t y −q_k ≤ σc·a_c para toda combinación k, con objetivo
     min Σ l·(w_steel·a_t + a_c). a_t se reporta como el área de acero del tirante y a_c como la de concreto de la biela.
     Con una carga y w_steel = 1 da el volumen del LP de un área de Xia et al. (2024), ec. 1 (probado en todos los casos)
     y sus fuerzas donde la solución es única. `volume` = Σ l·(a_t + a_c), sin w_steel; el objetivo del LP va aparte.
  3. Grados restringidos: f se anula en ellos (el LP solo tiene las filas de equilibrio de los grados libres) y las
     reacciones son R = B_completa·q − f con la f original: la fuerza del apoyo sobre el elemento, del equilibrio del
     nudo B·q = f + R. Una carga sobre un nudo apoyado pasa entera a su reacción. Se reportan por nudo.
  4. Tensiones: σt y σc entran como números en F2; las del perfil normativo, con sus numerales, se calculan en F5.
  5. Tramos: solo carga uniforme en F2. Cada nudo del tramo toma la carga total por su longitud tributaria real, la
     mitad de la distancia a cada vecino sobre el tramo (regla del trapecio: suma y centroide exactos). Los extremos del
     tramo deben ser nudos. Un apoyo en tramo restringe todos sus nudos y su reacción se reporta por nudo; riesgo para
     F5: el nudo de apoyo se revisa con la reacción total y el ancho de placa.
  6. Óptimos múltiples: en HGS-1 y FG-2 se comparan entre backends (y entre una y dos áreas) solo el volumen, el
     equilibrio y que cada barra trabaje a su tensión límite; las fuerzas y los duales, solo en los casos pequeños del
     oráculo, de solución única.
- **Duales:** una sola convención en `solve_lp()`, ∂objetivo/∂(lado derecho) de cada fila (row_dual de HiGHS, marginals
  de linprog), verificada en un LP de 2 × 2 resuelto a mano con los dos backends. Los de las filas de equilibrio son los
  desplazamientos virtuales u_k.
- **Member adding** (He, Gilbert y Song 2019, sección 3.3):
  - conjunto inicial: las barras de largo ≤ `initial_length` (en HGS-1, la diagonal de la celda, √(sx² + sy²));
  - criterio de dos áreas, de la dualidad del LP: la barra potencial i viola si
    ε_t = σt·Σ_k (B_iᵀu_k)⁺ / (w_steel·l_i) > 1 + 10⁻⁴ o ε_c = σc·Σ_k (B_iᵀu_k)⁻ / l_i > 1 + 10⁻⁴; con una carga y
    w_steel = 1 es el ε de HGS19;
  - se agregan las Δm más violadas, ec. 7 del artículo con α = β = 0.05 y m_P = las barras potenciales fuera del
    conjunto (resuelve el [VERIFICAR] de NOTES a favor del artículo); tope de 100 iteraciones, con aviso;
  - el LP usa el punto interior de HiGHS. Las iteraciones van sin crossover: sus duales, centrales, certifican el
    óptimo cuando ninguna barra viola el criterio (los de un vértice, extremos, marcan violaciones espurias: con
    crossover en cada iteración, 40 × 20 pedía 33 a 81 iteraciones). Se cierra con el LP del mismo conjunto activo con
    crossover, para que la solución sea un vértice. scipy (`highs-ipm`) siempre hace crossover. Aceptado por el
    usuario (2026-12-05);
  - comprobación (decisión del usuario): el volumen del vértice final debe ser el del punto interior, con tolerancia
    relativa 10⁻⁶; si difiere, el resultado lleva un aviso. En HGS-1 la diferencia fue 5.7·10⁻¹⁰ (20 × 10), 7.1·10⁻⁹
    (40 × 20) y 3.8·10⁻⁹ (60 × 30, con `STRUCTURELAB_SLOW=1 pytest -m slow`, 2026-12-05: 1 passed en 105 s).
- **Tiempos** (este PC, highspy, un hilo): con el símplex que HiGHS elige por omisión, el LP completo de 20 × 10 tardaba
  unos 115 s; con el punto interior, 4.1 s.

  | HGS-1 | Barras potenciales | Sin member adding | Con member adding | Iteraciones | Volumen (P·L/σ) |
  | --- | --- | --- | --- | --- | --- |
  | 20 × 10 | 16 290 | 4.1 s | 1.2 s | 12 | 7.0747 |
  | 40 × 20 | 225 848 | 150 s | 13 s | 9 | 7.0454 |
  | 60 × 30 | 1 086 938 | — | 106 s | 10 | 7.0376 |

  El member adding se adopta: reduce el tiempo sin cambiar el volumen. El LP de 60 × 30 pasa del umbral de ~60 s: su
  prueba lleva `@pytest.mark.slow` (marcador registrado en `pyproject.toml`) y se omite salvo con `STRUCTURELAB_SLOW=1`.
  El conteo de 60 × 30 de F1 (`test_stm_ground.py`, unos 2 s) sigue corriendo siempre.
- **Validación:** HGS-1 a 4 cifras con y sin member adding; FG-2 (Fairclough y Gilbert 2020; dominio de 5d × 4d, malla de
  11 × 9 = 99 nudos, apoyos en (0, d) y (0, 3d), carga 2Q en (5d, 2d)) da 40.45·Q·d con los dos backends, lo que resuelve
  el [VERIFICAR] de la malla en NOTES.
- **Oráculo:** `tests/oracles/derive_stm_layout.py` → `tests/oracles/mechanics/stm_layout.json`: el óptimo por
  enumeración de los subconjuntos de barras con submatriz de equilibrio no singular (barra a tracción y a compresión,
  ménsula de dos barras con σt ≠ σc y viga con dos cargas sobre apoyo articulado y deslizante), todos de solución única.
- **Pruebas:** `tests/test_stm_layout.py` (30; una omitida, 60 × 30).

### D-187: STM, fase F3: varias combinaciones de carga

- **Fecha:** 2026-12-05
- **Alcance:** `mechanics/stm/layout.py` (formulaciones, combinación que manda y escalado), `loads.py` (`combine`) y
  `combinations.py` (RREF y MOST), neutros; sin entrada, engine ni memoria todavía. Plan aprobado con ajustes del
  usuario.
- **Criterios (decisiones del usuario):**
  1. Formulación principal: un solo LP con K combinaciones, a_t y a_c comunes y q_k por combinación (D-186).
  2. Entrada: cargas base L_j y la matriz Ψ, C_i = Σ_j ψ_ij·L_j (Xia, Langelaar y Hendriks 2022, ec. 1–2 y 6), pensando
     en las combinaciones de la NSR-10 y del ACI en F5.
  3. MOST (X22, ec. 7, 8 y 11) solo como utilidad de comparación: la RREF exacta de Ψ (en fracciones) da la base Ψr
     (B = Ψr·L) y Ψ′ (C = Ψ′·B, ψ′_ij = ψ_i,pivote_j). El modelo compuesto resuelve un LP por vector base y arma cada
     combinación por superposición exacta, q_i = Σ_j ψ′_ij·q_j, con a_t = máx_i(q_i)⁺/σt y a_c = máx_i(q_i)⁻/σc por
     barra (no la suma de áreas). Es una cota superior del LP conjunto. MOST vale para cualquier combinación lineal de
     las bases, incluido el signo opuesto, porque cada Φ(B_j) vale para cualquier magnitud y sentido de su vector
     base; el LP conjunto vale solo para las combinaciones declaradas.
  4. Salida: por barra, la combinación de la mayor tracción (`tension_combination`) y la de la mayor compresión
     (`compression_combination`); las que trabajan a las dos son `mixed` y se listan en `LayoutResult.mixed`.
  5. Formulación `single_area` (respuesta a la consulta de F3), solo para validar contra lo publicado: un área por
     barra, −σc·a ≤ q_k ≤ σt·a (He, Gilbert y Song 2019, ec. 2–4; Xia et al. 2024, ec. 1), con el ε de HGS19 en el
     *member adding*, ε = Σ_k máx(σt·B_iᵀu_k, −σc·B_iᵀu_k)/l. `w_steel ≠ 1` es un error. El área única va en
     `LayoutResult.areas` y `Member.area`, sin duplicarla; `steel_areas`, `concrete_areas` y `steel_volume` quedan en
     None. **F5 debe rechazar los resultados de `single_area`.** `two_areas` sigue siendo la formulación de diseño.
- **Por qué difieren con varias cargas:** en `two_areas`, una barra que cambia de signo entre combinaciones paga acero
  (su mayor tracción) y concreto (su mayor compresión); en `single_area`, una sola área cubre las dos. Con una carga, o
  sin barras que cambien de signo, coinciden. FG-1 con 152 nudos: `single_area` da 2.121 / 2.072 / 2.000 (θ = π/4, 3π/8
  y π/2, los publicados) y `two_areas`, 2.83 / 2.92 / 2.75.
- **Validación con `single_area`:**
  - FG-1 (Fairclough y Gilbert 2020, Tabla 1, sin límite de complejidad): nudos de apoyo cada 0.02d en x = 0 entre
    −1.5d y 1.5d y la carga Q en (d, 0); P1 a θ y P2 a θ − π/2 (la convención que reproduce la tabla; resuelve el
    [VERIFICAR] de NOTES).
  - Voladizo de Chan con dos casos de carga (He y Gilbert 2015, Fig. 12a, leída del PDF a pedido del usuario): dominio
    de 1.5L × L con todo el borde izquierdo empotrado, P hacia arriba en la esquina superior derecha y Q = P hacia
    abajo en la inferior derecha, en casos separados; malla de 30 × 20. El LP da 5.2450·P·L/σ, el publicado (exacto
    5.229085649).
- **Validación con `two_areas`, por propiedades** (tolerancia relativa explícita de 10⁻⁶, decisión del usuario), en la
  viga X22-1 (1600 × 1200 mm, apoyos a 100 de cada extremo, C1–C4 con Ψ; L3 como par vertical de 312.5 kN según la
  Fig. 18 de X22, solo para las propiedades; malla de 200 mm):
  - equilibrio en las cuatro combinaciones;
  - máx_k V_k ≤ V_conjunto ≤ Σ_k V_k;
  - V_conjunto ≤ V_MOST y V_two ≥ V_single;
  - el mismo volumen con y sin *member adding*;
  - con combinaciones proporcionales, el volumen de la mayor; con K = 1, el de F2.
- **FG-3 descartado como prueba:** el LP solo se publica como «+2.3 %» sobre V_T, redondeado, y no queda claro si los
  90 nudos son el dominio completo o la mitad con simetría.
- **Escalado del LP:** se resuelve adimensional, con las fuerzas divididas por máx|f| y las longitudes por la barra más
  larga; ε no cambia (B_iᵀu/l es invariante) y los resultados vuelven a las unidades de la entrada. Con fuerzas en N y
  longitudes en mm (las internas del repo), el punto interior tarda la mitad (X22-1 con malla de 100 mm: 216 s → 106 s).
  Con K = 4 el LP es cuatro veces más grande que con una carga: X22-1 con malla de 100 mm sigue siendo lento (25
  iteraciones de *member adding*, unos 4 s por LP). Prueba: la viga X22-1 en N-mm-MPa y en kN-m-kN/m² da el mismo
  volumen convertido (tolerancia relativa 10⁻⁶).
- **Riesgo para F5 (decisión del usuario):** el tamaño del LP con muchas combinaciones de la NSR-10. Idea a evaluar en
  el plan de F5: resolver con un subconjunto de combinaciones, verificar las demás con el diseño obtenido y agregar solo
  las violadas, como un *member adding* sobre las combinaciones (SPEC, riesgo 11).
- **Oráculo:** `tests/oracles/derive_stm_combinations.py` → `tests/oracles/mechanics/stm_combinations.json`:
  - la RREF exacta de X22 ec. 12 (rango 4, B = {L1 + L2}, {L3}, {L4 + L5}, {L6}) y de la Tabla 1 (rango 3);
  - el LP de varias cargas en las dos formulaciones por enumeración de los vértices de la función de volumen (convexa
    y lineal a trozos en el espacio nulo de B): FG-1 reducido a tres barras con θ = π/2 y π/4, una ménsula isostática
    cuyas barras cambian de signo (99 frente a 66) y combinaciones proporcionales.
  - Al primer cálculo, el caso π/4 con `single_area` dio 2.828 en el oráculo y 2.121 en el LP. El error estaba en el
    oráculo: faltaban los planos de quiebre q_k + q_k′ = 0 cuando σt = σc. Corregido antes de congelarlo; ahora da
    2.12132, que es además el publicado para FG-1.
- **Tiempos** (este PC; el equipo estuvo unas 3 veces más lento durante parte de la fase): Chan, unos 48 s (93 s con el
  equipo cargado); el resto de las pruebas de F3, pocos segundos.
- **Pruebas:** `tests/test_stm_combinations.py` (33).

### D-188: STM, fase F4a: costo por nudo (longitud de nudo de Parkes)

- **Fecha:** 2026-12-05
- **Alcance:** `mechanics/stm/layout.py` (costo por nudo y métricas) y `ground.py` (bandera `overlapping`), neutros; sin
  entrada, engine ni memoria todavía. Plan aprobado por el usuario.
- **Criterios (decisiones del usuario):**
  1. Objetivo con l̃ = l + s (Parkes; He y Gilbert 2015, sección 3; He, Gilbert y Song 2019): `two_areas`,
     Σ l̃·(w_steel·a_t + a_c); `single_area`, Σ l̃·a. El volumen reportado es Σ l·a, sin s; `objective` es el del LP.
     El ε del *member adding* usa l̃ (es la restricción dual de cada barra con su costo en el objetivo); el conjunto
     inicial se filtra por la longitud real.
  2. s = `LayoutOptions.joint_fraction` × la mayor dimensión de la caja de los nudos de la ground structure (la del
     dominio efectivo; `characteristic_length`). Por omisión 0: F2 y F3 no cambian.
  3. Con s > 0 la ground structure debe tener las barras solapadas (`ground_structure(..., overlapping=True)`, decisión
     de F1): sin s la barra larga equivale a las cortas alineadas, con s es más barata. `GroundStructure.overlapping`
     lo registra y `optimize_layout` da `ValueError` si falta, o si la fracción es negativa.
  4. Métricas en `LayoutResult`: `joint_length` (s absoluta), `active_bars` (los miembros, área > umbral·máx),
     `active_nodes` (los nudos que tocan algún miembro) y `ties` (los miembros a tracción: `tie` o `mixed`).
- **Comprobación del vértice final (cambio frente a D-186):** se compara el objetivo del LP final con crossover con el
  del punto interior, ya no el volumen: con s > 0 (o w_steel ≠ 1) dos óptimos del LP pueden tener distinto volumen
  real. Con s = 0 y w_steel = 1 es lo mismo que antes.
- **Monotonía (demostración):** sean (V₁, N₁) y (V₂, N₂) el volumen y N = Σ a de los óptimos con s₁ < s₂. Por
  optimalidad de cada uno frente al otro, V₁ + s₁N₁ ≤ V₂ + s₁N₂ y V₂ + s₂N₂ ≤ V₁ + s₂N₁. Sumadas,
  (s₂ − s₁)(N₂ − N₁) ≤ 0, así que N no crece con s; y de la primera, V₂ ≥ V₁ + s₁(N₁ − N₂) ≥ V₁. El volumen real
  no decrece con s, y el objetivo tampoco (V₂ + s₂N₂ ≥ V₂ + s₁N₂ ≥ V₁ + s₁N₁).
- **Geometría de los casos de HG15** (leída del PDF `references/STM/SMOGeometryOptimization_Part2.pdf`, autorizado por
  el usuario; resuelve el [VERIFICAR] de NOTES para Hemp y Michell; el arco de Hemp queda pendiente). En HG15,
  s = c·L usa la L de cada figura; la fracción del módulo se refiere a la caja modelada:
  - Hemp (Fig. 6a, sección 4.1): medio dominio antisimétrico L × L/2 (eje en y = 0), articulación en (0, L/6), los nudos
    del eje restringidos en x, P hacia abajo en (L, 0); malla 30 × 15. s = 0.006L → fracción 0.006.
  - Chan (Fig. 12a): ya en D-187. s = 0.015L con caja 1.5L → fracción 0.01.
  - Michell, φ = 90° (Fig. 10, Tabla 3): 2L × 2L con articulaciones en (0, L) y (2L, L) y P vertical en (L, L); malla
    60 × 60. Se modela el medio dominio antisimétrico 2L × L bajo el eje y = L (malla 60 × 30). s = 0.01L con caja 2L
    → fracción 0.005.
  - Antisimetría: en los nudos del eje la mitad simétrica da el equilibrio horizontal (se restringe x) y las barras del
    eje no trabajan. Con la carga P completa sobre el medio modelo el volumen es el de la estructura entera (V es lineal
    en P y cada mitad lleva P/2); HG15 cita el volumen de la estructura entera.
- **Resultados con `single_area` y *member adding*** (L = 30 en Hemp y Michell, 20 en Chan):
  - Hemp: 4.3541 sin s y 4.3863 con s = 0.006L, los publicados; 183 → 16 barras, 117 → 11 nudos, 111 → 10 tirantes.
    Con la malla sin solapes hay 74 993 barras frente a las 74 655 de la Tabla 1 de HG15; el volumen coincide y el
    conteo no se usa (NOTES ya advierte que los conteos de HG15 son inconsistentes).
  - Chan con s = 0.015L: 5.2712, el publicado (27 barras; prueba lenta, 137 s).
  - Michell con s = 0.01L: 2.585606, el publicado 2.5856 (2.3·10⁻⁶ relativo); 11 barras, 8 nudos y 6 tirantes (prueba
    lenta, 263 s).
  - **Diferencia reportada al usuario:** Michell sin s da 2.57704 frente al 2.5771 publicado (2.5770 frente a 2.5771 a
    cuatro cifras). Posibles causas: la tolerancia del solver de HG15 (MOSEK), su redondeo, o el modelado del apoyo
    (HG15 sustituye un grado del apoyo por una reacción P·cos φ/2 en la optimización geométrica; con φ = 90° es nula).
    No hay prueba de Michell sin s.
  - **Tolerancia de Michell (decisión del usuario):** la prueba con s = 0.01L compara con tolerancia relativa de 10⁻⁴,
    no a cuatro cifras redondeadas: la diferencia sin s, de unos 2·10⁻⁵ relativo, es del orden de la tolerancia de
    MOSEK, y el redondeo a cuatro cifras puede caer del otro lado. Hemp y Chan siguen comparando a cuatro cifras.
- **HGS19:** solo HGS-2 (HGS-1 con s = 1) usa costo por nudo y no publica volumen. Entra como prueba de propiedades en
  `two_areas`: con s = 1 (fracción 0.05) quedan 8 barras, 6 nudos y 4 tirantes, frente a 189, 119 y 93 con s = 0;
  volumen 72.2 frente a 70.747.
- **Propiedades probadas** (tolerancia relativa 10⁻⁶): con s = 0, el resultado de F2/F3 (las barras solapadas son
  redundantes); V y el objetivo no decrecen con s (HGS-1 con fracciones 0, 0.01, 0.05 y 0.1); con s grande, menos
  barras y nudos y no más tirantes; objective = Σ (l + s)·(w·a_t + a_c) y volume = Σ l·(a_t + a_c) con w_steel = 2;
  *member adding* con ε en l̃ = LP completo; `two_areas` con s > 0 en equilibrio en las cuatro combinaciones de X22-1
  (malla de 400 mm con solapes); las métricas cuentan los miembros.
- **Oráculo:** `tests/oracles/derive_stm_joint.py` → `tests/oracles/mechanics/stm_joint.json` (nuevo; el congelado
  `stm_layout.json` no cambia). Enumeración de vértices con objetivo l + s (reutiliza la eliminación de Gauss y las
  columnas de B de `derive_stm_layout.py`); reporta el objetivo, el volumen real y la unicidad. Casos: tres nudos
  alineados con la barra solapada (s = 0, empate; s = 0.5, solo la barra larga, volumen 2 y objetivo 2.5) y la viga de
  dos cargas de F2 con las barras solapadas de la base (s = 0, 1 y 10). Con empate solo se compara el objetivo.
- **Tiempos** (este PC): Hemp, unos 9 s sin s y 21 s con s; HGS-1, 2 a 8 s por caso; las lentas, Chan 137 s y
  Michell 263 s (unos 1.8 millones de barras potenciales con solapes).
- **Pruebas:** `tests/test_stm_joint.py` (33, dos lentas: Chan y Michell, con `@pytest.mark.slow` y
  `STRUCTURELAB_SLOW=1`).

### D-189: STM, fase F4b: optimización geométrica

- **Fecha:** 2026-12-07
- **Alcance:** `mechanics/stm/simplify.py` (extracción, colineales, grupos de fusión, cruces) y `geometry.py` (derivadas,
  NLP y procedimiento), neutros; sin entrada, engine ni memoria todavía. Plan aprobado por el usuario con ajustes.
- **Fuente:** He y Gilbert (2015), secciones 3 y 4, leídas del PDF a pedido del usuario. Los datos se transcribieron a
  NOTES.
- **Criterios (decisiones del usuario):**
  1. **Partida:** el LP sin longitud de nudo (`GeometryOptions.start = "lp"`, por omisión, como HG15: sección 3.4,
     Fig. 6c, Tabla 1) o el layout de F4a (`"joint"`). El volumen de la optimización geométrica siempre va sin s.
  2. **Extracción:** umbral de área y re-LP; si el objetivo sube más de 10⁻⁶ relativo, el umbral se divide por 10.
     Luego, fusión de las cadenas colineales, salvo en nudos cargados, apoyados o `movable`.
  3. **NLP:** variables x, a_t, a_c (o a) y q_k. Objetivo Σ l(x)·(w_steel·a_t + a_c), con B(x)·q_k = f_k para toda k y
     las tensiones lineales.
  4. **Movimiento:**
     - quedan fijos los nudos cargados y los apoyados;
     - los declarados `movable` (nudo → ejes) se mueven solo en sus ejes. En los medios modelos antisimétricos, los
       nudos del eje están restringidos en x, pero se mueven a lo largo de x;
     - los demás se mueven dentro de la zona r* = min(r_s, r_AB) − ε (ec. 13), con r_s = spacing y ε = 10⁻³·spacing
       (HG15 no da el valor de ε).
  5. **Dominio:**
     - T_D·ν ≥ 0 con los lados a menos de r* del lado en que está el nudo (ec. 16–17); cerca de esquinas entrantes y
       aberturas queda la intersección de semiplanos, que es conservadora;
     - control posterior en contornos no convexos y con aberturas: toda barra debe cumplir `contains_segment`; si no,
       el r* de sus nudos se reduce a la mitad hasta tres veces y después se fijan, con aviso.
  6. **Solver: programación lineal secuencial con HiGHS** (decisión del usuario). Se aparta de HG15, que usa IPOPT. Lo
     que se probó en HGS-1 de 20 × 10 (79 nudos y ~600 variables):
     - **trust-constr** diverge desde el segundo paso (status 4, infactible). Con escalado y ajustes de barrera agota
       1 000–3 000 iteraciones sin bajar el objetivo.
     - **SLSQP** converge, pero tarda ~85 s por NLP (denso, O(n³)) y no escala a los nudos de cruce.
     - **cyipopt** no tiene rueda para este Windows (`pip install cyipopt --only-binary=:all:` → «No matching
       distribution»).
  7. **La SLP:**
     - en cada iteración, el LP con el objetivo y B(x)·q linealizados (ec. 4 y 5), las tensiones, la zona y el dominio,
       con las coordenadas a menos de ρ;
     - cada paso se evalúa con el LP exacto: se acepta si baja el objetivo, y entonces ρ crece ×1.5 hasta la zona; si
       no, ρ se reduce a la mitad; termina con ρ < 10⁻⁴·spacing;
     - la zona circular de HG15 (ec. 13) se aproxima con el **octógono inscrito** (|Δx|, |Δy| ≤ r·cos π/8 y
       ±Δx ± Δy ≤ r·(cos π/8 + sin π/8)). La aproximación es lineal y **conservadora**: sus vértices están sobre el
       círculo y el resto queda dentro, así que el nudo nunca sale de la zona de HG15 y dos zonas vecinas siguen
       separadas por ε. El costo es un paso un poco más corto en las direcciones entre vértices (el octógono cubre 2√2/π ≈
       90.0 % del área del círculo), que el recentrado compensa;
     - las hessianas de las ec. 6–7 quedan implementadas y probadas, aunque la SLP no las usa.
  8. **Fin del lazo interno:** cuando el descenso relativo del objetivo es < 10⁻⁶ en 3 iteraciones seguidas, o cuando el
     movimiento máximo es < 10⁻⁴·spacing sin cambios de topología, lo que ocurra primero. Tope de 100 iteraciones, con
     aviso. Medido en Hemp con el criterio de movimiento solo:
     - 100 iteraciones (tope) en 694 s, con el movimiento estancado en 10⁻⁴–10⁻³·spacing y descensos de ~5·10⁻⁹ por
       paso;
     - con el criterio por objetivo habría parado en la iteración 24 (V = 4.336381 frente a 4.336326, 1.3·10⁻⁵
       relativo).
  9. **Fusión de nudos:**
     - grupos a menos de r_M = ½ spacing (¼ en Michell, como HG15);
     - el destino es el centroide; si un miembro es fijo o `movable`, se conserva su coordenada restringida y dos que
       discrepan en ella no se funden;
     - los candidatos se ordenan de menor a mayor subida del objetivo y se aceptan en ese orden si la subida es
       ≤ 10⁻⁴ relativa;
     - **tope acumulado:** 0.1 % del objetivo de partida; después, solo fusiones que no suban;
     - si se rechaza un grupo de tres o más nudos, se reagrupa con r_M a la mitad;
     - registro de rechazos por los nudos del grupo, que se vacía al cambiar la topología, y tope de seguridad de 200
       LP de prueba por iteración, con aviso.
  10. **Cruces** (`GeometryOptions.crossovers`): **False por omisión**; True reproduce el lazo externo de HG15.
- **Diagnóstico de fusiones (HGS-1)** que fijó los valores:
  - antes de los cruces, 91 intentos y **0 aceptados** con la tolerancia de 10⁻⁶. Las subidas van de 1.5·10⁻⁵ a
    1.8·10⁻⁴, con mediana 4.9·10⁻⁵ (la aproximación del centroide que admite HG15 en la sección 3.4); 67 de los 91
    quedaban por debajo de 10⁻⁴;
  - con cruces, 3 567 intentos, porque el registro por coordenadas reintentaba los mismos grupos en cada paso;
  - los cruces bajaron el volumen 0.17 % y llevaron los nudos de 79 a 203.
- **Resultados con single_area**, con los valores por omisión (sin cruces) y partiendo del LP sin s:

  | Caso | Malla | r_M | LP | GO | Publicado | Diferencia | Nudos (LP → GO) | Tiempo |
  | --- | --- | --- | --- | --- | --- | --- | --- | --- |
  | Hemp | 30 × 15 | ½ | 4.35413 | 4.33627 | 4.3318 | +0.10 % | 118 → 74 | 70 s |
  | Michell (φ = 90°) | medio 60 × 30 | ¼ | 2.57704 | 2.57402 | 2.5740 | 0.00 % | 48 → 13 | 86 s |
  | Chan (dos casos) | 30 × 20 | ½ | 5.24497 | 5.23665 | 5.2344 | +0.04 % | 281 → 91 | 405 s |

  Las tres cumplen V ≤ V_LP y quedan a menos de 0.5 % del publicado (criterio del usuario). **Los valores publicados
  incluyen los nudos de cruce.**
- **Hemp con `crossovers=True`**, a mano y no en la suite: 4.32917 (−0.06 % del publicado), 142 nudos (74 antes de los
  cruces), 167 nudos de cruce, 60 fusiones, 249 s.
- **Propiedades probadas** (tolerancia relativa 10⁻⁶; HGS-1, Hemp de 10 × 5 con el eje movible, X22-1 de 400 mm con
  K = 4, `start = "joint"` y un dominio en L):
  - objetivo ≤ LP de partida;
  - equilibrio en toda combinación;
  - nudos y barras dentro del dominio;
  - los fijos sin mover y los `movable` solo en sus ejes;
  - menos nudos que el LP, contados antes de la fase de cruces (decisión del usuario).
- **Oráculo:** `tests/oracles/derive_stm_geometry.py` → `tests/oracles/mechanics/stm_geometry.json`, sin el paquete:
  - el objetivo mínimo en función de la posición de uno o dos nudos libres: LP por enumeración de vértices, o estática
    de armaduras isostáticas con dos combinaciones en two_areas y en single_area;
  - Nelder–Mead en Python puro con cuatro arranques, que coinciden;
  - se reporta el objetivo (con w_steel), que es lo que minimiza la optimización geométrica;
  - la armadura de dos nudos libres se cambió por una sin barras que se crucen. La original (siete barras, con A–C y B–E
    cruzadas) no servía como oráculo por dos razones:
    - cuando se escribió, el plan tenía el lazo de cruces activo por omisión, que habría creado un nudo en el cruce. El
      óptimo de la armadura con ese nudo extra es otro (más libertad, menos volumen) y no es el que calcula el oráculo,
      que trabaja con la topología fija;
    - aun con `crossovers=False`, dos barras que se cruzan sin nudo no son un modelo de bielas y tirantes válido, y el
      resultado de la prueba dependería de esa opción.
    La armadura nueva (A–C, B–C, A–E, C–E, C–D y E–D, isostática) no tiene cruces al inicio ni en el óptimo, así que el
    oráculo vale con cualquier valor de `crossovers`.
- **Derivadas:** las ec. 4–7 se derivaron analíticamente y se prueban contra diferencias finitas. Coinciden con el PDF,
  salvo la fila de q de la ec. 7, que el texto extraído lee −Y/l³ y es −Y²/l³ (posible errata; la prueba lo fija con
  X = 3 e Y = 4: −16/125). La hessiana numérica de las pruebas usa diferencias centradas de segundo orden con paso 10⁻⁴:
  las diferencias de diferencias con pasos más chicos daban un ruido de 10⁻⁵.
- **Fuera de F4b:**
  - apoyos virtuales para equilibrios inestables (arco de Hemp, sin validar);
  - rectas de apoyo oblicuas (`movable` solo con ejes cartesianos);
  - FG-2.
- **Pruebas:** `tests/test_stm_geometry.py` (35; Hemp, Michell y Chan lentas, con `@pytest.mark.slow` y
  `STRUCTURELAB_SLOW=1`).
- **Nota posterior (2026-12-07, D-191):** en la SLP, HiGHS puede terminar un LP linealizado en model_status Unknown.
  - Está confirmado en Chan single_area: punto interior con crossover y presolve.
  - La causa probable es la escala de los coeficientes, con |A| desde 2·10⁻¹² y |c| desde 10⁻²⁰.
  - `solver._highspy` reintenta una vez sin presolve (D-191).

### D-190: STM, fase F4c: layout sin cruces de bielas con MILP

- **Fecha:** 2026-12-07
- **Alcance:** `mechanics/stm/milp.py` (nuevo); `solver.py` (`solve_milp`); `simplify.py` (`crossing_pairs`,
  vectorizado y compartido con `crossovers`, `struts_of` y `resolve_strut_crossings`); `layout.py` (`_scaled`
  compartido, `LayoutResult.candidates` y cotas de área en `_solve`); `geometry.py` (`start = "milp"`). Neutros. Plan
  aprobado por el usuario con correcciones. F4c va antes que F5 (decisión del usuario).
- **Criterio normativo:** ACI 318-25 23.2.5 y 23.2.6, y NSR-10 C-A.2.4. Los tirantes pueden cruzar bielas y otros
  tirantes; las bielas se cortan o superponen solo en los nudos. El modo de diseño prohíbe solo los cruces
  biela–biela; el de Fairclough y Gilbert (2020), que prohíbe todos, queda solo para validar.
- **Formulación** (sobre el LP de F2/F3, con dos áreas, K combinaciones y costo por nudo):
  - **`mode = "struts"`:** una binaria x_c,i por barra candidata, a_c,i ≤ M_i·x_c,i, y x_c,i + x_c,j ≤ 1 por par que
    se cruza; a_t sin binaria. Una barra mixed cuenta como biela.
  - **`mode = "all"`:** w_i por barra, a_t + a_c ≤ M·w y w_h + w_i ≤ 1 (FG20, ec. 2 y 5); exige w_steel = 1
    (corrección del usuario).
  - **Cruce:** cruce propio, con parámetro en (10⁻⁹, 1 − 10⁻⁹) en las dos barras y sin nudo común. Con una ground
    structure con solapes, también los pares colineales que se superponen.
- **Big-M acotado** (corrección del usuario): M_i = Ŵ/l̃_i, con Ŵ el objetivo del LP sobre las barras de la
  triangulación de Delaunay de los nudos que están en la ground structure (plana, sin cruces).
  - Las barras de la triangulación **siempre** están entre las candidatas: esa solución es factible en el MILP y su
    objetivo acota el óptimo, l̃_i·a_c,i ≤ objetivo ≤ Ŵ.
  - Si ese LP no es factible (por ejemplo, en ground structures armadas a mano a las que les falta una arista), se usa
    la M de FG20 (ec. 2b), 20·máx|f|/mín(σ), con aviso.
- **Restricciones perezosas por iteración:** highspy 1.15.1 tiene `kCallbackMipDefineLazyConstraints`, pero su
  `HighsCallbackInput` solo trae `user_solution`, `setSolution`, `repairSolution` y `user_interrupt`: desde Python no se
  pueden devolver filas. Por eso se itera (FG20, Algoritmo 1): se resuelve el MILP, se buscan los pares que se cruzan
  entre las barras activas de la solución entera y se agregan los que faltan, hasta que no falta ninguno. Las
  restricciones no se quitan.
- **Arranque en caliente** (decisión del usuario): cada MILP del lazo parte (Highs.setSolution) de la solución de la
  vuelta anterior si sigue siendo factible con las filas nuevas, o de la de la triangulación, que siempre lo es.
  scipy.optimize.milp no admite arranque y lo ignora.
- **Posproceso de respaldo** (decisión del usuario): si el MILP llega al tope de tiempo, o al de iteraciones, o no da
  solución, y quedan cruces de bielas, se inserta un nudo en cada cruce entre bielas y se resuelve el LP una vez
  (`resolve_strut_crossings`, sin longitud de nudo). El resultado nunca sale con cruces biela–biela sin nudo; se reportan
  los nudos insertados (`inserted`) y los cruces que queden tras ese LP (`remaining`).
- **Búsqueda (`MilpOptions.search`, qué barras son candidatas):** los nombres los eligió el usuario para que fueran
  intuitivos. Siempre se agrega la triangulación. Las búsquedas reducidas son una heurística: el óptimo es el del
  conjunto, no el de toda la ground structure.
  - «fast»: las barras con área en el LP. El MILP más chico y rápido; puede perder volumen.
  - «thorough»: el conjunto activo final del member adding. Volumen igual al de toda la ground structure en los casos
    medidos; en problemas grandes puede llegar al tope (y entonces actúa el posproceso).
  - «exhaustive»: toda la ground structure. El óptimo exacto, pero el más lento; solo para validar.
  - **«auto», por omisión** (decisión del usuario): primero «thorough» con un tope corto (`auto_limit`, 60 s); si
    termina en óptimo se usa, y si no, «fast» con el tiempo que queda. `MilpResult.search` dice cuál quedó.
  - Medición de la heurística en X22-1 (K = 4, two_areas):

    | Malla | Búsqueda | Barras | Estado | V frente al LP | Tiempo |
    | --- | --- | --- | --- | --- | --- |
    | 400 mm | fast | 63 de 163 | óptimo | +2.263 % | 4.2 s |
    | 400 mm | thorough | 80 de 163 | óptimo | +1.479 % | 5.6 s |
    | 400 mm | exhaustive | 163 de 163 | óptimo | +1.479 % | 14.7 s |
    | 200 mm | fast | 225 de 1 328 | óptimo (brecha 5·10⁻⁵) | +1.44 % | 118 s |
    | 200 mm | thorough | 347 de 1 328 | tope de 600 s (brecha 1.5·10⁻²), con 22 nudos de respaldo | +1.09 % | 603 s |

    - En 400 mm, «fast» pierde 0.77 % de volumen frente al óptimo de toda la ground structure, que «thorough» alcanza.
      «auto» usa «thorough».
    - En 200 mm no son comparables: «thorough» no terminó, y su volumen menor sale de los 22 nudos insertados en los
      cruces, que le dan más libertad. Con el `auto_limit` de 60 s, «auto» terminaría con «fast».
- **Mediciones** (este PC):
  - **HGS-1 con una carga:** el LP no tiene cruces biela–biela (la red de Michell cruza tirantes con bielas), así que
    el modo «struts» da el volumen del LP. En 10 × 5: 0.7 s. En 20 × 10: 2.1 s. El modo «all» da +0.96 % en 10 × 5
    (72 pares, 13 iteraciones, 18.6 s) y +0.30 % en 20 × 10, este con tope de 600 s y brecha de 2.3·10⁻³.
  - **X22-1 de 400 mm:** el LP tiene 12 cruces de bielas (las mixed cuentan como bielas) y el MILP los elimina con
    +1.48 %. En 200 mm hay 85.
  - **FG-2, modo «all», single_area** (FG20: «sin cruces y sin límite de nudos», +3.0 % sobre V_T = 39.43·Q·d,
    12 nudos):
    - con búsqueda «thorough» (416 de 4 851 barras): 40.667·Q·d (+3.14 % sobre V_T; +0.14 % sobre lo publicado),
      24 nudos, 16 s;
    - con «exhaustive» (todas las barras) y tope de 3 600 s: **40.599·Q·d** (+2.96 % sobre V_T; −0.03 % frente a lo publicado), óptimo
      con brecha de 8.9·10⁻⁵, 133 pares en 13 iteraciones, 15 nudos (FG20: 12), 660 s.
    - Es una medición manual, no una prueba obligatoria (decisión del usuario).
- **Integración con la GO:** `GeometryOptions.start = "milp"` parte del layout del MILP. El posproceso de cruces del
  plan aprobado para después (D-191) queda como respaldo para lo que la GO vuelva a cruzar.
- **Oráculo:** `tests/oracles/derive_stm_crossings.py` → `tests/oracles/mechanics/stm_crossings.json`. Enumera vértices
  y descarta los que tienen bielas cruzadas (modo «struts») o barras activas cruzadas (modo «all»):

  | Caso | LP | «struts» | «all» |
  | --- | --- | --- | --- |
  | Dos bielas cruzadas | 4 | 6 | 6 |
  | Tirante que cruza una biela | 6 | 6 | 7 |
  | Sin cruces (viga de dos cargas de F2) | 160 | 160 | 160 |

  - El primer diseño del caso de dos bielas no las cruzaba (el LP preferia las barras ortogonales, con V = 3). Se cambió
    antes de congelar el oráculo.
- **Pruebas:** `tests/test_stm_milp.py` (23; FG-2 con «exhaustive», lenta). La prueba del oráculo admite el aviso de
  la M de FG20 en las ground structures armadas a mano.
- **Riesgos:**
  - el tiempo del MILP: cada vuelta del lazo es un MILP nuevo;
  - las búsquedas reducidas son heurísticas (0.77 % medido con «fast» en X22-1 de 400 mm);
  - el límite de nudos, el ángulo mínimo y la simetría de FG20 quedan fuera de F4c.

### D-191: STM, posproceso de cruces y fase F5a: tensiones normativas del LP y área de los tirantes

- **Fecha:** 2026-12-07
- **Alcance:**
  - `mechanics/stm/geometry.py` (`final_crossings`) y `simplify.py` (`resolve_strut_crossings` con `every`);
  - `codes/aci_318_25/strut_and_tie.py` y `codes/nsr_10/strut_and_tie.py` (nuevos) y `codes/registry.py`;
  - `domain/strut_and_tie/` (nuevo).
  - Plan aprobado por el usuario y guardado para después de F4c.
- **Lectura de la norma:**
  - ACI CODE-318-25: el capítulo 23, la Tabla 21.2.1 y la Tabla 20.2.2.4(a), con capa de texto;
  - NSR-10 Título C: el Apéndice C-A (C-463 a C-473), C.9.3.2.6 (C-139) y C.9.4 (C-141). El PDF está escaneado y se
    leyó como imagen, página por página.

  | Concepto | ACI 318-25 | NSR-10 |
  | --- | --- | --- |
  | Cruces | 23.2.5: los tirantes pueden cruzar bielas y otros tirantes; 23.2.6: las bielas se cortan o superponen solo en nudos | C-A.2.4: igual |
  | Resistencia de diseño | 23.3.1: φFns ≥ Fus, φFnt ≥ Fut, φFnn ≥ Fun | C-A.2.6, ec. (C-A-1): φFn ≥ Fu |
  | φ | Tabla 21.2.1(g): 0.75 | C.9.3.2.6: 0.75 |
  | fce de la biela | ec. 23.4.3: 0.85·βc·βs·f'c | ec. (C-A-3): 0.85·βs·f'c (sin βc) |
  | βs | Tabla 23.4.3(a): (a) zona a tracción 0.4; (b) nudo viga-columna 0.75; (c) de borde 1.0; (d) interior con refuerzo de la Tabla 23.5.1 0.75; (e) interior que cumple 23.4.4 0.75; (f) los demás 0.4 | C-A.3.2.1 uniforme 1.0; C-A.3.2.2(a) botella con refuerzo de C-A.3.3 0.75; (b) sin él 0.60λ; C-A.3.2.3 a tracción 0.40; C-A.3.2.4 los demás 0.60λ |
  | βc | Tabla 23.4.3(b): mín(√(A2/A1), 2.0) con superficie de apoyo; si no, 1.0 | no existe |
  | Tirante | ec. 23.7.2: Fnt = Ats·fy (Atp = 0) | ec. (C-A-6): Fnt = Ats·fy (Atp = 0) |
  | fy máximo | Tabla 20.2.2.4(a): tirantes longitudinales 550 MPa | C.9.4: 550 MPa |

- **Posproceso de cruces de la GO** (`GeometryOptions.final_crossings`):
  - `"struts"` (por omisión): nudos solo en los cruces entre bielas (barras a compresión en alguna combinación), que es
    lo que exigen las dos normas;
  - `"all"`: en todos los cruces;
  - `"none"`: sin posproceso.
  - Se insertan los nudos y se resuelve el LP una sola vez sobre las barras partidas (`resolve_strut_crossings`, el
    mismo del respaldo del MILP de D-190). El objetivo no sube, porque el layout anterior sigue siendo factible.
  - `GeometryResult` reporta los cruces antes del posproceso (`crossings_found`, todos), los nudos insertados
    (`crossings_resolved`) y los cruces que quedan sin nudo tras el LP (`crossings_remaining`).
  - Mediciones con la GO de HG15 (`start = "lp"`, sin `crossovers`, single_area):

    | Caso | Cruces | De bielas (nudos insertados) | Restantes | Nudos (antes → después) | V/PL |
    | --- | --- | --- | --- | --- | --- |
    | Hemp | 149 | 22 | 0 | 74 → 96 | 4.33627 (sin cambio) |
    | Michell | 0 | 0 | 0 | 13 → 13 | 2.57402 |
    | Chan (dos casos de carga) | 62 | 62 | 0 | 91 → 153 | 5.23665 (sin cambio) |

    - En Chan todos los cruces son de bielas, porque las barras que cambian de signo son mixed. El volumen no cambia: el
      LP de las barras partidas reparte las mismas fuerzas.
    - Con `start = "milp"` (opción), la GO parte sin cruces de bielas y el posproceso solo cubre los que ella cree.
- **Flujo de diseño por omisión** (decisión del usuario, para el engine de F6):
  - Primera versión: el MILP con `search = "auto"` (F4c), la GO con `start = "milp"` (F4b) y el posproceso de cruces
    `"struts"`.
  - **Corregida tras medir (2026-12-07):** LP → GO (`start = "lp"`) → posproceso `"struts"`. El MILP (con `start = "milp"`
    o sin GO) y `crossovers = "struts"` dentro del lazo quedan como opciones. Las razones están en las mediciones de
    abajo. Queda en la SPEC.
- **Corrección del flujo (aprobada por el usuario, 2026-12-07):** si el MILP llega a su tope, su posproceso devuelve un layout
  sobre otra ground structure (con los nudos de cruce), y la GO lo extraía sobre la original. En Chan esto daba «El LP de
  partida no es óptimo: infeasible» y en Hemp single_area un error de forma en el SLP.
  - Se agregó `MilpOptions.postprocess` (True por omisión). La GO con `start = "milp"` lo apaga, y su posproceso final
    cubre los cruces sobre la misma ground structure.
  - Prueba de regresión: X22 con un MILP de 1 ms.
- **`GeometryOptions.crossovers` pasa a texto** (antes bool, D-189): `"none"` por omisión, `"struts"` (nudos en el lazo
  solo en los cruces biela–biela, que el lazo puede mover y fundir) y `"all"` (el `True` de antes, HG15). Un valor
  desconocido da `ValueError`.
- **Topes de tiempo (decisión del usuario, 2026-12-07):**
  - **MILP:** `MilpOptions.time_limit` (600 s) es un tope total sobre todas las iteraciones del lazo de cruces (incluido
    el intento «thorough» de «auto»). Cada MILP recibe lo que queda del plazo y, al agotarse, se devuelve la mejor
    solución con el posproceso y aviso.
    - La prueba usa un reloj simulado: cada MILP consume 6 s de 10.
    - Se validó por mutación: con cada MILP recibiendo el `time_limit` completo, la prueba falla; se revirtió.
  - **GO:** `GeometryOptions.time_limit = 1800 s`, un plazo único para toda la GO (el MILP de partida, los dos lazos, la
    SLP y las fusiones).
    - Se revisa antes de cada iteración del lazo interno, en cada iteración de la SLP y en los LP de prueba de las
      fusiones.
    - El MILP de partida recibe el menor entre su tope y lo que queda.
    - Cada LP de los lazos recibe lo que queda del plazo: el linealizado de la SLP y los exactos por
      `LayoutOptions.time_limit`, que reparte el tope entre los LP del member adding. El LP de partida y el del
      posproceso no tienen tope.
    - Un LP que termina por tiempo termina la GO con `"time_limit"` por su estado, aunque el reloj no marque todavía el
      plazo vencido. Nunca cuenta como paso fallido ni como convergencia.
    - El tope de 1 800 s no cubre el LP de partida ni el posproceso de cruces, así que el tiempo total de
      `optimize_geometry` puede superarlo.
    - Al agotarse se conserva el mejor layout aceptado (nunca un paso de prueba) y siguen el posproceso de cruces y un
      aviso. Sin ningún paso aceptado, queda el layout inicial posprocesado.
    - `GeometryResult.stop_reason` registra el motivo: `"converged"`, `"iterations"` (`max_inner` o `max_outer`) o
      `"time_limit"`.
    - Cuatro pruebas con reloj simulado, que fallaban antes de implementar.
- **Hemp single_area con MILP → GO (2026-12-07):** la corrida se cortó a mano tras 1 h 45 min (en two_areas tardó 117 s).
  - Un diagnóstico aparte mostró que el MILP sí respeta su tope: «thorough» no terminó en 60 s, «fast» hizo 3 iteraciones
    y llegó a los 600 s totales con V/PL = 4.44066 (+2.0 % sobre el LP, 4.35413).
  - El tiempo restante se fue en la GO, que parte de ese layout y no tiene tope de tiempo: solo `max_inner = 100` y
    `max_outer = 10`.
  - single_area es solo de validación (D-187), así que la medición no cambia el flujo de diseño. El tope de la GO, de
    arriba, evita que se repita.
- **Mediciones del flujo** (HG15, la GO con sus opciones de las pruebas; «posproceso» = `final_crossings = "struts"`):

  | Caso | Formulación | Ruta | V/PL | Nudos finales (antes del posproceso) | Nudos de cruce | Tiempo |
  | --- | --- | --- | --- | --- | --- | --- |
  | Hemp | single_area | LP → GO → posproceso | 4.33627 | 96 (74) | 22 insertados | 116 s |
  | Hemp | single_area | MILP → GO → posproceso | cortada | — | — | > 6 300 s |
  | Hemp | single_area | LP → GO con `crossovers = "struts"` | 4.33477 | 78 | 23 en el lazo, 0 al final | 195 s |
  | Hemp | two_areas | LP → GO → posproceso | 4.33627 | 96 (74) | 22 insertados | 115 s |
  | Hemp | two_areas | MILP → GO → posproceso | 4.33627 | 96 (74) | 22 insertados | 117 s |
  | Hemp | two_areas | LP → GO con `crossovers = "struts"` | 4.33476 | 78 | 23 en el lazo, 0 al final | 200 s |
  | Chan | single_area | LP → GO → posproceso | 5.23665 | 153 (91) | 62 insertados | 760 s |
  | Chan | single_area | MILP → GO → posproceso | 5.39843 | 181 (140) | 41 insertados | 605 s |
  | Chan | single_area | LP → GO con `crossovers = "struts"` | 5.23519 | 141 | 63 en el lazo, 0 al final | 873 s |
  | Chan | two_areas | LP → GO → posproceso | 9.47337 | 111 (86) | 25 insertados | 678 s |
  | Chan | two_areas | MILP → GO → posproceso | 9.47263 | 127 (98) | 29 insertados | 3 488 s |
  | Chan | two_areas | LP → GO con `crossovers = "struts"` | 9.47184 | 120 (86) | 39 en el lazo, 0 al final | 1 360 s |
  | Michell | las dos | las dos rutas | 2.57402 | 13 | 0 | 138 a 228 s |

  - En Hemp los 22 cruces de bielas los crea la propia GO, así que partir del MILP no los evita.
  - En Chan single_area la GO desde el MILP se queda en el volumen del MILP (+3.1 %).
  - **Chan single_area con MILP → GO: pasos fallidos (diagnóstico de 2026-12-07; causa no confirmada).**
    - La corrida medida tardó 605 s con 600 s de MILP. La GO duró unos 5 s y terminó en el volumen de partida
      (5.39843). No se puede repetir: el MILP con tope de tiempo da otro arranque según el reloj.
    - Se repitió desde otro arranque del MILP (5.30516, guardado en disco para repetir la GO sin el MILP). La GO bajó
      a 5.2383 en 44 pasos (cortada por tiempo), +0.03 % sobre la ruta desde el LP (5.23665). Como partió de otro layout,
      no descarta que 5.39843 fuera un mínimo local.
    - Hubo un paso fallido, el 3:
      - las dos primeras iteraciones de la SLP dieron un LP linealizado óptimo, pero el LP exacto subió (130.2 y 110.5
        frente a 104.9) y se rechazaron;
      - desde ρ = 0.23, el LP linealizado terminó en `error` en todas las iteraciones, con la misma geometría. Al
        reducir ρ el problema se repite hasta que ρ < stop.
      - El paso siguiente funcionó porque una fusión cambió la topología, no por un reintento.
    - El criterio de estancamiento (D-189) cuenta un paso fallido como «sin progreso». Tres seguidos dan
      `stop_reason = "converged"`. Es la explicación probable de la GO de 5 s, sin confirmar.
    - **Ruta por omisión, limpia:** LP → GO en Hemp y Chan two_areas, con el mismo registro: 0 pasos fallidos, parada por
      convergencia, 67 s y 373 s.
    - **Criterio `step_failed`, probado y descartado (2026-12-08):**
      - Se implementó sin commit: un paso sin aceptar no contaba como convergencia; era estacionario si el descenso
        relativo predicho con el ρ inicial era ≤ 10⁻⁶ y, si no, paso fallido, con `"step_failed"` tras 3 fallos o
        sin cambio de topología.
      - Cuatro de los cinco casos del oráculo de la GO terminaban en `"step_failed"` con el volumen del oráculo (a
        10⁻⁸). Las posiciones quedan convergidas a ~2·10⁻³, y con el ρ inicial eso predice un descenso de 2–4·10⁻⁵
        relativo, frente a 1.3·10⁻³ en el paso 6 de Chan.
      - **Decisión del usuario:** se revierte y F4 queda congelada (ver abajo). Las derivadas sí se verificaron:
        ∇V coincide con diferencias finitas (error relativo 7.5·10⁻¹⁰).
      - Para repetir la GO de Chan single_area sin el MILP, el arranque y el script están en `results/stm_diag/`, que
        Git ignora y no se versiona: `start_chan_single_area.pkl` y `step_diag.py`. Se corre desde la raíz con
        `python results/stm_diag/step_diag.py chan single_area load results/stm_diag/start_chan_single_area.pkl`.
      - D-189 no cambia, y el umbral de estancamiento sigue en 10⁻⁶.
    - **Observación:** desde unos 20 pasos, la GO de esa corrida baja unos 2·10⁻⁶ relativo por paso, apenas sobre el
      umbral, con movimiento de ~0.06. Seguiría hasta `max_inner`, y la corta el tope de 1 800 s.
  - **Reintento de HiGHS sin presolve (decisión del usuario, 2026-12-07):**
    - **Confirmado:** en el LP linealizado del paso 3 de esa GO (1 882 filas, 941 columnas, ρ = 0.23), HiGHS con punto
      interior, crossover y presolve termina en model_status Unknown. El IPM y el crossover dan óptimo, pero la limpieza
      tras el postsolve queda con una infactibilidad primal de 0.21.
    - El mismo LP da Optimal con objetivo 165.37438 sin presolve, sin crossover, con símplex, con escalado y con scipy.
      El punto actual es factible: residuo de equilibrio de 6·10⁻¹⁶.
    - **Probable, no confirmado:** la causa es la escala de los coeficientes (|A| de 2·10⁻¹² a 1, |c| desde 1.4·10⁻²⁰,
      lados derechos desde 2·10⁻²⁵), derivadas de fuerzas casi nulas.
    - **Arreglo en `solver._highspy`:**
      - solo con model_status Unknown, un reintento sin presolve desde un solver nuevo, con lo que quede del tope de
        tiempo (`solve_lp(time_limit=...)`; sin tiempo, `error`);
      - se acepta solo si es Optimal y cumple las tolerancias de factibilidad primal y dual del solver;
      - no se reintenta por tiempo, iteraciones, infactible, no acotado ni UnboundedOrInfeasible;
      - cada reintento va al log (`logging`, nivel INFO), sin aviso al usuario;
      - si sigue sin resolverse, `LpSolution.detail` lleva el model_status y queda un aviso en el log.
    - **Pruebas** (`tests/test_stm_solver.py`, fallaban antes):
      - el LP capturado como fixture JSON (`tests/fixtures/stm/highs_unknown_lp.json`, 272 KB) da Optimal y 165.37438;
      - con un HiGHS simulado, cinco casos: Unknown → Optimal reintenta una vez; Unknown → Unknown da error con su
        estado; un reintento fuera de tolerancia da error; los demás estados no se reintentan; el reintento recibe el
        tiempo restante.
    - **Verificación con el arranque guardado de Chan single_area:**
      - el paso 3 se acepta tras 7 reintentos (todos resueltos);
      - queda un paso fallido, el 6. Ahí el LP linealizado da óptimo en todas las iteraciones, pero el volumen exacto
        sube con todos los ρ;
      - la GO para en el paso 6 como `converged`: con el criterio de movimiento, un paso fallido sin cambio de topología
        cuenta como convergencia;
      - V/PL = 5.24194, 315 s. Lo trata la parte A, `step_failed`.
    - La parada de 5 s de la corrida original sigue sin confirmar.
  - **F4 congelada (decisión del usuario, 2026-12-08):**
    - Las diferencias que quedan entre rutas y criterios (≈ 0.01 %) no justifican más criterios.
    - **Regla:** si un ejemplo publicado se reproduce dentro del 0.5 %, se da por terminado.
    - Los casos de HG15 (tabla de flujos, arriba) cumplen la regla en single_area: Hemp 4.33627 frente a 4.3318
      (+0.10 %), Michell 2.57402 frente a 2.574 (0.00 %) y Chan 5.23665 frente a 5.2344 (+0.04 %).
    - Se conservan la corrección del flujo, los topes de tiempo (MILP y GO) y el reintento de HiGHS sin presolve. El
      flujo por omisión es LP → GO → posproceso «struts» (SPEC); el MILP y `crossovers = "struts"` en el lazo quedan
      como opciones.
  - **Pendiente (decisión del usuario):** medir el MILP solo frente a LP + posproceso, los dos sin GO. No se ha medido,
    así que no se afirma ninguna ventaja del MILP en esa ruta.
  - Chan two_areas da 9.47 frente al 5.2344 publicado: con dos casos de carga, two_areas suma acero y concreto de cada
    barra mixed, y la cifra publicada es la de single_area (D-187).
- **F5a, perfil normativo:**
  - `codes/<perfil>/strut_and_tie.py`, con los mismos nombres públicos en los dos perfiles (prueba de conformidad):
    `clauses`, `strength_reduction`, `default_strut_category`, `strut_coefficient(category, lam)`,
    `confinement_factor(a1, a2)`, `strut_effective_strength(fc, beta_s, beta_c)`, `tie_yield_limit` y
    `tie_nominal_strength(ats, fy)`.
  - Las categorías de biela usan el vocabulario de cada perfil; una categoría del otro perfil da `BLOCKED`.
    - ACI: `tension_zone`, `beam_column_joint`, `boundary`, `distributed_reinforcement`, `diagonal_tension_checked` y
      `other`.
    - NSR: `uniform`, `bottle_reinforced`, `bottle_unreinforced`, `tension` y `other`.
  - NSR-10 no tiene βc: `confinement_factor` devuelve 1.0, sin usar la tabla de ACI (sin respaldo cruzado).
- **`domain/strut_and_tie/lp_stresses`:**
  - σt = φ·mín(fy, 550) y σc = φ·fce, con la categoría por omisión del perfil: ACI `distributed_reinforcement` y NSR
    `bottle_reinforced`, con βs = 0.75 ([M-3]);
  - βc = 1.0 en el LP: los nudos de apoyo no se conocen antes del layout, así que es conservador; βc > 1 entra en F5b;
  - fy limitado a 550 MPa en los dos perfiles;
  - devuelve φ, βs, βc, fce, el fy de diseño y los numerales, para la memoria;
  - con concreto liviano (λ sin definir, D-028) devuelve `INCOMPLETE`, y con una categoría inexistente, `BLOCKED`.
- **`tie_requirements`:** por miembro a tracción (tie o mixed), Fut = la mayor tracción, la combinación que manda y
  Ats,req = Fut/(φ·fy). Coincide con el área de acero del LP resuelto con esas tensiones; la prueba lo verifica en
  X22-1. Devuelve el Check «Tirantes».
  - **Rechazo de single_area:** `BLOCKED` («single_area solo valida contra lo publicado», D-187), sin calcular áreas.
- **Ajuste del usuario para F5b:** verificar el refuerzo distribuido mínimo (ACI 23.5; NSR C-A.3.3) que justifica
  βs = 0.75 en el LP. Si no se cumple, βs = 0.4 (ACI) o 0.60λ (NSR).
- **Oráculo:** `tests/oracles/derive_stm_strengths.py` → `tests/oracles/aci_318_25/derived_stm_strengths.json` y
  `tests/oracles/nsr_10/derived_stm_strengths.json`:
  - las tablas transcritas del PDF (βs con λ = 1 y, en NSR, λ = 0.75);
  - βc con A2/A1 = 1, 3 y 9;
  - fce, σc y σt con f'c = 21, 28 y 35 MPa y fy = 420 y 690 (690 se limita a 550);
  - Ats de dos fuerzas.
  - No se usó un ejemplo publicado (MNL-17 o Wight): los dos están en ACI 318-19, sin βc, y no hacía falta para F5a.
- **Riesgos:**
  - el LP usa una sola σc: una biela de borde queda conservadora y una de tracción (βs = 0.4) dará FAIL en F5b;
  - quedan fuera de F5a el preesfuerzo (Atp = 0) y los requisitos sísmicos de ACI 23.11.
- **Pruebas:**
  - `tests/test_stm_strengths.py` (12, en los dos perfiles);
  - dos nuevas del posproceso en `tests/test_stm_geometry.py`;
  - la de conformidad cubre los nombres públicos.

### D-192: STM, fase F5b-1: bielas, nudos con placa, tirantes, anclaje y refuerzo distribuido con la geometría real

- **Fecha:** 2026-12-08
- **Alcance:**
  - `codes/aci_318_25/strut_and_tie.py` y `codes/nsr_10/strut_and_tie.py`: `strut_category`, `node_coefficient`,
    `node_effective_strength`, `strut_nominal_strength`, `node_nominal_strength`, `min_strut_tie_angle`,
    `distributed_reinforcement`, `distributed_required` y `seismic_scope`, con los mismos nombres en los dos perfiles
    (prueba de conformidad) y el protocolo `StrutAndTie` de `codes/registry.py`.
  - `mechanics/stm/nodal.py` (nuevo, neutro): ws, ℓanc, ángulo agudo y distancia a un borde paralelo.
  - `mechanics/polygon.py`: `frustum_base` (A2 del tronco 1:2) y `ray_exit`.
  - `domain/strut_and_tie/`: `details.py`, `classification.py` y `checks.py` (`stm_checks`).
  - `domain/footing/connection.bearing_area` usa `frustum_base` (DRY; misma fórmula, huellas sin cambio).
  - `reporting/glossary.py` y `reporting/document.py`: nombres y capítulo «Revisión de bielas, nudos y tirantes».
- **Lectura de la norma:** ACI CODE-318-25 (SI) 23.2–23.10 y 22.8; NSR-10 C-A.1–C-A.5 y C.9.3.2.6. La transcripción,
  con páginas, está en `docs/stm/NOTES.md`. ACI 23.11 y NSR C-A no traen más requisitos para F5b-1.
- **Decisiones (aprobadas por el usuario, 2026-12-08):**
  1. **Fórmulas del comentario** permitidas, citadas como base en cada Check: ws = h·cosθ + ℓ·sinθ (ACI R23.2.6 y
     Fig. R23.2.6b; NSR C-RA.1 y Fig. C-RA.1.5), wt = 2·(distancia de la cara al centroide del refuerzo) (R23.8.1;
     C-RA.4.2) y ℓanc = e + ℓb/2 + (wt/2)/tanθ (R23.8.4; C-RA.4.3).
  2. **F5b dividida:** F5b-1 (esta) y F5b-2, los nudos interiores sin placa, que se planea a continuación. Hasta
     entonces, los nudos interiores y los extremos de biela en ellos dan `INCOMPLETE` con el ancho requerido.
  3. **Bielas:**
     - de borde (ACI Tabla 23.4.3(a)(c), βs = 1.0; NSR C-A.3.2.1, sección uniforme): eje a ≤ 10° (parámetro
       `boundary_angle`) de un borde del dominio y a no más de la mitad de su ancho (área de concreto del LP / espesor)
       más el recubrimiento. Es la única clasificación que sube βs: la nota dice «clasificada como de borde
       automaticamente; verificar»;
     - interiores: βs = 0.75 con el refuerzo distribuido; si no, 0.4 (ACI fila (f)) o 0.60λ (NSR C-A.3.2.2(b));
     - en zona a tracción (0.4): solo declarada por el usuario (`roles`);
     - la fila (e) de ACI (ec. 23.4.4) no se usa;
     - una biela con los dos extremos en la misma placa es interna a esa zona nodal (como B1-B2 en Wight, Ej. 17-1):
       no se verifica como biela ni entra en el refuerzo distribuido.
  4. **βs reducido que no alcanza:** `FAIL` con la nota de las dos salidas (colocar el refuerzo distribuido para
     justificar 0.75, o repetir el LP con `lp_stresses(category=...)`). Sin re-LP automático.
  5. **Nudos por combinación:** CCC, CCT o CTT según los tirantes que ancla en esa combinación; cargas y reacciones
     cuentan como compresión, salvo las que tiran de una placa.
  6. **Nudo con placa:** la placa se reparte entre las bielas en proporción a la componente normal de su fuerza; la
     altura h de cada biela es el wt del tirante anclado en su nudo o, sin tirante, la cara trasera requerida por su
     componente paralela, F·cosθ/(φ·fce·t).
  7. **Apoyo en tramo:** los nudos de una placa forman una sola zona nodal con la fuerza normal total.
  8. **βc (solo ACI):** A1 = ℓb·bp y A2 = base del tronco 1:2 contenido en el elemento (22.8.3.2), con el mismo
     retiro en todos los lados (la regla de las zapatas). Con la placa del ancho del elemento, βc = 1. NSR: 1.0.
  9. **Sísmico:** con el nivel `special` en ACI, un solo Check `BLOCKED` (23.11 no implementado).
  10. **NSR con f′c > 40 MPa:** el refuerzo de C-A.3.3.1 da `BLOCKED` y los puntales interiores van con 0.60λ.
- **Hallazgo de la lectura (ACI):** 23.5.1 de ACI 318-25 hace **obligatorio** el refuerzo distribuido mínimo en las
  regiones D, salvo bielas restringidas (23.5.3). Texto exacto del PDF (edición SI, pág. impresa 486–489, extraído con
  `pdftotext` para confirmarlo a pedido del usuario):
  - 23.5.1: «In D-regions designed using the strut-and-tie method, minimum distributed reinforcement shall be in
    accordance with Table 23.5.1.» Sin condición sobre βs.
  - Tabla 23.5.1: «Not restrained — Orthogonal grid — 0.0025 in each direction (a)»; «Not restrained — Reinforcement in
    one direction crossing strut at angle α — 0.0025/sin²α1 (b)»; «Restrained in accordance with 23.5.3 — Distributed
    reinforcement not required (c)».
  - 23.5.3: «Struts are considered laterally restrained if they are restrained perpendicular to the plane of the
    strut-and-tie model in accordance with (a), (b), or (c): (a) The discontinuity region is continuous perpendicular to
    the plane of the strut-and-tie model. (b) The concrete restraining the strut extends beyond each side face of the
    strut a distance not less than half the width of the strut. (c) The strut is in a joint that is restrained in
    accordance with 15.5.2.5.»
  - R23.5 (comentario) lo confirma: «Although minimum distributed reinforcement is not required where interior struts
    are laterally restrained, …».
  - Las filas (e) y (f) de la Tabla 23.4.3(a) («Not satisfying (a) or (b) of Table 23.5.1») quedan para las bielas
    restringidas, que no llevan la malla. Sin malla, el Check «Refuerzo distribuido» da `FAIL` en ACI (con
  `restrained`, `PASS`) y las bielas interiores van con 0.4. En NSR (C-A.3.3) solo se exige para usar 0.75: sin malla,
  `PASS` con 0.60λ. Lo distingue `distributed_required()` de cada perfil.
- **Bielas restringidas (ACI 23.5.3, pedido del usuario):** se declaran con el caso (a), (b) o (c), para todo el
  elemento (`StmDetails.restraint`) o por biela (`restrained_struts`, que manda). No exigen malla (Tabla 23.5.1, fila
  (c)); basta una biela interior no restringida sin malla para el `FAIL`; un caso inexistente da `BLOCKED`; el numeral
  citado incluye el caso (p. ej. «23.5.3(b)»). En NSR no cambia nada. Para F7 queda en la SPEC la verificación
  automática de 23.5.3(b) en 3D (concreto a cada lado ≥ ½ ancho de la biela), para que los cabezales sin malla no den
  `FAIL` en ACI.
- **Otros criterios:**
  - el anclaje se verifica donde el tirante termina (ningún otro tirante sigue en línea recta); en un nudo interior,
    `INCOMPLETE` (F5b-2);
  - la longitud requerida es la de `domain/development.py` (rectas o ganchos), sin factor de refuerzo en exceso;
  - el ángulo biela–tirante se verifica por nudo con el menor de todas las combinaciones;
  - en NSR, fce del puntal en cada extremo es la menor entre la del puntal y la del nodo (C-A.3.1).
- **Selección de barras de los tirantes:** pasa a F6, con la memoria y el despiece (ajuste del usuario). F5b verifica
  el refuerzo declarado.
- **Oráculo:** `tests/oracles/derive_stm_checks.py` → `tests/oracles/aci_318_25/derived_stm_checks.json` y
  `tests/oracles/nsr_10/derived_stm_checks.json`:
  - βn, fce y Fnn de los nudos; la Tabla 23.5.1 y (C-A-4) con capas de prueba; ws; ℓanc; tolerancia 10⁻⁹;
  - **Wight 9.ª ed., Ej. 17-1** (viga de gran altura, ACI 318-25, in.-lb) en SI con factores exactos y tolerancia de
    1 % (decisión del usuario): fuerzas (745 y 574 kips en las bielas, 427 en el tirante), fce (2720, 3400 y
    2550 psi), anchos requeridos (10.8 y 8.3 in), placa de la columna (6.66 + 4.16 in), ws en A (19.9 in), Ats
    (9.49 in²) y malla (0.00278).
  - Las cargas de los subnudos B1 y B2 se calculan por estática con la geometría del libro (611.2 y 381.8 kips): con
    los 611 y 382 redondeados del libro, la cercha no cierra el equilibrio (LP infactible).
  - Los valores cortados en el PDF se reconstruyeron (574 kips y ws en A) y se marcan en el JSON. No se usaron los
    Ej. 17-2 (βs = 0.60 heredado de 318-14) ni 17-4 (φ = 0.65 en un tirante).
  - No hay ejemplo en SI ni con βc > 1 en `references/`: el MNL-17 está escaneado y no se pudo leer.
- **DRY:**
  - se reutilizan `domain/development.py`, `domain/shear_strength.concrete_lambda`, `tie_requirements`,
    `lp_stresses`, `mechanics/polygon.py`, `Check` y el catálogo de barras;
  - `frustum_base` reemplaza la copia del tronco 1:2 de las zapatas.
  - **Corrección de semántica (decisión del usuario, 2026-12-08):** `lp_stresses` (F5a) calculaba λ por su cuenta y
    daba `INCOMPLETE` con el concreto liviano. Ahora usa `domain/shear_strength.concrete_type_lambda` (la misma de
    `concrete_lambda`) y da `BLOCKED`: lo no implementado es `BLOCKED`; `INCOMPLETE` queda para los datos faltantes
    (CLAUDE.md). Se actualizó la prueba de F5a (`test_unknown_category_and_lightweight_concrete_block`).
- **Pruebas:** `tests/test_stm_checks.py` (20, fallaban antes); conformidad; zapatas, glosario y memoria sin cambios.

### D-193: STM, fase F5b-2: nudos interiores sin placa y cabida del modelo

- **Fecha:** 2026-12-08
- **Alcance:**
  - `mechanics/stm/nodal.py`: `face_distances`, `face_segment`, `nodal_polygon`, `strut_band`, `bottle_band`,
    `resultants` y `axis_extent`;
  - `domain/strut_and_tie/checks.py`: zonas de los nudos sin placa, grupos de subnudos (`StmDetails.node_groups`),
    anchos de biela en los extremos interiores, anclaje en nudos interiores y los Check «Biela: cabida» y «Tirante:
    cabida»;
  - glosario.
- **Fuentes** (leídas por agentes de solo lectura; la transcripción, con páginas, está en `docs/stm/NOTES.md`):
  - Wight 9.ª ed., cap. 17 (ACI 318-25): nudos hidrostáticos, nudo extendido, subdivisión en subnudos de tres fuerzas,
    puntal en botella bef = a + ℓ/6 (Ec. 17-2), «struts cannot cross or overlap»;
  - ACI MNL-17(21), cap. 14 (ACI 318-19), Ej. E2 (nudos interiores N2 y N3).
  - Lo que es código: Fnn = fce·Anz, βn, βc = 1 sin superficie de apoyo, 23.2.2 y 23.2.6. Lo demás es del comentario o
    de la literatura (Schlaich et al. 1987; Schlaich y Schäfer 1991; FIP 1999; ACI SP-208) y así se cita.
- **Decisiones (aprobadas por el usuario, 2026-12-08):**
  1. **Ancho de cada cara de un nudo sin placa:** wi = Fi/(φ·fce,i·t), con fce,i la menor entre la de la biela y la
     del nudo (βc = 1); un tirante, con su wt si es mayor; una carga o reacción, con la del nudo. Cada cara trabaja a lo
     sumo a su capacidad: la verificación del nudo es geométrica. Si dos tirantes siguen en línea recta por el
     nudo, la cara toma la diferencia (NSR C-A.4.3.1; MNL-17 E2, Step 12); una biela que sigue de largo pasa con su
     fuerza completa.
  2. **Subdivisión de Wight:** con más de tres fuerzas se combinan las vecinas de menor ángulo hasta dejar tres; se
     reporta el ancho de la cara interna mayor (`w interna`). La geometría es la envolvente convexa de las caras de
     todas las barras; los subnudos no se ubican uno por uno (simplificación declarada).
  3. **Forma de la zona:** cada cara es un segmento ⟂ a su barra a la menor distancia que evita cortar la banda de
     sus vecinas. Con un nudo hidrostático reproduce sus caras, con el nudo en el circuncentro; si no, da el nudo
     extendido. La zona es la envolvente convexa de las caras y del nudo, y en las placas también de la placa.
  4. **Carga o reacción en un nudo sin placa:** su cara se apoya en el borde del dominio si este queda al alcance de la
     zona (a no más del mayor ancho de cara del nudo); si no, se trata como una barra.
  5. **Banda de biela:** el trapecio entre las caras de sus extremos (idealización ahusada de R23.4.2) para los
     solapes. La botella con bef = a + ℓ/6, solo para ver si cabe: si no cabe es una nota, no un FAIL (usuario).
  6. **Cabida:**
     - cada zona nodal dentro del dominio;
     - zonas de nudos distintos sin superponerse, salvo las de un mismo grupo o placa;
     - la banda de una biela dentro del dominio y sin superponerse con otra biela que no comparta un nudo, ni con zonas
       ajenas (23.2.6 / C-A.2.4);
     - los tirantes pueden cruzar bielas (23.2.5): solo deben quedar dentro del dominio;
     - tolerancia de 0.5 mm.
  7. **Grupos de subnudos:** `StmDetails.node_groups` declara varios nudos como un solo nudo subdividido. Sus barras
     internas no son bielas y sus zonas pueden tocarse.
  8. **Anclaje en un nudo interior:** ℓanc = distancia del nudo al extremo de las barras + el tramo del eje del
     tirante, hacia el vano, dentro de la zona nodal unida a las bandas de las bielas del nudo.
  9. **Estados:** `Nudo` sin placa PASS o FAIL por cabida (con qué y dónde); `Biela` con el ancho de su cara en el
     extremo interior; «Biela: cabida» y «Tirante: cabida» por barra. Ya no quedan INCOMPLETE por nudos interiores. La
     prueba de F5b-1 que esperaba INCOMPLETE (`test_an_interior_node_is_incomplete_until_f5b2`) se reemplazó por las de
     F5b-2: es el cambio de comportamiento que trae esta fase.
- **Oráculos y criterio de terminado (fijado por el usuario):**
  - **Wight 17-1**, el nudo B bajo la columna como grupo de subnudos B1–B2 sin placa, dentro del 1 %:
    - caras de la carga 6.66 y 4.16 in (fce CCC 3400 psi);
    - anchos de biela en B, 10.8 y 8.3 in (fce 2550 psi);
    - zona dentro de la viga y sin superponerse; todas las verificaciones PASS.
    - La altura del nudo de 8.6 in del libro no se compara: sale de la capacidad del tirante (590 kips), un criterio
      del autor.
  - **MNL-17 E2** en SI con factores exactos, dentro del 1 %: N2 (CCT), cara de S1 = 6.45 in frente a 6.5 in; N3
    (CTT), cara por la transferencia T1 − T2 = 8.60 in frente a 8.6 in.
    - La prueba reproduce el manual con la malla #4 a 8 in y el área exacta de la #4 (0.20 in² = 129.032 mm², en un
      catálogo de prueba): ρ = 0.0025. Con los 129 mm² redondeados de `rebar.csv` daría 0.0024996 < 0.0025.
    - **N1, cara del tirante (pedido del usuario):** el manual (Step 9, pág. impresa 218) toma un nudo de 18 in por
      6 in, «a height of 6 in. = 2(3 in. cover)»: wt = 6 in, el mismo de la prueba (T2, 6 No. 9 con centroide a 3 in).
      El manual solo verifica la biela S3 («Strut effective strength controls»). Con esos datos, la cara del tirante
      da 264 000/(6·20) = 2200 psi > φ·fce = 2040 psi. El FAIL es un chequeo más estricto del módulo, con el cálculo a
      la vista; no se cambia ni el código ni la prueba.
  - **Propiedades** (`tests/oracles/derive_stm_nodes.py` → `tests/oracles/mechanics/stm_nodes.json`): nudos
    hidrostáticos 3-4-5 y equilátero, subdivisión de cuatro fuerzas, tramo de eje y botella; y, en el dominio,
    bielas cruzadas (FAIL), un elemento delgado que no cabe (FAIL) y una botella que no cabe (nota).
- **Ajuste del usuario para F6:** si el chequeo de solapes da muchos FAIL en modelos de la GO con nudos cercanos, no se
  relaja; se mide el flujo de diseño con `joint_fraction > 0` (F4a) para reducir los nudos interiores (parámetro del
  engine; no reabre F4).
- **Medición en un modelo de la GO** (HGS-1, 112 miembros y 58 nudos, llevado a 4 × 2 m con 500 kN): `stm_checks`
  tarda menos de 1 s y da muchos FAIL de cabida, como se previó; se medirá en F6 con `joint_fraction > 0`.
- **Verificación por mutación de `nodal.py`** (pedido del usuario, porque sus pruebas se escribieron después del
  código): se rompió cada función (un signo, un factor o un límite) y se corrieron `test_stm_nodes.py` y
  `test_stm_checks.py`.
  - Primera vuelta, 9 de 11 detectadas. Sobrevivieron `face_distances` (cada cara recibe la cota de sus dos vecinas y
    reducir una no se nota) y `face_segment` (acortar un extremo no cambia la envolvente del triángulo hidrostático).
  - Se agregó un caso sin redundancia: dos barras a 90° con distancias 2 y 1, y los extremos de una cara.
  - Segunda vuelta, **11 de 11 detectadas**: `face_distances`, `face_segment`, `nodal_polygon`, `strut_band`,
    `bottle_band`, `resultants`, `axis_extent`, `_line_interval`, `strut_end_width`, `anchorage_length` y
    `boundary_offset`. El archivo se restauró después de cada mutación.
- **Pruebas:** `tests/test_stm_nodes.py` (13; las seis de dominio fallaban antes).

### D-194: STM, fase F6a: entrada, flujo de diseño, barras de los tirantes, resultado y memoria

- **Fecha:** 2026-12-09
- **Problema:** el cálculo del STM estaba completo (F1–F5b-2), pero no se podía usar como el resto de la app: sin entrada
  JSON, sin engine ni `structurelab-rc run`, sin resultado, memoria, ejemplos ni huellas.
- **Partición de F6 (decisión del usuario, 2026-12-09):** F6a (esta), F6b (figuras SVG del modelo, en
  `reporting/figures.py`, como figura de cálculo) y F6c (despiece y cartilla de los tirantes). F5c (combinaciones desde
  cargas base) queda diferida hasta después de F6 (ajuste del usuario).
- **Decisiones del usuario:**
  1. La región es un **elemento del proyecto de verificación**: lista `stm_regions` (como `retaining_walls`), con el
     perfil, los materiales y el nivel sísmico del proyecto; corre con `structurelab-rc run` como tipo «project».
  2. **Tirantes: selección automática con anulación.** La menor área ≥ Ats,req con las barras permitidas, prefiriendo un
     mismo diámetro en los tirantes del elemento; anulación opcional por posición, con aviso si no encuentra tirante; la
     verificación de F5b revisa lo elegido como si fuera declarado y la memoria reporta la elección.
  3. Las combinaciones llegan mayoradas y declaradas (regla del repo).
- **Criterios aprobados con el plan:**
  - con una designación, n = máx(n_mín, ⌈Ats,req/Ab⌉) barras en una capa a lo ancho del espesor
    (n·db + (n − 1)·s_libre ≤ t − 2·recubrimiento lateral). Designación común: entre las que caben en todos los tirantes,
    la de menor volumen de acero Σ n·Ab·ℓ (empate: menor diámetro); sin común, cada tirante su menor área (empate: menos
    barras). Sin ninguna que quepa en una capa, «Tirante: area» da FAIL con la salida en la nota: «aumentar el espesor,
    usar un diámetro mayor o declarar el cover para dos capas» (ajuste del usuario; pendiente: tirantes en varias capas);
  - centroide del tirante a `cover` de la cara (el de D-185): wt = 2·cover (R23.8.1 / C-RA.4.2);
  - tolerancia de la anulación: media separación de malla, del punto al eje del tirante;
  - las barras `mixed` se tratan como tirantes con su mayor tracción;
  - `joint_fraction` es opción de la entrada; **0.06 por omisión** (decisión del usuario tras la medición de abajo; se
    vuelve a medir en F7 con los cabezales).
- **Implementación:**
  - `model/strut_and_tie.py` (`StmRegion`, apoyos y fuerzas puntuales o en tramo, placas, combinaciones, refuerzo,
    malla, opciones; kN → N al cargar) y `stm_regions` en `model/project.py`; las barras del catálogo, en
    `domain/validation.py`.
  - `domain/strut_and_tie/region.py`: `region_analysis` (proyección D-185, ground structure, restricciones y cargas por
    tramos, combinaciones, σc y σt del perfil, LP con member adding desde 1.5 separaciones y GO con `start = "lp"` o, con
    `joint_fraction > 0`, `"joint"`, y posproceso de cruces de bielas; placas en los nudos finales por su nudo de origen) y
    `region_checks` (`stm_checks` con el refuerzo elegido; los miembros llevan el id de la región, «VGA1/barra 3»).
  - `design/strut_and_tie/ties.py`: `choose_bars` y `select_ties`.
  - `engine.py` orquesta análisis → selección → verificaciones; `reporting/results.py` (`stm_regions`) y
    `reporting/document.py` (memoria de la región: geometría y puntos proyectados, modelo con nudos, barras, placas y
    reacciones, barras de los tirantes, verificaciones de F5b, DCR y notas).
- **Hallazgos de la implementación:**
  - **Las verificaciones van contra el contorno real**, no contra el dominio retranqueado del LP: con el retranqueado, las
    bandas de los tirantes (wt = 2·cover, centradas en la línea del tirante) y de las bielas de borde salían del dominio.
  - **Placa de un tramo tras la GO:** la GO puede dejar solo algunos nudos del tramo; la placa queda centrada en ellos
    (simplificación, conservadora para el anclaje, sin cambiar F5b).
- **Medición de `joint_fraction`** (ajuste de D-193), viga de gran altura de 3000 × 1500 × 300 con cargas asimétricas de
  600 y 400 kN y apoyos a 250 mm del borde:

  | joint_fraction | Barras | Volumen (10⁸ mm³) | Fallas |
  | --- | --- | --- | --- |
  | 0 | 14 | – | muchas de cabida y de anclaje (nudos interiores cercanos) |
  | 0.01 | 8 | 1.572 | un anclaje |
  | 0.03 | 13 | 1.584 | varias de cabida |
  | 0.06 | 5 (arco y tirante) | 1.592 | solo los anclajes de los apoyos (falta largo: ℓdh del #8, 480 mm, frente a 392) |

  Con `joint_fraction = 0` el modelo reportado no cerraba el equilibrio (~0.2 % de la carga sin GO, ~1 % con GO).
- **Equilibrio del modelo reportado (corrección pedida por el usuario antes del cierre):**
  - **Causa:** con dos áreas, el umbral de los miembros (10⁻³ de la mayor área total, D-186) se mide contra el área de
    concreto de las bielas, que es enorme frente a la de acero de un tirante fino: en la viga con GO, dos tirantes de
    11 kN (35.6 mm² de acero frente a 44 586 mm² de la mayor biela) quedaban fuera del modelo reportado.
  - **Corrección** (`_reported` en `region.py`): si una barra que trabaja (fuerza > 10⁻⁶ de la mayor) quedó fuera de los
    miembros, el LP se repite sobre la ground structure del modelo (la armadura final de la GO, sin longitud de nudo, o
    la del LP) con el umbral bajado a la mitad del área relativa de la barra que trabaja más fina. Es el mismo LP, así que
    la solución no cambia; solo se reportan todas sus barras.
  - **Por qué no el re-LP sobre el subconjunto estricto, como la extracción de F4b:** se probó. En la armadura de la GO el
    LP sobre las 16 barras con área es infactible con HiGHS y con scipy: su geometría cierra el equilibrio exacto con
    barras de ruido (0.01 a 0.06 N, área nula) al nivel de la tolerancia del LP. Lo que no se reporta es ese ruido.
  - **Prueba:** el equilibrio del modelo reportado (miembros, cargas y reacciones) ≤ 10⁻⁶ de la carga de cada combinación,
    con y sin GO, con `joint_fraction` 0 y 0.06, y dos combinaciones (fallaba antes con 0). Con 0 y sin GO queda en
    10⁻¹⁰ N.
  - Los ejemplos (con 0.06) no cambian: no tenían barras fuera.
- **Medición con varias combinaciones que se invierten** (la viga de X22-1, 1600 × 1200, con L3 como par vertical de
  ±312.5 kN y cuatro combinaciones): con malla de 100 mm y 0.06, 135 s y 42 barras; con malla de 200 mm y 0.2, 21 s y 25
  barras; en todos los casos decenas de FAIL de cabida, nudos y anclajes. El LP conjunto superpone mecanismos y la GO no
  los simplifica lo suficiente. Por eso el segundo ejemplo no es X22-1 (cambio del plan, informado al usuario), sino la
  misma viga de gran altura con dos combinaciones del mismo sentido. Riesgo 12 de la SPEC: se revisa antes de F5c, porque
  el sismo produce inversiones de sentido (indicación del usuario).
- **Oráculos:** `tests/oracles/derive_stm_ties.py` → `tests/oracles/mechanics/stm_ties.json` (selección por fuerza bruta
  con el catálogo copiado: común por volumen, un tirante que no cabe y mínimo de tres barras) y
  `tests/oracles/derive_stm_region.py` → `tests/oracles/mechanics/stm_region.json` (reacciones por estática, RA = 545.455
  y RB = 454.545 kN, y los puntos proyectados).
- **Pruebas:** `tests/test_stm_input.py` (9), `tests/test_stm_region.py` (10), `tests/test_stm_ties.py` (5) y
  `tests/test_stm_run.py` (2), con el caso compartido `tests/stm_cases.py`; todas fallaban antes.
  - Ajustes de las pruebas durante la implementación (informados al usuario): los datos del caso compartido pasaron de
    apoyos a 250 mm del borde y sin longitud de nudo a apoyos a 400 mm y `joint_fraction = 0.06`, porque el diseño
    original fallaba de verdad (cabida y anclaje: un resultado correcto del módulo, no un error); la tolerancia de la
    reacción horizontal pasó de 10⁻³ N a 10⁻⁶ de la carga total (1 N), la misma del equilibrio, por el ruido numérico del
    LP; el caso compartido mezcla las `options` en vez de reemplazarlas.
- **Ejemplos y huellas (cambio registrado):** `examples/aci_318_25/stm/` y `examples/nsr_10/stm/` con `viga_gran_altura`
  y `viga_combinaciones` (mismos datos; cambian el perfil y el nivel sísmico, ordinary/DMI), sus `LEEME.md` y las copias
  congeladas en `pruebas/`; huellas nuevas de los cuatro ejemplos. Cada ejemplo corre en unos 3 s; todas sus
  verificaciones cumplen. Formato en `docs/formatos/stm.md`.

### D-195: STM, fase F6b: figuras del modelo de bielas y tirantes en la memoria

- **Fecha:** 2026-12-09
- **Problema:** la memoria de la región (D-194) traía el modelo solo en tablas; hacía falta la figura de cálculo.
- **Decisión del usuario (consulta de F6 y plan aprobado):** figuras SVG en `reporting/figures.py`, como las cargas del
  muro (no en el modelo de dibujo neutro), una por combinación y, con más de una, la envolvente; se dibuja lo que trae
  `resultado.json`, sin calcular nada. Ajuste del usuario: **las barras numeradas con su fuerza**, «B3 · 242», coherente
  con el «barra N» de las notas y las tablas.
- **Contenido:** el contorno real y las aberturas; las placas sobre la cara, con su largo y su dirección; bielas en azul,
  tirantes en rojo y, en la envolvente, las `mixed` en violeta, con **grosor proporcional a |F|** (1 a 8 px; la mayor |F|
  de la región da 8 px en todas sus figuras, así que se comparan); las barras que no trabajan en la combinación, delgadas
  y punteadas en gris; los nudos numerados; el rótulo de cada barra (0 decimales desde 10 kN, 1 debajo; en la envolvente,
  la mayor |F| con su combinación); halo y anillo naranjas en las barras y los nudos con FAIL (los de la combinación y los
  que no dependen de ella; el miembro se lee del campo `member` del resultado); barra de escala con un valor redondo en
  mm, leyenda y la nota del grosor. El alto sigue la forma de la región (`stm_aspect`, como `pressure_aspect`, D-105).
- **Rótulos sin superposición:** cada rótulo va en el primer lugar a lo largo de su barra que no tapa otro rótulo ni un
  nudo; si no lo hay, corrido perpendicular a la barra (20, 38 o 56 px) con una línea guía punteada; si tampoco, en el
  lugar de menor superposición. Revisión visual: los 4 ejemplos y el caso denso con fallas (14 barras, apoyos a 250 mm,
  `joint_fraction` 0) quedan sin rótulos superpuestos; en el caso denso, antes del corrimiento perpendicular, se tapaban
  en la zona de los nudos 0 a 2.
- **El SVG queda fuera de la huella (decisión aprobada):** es función pura de `resultado.json`, que sí entra; agregarlo
  solo haría que cada ajuste estético cambie las huellas, lo que la regla del repo evita con el DXF y el PDF. La memoria en
  texto, que entra, lista cada figura con su número, su rótulo y su archivo. El determinismo se prueba aparte (mismo
  resultado, mismo SVG byte a byte).
- **Resultado:** las placas llevan `direction` (necesaria para dibujarlas sobre la cara).
- **Implementación:** `stm_figures`, `stm_svg` y `stm_aspect` en `reporting/figures.py` (archivos
  `stm_<región>_envolvente.svg` y `stm_<región>_<nn>_<combinación>.svg`); `Figures.stm` y las figuras en el capítulo
  «Modelo de bielas y tirantes» en `reporting/document.py`; `engine.report_file` las genera.
- **Pruebas:** `tests/test_stm_figures.py` (6: archivos, contenido y rótulos «B`n` · `F`», grosores, marcas de FAIL,
  determinismo y aspecto, memoria y PDF); fallaban antes.
- **Huellas (cambio registrado):** cambian las de los cuatro ejemplos del STM, por la lista de figuras en la memoria y la
  dirección de las placas en el resultado.

### D-196: STM, fase F6c: despiece, cartilla y dibujo de los tirantes por cadena y de la malla

- **Fecha:** 2026-12-09
- **Problema:** la región de bielas y tirantes no tenía despiece: sin cartilla, `cartilla.csv`, `.dli` ni planos, como los
  demás elementos. Además, F6a (D-194) elegía las barras tirante por tirante, pero los tramos alineados se arman como una
  sola barra continua.
- **Decisiones del usuario (consulta y plan de F6c):**
  1. **Cadenas.** Los tramos de tirante (`tie` o `mixed`) que comparten un nudo y se desvían a lo más
     `reinforcement.chain_angle` (5° por omisión, parámetro; ajuste del usuario: la GO deja cordones con desvíos de
     1–2° que deben ser una sola barra) forman una cadena, una barra continua. Se reporta el desvío máximo de cada cadena.
  2. **Selección por cadena** (cambia D-194): `select_ties` elige las barras de la cadena con el mayor Ats,req de sus
     tramos y el largo de la cadena; todos los tramos llevan esas barras y la verificación de F5b revisa lo que se
     despieza. Una anulación que cae en un tramo vale para toda la cadena (una segunda en la misma cadena se avisa y no se
     aplica).
  3. **Anclaje solo en los extremos de la cadena** (ajuste del usuario): en los nudos intermedios la barra es continua y
     no se revisa anclaje. La prueba colineal por combinación (10⁻³ rad) de `checks._ends_at` queda solo para los
     tirantes sin cadena (las verificaciones llamadas sin cadenas).
  4. **La malla a 0° y 90° entra en el despiece**; las capas con otro ángulo no se despiezan y quedan con aviso.
- **Criterios aprobados con el plan:**
  - Barra de una cadena: sigue sus nudos y, en cada extremo, el eje del último tramo hacia afuera hasta la cara (contorno
    o abertura) menos `reinforcement.side_cover`: el mismo extremo con el que la verificación mide ℓanc
    (`checks._anchorage`), así que despiece y anclaje coinciden. Ganchos de `reinforcement.end` (estándar del perfil,
    `bar_hook`), doblados hacia el concreto en el dibujo. Se corta recta aunque la cadena se desvíe (nota en la cartilla).
  - Malla: líneas a la separación de la capa, centradas entre las caras extremas con la primera a `side_cover` + db/2
    (`uniform_positions` de las zapatas); cada línea se recorta con el contorno y las aberturas (`mechanics/polygon.scanline`,
    par-impar) y cada tramo de concreto es una barra de cara a cara menos `side_cover`, con `mesh.planes` barras. Extremo:
    campo nuevo `mesh.end` (`hook90` por omisión, como `reinforcement.end`).
  - Empalme por traslapo (`lap_splice`, D-129, como los muros): clase con As provisto / As requerido de la cadena en los
    tirantes y clase B en la malla (sin demanda por análisis); mitad del acero empalmado en una sección. Las barras
    horizontales llevan el concreto fresco bajo ellas para el factor de barra superior.
  - `StmRegion` gana `quantity` (1 por omisión) y `typology` (D-159), como los muros; el concreto es el área del contorno
    menos las aberturas por el espesor.
  - No se verifican el choque entre la malla y los tirantes ni que la pata del gancho quepa en el concreto (pendiente, F8).
- **Implementación:** `domain/strut_and_tie/chains.py` (`tie_chains`), `TieChain` y `StmDetails.chains` en
  `details.py`, `_ends_at` en `checks.py`, `region_checks(..., chains)`; selección por cadena en
  `design/strut_and_tie/ties.py` (`TieChoice.chain`, `TieSelection.chains`); `domain/strut_and_tie/detailing.py`
  (`region_bars`, `StmBar`, `stm_concrete`); `domain/strut_and_tie/drawing.py` (`stm_views`: refuerzo de los tirantes,
  malla y cartilla); `engine._region_details` en `_detailing`; `chain` y `chains` en el resultado, la tabla de cadenas y
  el capítulo «Despiece y cantidades» en la memoria; `stm_regions` en `cartilla.csv`.
- **Revisión visual:** PDF, SVG y DXF de `viga_combinaciones` (ACI): la barra del tirante (3 #6, A = 2.90 m, L = 3.50 m)
  con los ganchos hacia arriba, la malla #4 (14 horizontales de 3.30 m y 30 verticales de 1.80 m) y la cartilla con
  croquis.
- **Oráculo:** `tests/oracles/derive_stm_detailing.py` → `tests/oracles/mechanics/stm_detailing.json` (desvío de una
  cadena quebrada, barra del tirante con el gancho de 90° del ACI y la convención de DL-NET, y la malla con y sin
  abertura).
- **Pruebas:** `tests/test_stm_detailing.py` (15): cadenas con desvío en una cercha sintética y anclaje solo en los
  extremos (fallaba antes: sin cadenas, el quiebre de 2° contaba como extremo), selección y anulación por cadena en el
  caso denso, barra del tirante, empalme, malla con y sin abertura, capa a 45°, valores por omisión, y el engine
  (resultado, `cartilla.csv`, vistas, memoria, `quantity` 2). Todas fallaban antes.
- **Ejemplos y huellas (cambio registrado):** `detailing` (12000 mm) y `drawing` (1:50) en los cuatro ejemplos del STM y
  sus copias de `pruebas/`; cambian sus huellas (resultado con `chain`, `chains` y `detailing`, memoria con la tabla de
  cadenas y la cartilla, y el `_drawing.json` nuevo).

### D-197: STM, tirantes en varias capas

- **Fecha:** 2026-12-11
- **Alcance:**
  - `codes/<perfil>/development.py`: `min_layer_spacing()`, separación libre entre capas de 25 mm (ACI 25.2.2; NSR
    C.7.6.2), en el protocolo `Development`;
  - `design/strut_and_tie/ties.py`: selección por capas;
  - `model/strut_and_tie.py`: `StmReinforcement.max_layers` y `TieOverride.layers`;
  - `domain/strut_and_tie/details.py`: `TieBars.layers` y `layer_spacing`;
  - `domain/strut_and_tie/detailing.py`: una barra por capa;
  - `reporting`: `ties[].layers` en `resultado.json` y la columna «Capas» en la memoria;
  - `docs/formatos/stm.md`.
  - Cierra el pendiente de F6 en la SPEC: «tirantes en varias capas, con el centroide y wt coherentes con D-185».
- **Decisiones (usuario, 2026-12-10 y 2026-12-11):**
  1. `cover` sigue siendo el centroide declarado del tirante (D-185). Las capas se colocan simétricas alrededor de él, así
     que el LP, el dominio y wt = 2·cover (R23.8.1 / C-RA.4.2) no cambian.
  2. `reinforcement.max_layers`, 2 por omisión.
  3. Las capas son iguales y alineadas: ⌈n/k⌉ barras por capa y n total = k·⌈n/k⌉. En una anulación con un número
     que no se divide exacto, las primeras capas llevan una barra más.
  4. Para la cabida, cada capa debe caber a lo ancho (la regla de D-194) y la capa exterior debe respetar el
     recubrimiento libre `side_cover` (reutilizado, decisión del usuario): cover − (k − 1)/2·(db + s_v) − db/2 ≥
     side_cover. La regla vale también con una capa.
  5. **La selección va por etapas:** primero con una capa como límite (la designación común; si no hay, la menor área
     por tirante cuando todos caben); solo si algo no cabe, con dos capas, y así hasta `max_layers`.
     - Esto conserva la solución de una capa cuando existe. La primera versión, que comparaba solo por volumen,
       prefería dos capas de #4 a una de #6 en el caso «minimo-tres» del oráculo, y se corrigió antes de implementar.
  6. **El número de capas es único por cadena** (ajuste del usuario): la cadena (D-196) es una barra continua y se
     elige una sola vez, con el mayor Ats,req de sus tramos.
  7. Una anulación puede declarar `layers`; sin él, toma el menor número de capas en que caben sus barras.
  8. La nota de lo que no cabe ni con `max_layers` pasa a «aumentar el espesor, usar un diámetro mayor, aumentar el cover
     o max_layers».
- **Despiece:** cada capa es una barra paralela al eje del tirante, desplazada (i − (k − 1)/2)·(db + s_v) desde el
  centroide, extendida hasta la cara menos `side_cover`, con su propia fila de la cartilla («tirante Cn capa i»). Su
  concreto debajo (factor de barra superior) se calcula por capa.
- **Diferencia con el plan:** la verificación del anclaje en `checks.py` no se hace por capa. El `cb` lateral es el mismo
  en todas, y esa verificación no usa el factor de barra superior, que solo entra en el despiece. Queda como estaba.
- **Oráculo** (`tests/oracles/derive_stm_ties.py` → `stm_ties.json`, sin el paquete):
  - cada caso declara `cover`, `max_layers` y `layer_spacing`, y cada elección lleva sus capas;
  - las tres elecciones anteriores no cambian (solo el formato, con el número de capas);
  - casos nuevos: «dos-capas» (2 + 2 #8), «recubrimiento-impide-dos-capas» (no cabe) y «una-capa-maxima» (con
    `max_layers = 1` se reproduce la regla anterior).
- **Pruebas** (fallaban antes de implementar):
  - un tirante que no cabe en una capa va en dos y, con `max_layers = 1`, no cabe;
  - el número de capas es único por cadena;
  - `min_layer_spacing` en los dos perfiles;
  - dos barras paralelas a db + s_v en el despiece;
  - la prueba del FAIL, con la nota nueva.
  - `select_ties` recibe ahora la base de cálculo, porque necesita la separación del perfil; las pruebas que lo llaman se
    adaptaron a la firma.
- **Huellas:** cambian las de los cuatro ejemplos STM, `resultado.json` y `memoria.txt`, solo por el formato.
  - Comparado contra `main` en un worktree temporal: `"layers": 1` en cada tirante, el texto de la regla y las columnas
    «Capas» y «Cabe».
  - El diseño no cambia (3 #6, 852 mm², largo 2200 mm) y el dibujo tampoco. Se regeneraron con este registro.

### D-198: STM, fase F7a: layout 3D (dominio prismático, LP, simplificación y GO en 3D)

- **Fecha:** 2026-12-11
- **Alcance:** el STM pasa a 3D en `mechanics/stm/`. La entrada, el engine y los reportes no cambian: llegan en F7c.
  - `solid.py` (nuevo): `PrismDomain` (planta de F1 con sus aberturas, extruida entre z0 y z1), `prism`,
    `effective_prism`, la malla 3D y las cargas y apoyos en área;
  - `ground.py`: la ground structure acepta `Domain | PrismDomain`;
  - `simplify.py`: colinealidad, celdas y cruces en 3D;
  - `geometry.py`: la GO en `dim` genérico;
  - `milp.py`: error explícito en 3D;
  - `domain.py`: `Domain.grid`, la misma interfaz que el prisma.
- **Decisiones del usuario (2026-12-11):**
  - F7 se divide en F7a (layout 3D), F7b (verificaciones 3D) y F7c (cabezales);
  - la GO entra en F7, en 3D;
  - en los cabezales, el STM es una alternativa elegible frente a las secciones (CRSI, D-138). Qué verificaciones
    seccionales reemplaza se decide en el plan de F7c, tras leer ACI 13.4.6 y NSR C.15.
- **Decisiones de F7a:**
  1. **Dominio sólido = prisma.** Un polígono en planta, con aberturas que atraviesan todo el alto, extruido entre z0 y
     z1. Cubre los cabezales y las plantas en L. `PrismDomain` expone la misma interfaz que `Domain` (`contains_point`,
     `contains_segment`, `convex`, `openings`, `outline`, `grid`). Un segmento está dentro si sus extremos están entre
     z0 y z1 y su proyección en planta está dentro del polígono (F1). En un prisma esto basta.
  2. **Dominio efectivo:** la planta se retranquea `cover` con `polygon.inset` (D-185) y z0 y z1 se corren `cover` hacia
     adentro. Si el recubrimiento degenera el alto o la planta, da `ValueError`.
  3. **Malla 3D:** la malla de la planta (F1, ajustada a las caras) por los niveles de z, con la misma separación
     ajustada al alto, de modo que z0 y z1 caen en niveles de la malla.
  4. **Cargas y apoyos en área:** un rectángulo (centrado) o un círculo sobre un nivel, para la columna arriba o la
     cabeza del pilote abajo. Toma los nudos de ese nivel dentro del área y les reparte la carga por partes iguales (la
     resultante se conserva), o los restringe en los ejes dados. La reacción total del área y su verificación quedan
     para F7b.
  5. **Ground structure 3D:** la misma función, con el member adding desde barras cortas (`initial_length`; en el
     oráculo, √3·s, para que entren las diagonales del cubo de la malla).
  6. **Simplificación 3D:**
     - la colinealidad usa la norma del producto cruz;
     - las fusiones miran las celdas vecinas en las tres direcciones;
     - en 3D, dos barras «se cruzan» si la distancia mínima entre los segmentos es ≤ tol·(la mayor longitud), lejos de
       sus extremos. El punto de corte es el medio de los dos puntos más cercanos, y lo usa el posproceso de cruces
       (D-191). En 2D el corte sigue siendo el exacto.
  7. **GO en 3D:**
     - Las derivadas de l = ‖Δ‖ y de c = Δ/l van en forma cerrada para `dim` genérico: ∂l/∂Δ = ĉ y
       ∂²l = ∂c/∂Δ = (I − ĉĉᵀ)/l. La segunda derivada de c es ∂²c_k/∂Δ_i∂Δ_j = (3ĉ_kĉ_iĉ_j − δ_kiĉ_j − δ_kjĉ_i −
       δ_ijĉ_k)/l².
     - En 2D se conservan las expresiones de F4b y `np.hypot`, para que la GO 2D dé exactamente lo mismo (criterio del
       plan). La vía genérica se usa solo con dim ≥ 3.
     - **Zona de movimiento** (análoga al octógono de D-189): sobre los ejes en que el nudo se mueve, el cubo
       |Δi| ≤ r·cos(π/8) cortado por ±Δx ± Δy ± Δz ≤ r·(cos(π/8) + sin(π/8)). Sus vértices son las permutaciones de
       (±cos, ±sin, 0)·r y están sobre la esfera, así que el nudo nunca sale de ella. Con dos ejes, es el octógono.
     - Filas del dominio del prisma: las normales de los lados en planta y los planos z0 y z1.
  8. **MILP sin cruces (F4c): solo 2D.** En 3D, dos barras casi nunca se cortan, así que en 3D `optimize_layout_milp` da
     `ValueError`. En 3D el posproceso de cruces (punto 6) cubre los casos casi coincidentes.
- **Oráculo** (`tests/oracles/derive_stm_solid.py` → `tests/oracles/mechanics/stm_solid.json`, sin el paquete):
  - **Cabezal de 4 pilotes**, con a = 600, h = 800 (h ≤ 2a) y P = 10⁶ N con σ = 1 en las dos áreas. Se corrigió con el
    usuario:
    - los pilotes se restringen solo en z, más las restricciones mínimas de estabilidad (x, y, z en uno; y, z en otro).
      Con los pilotes articulados en x e y, no hay tirantes;
    - la forma cerrada V = P(4a² + h²)/(hσ) = 2.6·10⁹ es el óptimo solo sobre la ground structure de esos 5 nudos (10
      barras), y solo si h ≤ 2a. Con h > 2a conviene una biela vertical y una pirámide.
  - Se verifica también por enumeración de las bases del LP en esas 10 barras: el mismo volumen.
  - Además: el prisma (contención de puntos y segmentos con la abertura de una planta en L), la zona poliédrica (lado
    cos(π/8), diagonal cos(π/8) + sin(π/8), 24 vértices sobre la esfera) y las derivadas 3D.
- **Pruebas** (`tests/test_stm_solid.py`, 14; las de la GO 3D fallaban antes de generalizar `geometry.py`):
  - el prisma, el retranqueo, la malla 3D (5·5·4 nudos) y las cargas en área;
  - la pirámide sobre la ground structure mínima, a 10⁻⁶;
  - en la malla densa (s = 300), solo V_malla ≤ V_pirámide, y el member adding da lo mismo que el LP completo;
  - la ground structure 3D dentro del prisma;
  - el MILP en 3D da error;
  - colinealidad y cruces en 3D;
  - la zona inscrita, que en 2D se reduce al octógono;
  - las derivadas por barra y ensambladas contra diferencias finitas;
  - la GO 3D: volumen ≤ LP, equilibrio y nudos dentro del prisma.
- **Mediciones** (cabezal de 4 pilotes con la carga en el nudo superior central, s = separación de la malla):

  | Caso | Nudos | Barras | LP completo | Member adding | V / V_pirámide |
  | --- | --- | --- | --- | --- | --- |
  | a = 600, h = 800, s = 300 | 100 | 4 131 | 0.6 s | 0.4 s | 1.000 |
  | a = 600, h = 800, s = 200 | 245 | 24 672 | 5.9 s | 1.8 s | 0.987 |
  | a = 1050, h = 900, s = 300 | 257 | 27 386 | 6.1 s | 2.8 s | 0.931 |
  | a = 1050, h = 900, s = 150 | 1 575 | 1 026 442 | — | 94.9 s | 0.897 |

  Con mallas más finas, el LP encuentra abanicos más livianos que la pirámide, como previó el usuario. El member adding
  da el mismo volumen que el LP completo y es de 2 a 3 veces más rápido. La separación por omisión de los cabezales se
  fija en F7c con estas cifras.
- **Regresión 2D:** las pruebas de STM (299 passed y 7 lentas omitidas), las lentas de HG15 (GO y costo por nudo) y las
  cuatro huellas STM no cambian.
- **Diferencias con el plan:**
  - las áreas quedaron en `solid.py` y no en `loads.py`, porque dependen de la malla 3D. `loads.py` no cambia;
  - la proyección de los puntos de carga y apoyo al dominio efectivo queda para F7c, donde se arma la entrada;
  - X24-3 no se comparó: su geometría y sus cargas tienen datos marcados [VERIFICAR] en NOTES.

### D-199: STM, fase F7b: verificaciones 3D (bielas, nudos con placa, tirantes, restricción y cabida)

- **Fecha:** 2026-12-11
- **Alcance:** las verificaciones del STM en 3D, neutras respecto del elemento. El cabezal llega en F7c.
  - `domain/strut_and_tie/solid_checks.py` (nuevo): `solid_checks(basis, layout, domain, loads, details)`, para un layout
    en un prisma (D-198);
  - `domain/strut_and_tie/details.py`: `AreaPlate` (rectangular o circular, en la cara inferior o superior) y
    `SolidDetails`;
  - `domain/strut_and_tie/checks.py`: comparte con 3D `spec_of`, `restraint_cases`, `strut_beta`, `tie_areas` y
    `anchorage_check`. En 2D no cambia nada (huellas iguales);
  - `mechanics/stm/solid.py`: `PrismDomain.ray_exit`, `PrismDomain.clearance` y `segment_distance`;
  - `mechanics/stm/nodal.py`: `acute_angle` acepta 3D (en 2D, la misma fórmula).
- **Lectura de la norma (ACI 318-25, texto extraído del PDF):**
  - 13.2.6.5 permite diseñar fundaciones con el STM;
  - R13.2.6.5: el cabezal con STM 3D debe cumplir además los límites de cortante de 23.4.4;
  - 13.4.6.5: un cabezal diseñado con el STM queda exento del cortante en una y dos direcciones;
  - 13.4.6.6 y R13.4.6.6: fce según 23.4.3; en los cabezales suele tomarse de las filas (d) o (f) de la Tabla 23.4.3(a),
    porque la malla de 23.5 no es práctica;
  - 23.5.3(b): la biela está restringida si el concreto se extiende a cada lado al menos la mitad de su ancho.
  - Lo propio del cabezal va a F7c.
  - El PDF de NSR-10 está escaneado, sin texto: C.15 se lee en F7c.
- **Decisiones del usuario (2026-12-11):** el plan, con las decisiones 1 a 9 y estos ajustes.
  1. En 3D una biela **no** se clasifica de borde automáticamente, porque es la única hipótesis no conservadora: solo
     por declaración (`roles`). En la prueba de E5, S2 se declara de borde.
  2. La biela cuadrada y la cabida con cuadrados y cubos equivalentes se presentan como **hipótesis del módulo**, no
     como requisito normativo. La norma no fija la forma; 23.2.2 solo exige una geometría coherente. Así lo dice la
     nota de cada Check.
  3. Las fórmulas del comentario y de la literatura citan su fuente en la cláusula:
     - ws o Acs: R23.2.6b / C-RA.1;
     - wt: R23.8.1 / C-RA.4.2;
     - ℓanc: R23.8.4 / C-RA.4.3;
     - el reparto de la placa: Wight 9.ª ed., Ej. 17-1.
  4. **Regla para F7:** donde la norma calla, la opción conservadora, con la fuente citada. Si E5 contradice ACI 318-25,
     manda la norma.
  5. `solid_checks.py` no repite nada normativo: φ, 0.85, βs, βn, βc, el ángulo mínimo y los límites de fy vienen de
     `codes/<perfil>/`. Una prueba revisa con el AST que el módulo no tenga literales de norma.
  6. Prioridad de F7c: 23.4.4 en 3D (R13.2.6.5). Sin ella, en ACI toda biela de cabezal sin malla va con βs = 0.4 (fila
     (f)); si la cumple, aplica la fila (e) con 0.75.
- **Decisiones de F7b (las del plan):**
  1. **Biela cuadrada** (hipótesis): el área requerida es F/(φ·fce), sin espesor.
  2. **Placa 3D:**
     - aplastamiento R ≤ φ·fce,n·A (23.9.1);
     - cada cara de la zona frente a φ·fce,n;
     - la placa se reparte entre las bielas en proporción a la componente normal de su fuerza (D-192, decisión 6);
     - **Acs = Ai·sinθ + A_tr·cosθ**, la fórmula de R23.2.6b con el ancho fuera del plano igual al lado de la parte Ai:
       - A_tr es wt·√Ai con el tirante anclado;
       - sin tirante, A_tr es la cara trasera requerida, F·cosθ/(φ·fce,n);
       - con un solo extremo en la placa, reproduce el nudo N1 de E5.
     - La cara de un tirante es wt por el lado menor de la placa.
  3. **βc (solo ACI):**
     - A1 es el área de la placa y A2 la base del tronco 1:2 dentro del prisma, con el mismo retiro en todos los lados
       (`frustum_base`, la regla de D-192);
     - en una placa circular, βc = 1 (conservador);
     - con `confinement=False`, βc = 1 en todas (la hipótesis de E5);
     - en NSR, 1.
  4. **Biela de borde:** solo declarada (ajuste 1).
  5. **23.5.3(b) automático (ACI):**
     - el tramo libre de la biela va entre donde su eje sale del cubo de cada extremo;
     - en él, la holgura hasta el contorno, medida perpendicular al eje, debe ser ≥ w. Hasta un plano a la distancia δ
       con normal n, la holgura es δ/√(1 − (n·eje)²);
     - se muestrea en 11 puntos;
     - una biela restringida (declarada o automática) no exige malla (Tabla 23.5.1, fila (c)), pero sin malla su βs es el
       reducido;
     - la malla 3D no está implementada: una biela interior no restringida da `BLOCKED` en «Refuerzo distribuido»;
     - en NSR no se exige malla y los puntales van con 0.60λ.
  6. **Nudo sin placa:** cada cara con Fi/(φ·fce,i), D-193 sin el espesor. Un tirante que sigue recto por el nudo cuenta
     con la diferencia.
  7. **Cabida** (hipótesis):
     - la biela, con la mitad de su ancho, dentro del prisma en su tramo libre;
     - dos bielas que no comparten nudo, a una distancia ≥ (w1 + w2)/2 entre sus tramos libres;
     - el cubo de cada nudo sin placa dentro del prisma y sin superponerse con otro;
     - el eje de cada tirante dentro del prisma.
  8. **Tirantes:** el área (F5a) y el anclaje.
     - En una placa: ℓanc = e + ℓb/2 + (wt/2)/tanθ, con e hasta la salida del eje por el prisma menos el recubrimiento y
       ℓb el largo de la placa en la dirección del tirante.
     - En un nudo sin placa: e más el tramo dentro de su cubo.
     - La selección y el acomodo de las barras en la franja quedan para F7c.
  9. **Código:** un módulo nuevo que reutiliza `checks.py`, `classification.py`, `codes/` y `nodal`. `checks.py` no cambia
     de comportamiento.
- **Oráculo:**
  - **MNL-17(21), cap. 14, E5** (cabezal de 5 pilotes, ACI 318-19, in.-lb), transcrito en NOTES y convertido a SI con 1 %
    de tolerancia. Se le da a las verificaciones la cercha del libro: S1, S2, S3 y T1, con las placas de E5.
    - Sus números se comparan con el perfil **NSR-10**, porque E5 usa βs = 0.6 (ACI 318-19, igual a C-A.3.2.2(b)).
    - Con ACI 318-25, la diagonal va con βs = 0.4 (fila (f)).
  - `tests/oracles/mechanics/stm_solid.json` agrega la geometría resuelta a mano (salida de rayos, holgura
    perpendicular y distancia entre segmentos). Los valores de D-198 no cambian.
- **Diferencias con E5 (manda la norma, ajuste 4):**
  1. **N1 es CTT, no CCT.**
     - Ancla dos tirantes T1 (en x y en y), así que βn = 0.6 (Tabla 23.9.2(c) / C-A.5.2.3).
     - El aplastamiento da φFnn = 299.9 kip ≥ 220 kip; E5 da 399.8 kip porque mira el nudo en el plano de un solo tirante.
     - La prueba sigue a la norma. Ese cambio se hizo después de la primera corrida y está documentado en el docstring.
  2. **S1 en N1 queda en el 100.05 %.** Con α exacto (30.795°): S1 = 429.7 kip y φFns = 429.5 kip. E5 da «OK» porque
     redondea ws a 20.1 in. La prueba compara los valores (1 %), no el estado.
  3. **Extremo superior de S1:**
     - E5 elige la cara trasera del nudo superior tan alta como haga falta (ws1 = 15.7 in) y luego verifica la altura
       total;
     - D-192 usa la cara trasera mínima (la que pide la componente horizontal), que es conservadora: S1 da 1.56 allí.
  4. **Cabida bajo la columna:** las cinco placas de E5 bajo la columna dejan S3 a 7 in de las S2, y se superponen. E5
     desprecia esa incoherencia (Step 14, nota 2); 23.2.6 no la permite.
- **Pruebas** (`tests/test_stm_solid_checks.py`, 13; fallaban antes de implementar):
  - E5: fuerzas, nudo N1 y biela S1, S3 y tirantes, y el nudo N1 del caso II (228 kip, wt = 16 in);
  - E5 con ACI (βs = 0.4) y S2 sin declarar (interior);
  - las notas de hipótesis y las fuentes citadas;
  - βc = 5/3 con un pilote a 100 mm del borde;
  - 23.5.3(b) automático, declarado y en NSR;
  - cabida: una biela que sale del prisma y dos que se superponen;
  - el reparto de la placa entre dos bielas;
  - sin literales de norma.
- **Geometría** (`tests/test_stm_solid.py`): una prueba con el oráculo. Se escribió después del código, así que se
  verificó con 3 mutaciones: la holgura sin el factor, el rayo hacia abajo y la distancia sin recorte. Las tres quedaron
  detectadas; las dos últimas solo después de agregar al oráculo un rayo hacia abajo y un caso de la rama de recorte.
- **Regresión 2D:** las pruebas de STM y las cuatro huellas STM no cambian.

### D-200: STM, fase F7c: el STM como método de los cabezales sobre pilotes

- **Fecha:** 2026-12-11
- **Problema:** F7a y F7b dejaron el layout y las verificaciones 3D, pero ningún elemento las usaba: los cabezales (D-138)
  se verificaban solo por secciones (guía CRSI).
- **Norma leída** (NOTES, «Fuentes de F7c»): NSR-10 C.15.5.3 y CR15.5.3 (pág. C-294, de la imagen escaneada) y ACI
  23.4.4 y 23.4.4.1 (texto del PDF); ACI 13.2.6.5, R13.2.6.5, 13.4.6.5 y R13.4.6.6 de F7b.
- **Decisiones del usuario (consulta de F7c, 2026-12-11):**
  1. **Método por cabezal:** `method: "sections" | "stm"` (`sections` por omisión). Con `stm`, el STM reemplaza el
     cortante en una y dos direcciones y los límites CRSI (ACI 13.2.6.5 y 13.4.6.5; NSR-10 C.15.5.3); las demás
     verificaciones se conservan. El diseño por búsqueda sigue por secciones; el STM en el diseño queda para F8.
  2. **ACI 23.4.4 por dirección:** en x y en y, en las caras de cada columna: Vu = el cortante del cuerpo libre con la
     reacción interpolada de 13.4.6.7 (`FactoredCap.beyond`, la fuente del cortante por secciones, con la mala ubicación y
     el peso), bw = el ancho del cabezal en la cara, d = la promedio de la malla inferior y θ el de la diagonal proyectada
     en el plano con el tirante (de la columna al pilote más lejano más allá de la cara: el menor θ); λs de 23.4.4.1(b)
     sin malla. Si cumplen las dos direcciones, las bielas interiores van con la fila (e) de la Tabla 23.4.3(a) (0.75);
     si no, con la (f) (0.4). Se citan 23.4.4, R13.2.6.5 y 13.4.6.7. La norma no limita √f′c en 23.4.4.
  3. **NSR-10 C.15.5.3:** con un pilote a más de 2·(h − empotramiento) del eje de la columna más cercana, el STM da
     BLOCKED («C.15.5.3 exige el método por secciones») y el cabezal se verifica además por secciones; si se permite,
     todos los puntales con C-A.3.2.2(b) (0.60λ). NSR-10 no tiene 23.4.4.
  4. **Tirantes con la malla declarada (o diseñada):** las barras de la malla de la dirección del tirante cuyo eje cae
     dentro del **ancho del pilote**, centrado en la línea del tirante (franja angosta; fuente: MNL-17 E5, Step 7, y ACI
     23.8.1 / NSR C-A.4.2). Un tirante que no es paralelo a x ni a y (desvío > `stm.chain_angle`, 5°) o sin malla en su
     cara: «Tirante: franja» FAIL y «Tirante: area» FAIL con As = 0.
- **Ajustes del usuario al aprobar el plan:**
  1. **Malla uniforme frente a franjas (consulta del usuario):** el cabezal solo admite, por dirección, una malla de
     designación y separación únicas (`Mat`/`BarSet` en `model/footing.py`), con `band_spacing` únicamente en la franja
     γs de la dirección corta con una columna (D-059, punto 4; validador `FootingBody._check_body`). No hay franjas sobre
     los pilotes ni con otro diámetro. **Las franjas concentradas declarables quedan para F8.** Medición en los ejemplos
     (abajo).
  2. **El brazo 2d − h es hipótesis del módulo** y la memoria lo presenta así, con su fuente.
  3. **`joint_fraction` se volvió a medir con los cabezales** (abajo) antes de fijarlo.
- **Hipótesis del módulo** (la norma no las fija; en la nota de «Cabezal: bielas y tirantes» y en la memoria):
  - **Brazo 2d − h:** los nudos inferiores en el centroide de la malla inferior (h − d sobre la cara inferior) y los
    superiores a la misma distancia de la cara superior. Con MNL-17 E5 (h = 50 in, d = 39.5 in) da 29 in frente a los
    29.5 in del libro: conservador.
  - **Cargas:** cada pilote en su nudo central con su reacción del cabezal rígido (`cap_analysis`, guía CRSI, como E5) sin
    la mala ubicación (ΔR no cierra el equilibrio) y su fuerza horizontal (con las cargas de las columnas, el cortante de
    las columnas repartido por igual). Cada columna en cinco nudos (centro y ±c/4) que **cierran el equilibrio**: su
    vertical (la declarada, ajustada al total: el peso del cabezal, el relleno y las sobrecargas baja por las columnas,
    conservador; E5 lo desprecia), el cortante contrario al de los pilotes y el par que anula el momento resultante,
    lineal en sus nudos (con varias columnas, repartido por igual). Tres apoyos mínimos de estabilidad (D-198) quitan los
    modos rígidos; con el cierre, toman 0 kN (aviso si pasan de 10⁻³ de la carga).
  - **Prisma de la verificación** desde la cabeza de los pilotes hasta la cara superior (como E5); el del layout, entre
    los dos niveles, con la planta retranqueada `cover`.
- **Mediciones** (cabezal CP1 de `cabezal_columna`: 2000 × 2000 × 900 mm, cuatro pilotes de 400 mm, malla #7 a 150 mm;
  ACI, s = 300 mm):

  | Cargas en el área de pilotes y columnas | Combinaciones | GO | joint_fraction | Nudos | Barras | Tirantes | Tiempo |
  | --- | --- | --- | --- | --- | --- | --- | --- |
  | repartidas en toda el área, peso en los nudos superiores | 1 | sí | 0.06 | 82 | 169 | 45 | 8 s |
  | repartidas en toda el área, peso en los nudos superiores | 3 | no | 0.06 | 100 | 535 | 358 | 258 s |
  | concentradas (la versión adoptada) | 1 | sí | 0 | 27 | 57 | 37 | 6 s |
  | concentradas | 1 | sí | **0.06** | **10** | **22** | **5** | **3 s** |
  | concentradas | 3 | sí | 0.06 | 19 | 67 | 43 | 51 s |
  | concentradas | 3 | no | 0.06 | 19 | 86 | 61 | 55 s |

  - **`joint_fraction` = 0.06 se mantiene** (D-194): con una combinación deja la pirámide (columna, cuatro diagonales y
    tirantes entre pilotes); sin longitud de nudo, 37 tirantes. Las cargas concentradas reemplazaron a las repartidas
    porque cada nudo cargado pide su propio camino hasta los pilotes.
  - **Varias combinaciones que se invierten (riesgo 12, ahora en 3D):** con las tres del ejemplo (gravedad y sismo en los
    dos sentidos) el LP conjunto da 43 tirantes, la mayoría diagonales.
- **Malla uniforme y franja = ancho del pilote, medición en los ejemplos `cabezal_stm` (riesgo):**
  - por secciones el cabezal **cumple** en los dos perfiles; con el STM **no cumple**;
  - ACI: 23.4.4 no cumple (Vu = 1769 kN > φVlím = 1607 kN, con +ΔR y el peso), así que las bielas van con 0.4; de los
    43 tirantes, 39 son diagonales sin refuerzo en la malla y los demás toman 3 #7 (1 en uno) de la franja; fallan
    bielas, nudos, tirantes (área y anclaje), cabida y ángulos, y el refuerzo distribuido queda BLOCKED (malla 3D no
    implementada, bielas no restringidas);
  - NSR-10: C.15.5.3 lo permite (849 mm ≤ 2·825 mm); 43 tirantes, 39 diagonales; mismas fallas sin 23.4.4;
  - con una sola combinación (gravedad), 5 tirantes: 3 sobre las líneas de pilotes con 3 #7 y 2 diagonales.
  - **Conclusión:** con la malla uniforme y la franja angosta el STM es mucho más exigente que las secciones; queda
    como riesgo y como motivo de F8 (franjas concentradas declarables y STM en el diseño).
- **Implementación:**
  - `model/pile_cap.py`: `method` y `stm` (`CapStmOptions`: `grid_spacing` 300, `joint_fraction` 0.06, `geometry`,
    `time_limit` 600 s, `chain_angle` 5°).
  - `codes/<perfil>/pile_cap.py`: `strut_and_tie_permitted` (C.15.5.3; en ACI, siempre, 13.2.6.5) y
    `diagonal_tension_limit` (ec. 23.4.4 con 23.4.4.1; NSR, None), con sus cláusulas; protocolo en `registry.py`.
  - `domain/pile_cap/stm.py` (`cap_stm`, `tie_band`, `CapStm`): permiso, 23.4.4 por cara, layout 3D (F7a, con GO y el
    modelo reportado en equilibrio de `region.reported_layout`, antes `_reported`), franjas y `solid_checks` (F7b); los
    Checks llevan el id del cabezal y la barra o el nudo en la nota.
  - `SolidDetails.diagonal_tension` y `solid_checks._beta`: la fila (e) para las bielas interiores si el elemento cumple
    23.4.4 y el perfil tiene esa fila.
  - `domain/pile_cap/checks.py`: `cap_analysis` agrega `CapAnalysis.stm`; `_shear` cambia el cortante por el STM (con
    C.15.5.3 BLOCKED, el STM y las secciones).
  - `reporting`: `pile_caps[].stm` en el resultado, el capítulo «Modelo de bielas y tirantes» con las figuras en planta y
    alzado (`cap_stm_figures`, con `stm_svg` de D-195), el de las verificaciones del STM, convenciones y limitaciones
    propias y el glosario («Cabezal: bielas y tirantes», «Cabezal: cortante de las bielas», «Tirante: franja»).
- **Pendiente para el usuario:** la limitación de los cabezales por secciones sigue diciendo «Puntal-tensor … falta
  implementación» para no cambiar sus huellas (criterio del plan); cambiar el texto mueve las huellas de todos los
  cabezales (solo la memoria).
- **Oráculo:** `tests/oracles/derive_pile_cap_stm.py` → `tests/oracles/mechanics/pile_cap_stm.json` (d por dirección y su
  promedio, el brazo 2d − h, 23.4.4 en una dirección con λs, C.15.5.3 permitido y no, y la franja del pilote: 3 barras).
- **Pruebas:** `tests/test_pile_cap_stm.py` (12; fallaban antes de implementar): entrada y opciones, reglas del perfil
  contra el oráculo, franja, brazo e hipótesis, equilibrio con las reacciones del cabezal rígido, 23.4.4 contra el
  oráculo, fila (e) con h = 1100 mm, fila (f) en CP1, NSR sin 23.4.4 y con C-A.3.2.2(b), C.15.5.3 BLOCKED con secciones,
  el reemplazo del cortante y el engine.
  - **Ajuste de las pruebas (premisa equivocada, informado al usuario):** suponían que CP1 cumple 23.4.4 (mi cálculo a
    mano sin ΔR ni el peso); no cumple. La prueba de la fórmula ahora compara con el oráculo y exige que el estado
    corresponda a Vu ≤ φVlím; la rama «fila (e)» usa CP1 con h = 1100 mm y la rama «fila (f)», CP1 (antes h = 750 mm).
- **Ejemplos y huellas (cambio registrado):** `examples/<perfil>/cabezales/una_columna/cabezal_stm.json` (CP1 con
  `method: stm`, nivel ordinario o DMI), con sus copias en `pruebas/` y la fila en los LEEME; huellas nuevas de los dos.
  Los cabezales por secciones no cambian.
- **Decisión del usuario tras F7c (2026-12-11): en los cabezales, el método por secciones sirve para diseño y
  verificación (como hoy); el STM es solo para diseño.** Con `method = "stm"` el usuario no declarará la malla: el STM
  propondrá el refuerzo (franjas concentradas sobre las líneas de pilotes y el mínimo de fundaciones en el resto) y
  verificará ese mismo armado (fase F7d, antes de F8). La verificación STM de una malla declarada se elimina en F7d.
- **Cierre de F7c (ajustes del usuario):**
  1. **a_t = 0 fuera de los ejes de los tirantes** (`LayoutOptions.tie_axes` y `tie_angle` en `mechanics/stm/layout.py`:
     cota superior cero del acero y sin término de tracción en el criterio del member adding; la GO evalúa cada paso
     con ese LP). Base: el tirante necesita refuerzo a lo largo de su eje (ACI 23.8.1 / NSR C-A.4.2).
     - **Desviación que el usuario debe confirmar:** además de x e y se permite **z** (los pasadores de la columna o el
       anclaje del pilote). Con solo x e y, el caso 0.9D+EX del ejemplo es **infactible**: la columna tiene e = M/P =
       400/1097 = 0.36 m ≫ c/6 = 0.08 m y su lado en tracción solo baja al cabezal por un tirante vertical. Los tirantes
       verticales no tienen refuerzo de la malla: «Tirante: franja» FAIL («su armado queda para F7d»).
     - Con la restricción, el member adding no arranca: su conjunto inicial (barras ≤ √3·s) no une los pilotes en x ni
       en y (los pilotes no caen en las filas de la malla), así que el primer LP es infactible. Si pasa, se repite con el
       LP completo (`initial_length = None`); con una combinación tarda unos 2 s.
  2. **+ΔR en las cargas del STM** (`FactoredCap.reaction`, con la mala ubicación del lado de la compresión), coherente
     con el Vu de 23.4.4. Las columnas cierran el equilibrio, así que su carga crece en ΣΔR (conservador).
  3. **El texto de limitaciones de los cabezales por secciones** ya no dice que falta el puntal-tensor (huellas de la
     memoria de los 21 cabezales, registradas aquí).
  4. **Cabezales de 5 (E5), 6 y 9 pilotes** con una combinación de gravedad (1.2D + 1.6L), malla uniforme (E5 #9 a 300;
     6 y 9 pilotes #7 y #8 a 150), ACI con nivel ordinario (NSR, iguales salvo la fila):

     | Cabezal | Secciones | STM: nudos / bielas / tirantes | Volumen (m³) | Tx STM / convencional (kN) | Biela máx STM / convencional (kN) | 23.4.4 | STM: lo que falla |
     | --- | --- | --- | --- | --- | --- | --- | --- |
     | E5, 5 pilotes (uno central), h = 50 in | As mín. de la malla | 11 / 13 / 4 | 1.29 | 2850 / 3313 | 2276 / 2621 | cumple (2217 ≤ 2285 kN), fila (e) | bielas 12, tirantes 4 (1 #9 en la franja de 14 in), refuerzo distribuido BLOCKED |
     | 6 pilotes (2 × 3), h = 1000 | flexión, As mín. y cortante en x | 12 / 16 / 5 | 1.97 | 3126 / 3573 | 1961 / 2223 | no (1877 > 1027 kN), fila (f) | bielas 14, nudos 5, tirantes 5 (3 #7), cabida 4 |
     | 9 pilotes (3 × 3, uno interior), h = 1200 | **cumple** | 15 / 21 / 6 | 3.32 | 3409 / 3942 | 2104 / 2102 | no (2651 > 2422 kN), fila (f) | bielas 21, nudo 1, tirantes 6 (3 #8), cabida 4 |

     - «Convencional»: la analogía de viga de los manuales (guía CRSI; Wight), T = Σ R·|x|/brazo de los pilotes de un
       lado del eje de la columna, y la biela del pilote más lejano, R/sinθ, con el mismo brazo 2d − h. El STM da un Tx
       13–14 % menor (reparte por el pilote central y entre filas) y la misma biela máxima en el de 9 pilotes.
     - Con una combinación el modelo es limpio (todos los tirantes sobre las líneas de pilotes, en x o y); falla por las
       bielas (βs 0.4 o 0.6 sin la malla de 23.5, con la biela cuadrada) y por los tirantes con la malla uniforme y la
       franja = ancho del pilote: es lo que F7d resuelve proponiendo las franjas.
     - E5 por el camino del cabezal (no la cercha del libro, que sigue en `test_stm_solid_checks.py`): brazo 758 mm (29.8
       in) frente a 29.5 in; Tx = 2850 kN frente a 2·T1 = 522 kip = 2322 kN del libro (el STM lleva +ΔR y el peso por la
       columna; el libro, las cargas en subnudos a ±7 in sin ΔR).
     - El ejemplo `cabezal_stm` (tres combinaciones, el sismo se invierte): 128 miembros en ACI, 96 en NSR (riesgo 12),
       27 a 34 s; falla, y por secciones cumple.
- **Pruebas del cierre:** dos más en `tests/test_pile_cap_stm.py` (14): solo las barras alineadas con x, y o z llevan
  acero, y las cargas del STM llevan +ΔR.
- **Huellas del cierre (cambio registrado):** cambian las memorias de los 21 cabezales por secciones (el texto de
  limitaciones) y el resultado de los dos `cabezal_stm` (la restricción y +ΔR).

### D-201: STM, fase F7d: el STM diseña el refuerzo del cabezal

- **Fecha:** 2026-12-11
- **Problema:** en F7c (D-200) el STM verificaba la malla declarada y, con la malla uniforme, fallaba donde las secciones
  cumplen. Decisión del usuario tras F7c: en los cabezales, las secciones sirven para diseño y verificación y **el STM
  solo para diseño**. Con `method = "stm"` el usuario no declara la malla: el STM propone el refuerzo, lo verifica y lo
  despieza.
- **Norma leída** (texto del PDF de ACI 318-25; NSR-10 de D-200):
  - **13.2.6.5:** «Foundation design in accordance with the strut-and-tie method, Chapter 23, shall be permitted.»
  - **R13.2.6.5:** «Pile caps may be designed using a three-dimensional strut-and-tie model satisfying Chapter 23
    (Adebar et al. 1990) provided the shear force limits of 23.4.4 are also satisfied.»
  - **13.4.6.5:** «Except for pile caps designed in accordance with 13.2.6.5, the pile cap shall be designed such that
    (a) is satisfied for one-way foundations and (a) and (b) are satisfied for two-way foundations»: (a) φVn ≥ Vu de
    22.5 (una dirección) y (b) φvn ≥ vu de 22.6 (dos direcciones), con Vu de 13.4.6.7.
  - **NSR-10 C.15.5.3:** el Apéndice C-A sustituye «C.11.11 y C.15.5.4», los dos de cortante.
  - **Conclusión (corrección del usuario):** ninguna de las dos normas dice que el STM reemplace la flexión, solo el
    cortante en una y dos direcciones. **La flexión por secciones se mantiene** con `method = "stm"`.
- **Decisiones del usuario (consulta de F7d, 2026-12-11):**
  1. **Layout sin restringir la dirección horizontal de los tirantes.** Se revierte la restricción a_t = 0 fuera de x,
     y o z del cierre de F7c (D-200; `LayoutOptions.tie_axes` y `tie_angle` se eliminaron). Solo como desempate entre
     soluciones de igual volumen: el costo del acero de las barras no alineadas con x ni y se multiplica por (1 + ε),
     ε = 10⁻⁶ (`preferred_axes`, `preference`).
  2. **Tirantes verticales solo dentro del área de la columna o de un pilote** (`vertical_steel_zones`,
     `vertical_angle` = `chain_angle`): una barra casi vertical lleva acero solo si sus dos extremos caen en planta en la
     misma zona. Las oblicuas en 3D, en ninguna (solo bielas). Bajo la columna, la mitad de sus pasadores (los de su mitad
     del área); sobre un pilote, `pile.anchorage` (campo nuevo, `{designation, count}`); sin ellos, INCOMPLETE. Horquillas
     propuestas: F8.
  3. **Una franja por cadena** de tirantes horizontales colineales (D-196), en la dirección del tirante (ortogonal,
     diagonal u oblicua), de cara a cara menos el recubrimiento a lo largo de su eje, con las barras del mayor Ats,req de
     la cadena (`choose_bars`, D-194/D-197, capas hasta `max_layers`, designación común por ancho). **Ancho:** el del
     pilote si los dos extremos de la cadena son pilotes; si no, wt = 2·(h − d) (D-185). Las franjas que se cruzan en
     planta van en niveles distintos (de abajo arriba por mayor Ats,req). Anulaciones por punto (`overrides`), como en
     2D.
  4. **Malla de fondo** fuera de las franjas: la regla mínima de los cabezales (D-138/D-140), As = mín(As,mín, ρt·b·h)
     por franja de 1 m, con la separación máxima del perfil y la menor barra permitida. La superior, solo si el modelo
     pide tirantes arriba.
  5. **Verificaciones con `method = "stm"`:** el STM (en lugar del cortante en una y dos direcciones), la flexión por
     secciones, las geotécnicas, la geometría, los pasadores y el aplastamiento, y el mínimo y la separación de la malla
     de fondo. En la flexión, **cada franja aporta As·cos²θ** en la dirección de cada sección (θ entre la franja y las
     barras de la sección; criterio de Wood–Armer, hipótesis citada), más la malla de fondo que cruza la sección.
  6. **Despiece, cartilla, DL-NET y dibujo** con las barras oblicuas.
  7. **Nivel de los nudos (consulta durante la implementación):** las franjas se apilan desde el recubrimiento y su
     centroide sube sobre el nivel supuesto. Subir los nudos a la franja más alta divergía: el brazo baja, crece el acero,
     entran más capas y 2d − h llega a ser negativo en los cabezales de 6 y 9 pilotes. **Decisión: los nudos inferiores
     en el centroide ponderado de las franjas inferiores**, Σ As·d / Σ As (como la d promedio de la malla de D-200), y los
     superiores a la misma distancia de la cara superior. El STM se repite hasta 5 veces hasta que el centroide y el
     nivel coinciden a 5 mm; si no converge (desde D-216, si además las barras no pueden subir hasta los nudos) o el brazo deja de
     ser positivo, «Cabezal: bielas y tirantes» FAIL con el motivo. Cada tirante lleva en su `TieBars` el centroide real de su franja (wt y anclaje).
- **Hipótesis del módulo** (la norma no las fija; en la memoria):
  - **Malla provisional:** al validar, con `method = "stm"` se inserta una malla inferior con la primera barra de
    `stm.reinforcement.bars` a 300 mm, que solo da la d con la que arranca el modelo (`cap_strength`); la reemplaza el
    armado propuesto.
  - **Apilado:** cada nivel en planta ocupa la altura de su franja más alta, n·db + (n − 1)·s (n capas, s la separación
    libre entre capas del perfil); los niveles se tocan (barra sobre barra donde se cruzan). La malla de fondo no cambia
    los niveles.
  - **Zonas de los pilotes circulares:** el cuadrado circunscrito.
  - **Nudos en la vertical:** sobre cada pilote (nivel superior) y bajo cada punto de la columna (nivel inferior), para
    que sus tirantes z tengan barra aunque no caigan sobre la malla de 300 mm. Sin ellos, el cabezal de tres pilotes
    con sismo era infactible (columna en y = −253.6 y pilote en y = 439.2).
  - **Malla de fondo:** se quitan las barras de la malla que caen dentro de una franja paralela.
  - **Vista «Franjas del STM»** en el plano: el eje y el ancho de cada franja, con su rótulo.
- **Mediciones** (ACI, nivel ordinario, s = 300 mm, `joint_fraction` 0.06, una combinación 1.2D + 1.6L, los cabezales
  de las pruebas; «a» es la distancia de la cara inferior a los nudos inferiores, al final de las pasadas):

  | Cabezal | Nudos / bielas / tirantes | Franjas propuestas (Ats,req) | a (mm) | Ats,req mayor, 1.ª pasada → final | Tiempo | Lo que falla |
  | --- | --- | --- | --- | --- | --- | --- |
  | 4 pilotes, 2000 × 2000 × 900 | 10 / 12 / 2 (diagonales) | 2 diagonales de 8 #9 en 2 capas (5135 mm²) | 232 | 3933 → 5135 (+31 %) | 7 s | bielas 12 (fila (f): 23.4.4 no cumple) |
  | 3 pilotes en triángulo, h = 900 | 9 / 16 / 3 (por los lados) | 3 de 6 #7 (2108 y 2184 mm²), centroides 161, 183 y 206 mm | 183 | 2050 → 2184 (+7 %) | 2 s | bielas 4 |
  | 6 pilotes (2 × 3), h = 1000 | 12 / 16 / 5 | 2 diagonales de 10 #10 en 2 capas (7118), 1 en y de 5 #10 (3728), 2 en x de 2 #10 (1061) | 277 | 4666 → 7118 (+53 %) | 46 s | bielas 14, nudos 2, ángulos 4, 23.4.4 y la franja central γs de la malla de fondo |
  | 9 pilotes (3 × 3), h = 1200 | 15 / 21 / 4 | 2 diagonales de 10 #10 en 2 capas (7708), 2 ortogonales de 8 #10 en 2 capas (5465) | 319 | 4985 → 7708 (+55 %) | 145 s | bielas 21, nudos 3, cabida 4, ángulos 4, 23.4.4 y el área mínima de pasadores |

  - Todas las franjas caben y cumplen «Tirante: area». Lo que falla son las bielas con βs de la fila (f) (0.4) o de 0.6
    sin la malla de 23.5, como en F7c: la propuesta del refuerzo no cambia las bielas.
  - El apilado de los niveles donde se cruzan las franjas sube los nudos y aumenta el acero: hasta +55 % frente a la
    primera pasada, con los nudos en la malla provisional.
  - Con el centroide de la franja más alta (la primera versión), los de 6 y 9 pilotes divergían (2d − h < 0 en la
    segunda repetición); con el ponderado convergen en 3 pasadas y el de 4 pilotes, en 5 (oscila entre 240 y 232 mm).
  - **Ejemplos** (tres combinaciones, el sismo se invierte, riesgo 12): `cabezal_stm` de ACI con 54 miembros y 12
    franjas (#8), a = 224 mm; el de NSR con 50 miembros y 13 franjas. Los dos fallan: bielas, nudos, cabida, anclajes y
    los tirantes verticales bajo la columna, donde la mitad de los pasadores (4 #6, 1136 mm²) no alcanza la tracción del
    sismo (1365 y 1892 mm²). `cabezal_stm_tres_pilotes`: en ACI no converge (el centroide queda en 223.7 mm y los nudos
    en 236.7 mm tras 5 pasadas: FAIL con el motivo); en NSR, a = 224 mm, falla por bielas, nudos y anclajes. Los cuatro
    corren en unos 4 minutos.
- **Implementación:**
  - `mechanics/stm/layout.py`: `vertical_steel_zones`, `vertical_angle`, `preferred_axes` y `preference` en
    `LayoutOptions` (sin `tie_axes` ni `tie_angle`), `steel_forbidden` y el factor del acero.
  - `model/footing.py`: `Band` y `Mat.bands` (solo en los cuerpos que las admiten, `allows_bands`); `model/pile_cap.py`:
    `PileAnchorage`, `CapStmReinforcement` (`bars`, `min_count`, `max_layers`, `clear_spacing`, `end`, `overrides`), la
    malla provisional y el error si se declara la malla con `stm`.
  - `design/pile_cap/stm.py` (nuevo): `propose` → `CapReinforcement` (franjas, verticales, mallas, `TieBars` por barra).
  - `domain/pile_cap/stm.py`: `cap_stm` con las pasadas del nivel, `_vertical_zones`, `_proposal_checks`; sin `tie_band`.
    `CapStm.cap`, el cabezal con el armado propuesto, que usan las demás verificaciones, el resultado y el despiece.
  - `domain/footing/mesh.py`: `BarRow.extra_area` (Σ As·cos²θ) y `band_area`; `domain/footing/detailing.py`: las barras
    de las franjas (con su pendiente en planta); `domain/pile_cap/drawing.py`: la vista de franjas.
  - `reporting`: `stm.reinforcement` en el resultado (franjas con su centroide, verticales, mallas) y su tabla en la
    memoria.
- **Oráculo:** `tests/oracles/derive_pile_cap_stm_design.py` → `tests/oracles/mechanics/pile_cap_stm_design.json` (la
  pirámide de la mecánica con sus tirantes preferidos, el caso colgado con la barra vertical, el de 4 pilotes con R, a,
  la razón mínima y la malla mínima, los ángulos del triángulo y As·cos²θ).
- **Pruebas:** `tests/test_pile_cap_stm_design.py` (12; fallaban antes de implementar).
  - **Ajuste (informado al usuario):** la de 4 pilotes esperaba tirantes de borde; con `joint_fraction` dos tirantes
    diagonales salen más baratos. Ahora acepta borde o diagonal (criterio del usuario), con brazo a o a·√2.
  - **Pruebas de F7c adaptadas** (`tests/test_pile_cap_stm.py`, cambio de diseño aprobado): sin malla con `stm` (las
    barras empiezan en #7, para que la d de los niveles sea la del oráculo); se quitó la de `tie_band`; la de las
    direcciones del acero ahora exige tirantes horizontales o verticales (no x/y/z); el engine lee
    `stm.reinforcement.bands`; la del método por omisión parte de `method: sections`. Con la decisión 7, la del brazo y
    la de 23.4.4 comparan con el oráculo la primera pasada (nudos en la d de la malla provisional), y la del brazo y la
    del engine exigen además que el nivel final coincida con el centroide ponderado de las franjas (a 5 mm). El oráculo
    no cambió.
- **Ejemplos y huellas (cambio registrado):** `cabezal_stm.json` en los dos perfiles (y `pruebas/`) sin `bottom` ni `top`
  y con `pile.anchorage` (6 #6); nuevo `cabezal_stm_tres_pilotes.json` (el de `cabezal_tres_pilotes` con `stm` y nivel
  ordinario o DMI). Huellas (regeneradas en serie): cambian los dos `cabezal_stm` (resultado, memoria y dibujo), entran
  los dos `cabezal_stm_tres_pilotes`, y cambia el `proyecto.json` de los cuatro `diseno_cabezal_*` (solo
  `"anchorage": null` en `pile`, el campo nuevo). Los cabezales y zapatas verificados no cambian: la malla sin franjas
  se escribe sin la clave `bands`.

### D-202: STM, fase F8a-1: las combinaciones como escenarios y el refuerzo envolvente

- **Fecha:** 2026-12-12
- **Problema:** con el LP conjunto de F3 (D-187), un solo modelo resiste todas las combinaciones. Con combinaciones que se
  invierten (el sismo en los dos sentidos), ese modelo es denso y falla por cabida entre bielas que nunca trabajan a la
  vez (riesgo 12, D-200 y D-201). Medición de F8 (2026-12-12): ni subiendo h hasta 1800 mm el `cabezal_stm` cumple.
- **Decisión del usuario (consulta de F8, 2026-12-12):**
  - Cada combinación es un **escenario** y no ocurren dos a la vez. Cada escenario tiene su propio modelo.
  - El refuerzo que se construye es la **envolvente**: un tirante que aparece en varios escenarios en la misma posición
    se pone **una sola vez**, con el **mayor** Ats,req, nunca la suma.
  - Cada escenario se verifica con su modelo contra ese armado único.
  - F8 se parte en F8a-1 (esta), F8a-2, F8b y F8c (SPEC).
- **Ajustes del usuario al aprobar el plan:**
  1. **El método lo elige el analista.** `combinations = "joint" | "scenarios"` es obligatorio cuando la región
     (`options.combinations`) o el cabezal (`stm.combinations`) tiene más de un escenario, tras agrupar las combinaciones
     proporcionales. Si falta, error de validación con un mensaje que explica las dos opciones. Con un solo escenario no
     hace falta, porque los dos dan lo mismo.
  2. **Cita** de Xia, Langelaar y Hendriks (2022, *Engineering Structures* 266), enfoque ②: un modelo por combinación con
     los aceros superpuestos. **Riesgo de `scenarios`:** en sus ejemplos dio de +39 % a +70 % de acero frente a MOST y una
     combinación con capacidad 0.93 en el análisis no lineal (ductilidad limitada del concreto).
     - Con lo transcrito en NOTES: el +70 % es la Tabla 10 (nudo en T, 57.97 frente a 34.17 × 10⁵ mm³) y el 0.93, el η de
       C2 en la Tabla 3.
     - La Tabla 3 (viga de gran altura) da 15.32 frente a 11.31 × 10⁵ mm³, es decir +35 %. El +39 % es la cifra que dio
       el usuario; señalado al usuario.
  3. **La memoria dice el método.**
     - Con `scenarios`: diseño por límite inferior por escenario, con la cita de Xia 2022 y el riesgo. En el PDF se
       escribe «enfoque 2», porque la fuente no tiene el glifo ②.
     - Con `joint`: un solo modelo que resiste todas las combinaciones (D-187).
  4. **Medición** (abajo) antes del cierre, publicada aquí y en `docs/formatos/stm.md` como guía para el analista.
  5. **Huellas:** los ejemplos existentes declaran `joint` y conservan sus resultados; el ejemplo nuevo
     `cabezal_stm_escenarios` (los dos perfiles) usa `scenarios`.
- **Decisiones del plan:**
  1. **Agrupación** (`model/scenarios.py`): dos combinaciones son el mismo escenario si sus vectores son positivamente
     proporcionales (coseno ≥ 1 − 10⁻⁹). Así dan el mismo modelo escalado y se resuelven juntas en un LP, que es exacto.
     - En la región, el vector son los factores por carga base (las filas de Ψ).
     - En el cabezal, las fuerzas de cada columna (o pilote), más los factores del peso y de la sobrecarga viva, que
       también cargan el modelo (D-200).
  2. **Cada escenario corre el flujo completo** (LP, GO y modelo reportado) sobre una copia de la región o del cabezal
     con solo sus combinaciones. El tope de la GO se reparte entre los escenarios.
  3. **Mismo tirante** (`domain/strut_and_tie/scenarios.py`, neutro para 2D y 3D). Dos cadenas de tirantes (D-196) de
     escenarios distintos son el mismo tirante si cumplen todo esto:
     - tienen la misma etiqueta (en el cabezal, la cara);
     - son paralelas dentro de `chain_angle`;
     - sus tramos se solapan o se tocan (1 mm) a lo largo del eje;
     - en el solape, sus ejes están a no más de la mitad del menor ancho de franja: wt = 2·cover en 2D; en el cabezal,
       el ancho de D-201.

     La relación se cierra por transitividad. El tirante envolvente va por el eje del que manda (el de mayor Ats,req),
     cubre la unión de los tramos y lleva el mayor Ats,req. Un tramo solo conserva sus extremos exactos, así que `joint`
     da lo de siempre.
  4. **Barras de la envolvente:** las reglas de D-194 y D-197 (`choose_bars`, capas y anulaciones por posición) sobre los
     tirantes envolventes. El núcleo de la selección se comparte con `joint` (`_chosen` y `_assign`).
     - En el cabezal, `propose` recibe los layouts de todos los escenarios. Cada franja sabe qué barras cubre en cada uno
       (`covers`) y el nivel de los nudos sale de las franjas envolventes, en las pasadas de D-201.
  5. **Verificación por escenario.**
     - Región: los miembros llevan el escenario («VGA1/E1/barra 3») y el caso va por el id de la combinación.
     - Cabezal: la nota empieza por el escenario («E1: …») y el caso va por su nombre.
     - Desaparece la cabida entre escenarios.
  6. **Resultado.**
     - `method`; con escenarios, `scenarios` (cada uno con la forma de una región o del modelo del cabezal) y `envelope`
       (los tirantes envolventes).
     - En el cabezal, `scenarios` en cada franja y en cada vertical.
     - Figuras por escenario.
  7. **Despiece 2D desde la envolvente:** una barra por tirante envolvente («tirante T1 (escenarios E1, E2)»).
- **Oráculo** (`tests/oracles/derive_stm_scenarios.py` → `tests/oracles/mechanics/stm_scenarios.json`, sin el paquete):
  - la agrupación de 4 conjuntos de filas de Ψ;
  - la viga con dos escenarios en forma cerrada, T = P·x·(L − x)/(L·z): 222.2 y 333.3 kN; la envolvente es un tirante con
    333.3 kN;
  - el escenario que se invierte: AC1 = 433.9 kN y C1B = 323.9 kN, lo que da tres tirantes;
  - 7 casos sintéticos de la regla de coincidencia.
- **Diferencia con el plan:** el oráculo del cabezal de 4 pilotes con el momento que se invierte en forma cerrada no se
  hizo. El cabezal se prueba por propiedades (`tests/test_pile_cap_stm_scenarios.py`): un modelo por escenario, franjas
  con el mayor Ats,req de lo que cubren, verificaciones rotuladas y el nivel de los nudos.
- **Pruebas** (fallaban antes de implementar): `tests/test_stm_scenarios.py` (17) y `tests/test_pile_cap_stm_scenarios.py`
  (5).
  - Las pruebas que arman regiones o cabezales con varias combinaciones no proporcionales (`tests/stm_cases.py` y
    `_data` de `tests/test_pile_cap_stm.py`) declaran ahora `joint`. Cambió su entrada, no lo que verifican.
- **Medición** (ACI, ejemplos congelados; el acero, de la cartilla). El número de FAIL no se compara: con `scenarios`,
  cada escenario tiene sus verificaciones.

  | Ejemplo | Método | Tiempo | Acero (kg) | Modelos / miembros | Franjas o tirantes | Lo que falla |
  | --- | --- | --- | --- | --- | --- | --- |
  | `cabezal_stm` (3 casos) | joint | 45 s | 747.9 | 1 / 54 | 12 | bielas, **cabida**, 23.4.4, nudos, anclaje y área |
  | | scenarios | 12 s | 719.9 | 3 / 83 | 8 | ángulos, bielas, 23.4.4, nudos, anclaje y área (sin cabida) |
  | `cabezal_stm_tres_pilotes` (3) | joint | 32 s | 531.6 | 1 / 39 | 14 | ángulos, **cabida**, nivel de los nudos, nudos, anclaje y área |
  | | scenarios | 6 s | 525.4 | 3 / 79 | 11 | ángulos, bielas, nudos, anclaje y área (sin cabida; el nivel converge) |
  | `viga_combinaciones` (2) | joint | 1 s | 123.1 | 1 / 5 | 1 | nada (PASS) |
  | | scenarios | 1 s | 123.1 | 2 / 10 | 1 | nada (PASS) |
  | `cabezal_stm_escenarios` (5, ±EX) | joint | 55 s | 634.0 | 1 / 84 | 23 | bielas, cabida, 23.4.4, nudos, anclaje y área |
  | | scenarios | 24 s | 706.3 | 5 / 170 | 10 | ángulos, bielas, cabida, nivel, 23.4.4, flexión de la malla superior en x, nudos, anclaje y área |

  - `scenarios` quita la cabida entre combinaciones que se invierten. Con tres casos usa menos franjas, algo menos de
    acero (−4 % y −1 %) y es de 3 a 5 veces más rápido.
  - Con cinco escenarios dio +11 % de acero frente a `joint` y la cabida reapareció dentro de un escenario.
  - Ningún cabezal cumple todavía con ninguno de los dos métodos. Lo que falla de fondo es:
    - las bielas (βs de la fila (f) sin 23.4.4, o 0.6);
    - los nudos;
    - el anclaje y los tirantes verticales («Tirante: area» con la mitad de los pasadores). Estos dos son F8a-2;
    - los ángulos menores de 25°, que se miden en F8a-2.
- **Huellas (cambio registrado):**
  - cambian el resultado y la memoria de los 8 ejemplos STM existentes (4 regiones y 4 cabezales), sin cambio de
    cálculo: la clave `method`, el orden de las claves del modelo de la región y el párrafo del método en la memoria;
  - se agregan las de los dos `cabezal_stm_escenarios`;
  - los ejemplos y sus copias de `pruebas/` declaran `combinations: joint`.

### D-203: STM, fase F8a-2: pasadores, anclaje del pilote y extremos que propone la envolvente

- **Fecha:** 2026-12-12
- **Problema:** en la medición de D-202, los cabezales STM fallaban también por refuerzo que el STM pedía y no proponía:
  - «Tirante: area» de los tirantes verticales bajo la columna (la mitad de los pasadores declarados no alcanzaba);
  - «Tirante: anclaje» de las franjas, con todas las barras con el extremo declarado.
- **Decisiones del usuario (plan de F8a-2, 2026-12-12):**
  1. **Tirante vertical:**
     - bajo la columna, el STM propone más pasadores o pasadores más gruesos y vuelve a verificar pasadores y
       aplastamiento;
     - deben ser compatibles con las barras de la columna: si exigen más de lo que tiene, aviso, porque es diseño de la
       columna;
     - sobre un pilote a tensión, propone el anclaje del pilote;
     - las horquillas fuera de esas zonas siguen prohibidas (D-201).
  2. **Anclaje por franja** (o cadena en 2D): recto → gancho de 90° → gancho de 180° → diámetro menor con más barras
     (capas, D-197, si hace falta). Si nada alcanza, FAIL con las salidas (más largo, más altura).
  3. **Barras con cabeza** (ACI 25.4.4): fuera por ahora.
  4. **Ángulos menores de 25°:** medir primero su origen (GO, tirantes z, geometría) y consultar antes de proponer una
     solución.
  5. **Consultas del plan:**
     - **A:** `columns[].bars` opcional. Con las barras declaradas se verifica la compatibilidad de los pasadores, en área
       y diámetro; sin ellas, aviso general.
     - **B:** `end` es automático cuando no se declara y fijo cuando se declara.
     - **C:** el mismo anclaje automático en las regiones 2D, para tener una sola regla; los cambios en los ejemplos 2D y
       sus huellas, registrados aquí.
- **Implementación:**
  - `design/strut_and_tie/anchorage.py` (nuevo): la regla `anchor` (opciones en orden, extremos en orden, se saltan las
    que no caben), compartida por 2D y el cabezal.
  - **El largo disponible es el que mide la verificación.** Se corren las verificaciones con el refuerzo provisional y se
    lee la capacidad de cada «Tirante: anclaje», que no depende del extremo. Por grupo manda el menor de los extremos de
    todos los escenarios que cubre (D-202).
    - En 2D: `_available` y `_anchored` en `ties.py`.
    - En el cabezal: `_reach` en `domain/pile_cap/stm.py` y `propose(..., available=...)`.
  - **El largo requerido** es `tie_development` (`checks.py`), el mismo de la verificación, que ahora da en su nota las
    salidas cuando falla.
  - **Pasadores:**
    - `propose_dowels` usa `dowel_choices` (`design/footing/typology.py`), con el área mínima nueva igual a 2 × el mayor
      Ats,req de los tirantes verticales bajo la columna;
    - los declarados se conservan si alcanzan;
    - el cabezal propuesto (`CapStm.cap`) los lleva, así que corren las verificaciones de siempre: área mínima, anclaje a
      compresión, compresión sobre el aplastamiento y aplastamiento.
  - **Anclaje del pilote:** `propose_pile_anchorage`, con n = máx(`min_count`, ⌈Ats,req/Ab⌉) y la designación de menor
    área.
  - **Modelo:**
    - `ColumnBars` y `Column.bars` en `model/footing.py`. Sin barras declaradas, el campo no se escribe (como `bands`, D-201), así
      que el resultado y el proyecto diseñado de las zapatas y los cabezales por secciones no cambian. La primera corrida
      de la suite lo mostró: 34 huellas cambiaban solo por `"bars": null`;
    - `StmReinforcement.end` y `CapStmReinforcement.end` pasan a `None` por omisión (automático);
    - la malla de fondo del cabezal conserva `hook90` cuando no se declara `end`.
  - **Resultado y memoria:**
    - el `end` de cada tirante, de cada tirante envolvente y de cada franja, con la columna «Extremo»;
    - el Ats,req de cada tirante vertical;
    - `reinforcement.dowels` y `reinforcement.pile_anchorage`, con su párrafo en la memoria;
    - los avisos de compatibilidad.
- **Oráculo** (`tests/oracles/derive_stm_anchorage.py` → `tests/oracles/mechanics/stm_anchorage.json`, sin el paquete):
  - 9 casos de la regla de anclaje con largos sintéticos: recto, 90°, 180°, diámetro menor, dos diámetros menos, no
    alcanza, extremo declarado y una opción que no cabe;
  - 5 casos de pasadores sobre una columna de 500 × 500: el mínimo manda, el tirante manda (con una designación y con la
    de menor área), y los declarados alcanzan o no;
  - 3 casos del anclaje del pilote.
- **Pruebas** (`tests/test_stm_anchorage.py`, 23; fallaban antes de implementar):
  - el oráculo;
  - los pasadores del cabezal cubren 2 × el tirante vertical y sus verticales ya no fallan por área;
  - el aviso general sin `columns[].bars` y «es diseño de la columna» con barras menores;
  - el extremo de cada franja;
  - en 2D, el automático y el declarado fijo.
- **Medición** (ACI, ejemplos congelados, con su método declarado):

  | Ejemplo | «Tirante: area» FAIL | «Tirante: anclaje» FAIL | Pasadores (declarados → propuestos) | Extremos de las franjas | Acero (kg), antes → después |
  | --- | --- | --- | --- | --- | --- |
  | `cabezal_stm` (joint) | sí → 0 | 4 | 8 #6 → 10 #7 | 9 rectos, 3 de 90° | 747.9 → 661.1 (−12 %) |
  | `cabezal_stm_tres_pilotes` (joint) | sí → 0 | 3 | 8 #6 → 6 #10 | 14 rectos | 531.6 → 534.2 (+0.5 %) |
  | `cabezal_stm_escenarios` (scenarios) | sí → 0 | 1 | 8 #6 → 24 #5 | 6 rectos, 4 de 90° | 706.3 → 610.7 (−14 %) |

  - **Anclajes que siguen fallando:** el disponible es de 110 a 230 mm, en tirantes que terminan en nudos interiores del
    modelo. Ningún extremo ni diámetro permitido alcanza, así que dan FAIL con las salidas.
  - **Ningún anclaje del pilote** hizo falta en estos ejemplos.
  - **Siguen fallando** bielas, nudos y cabida (dimensiones, F8b) y los ángulos (abajo).
- **Ángulos menores de 25°:** medición sin cambio de cálculo y decisiones del usuario. La clasificación del origen cuenta
  la malla, las placas y los nudos fijos del modelo: los pilotes, la columna, sus ±c/4 y las verticales de D-201.

  | Ejemplo | Nudo | Ángulo | Origen |
  | --- | --- | --- | --- |
  | `cabezal_stm` | ninguno | | |
  | `cabezal_stm_tres_pilotes` | 6 y 5, placa de la columna | 0.0° (y 12.0°) y 17.0° | la biela y el tirante **salen del nudo hacia el mismo lado**; en el 6, por la misma recta (barras superpuestas) |
  | | 9, fijo bajo un punto ±c/4 de la columna (D-201) | 18.6° | un tirante vertical con una biela empinada (geometría) |
  | `cabezal_stm_escenarios` | los cuatro pilotes en E1 y los del lado comprimido en E2 a E5 (12) | 20.7° y 23.4° | geometría: arctan(brazo/distancia en planta) = arctan(322/849) = 20.8°, con el brazo 2d − h = 900 − 2·289 = 322 mm (los nudos inferiores subidos a 289 mm por dos capas de #10) |

  - **Ninguno viene de la GO.** La primera medición contó como «movido por la GO» el nudo 9, que es un nudo fijo bajo la
    columna; se corrigió la clasificación.
  - **1. Nudos de los pilotes, por geometría:** quedan en FAIL; se resuelven con la altura en F8b (decisión del usuario).
  - **2. La medida del ángulo se mantiene: el agudo entre los ejes** (decisión del usuario).
    - ACI 23.2.7: «The angle between the axes of any strut and any tie entering a single node shall be at least 25
      degrees». Habla del ángulo entre ejes, es decir, entre rectas.
    - R23.2.7: el ángulo debe ser grande «to mitigate cracking and to avoid incompatibilities due to shortening of the
      strut and lengthening of the tie occurring in approximately the same direction». También aplica a una biela y un
      tirante colineales en sentidos opuestos: se acortan y se alargan en la misma recta.
    - NSR-10 C-A.2.5 dice lo mismo.
    - Con la medida entre direcciones que salen del nudo (0° a 180°), los casos de la placa de la columna seguirían en
      FAIL, porque salen hacia el mismo lado. La propuesta de contar 180° como cumplimiento se descartó.
  - **3. Rechazo de paso de la GO por el ángulo** (decisión del usuario: **descartado**, salvo que aparezca un caso real
    causado por la GO).
    - Se implementó y se probó como el control de dominio de F4b: con un nudo que el paso dejaba bajo 25°, el radio a la
      mitad, luego el nudo fijo y luego el paso rechazado.
    - No corrigió ningún caso medido. Cambió el camino de la GO en `cabezal_stm`, en los dos perfiles:

      | `cabezal_stm` | Sin el rechazo | Con el rechazo |
      | --- | --- | --- |
      | Cabida, FAIL | 13 | 3 |
      | Bielas / nudos, FAIL | 15 / 7 | 14 / 5 |
      | Ángulos, FAIL | 0 | 3, en las placas de los pilotes, en el límite (24.8° a 25.0°) |
      | Anclajes, FAIL | 4 | 5 |
      | Nivel de los nudos | converge | no converge |
      | Acero | 661.1 kg | 758.9 kg (+15 %) |

    - Se quitó: `mechanics/stm/geometry.py` y `domain/strut_and_tie/region.py` quedan como en D-202.
- **Huellas (cambio registrado):**
  - **Los 6 cabezales STM** (los dos perfiles) cambian `resultado.json`, la memoria y el dibujo: los extremos de las
    franjas, los pasadores propuestos y la malla de fondo.
  - **Las 4 regiones 2D** cambian solo en `resultado.json` (el `end` de cada tirante) y en la memoria (la columna
    «Extremo» y el texto de la regla). El despiece y el dibujo no cambian, porque los cuatro ejemplos declaran
    `end: hook90`, que queda fijo.

### D-204: STM, fase F8a-3: nudos de cruce reutilizados y placas que toman los nudos de su área; los cruces por ancho en 3D, fuera

- **Fecha:** 2026-12-19
- **Problema:** antes de F8b, ningún cabezal STM llegaba a PASS a ninguna altura (h = 900 a 1800). El diagnóstico (ACI,
  ejemplos congelados) encontró seis causas en el modelo 3D:
  1. bielas que se cruzan sin nudo: muchas a 1–5 mm, otras a 26–129 mm, con 26° a 85° entre ellas. La regla 3D de D-198
     (distancia ≤ 10⁻⁹·el largo) casi nunca las detecta;
  2. nudos duplicados: en `cabezal_stm_escenarios` con h = 1500, E1 tenía el nudo 9 encima del 4, en el centro de la
     columna. El posproceso de cruces (D-191) lo creó donde se cortan las diagonales entre los cuatro puntos ±c/4 de la
     columna; solo reutilizaba los nudos creados en la misma pasada. Las 4 bielas horizontales hacia el 9 se verificaban
     como bielas y fallaban con 1.33, cuando son internas a la zona de la columna (D-192);
  3. nudos interiores cuyas zonas (el cubo equivalente) se superponen;
  4. una biela y un tirante superpuestos en la misma recta en la placa de la columna;
  5. tirantes que terminan en nudos interiores cerca de las caras, con 67–202 mm disponibles para anclar;
  6. un tirante vertical bajo la columna que termina a media altura (21.7° a 21.8°).
- **Decisiones del usuario (plan de F8a-3 y sus ajustes, 2026-12-16 a 2026-12-19):**
  1. Un cruce que cae sobre un nudo existente usa ese nudo.
  2. En el cabezal, cada placa toma todo nudo del modelo dentro de su área y en su nivel: las bielas entre ellos son
     internas a la zona (D-192).
  3. Cruces por ancho en 3D (ACI 23.2.6 / NSR C-A.2.4: las bielas no se cruzan ni se superponen fuera de un nudo): solo
     entre bielas (un tirante puede cruzar una biela, 23.2.5) y, con escenarios, dentro de cada uno. Se cruzan si sus ejes
     pasan a ≤ (w1 + w2)/2, con w = √(área de concreto del LP), lejos de sus extremos. **Criterio para quedarse con una
     vía:** termina sin cruces entre bielas y el volumen sube ≤ 5 %. Si ninguna lo cumple, quedan fuera de F8a-3: la
     verificación los muestra como FAIL de cabida y F8b descarta esos cabezales. **Ninguna lo cumplió: quedan fuera.**
  4. Fusión de los nudos cuyas zonas se superponen: **quitada** (abajo).
  5. Las causas 4 a 6 no se tratan aquí: se vuelven a medir con F8b.
- **Implementación:**
  - `simplify.crossovers` busca el nudo de cada cruce entre todos los nudos, no solo entre los creados en la pasada, y
    devuelve cuántos nudos de cruce usó (creados o existentes). Vale en 2D y en 3D.
  - `domain/pile_cap/stm._layout`: cada placa (pilote o columna) toma sus nudos de origen y los nudos con barras que
    `solid.area_nodes` encuentra en su área y en su nivel, a 0.5 mm (la tolerancia de cabida de `solid_checks`).
    `AreaPlate.center` (nuevo, opcional) lleva el centro de la placa, para que los nudos añadidos no corran el centro con
    que `_locate` calcula A2 y βc.
- **Vías descartadas para los cruces por ancho** (medidas, sin entrar al código):
  - **Nudo en el punto medio de los ejes y un LP** (el plan aprobado): el LP fue infactible en todos los escenarios. En 3D
    dos bielas casi nunca se cortan; el nudo las quiebra, y el modelo mínimo de la GO no tiene otra barra que tome la
    desviación en sus extremos. En 2D no pasa: el corte es exacto.
  - **Con reconexión local** (barras del nudo nuevo y de los extremos de las dos bielas a los nudos activos, sin las dos
    bielas): factible en todos los casos, con el volumen entre −1 % y +1.3 % por cruce. Repetida, ciclaba (la fusión
    devolvía el nudo y la reconexión volvía a poner la biela recta) o divergía (en un escenario, 115 nudos y 591 FAIL).
  - **El lazo externo de HG15** (cruces con reconexión, luego el lazo interno de la GO), con y sin poda de las barras de
    área nula: no converge. En `cabezal_stm` los cruces pasaron de 9 a 27, 93 y 121 en cuatro vueltas, y el modelo de 17
    a 139 nudos. El LP de volumen mínimo en 3D es una red de bielas finas que pasan cerca: cada nudo pide reconectar y el
    LP responde con más bielas finas que se cruzan. La poda al umbral de los miembros sale infactible: las barras bajo él
    cierran el equilibrio de la geometría de la GO (como en D-194).
  - **Prohibir la biela más débil de cada par** (sin crear nudos; termina porque las barras son finitas) y repetir el LP
    con la reconexión de sus extremos. Medido junto con `joint_fraction` 0.06, 0.10 y 0.15, en los tres cabezales con
    h = 900, 1100, 1300, 1500 y 1800 (90 corridas): cumple el criterio en 8 de 45 combinaciones (`cabezal_stm` con h = 900
    y 0.06 o 0.10 y con h = 1100 y 0.10; `cabezal_stm_escenarios` con h = 1100 y 0.06 o 0.10, y con h = 1800 en los
    tres). En las demás quedan cruces, el volumen sube 10 % a 98 %, o el modelo degenera (cuatro casos suben más de
    1000 %, con más FAIL). En `cabezal_stm_tres_pilotes`, en ninguna.
  - **Subir `joint_fraction`** no reduce los cruces de forma consistente (p. ej., `cabezal_stm_escenarios` con h = 1800:
    25, 23 y 54 con 0.06, 0.10 y 0.15).
  - **Fusión por zonas** (cubo de lado √(compresión/σc), hipótesis del módulo): en cascada. Al fundir crece la fuerza del
    nudo y con ella su cubo, que alcanza a más nudos: en un escenario, 19 fusiones bajaron el modelo de 31 a 10 nudos y
    el volumen subió de 30 % a 153 %. Fundir en lote dejó además el LP infactible: una fusión bajo la columna quitaba la
    vertical que solo allí puede llevar acero (D-201).
- **Oráculo** (`tests/oracles/derive_stm_cleanup.py` → `tests/oracles/mechanics/stm_cleanup.json`, sin el paquete): el
  cruce de dos barras sobre un nudo existente, en 2D y en 3D (los mismos cinco nudos y las cuatro mitades hacia él).
- **Pruebas** (`tests/test_stm_cleanup.py`; fallaban antes de implementar: en HEAD el cruce creaba un sexto nudo, y en el
  ejemplo congelado había nudos dentro del área de la columna fuera de su placa):
  - el oráculo;
  - `cabezal_stm_escenarios` congelado y con h = 1500 (lenta): sin nudos duplicados y con todo nudo dentro del área de
    una placa en esa placa.
- **Medición** (ACI, `joint_fraction` 0.06, verificaciones en FAIL antes → después de F8a-3; entre paréntesis, las
  «Biela: cabida» que fallan por superposición con otra biela, después):

  | Cabezal | h = 900 | 1100 | 1300 | 1500 | 1800 |
  | --- | --- | --- | --- | --- | --- |
  | `cabezal_stm` | 42 → 33 (6) | 16 → 16 (9) | 25 → 25 (15) | 17 → 17 (9) | 13 → 13 (4) |
  | `cabezal_stm_tres_pilotes` | 34 → 33 (9) | 11 → 11 (2) | 24 → 20 (6) | 52 → 51 (32) | 50 → 45 (24) |
  | `cabezal_stm_escenarios` | 129 → 75 (0) | 33 → 28 (0) | 35 → 31 (14) | 18 → 14 (12) | 24 → 20 (18) |

  - En las 15 corridas, ningún nudo duplicado ni nudo dentro del área de una placa fuera de ella.
  - Cada evaluación tarda de 19 a 364 s (7 en paralelo).
  - Con la variante sin el posproceso de cruces exactos de D-191 en 3D (la «base» de la medición de las vías), los FAIL
    eran otros (p. ej. 24 en `cabezal_stm` con h = 900): el posproceso, ahora con la reutilización, parte las diagonales
    de la columna en su nudo central y el LP cambia el modelo.
- **Para F8b (decisión del usuario):** la búsqueda reporta cuántos candidatos se descartan solo por FAIL de cabida por
  cruces. Si son la mayoría, se avisa antes de seguir: sería la señal para retomar los cruces 3D con otra estrategia.
- **Huellas (cambio registrado):** cambian 3 de 100.
  - `cabezal_stm` (ACI): `resultado.json`, la memoria (con la cartilla) y el dibujo.
  - `cabezal_stm_escenarios` (ACI y NSR-10): `resultado.json` y la memoria.
  - Las demás no cambian: las regiones 2D (la reutilización no se activa en ellas), `cabezal_stm_tres_pilotes` en los dos
    perfiles y `cabezal_stm` en NSR-10.

### D-205: Oráculo de cabezales: la tracción de servicio del pilote

- **Fecha:** 2026-12-19
- **Problema** (auditoría del 2026-12-02, problema 3): «Presion admisible del pilote: traccion» no estaba en el oráculo
  de cabezales. Solo la fijaba una prueba de caracterización (`test_pile_cap_units.py`): en el caso E (cabezal de tres
  pilotes), combinación 0.6D + 0.7EX, el pilote P2 queda con R − ΔR < 0.
- **Cambio (sin cambio de cálculo):**
  - `tests/oracles/derive_pile_cap.py` deriva la revisión con la estática del cabezal rígido que ya usa para la
    compresión: si el menor R − ΔR de los pilotes es menor que −1 N (ΔR solo en los cabezales que reparten la mala
    ubicación), la demanda es su valor absoluto y la capacidad, fs·Qt (el factor del sismo, sin el de la mala ubicación).
  - En los dos perfiles se añade el caso esperado: E, 0.6D + 0.7EX, demanda 89 785.74 N (34 724.48 + 55 061.26) frente a
    1.33 × 250 kN = 332.5 kN. Como su nombre ya está en el oráculo, `test_pile_cap.py` compara ahora toda revisión de
    tracción del programa con él.
  - Se quita la prueba de caracterización, que queda cubierta.
  - El script no generaba el `"quantity": 1` del cabezal E que el JSON tenía desde D-159; se añade al script, así que el
    único cambio de los JSON es el caso de tracción.
- **Valores de referencia (cambio registrado):** `tests/oracles/aci_318_25/derived_pile_cap.json` y
  `tests/oracles/nsr_10/derived_pile_cap.json`, con un caso nuevo cada uno; los demás valores no cambian.

### D-206: el contacto estático cita el numeral del perfil (ACI 13.2.6.1; NSR-10, D-052)

- **Fecha:** 2026-12-19
- **Problema** (pendiente de D-179): el contacto de los casos estáticos de las zapatas y del muro citaba en los dos
  perfiles `CONTACT_CLAUSE` de `domain/footing/service.py`, «D-052 (minimo declarado por el usuario)», sin numeral y
  fuera del perfil, aunque D-179 había decidido que en el ACI 13.2.6.1 («bearing effects») cubre el contacto.
- **Decisión del usuario (la recomendación):**
  - El numeral del contacto pasa al perfil, `codes/<perfil>/footing.py`, con la clave `contact`.
  - ACI: «13.2.6.1 (bearing effects); minimo declarado por el usuario (D-052, D-179)», lo que D-179 ya decidió.
  - NSR-10 (opción A): «D-052 (minimo declarado por el usuario)», sin numeral. La alternativa de remitir al Título H (y,
    en el muro, a la tabla H.6.9-1 en el caso estático) se descartó por ahora: exigía confirmar en el PDF que esa tabla
    tiene una fila estática y que aplica a las zapatas.
- **Implementación:** `domain/footing/service.py` y `domain/retaining_wall/stability.py` leen el numeral del perfil; se
  quita `CONTACT_CLAUSE`. Los casos con sismo y de construcción del muro no cambian (D-177, D-179).
- **Pruebas** (fallaban antes de implementar): el contacto de cada zapata del oráculo de servicio cita el numeral del
  perfil, también sin equilibrio con el suelo; en el muro, el caso estático cita el contacto de las zapatas.
- **Huellas (cambio registrado):** cambian solo los textos del numeral del contacto, en el resultado y la memoria, de
  los 30 ejemplos ACI de zapatas y muros; ningún número ni estado. Los NSR-10 y los cabezales no cambian.

### D-207: los ganchos del muro se revisan con la pata de la cartilla, y también los de la base

- **Origen (2026-12-19):** las aserciones de geometría del dibujo del muro (auditoría del 2026-12-02, problema 4)
  mostraron barras fuera del concreto en dos ejemplos congelados:
  - En `muro_sobrecarga` y `muro_lindero`, el gancho de 180° de la corona sale por la cara opuesta de la pantalla. La
    revisión medía la U por su ancho exterior (D + 2db = 8db: en `muro_sobrecarga`, 177.6 mm frente a 203.2
    disponibles, PASS), pero el dibujo traza la C de la cartilla (250 mm, el desarrollo de DL-NET, D-147). D-175 ya
    pedía «su pata, la de la cartilla»: con 180°, el código se apartaba de la decisión.
  - En `muro_lindero`, las barras superiores de la base llevan gancho de 90° en los extremos; su pata (B = 300 mm) se
    dibuja hacia abajo y sale 4.8 mm por la cara inferior. Ninguna verificación revisaba los ganchos de la base.
- **Decisión del usuario:**
  1. Regla: lo dibujado es lo de DL-NET. El dibujo no cambia; se corrige la revisión.
  2. La revisión del gancho usa la pata de la cartilla (la L del de 90° o la U del de 180°), no 8db. Si la pata es
     mayor que el espesor menos los dos recubrimientos, FAIL: no es construible.
  3. Con 180°, se mantiene además la U ≥ 8db como chequeo de doblez. Se implementa como U ≥ D + 2db con el diámetro de
     doblado del perfil (`bend_width`), que es 8db hasta el N.° 8 (D = 6db) y crece con las barras mayores.
  4. Los ganchos de los extremos de las transversales de la base (`base.top.end`, `base.bottom.end`), hacia adentro de
     la base, se revisan igual, con el espesor de la base menos los dos recubrimientos: «Gancho de la base, barras
     superiores» y «Gancho de la base, barras inferiores». Los ganchos de los extremos de las barras a lo largo del muro
     (horizontales de la pantalla y longitudinales de la base) no entran: van en el plano del alzado.
- **Implementación:**
  - Una sola revisión, `hook_fit_check` en `domain/retaining_wall/slab.py`, para la corona (`stem.py`) y la base
    (`base.py`).
  - `detailing/schedule.py`: `hook_leg`, que devolvía 8db para el de 180°, se reemplaza por `bend_width`, y se elimina
    `_hook_parts`, que quedó sin uso.
  - El diseño (`design/retaining_wall/search.py`) arregla los ganchos de la base con la barra de su pieza; la corona
    sigue probando primero el de 90° y luego el de 180°.
  - Glosario: «Gancho de la base».
- **Consecuencia:** con el redondeo de DL-NET a 50 mm, la U mide 200 mm del N.° 3 al N.° 5, 250 mm en el N.° 6 y el
  N.° 7 y 300 mm en el N.° 8. Una pantalla de 300 mm con recubrimientos de 50.8 mm (espacio de 198.4 mm) ya no admite
  el gancho de 180° de un N.° 4. La rejilla chica de `test_no_cheaper_geometry_passes_in_a_small_grid` pasa a
  pantallas de 300 a 350 mm, porque la de 250 a 300 quedó sin solución; lo que la prueba revisa no cambia.
- **Pruebas** (fallaban antes de implementar), con valores calculados a mano (Tabla 25.3.1 y la convención de DL-NET,
  como el control de D-175) en `tests/test_retaining_wall_detailing.py`, en los dos perfiles:
  - En `muro_sobrecarga`, la U del N.° 7 (250 mm) no cabe en 203.2 mm (FAIL, con el ancho del doblez de 8db) y la del
    N.° 4 (200 mm) sí.
  - En `muro_lindero`, la L del N.° 6 (300 mm) no cabe en 228.6 mm.
  - En `tests/test_retaining_wall_drawing.py`, una barra sale del concreto en el dibujo solo si la revisión de su gancho
    da FAIL, y al revés.
- **Huellas (cambio registrado):** cambian las 18 de los muros, en los dos perfiles. En todas cambia la demanda del
  gancho de la corona (la U en lugar de 8db) y su detalle (el ancho del doblez). Pasan a FAIL las coronas de
  `muro_sobrecarga` (cara del relleno) y de `muro_lindero` (las dos caras), y la base de `muro_lindero`. Con eso,
  `muro_sobrecarga` del ACI (el ejemplo 4 del manual, con la corona a 180° que añadió D-175) pasa de PASS a FAIL; el de
  la NSR-10 y los dos `muro_lindero` ya eran FAIL por otras verificaciones. Los LEEME lo anotan.
- **Diseños que cambian** (f'c = 21 MPa en los cuatro): la pantalla de 300 mm ya no admite la U de la corona.
  - `diseno_muro_voladizo` (los dos perfiles): pantalla 300 → 350, talón 1800 → 1600, verticales del relleno
    N.° 6 c/150 → N.° 5 c/125. Costo +4.0 % en el ACI y +1.0 % en la NSR-10.
  - `diseno_muro_sismo`: pantalla 300 → 400, talón 2200 → 2000, verticales del relleno N.° 6 c/100 → N.° 6 c/150.
    Costo +3.0 % en el ACI y +1.7 % en la NSR-10.

### D-208: aserciones de geometría de dibujos, figuras y memoria; división de los módulos grandes

- **Origen:** la auditoría de solo lectura del 2026-12-02, problemas 4 y 5. El plan lo aprobó el usuario el 2026-12-19.
- **Aserciones** (problema 4), contra la entrada y el resultado, no contra la salida:
  - `tests/test_retaining_wall_drawing.py`, las vistas del muro: cotas, corte, relleno sombreado, barras a su
    recubrimiento y alzado. Encontró los ganchos que no cabían (D-207).
  - `tests/test_report_figures.py`, las figuras SVG: flechas, cotas, lista y rótulos de las presiones de cada caso del
    muro; extremos de los diagramas del muro y de la combinada; la presión de cada esquina en planta.
  - `tests/test_report_tables.py`, la memoria: el índice DCR con la ubicación que gobierna, los materiales declarados,
    las reacciones de los pilotes, la tabla de servicio del muro y las tablas del modelo de bielas y tirantes.
- **Decisión del usuario (2026-12-19):** en la figura de un caso del muro, una resultante nula (el empuje y su
  incremento sísmico en un caso de construcción sin relleno, D-177) no se dibuja: sin flecha, sin cota y sin línea en la
  lista. Antes salía como «Pa = 1.0 kN/m, horizontal, hacia arriba». Solo cambia el SVG, que no entra en la huella.
- **División** (problema 5), sin cambiar ningún cuerpo de función ni ningún resultado:
  - `reporting/document.py` pasa a ser el paquete `reporting/document/`: un módulo por elemento (`beam`, `footing`,
    `combined`, `pile_cap`, `retaining_wall`, `stm`) y `common.py` con lo que usan dos o más; `__init__.py` da `Figures`
    y `report_documents`.
  - `design/footing/combined.py` pasa a ser el paquete `design/footing/combined/`, en capas: `geometry.py` (contexto,
    soluciones y geometría) < `reinforcement.py` (opciones, grupos, clasificación, refuerzo y precio) < `search.py`
    (espesores, planta, largo, f'c y proyecto diseñado). `__init__.py` reexporta los nombres públicos que usan `cli`,
    `engine`, `mixed` y las pruebas.
  - Las pruebas que usaban funciones privadas o parchaban `priced` y `_design_shape` apuntan ahora al submódulo donde se
    buscan; `priced` se parcha en `reinforcement` y en `search`, que la llaman los dos.
  - `engine.py`: `_detailing` se reparte en `_cap_details`, `_footing_details`, `_wall_details` y `_built`; `_run`, en
    una función de verificaciones por elemento; `run_plan` separa la lectura y la plantilla de zapatas. Las tres quedan
    con complejidad 9 o menor (antes 15, 13 y 13).
- **Control:** las huellas de todos los ejemplos, iguales sin regenerar; cada definición movida es idéntica a la
  original, comprobado con `ast`.

### D-209: STM, fase F8b: búsqueda de costo del cabezal con el STM; diagnóstico y ejemplo con sismo moderado

- **Fecha:** 2026-12-20
- **Decisiones del usuario (plan de F8b, 2026-12-20):**
  1. **Entrada:** `pile_cap_design.method` (`sections` por omisión, D-141, o `stm`) y `pile_cap_design.stm`, con las
     opciones del STM del cabezal (`CapStmOptions`, D-200 a D-203) y `search_time_limit` (3600 s por omisión). Cada
     candidata es un cabezal con `method = stm`: el STM propone su armado (D-201, D-203). Con `stm` el proyecto exige
     `detailing` (el acero se cuesta con la cartilla del armado propuesto, no con un estimado) y `stm.combinations` (los
     casos de un cabezal de diseño casi siempre forman varios escenarios, D-202).
  2. **Orden y poda:** los arreglos, espesores y f'c de D-141, tomados por cabezal y f'c de menor a mayor cota inferior
     del costo (pilotes, concreto y retracción mínima); la búsqueda para en la primera cuya cota no baja del mejor
     costo, así que no pierde el óptimo. Un FAIL del STM no cierra el arreglo (los FAIL no bajan de forma monótona con
     h, D-204).
  3. **Filtro previo:** lo geotécnico y lo declarado se revisan con el cabezal provisional, sin el STM.
  4. **Costo:** concreto + la cartilla del armado que propone el STM + pilotes.
  5. **Tope de tiempo y paralelo:** las candidatas se evalúan en paralelo (`--workers`) y se toman en el orden de su
     cota: el resultado no depende del número de procesos mientras no se alcance el tope. Al alcanzarlo queda la mejor
     solución hallada, con un aviso y las candidatas sin evaluar cuya cota está bajo su costo; sin ninguna, no hay
     solución.
  6. **Reporte de descartes (D-204):** geotécnico, declarado, geometría, solo la cabida por cruces entre bielas (todas sus
     fallas son «Biela: cabida» por superposición con otra biela) u otras fallas del STM, con la verificación que manda
     (la de estado más severo y, entre ellas, la de mayor demanda/capacidad). Van en `resumen.json` y, como avisos, en
     la salida de la CLI: el tope alcanzado y, si la mitad o más de las que corrieron el STM se descartó solo por cruces,
     la señal de D-204.
- **Criterios propios (sin norma que decidir, señalados al usuario):** sin declarar `stm.reinforcement.bars`, las
  franjas y los pasadores que propone el STM usan `bars`; con `stm` no se usan `spacing_step` ni `ends.bottom` y
  `ends.top`.
- **Pasadores de partida (hallado en el diagnóstico):** el STM propone pasadores solo para un tirante vertical bajo la
  columna (D-203); sin él (compresión pura) la candidata quedaba sin pasadores y «Pasadores: area minima» en INCOMPLETE.
  Cada candidata parte con los pasadores mínimos del diseño por secciones (`dowel_choices`: 0.005·Ag y el aplastamiento,
  con `dowel_bars` y `ends.dowels`, D-065), que el STM aumenta si un tirante vertical lo pide.
- **Medición (punto de control del plan):** los tres cabezales STM congelados (`cabezal_stm`,
  `cabezal_stm_tres_pilotes` y `cabezal_stm_escenarios`) convertidos en diseño, con sus cargas, L = 1200 mm, E = 400 mm,
  f'c = 28 MPa, h de 900 a 1800 cada 300, hasta 5 pilotes, las barras #5 a #10 del STM, 7 procesos y 2400 s de tope:

  | Diseño | Corrieron el STM | Geotécnico (sin STM) | Solo cruces | Otras fallas del STM | Tiempo |
  | --- | --- | --- | --- | --- | --- |
  | ACI, cargas de `cabezal_stm` | 15 | 8 | 0 | 15 | 3040 s |
  | ACI, `cabezal_stm_escenarios` | 25 | 8 | 0 | 25 | 2644 s |
  | NSR-10, cargas de `cabezal_stm` | 11 | 12 | 0 | 11 | 2807 s |
  | NSR-10, `cabezal_stm_escenarios` | 21 | 12 | 0 | 21 | 2650 s |

  - **Ninguna de las 72 candidatas cumple.** Ninguna se descarta solo por cruces: la señal de D-204 no aparece.
  - Verificación que manda: «Nudo» 35, «Angulo biela-tirante» 14, «Flexion malla superior (barras x)» 14 (casi todas
    con escenarios: el STM no propone malla superior para el momento negativo del sismo), «Tirante: anclaje» 3,
    «Biela: cabida» 3 (no solo por cruces), «Biela» 2, «Tirante: franja» 1.
  - Las cargas de `cabezal_stm_tres_pilotes` no se evaluaron: compartían el tope con las de `cabezal_stm`, que lo
    gastaron. **Corrección (decisión del usuario, la recomendación):** el tope se reparte; cada cabezal y f'c recibe el
    tiempo que queda entre los pares que faltan.
  - El tope se excedió hasta 640 s: las evaluaciones en curso (hasta una por proceso) no se interrumpen.
- **Diagnóstico** (`cabezal_stm` con h = 1200, ACI; FAIL por variante):

  | Variante | Nudos del modelo | FAIL |
  | --- | --- | --- |
  | Solo gravedad (`1.2D+1.6L`) | 9 | 0 |
  | Solo `1.2D+L+EX` | 14 | 1 |
  | `1.2D+L+EX` con el 25 % del momento | 9 | 0 |
  | Gravedad y sismo en un solo modelo (`joint`) | 23 | 22 |
  | Todos los casos, un modelo por escenario | 9, 15 y 20 | 9 |
  | Ídem con el 25 % del sismo, h = 1200 y 1500 | 9, 9 y 9 | 0 |
  | Ídem con el 50 % del sismo, h = 1200 / 1500 | 9, 9 y 20 / 9, 9 y 13 | 6 / 0 |

  - Las «Nudo» que mandan en la medición no son de resistencia: son zonas nodales que se superponen (la causa 3 de
    D-204), en modelos de 15 a 23 nudos.
  - Dos causas del modelo difuso: (1) un solo modelo (`joint`) para casos no proporcionales: el LP suma barras por caso;
    (2) en un escenario, el caso `0.9D+EX` con el momento sísmico completo (excentricidad 0.36 m), que deja un pilote casi
    descargado: el LP cambia de topología (15 a 20 nudos) y aparecen los ángulos biela–tirante, los anclajes cortos y
    los cruces. Con el sismo moderado el STM da el modelo clásico (9 nudos: la columna, los cuatro pilotes y los nudos
    de la placa) y cumple.
  - En NSR-10, con la columna de 500 mm, las bielas interiores (βs = 0.60, C-A.3.2.2(b): NSR-10 no tiene el 23.4.4 de
    ACI, D-200) no alcanzan (1.45 a 1.48) con ningún h; con la columna de 700 mm cumplen.
- **Ejemplo (decisión del usuario, 2026-12-20):** `diseno_cabezal_stm.json` en los dos perfiles (copia congelada en
  `pruebas/`): las cargas de `cabezal_stm` con el 25 % de los cortantes y momentos sísmicos, columna de 700 × 700,
  `combinations = scenarios`, L = 1200 mm, E = 400 mm, f'c = 28 MPa, h = 1200 y 1500, hasta 4 pilotes. Gana la malla
  2 × 2 de 2000 × 2000 × 1200 mm con costo 42 891 487.51 en los dos perfiles; el proyecto diseñado cumple la
  verificación. Unos 25 s con 4 procesos.
- **Pendiente (hoja de ruta):** el caso de excentricidad grande (un pilote casi descargado o en tracción) con su malla
  superior, que hoy impide diseñar con el sismo completo; y recomendar `scenarios` con sismo (en el formato).
- **Implementación:** `design/pile_cap/stm_search.py` (búsqueda, filtro, clasificador y evaluación en procesos);
  `design/pile_cap/search.py` (`priced` con el análisis ya calculado y el cabezal con el armado propuesto, `screened`,
  `least_dowels`,
  `design_caps` con el diseñador inyectable, los datos y el resumen de la búsqueda y `warnings`); `engine` y `cli`
  (`design-pile-caps --workers`). Con `method = sections` la búsqueda no cambia (las huellas de los diseños de
  cabezales, sin cambio).
- **Oráculo** (`tests/oracles/derive_pile_cap_stm_cost.py` → `tests/oracles/aci_318_25/derived_pile_cap_stm_cost.json`,
  sin el paquete): el costo de una candidata de dos pilotes (2200 × 1000 × 900, f'c = 28 MPa) con su concreto, sus
  pilotes y el acero de la cartilla del armado propuesto (filas transcritas de su corrida, masas nominales de ASTM A615).
- **Pruebas** (`tests/test_pile_cap_stm_search.py`, fallaban antes de implementar): entrada; clasificador con
  verificaciones fabricadas; con una evaluación de costo conocido, la búsqueda podada da el óptimo de la exhaustiva, el
  paralelo da lo mismo que el secuencial, el tope (con su aviso, sin solución y repartido entre cabezales) y el aviso de
  cruces; el costo contra el oráculo con el STM real. El ejemplo entra en `tests/test_pile_cap_design.py` (diseño,
  verificación del proyecto diseñado y la candidata más barata).
- **Huellas (cambio registrado):** se agregan `diseno_cabezal_stm` de los dos perfiles; las demás no cambian.

### D-210: STM del cabezal con la columna en tracción: armado construible y capa intermedia

- **Fecha:** 2026-12-21
- **Corrección 1, unidades de las zonas de acero vertical en la GO.** La optimización geométrica (D-189, D-198) divide las
  coordenadas de la armadura por la separación de la malla, pero las zonas donde una vertical puede llevar acero (D-201)
  seguían en mm: en la armadura escalada todo caía dentro de cualquier zona y casi ninguna vertical quedaba prohibida. El LP
  final, en mm, sí las aplicaba, así que los modelos reportados eran válidos; se perdían pasos de la GO. Ahora las zonas
  van con la misma escala (`geometry._scaled_options`).
  - **Huellas:** cambian solo las dos de `cabezal_stm_tres_pilotes`, que ya daba FAIL y sigue en FAIL. En ACI, de 12
    nudos y 39 barras a 11 y 36, y el volumen baja 1.1 %; en NSR-10, de 12 y 38 a 11 y 36, y baja 0.7 %.
  - **Prueba:** `tests/test_stm_solid.py` (la zona y las coordenadas, en la misma escala en todos los LP de la GO).
- **Corrección 2, la malla de fondo con sus barras reales.** La separación salía del área por metro, pero entre los
  recubrimientos laterales caben menos barras: con h = 1500 quedaban 19 #6 (5396 mm²) para un mínimo de 5400, y con h = 1200
  sin franjas, 4260 para 4320. Ahora la separación baja de 25 en 25 mm hasta que las barras que caben, con las franjas,
  cubren el mínimo en el ancho (`design/pile_cap/stm._mesh`). Ninguna huella cambia.
- **Corrección del diagnóstico de D-209.** D-209 y la hoja de ruta culpaban a «un pilote casi descargado». No es la causa: en
  `0.9D+EX` el pilote más liviano lleva más de 110 kN. La causa es que la resultante sale de la columna (e = 0.36 m frente a
  c/2 = 0.35 m con la columna de 700): un lado comprime y el otro **tira del cabezal**; esa tracción baja por los pasadores
  y tiene que volver como biela al lado comprimido.
- **Causa de fondo (decisión del usuario, 2026-12-21):** «la falta de solución viene de una restricción nuestra (acero
  horizontal solo abajo y arriba), no de la norma ni del STM».
- **Restricciones del modelo, separadas:**

  | Restricción | Origen |
  | --- | --- |
  | El eje del refuerzo coincide con el del tirante | Norma: ACI 23.8.1; NSR-10 C-A.4.2 |
  | Ángulo biela–tirante ≥ 25° | Norma: ACI 23.2.7; NSR-10 C-A.2.5 |
  | El tirante se desarrolla donde su eje sale de la zona nodal extendida | Norma: ACI 23.8.5 y R23.8.4; NSR-10 C-A.4.3 |
  | Resistencia de bielas y nudos; 23.4.4 en ACI | Norma |
  | Acero horizontal solo en los niveles declarados: abajo, arriba y, si hace falta, una capa intermedia | Propia: lo que se puede construir |
  | Capa intermedia solo en x y en y, con dos niveles de barras | Propia: con franjas oblicuas la pila de barras medía de 121 a 152 mm |
  | Acero vertical solo bajo la columna o sobre un pilote (D-201) y, con la capa, solo por encima de ella | Propia |
  | Nivel de la capa: z_min o hasta cinco subidas de 50 mm | Propia |
  | Un tirante a más de 5 mm de su capa no cumple | Propia: la tolerancia de D-201 |

- **Decisiones del usuario:**
  1. **Entrada de la columna** (`domain/pile_cap/column_entry.py`): sin tracción no cambia (centro y ±c/4). Con tracción,
     las esquinas traccionadas pasan a la línea de pasadores, ±(c/2 − recubrimiento − estribo − db/2), y las comprimidas se
     quedan en ±c/4. Se mueven de a una, la más traccionada primero (los empates, juntas), con el reparto lineal completo
     (los puntos dejan de ser simétricos), hasta que ninguna de ±c/4 tira.
  2. **`columns[].cover`** (nuevo, opcional) se mide hasta el estribo, y siempre se suma el estribo mínimo del perfil para
     esa barra (ACI 25.7.2.2; NSR-10 C.7.10.5.1). Sin él, el mínimo del perfil, 40 mm, con aviso (ACI Tabla 20.5.1.3.1;
     NSR-10 C.7.7.1(c)).
  3. **Aplastamiento del lado comprimido:** cada esquina comprimida con el área real de su cuadrante, c/2 × c/2.
  4. **Columna en tracción neta:** INCOMPLETE con el motivo: tiraría también el punto central, donde no hay barras.
  5. **Una esquina movida que termina comprimida** se consulta antes de darla por FAIL: hoy es INCOMPLETE. En el oráculo no
     ocurre con columnas cuadradas; con 900 × 400, en 37 de 14 641 casos, todos con e/c > 1.3 y a lo sumo el 0.73 % de N.
  6. **Anclaje del pasador:** en un nudo sin placa cuenta la zona nodal extendida, como en 2D (D-193): solo con bielas del
     mismo escenario y sin pasar del extremo físico de la barra.
  7. **Malla superior:** el STM la propone para el momento negativo por secciones (D-140) y descuenta las franjas superiores
     (As·cos²θ), sin contar dos veces el mismo acero.
  8. **Capa intermedia:** el pasador llega al fondo con su gancho, pero el modelo solo admite acero vertical por encima de la
     capa; lo de abajo es su desarrollo. z_min = extremo exterior del gancho (empotramiento + recubrimiento, 150 mm en los
     ejemplos) + ℓdh del pasador, sin contar la zona extendida (conservador). La GO no mueve los nudos de la capa. Solo se
     intenta si el modelo sin ella falla con la columna en tracción.
  9. **Nivel de la capa (2026-12-22):** z_min es un mínimo. Se prueba ahí y, si el modelo no cumple, se sube cada 50 mm, hasta
     cinco veces; queda el nivel más bajo que cumple. El pasador está anclado en todos. Si ninguno cumple, queda el modelo
     sin capa, con lo que falla en z_min y los niveles probados.
  10. **Protección general:** «Tirante: franja» FAIL si un tirante se aparta más de 5 mm de la capa que lo arma. Antes, uno a
      media altura se asignaba a la malla más cercana y podía dar un PASS falso.
- **Criterios propios de la implementación:**
  - Los nudos de la capa son los de las filas y columnas que pasan por las esquinas traccionadas (menos barras en el LP).
  - La capa no se intenta si sin ella fallan la resistencia de las bielas, su refuerzo distribuido, 23.4.4 o el
    aplastamiento de la columna. Medido en NSR-10 con h = 1200: con la columna de 700, el mismo número de bielas (4) falla sin
    la capa y con ella en cuatro niveles (462 a 612 mm); con la de 500, 26 sin ella y 26 a 512 mm.
- **Comparación con el bloque de compresión** (columna de 700, N = 1450 kN, uniaxial; tracción total en kN). La regla nunca
  da menos tracción que el bloque. En el umbral (e = 0.2c = 140 mm) la tracción salta de 4 a 24 kN y la esquina comprimida
  baja 3.0 %.

  | e (mm) | ±c/4 (antes) | Solo las traccionadas en la línea | Bloque |
  | --- | --- | --- | --- |
  | 100 y 140 | 0 | 0 | 0 |
  | 141 | 4 | 24 | 0 |
  | 280 | 580 | 477 | 0 |
  | 395 | 1056 | 852 | 237 |

  - **Sobrecosto conocido:** con e = 395 mm los pasadores se dimensionan para 852 kN, no para los 237 del bloque
    (830 y 231 en el plan, que no sumaba el estribo).
  - **Mejora futura (opción 1b), sin implementar:** la entrada por el bloque de compresión y la tracción de los pasadores;
    pide el caso biaxial y leer su fuente.
- **Alternativas descartadas para el anclaje del pasador:**
  1. Bajar el diámetro de los pasadores (D-203) hasta #4: no se midió. Cambia el detalle de la columna y con h = 1500 quedaba
     además un ángulo de 22.9°.
  2. Contar la pata del gancho como parte de un tirante inferior: exige un tirante en esa dirección y depende del modelo.
  3. Aceptar que no hay solución STM y explicar por qué: la reemplazó el cambio de rumbo del usuario.
  4. Desarrollar el pasador desde la cara superior: no cumple 23.8, que pide la fuerza disponible en el nudo.
  5. Nudo elevado sin capa: en `0.9D±EX` el equilibrio pide tirantes horizontales de hasta 189 kN a media altura, sin
     refuerzo. Con la capa intermedia es la solución adoptada.
- **Mediciones** (`cabezal_stm_escenarios` con el sismo completo, todas las verificaciones del cabezal):

  | Perfil | Columna, h | Pasadores | Resultado |
  | --- | --- | --- | --- |
  | ACI y NSR-10 | 700, 1500 | 4 #9 propuestos | PASS en z_min (530 y 533 mm) |
  | ACI | 700, 1200 | 14 #5 | PASS a 460 mm (z_min = 360) |
  | ACI y NSR-10 | 700, 1350 | 14 #5 | PASS a 460 y 462 mm |
  | ACI | 700, 1500 | 14 #5 | PASS a 510 mm |
  | ACI | 500, 1200 | 18 #5 propuestos | PASS a 510 mm |
  | NSR-10 | 700 y 500, 1200 | cualquiera | FAIL: resistencia de las bielas |

  - **La columna de 500 en ACI cumple**, contra lo que se esperaba: la meta de D-210 suponía que reportaría «sin solución
    STM», y así era con la capa fija en z_min (ángulo biela–tirante).
  - **El nivel no es monótono:** en ACI, 700 y h = 1200 con 14 #5, cumple a 460 y 610 mm y no a 510 ni 560.
  - **Gancho apoyado sobre la malla inferior** (columna de 700, h = 1500, capa en z_min, los dos perfiles): si el gancho sube
    45 mm (dos capas de #7), cumple; si sube 90 mm (toda la pila de franjas), falla el ángulo. El módulo lo supone al nivel
    del recubrimiento; el choque con la malla queda en F8c.
- **Meta cumplida, columna de 700 con el sismo completo:** `diseno_cabezal_stm_sismo` (malla 2 × 2 de 2000 × 2000 mm y 14 #5
  en los dos perfiles; todas las verificaciones del proyecto diseñado en PASS):

  | Perfil | h (mm) | Capa (mm) | Costo | Verificaciones | Tiempo |
  | --- | --- | --- | --- | --- | --- |
  | ACI 318-25 | 1200 | 460 | 43 539 561.35 | 525 | 18 min |
  | NSR-10 | 1500 | 512 | 44 225 607.95 | 490 | 7.4 min |

  Los tiempos son con los dos diseños a la vez. Con el sismo moderado (D-209) el costo era 42 891 487.51.
- **Ejemplos:** `cabezal_stm_sismo` (verificación, columna de 700, h = 1500, los mismos datos en los dos perfiles; PASS), con
  copia en `pruebas/` y huella; y `diseno_cabezal_stm_sismo`, solo para iterar: por su duración no entra en `pruebas/`.
- **Oráculos:**
  - Nuevo, `tests/oracles/derive_pile_cap_column_points.py` → `tests/oracles/mechanics/pile_cap_column_points.json`: la entrada
    uniaxial y biaxial, el bloque de compresión y la búsqueda de esquinas movidas que terminan comprimidas.
  - **Cambio registrado (aprobado por el usuario, 2026-12-22):** `derived_pile_cap_stm_cost.json` (D-209). Su cabezal de dos
    pilotes tiene la columna en tracción en `1.2D+L+EX` y `0.9D+EX`, así que cambian los pasadores y la malla superior: el
    acero transcrito pasa de 347.48 a 294.54 kg y el costo de 22 003 911.02 a 21 771 776.57. El concreto y los pilotes no
    cambian.
- **Pruebas:** `tests/test_pile_cap_stm_tension.py` y las de `tests/test_stm_solid.py`.
- **Suite completa, en dos partes (2026-12-22, aprobado por el usuario):** la corrida única se detuvo con 2795 de 2831 pruebas
  terminadas (2782 pasan y 13 se omiten; incluye las 104 de huellas y la de conformidad), porque
  `test_row_e_when_both_directions_pass` llevaba más de una hora y retenía el resto. Las 36 que faltaban se corrieron
  aparte y pasan, junto con todo `tests/test_pile_cap_stm.py`. Entre las dos partes solo cambió ese archivo de pruebas; el
  código del paquete es el mismo.
  - **Causa:** con h = 1100 el modelo sin capa no cumple y se prueban sus seis niveles. En los dos medidos, la mayoría de los
    LP iniciales del member adding terminan en Unknown y se repiten sin presolve (D-191), de 10 a 16 s cada uno.
  - **Cambio:** la prueba usa una sola pasada del STM con las mismas comprobaciones (la fila de la Tabla 23.4.3(a) no
    depende de la capa). La versión completa queda como prueba lenta, `test_row_e_with_the_whole_layer_search`.
  - **La condición para buscar la capa, revisada en ese caso:** sin la capa fallan cuatro ángulos biela–tirante y cuatro nudos,
    en los extremos de los pasadores traccionados. Sin los dos casos con la columna en tracción, el mismo cabezal cumple todo.
- **Huellas (cambio registrado):** cambian las seis de `cabezal_stm`, `cabezal_stm_escenarios` y `cabezal_stm_tres_pilotes`
  en los dos perfiles, que llevan el sismo completo y tienen la columna en tracción: la entrada de la columna, los
  pasadores, la malla superior y los avisos. Ya daban FAIL y siguen en FAIL: con h = 900 fallan las bielas, y en el de
  tres pilotes en ACI no cumple ningún nivel de la capa. Se agregan las dos de `cabezal_stm_sismo`. Las demás no cambian,
  incluida `diseno_cabezal_stm`, que no tiene tracción.

### D-211: alcance de F8c: el armado que propone el STM se puede construir

- **Fecha:** 2026-12-22
- **Decisión del usuario:** las franjas concentradas declarables salen de F8c. Se plantearon en F7c (D-200), cuando el STM
  verificaba una malla declarada; desde F7d (D-201) el STM solo diseña y propone las franjas donde van sus tirantes, así que no
  queda nada que declarar. El STM sigue verificando el armado que propone.
- **Franjas declaradas en el método por secciones:** solo ahí tienen sentido, porque ese método sí verifica lo declarado. Queda
  como tarea aparte, sin fecha. Hoy el cabezal por secciones las rechaza con un error (`model/pile_cap.py`).
- **F8c queda con dos puntos:**
  1. El choque entre la malla y los tirantes, incluido el gancho del pasador. El modelo lo supone al nivel del recubrimiento y en
     obra se apoya sobre la malla: con la columna de 700 y h = 1500, si sube 45 mm cumple y si sube 90 mm falla el ángulo
     (D-210). Mientras no se implemente, un PASS supone el gancho al nivel del recubrimiento.
  2. La cabida de la pata del gancho.
- **Aplazado:** el costo de las regiones 2D, que no es de cabezales.
- **Orden:** primero el tiempo del STM del cabezal, porque F8c necesita muchas corridas; después F8c.
- **Huellas:** ninguna cambia; es una decisión de alcance.

### D-212: tiempo del STM del cabezal: sin columnas de acero nulo en el LP

- **Fecha:** 2026-12-22
- **Causa:** las barras que no pueden llevar acero (D-201, D-210) entraban al LP con la columna de su área de acero fija en
  cero. Con la capa intermedia, HiGHS terminaba en Unknown en la mayoría de los LP iniciales y los repetía sin presolve
  (D-191). En el LP medido (35133 × 26900, 4500 columnas nulas), 2.7 s sin esas columnas contra 15 a 26 s con ellas, con el
  mismo objetivo.
- **Cambio** (`mechanics/stm/layout._solve`): esas columnas no entran al LP y su área se devuelve en cero. El modelo matemático
  y los duales son los mismos. No afecta las regiones 2D ni el MILP, que no tienen barras sin acero. El reintento de D-191 se
  mantiene.
- **Los resultados pueden cambiar:** entre soluciones de igual volumen del LP, el solver puede elegir otra, y de ahí salen otra
  optimización geométrica y otro armado.
- **Mediciones** (este PC; código anterior y nuevo):

  | Caso | Antes (s) | Después (s) | Resultado |
  | --- | --- | --- | --- |
  | `diseno_cabezal_stm_sismo` ACI (los dos perfiles a la vez) | 1972 | 720 | la misma solución y el mismo costo |
  | `diseno_cabezal_stm_sismo` NSR-10 | 1189 | 703 | idéntico |
  | `cabezal_stm_sismo` ACI y NSR-10 | 320 y 341 | 206 y 218 | idéntico |

- **Lo que sigue lento:** si el conjunto inicial del member adding no tiene solución, se pasa al LP completo (D-201), de 15 a
  25 s en cada pasada; es lo que domina en `cabezal_stm_tres_pilotes` de ACI, que casi no mejora. Algún LP todavía termina en
  Unknown también en el reintento, menos que antes.
- **Precisión sobre D-191:** el LP de partida de la GO y el del posproceso de cruces no llevan tope de tiempo por decisión de
  D-191. Se corrigió el docstring de `optimize_geometry`, que decía lo contrario; el comportamiento no cambia.
- **Pruebas:** `tests/test_stm_solid.py` (el LP sin columnas nulas, el mismo óptimo que con ellas y el LP sin zonas intacto).
  Suite completa en una sola corrida: 2822 pasan y 14 se omiten (30 min). Aparte, la prueba lenta
  `test_row_e_with_the_whole_layer_search` (D-210) terminó por primera vez: pasa en 30 min, con la suite corriendo a la vez.
- **Huellas (cambio registrado, aprobado por el usuario):** cambian `cabezal_stm` y `cabezal_stm_tres_pilotes` en los dos
  perfiles. Ya daban FAIL y siguen en FAIL, con otra cercha y otro acero: 842.5 a 648.7 kg y 477.6 a 524.5 kg en ACI; 601.7 a
  624.5 kg y 462.4 a 496.5 kg en NSR-10. Las demás no cambian; las que daban PASS son idénticas.

### D-213: STM del cabezal: el armado propuesto se puede construir (fase F8c)

- **Fecha:** 2026-12-22
- **Problema:** el cabezal daba PASS con un armado distinto del que mostraban la cartilla y los planos. El modelo ponía el gancho
  de los pasadores al nivel del recubrimiento y a 292 mm del eje; la cartilla, sobre la malla, sin contar las franjas; el plano, a
  275 mm (columna de 700). La malla ocupaba el nivel de las franjas diagonales, nadie revisaba que las patas cupieran y las barras
  de la columna no se distinguían de los pasadores.
- **Decisiones del usuario (2026-12-22):**
  1. **Mandan la cartilla y los planos:** el modelo y el cálculo ponen el gancho donde ellos lo expresan, y la ubicación es una
     sola en el modelo, z_min, los anclajes a tracción y a compresión, el despiece, la cartilla, el `.dli`, los planos y la memoria.
  2. **Dos refuerzos distintos:** las barras de la columna entran al cabezal con su gancho y cuentan; los pasadores se agregan solo
     si aquellas no alcanzan, por área o por anclaje.
  3. Con STM, sin `columns[].bars`: INCOMPLETE. En el diseño (`caps[].column.bars`), error de entrada.
  4. **Cota:** los ganchos se apoyan sobre toda la pila inferior (franjas y malla).
  5. **Línea en planta:** los pasadores, a c/2 − recubrimiento del cabezal; las barras de la columna, a c/2 − recubrimiento de la
     columna − estribo − db/2. La tracción entra por el centroide, ponderado por área, de los grupos que la toman.
  6. La malla comparte el nivel de las franjas paralelas y, si no las hay, va encima. La flexión usa la d real.
  7. Si una pata no cabe se busca otra opción; FAIL solo si ninguna cabe. La de los verticales va hacia adentro y, si no cabe, hacia
     afuera.
- **Implementación:**
  - **Pila** (`domain/footing/mesh.py`, `mat_stack`): las franjas conservan los niveles de D-201, así que la malla no mueve los
    nudos. Una fila comparte nivel si ahí no hay franjas en otra dirección y su barra no es más gruesa que el nivel. Sin franjas da
    lo mismo que antes.
  - **Los dos grupos** (`domain/pile_cap/starters.py`; `CapColumn.starters`, que no se acepta como entrada): primero, solo las
    barras de la columna, con pasadores por el área que falte. Si el modelo falla por anclaje o por ángulo en todos los niveles de
    la capa, los pasadores toman toda la tracción y las barras de la columna entran sin contar en ella. Cada tirante toma la mitad
    de cada grupo (D-201). El mínimo 0.005·Ag suma los dos y el anclaje a compresión se revisa en cada uno.
  - **Convergencia:** se repite hasta que la cota y la línea supuestas sean las del armado propuesto (1e-6 mm); si en cinco pasadas
    no coinciden, FAIL. Nunca un PASS con dos ubicaciones.
  - **Pata:** verificación nueva «Gancho: cabida de la pata», con la pata de la cartilla. Los pasadores pueden cambiar a 180° o de
    barra; las barras de la columna, solo a 180°, porque su diámetro es declarado.
  - **Cartilla:** de las barras de la columna se despieza el arranque (el tramo en el cabezal, el pedestal y el empalme); el resto es
    del diseño de la columna.
- **Qué cambia de decisiones anteriores:**
  - D-201 y D-203: el tirante vertical bajo la columna ya no son solo pasadores, y los propuestos cubren lo que falta a las barras
    de la columna. El aviso de compatibilidad sin `columns[].bars` desaparece (es INCOMPLETE). En el diseño, el STM ya no parte de
    los pasadores mínimos de `dowel_bars`.
  - D-210, decisión 1: la línea es la del centroide de los grupos que toman la tracción. Decisión 8: z_min = la cota del gancho sobre
    la pila + el mayor ℓdh de esos grupos.
- **Alcance:** solo cabezales con STM; las zapatas y los cabezales por secciones no cambian. No se verifica la interferencia en planta
  entre barras verticales y horizontales; la memoria lo dice.
- **Ejemplos (aprobado por el usuario):** los STM de `una_columna` y sus copias en `pruebas/` declaran las barras de la columna, 12 #8
  con 700 × 700 y 8 #8 con 500 × 500, y dejan de declarar pasadores (14 #5 y 8 #6). Son datos ilustrativos.
- **Mediciones** (antes, el código de D-212). Ningún PASS pasa a FAIL y ningún diseño cambia de h:

  | Caso | h (mm) | Capa (mm) | Acero vertical | Acero (kg) | Costo |
  | --- | --- | --- | --- | --- | --- |
  | `cabezal_stm_sismo` ACI | 1500 | 510 a 575 | 14 #5 a 12 #8 de la columna | 396.8 a 471.7 | — |
  | `cabezal_stm_sismo` NSR-10 | 1500 | 512 a 577 | 14 #5 a 12 #8 de la columna | 396.8 a 471.7 | — |
  | `diseno_cabezal_stm`, los dos | igual | sin capa | 14 #5 a 12 #8 de la columna | 297.2 a 360.4 | 42 891 487.51 a 43 168 910.68 |
  | `diseno_cabezal_stm_sismo` ACI | 1200 | 460 a 462 | 14 #5 a 12 #8 de la columna y 12 #5 | 445.0 a 538.9 | 43 539 561.35 a 43 951 276.55 |
  | `diseno_cabezal_stm_sismo` NSR-10 | 1500 | 512 a 577 | 14 #5 a 12 #8 de la columna | 396.8 a 471.7 | 44 225 607.95 a 44 553 907.29 |

  - El acero sube sobre todo por el arranque de las barras de la columna, que antes no se contaba.
  - **ACI con h = 1200:** las #8 no se anclan en ningún nivel y 12 pasadores #5 toman toda la tracción.
  - **Tiempo:** los dos diseños con sismo, a la vez, pasan de 720 a 1321 s en ACI y de 703 a 1124 s en NSR-10.
- **Oráculos:**
  - Nuevo, `tests/oracles/derive_pile_cap_stack.py` → `tests/oracles/mechanics/pile_cap_stack.json`: las cotas de la pila, la d
    ponderada, las líneas, el centroide y las patas.
  - **Cambio registrado (aprobado por el usuario, 2026-12-22):** `derived_pile_cap_stm_cost.json`. La cartilla transcrita lleva 8 #8 de
    la columna en lugar de 18 pasadores #5: el acero pasa de 294.54 a 282.85 kg y el costo de 21 771 776.57 a 21 720 518.03. El
    concreto y los pilotes no cambian.
- **Pruebas:** `tests/test_pile_cap_stm_stack.py`, que incluye la de consistencia de la ubicación. Ajustadas a esta decisión:
  `test_pile_cap_stm.py` y `test_pile_cap_stm_search.py` (declaran `bars`), `test_stm_anchorage.py` (los dos grupos; sin `bars`,
  INCOMPLETE) y `test_pile_cap_stm_tension.py` (z_min sobre la pila y los intentos con pasadores solos).
  Suite completa: 2844 pasan y 14 se omiten (24 min), más las diez huellas regeneradas aparte, en serie (22 min).
- **Huellas (cambio registrado, aprobado por el usuario):** cambian las diez de los cabezales STM (`cabezal_stm`,
  `cabezal_stm_escenarios`, `cabezal_stm_sismo`, `cabezal_stm_tres_pilotes` y `diseno_cabezal_stm`, en los dos perfiles). Las seis de
  los tres ejemplos que ya daban FAIL siguen en FAIL. Las demás no cambian.

### D-214: tiempo del diseño STM del cabezal: escenarios sin repetir y en paralelo, con resultados idénticos

- **Fecha:** 2026-12-23
- **Problema:** con D-213, un diseño con el sismo completo tardaba de 13 a 18 min corriendo solo. El 98 % del tiempo son los modelos
  de los escenarios, que se resolvían uno tras otro dentro de cada candidata y a veces repetidos. Uno por núcleo lógico, los
  procesos se frenaban entre sí.
- **Condición del usuario:** solo cambia cómo se reparte el trabajo. Resultados byte a byte iguales y ninguna huella distinta.
- **Cambios:**
  1. **Sin repetir** (`domain/pile_cap/layouts.py`): cada cabezal guarda los modelos ya resueltos. La clave son todas las entradas
     exactas del modelo (cabezal, casos, niveles, fila, capa y entradas de la columna).
  2. **Un solo grupo de procesos** (`design/pile_cap/stm_pool.py`): las candidatas corren en hilos y envían ahí sus escenarios. La
     verificación (`run`, `report`) también reparte los suyos.
  3. **Interrupción:** la candidata que se adelantó y cuya cota ya no puede ganar se detiene entre escenarios. Los registros
     incluyen solo las candidatas que se toman en orden, así que no dependen de cuáles alcanzaron a terminar.
  4. **Procesos por omisión del STM:** la mitad de los núcleos lógicos. `--workers` manda; las zapatas no cambian.
- **Si un proceso muere** (decisión del usuario): su escenario se resuelve una vez más en un proceso nuevo, con aviso en el
  resultado. Si vuelve a morir, la verificación o el diseño termina con el motivo.
- **Topes de reloj** (decisión del usuario): si el tope de la optimización geométrica corta un modelo, el resultado lo avisa, como ya
  hacía el de la búsqueda. En las corridas de esta decisión, antes y después, no se alcanzó ninguno: todas las optimizaciones
  convergieron y la más larga tardó 30 s de 120.
- **Mediciones** (i7-10700, 8 núcleos físicos y 16 lógicos, 16 GB; cada corrida sola; antes, el código de D-213):

  | Caso | Procesos | Tiempo total (s) | Búsqueda (s) | Memoria máxima (GB) |
  | --- | --- | --- | --- | --- |
  | `diseno_cabezal_stm_sismo` ACI, antes | 16 | 1109 | 851 | 2.30 |
  | ACI, después | 6 | 482 | 404 | 2.23 |
  | ACI, después (dos corridas) | 8 | 541 y 554 | 465 y 480 | 2.98 |
  | ACI, después | 10 | 577 | 502 | 3.63 |
  | `diseno_cabezal_stm_sismo` NSR-10, antes | 16 | 794 | 714 | 1.83 |
  | NSR-10, después | 6 | 280 | 252 | 2.51 |
  | NSR-10, después | 8 | 266 | 240 | 3.22 |
  | `cabezal_stm_sismo`, los dos perfiles, después | 8 | 25 y 26 | — | 1.8 |

  - Con 8 procesos, el sistema reserva hasta 7.1 GB, más de lo que usa.
  - Entre 6 y 8 no hay un ganador claro: 6 es mejor en ACI y 8 en NSR-10. Queda la mitad de los núcleos lógicos.
  - Sin el paso 2 (solo sin repetir y con 8 procesos), la búsqueda de ACI terminaba a los 726 s.
- **La candidata más larga de ACI** (2 filas desplazadas de 2, girado, h = 1200; 804 s sola con el código anterior) se descarta por el
  anclaje del tirante en todos sus intentos, no por costo: su cota, 42.95 M, está bajo el costo de la ganadora, 43.95 M. No se
  puede interrumpir antes sin cambiar el criterio de D-209.
- **Hilos internos:** se midió limitar a uno los de cada proceso y se descartó. HiGHS ya usa uno, y en OpenBLAS no acelera y cambia
  el último dígito de algunas sumas (1.5e-16 relativo), porque las reparte entre hilos. Por lo mismo, los últimos dígitos pueden
  diferir entre equipos con distinto número de núcleos, también antes de esta decisión.
- **Comparación:** `resultado.json` y `memoria.txt` de los diez ejemplos STM congelados y de los dos diseños con sismo, y
  `proyecto.json` y `resumen.json` de los diseños, son byte a byte iguales a los de D-213, con 6, 8 y 10 procesos.
- **Pruebas:** `tests/test_pile_cap_stm_parallel.py`, con `tests/dying_worker.py`, que mata un proceso a propósito. Ningún oráculo ni
  huella cambia.
- **Alcance:** es la última ronda de velocidad por ahora (decisión del usuario). Lo que queda lento, en el ROADMAP.

### D-215: la columna entra al STM del cabezal por el bloque de compresión

- **Fecha:** 2026-12-23
- **Problema:** con los puntos fijos de D-210 (±c/4 y las esquinas traccionadas en la línea de barras) la tracción de la columna salía
  mucho mayor que la de su sección, y la regla tenía un umbral con salto. Es la opción 1b, que D-210 dejó como mejora futura.
- **Decisiones del usuario (2026-12-23).** Reemplazan las decisiones 1, 3, 4 y 5 de D-210:
  1. Una sola regla para todas las combinaciones, sin umbrales: bloque rectangular de compresión más tracción en las barras de la
     columna, en su línea (D-213), con equilibrio exacto de P, Mx y My, también biaxial.
  2. Sin tracción, el bloque tiene su resultante en la excentricidad de P. Con carga centrada es toda la sección (cuadrantes a ±c/4).
  3. Los puntos del modelo son los centroides de las cuatro partes del bloque, sin punto central. El quinto punto del ejemplo E5
     de MNL-17 existe por su pilote central.
  4. Esfuerzo del bloque: φ·0.85·f'c, con el φ del aplastamiento del perfil y sin √(A2/A1), con el f'c del cabezal.
  5. Los nudos bajo la columna se siguen verificando con su clase y el φ del capítulo 23 (Apéndice C-A en NSR-10).
  6. Las barras no toman compresión. Si ningún bloque equilibra las fuerzas: FAIL «el concreto bajo la columna no resiste P y M:
     aumentar la columna o f'c».
  7. El cortante entra con el bloque, en proporción a la compresión de cada parte y con un giro que quita la torsión.
  8. Columna de 600 mm en `cabezal_stm`, `cabezal_stm_escenarios` y `cabezal_stm_tres_pilotes` congelados. Los de iterar no se tocan.
  9. Los cruces entre bielas que quedan enteras dentro del área de la columna, en su nivel, no llevan nudo (ajusta D-191 y D-204). ACI
     23.2.6 y NSR-10 C-A.2.4 dejan cruzar las bielas en las zonas nodales, y esa área se trata como una sola zona nodal (D-192). Las
     cuatro partes del bloque ya no son simétricas: sus diagonales y las bielas casi alineadas con ellas se cortaban en puntos a menos
     de 1 mm, cada uno con su nudo.
- **Hipótesis del módulo:** las normas no dicen cómo repartir P, M y V entre los nudos. El bloque, sus cuatro partes y el reparto del
  cortante son criterio propio, admisible por equilibrio. Lo que piden:
  - **ACI 318-25** (PDF 480 y 481):
    - 23.2.2: «Geometry of the idealized truss shall be consistent with the dimensions of the struts, ties, nodal zones, bearing areas,
      and supports.»
    - 23.2.3: «Strut-and-tie models shall be capable of transferring all factored loads to supports or adjacent B-regions.»
    - 23.2.4: «The internal forces in strut-and-tie models shall be in equilibrium with the applied loads and reactions.»
    - R23.2.1 (comentario): «(1) Define and isolate each D-region. (2) Calculate resultant forces on each D-region boundary.»
  - **NSR-10** (págs. C-468 y C-469; PDF 478 y 479):
    - C-A.2.1: «El modelo de cercha debe ser capaz de transferir todas las cargas mayoradas hacia los apoyos o regiones-B adyacentes.»
    - C-A.2.2: «El modelo puntal-tensor debe estar en equilibrio con las cargas aplicadas y las reacciones.»
    - C-A.2.3: «Para determinar la geometría de la cercha, se deben considerar las dimensiones de los puntales, tensores y zonas
      nodales.»
    - C-RA.2.1, paso 2 (comentario): «Calcular las fuerzas resultantes en las fronteras de cada región-D».
  - **MNL-17, ejemplo E5** (apoyo): paso 4 (PDF 252), «for simplification of calculation, assume each of the four corner forces is applied
    at 5 in. from face of column»; pasos 9 y 10 (PDF 256 y 257), T2 = 52 kip por esquina.
- **Implementación:**
  - `mechanics/compression_block.py`: el bloque es la sección recortada por una recta, con esfuerzo uniforme. Si hay un bloque con su
    centroide en la excentricidad y un esfuerzo que no pasa del límite, no hay tracción. Si no, el esfuerzo es el límite y se busca la
    menor suma de tracciones en las cuatro esquinas de la línea de barras. Las cuatro partes salen de las paralelas a los ejes por el
    centroide del bloque.
  - `domain/pile_cap/column_entry.py` (`enter`) y `domain/pile_cap/stm.py`. La sección se resuelve con P, Mx y My declarados, llevados
    al nivel de los nudos. La carga del cabezal que baja por la columna (peso propio y ajuste de reacciones) solo se suma a la
    compresión: sumada a P ocultaba tracción (33 kN en vez de 176).
  - Resultado: `stm.column_entry` por caso; la memoria trae su párrafo y su tabla. Si el STM falla sin modelo, no se revisa un armado
    que no existe.
  - Cruces dentro de la columna: `simplify._node_crossings`, con `GeometryOptions.nodal_areas` (el área de cada columna).
- **Mediciones, columna de 700** (antes, el código de D-214; la tracción es la suma de las esquinas en `0.9D±EX`):

  | Caso | h (mm) | Tracción (kN) | Mayor tirante inferior (kN) | Acero (kg) | Costo |
  | --- | --- | --- | --- | --- | --- |
  | `diseno_cabezal_stm_sismo` ACI | 1200 | 557 a 177 | 740 a 675 | 538.9 a 448.7 | 43 951 276.55 a 43 555 884.08 |
  | `diseno_cabezal_stm_sismo` NSR-10 | 1500 | 532 a 176 | 538 a 495 | 471.7 a 427.8 | 44 553 907.29 a 44 361 360.53 |
  | `cabezal_stm_sismo`, los dos | 1500 | 518 a 176 | 538 a 495 | 471.7 a 427.8 | — |
  | `diseno_cabezal_stm` ACI | 1200 | 0 | 722 a 672 | igual | igual |
  | `diseno_cabezal_stm` NSR-10 | 1200 a 1500 | 0 | — | 360.4 a 373.5 | +2.2 % |

  - Todos siguen en PASS. En `1.2D+L±EX` la columna de 700 ya no tira. En NSR-10, `diseno_cabezal_stm` sube a 1500 porque una biela
    estaba al 99.8 %.
  - **El tirante inferior baja de 7 a 9 %:** es el efecto menos conservador del cambio.
- **Efecto de no poner nudos dentro de la columna:**
  - Por escenarios (`cabezal_stm_sismo` y `cabezal_stm_escenarios`, los dos perfiles): el mismo volumen y las mismas verificaciones, con
    menos nudos (de 9 a 8, de 15 a 14 y de 12–17 a 10–12). Los dos `diseno_cabezal_stm` conservan su diseño.
  - Con un solo modelo para todas las combinaciones, el LP llega a otra solución, con 0 a 7 % menos volumen. `cabezal_stm` baja de 60 a
    27 nudos (ACI) y de 47 a 26 (NSR-10); `cabezal_stm_tres_pilotes`, de 30 a 28 y de 32 a 27. Siguen en FAIL.
  - Con un solo modelo, que el nivel de los nudos converja en cinco pasadas (D-201) era errático y lo sigue siendo: en 19 casos
    (columnas de 600 a 950) convergían 9 y con este cambio 7, no los mismos. Lo resuelve D-216.
- **Ejemplos que no cumplen:** `cabezal_stm`, `cabezal_stm_escenarios` y `cabezal_stm_tres_pilotes` daban FAIL y siguen en FAIL. Con la
  columna de 500 el concreto no resiste `1.2D+L±EX` y no hay modelo; con 600 la sección resiste, pero fallan bielas, ángulos y
  anclajes: los cabezales son bajos (h = 900 y 1000).
- **Oráculos:**
  - Nuevo, `tests/oracles/derive_pile_cap_column_block.py` → `tests/oracles/mechanics/pile_cap_column_block.json`.
  - **Cambio registrado (aprobado por el usuario, 2026-12-23):** se retira el de la regla anterior, `derive_pile_cap_column_points.py` y
    `pile_cap_column_points.json` (D-210), que ya nadie usa.
  - **Cambio registrado (aprobado por el usuario, 2026-12-23):** `derived_pile_cap_stm_cost.json` (D-209). Su cabezal de dos pilotes
    pasa a columna de 600: el acero, de 282.85 a 440.16 kg (12 pasadores #4 y más franjas) y el costo, de 21 720 518.03 a
    22 410 303.70. Ya daba FAIL y sigue en FAIL; solo comprueba la cuenta del costo.
- **Pruebas:** `tests/test_compression_block.py` y `tests/test_pile_cap_stm_tension.py`. Ajustadas:
  - Con columna mayor, porque con 500 no hay modelo: `test_pile_cap_stm.py` (600; 800 en las dos que miden la convergencia del nivel
    de los nudos, que con 600 no convergía), `test_pile_cap_stm_search.py` (600) y la prueba lenta de la columna pequeña
    (600 con h = 1500 en lugar de 500 con h = 1200).
  - Por la regla nueva: solo `0.9D±EX` tira con la columna de 700; la capa puede quedar sobre z_min con h = 1500; con 14 #5, NSR-10
    cumple en z_min; y las 12 #8 se anclan con h = 1200 (el caso en que no se anclan usa 8 #10).
- **Huellas (cambio registrado, aprobado por el usuario):** cambian las diez de los cabezales STM. `cabezal_stm_sismo` y
  `diseno_cabezal_stm` siguen en PASS en los dos perfiles, y los otros tres ejemplos, ahora con columna de 600, siguen en FAIL. Solo
  `diseno_cabezal_stm` de NSR-10 cambia de diseño. Las otras 94 no cambian.

### D-216: STM del cabezal, las barras inferiores suben hasta los nudos cuando las pasadas oscilan

- **Fecha:** 2026-12-23
- **Problema:** el nivel de los nudos (D-201) dependía de la columna. Las barras y las capas son números enteros: un cambio pequeño del
  nivel agrega o quita una capa y el centroide salta. En `cabezal_stm_escenarios` de NSR-10 con h = 1200, las pasadas iban de 208 a
  215 mm y de 215 a 208, y el cabezal daba FAIL por 7 mm.
- **Decisión del usuario (2026-12-23), ajusta la decisión 7 de D-201:** si tras las cinco pasadas no coinciden, se toma la pasada cuyas
  barras quedan debajo de los nudos por menos distancia y se sube todo el refuerzo inferior (franjas, malla de fondo y las patas que se
  apoyan en ellas) hasta que su centroide quede en los nudos. El recubrimiento inferior crece eso, con soportes más altos.
  - Lo que ya converge no cambia.
  - Si en ninguna pasada quedan debajo, sigue el FAIL: las barras pueden subir, no bajar.
- **Norma:** el eje del refuerzo coincide con el del tirante (ACI 23.8.1, NSR-10 C-A.4.2). Las fuerzas del modelo ya son las de ese nivel;
  se repiten las verificaciones que dependen de la posición de las barras.
- **Implementación:** `domain/pile_cap/stm.py` (`_lifted`): el recubrimiento inferior del cabezal armado crece y de él salen las
  franjas, la malla, las patas, el despiece y el plano. Si con la subida cambian las barras elegidas, se corrige. La nota de «Cabezal:
  bielas y tirantes» lo dice y el resultado trae `stm.bottom_lift [mm]`.
- **Medición:** 16 casos convergen, los que antes no convergían entre ellos también.

  | Caso | Subida (mm) |
  | --- | --- |
  | Por escenarios, columna de 600, h = 900 y 1200, los dos perfiles | 7.2 y 6.3 |
  | Por escenarios, columnas de 650 y 750, h = 900 y 1200, los dos perfiles | 0 |
  | Un solo modelo (`cabezal_stm` de NSR-10), columnas de 600, 700, 800 y 900 | 14.2, 28.9, 0 y 39.9 |

- **Queda abierto:** con un solo modelo para todas las combinaciones, un cabezal con momento propone de 16 a unas 45 franjas, en hasta 26
  niveles, que no se pueden construir. Está en la hoja de ruta.
- **Corrección de un error que destapó una prueba lenta:** con un solo modelo y h = 1100, las 37 franjas superiores apiladas medían
  1980 mm, el peralte efectivo salía negativo y el cálculo se detenía (también sin la subida). Ahora da FAIL y dice cuántas franjas y
  niveles hay (`_stack_checks`), y `rectangular_strength` devuelve un error si el acero queda fuera de la sección. Los cabezales cuyo
  refuerzo cabe no cambian.
- **Pruebas:** `tests/test_pile_cap_stm_scenarios.py` (la subida, el paquete inferior completo y los casos que ya convergían) y
  `tests/test_pile_cap_stm_stack.py` (un paquete más alto que el cabezal).
- **Diseños:** los dos `diseno_cabezal_stm_sismo` dan el mismo cabezal y el mismo costo (43 555 884.08 y 44 361 360.53). La subida agrega
  pasadas: `cabezal_stm_tres_pilotes` de ACI, el más lento, pasa de 802 a más de 1100 s con el computador cargado.
- **Oráculo (cambio registrado, aprobado por el usuario, 2026-12-23):** `derived_pile_cap_stm_cost.json` (D-209). Las barras de su
  cabezal suben 7.0 mm y cambia su cartilla: el acero, de 440.16 a 413.34 kg y el costo, de 22 410 303.70 a 22 292 718.43. Sigue en FAIL.
- **Huellas (cambio registrado, aprobado por el usuario):** cambian las de `cabezal_stm`, `cabezal_stm_escenarios` y
  `cabezal_stm_tres_pilotes` en los dos perfiles, que siguen en FAIL (suben de 7 a 32 mm). `cabezal_stm_sismo` y `diseno_cabezal_stm`,
  en PASS, no cambian.
- **Suite completa:** 2941 pasan; aparte pasan las diez huellas de los cabezales STM y las diez pruebas lentas. La más larga,
  `test_row_e_with_the_whole_layer_search`, tarda 55 minutos con otras corridas a la vez.

### D-217: STM del cabezal, la malla propuesta cumple la franja central

- **Fecha:** 2026-12-24
- **Problema:** en un cabezal rectangular, la dirección corta lleva γs·As en la franja central (ACI 13.3.3.3, NSR-10 C.15.4.4.2; D-138).
  Seis de siete candidatas de `diseno_cabezal_stm_sismo` no la cumplían, por dos errores:
  1. La revisión contaba solo las barras de la malla, no las franjas del STM que caen dentro, y contaba barras de malla que una franja
     reemplaza y no se ponen.
  2. La malla de fondo se proponía pareja, sin mirar ese reparto.
- **Criterio (del lado de la seguridad):** una franja del STM cuenta en la franja central, con As·cos²θ (D-201), solo si todo su ancho
  cae dentro; cuenta fuera solo si todo cae fuera; la que cruza el borde no cuenta en ninguna de las dos. Si entre la franja central y
  el borde no cabe ninguna barra, cuenta todo el acero de la dirección (D-142).
- **Propuesta (decisión del usuario: en el STM el programa propone todo el refuerzo):** si la malla de fondo no cumple las verificaciones
  por secciones, sus barras se juntan de 25 en 25 mm en la dirección que lo pide: solo las de la franja central (`band_spacing`) si
  es ella la que falta, y todas si no. Al llegar a 100 mm pasa a la barra siguiente, con al menos el acero de la malla de fondo.
- **Implementación:** `domain/footing/mesh.py` (`_band_shares`, `BarRow.outside_area`), `domain/footing/flexure.py` y
  `design/pile_cap/stm.py` (`bottom_mesh`).
- **Alcance:** las zapatas, los cabezales por secciones y los cabezales cuadrados no cambian.
- **Oráculo:** `tests/oracles/derive_pile_cap_band.py` (siete casos). Pruebas: `tests/test_pile_cap_stm_band.py`.
- **Medición:** en las candidatas de NSR-10 con dos filas desplazadas, h = 1200, desaparece el FAIL de la franja central; quedan los de
  las bielas y el anclaje.
- **Diseño que cambia:** `diseno_cabezal_stm` de ACI elige ahora un cabezal de tres pilotes (2000 × 1840 × 1200) que cumple todo y que el
  error descartaba; antes, cuatro pilotes (2000 × 2000 × 1200). El concreto baja de 4.80 a 3.19 m³ y el acero, de 360.4 a 271.7 kg. El
  de NSR-10 no cambia.

### D-218: STM del cabezal, siempre un modelo por escenario

- **Fecha:** 2026-12-24
- **Decisión del usuario:** se quita de los cabezales el modelo único para todas las combinaciones (`combinations = "joint"`, D-187).
  En las regiones 2D se mantiene.
- **Razón:** con momento, el modelo único propone de 16 a unas 45 franjas en hasta 26 niveles, que no se pueden construir (D-216). Con
  un modelo por escenario (D-202) son de 6 a 9 en estos ejemplos.
- **Entrada:** `stm.combinations` se puede omitir; solo admite `scenarios`. `joint` da un error que lo explica. Ya no hace falta
  declararlo en el cabezal ni en el diseño (ajusta D-202 y D-209).
- **Ejemplos:** `cabezal_stm` se retira porque repite `cabezal_stm_escenarios`; `cabezal_stm_tres_pilotes` pasa a `scenarios`.
- **Medición:**

  | Caso | Franjas, antes → ahora | Acero (kg), antes → ahora |
  | --- | --- | --- |
  | `cabezal_stm_tres_pilotes`, ACI | 36 → 8 | 601.4 → 370.1 |
  | `cabezal_stm_tres_pilotes`, NSR-10 | 38 → 8 | 632.5 → 370.1 |
  | Dos pilotes, h = 900, ACI (oráculo de costo de D-209) | — → 6 | 413.3 → 252.2 |

  Siguen en FAIL por el anclaje y el ángulo (y las bielas en NSR-10) en el caso en que la columna tira del cabezal. Desaparecen los FAIL de
  cabida.
- **Oráculo (cambio registrado, aprobado por el usuario, 2026-12-24):** `derived_pile_cap_stm_cost.json` (D-209), por esta decisión y
  D-217. El acero baja de 413.34 a 252.18 kg y el costo, de 22 292 718.43 a 21 586 038.89. Sigue en FAIL.
- **Huellas (cambio registrado, aprobado por el usuario, 2026-12-24):** se quitan las de `cabezal_stm` y cambian las de
  `cabezal_stm_tres_pilotes` en los dos perfiles y, por D-217, la de `diseno_cabezal_stm` de ACI. Las demás no cambian.
- **Suite completa:** 2980 pasan y solo fallaban las tres huellas y el oráculo de arriba antes de actualizarlos; pasan también las diez
  pruebas lentas. `test_row_e_with_the_whole_layer_search` baja de 55 a 5.6 minutos.
- **Diseños con sismo completo:** los dos `diseno_cabezal_stm_sismo` eligen el mismo cabezal (2 × 2, h = 1200 en ACI y 1500 en NSR-10).
- **Pruebas:** las que usaban el modelo único revisan ahora el modelo de cada escenario, con los mismos criterios.

### D-219: regiones de bielas y tirantes en 2D, el programa propone la malla distribuida

- **Fecha:** 2026-12-24
- **Decisión del usuario:** en el STM no hay verificación de un refuerzo dado: el programa propone todo el refuerzo. Solo faltaba la
  malla distribuida de las regiones 2D, que se declaraba.
- **Propuesta:** malla ortogonal a 0° y 90°, igual en las dos direcciones:
  - cumple el refuerzo distribuido del perfil para una biela en cualquier dirección: ACI Tabla 23.5.1(a), ρ ≥ 0.0025; NSR-10
    C-A.3.3.1, Σ ρi·sen αi ≥ 0.003 con α = 0, o sea ρ ≥ 0.003 en cada una;
  - un plano por cara lateral (ACI 23.5.2(d), NSR-10 C.11.7.4) y planos interiores si quedan a más de 600 mm (ACI 23.5.2(e));
  - separación de 100 a 300 mm (ACI 23.5.2(b); NSR-10 C.11.7.4), de 25 en 25;
  - la de menor acero entre `reinforcement.mesh_bars` (`#3`, `#4` y `#5` por omisión).
- **NSR-10:** C-A.3.3 solo exige la malla para usar βs = 0.75. Se propone siempre: las bielas interiores pasan de 0.60λ a 0.75. El
  máximo de d/5 de C.11.7.4 es de vigas de gran altura y no se aplica a una región cualquiera; quien la use como tal lo revisa.
- **No se propone** si el usuario declara `mesh` (prevalece, como las demás anulaciones), si declara `restraint` (ACI 23.5.3 no la
  exige) o en NSR-10 con f'c > 40 MPa, donde C-A.3.3.1 no aplica.
- **Salida:** `proposed_mesh` en `resultado.json`, un párrafo en la memoria y las barras en la cartilla y los planos (D-196).
- **Implementación:** `design/strut_and_tie/mesh.py` (`propose_mesh`), antes del modelo, así vale para todos los escenarios.
- **Oráculo:** `tests/oracles/derive_stm_mesh.py` (doce casos). Pruebas: `tests/test_stm_mesh.py`.
- **Huellas:** ninguna cambia por esto: los ejemplos congelados declaran su malla.

### D-220: cierre del módulo STM: anclaje como está y lo que queda fuera

- **Fecha:** 2026-12-24
- **Decisión del usuario:** el anclaje de los tirantes queda como está: gancho estándar con la longitud de desarrollo completa, medida
  desde la zona nodal extendida (ACI 23.8.5, D-203, D-213). Es un límite conocido.
- **Alternativas estudiadas:**
  - Reducir ℓdh por exceso de acero: ACI 25.4.10.2(d) no lo permite en ganchos y NSR-10 C.12.5.3(d), solo en DMI; el mínimo de
    8db o 150 mm tampoco cabe en los nudos que fallan.
  - Medir el anclaje de las barras de la columna donde la biela diagonal cruza el tirante (TxDOT 0-6953-1, 2021): menos conservador y
    no está en ACI ni en NSR-10.
  - Quitar el acero vertical sobre los pilotes comprimidos: no hizo cumplir ninguna de cinco candidatas.
- **Medición:** en las siete candidatas descartadas con el anclaje como verificación que gobierna, nunca era lo único que fallaba. El ahorro máximo posible sería
  de un 1.4 % del costo.
- **Fuera del alcance del módulo (pasan a «Diferido» en la hoja de ruta):** el criterio de TxDOT, la generación de combinaciones desde cargas
  base (F5c) y el costo de las regiones 2D (D-211).
- **Límites conocidos, sin más desarrollo por ahora:** cruces por ancho entre bielas, ángulos menores de 25° por geometría, interferencia en
  planta entre las barras verticales y las franjas, y el tiempo del diseño con el sismo completo (D-203, D-204, D-213, D-214). Los que se
  verifican dan FAIL; la interferencia en planta no se verifica y la memoria lo dice (desde D-221 se acomoda y se verifica).

### D-221: el STM acomoda en planta todo el refuerzo que propone

- **Fecha:** 2026-12-24
- **Decisión del usuario:** el programa propone todo el refuerzo del STM y también tiene que acomodarlo: ninguna barra ocupa el sitio de
  otra. Reemplaza el límite de D-213 y D-220 («la interferencia en planta no se verifica»).
- **Lo medido antes:** en los ocho cabezales congelados con STM, las patas de los ganchos bajo la columna se cruzaban en el mismo nivel
  (de 28 a 42 parejas) y, en los seis con barras en el pilote, una o dos franjas no cabían entre ellas; en las regiones 2D, el tirante
  ocupaba 157 mm de los 149 que deja la malla.
- **Una sola posición en planta** por barra vertical, que leen el diseño, las verificaciones y los planos
  (`domain/footing/verticals.py`): las de la columna, una en cada esquina y las demás parejas por los lados (hipótesis: su reparto es del
  diseño de la columna); los pasadores, en los huecos entre ellas.
- **Patas de los ganchos bajo la columna (elección del usuario):** hacia adentro y en dos niveles. Las que van a lo largo de x, con las de
  las esquinas, sobre la pila inferior; las de y, un diámetro más arriba (`rise`). Dos opuestas pasan una al lado de la otra con un giro
  φ, sen φ = db/(2L). Los anclajes de todas se miden desde el nivel más alto (`seat`), del lado de la seguridad, y todas se cortan a la
  longitud de las del nivel inferior.
- **Barras del pilote:** a `pile.cover` más el refuerzo transversal más db/2. El recubrimiento es opcional (elección del usuario); sin él,
  75 mm, el de concreto contra el suelo: ACI Tabla 20.5.1.3.4 y NSR-10 C.7.7.1(a). Una franja cabe solo si cabe con cualquier giro de la
  canasta del pilote circular (elección del usuario), en cada pilote por separado; en obra las barras se corren dentro de la franja.
- **Cómo se acomoda:** las barras de cada franja se corren lo menos posible; si no caben, otro diámetro o más capas (D-197); las franjas
  que se montan en planta van en niveles distintos, aunque sus ejes no se crucen; la malla superior se corre entera por filas y, si no
  basta, se cierra de 25 en 25 mm.
- **Verificación:** «Barras: choque en planta». Si nada cabe, FAIL con el motivo. Las barras que se cruzan se pueden tocar.
- **Regiones 2D:** el ancho útil del tirante descuenta los planos de la malla de las caras (una barra de cada capa por cara) y las barras
  caben entre los planos interiores. «Gancho: cabida de la pata» revisa la pata dentro del canto; si no cabe, se elige otro extremo.
- **Límites conocidos:** no se revisan las patas de la columna contra las barras de un pilote que quede bajo ella, los pilotes mal
  ubicados, la malla de fondo sobre los pilotes (se corre en obra) ni dos tirantes 2D que se cruzan a lo ancho del espesor.
- **Efecto en los ejemplos congelados:** los que cumplían siguen cumpliendo y los que no, siguen sin cumplir.

  | Ejemplo | Antes | Ahora |
  | --- | --- | --- |
  | `diseno_cabezal_stm` (los dos perfiles) | cumple | cumple, con el mismo armado y el segundo nivel de ganchos |
  | `cabezal_stm_sismo`, ACI | cumple, franjas de 136 kg | cumple, 179 kg (#6 → #9: menos barras entre las del pilote); malla #7 a 125 → #6 a 100 |
  | `cabezal_stm_sismo`, NSR-10 | cumple, 136 kg | cumple, 203 kg; igual cambio de malla |
  | `cabezal_stm_tres_pilotes` (los dos) | no cumple, 142 kg | no cumple, 195 kg: las franjas principales en dos capas |
  | `cabezal_stm_escenarios` (los dos) | no cumple, 490 kg | no cumple, 740 kg, y una franja no cabe (5 por capa y entran 2) |
  | Regiones 2D (las cuatro) | cumplen, tirante de 3 #6 | cumplen, 2 #8 |

- **Dos casos que dejan de cumplir**, los dos porque entre las 6 #6 declaradas de un pilote de 400 entran como máximo 3 #9 por capa, las
  franjas pasan a dos capas y los ganchos de la columna suben unos 100 mm:
  - ACI, columna de 700 con 8 #10 y h = 1200: cumple desde h = 1300, o con 1200 sin barras declaradas en el pilote;
  - NSR-10, la misma columna con 12 #8 y 14 #5 y h = 1350: cumple desde h = 1400.
- **Pruebas que cambian de datos, no de criterio:** esas dos pasan a h = 1300 y 1400 (y la pareja en ACI, a 1500, para seguir viendo la
  capa por encima de su mínimo); la de las barras que suben hasta los nudos (D-216), de h = 1200 a 1300, porque con 1200 las pasadas ya
  no oscilan; la de los tirantes 2D en dos capas, de 200 a 230 mm de espesor. Las que miden el anclaje de los ganchos lo hacen desde el
  nivel más alto.
- **Implementación:** `mechanics/bar_placing.py`, `domain/footing/verticals.py`, `domain/footing/bands.py`, `domain/pile_cap/placing.py`,
  `domain/strut_and_tie/ends.py`. El plano de franjas muestra cada barra en su sitio y las verticales que la cruzan.
- **Oráculo:** `tests/oracles/derive_bar_placing.py`. Pruebas: `tests/test_bar_placing.py` y `tests/test_pile_cap_stm_placing.py`.

### D-222: cada barra de una franja del STM, con su largo dentro del recubrimiento

- **Fecha:** 2026-12-24
- **Problema (desde D-201):** todas las barras de una franja se cortaban con el largo de su eje. En las diagonales, las exteriores pasaban
  hasta 222 mm del límite del recubrimiento, unos 145 mm por fuera de la cara del concreto, y el anclaje se medía en el eje. Lo mostró el
  plano de D-221, que dibuja cada barra.
- **Decisión del usuario:** cada barra se corta con su propio largo, dentro del recubrimiento, y el anclaje de la franja se revisa con la
  más corta. La alternativa era cortarlas todas al largo de la más corta (una sola marca, pero las centrales no llegan a la esquina).
- **Extremo de cada barra:** hasta donde sus dos esquinas quedan al recubrimiento de los lados del contorno, sin pasar del extremo del eje
  de la franja. Antes el recubrimiento se medía a lo largo del eje: en una diagonal de 45° dejaba 53 mm en lugar de 75.
- **Anclaje:** al largo disponible en el eje se le resta, en cada extremo, lo que termina antes la barra más corta. En un contorno convexo
  es siempre una de las exteriores. Del lado de la seguridad: no se cuenta con que la zona nodal también es más corta en ese borde.
- **Elección de las barras:** el largo que necesita cada diámetro y extremo incluye ese recorte (el mayor de los dos extremos).
- **Cartilla y planos:** una corrida por cada largo, «franja inferior 1 (1)», «(2)»…
- **Efecto en los ejemplos congelados:** ninguno cambia de armado ni de estado; cambian los largos de corte y la capacidad del anclaje. El
  caso más justo de los que cumplen: unos 528 mm disponibles contra 441.
- **Límite conocido:** al correr en obra una barra para pasar entre las del pilote, su extremo puede acercarse a la cara lo mismo que se
  corre.
- **Implementación:** `domain/footing/bands.py` (la única fuente del sitio y del largo de cada barra de una franja) y `TieBars.cuts`.
- **Oráculo:** `tests/oracles/derive_band_ends.py` (seis casos). Pruebas: `tests/test_pile_cap_stm_ends.py`.

### D-223: las franjas del STM, en sus propias vistas del plano del cabezal

- **Fecha:** 2026-12-24
- **Pedido del usuario:** los planos se veían muy cargados; separar en otras vistas.
- **Plantas del refuerzo inferior y superior:** solo la malla, como en el cabezal por secciones.
- **Plantas de franjas:** una por cara (inferior, intermedia y superior). Si una cara tiene más de cuatro franjas y las hay rectas y
  oblicuas, dos. Cada barra de una capa en su sitio y con su largo (D-221, D-222); el código de la franja (I1, M1, S1…) en un círculo
  fuera del contorno, con llamada a su eje; las cotas de los ejes de las rectas a los bordes, y las barras verticales que las cruzan.
- **Cuadro de franjas:** una fila por cada largo: barras, capas, ancho, cota sobre la cara inferior, largo de corte y marca.
- **Cortes:** cada franja como un punto (o una línea, si es paralela al corte) con su código, en una fila sin que se monten: las inferiores y
  las intermedias, debajo de los pilotes; las superiores, encima de los demás rótulos. Antes llevaban el rótulo completo.
- **Alcance:** solo dibujo. No cambia el cálculo, la cartilla ni los planos de los cabezales por secciones.
- **Límite conocido:** en los cabezales con esquinas recortadas, la malla sigue con un rótulo por cada largo en los cortes (D-167).
- **Implementación:** `domain/pile_cap/bands_drawing.py`. Pruebas: `tests/test_pile_cap_stm_drawing.py`.

### D-224: el armado del STM del cabezal va de pilote a pilote, y la malla ayuda solo si hace falta

- **Fecha:** 2026-12-24. **Corrige D-201** (tirantes horizontales en cualquier dirección).
- **Problema:** en el cabezal de tres pilotes con sismo salían franjas torcidas entre las barras de la columna y los pilotes, que nadie
  construiría. El modelo de menor volumen pone tirantes entre dos puntos cualesquiera, y cada escenario los suyos.
- **Decisión del usuario:** nada de reglas artificiales; criterios mecánicos reales y de la práctica. Primero se fija el armado que se
  construye y el modelo busca el flujo de fuerzas en él: el eje del refuerzo es el del tirante (ACI 23.8.1, NSR-10 C-A.4.2).
- **Tirantes de las caras inferior y superior:**
  1. solo en las franjas, las líneas de pilote a pilote (cualquier par), del ancho del pilote;
  2. si así no hay equilibrio en un escenario, también en la malla, en x o en y, con un desvío de hasta `chain_angle` (5°). Es el caso
     del cabezal de dos pilotes: la columna es más ancha que la línea de pilotes y el empuje a lo ancho lo toman las barras transversales.
- **Sin cambio:** la capa intermedia en x y en y (D-210) y los tirantes verticales (D-201, D-213).
- **La malla como tirante:** lo arman las barras de su dirección que caen en wt = 2·(h − d) (D-185; las barras del ancho del tirante,
  MNL-17 E5, Step 7). La barra que comparten dos tirantes del mismo escenario que se solapan lleva la suma. Si la malla queda Δ más
  adentro que los nudos, Ats,req crece z/(z − Δ); con un desvío θ, 1/cos²θ. Si no alcanza, la malla se hace más densa (D-217).
- **Optimización geométrica:** los nudos de las capas de acero no se mueven: sus tirantes van por la línea de las barras.
- **Descartado, medido:** ponderar el acero por su energía de deformación (con cargas y reacciones fijas da el mismo modelo) y la malla
  como tirante desde el principio (en tres pilotes tomaba de 1 a 28 mm², con más anclajes que no cumplen; en `escenarios` subía a #10 a
  100 mm sin arreglar nada).
- **Efecto** (franjas y su acero):

  | Ejemplo | Antes | Ahora | Estado |
  |---|---|---|---|
  | `cabezal_stm_tres_pilotes` | 8, 193 kg | 6, 182 kg | FAIL, igual |
  | `cabezal_stm_escenarios` | 13, 740 kg | 6, 562 kg | FAIL, igual |
  | `cabezal_stm_sismo` | 10 (ACI) y 14 (NSR) | las mismas | PASS, igual |
  | `diseno_cabezal_stm` | 3 (ACI) y 5 (NSR) | las mismas | PASS, igual |

- **Límite conocido:** no se revisa que las barras de la malla de un tirante queden simétricas respecto a su eje.
- **Implementación:** `steel_lines` y `mesh_steel` en `mechanics/stm/layout.py`, `solve_layout` en `domain/pile_cap/stm.py` y
  `design/pile_cap/mesh_ties.py`. Oráculo a mano: `tests/oracles/derive_stm_steel_lines.py`. Pruebas: `tests/test_stm_steel_lines.py` y
  `tests/test_pile_cap_stm_lines.py`.

### D-225: el pilote en tracción y los tirantes del STM, solo hasta donde sus barras se anclan

- **Fecha:** 2026-12-24. Completa D-210 y D-224 y atiende los límites de D-220 sobre ángulos y bielas superpuestas.
- **Problema:** en el cabezal de tres pilotes con sismo un pilote tira. El modelo llevaba esa tracción por las barras del pilote hasta los
  nudos superiores, pero ellas terminan bajo la pila superior y ahí no se anclan: ninguna altura cumplía. Con cuatro pilotes, el mismo
  defecto en fuerzas pequeñas hacía que solo cumpliera la columna de 700.
- **Decisión del usuario:** dejar el STM terminado con criterios mecánicos reales (D-224). Un tirante termina donde sus barras se
  desarrollan (ACI 23.8.2, NSR-10 C-A.4.3); el modelo se busca con esa condición, en vez de encontrarla después como falla.
- **1. Barras del pilote:**
  - hacia abajo siguen en el pilote: su largo ahí es diseño del pilote y no se revisa en el cabezal;
  - hacia arriba, si en los nudos superiores no se anclan, sus tirantes llegan solo hasta la cota donde terminan menos ℓdh, sin contar la
    zona nodal extendida (conservador, como D-210). La cota puede bajar entre pasadas, nunca subir;
  - si un pilote queda en tracción, a esa cota va una **capa de franjas de pilote a pilote** (cara `pilotes`, código T), del ancho del
    pilote, con su centroide ponderado en la cota. Los pilotes que no tiran solo llevan el tope.
- **2. Capa intermedia (D-210):** en cada fila, los nudos llegan hasta donde la barra permitida que menos largo pide, con su mejor
  extremo, todavía se ancla antes del recubrimiento.
- **3. Bielas que no se pueden verificar:** la optimización no conoce el ángulo mínimo de 25° entre biela y tirante (ACI 23.2.7, NSR-10
  C-A.2.5) ni que dos bielas no ocupan el mismo sitio. Donde pasa, el modelo se repite sin esas bielas, hasta 4 veces y con un volumen de
  hasta 1.1 veces el mínimo; queda el que menos casos deja. El 1.1 separa lo medido: los arreglos naturales cuestan hasta un 15 % y los
  degenerados, con decenas de bielas, más del 60 %.
- **4. Barras superpuestas:** dos barras colineales del modelo que se superponen son una sola pieza, con la suma de sus fuerzas en el
  tramo común. Antes salían dos franjas iguales, una sobre otra. Vale también en las regiones 2D, que no cambian.
- **Dos capas a la misma altura:** FAIL («Tirante: franja»): aumentar h.
- **Efecto:**

  | Cabezal | Antes | Ahora |
  | --- | --- | --- |
  | Tres pilotes, ACI | no cumplía con ninguna altura | cumple desde h = 1200 |
  | Tres pilotes, NSR-10 | no cumplía con ninguna altura | cumple desde h = 1300 (con menos no resisten las bielas) |
  | Cuatro pilotes, ACI, columna de 600 y 800, h = 1200 | no cumplía | cumple |
  | Cuatro pilotes, ACI, columna de 700 con 8 #10, h = 1200 (perdido en D-221) | no cumplía | cumple |
  | Cuatro pilotes, NSR-10, columna de 700 con 14 #5, h = 1350 (perdido en D-221) | no cumplía | cumple |
  | `cabezal_stm_sismo` (los dos) | cumple | cumple |
  | `cabezal_stm_tres_pilotes` (h = 1000) y `cabezal_stm_escenarios` (h = 900) | no cumplen | no cumplen: son muy bajos |

- **Pruebas:** las dos que D-221 pasó a h = 1300 y 1400 vuelven a sus datos (1200 y 1350). El caso en que la capa intermedia sube sobre su
  mínimo ahora es la columna de 800 en NSR-10 con h = 1500.
- **Límites conocidos:** si la reparación no logra un modelo sin esos casos, la verificación da FAIL. La capa de los pilotes no se declara.
- **Implementación:** `vertical_steel_ceilings` y `strut_cuts` en `mechanics/stm/layout.py`, `split_overlaps` en `simplify.py`,
  `anchored_span` en `design/pile_cap/stm.py`, `layer_levels` en `domain/footing/bands.py` y `_anchored`, `_solve_open` y `_faults` en
  `domain/pile_cap/stm.py`. Oráculo a mano: `tests/oracles/derive_stm_pile_tension.py`. Pruebas: `tests/test_pile_cap_pile_tension.py`.

### D-226: el sismo amplificado por Ωo en las bielas y tirantes, la malla 3D y los archivos congelados del cierre del STM

- **Fecha:** 2026-12-24. Decisión del usuario; cierra los pendientes del STM.
- **1. Sistema sismorresistente (ACI 23.11, SDC D a F: nivel `special`):**
  - **Norma:** 23.11.1 exige (a) el Capítulo 18 y (b) 23.11.2 a 23.11.5, salvo que el sismo E del elemento se multiplique por
    Ωo ≥ 2.5, o por uno menor justificado con un análisis detallado.
  - **Decisión:** el usuario declara el Ωo que **ya multiplica** al sismo en las cargas: `seismic.overstrength`, con `factor` y
    `justification`. El programa no amplifica nada (D-003). Vale para todos los elementos con bielas y tirantes del proyecto.
  - **Estados con `special`:**

    | Ωo declarado | STM |
    | --- | --- |
    | ninguno | BLOCKED: 23.11.2 a 23.11.5 no están implementados |
    | ≥ 2.5 | se verifica como en los demás niveles |
    | < 2.5 con `justification` | se verifica como en los demás niveles |
    | < 2.5 sin `justification` | INCOMPLETE |

  - El Capítulo 18 sigue aplicando y no se verifica: lo dicen el resultado y la memoria.
  - NSR-10 C-A no tiene requisitos sísmicos para las bielas y tirantes: declarar el campo en ese perfil es un error de entrada.
  - Sin Ωo, el cabezal se detiene antes de buscar el modelo.
- **2. Malla distribuida 3D (ACI 23.5):** queda como límite conocido. Solo hace falta si el borde está muy cerca de una biela interior
  (no se cumple 23.5.3(b)); el mensaje pide ampliar el elemento.
- **3. Archivos congelados (cambio registrado, por D-221 a D-226):**
  - `cabezal_stm_tres_pilotes`: h de 1000 a 1350 en los dos perfiles, para que cumpla. La copia de iterar no se toca.
  - `cabezal_stm_escenarios` sigue con h = 900, como ejemplo de un cabezal que no cumple.
  - `derived_pile_cap_stm_cost.json`: el armado de la candidata es otro (D-221 a D-225); el acero pasa de 252.18 a 377.91 kg y el costo, de
    21 586 039 a 22 137 347.
  - Huellas: cambian las 12 con STM: el armado, sus planos, la cartilla y las limitaciones de la memoria. En `diseno_cabezal_stm`, además, el
    diseño elegido. Cumplen todas menos las dos de `cabezal_stm_escenarios`. Las otras 90 no cambian.
- **Pruebas:** `tests/test_stm_overstrength.py`. Con Ωo, los números son iguales a los del nivel ordinario.

### D-227: planos del cabezal con el STM, menos cargados

- **Fecha:** 2026-12-24. Decisión del usuario: «los dibujos están muy densos», «me refería a los planos de los cabezales con stm».
  Completa D-223. Las zapatas y los cabezales por secciones se dibujan como antes.
- **Problema:** con esquinas recortadas, cada barra de la malla tiene su largo y su marca, y salía un rótulo por barra: 17 en la malla
  inferior del cabezal de tres pilotes. En los cortes, los códigos de las franjas, los rótulos de la malla y las cotas de los pilotes se
  cruzaban.
- **Barras de largo variable:** las barras seguidas de una malla, cada una con otro largo, son una sola zona. Tres o más seguidas del
  mismo largo son una zona propia. El rótulo da la cantidad, la barra, la separación, los dos largos y el tramo de marcas:
  `10#6 C/.10 L=1.38 a 2.53 (CP3-02 a 11)`. El largo de cada marca está en la cartilla, que no cambia; tampoco el `.dli`.
- **Plantas de las mallas:** se dibujan la barra más corta y la más larga de la zona. Los rótulos van afuera, con una llamada a su
  barra. Salen las cotas que ya están en otra vista: las de las patas (cortes y cartilla) y las de la columna (geometría). Una zona de
  una sola barra va sin línea de distribución.
- **Cortes X-X e Y-Y:** solo las mallas y las barras de la columna, con un rótulo por zona. Salen las cadenas de los pilotes, de las
  zonas y de las caras de la columna, que están en las plantas.
- **Cortes de las franjas** (`corte_franjas_x` y `corte_franjas_y`): nuevos. Cada barra que cruza el plano, en su sitio y en su capa
  (antes, un punto por franja), con el código de su franja al lado, sin llamadas, y las cotas de la capa más baja de cada cara.
- **DXF:** cada L sigue ligada a la polilínea de su marca, la de la barra más corta y la de la más larga.
- **Huellas (aprobadas por el usuario):** los ocho cabezales con el STM (`cabezal_stm_escenarios`, `cabezal_stm_sismo`,
  `cabezal_stm_tres_pilotes` y `diseno_cabezal_stm`, en los dos perfiles) cambian solo en el dibujo y, en la memoria, en la lista de
  figuras. No cambian el cálculo, el refuerzo ni la cartilla.
- **Pruebas:** `tests/test_drawing_zones.py` y `tests/test_pile_cap_stm_drawing.py`; las de los cortes de D-223 pasan a los cortes nuevos.

### D-228: costo de las regiones 2D y qué pasa con los demás diferidos del STM

- **Fecha:** 2026-12-24. Decisión del usuario sobre los seis diferidos de D-220 y D-226: implementar uno, desechar cuatro y dejar uno.
- **Implementado, el costo de las regiones 2D** (aplazado en D-211):
  - `stm_prices` en el proyecto, opcional, con los mismos precios de los diseños: concreto por m³ según f'c y acero por kg.
  - Costo = concreto · precio + acero de la cartilla · precio, de una unidad y de las N (D-159), con el acero sin redondear. No
    incluye formaleta, mano de obra ni placas. Es informativo: no cambia el modelo ni el refuerzo.
  - Exige `stm_regions`, `detailing` y el precio del f'c del proyecto; si falta algo, error de entrada. Sin `stm_prices`, todo sale como
    antes, y las huellas no cambian.
- **Desechados (no se implementan):**
  - ACI 23.11.2 a 23.11.5: con `special`, la única vía sigue siendo Ωo declarado (D-226); sin él, BLOCKED.
  - El anclaje de las barras verticales con TxDOT 0-6953-1: queda el anclaje de D-220.
  - El despiece de mallas con ángulos distintos de 0° y 90°: queda el aviso. El programa propone la malla a 0° y 90° (D-219).
  - Las combinaciones desde cargas base (F5c): van contra la regla «no se generan combinaciones».
- **Quedó diferida la malla distribuida 3D** (ACI 23.5, D-226); se hizo el mismo día en D-229.
- **Oráculo y pruebas:** `tests/oracles/derive_stm_cost.py` y `tests/test_stm_cost.py`.

### D-229: malla distribuida de las caras laterales en los cabezales con los pilotes en una fila

- **Fecha:** 2026-12-24. El usuario pide implementar el último diferido del STM (D-226, D-228).
- **Cuándo va:** solo en ACI, en un cabezal rectangular con todos los pilotes y las columnas en una fila paralela a x o a y. Trabaja como
  una viga de gran altura: el modelo está en el plano vertical de la fila. El programa repite el STM con la malla en dos casos:
  - una biela interior no está restringida a los lados (23.5.3(b)): la malla es obligatoria (23.5.1);
  - no cumple el límite de 23.4.4 sin ella: la malla queda solo si con λs = 1 cumple.
- **En otro arreglo de pilotes** no hay caras laterales paralelas al modelo: sigue BLOCKED con el aviso de ampliar el cabezal.
  NSR-10 no exige la malla (C-A.3.3 solo la pide para βs = 0.75): ahí no cambia nada.
- **Cuál malla:** la de menor acero que cumple la Tabla 23.5.1(a) (ρ ≥ 0.0025 en cada dirección, en todo el ancho) y 23.5.2 (separación
  ≤ 300 mm, planos cerca de cada cara y a no más de 600 mm) y que se puede acomodar. Es la misma búsqueda de las regiones 2D (D-219).
  El usuario no la declara.
- **Qué cambia con ella:** las bielas interiores van con la fila (d) de la Tabla 23.4.3(a) (βs = 0.75) y 23.4.4 con λs = 1
  (23.4.4.1(a)). ACI exige 23.4.4 solo a la fila (e); el programa lo mantiene siempre, del lado de la seguridad (D-200).
- **Corrección de 23.5.3(b) (aprobada por el usuario):** la holgura a cada lado de la biela se mide en la horizontal perpendicular al plano vertical de la biela,
  porque los lados son los paralelos a ese plano (R23.5.1). Antes se medía en cualquier dirección perpendicular al eje, y contaban las
  caras de arriba y de abajo.
- **Dónde va cada barra** (criterio del módulo, `domain/pile_cap/side_mesh.py`, fuente única de la verificación, la cartilla, el `.dli`,
  la memoria y el plano):
  - las horizontales, por dentro de las patas de las barras transversales, de extremo a extremo;
  - las verticales, pegadas a ellas por dentro, de encima de la pila inferior a debajo de la superior;
  - unas y otras se corren lo justo para pasar al lado de las barras de la columna y de las capas intermedias;
  - gancho estándar en los dos extremos (23.5.2(a)): de 90° o, si dos planos vecinos no dejan espacio, de 180°.

  «Malla lateral: acomodo» revisa que quepan; si no, FAIL. Las barras del pilote se libran en obra, como con las franjas (D-221).
- **Desarrollo de la malla inferior con el STM (los dos perfiles):** en la dirección en que ningún caso la tracciona no se revisa: solo se
  desarrolla la tracción calculada (ACI 25.4.1.1, NSR-10 C.12.1.1). Es la malla transversal de los pilotes en una fila. Antes daba FAIL y
  ningún cabezal de dos pilotes cumplía completo.
- **Planos:** dos vistas propias, `malla_lateral` (una cara) y `corte_malla_lateral`, con la presentación de D-158, D-166 y D-227. El
  usuario pide guiarlas por el DXF de cabezales de referencia, que no está en este PC, y aplaza esa revisión hasta tenerlo.
- **Medición (72 cabezales de dos pilotes, ACI):** 11 pasan de FAIL o BLOCKED a PASS y ninguno empeora.
- **Límites que siguen:**
  - cabezales bajos que no cumplen 23.4.4 ni con λs = 1: necesitan más altura;
  - cabezales angostos en que la fila de la malla superior, que se corre completa (D-221), no pasa entre las barras de la columna;
  - columna más angosta que el cabezal: el peso del voladizo lateral da un momento negativo pequeño, y las barras superiores
    transversales, cortas, no lo desarrollan (el cabezal no puede ser de concreto simple, D-140).
- **Huellas (aprobadas por el usuario):** los ocho cabezales con el STM cambian en la memoria, en el texto de la limitación. `cabezal_stm_escenarios` de ACI cambia
  además en el resultado: «Refuerzo distribuido» pasa de BLOCKED a CUMPLE en sus cinco escenarios, por la corrección de 23.5.3(b); las
  bielas que daban «no restringida» estaban cerca de la cara de arriba o de la de abajo, no de una lateral. Ninguno lleva la malla ni
  cambia de armado, cartilla o dibujo.
- **Oráculo y pruebas:** `tests/oracles/derive_pile_cap_side_mesh.py` y `tests/test_pile_cap_side_mesh.py`.

## Consultas abiertas

### C-017: presión del suelo bajo una combinada trapezoidal o en planta T (fase B de D-163)

- **Pendiente:** Bellos y Bakas (2017) resuelven en forma cerrada solo la planta rectangular. El usuario pidió buscar si
  su formulación se extiende al trapecio y a la planta en T.
- **Lo encontrado:**
  - El planteamiento sí se generaliza. Base rígida, presión lineal p = p0 + gx·x + gy·y sin tracción y tres ecuaciones
    de equilibrio (∫p = P, ∫x·p = P·ex, ∫y·p = P·ey) sobre la parte del polígono en contacto. Bellos clasifica las
    regiones por cuáles esquinas quedan en contacto.
  - Trapecio con excentricidad solo a lo largo de la viga: el eje neutro es paralelo a los lados paralelos y la
    ecuación es un polinomio de grado 3 o 4, con solución cerrada.
  - Trapecio con excentricidad biaxial: más regiones que en el rectángulo (los lados no son ortogonales) y ecuaciones
    polinómicas acopladas. Algunas regiones piden raíces numéricas, como la región B de Bellos (D-053).
  - Planta en T: tiene ocho vértices y una esquina entrante, y el área en contacto puede no ser convexa. El número de
    casos crece mucho y una tabla cerrada por regiones no es práctica.
  - En la literatura hay soluciones para el trapecio con contacto total y aproximaciones con contacto parcial. No se
    encontró una solución cerrada completa para el trapecio biaxial ni para la planta en T.
- **Decisión del usuario (2026-11-22), la recomendación:** las mismas ecuaciones de Bellos (mismo modelo y mismas hipótesis) resueltas con
  Newton sobre las integrales exactas del polígono recortado (`mechanics/polygon.py`), y la forma cerrada de Bellos en
  el rectángulo. Oráculo: en un rectángulo, la solución numérica debe dar lo mismo que Bellos. En el trapecio
  uniaxial, contra la forma cerrada.

### C-016: páginas restantes de la fe de erratas del ACI 318-25 (SI)

- **Pendiente:** la fe de erratas tiene 17 páginas; en `references/Fe de erratas aci 318-25/` hay 6 imágenes. La descripción del documento menciona correcciones en "cálculos de resistencia a cortante" que no aparecen en ellas, y tampoco aparece 25.4.3.1 (D-066). Revisar las páginas restantes cuando estén disponibles.
