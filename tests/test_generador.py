"""Pruebas del generador de datos sintéticos de MODELO (issue #13).

Cada test lleva en su nombre el número del criterio de aceptación que cubre
(``test_criterio_N_...``). Todos los datos son inventados.

El módulo se obtiene con el fixture ``gen`` (``importlib``) para que, mientras
``modelo_bridge_lab.generador`` no exista, cada test falle por separado en lugar
de romper la recolección de todo el archivo.
"""

import calendar
import csv
import importlib
import re
from collections import Counter, defaultdict
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

import pytest

MODULO = "modelo_bridge_lab.generador"

# Valores esperados, escritos aquí a mano (no se copian del módulo).
COLUMNAS_MODELO = (
    "contrato_id",
    "cliente_id",
    "promotor_id",
    "fecha_corte",
    "saldo",
    "estatus",
    "fecha_carga",
)
LLAVE_BRIDGE = ("contrato_id", "fecha_corte", "promotor_id")
COLUMNAS_ESPERADO = (
    "fila",
    "contrato_id",
    "fecha_corte",
    "promotor_id",
    "pasa_a_bridge",
    "motivo",
    "capa_rechazo",
)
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
ESTATUS = ("VIGENTE", "VENCIDO", "LIQUIDADO")
MOTIVOS = {
    "ganador",
    "duplicado_exacto",
    "llave_nula",
    "sustituido_por_mas_reciente",
    "llave_disfrazada",
}
CAPA_POR_MOTIVO = {
    "ganador": "",
    "duplicado_exacto": "MODELO",
    "llave_nula": "BRIDGE",
    "sustituido_por_mas_reciente": "BRIDGE",
    "llave_disfrazada": "BRIDGE",
}

RE_CONTRATO = re.compile(r"^\d{10}$")
RE_CLIENTE = re.compile(r"^\d{8}$")
RE_PROMOTOR = re.compile(r"^P\d{4}$")
RE_FECHA = re.compile(r"^\d{4}-\d{2}-\d{2}$")
RE_SALDO = re.compile(r"^\d+\.\d{2}$")
RE_TIMESTAMP = re.compile(r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$")
FORMATO_TS = "%Y-%m-%d %H:%M:%S"

SEMILLA = 13
PCTS_INYECCION = dict(
    pct_exacto=0.10, pct_otros_valores=0.20, pct_disfrazado=0.05, pct_llave_nula=0.03
)


# ---------------------------------------------------------------------------
# Utilidades
# ---------------------------------------------------------------------------


def _importar():
    return importlib.import_module(MODULO)


@pytest.fixture
def gen():
    return _importar()


def leer_csv(ruta):
    """Devuelve (encabezado, filas como dicts de str)."""
    with open(ruta, newline="", encoding="utf-8") as f:
        lector = csv.reader(f)
        encabezado = tuple(next(lector))
        filas = [dict(zip(encabezado, valores)) for valores in lector]
    return encabezado, filas


def _generar(directorio, n, semilla=SEMILLA, **pcts):
    rutas = _importar().generar_archivos(directorio, n, semilla, **pcts)
    datos = {"rutas": rutas}
    for nombre in ("modelo", "esperado", "bridge"):
        encabezado, filas = leer_csv(rutas[nombre])
        datos[nombre] = filas
        datos["encabezado_" + nombre] = encabezado
    return datos


@pytest.fixture(scope="module")
def datos_inyectados(tmp_path_factory):
    """1000 originales con los cuatro tipos de inyección."""
    return _generar(tmp_path_factory.mktemp("inyectados"), 1000, **PCTS_INYECCION)


@pytest.fixture(scope="module")
def datos_limpios(tmp_path_factory):
    """1000 originales sin ninguna inyección."""
    return _generar(tmp_path_factory.mktemp("limpios"), 1000)


@pytest.fixture(scope="module")
def datos_sin_disfraz(tmp_path_factory):
    """Inyecta exactos y otros valores, pero no disfrazados ni llaves nulas."""
    return _generar(
        tmp_path_factory.mktemp("sin_disfraz"),
        300,
        pct_exacto=0.10,
        pct_otros_valores=0.20,
        pct_disfrazado=0.0,
        pct_llave_nula=0.0,
    )


def fila(
    contrato_id="0000000001",
    cliente_id="00000001",
    promotor_id="P0001",
    fecha_corte="2025-01-31",
    saldo="100.00",
    estatus="VIGENTE",
    fecha_carga="2025-02-01 08:00:00",
):
    """Fila de MODELO inventada para los casos a mano."""
    return {
        "contrato_id": contrato_id,
        "cliente_id": cliente_id,
        "promotor_id": promotor_id,
        "fecha_corte": fecha_corte,
        "saldo": saldo,
        "estatus": estatus,
        "fecha_carga": fecha_carga,
    }


def llave_norm(f):
    return tuple(f[c].strip().upper() for c in LLAVE_BRIDGE)


def llave_cruda(f):
    return tuple(f[c] for c in LLAVE_BRIDGE)


def motivos(decisiones):
    return [d["motivo"] for d in decisiones]


def es_fin_de_mes(texto):
    if not RE_FECHA.match(texto):
        return False
    d = date.fromisoformat(texto)
    return d.day == calendar.monthrange(d.year, d.month)[1]


def es_saldo_valido(texto):
    if not RE_SALDO.match(texto):
        return False
    try:
        valor = Decimal(texto)
    except InvalidOperation:
        return False
    return valor >= 0 and valor == valor.quantize(Decimal("0.01"))


def es_timestamp_valido(texto):
    if not RE_TIMESTAMP.match(texto):
        return False
    try:
        datetime.strptime(texto, FORMATO_TS)
    except ValueError:
        return False
    return True


def errores_fila_modelo(f):
    """Lista de problemas de formato de una fila limpia de MODELO."""
    errores = []
    if not RE_CONTRATO.match(f["contrato_id"]):
        errores.append("contrato_id")
    if not RE_CLIENTE.match(f["cliente_id"]):
        errores.append("cliente_id")
    if not RE_PROMOTOR.match(f["promotor_id"]):
        errores.append("promotor_id")
    if not es_fin_de_mes(f["fecha_corte"]):
        errores.append("fecha_corte")
    if not es_saldo_valido(f["saldo"]):
        errores.append("saldo")
    if f["estatus"] not in ESTATUS and f["estatus"] != "":
        errores.append("estatus")
    if not es_timestamp_valido(f["fecha_carga"]):
        errores.append("fecha_carga")
    elif es_fin_de_mes(f["fecha_corte"]):
        # TIMESTAMP > DATE: la fecha de corte cuenta como su medianoche.
        corte = datetime.combine(date.fromisoformat(f["fecha_corte"]), datetime.min.time())
        if not datetime.strptime(f["fecha_carga"], FORMATO_TS) > corte:
            errores.append("fecha_carga<=fecha_corte")
    return errores


# ---------------------------------------------------------------------------
# Implementación de referencia de las reglas (independiente del módulo)
# ---------------------------------------------------------------------------


def reglas_referencia(filas):
    """Aplica las reglas de las Notas del issue #13, escritas desde cero."""
    decisiones = []
    firmas_vistas = set()
    grupos = defaultdict(list)  # llave normalizada -> índices de filas candidatas

    for i, f in enumerate(filas):
        base = {
            "fila": str(i + 1),
            "contrato_id": f["contrato_id"],
            "fecha_corte": f["fecha_corte"],
            "promotor_id": f["promotor_id"],
        }
        firma = tuple(f[c] for c in COLUMNAS_MODELO)
        if firma in firmas_vistas:
            decisiones.append({**base, "pasa_a_bridge": "no", "motivo": "duplicado_exacto", "capa_rechazo": "MODELO"})
            continue
        firmas_vistas.add(firma)
        llave = llave_norm(f)
        if any(parte == "" for parte in llave):
            decisiones.append({**base, "pasa_a_bridge": "no", "motivo": "llave_nula", "capa_rechazo": "BRIDGE"})
            continue
        decisiones.append(base)  # se completa al resolver el grupo
        grupos[llave].append(i)

    bridge = []
    for llave in sorted(grupos):
        indices = grupos[llave]
        # Gana la fecha_carga mayor; en empate, la que llegó después.
        ganadora = max(indices, key=lambda i: (datetime.strptime(filas[i]["fecha_carga"], FORMATO_TS), i))
        for i in indices:
            if i == ganadora:
                decisiones[i].update(pasa_a_bridge="si", motivo="ganador", capa_rechazo="")
            elif llave_cruda(filas[i]) == llave:
                # El motivo describe a la perdedora: su propia llave ya venía limpia.
                decisiones[i].update(pasa_a_bridge="no", motivo="sustituido_por_mas_reciente", capa_rechazo="BRIDGE")
            else:
                # Su propia llave traía espacios o minúsculas (no importa cómo venía la ganadora).
                decisiones[i].update(pasa_a_bridge="no", motivo="llave_disfrazada", capa_rechazo="BRIDGE")
        g = filas[ganadora]
        primera = min(indices, key=lambda i: datetime.strptime(filas[i]["fecha_carga"], FORMATO_TS))
        bridge.append(
            {
                "contrato_id": llave[0],
                "fecha_corte": llave[1],
                "promotor_id": llave[2],
                "cliente_id": g["cliente_id"],
                "saldo": g["saldo"],
                "estatus": g["estatus"],
                "primera_actualizacion": filas[primera]["fecha_carga"],
                "ultima_actualizacion": g["fecha_carga"],
            }
        )
    return decisiones, bridge


# ---------------------------------------------------------------------------
# Criterio 1: columnas, tipos y formatos
# ---------------------------------------------------------------------------


def test_criterio_1_constantes_de_columnas_y_catalogo(gen):
    assert tuple(gen.COLUMNAS_MODELO) == COLUMNAS_MODELO
    assert tuple(gen.ESTATUS) == ESTATUS


def test_criterio_1_generar_archivos_devuelve_rutas(gen, tmp_path):
    rutas = gen.generar_archivos(tmp_path, 20, SEMILLA)
    assert set(rutas) == {"modelo", "esperado", "bridge"}
    nombres = {"modelo": "modelo.csv", "esperado": "esperado.csv", "bridge": "bridge_esperado.csv"}
    for clave, nombre in nombres.items():
        assert isinstance(rutas[clave], Path)
        assert rutas[clave] == tmp_path / nombre
        assert rutas[clave].is_file()


def test_criterio_1_encabezado_exacto_de_modelo(datos_inyectados):
    assert datos_inyectados["encabezado_modelo"] == COLUMNAS_MODELO


def test_criterio_1_filas_limpias_cumplen_formatos(datos_sin_disfraz):
    filas = datos_sin_disfraz["modelo"]
    assert len(filas) == 300 + 30 + 60
    malas = {i + 1: errores_fila_modelo(f) for i, f in enumerate(filas) if errores_fila_modelo(f)}
    assert malas == {}


def test_criterio_1_hay_saldo_cero_y_estatus_nulo(datos_limpios):
    saldos = {f["saldo"] for f in datos_limpios["modelo"]}
    estatus = {f["estatus"] for f in datos_limpios["modelo"]}
    assert "0.00" in saldos
    assert "" in estatus


def test_criterio_1_formatos_de_bridge_siempre_validos(datos_inyectados):
    assert datos_inyectados["encabezado_bridge"] == COLUMNAS_BRIDGE
    for b in datos_inyectados["bridge"]:
        assert RE_CONTRATO.match(b["contrato_id"]), b
        assert es_fin_de_mes(b["fecha_corte"]), b
        assert RE_PROMOTOR.match(b["promotor_id"]), b
        assert RE_CLIENTE.match(b["cliente_id"]), b
        assert es_saldo_valido(b["saldo"]), b
        assert b["estatus"] in ESTATUS or b["estatus"] == "", b
        assert es_timestamp_valido(b["primera_actualizacion"]), b
        assert es_timestamp_valido(b["ultima_actualizacion"]), b
        assert b["primera_actualizacion"] <= b["ultima_actualizacion"], b


# ---------------------------------------------------------------------------
# Criterio 2: llave de BRIDGE normalizada
# ---------------------------------------------------------------------------


def test_criterio_2_llave_bridge_tiene_tres_columnas(gen):
    assert tuple(gen.LLAVE_BRIDGE) == LLAVE_BRIDGE


def test_criterio_2_normalizar_llave_quita_espacios_y_pone_mayusculas(gen):
    f = fila(contrato_id="  0000000001 ", promotor_id=" p0001", fecha_corte=" 2025-01-31 ")
    assert gen.normalizar_llave(f) == ("0000000001", "2025-01-31", "P0001")
    assert isinstance(gen.normalizar_llave(f), tuple)


def test_criterio_2_normalizar_llave_ignora_otras_columnas(gen):
    a = fila(cliente_id="00000001", saldo="1.00", estatus="VIGENTE")
    b = fila(cliente_id="00000002", saldo="2.00", estatus="")
    assert gen.normalizar_llave(a) == gen.normalizar_llave(b)


def test_criterio_2_mismo_contrato_y_fecha_con_dos_promotores_son_llaves_distintas(gen):
    filas = [fila(promotor_id="P0001"), fila(promotor_id="P0002", saldo="250.00")]
    decisiones, bridge = gen.aplicar_reglas(filas)
    assert motivos(decisiones) == ["ganador", "ganador"]
    assert [b["promotor_id"] for b in bridge] == ["P0001", "P0002"]


def test_criterio_2_bridge_guarda_la_llave_normalizada(gen):
    filas = [fila(contrato_id=" 0000000001 ", promotor_id="p0001")]
    decisiones, bridge = gen.aplicar_reglas(filas)
    assert decisiones[0]["contrato_id"] == " 0000000001 "  # esperado guarda la llave cruda
    assert decisiones[0]["promotor_id"] == "p0001"
    assert (bridge[0]["contrato_id"], bridge[0]["fecha_corte"], bridge[0]["promotor_id"]) == (
        "0000000001",
        "2025-01-31",
        "P0001",
    )


def test_criterio_2_bridge_guarda_la_llave_normalizada_aunque_gane_la_disfrazada(gen):
    limpia = fila(saldo="100.00", fecha_carga="2025-02-01 08:00:00")
    disfrazada = fila(
        contrato_id=" 0000000001 ",
        fecha_corte="2025-01-31 ",
        promotor_id=" p0001",
        saldo="200.00",
        fecha_carga="2025-02-02 08:00:00",
    )
    decisiones, bridge = gen.aplicar_reglas([limpia, disfrazada])
    assert motivos(decisiones) == ["sustituido_por_mas_reciente", "ganador"]
    # esperado guarda la llave cruda de la ganadora; BRIDGE, la normalizada.
    assert llave_cruda(decisiones[1]) == (" 0000000001 ", "2025-01-31 ", " p0001")
    assert len(bridge) == 1
    assert llave_cruda(bridge[0]) == ("0000000001", "2025-01-31", "P0001")
    assert bridge[0]["saldo"] == "200.00"


def test_criterio_2_dataset_tiene_contrato_y_fecha_con_varios_promotores_ganadores(datos_inyectados):
    modelo = datos_inyectados["modelo"]
    promotores = defaultdict(set)
    for d in datos_inyectados["esperado"]:
        if d["motivo"] == "ganador":
            k = llave_norm(modelo[int(d["fila"]) - 1])
            promotores[(k[0], k[1])].add(k[2])
    assert any(len(p) >= 2 for p in promotores.values())


# ---------------------------------------------------------------------------
# Criterio 3: reproducibilidad con semilla
# ---------------------------------------------------------------------------


def test_criterio_3_misma_semilla_produce_archivos_identicos(gen, tmp_path):
    a = gen.generar_archivos(tmp_path / "a", 200, 7, **PCTS_INYECCION)
    b = gen.generar_archivos(tmp_path / "b", 200, 7, **PCTS_INYECCION)
    for clave in ("modelo", "esperado", "bridge"):
        assert a[clave].read_bytes() == b[clave].read_bytes(), clave


def test_criterio_3_otra_semilla_cambia_el_modelo(gen, tmp_path):
    a = gen.generar_archivos(tmp_path / "a", 200, 7, **PCTS_INYECCION)
    b = gen.generar_archivos(tmp_path / "b", 200, 8, **PCTS_INYECCION)
    assert a["modelo"].read_bytes() != b["modelo"].read_bytes()


# ---------------------------------------------------------------------------
# Criterio 4: inyección de duplicados en porcentajes configurables
# ---------------------------------------------------------------------------


def verificar_conteos(datos, n, pct_exacto, pct_otros_valores, pct_disfrazado, pct_llave_nula):
    """Comprueba los conteos por motivo según las inyecciones pedidas.

    Una fila disfrazada puede ganar (si su fecha_carga es la más reciente). En ese
    caso pierde la original, que tiene la llave limpia y queda como
    ``sustituido_por_mas_reciente``. Por eso no hay correspondencia fija entre la
    inyección "disfrazado" y un motivo, y se cuenta así:

    - disfrazadas = filas con llave no nula cuya llave cruda != llave normalizada;
    - llave_disfrazada + disfrazadas ganadoras == disfrazadas;
    - sustituido_por_mas_reciente == inyecciones de otros valores + disfrazadas ganadoras.

    Devuelve ``(llave_disfrazada, disfrazadas_ganadoras)``.
    """
    modelo = datos["modelo"]
    esperado = datos["esperado"]
    n_exacto = round(n * pct_exacto)
    n_otros = round(n * pct_otros_valores)
    n_disfrazado = round(n * pct_disfrazado)
    n_nula = round(n * pct_llave_nula)
    total = n + n_exacto + n_otros + n_disfrazado + n_nula
    assert len(modelo) == len(esperado) == total

    disfrazadas = {
        i
        for i, f in enumerate(modelo)
        if all(parte != "" for parte in llave_norm(f)) and llave_cruda(f) != llave_norm(f)
    }
    assert len(disfrazadas) == n_disfrazado

    motivo_por_fila = {int(d["fila"]) - 1: d["motivo"] for d in esperado}
    # Una fila disfrazada solo puede ganar o quedar como llave_disfrazada...
    assert {motivo_por_fila[i] for i in disfrazadas} <= {"ganador", "llave_disfrazada"}
    # ...y toda llave_disfrazada es una fila disfrazada.
    assert {i for i, m in motivo_por_fila.items() if m == "llave_disfrazada"} <= disfrazadas

    conteo = Counter(motivos(esperado))
    assert set(conteo) <= MOTIVOS
    ganadoras_disfrazadas = sum(1 for i in disfrazadas if motivo_por_fila[i] == "ganador")
    assert conteo["ganador"] == n
    assert conteo["duplicado_exacto"] == n_exacto
    assert conteo["llave_nula"] == n_nula
    assert conteo["llave_disfrazada"] + ganadoras_disfrazadas == n_disfrazado
    assert conteo["sustituido_por_mas_reciente"] == n_otros + ganadoras_disfrazadas
    return conteo["llave_disfrazada"], ganadoras_disfrazadas


def test_criterio_4_conteos_por_motivo_con_inyecciones(datos_inyectados):
    assert len(datos_inyectados["modelo"]) == 1380
    perdedoras, ganadoras = verificar_conteos(datos_inyectados, 1000, **PCTS_INYECCION)
    # Con 50 disfrazadas, el dataset ejercita los dos casos de la regla:
    # disfrazadas que pierden y disfrazadas que ganan.
    assert perdedoras > 0
    assert ganadoras > 0


def test_criterio_4_sin_inyecciones_todas_las_filas_ganan(datos_limpios):
    assert len(datos_limpios["modelo"]) == 1000
    assert set(motivos(datos_limpios["esperado"])) == {"ganador"}


def test_criterio_4_porcentajes_son_configurables(tmp_path):
    datos = _generar(
        tmp_path, 200, semilla=5, pct_exacto=0.05, pct_otros_valores=0.0, pct_disfrazado=0.10, pct_llave_nula=0.0
    )
    assert len(datos["modelo"]) == 200 + 10 + 20
    verificar_conteos(
        datos, 200, pct_exacto=0.05, pct_otros_valores=0.0, pct_disfrazado=0.10, pct_llave_nula=0.0
    )


PARAMETROS_PCT = ("pct_exacto", "pct_otros_valores", "pct_disfrazado", "pct_llave_nula")
ARCHIVOS = ("modelo.csv", "esperado.csv", "bridge_esperado.csv")


def assert_sin_archivos(carpeta):
    """Tras un error no debe quedar ningún archivo a medias."""
    for nombre in ARCHIVOS:
        assert not (carpeta / nombre).exists(), nombre


@pytest.mark.parametrize("valor", [-0.01, 1.01], ids=["negativo", "mayor_que_1"])
@pytest.mark.parametrize("parametro", PARAMETROS_PCT)
def test_criterio_4_porcentaje_fuera_de_rango_da_error(gen, tmp_path, parametro, valor):
    # Con n=10, round(10 * 1.01) = 10 y round(10 * -0.01) = 0: ninguno de los dos
    # pide más inyecciones que registros, así que el error solo puede venir de
    # validar que el porcentaje esté entre 0 y 1.
    carpeta = tmp_path / "salida"
    with pytest.raises(ValueError):
        gen.generar_archivos(carpeta, 10, SEMILLA, **{parametro: valor})
    assert_sin_archivos(carpeta)


@pytest.mark.parametrize("parametro", PARAMETROS_PCT)
def test_criterio_4_porcentaje_en_los_limites_es_valido(gen, tmp_path, parametro):
    # 0 y 1 son válidos: 1.0 en un parámetro con los demás en 0 no da error.
    pcts = {p: 0.0 for p in PARAMETROS_PCT}
    pcts[parametro] = 1.0
    rutas = gen.generar_archivos(tmp_path, 10, SEMILLA, **pcts)
    _, modelo = leer_csv(rutas["modelo"])
    assert len(modelo) == 10 + 10


def test_criterio_4_mas_inyecciones_que_registros_da_error(gen, tmp_path):
    # 6 + 6 = 12 inyecciones para 10 registros: cada original admite solo una.
    carpeta = tmp_path / "salida"
    with pytest.raises(ValueError):
        gen.generar_archivos(carpeta, 10, SEMILLA, pct_exacto=0.6, pct_otros_valores=0.6)
    assert_sin_archivos(carpeta)


def test_criterio_4_inyecciones_igual_a_registros_es_valido(gen, tmp_path):
    # 5 + 5 = 10 inyecciones para 10 registros: justo en el límite, no da error.
    rutas = gen.generar_archivos(tmp_path, 10, SEMILLA, pct_exacto=0.5, pct_otros_valores=0.5)
    _, modelo = leer_csv(rutas["modelo"])
    assert len(modelo) == 20


def test_criterio_4_motivo_pasa_y_capa_son_coherentes(datos_inyectados):
    for d in datos_inyectados["esperado"]:
        assert d["motivo"] in MOTIVOS, d
        assert d["capa_rechazo"] == CAPA_POR_MOTIVO[d["motivo"]], d
        assert d["pasa_a_bridge"] == ("si" if d["motivo"] == "ganador" else "no"), d


def test_criterio_4_duplicado_mas_nuevo_gana(gen):
    original = fila(saldo="100.00", fecha_carga="2025-02-01 08:00:00")
    nuevo = fila(saldo="150.00", estatus="VENCIDO", fecha_carga="2025-02-03 09:00:00")
    decisiones, bridge = gen.aplicar_reglas([original, nuevo])
    assert motivos(decisiones) == ["sustituido_por_mas_reciente", "ganador"]
    assert decisiones[0]["capa_rechazo"] == "BRIDGE"
    assert bridge[0]["saldo"] == "150.00"
    assert bridge[0]["estatus"] == "VENCIDO"


def test_criterio_4_duplicado_mas_viejo_pierde(gen):
    original = fila(saldo="100.00", fecha_carga="2025-02-05 08:00:00")
    viejo = fila(saldo="90.00", fecha_carga="2025-02-02 08:00:00")
    decisiones, bridge = gen.aplicar_reglas([original, viejo])
    assert motivos(decisiones) == ["ganador", "sustituido_por_mas_reciente"]
    assert bridge[0]["saldo"] == "100.00"


def test_criterio_4_disfrazado_mas_nuevo_gana(gen):
    original = fila(fecha_carga="2025-02-01 08:00:00")
    disfrazado = fila(contrato_id=" 0000000001 ", promotor_id="p0001", saldo="300.00", fecha_carga="2025-02-04 08:00:00")
    decisiones, bridge = gen.aplicar_reglas([original, disfrazado])
    # El motivo describe a la perdedora: la original tenía la llave limpia.
    assert motivos(decisiones) == ["sustituido_por_mas_reciente", "ganador"]
    assert decisiones[0]["capa_rechazo"] == "BRIDGE"
    assert len(bridge) == 1
    assert bridge[0]["saldo"] == "300.00"
    assert llave_cruda(bridge[0]) == ("0000000001", "2025-01-31", "P0001")


def test_criterio_4_disfrazado_mas_viejo_pierde(gen):
    original = fila(fecha_carga="2025-02-04 08:00:00")
    disfrazado = fila(promotor_id="p0001", saldo="300.00", fecha_carga="2025-02-01 08:00:00")
    decisiones, _ = gen.aplicar_reglas([original, disfrazado])
    # La perdedora traía minúsculas en su propia llave.
    assert motivos(decisiones) == ["ganador", "llave_disfrazada"]


def test_criterio_4_dos_disfrazadas_distintas_de_la_misma_llave(gen):
    original = fila(saldo="100.00", fecha_carga="2025-02-01 08:00:00")
    disfrazada_1 = fila(contrato_id=" 0000000001", saldo="200.00", fecha_carga="2025-02-02 08:00:00")
    disfrazada_2 = fila(promotor_id="p0001 ", saldo="300.00", fecha_carga="2025-02-03 08:00:00")
    decisiones, bridge = gen.aplicar_reglas([original, disfrazada_1, disfrazada_2])
    # Gana la más reciente (disfrazada_2). La original perdió con llave limpia;
    # disfrazada_1 perdió con su propia llave disfrazada, distinta de la ganadora.
    assert motivos(decisiones) == ["sustituido_por_mas_reciente", "llave_disfrazada", "ganador"]
    assert len(bridge) == 1
    assert bridge[0]["saldo"] == "300.00"
    assert llave_cruda(bridge[0]) == ("0000000001", "2025-01-31", "P0001")


def test_criterio_4_misma_llave_disfrazada_repetida_pierde_como_disfrazada(gen):
    # Las dos filas traen exactamente la misma llave disfrazada (cruda igual a la
    # de la ganadora). Aun así la perdedora es llave_disfrazada: el motivo se
    # decide por su propia llave, no comparando con la de la ganadora.
    vieja = fila(promotor_id="p0001", saldo="100.00", fecha_carga="2025-02-01 08:00:00")
    nueva = fila(promotor_id="p0001", saldo="200.00", fecha_carga="2025-02-02 08:00:00")
    decisiones, bridge = gen.aplicar_reglas([vieja, nueva])
    assert motivos(decisiones) == ["llave_disfrazada", "ganador"]
    assert bridge[0]["saldo"] == "200.00"
    assert llave_cruda(bridge[0]) == ("0000000001", "2025-01-31", "P0001")


def test_criterio_4_fila_identica_es_duplicado_exacto_en_modelo(gen):
    decisiones, bridge = gen.aplicar_reglas([fila(), fila()])
    assert motivos(decisiones) == ["ganador", "duplicado_exacto"]
    assert decisiones[1]["pasa_a_bridge"] == "no"
    assert decisiones[1]["capa_rechazo"] == "MODELO"
    assert len(bridge) == 1


def test_criterio_4_duplicado_exacto_se_evalua_antes_que_la_llave(gen):
    a = fila(saldo="100.00", fecha_carga="2025-02-01 08:00:00")
    b = fila(saldo="200.00", fecha_carga="2025-02-02 08:00:00")
    decisiones, _ = gen.aplicar_reglas([a, b, dict(a)])
    assert motivos(decisiones) == ["sustituido_por_mas_reciente", "ganador", "duplicado_exacto"]


def test_criterio_4_dos_filas_identicas_con_llave_nula(gen):
    nula = fila(promotor_id="")
    decisiones, bridge = gen.aplicar_reglas([nula, dict(nula)])
    assert motivos(decisiones) == ["llave_nula", "duplicado_exacto"]
    assert bridge == []


@pytest.mark.parametrize("columna", LLAVE_BRIDGE)
@pytest.mark.parametrize("valor", ["", "   "], ids=["vacia", "solo_espacios"])
def test_criterio_4_llave_nula(gen, columna, valor):
    valida = fila()
    nula = fila(saldo="55.00", fecha_carga="2025-02-09 10:00:00", **{columna: valor})
    decisiones, bridge = gen.aplicar_reglas([valida, nula])
    assert motivos(decisiones) == ["ganador", "llave_nula"]
    assert decisiones[1]["pasa_a_bridge"] == "no"
    assert decisiones[1]["capa_rechazo"] == "BRIDGE"
    assert decisiones[1][columna] == valor
    assert len(bridge) == 1
    assert bridge[0]["saldo"] == "100.00"


@pytest.mark.parametrize("orden", ["a_primero", "b_primero"])
def test_criterio_4_desempate_misma_fecha_carga_gana_la_posterior(gen, orden):
    a = fila(saldo="100.00", fecha_carga="2025-02-01 08:00:00")
    b = fila(saldo="200.00", fecha_carga="2025-02-01 08:00:00")
    filas = [a, b] if orden == "a_primero" else [b, a]
    decisiones, bridge = gen.aplicar_reglas(filas)
    assert motivos(decisiones) == ["sustituido_por_mas_reciente", "ganador"]
    assert bridge[0]["saldo"] == filas[1]["saldo"]


@pytest.mark.parametrize(
    ("orden", "motivo_perdedora"),
    [
        # Gana la disfrazada (llegó después); pierde la original, con llave limpia.
        ("original_primero", "sustituido_por_mas_reciente"),
        # Gana la original (llegó después); pierde la disfrazada.
        ("disfrazado_primero", "llave_disfrazada"),
    ],
)
def test_criterio_4_desempate_con_llave_disfrazada_gana_la_posterior(gen, orden, motivo_perdedora):
    original = fila(saldo="100.00", fecha_carga="2025-02-01 08:00:00")
    disfrazado = fila(promotor_id="p0001 ", saldo="200.00", fecha_carga="2025-02-01 08:00:00")
    filas = [original, disfrazado] if orden == "original_primero" else [disfrazado, original]
    decisiones, bridge = gen.aplicar_reglas(filas)
    assert motivos(decisiones) == [motivo_perdedora, "ganador"]
    assert bridge[0]["saldo"] == filas[1]["saldo"]
    assert llave_cruda(bridge[0]) == ("0000000001", "2025-01-31", "P0001")


def test_criterio_4_cada_rechazo_tiene_su_causa_en_el_dataset(datos_inyectados):
    modelo = datos_inyectados["modelo"]
    esperado = datos_inyectados["esperado"]
    ganadora_por_llave = {
        llave_norm(modelo[int(d["fila"]) - 1]): int(d["fila"]) for d in esperado if d["motivo"] == "ganador"
    }
    for d in esperado:
        n = int(d["fila"])
        f = modelo[n - 1]
        if d["motivo"] == "duplicado_exacto":
            assert f in modelo[: n - 1], d
        elif d["motivo"] == "llave_nula":
            assert any(f[c].strip() == "" for c in LLAVE_BRIDGE), d
        elif d["motivo"] in ("sustituido_por_mas_reciente", "llave_disfrazada"):
            # Existe una ganadora de su llave normalizada, que es otra fila y es más reciente
            # (o igual de reciente pero llegó después).
            n_g = ganadora_por_llave[llave_norm(f)]
            g = modelo[n_g - 1]
            assert n_g != n, d
            assert g["fecha_carga"] >= f["fecha_carga"], d
            if g["fecha_carga"] == f["fecha_carga"]:
                assert n_g > n, d
            assert g != f, d
            # El motivo describe a la perdedora, según su propia llave cruda.
            if d["motivo"] == "sustituido_por_mas_reciente":
                assert llave_cruda(f) == llave_norm(f), d
                if llave_cruda(g) == llave_cruda(f):
                    # Par de "otros valores": misma llave limpia y otro saldo.
                    assert g["saldo"] != f["saldo"], d
            else:
                assert llave_cruda(f) != llave_norm(f), d


# ---------------------------------------------------------------------------
# Criterio 5: archivo esperado y BRIDGE esperado
# ---------------------------------------------------------------------------


def test_criterio_5_constantes_de_esperado_y_bridge(gen):
    assert tuple(gen.COLUMNAS_ESPERADO) == COLUMNAS_ESPERADO
    assert tuple(gen.COLUMNAS_BRIDGE) == COLUMNAS_BRIDGE


def test_criterio_5_esperado_tiene_una_fila_por_registro(datos_inyectados):
    modelo = datos_inyectados["modelo"]
    esperado = datos_inyectados["esperado"]
    assert datos_inyectados["encabezado_esperado"] == COLUMNAS_ESPERADO
    assert len(esperado) == len(modelo)
    assert [d["fila"] for d in esperado] == [str(i) for i in range(1, len(modelo) + 1)]
    for f, d in zip(modelo, esperado):
        assert llave_cruda(d) == llave_cruda(f)


def test_criterio_5_aplicar_reglas_coincide_con_los_archivos(gen, datos_inyectados):
    decisiones, bridge = gen.aplicar_reglas(datos_inyectados["modelo"])
    assert decisiones == datos_inyectados["esperado"]
    assert bridge == datos_inyectados["bridge"]


def test_criterio_5_referencia_independiente_da_lo_mismo_que_los_archivos(datos_inyectados):
    decisiones, bridge = reglas_referencia(datos_inyectados["modelo"])
    assert decisiones == datos_inyectados["esperado"]
    assert bridge == datos_inyectados["bridge"]


def test_criterio_5_referencia_independiente_en_caso_mixto(gen):
    filas = [
        fila(contrato_id="0000000003", fecha_carga="2025-02-02 08:00:00"),
        fila(contrato_id="0000000002", saldo="0.00", estatus="", fecha_carga="2025-02-01 08:00:00"),
        fila(contrato_id="0000000003", saldo="80.10", fecha_carga="2025-02-05 08:00:00"),
        fila(contrato_id="0000000002", saldo="0.00", estatus="", fecha_carga="2025-02-01 08:00:00"),
        fila(contrato_id="0000000002", promotor_id=" p0001", saldo="12.30", fecha_carga="2025-02-06 08:00:00"),
        fila(contrato_id="0000000004", fecha_corte=""),
        fila(contrato_id="0000000003", fecha_corte="2025-02-28", fecha_carga="2025-03-01 08:00:00"),
        fila(contrato_id="0000000003", saldo="80.10", fecha_carga="2025-02-05 08:00:00", estatus="LIQUIDADO"),
    ]
    resultado = gen.aplicar_reglas(filas)
    assert resultado == reglas_referencia(filas)


def test_criterio_5_valores_de_decisiones_y_bridge_son_str(gen):
    decisiones, bridge = gen.aplicar_reglas([fila(), fila(promotor_id="P0002", estatus="")])
    for d in decisiones:
        assert set(d) == set(COLUMNAS_ESPERADO)
        assert all(isinstance(v, str) for v in d.values())
    for b in bridge:
        assert set(b) == set(COLUMNAS_BRIDGE)
        assert all(isinstance(v, str) for v in b.values())


def test_criterio_5_primera_y_ultima_actualizacion(gen):
    filas = [
        fila(saldo="10.00", fecha_carga="2025-02-03 08:00:00"),
        fila(saldo="20.00", fecha_carga="2025-02-01 07:30:00"),  # la más antigua
        fila(promotor_id="p0001 ", cliente_id="00000009", saldo="1234.50", estatus="", fecha_carga="2025-02-07 18:45:10"),
        fila(saldo="20.00", fecha_carga="2025-02-01 07:30:00"),  # duplicado exacto
        fila(promotor_id="", fecha_carga="2025-01-31 23:59:59"),  # llave nula
    ]
    decisiones, bridge = gen.aplicar_reglas(filas)
    # La ganadora es la disfrazada. Las otras dos pierden con su llave limpia,
    # así que su motivo es sustituido_por_mas_reciente (el motivo describe a la perdedora).
    assert motivos(decisiones) == [
        "sustituido_por_mas_reciente",
        "sustituido_por_mas_reciente",
        "ganador",
        "duplicado_exacto",
        "llave_nula",
    ]
    assert bridge == [
        {
            "contrato_id": "0000000001",
            "fecha_corte": "2025-01-31",
            "promotor_id": "P0001",
            "cliente_id": "00000009",
            "saldo": "1234.50",
            "estatus": "",
            "primera_actualizacion": "2025-02-01 07:30:00",
            "ultima_actualizacion": "2025-02-07 18:45:10",
        }
    ]


def test_criterio_5_bridge_ordenado_por_llave_normalizada(gen):
    filas = [
        fila(contrato_id="0000000009"),
        fila(contrato_id="0000000002", fecha_corte="2025-02-28"),
        fila(contrato_id="0000000002", promotor_id="P0003"),
        fila(contrato_id="0000000002"),
    ]
    _, bridge = gen.aplicar_reglas(filas)
    llaves = [llave_cruda(b) for b in bridge]
    assert llaves == [
        ("0000000002", "2025-01-31", "P0001"),
        ("0000000002", "2025-01-31", "P0003"),
        ("0000000002", "2025-02-28", "P0001"),
        ("0000000009", "2025-01-31", "P0001"),
    ]


def test_criterio_5_bridge_del_dataset_ordenado(datos_inyectados):
    llaves = [llave_cruda(b) for b in datos_inyectados["bridge"]]
    assert llaves == sorted(llaves)


# ---------------------------------------------------------------------------
# Criterio 6: los registros sin duplicar tienen llave única
# ---------------------------------------------------------------------------


def test_criterio_6_sin_inyecciones_no_se_repite_llave(datos_limpios):
    llaves = [llave_norm(f) for f in datos_limpios["modelo"]]
    assert len(llaves) == len(set(llaves)) == 1000


def test_criterio_6_ganadoras_tienen_llave_unica_y_una_fila_por_llave_en_bridge(datos_inyectados):
    modelo = datos_inyectados["modelo"]
    ganadoras = [llave_norm(modelo[int(d["fila"]) - 1]) for d in datos_inyectados["esperado"] if d["motivo"] == "ganador"]
    assert len(ganadoras) == len(set(ganadoras)) == 1000
    llaves_bridge = [llave_cruda(b) for b in datos_inyectados["bridge"]]
    assert len(llaves_bridge) == len(set(llaves_bridge))
    assert set(llaves_bridge) == set(ganadoras)


# ---------------------------------------------------------------------------
# Criterio 7: solo datos sintéticos
# ---------------------------------------------------------------------------


def test_criterio_7_ids_tienen_formato_sintetico(datos_inyectados):
    for f in datos_inyectados["modelo"]:
        contrato, fecha, promotor = llave_norm(f)
        assert contrato == "" or RE_CONTRATO.match(contrato), f
        assert fecha == "" or es_fin_de_mes(fecha), f
        assert promotor == "" or RE_PROMOTOR.match(promotor), f
        assert RE_CLIENTE.match(f["cliente_id"]), f
        assert f["estatus"] in ESTATUS or f["estatus"] == "", f


def test_criterio_7_sin_letras_en_contrato_ni_cliente(datos_inyectados):
    for f in datos_inyectados["modelo"]:
        assert not re.search(r"[A-Za-z]", f["contrato_id"]), f
        assert not re.search(r"[A-Za-z]", f["cliente_id"]), f


def test_criterio_7_sin_texto_libre_en_ninguna_columna(datos_inyectados):
    """Ninguna columna admite nombres: solo dígitos, fechas, importes o el catálogo."""
    for f in datos_inyectados["modelo"]:
        assert re.fullmatch(r"[\d ]*", f["contrato_id"]), f
        assert re.fullmatch(r"\d{8}", f["cliente_id"]), f
        assert re.fullmatch(r"\s*[Pp]?\d{0,4}\s*", f["promotor_id"]), f
        assert es_saldo_valido(f["saldo"]), f
        assert es_timestamp_valido(f["fecha_carga"]), f
