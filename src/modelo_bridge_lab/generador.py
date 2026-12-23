"""Generador de datos sintéticos de la capa MODELO y reglas de la capa BRIDGE (issue #13).

Este módulo hace dos cosas:

1. ``aplicar_reglas``: decide, fila por fila, qué registros de MODELO pasan a
   BRIDGE y por qué se rechazan los demás. También arma cómo debe quedar BRIDGE.
2. ``generar_archivos``: inventa un archivo ``modelo.csv`` con registros
   sintéticos (y duplicados inyectados a propósito) y escribe junto a él la
   "respuesta correcta": ``esperado.csv`` y ``bridge_esperado.csv``.

Todo lo que se genera es inventado: números de contrato, clientes y promotores
son dígitos al azar con una semilla fija. No hay datos reales.

Todos los valores se manejan como texto (``str``), igual que llegan de un CSV.
Así nunca se reformatea nada por accidente (por ejemplo, un saldo ``0.50`` no se
convierte en ``0.5``).
"""

import csv
import random
from datetime import date, datetime, timedelta
from pathlib import Path

# ---------------------------------------------------------------------------
# Constantes: columnas de cada archivo y catálogo de estatus
# ---------------------------------------------------------------------------

#: Columnas de la capa MODELO, en el orden en que salen en ``modelo.csv``.
COLUMNAS_MODELO = (
    "contrato_id",
    "cliente_id",
    "promotor_id",
    "fecha_corte",
    "saldo",
    "estatus",
    "fecha_carga",
)

#: Llave única de BRIDGE: estas tres columnas juntas identifican un registro.
LLAVE_BRIDGE = ("contrato_id", "fecha_corte", "promotor_id")

#: Columnas de ``esperado.csv``: una decisión por cada fila de MODELO.
COLUMNAS_ESPERADO = (
    "fila",
    "contrato_id",
    "fecha_corte",
    "promotor_id",
    "pasa_a_bridge",
    "motivo",
    "capa_rechazo",
)

#: Columnas de ``bridge_esperado.csv``: cómo debe quedar la tabla BRIDGE.
COLUMNAS_BRIDGE = (
    "contrato_id",
    "fecha_corte",
    "promotor_id",
    "cliente_id",
    "saldo",
    "estatus",
    "primera_actualizacion",
    "ultima_actualizacion",
)

#: Catálogo de estatus permitidos (además del vacío, que representa un nulo).
ESTATUS = ("VIGENTE", "VENCIDO", "LIQUIDADO")

#: Formato de ``fecha_carga`` (un TIMESTAMP escrito como texto).
#: La hora está en UTC. El texto no lleva zona (ni "Z" ni "+00:00"), igual que
#: el formato que BigQuery lee como UTC cuando no se indica zona.
FORMATO_FECHA_CARGA = "%Y-%m-%d %H:%M:%S"

# Fechas de corte fijas (siempre fin de mes). Son fijas a propósito: si
# dependieran de la fecha de hoy, los archivos cambiarían cada día.
FECHAS_CORTE = (
    "2025-01-31",
    "2025-02-28",
    "2025-03-31",
    "2025-04-30",
    "2025-05-31",
    "2025-06-30",
)

# Nombres de los tres archivos que escribe ``generar_archivos``.
NOMBRES_ARCHIVOS = {
    "modelo": "modelo.csv",
    "esperado": "esperado.csv",
    "bridge": "bridge_esperado.csv",
}

# Fin de línea fijo para que el CSV salga idéntico byte a byte en cualquier
# sistema operativo.
FIN_DE_LINEA = "\n"


# ---------------------------------------------------------------------------
# Reglas de BRIDGE
# ---------------------------------------------------------------------------


def normalizar_llave(fila):
    """Devuelve la llave de BRIDGE "limpia" de una fila.

    Quita espacios al inicio y al final y pasa a mayúsculas cada columna de la
    llave. Así ``" p0001"`` y ``"P0001"`` cuentan como el mismo promotor.
    Las demás columnas (cliente, saldo, etc.) no se miran.
    """
    return tuple(fila[columna].strip().upper() for columna in LLAVE_BRIDGE)


def _leer_fecha_carga(texto):
    """Convierte el texto de ``fecha_carga`` en ``datetime`` para poder comparar."""
    return datetime.strptime(texto, FORMATO_FECHA_CARGA)


def aplicar_reglas(filas):
    """Decide qué filas de MODELO pasan a BRIDGE y arma la tabla BRIDGE.

    Recibe una lista de filas (diccionarios con las columnas de MODELO, todo en
    texto) y devuelve ``(decisiones, bridge)``:

    - ``decisiones``: una fila por cada fila de entrada, en el mismo orden, con
      las columnas de ``COLUMNAS_ESPERADO``.
    - ``bridge``: una fila por cada llave normalizada válida, ordenada por la
      llave, con las columnas de ``COLUMNAS_BRIDGE``.

    Las reglas se aplican en este orden:

    1. ``duplicado_exacto`` (capa MODELO): la fila es idéntica, en las 7
       columnas, a una fila anterior. Se descarta antes de llegar a BRIDGE.
    2. ``llave_nula`` (capa BRIDGE): alguna columna de la llave queda vacía
       después de quitarle los espacios.
    3. Las filas que quedan se agrupan por llave normalizada. En cada grupo gana
       la de ``fecha_carga`` más reciente; si dos tienen la misma
       ``fecha_carga``, gana la que aparece después en el archivo.
       El motivo describe a la fila que pierde, mirando solo su propia llave
       (no se compara con la ganadora):

       - ``llave_disfrazada``: su llave, tal como venía, traía espacios o
         minúsculas (cruda distinta de normalizada).
       - ``sustituido_por_mas_reciente``: su llave ya venía limpia.

       BRIDGE guarda siempre la llave normalizada, aunque gane una fila
       disfrazada.
    """
    decisiones = []
    firmas_vistas = set()  # filas completas ya vistas, para detectar copias exactas
    grupos = {}  # llave normalizada -> posiciones de las filas que compiten

    # Paso 1 y 2: revisar cada fila en orden.
    for posicion, fila in enumerate(filas):
        decision = {
            "fila": str(posicion + 1),  # número de fila contando desde 1
            "contrato_id": fila["contrato_id"],  # se guarda la llave tal como llegó
            "fecha_corte": fila["fecha_corte"],
            "promotor_id": fila["promotor_id"],
            "pasa_a_bridge": "",
            "motivo": "",
            "capa_rechazo": "",
        }
        decisiones.append(decision)

        firma = tuple(fila[columna] for columna in COLUMNAS_MODELO)
        if firma in firmas_vistas:
            decision.update(pasa_a_bridge="no", motivo="duplicado_exacto", capa_rechazo="MODELO")
            continue
        firmas_vistas.add(firma)

        llave = normalizar_llave(fila)
        if any(parte == "" for parte in llave):
            decision.update(pasa_a_bridge="no", motivo="llave_nula", capa_rechazo="BRIDGE")
            continue

        # La fila es válida: compite con las demás de su misma llave.
        grupos.setdefault(llave, []).append(posicion)

    # Paso 3: en cada llave, elegir la ganadora y armar su fila de BRIDGE.
    bridge = []
    for llave in sorted(grupos):
        posiciones = grupos[llave]

        # Gana la fecha_carga mayor; con empate, la posición mayor (la que llegó después).
        ganadora = max(posiciones, key=lambda p: (_leer_fecha_carga(filas[p]["fecha_carga"]), p))

        for posicion in posiciones:
            if posicion == ganadora:
                decisiones[posicion].update(pasa_a_bridge="si", motivo="ganador", capa_rechazo="")
                continue
            # El motivo describe a la perdedora: ¿su propia llave venía disfrazada?
            llave_cruda = tuple(filas[posicion][c] for c in LLAVE_BRIDGE)
            if llave_cruda != llave:
                motivo = "llave_disfrazada"  # traía espacios o minúsculas
            else:
                motivo = "sustituido_por_mas_reciente"  # su llave ya venía limpia
            decisiones[posicion].update(pasa_a_bridge="no", motivo=motivo, capa_rechazo="BRIDGE")

        # primera_actualizacion: la fecha_carga más antigua entre las filas válidas de la llave.
        primera = min(posiciones, key=lambda p: _leer_fecha_carga(filas[p]["fecha_carga"]))
        fila_ganadora = filas[ganadora]
        bridge.append(
            {
                # La llave se guarda limpia (normalizada).
                "contrato_id": llave[0],
                "fecha_corte": llave[1],
                "promotor_id": llave[2],
                # Los demás valores se copian tal cual de la ganadora, sin reformatear.
                "cliente_id": fila_ganadora["cliente_id"],
                "saldo": fila_ganadora["saldo"],
                "estatus": fila_ganadora["estatus"],
                "primera_actualizacion": filas[primera]["fecha_carga"],
                "ultima_actualizacion": fila_ganadora["fecha_carga"],
            }
        )

    return decisiones, bridge


# ---------------------------------------------------------------------------
# Generador de datos sintéticos
# ---------------------------------------------------------------------------


def _texto_saldo(centavos):
    """Convierte centavos enteros en texto con 2 decimales: 12345 -> "123.45".

    Se trabaja con enteros (centavos) y no con ``float`` para que nunca aparezcan
    errores de redondeo como ``0.30000000000000004``.
    """
    return f"{centavos // 100}.{centavos % 100:02d}"


def _centavos_al_azar(rng):
    """Saldo al azar entre 0.01 y 50,000.00, en centavos."""
    return rng.randint(1, 5_000_000)


class _RelojDeCarga:
    """Reparte valores de ``fecha_carga`` sin repetir ninguno.

    Cada ``fecha_carga`` cae entre 1 hora y unos 28 días después de la medianoche
    de la fecha de corte (así siempre es posterior al corte). Si el valor ya se
    usó, se mueve un segundo hasta encontrar uno libre. Como nunca se repite,
    dentro de una misma llave no hay empates de ``fecha_carga``.
    """

    def __init__(self, rng):
        self._rng = rng
        self._usadas = set()

    def nueva(self, fecha_corte):
        medianoche = datetime.combine(date.fromisoformat(fecha_corte), datetime.min.time())
        momento = medianoche + timedelta(seconds=self._rng.randint(3600, 28 * 86400))
        while momento in self._usadas:
            momento += timedelta(seconds=1)
        self._usadas.add(momento)
        return momento.strftime(FORMATO_FECHA_CARGA)


def _generar_llaves(rng, n_registros):
    """Inventa ``n_registros`` llaves distintas (contrato, fecha_corte, promotor).

    Para que el ejemplo se parezca a la vida real (inventada), un mismo contrato
    puede tener varios cortes, y un mismo contrato y corte puede tener varios
    promotores. Cada contrato tiene un único cliente.

    Devuelve una lista de tuplas ``(contrato_id, cliente_id, fecha_corte, promotor_id)``.
    """
    llaves = []
    contratos_usados = set()
    promotores = [f"P{numero:04d}" for numero in range(1, 100)]

    while len(llaves) < n_registros:
        # Contrato nuevo: 10 dígitos, sin repetir.
        contrato = f"{rng.randrange(10**10):010d}"
        if contrato in contratos_usados:
            continue
        contratos_usados.add(contrato)
        cliente = f"{rng.randrange(10**8):08d}"

        # 1 o 2 fechas de corte para este contrato.
        n_fechas = 1 if rng.random() < 0.7 else 2
        for fecha_corte in sorted(rng.sample(FECHAS_CORTE, n_fechas)):
            # Casi siempre 1 promotor; a veces 2 o 3 para el mismo contrato y corte.
            n_promotores = 1 if rng.random() < 0.8 else rng.randint(2, 3)
            for promotor in sorted(rng.sample(promotores, n_promotores)):
                llaves.append((contrato, cliente, fecha_corte, promotor))

    # Puede sobrar alguna llave del último contrato: se recorta al tamaño pedido.
    return llaves[:n_registros]


def _disfrazar_llave(rng, fila):
    """Copia la fila cambiando solo la "forma" de la llave, no su valor.

    Agrega espacios o pone el promotor en minúsculas. Al normalizar, la llave
    vuelve a ser la misma; sin normalizar, es distinta.
    """
    disfrazada = dict(fila)
    trucos = rng.choice(["contrato_espacios", "fecha_espacios", "promotor_minusculas", "promotor_espacios"])
    if trucos == "contrato_espacios":
        disfrazada["contrato_id"] = rng.choice([" ", "  "]) + fila["contrato_id"] + rng.choice(["", " "])
    elif trucos == "fecha_espacios":
        disfrazada["fecha_corte"] = rng.choice(["", " "]) + fila["fecha_corte"] + " "
    elif trucos == "promotor_minusculas":
        disfrazada["promotor_id"] = fila["promotor_id"].lower()
    else:
        disfrazada["promotor_id"] = " " + fila["promotor_id"].lower() + rng.choice(["", " "])
    return disfrazada


def _escribir_csv(ruta, columnas, filas):
    """Escribe un CSV con encabezado, en UTF-8 y con fin de línea fijo."""
    with open(ruta, "w", encoding="utf-8", newline="") as archivo:
        escritor = csv.DictWriter(archivo, fieldnames=columnas, lineterminator=FIN_DE_LINEA)
        escritor.writeheader()
        escritor.writerows(filas)


def generar_archivos(
    directorio,
    n_registros,
    semilla,
    pct_exacto=0.0,
    pct_otros_valores=0.0,
    pct_disfrazado=0.0,
    pct_llave_nula=0.0,
):
    """Genera ``modelo.csv``, ``esperado.csv`` y ``bridge_esperado.csv``.

    Parámetros:

    - ``directorio``: carpeta donde se escriben los archivos (se crea si no existe).
    - ``n_registros``: cuántos registros originales, todos con llave distinta.
    - ``semilla``: número que fija el azar. Con la misma semilla salen
      exactamente los mismos archivos.
    - ``pct_*``: proporción de registros originales que reciben una copia
      "problemática". Se inyectan ``round(n_registros * pct)`` de cada tipo:

      - ``pct_exacto``: copia idéntica (``duplicado_exacto``).
      - ``pct_otros_valores``: misma llave, otro saldo y otra ``fecha_carga``
        (una de las dos queda como ``sustituido_por_mas_reciente``).
      - ``pct_disfrazado``: misma llave pero con espacios o minúsculas. Si la
        copia disfrazada pierde, queda como ``llave_disfrazada``; si gana (por
        ser más reciente), el original limpio queda como
        ``sustituido_por_mas_reciente`` y BRIDGE guarda la llave normalizada.
      - ``pct_llave_nula``: alguna columna de la llave vacía (``llave_nula``).

    Cada registro original recibe a lo sumo una inyección.

    Lanza ``ValueError`` (sin escribir ningún archivo) si algún ``pct_*`` está
    fuera del rango de 0 a 1, o si los porcentajes juntos piden más inyecciones
    que registros originales.

    Devuelve un diccionario con las rutas (``Path``) de los tres archivos, con
    las claves ``"modelo"``, ``"esperado"`` y ``"bridge"``.
    """
    # 0) Validar los porcentajes antes de hacer nada. Así, si hay un error, no
    #    se crea la carpeta ni queda ningún archivo a medias.
    porcentajes = {
        "pct_exacto": pct_exacto,
        "pct_otros_valores": pct_otros_valores,
        "pct_disfrazado": pct_disfrazado,
        "pct_llave_nula": pct_llave_nula,
    }
    for nombre, valor in porcentajes.items():
        if not 0 <= valor <= 1:
            raise ValueError(
                f"El porcentaje {nombre} debe estar entre 0 y 1 (inclusive); se recibió {valor}."
            )

    # Un generador de azar propio, con semilla: nunca se usa la hora actual.
    rng = random.Random(semilla)
    reloj = _RelojDeCarga(rng)

    # 1) Registros originales, cada uno con su llave única.
    llaves = _generar_llaves(rng, n_registros)

    # Algunos saldos en 0.00 (~3%) y algunos estatus vacíos (~5%), al menos uno de cada uno.
    con_saldo_cero = set(rng.sample(range(n_registros), min(n_registros, max(1, round(n_registros * 0.03)))))
    con_estatus_nulo = set(rng.sample(range(n_registros), min(n_registros, max(1, round(n_registros * 0.05)))))

    originales = []
    for indice, (contrato, cliente, fecha_corte, promotor) in enumerate(llaves):
        centavos = 0 if indice in con_saldo_cero else _centavos_al_azar(rng)
        estatus = "" if indice in con_estatus_nulo else rng.choice(ESTATUS)
        originales.append(
            {
                "contrato_id": contrato,
                "cliente_id": cliente,
                "promotor_id": promotor,
                "fecha_corte": fecha_corte,
                "saldo": _texto_saldo(centavos),
                "estatus": estatus,
                "fecha_carga": reloj.nueva(fecha_corte),
            }
        )

    # 2) Cuántas inyecciones de cada tipo y a qué registros originales.
    cuantos = {
        "exacto": round(n_registros * pct_exacto),
        "otros_valores": round(n_registros * pct_otros_valores),
        "disfrazado": round(n_registros * pct_disfrazado),
        "llave_nula": round(n_registros * pct_llave_nula),
    }
    total_inyecciones = sum(cuantos.values())
    if total_inyecciones > n_registros:
        raise ValueError(
            "Los porcentajes piden más inyecciones que registros originales; "
            "cada original solo puede recibir una."
        )
    # Se eligen originales distintos para que ninguno reciba dos inyecciones.
    elegidos = rng.sample(range(n_registros), total_inyecciones)

    inyectadas = []
    inicio = 0
    for tipo, cantidad in cuantos.items():
        for indice in elegidos[inicio : inicio + cantidad]:
            original = originales[indice]
            if tipo == "exacto":
                # Copia idéntica en las 7 columnas.
                nueva = dict(original)
            elif tipo == "otros_valores":
                # Misma llave, otro saldo, quizá otro estatus y otra fecha_carga.
                nueva = dict(original)
                centavos = _centavos_al_azar(rng)
                while _texto_saldo(centavos) == original["saldo"]:
                    centavos = _centavos_al_azar(rng)
                nueva["saldo"] = _texto_saldo(centavos)
                nueva["estatus"] = rng.choice(ESTATUS)
                nueva["fecha_carga"] = reloj.nueva(original["fecha_corte"])
            elif tipo == "disfrazado":
                # La llave cambia de forma (espacios/minúsculas) y la carga es otra.
                nueva = _disfrazar_llave(rng, original)
                nueva["fecha_carga"] = reloj.nueva(original["fecha_corte"])
            else:
                # Una columna de la llave queda vacía o solo con espacios.
                nueva = dict(original)
                columna = rng.choice(LLAVE_BRIDGE)
                nueva[columna] = rng.choice(["", "   "])
                nueva["fecha_carga"] = reloj.nueva(original["fecha_corte"])
            inyectadas.append(nueva)
        inicio += cantidad

    # 3) Se mezclan todas las filas con el mismo azar con semilla (orden reproducible).
    filas_modelo = originales + inyectadas
    rng.shuffle(filas_modelo)

    # 4) La "respuesta correcta" sale de aplicar las reglas al propio MODELO.
    decisiones, bridge = aplicar_reglas(filas_modelo)

    # 5) Escribir los tres archivos.
    carpeta = Path(directorio)
    carpeta.mkdir(parents=True, exist_ok=True)
    rutas = {clave: carpeta / nombre for clave, nombre in NOMBRES_ARCHIVOS.items()}
    _escribir_csv(rutas["modelo"], COLUMNAS_MODELO, filas_modelo)
    _escribir_csv(rutas["esperado"], COLUMNAS_ESPERADO, decisiones)
    _escribir_csv(rutas["bridge"], COLUMNAS_BRIDGE, bridge)
    return rutas
