"""Nombres en palabras de todo lo que imprime la memoria (D-068); aquí no se calcula nada.

CHECKS: prefijo del nombre de una verificación → (capítulo, símbolo de la demanda, símbolo de la capacidad).
VALUES: nombre de un valor intermedio → (descripción, símbolo).
"""

STATUS_TEXT = {"PASS": "CUMPLE", "FAIL": "NO CUMPLE", "INCOMPLETE": "INCOMPLETO", "BLOCKED": "BLOQUEADO"}
PROFILE_NAMES = {"aci-318-25": "ACI CODE-318-25", "nsr-10": "NSR-10 Título C"}
UNITS = {"kN-m": "kN·m", "kN-m/m": "kN·m/m","mm4": "mm⁴", "mm3": "mm³", "mm2": "mm²", "mm2/mm": "mm²/mm", "mm2/m": "mm²/m",
         "kN/m2": "kN/m²", "kN/m3": "kN/m³", "m2": "m²", "m3": "m³", "m4": "m⁴", "deg": "°", "-": "–", "": "–"}
DECIMALS = {"kN·m": 1, "kN·m/m": 1, "kN": 1, "kPa": 1, "mm": 0, "mm⁴": 0, "mm³": 0, "mm²": 0, "mm²/m": 0, "mm²/mm": 3, "MPa": 2,
            "°": 2, "–": 4, "m²": 3, "m³": 3, "m⁴": 3, "kN/m²": 1, "kN/m³": 1}

# Orden de los prefijos: el primero que coincide gobierna (los más específicos van antes).
CHECKS: tuple[tuple[str, str, str, str], ...] = (
    ("Validacion de entrada", "requirements", "", ""),
    ("Flexion: resistencia", "flexure", "Mu", "φMn"),
    ("Flexion: deformacion neta", "requirements", "εt,min", "εt"),
    ("Flexion: acero minimo", "requirements", "As,min", "As"),
    ("Flexion: separacion por fisuracion", "requirements", "s", "s,máx"),
    ("Flexion: refuerzo superficial", "requirements", "s", "s,máx"),
    ("Viga alta: limite de seccion", "shear", "Vu", "φ0.83√f'c·bw·d"),
    ("Viga alta: refuerzo distribuido transversal", "requirements", "0.0025·bw", "Av/s"),
    ("Viga alta: refuerzo distribuido longitudinal", "requirements", "0.0025·bw·sd", "Aℓd"),
    ("Viga alta: separacion", "requirements", "s", "s,máx"),
    ("Viga alta: cortinas", "requirements", "s entre cortinas", "s,máx"),
    ("Aleta: flexion", "flexure", "Mu por metro", "φMn por metro"),
    ("Aleta: concreto simple", "flexure", "Mu por metro", "φMn por metro"),
    ("Aleta: cortante", "shear", "Vu por metro", "φVc por metro"),
    ("Aleta: deformacion neta", "requirements", "εt,min", "εt"),
    ("Aleta: acero minimo", "requirements", "As,min", "As"),
    ("Aleta: separacion", "requirements", "s", "s,máx"),
    ("Viga T: refuerzo del ala", "requirements", "", ""),
    ("Altura minima de la zarpa", "requirements", "h,mín", "h"),
    ("Cortante: interaccion", "shear", "", ""),
    ("Cortante V3: resistencia", "shear", "Vu3", "φVn3"),
    ("Cortante: resistencia", "shear", "Vu", "φVn"),
    ("Cortante V3: dimensiones", "shear", "Vu3", "φ(Vc + Vs,máx)"),
    ("Cortante: dimensiones", "shear", "Vu", "φ(Vc + Vs,máx)"),
    ("Cortante V3: refuerzo minimo", "requirements", "Av,min/s", "Av/s"),
    ("Cortante: refuerzo minimo", "requirements", "Av,min/s", "Av/s"),
    ("Cortante V3: separacion", "requirements", "s", "s,máx"),
    ("Cortante: separacion", "requirements", "s", "s,máx"),
    ("Torsion: umbral", "torsion", "", ""),
    ("Torsion: dimensiones", "torsion", "esfuerzo combinado", "límite"),
    ("Torsion: refuerzo transversal minimo", "requirements", "(Av + 2At)min/s", "(Av + 2At)/s"),
    ("Torsion: refuerzo transversal", "torsion", "(Av + 2At)/s requerido", "(Av + 2At)/s"),
    ("Torsion: refuerzo longitudinal", "torsion", "Aℓ requerido", "Aℓ"),
    ("Torsion: distribucion", "requirements", "", ""),
    ("Presion admisible del pilote: compresion", "geotechnical", "R", "f·Qa"),
    ("Presion admisible del pilote: traccion", "geotechnical", "T", "f·Qt"),
    ("Deslizamiento del pilote", "geotechnical", "H", "f·Qh"),
    ("Capacidad del grupo de pilotes", "geotechnical", "ΣR", "η·n·f·Qa"),
    ("Excentricidad en servicio", "geotechnical", "e", "e,máx"),
    ("Presion admisible", "geotechnical", "pmax", "qa"),
    ("Contacto con el suelo", "geotechnical", "fracción mínima", "fracción en contacto"),
    ("Deslizamiento", "geotechnical", "FS·V", "R"),
    ("Volcamiento", "geotechnical", "FS·Mo", "Mr"),
    ("Zapata: equilibrio", "geotechnical", "máx(|ex|/lx, |ey|/ly)", "1/2"),
    ("Zapata: verificacion estructural", "flexure", "", ""),
    ("Zapata combinada: verificacion estructural", "flexure", "", ""),
    ("Direccion principal: separacion", "requirements", "s", "s,máx"),
    ("Direccion secundaria: torsion de placa, cortante", "shear", "Vu = qy·1 m", "φVc por metro"),  # ∂mxy/∂x (D-119)
    ("Direccion secundaria: torsion de placa", "flexure", "Mu = |mxy|·1 m", "φMn por metro"),  # Wood-Armer (D-118)
    ("Direccion secundaria: acero minimo", "requirements", "As,min", "As"),
    ("Direccion secundaria: separacion", "requirements", "s", "s,máx"),
    ("Retraccion y temperatura: cuantia", "requirements", "ρ·h", "As inferior + superior"),
    ("Retraccion y temperatura: separacion", "requirements", "s", "s,máx"),
    ("Separacion minima", "requirements", "s libre,mín", "s libre"),
    ("Flexion malla", "flexure", "Mu", "φMn"),
    ("Flexion concreto simple", "flexure", "Mu", "φMn"),
    ("Deformacion neta de traccion malla", "requirements", "εt,min", "εt"),
    ("Acero minimo por punzonamiento", "requirements", "As,min", "As en bslab"),
    ("Transferencia de momento por flexion", "punching", "γf·Msc", "φMn en bslab"),
    ("Transferencia de momento: parte negativa", "punching", "γf·Msc", "φMn superior o simple en bslab"),
    ("Fuera de la franja central", "requirements", "(1 − γs)·As", "As fuera de la franja"),
    ("Acero minimo malla", "requirements", "As,min", "As"),
    ("Separacion maxima malla", "requirements", "s", "s,máx"),
    ("Franja central", "requirements", "γs·As", "As en la franja"),
    ("Altura minima", "requirements", "mínimo", "medido"),
    ("Pasadores: area minima", "requirements", "0.005·Ag", "As de pasadores"),
    ("Cortante en una direccion", "one_way", "Vu", "φVc"),
    ("Cortante en la cara de la columna (dos direcciones)", "punching", "Vu", "φ·vc·bs·d"),
    ("Cortante en la cara de la columna", "one_way", "Vu", "φ·vc·b·d"),
    ("Cortante de esquina del pilote", "one_way", "Vu", "φ·vc·b·d"),
    ("Punzonamiento", "punching", "vu", "φvc"),
    ("Pilotes: momento no resistido", "geotechnical", "M", "–"),
    # Bielas y tirantes (D-191, D-192): verificaciones con la geometría real.
    ("Bielas y tirantes", "requirements", "", ""),
    ("Biela: cabida", "strut_and_tie", "", ""),
    ("Tirante: cabida", "strut_and_tie", "", ""),
    ("Biela", "strut_and_tie", "Fus", "φFns"),
    ("Nudo", "strut_and_tie", "fu", "φfce"),
    ("Tirante: area", "strut_and_tie", "Ats,req", "Ats"),
    ("Tirante: anclaje", "development", "ℓd", "ℓanc"),
    ("Tirantes", "strut_and_tie", "", "Ats,req"),
    ("Angulo biela-tirante", "requirements", "θ,mín", "θ"),
    ("Refuerzo distribuido", "requirements", "ρ,mín", "ρ"),
    ("Cabezal: verificacion estructural", "flexure", "", ""),
    ("Cabezal: bielas y tirantes", "strut_and_tie", "", ""),  # D-200: el STM del cabezal
    ("Cabezal: aplastamiento en la columna", "bearing", "Pu", "φBn"),
    ("Cabezal: cortante de las bielas", "strut_and_tie", "Vu", "φ0.42·tanθ·λ·λs·√f'c·bw·d"),
    ("Tirante: franja", "strut_and_tie", "", ""),
    ("Gancho: cabida de la pata", "development", "pata", "espacio"),
    ("Barras: choque en planta", "development", "necesario", "disponible"),  # D-221
    ("Malla lateral: acomodo", "development", "necesario", "disponible"),  # D-229
    ("Cabezal:", "requirements", "mínimo", "declarado"),
    ("Desarrollo malla", "development", "ℓ requerida", "ℓ disponible"),
    ("Desarrollo barras", "development", "ℓ requerida", "ℓ disponible"),
    ("Desarrollo refuerzo band", "development", "ℓ requerida", "ℓ disponible"),
    ("Desarrollo band superior", "development", "ℓ requerida", "ℓ disponible"),
    ("Pasadores: anclaje", "development", "ℓdc", "espacio disponible"),
    ("Aplastamiento", "bearing", "Pu", "φBn"),
    ("Pasadores: compresion", "bearing", "As requerida", "As de pasadores"),
    # Muro de contención en voladizo (D-173), por franja de 1 m: pantalla, talón y puntera como losas en una dirección.
    ("Flexion pantalla", "flexure", "Mu", "φMn"),
    ("Flexion talon", "flexure", "Mu", "φMn"),
    ("Flexion puntera", "flexure", "Mu", "φMn"),
    ("Deformacion neta de traccion", "requirements", "εt,min", "εt"),
    ("Acero minimo", "requirements", "As,min", "As"),
    ("Separacion por agrietamiento", "requirements", "s", "s,máx"),
    ("Separacion", "requirements", "s", "s,máx"),
    ("Cortante pantalla", "one_way", "Vu", "φVc"),
    ("Cortante talon", "one_way", "Vu", "φVc"),
    ("Cortante puntera", "one_way", "Vu", "φVc"),
    ("Dimensiones de la seccion por cortante", "one_way", "Vu", "φ(Vc + 0.66√f'c·bw·d)"),
    ("Refuerzo horizontal", "requirements", "As,min por cara", "As por cara"),
    ("Refuerzo vertical cara exterior", "requirements", "As,min", "As"),
    ("Refuerzo longitudinal", "requirements", "As,min", "As"),
    ("Gancho de la corona", "requirements", "pata del gancho", "espacio entre recubrimientos máx"),  # D-175
    ("Gancho de la base", "requirements", "pata del gancho", "espacio entre recubrimientos máx"),  # D-207
    ("Cargas de la base", "geotechnical", "", ""),
    ("Empuje del relleno", "geotechnical", "", ""),
)

VALUES = {
    "phi": ("Factor de reducción de resistencia", "φ"),
    "Msc x": ("Momento transferido por cortante que varía a lo largo de X", "Msc,x"),
    "Msc": ("Momento transferido entre la columna y la zapata", "Msc"),
    "gamma f": ("Fracción del momento transferida por flexión", "γf"),
    "gamma f Msc": ("Momento transferido por flexión (para la viga de cimentación en su parte negativa)", "γf·Msc"),
    "As bslab": ("Acero inferior dentro de bslab", "As,bslab"),
    "para la viga": ("Momento que debe tomar la viga de cimentación", "M viga"),
    "Msc y": ("Momento transferido por cortante que varía a lo largo de Y", "Msc,y"),
    "Jc x": ("Propiedad Jc de la sección crítica (esfuerzo que varía a lo largo de X)", "Jc,x"),
    "Jc y": ("Propiedad Jc de la sección crítica (esfuerzo que varía a lo largo de Y)", "Jc,y"),
    "xc": ("Centroide del perímetro crítico en X", "xc"),
    "yc": ("Centroide del perímetro crítico en Y", "yc"),
    "cc": ("Recubrimiento libre a la cara en tracción o lateral", "cc"),
    "As,min": ("Acero mínimo", "As,min"),
    "As analisis": ("Acero requerido por análisis", "As,req"),
    "barras": ("Barras en la capa en tracción", "n"),
    "x": ("Posición de la sección", "x"),
    "Mn3": ("Momento nominal respecto del eje 3", "Mn3"),
    "Mn2": ("Momento nominal respecto del eje 2", "Mn2"),
    "Mn": ("Momento nominal", "Mn"),
    "theta": ("Inclinación del eje neutro", "θ"),
    "c": ("Profundidad del eje neutro", "c"),
    "et": ("Deformación neta de tracción", "εt"),
    "Vc": ("Resistencia del concreto a cortante", "Vc"),
    "Vs": ("Resistencia del refuerzo transversal", "Vs"),
    "d": ("Altura efectiva", "d"),
    "At/s": ("Refuerzo de torsión por rama y por unidad de longitud", "At/s"),
    "Av/s": ("Refuerzo de cortante por unidad de longitud", "Av/s"),
    "At/s rama exterior": ("Refuerzo de torsión en la rama exterior", "At/s ext"),
    "across": ("Separación entre ramas a lo ancho", "s ancho"),
    "across_max": ("Separación máxima entre ramas a lo ancho", "s ancho,máx"),
    "Vu2/phiVn2": ("Razón de cortante en la dirección 2", "Vu2/φVn2"),
    "Vu3/phiVn3": ("Razón de cortante en la dirección 3", "Vu3/φVn3"),
    "Tu": ("Momento torsional mayorado", "Tu"),
    "phi Tth": ("Umbral de torsión de diseño", "φTth"),
    "Aoh": ("Área encerrada por el eje del refuerzo transversal", "Aoh"),
    "ph": ("Perímetro del eje del refuerzo transversal", "ph"),
    "N": ("Resultante vertical sobre la base", "N"),
    "mu N": ("Fricción en la base (μ·N)", "μ·N"),
    "ca Ac": ("Adherencia sobre el área en contacto", "ca·Ac"),
    "Pp x": ("Empuje pasivo sobre la cara normal a X", "Pp,x"),
    "Pp y": ("Empuje pasivo sobre la cara normal a Y", "Pp,y"),
    "V": ("Fuerza horizontal en la dirección que gobierna", "V"),
    "R": ("Resistencia al deslizamiento (μ·N + ca·Ac + fp·Pp)", "R"),
    "Mo": ("Momento volcador respecto del borde", "Mo"),
    "Mr": ("Momento resistente respecto del borde (N·L/2)", "Mr"),
    "FS requerido": ("Factor de seguridad mínimo declarado", "FS,mín"),
    "qa": ("Presión admisible bruta sin aumento", "qa"),
    "p esquina -x-y": ("Presión en la esquina (−x, −y)", "p1"),
    "p esquina +x-y": ("Presión en la esquina (+x, −y)", "p2"),
    "p esquina +x+y": ("Presión en la esquina (+x, +y)", "p3"),
    "p esquina -x+y": ("Presión en la esquina (−x, +y)", "p4"),
    "factor sismo qa": ("Factor de aumento de qa con sismo (D-079)", "f"),
    "FS": ("Factor de seguridad obtenido", "FS"),
    "Mx base": ("Momento respecto de X en el centroide de la base", "Mx,base"),
    "My base": ("Momento respecto de Y en el centroide de la base", "My,base"),
    "ex": ("Excentricidad en X", "ex"),
    "ey": ("Excentricidad en Y", "ey"),
    "ex/lx": ("Excentricidad en X sobre el largo de la base", "|ex|/lx"),
    "ey/ly": ("Excentricidad en Y sobre el ancho de la base", "|ey|/ly"),
    "contacto": ("Fracción de la base en contacto", "Ac/A"),
    "A contacto": ("Área de la base en contacto con el suelo", "Ac"),
    "A minima": ("Área mínima en contacto (fracción mínima × A)", "Ac,mín"),
    "M flexion": ("Momento por flexión de la sección (sin la torsión de placa)", "M flexión"),
    "M torsion": ("Momento por la torsión de placa (Wood-Armer, D-118)", "M torsión"),
    "V flexion": ("Cortante por flexión de la sección: la carga neta hacia arriba entre la sección y el borde, con signo", "V flexión"),
    "V torsion": ("Cortante por la torsión de placa, (dT/dx)/B por el ancho, con signo (en la franja alivia un voladizo y "
                  "carga el otro, D-119, D-151)", "V torsión"),
    "mx": ("Momento flector por unidad de ancho de las barras x", "mx"),
    "my": ("Momento flector por unidad de ancho de las barras y", "my"),
    "mxy": ("Momento torsor de placa por unidad de ancho (T/B)", "mxy"),
    "mx* inf": ("Momento de diseño de Wood-Armer, barras x inferiores", "mx* inf"),
    "mx* sup": ("Momento de diseño de Wood-Armer, barras x superiores", "mx* sup"),
    "my* inf": ("Momento de diseño de Wood-Armer, barras y inferiores", "my* inf"),
    "my* sup": ("Momento de diseño de Wood-Armer, barras y superiores", "my* sup"),
    "excedente para la viga": ("Cortante que excede φVc, para el refuerzo transversal de la viga de cimentación", "Vu − φVc"),
    "As": ("Área de acero", "As"),
    "cuantia minima": ("Cuantía mínima", "ρmin"),
    "gamma s": ("Fracción del refuerzo en la franja central", "γs"),
    "h calculo": ("Espesor de cálculo del concreto simple (h − 50 mm contra el suelo)", "h"),
    "Sm": ("Módulo elástico de la sección", "Sm"),
    "psi e": ("Factor por recubrimiento de las barras", "ψe"),
    "psi cc": ("Factor por recubrimiento del gancho", "ψcc"),
    "As,req/As,sum": ("Razón As requerido / As suministrado", "As,req/As,sum"),
    "factor exceso": ("Factor por refuerzo en exceso aplicado", "factor exceso"),
    "Vu": ("Fuerza que atraviesa el perímetro crítico", "Vu"),
    "b0": ("Perímetro crítico", "b0"),
    "alpha s": ("Factor de ubicación de la columna", "αs"),
    "gamma v x": ("Fracción del momento transferida por cortante, a lo largo de x", "γv,x"),
    "gamma v y": ("Fracción del momento transferida por cortante, a lo largo de y", "γv,y"),
    "vuv": ("Esfuerzo de cortante sin transferencia de momento", "vuv"),
    "bslab": ("Ancho efectivo bslab (c + 1.5h a cada lado, sin pasar del borde)", "bslab"),
    "bslab sin recortar": ("Ancho c + 3h, antes de recortarlo con los bordes de la zapata", "c + 3h"),
    "A1": ("Área cargada", "A1"),
    "A2": ("Base del tronco de pirámide de apoyo", "A2"),
    "beta s": ("Coeficiente de biela", "βs"),
    "beta c": ("Factor de confinamiento de biela y nudo", "βc"),
    "fce": ("Resistencia efectiva a compresión del concreto", "fce"),
    "w req": ("Ancho requerido de la biela", "ws,req"),
    "R placa": ("Fuerza normal sobre la placa", "R"),
    "l req": ("Largo de placa requerido", "ℓb,req"),
    "theta min": ("Menor ángulo entre biela y tirante en el nudo", "θ"),
    "direccion": ("Dirección de la sección (0: x, 1: y)", "dir"),
    "tan theta": ("Tangente del ángulo de la diagonal proyectada con el tirante", "tanθ"),
    "lambda s": ("Factor de tamaño de 23.4.4.1", "λs"),
    "rho min": ("Cuantía mínima de refuerzo distribuido", "ρ,mín"),
    "alpha1 [deg]": ("Ángulo entre el refuerzo y la biela", "α1"),
    "indice": ("Índice del refuerzo que atraviesa el puntal, Σ(Asi/(bs·si))·sen αi", "Σ"),
    "indice min": ("Índice mínimo del refuerzo que atraviesa el puntal", "Σ,mín"),
    "w carga": ("Ancho de la cara de la carga o reacción en el nudo", "w"),
    "w interna": ("Ancho de la cara interna de la subdivisión del nudo", "w,int"),
    "beta1": ("Factor del bloque de esfuerzos", "β1"),
    "b": ("Ancho efectivo de la sección", "b"),
    "h": ("Altura de la sección", "h"),
    "bw": ("Ancho de la sección a cortante", "bw"),
    "a": ("Profundidad del bloque de compresión", "a"),
    "fc": ("Resistencia especificada del concreto", "f'c"),
    "fy": ("Fluencia especificada del acero", "fy"),
    "s": ("Separación centro a centro de las barras", "s"),
    "db": ("Diámetro de la barra", "db"),
    "dagg": ("Tamaño máximo nominal del agregado grueso", "dagg"),
    "rho w": ("Cuantía del acero a tracción (As/(bw·d))", "ρw"),
    "ecu": ("Deformación máxima del concreto", "εcu"),
    "alpha1": ("Factor de esfuerzo del bloque equivalente", "0.85"),
    "Es": ("Módulo de elasticidad del acero", "Es"),
    "ety": ("Deformación de fluencia del acero", "εty"),
    "lambda": ("Factor de concreto liviano", "λ"),
    "A": ("Área de la base", "A"),
    "Ix": ("Inercia de la base respecto de X", "Ix"),
    "Iy": ("Inercia de la base respecto de Y", "Iy"),
    "Sx": ("Módulo de sección respecto de X", "Sx"),
    "Sy": ("Módulo de sección respecto de Y", "Sy"),
    "nucleo lx/6": ("Semidiagonal del núcleo central en X", "lx/6"),
    "nucleo ly/6": ("Semidiagonal del núcleo central en Y", "ly/6"),
    "W zapata": ("Peso de la zapata", "Wz"),
    "W pedestal": ("Peso del pedestal", "Wp"),
    "W relleno": ("Peso del relleno", "Wr"),
    "Sobrecarga muerta": ("Fuerza de la sobrecarga muerta", "QD"),
    "Sobrecarga viva": ("Fuerza de la sobrecarga viva", "QL"),
    "rho t": ("Cuantía de retracción y temperatura sobre el área bruta", "ρt"),
    "delta R": ("Aumento de la reacción por la excentricidad accidental de la mala ubicación", "ΔR"),
    "Qa": ("Capacidad admisible a compresión del pilote", "Qa"),
    "factor mala ubicacion": ("Aumento de la capacidad al considerar la mala ubicación", "f"),
    "vc": ("Esfuerzo resistente del concreto en la cara de la columna (guía CRSI)", "vc"),
    "w": ("Distancia de la cara de la columna al centro del pilote más cercano, más la tolerancia", "w"),
    "bs": ("Perímetro de la cara de la columna, 2(cx + cy)", "bs"),
    "Mu": ("Momento mayorado en la sección", "Mu"),
    "W cabezal": ("Peso del cabezal", "Wc"),
    "factor sismo": ("Aumento de la capacidad del pilote en combinaciones con sismo", "f sismo"),
    "eficiencia": ("Eficiencia del grupo de pilotes", "η"),
    "pilotes": ("Número de pilotes", "n"),
    "L": ("Separación entre los centros de los dos pilotes", "L"),
    "dp": ("Diámetro del pilote (o el equivalente de igual área)", "dp"),
    "Ex": ("Distancia del centro del pilote al borde en X", "Ex"),
    "Ey": ("Distancia del centro del pilote al borde en Y", "Ey"),
    "R pilote": ("Reacción del pilote sobre el cabezal (compresión positiva)", "R"),
    "c columna": ("Lado medio de la columna, (cx + cy)/2", "c"),
    # Muro de contención (D-173), por franja de 1 m, con los factores del caso; fisuración con fs calculado (D-174).
    "W pantalla": ("Peso de la pantalla", "Wp"),
    "W base": ("Peso de la base", "Wb"),
    "W suelo": ("Peso del suelo que cuenta sobre el talón", "Ws"),
    "Pv": ("Componente vertical del empuje", "Pv"),
    "H": ("Componente horizontal del empuje", "Ph"),
    "Pp": ("Empuje pasivo frente a la puntera", "Pp"),
    # D-176: la sobrecarga (su peso del lado del muro y la componente vertical de su empuje) y la llave de cortante.
    "W sobrecarga": ("Peso de la sobrecarga que cuenta sobre el talón", "Wq"),
    "Pv sobrecarga": ("Componente vertical del empuje de la sobrecarga", "Pqv"),
    "dPae H": ("Componente horizontal del incremento sísmico del empuje, con el factor de E (D-177)", "ΔPae,h"),
    "dPae V": ("Componente vertical del incremento sísmico del empuje, con el factor de E (D-177)", "ΔPae,v"),
    "inercia H": ("Inercia sísmica horizontal de lo que entra como peso, kh·W·E (D-177)", "Eh"),
    "inercia V": ("Inercia sísmica vertical de lo que entra como peso, −kv·W·E (D-177)", "Ev"),
    "mu' P delante de la llave": ("Fricción suelo–suelo entre el borde de la puntera y la llave", "μ'·P"),
    "mu P detras de la llave": ("Fricción suelo–concreto entre la llave y el extremo del talón", "μ·P"),
    "H hasta el fondo de la llave": ("Componente horizontal del empuje hasta el fondo de la llave", "H"),
    "e": ("Excentricidad de la resultante respecto al centro de la base", "e"),
    "x resultante": ("Distancia de la resultante al borde de la puntera", "xr"),
    "q puntera": ("Presión del suelo en el borde de la puntera", "q puntera"),
    "q talon": ("Presión del suelo en el extremo del talón", "q talón"),
    "Ms": ("Momento de servicio", "Ms"),
    "fs calculado": ("Esfuerzo de servicio del acero en la sección fisurada", "fs"),
}

# Palabras de los nombres de las verificaciones, escritas sin tilde en el dominio (identificadores estables).
_ACCENTS = {"Presion": "Presión", "Flexion": "Flexión", "Deformacion": "Deformación", "traccion": "tracción",
            "minimo": "mínimo", "minima": "mínima", "Separacion": "Separación", "separacion": "separación",
            "maxima": "máxima", "direccion": "dirección", "area": "área", "compresion": "compresión",
            "Torsion": "Torsión", "seccion": "sección", "interaccion": "interacción", "verificacion": "verificación",
            "Validacion": "Validación", "distribucion": "distribución", "Area": "Área", "Retraccion": "Retracción",
            "cuantia": "cuantía", "fisuracion": "fisuración", "deformacion": "deformación",
            "Direccion": "Dirección", "flexion": "flexión", "torsion": "torsión", "tension": "tensión",
            "ubicacion": "ubicación", "talon": "talón", "Angulo": "Ángulo"}


def display(name: str) -> str:
    """Nombre de una verificación para la memoria, con tildes."""
    words = []
    for word in name.split(" "):
        # La palabra sin la puntuación que la rodea: "(direccion" o "maxima)," también llevan tilde.
        start = len(word) - len(word.lstrip("("))
        end = len(word.rstrip(":,)"))
        core = word[start:end]
        words.append(word[:start] + _ACCENTS.get(core, core) + word[end:])
    return " ".join(words)


def classify(name: str) -> tuple[str, str, str]:
    """Capítulo y símbolos de demanda y capacidad de una verificación; si no está en CHECKS, capítulo "other"."""
    for prefix, chapter, demand, capacity in CHECKS:
        if name.startswith(prefix):
            return chapter, demand, capacity
    return "other", "", ""


def unit_of(key: str) -> tuple[str, str]:
    """Nombre y unidad de presentación de una clave como "Mn [kN-m]"."""
    if "[" not in key:
        return key, "–"
    name, unit = key.split(" [", 1)
    unit = unit[:-1]
    return name, UNITS.get(unit, unit)


def describe(name: str) -> tuple[str, str]:
    """Descripción en palabras y símbolo de un valor; los desconocidos se muestran tal cual."""
    if name.startswith("p vertice "):  # planta trapezoidal o en T/L (D-164)
        index = name.rsplit(" ", 1)[-1]
        return f"Presión en el vértice {index} de la planta", f"p{index}"
    return VALUES.get(name, (name, name))


def number(value: float | None, unit: str) -> str:
    if value is None:
        return "–"
    return f"{value:.{DECIMALS.get(unit, 4)}f}"
