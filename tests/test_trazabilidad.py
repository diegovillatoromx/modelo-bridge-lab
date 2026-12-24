"""Pruebas del verificador de trazabilidad de commits de agentes (issue #17).

Cada test lleva en su nombre el número del criterio de aceptación que cubre
(``test_criterio_N_...``). Los criterios 1, 2 y 9 son de documentación y se
prueban leyendo ``CLAUDE.md``. El criterio 10 (los commits de este PR cumplen la
regla) lo verifica el orquestador y no tiene test.

Para los demás criterios cada test crea un repositorio de git sintético en
``tmp_path``: un commit base en ``main`` con la estructura del laboratorio
(contenido inventado) y luego commits nuevos en una rama ``feature``. Autor y
committer se fijan con variables de entorno en cada commit, sin depender de la
configuración global de git.

El módulo se obtiene con el fixture ``traz`` (``importlib``) para que, mientras
``modelo_bridge_lab.trazabilidad`` no exista, cada test falle por separado en
lugar de romper la recolección de todo el archivo.
"""

import importlib
import os
import subprocess
from pathlib import Path

import pytest

MODULO = "modelo_bridge_lab.trazabilidad"
RAIZ = Path(__file__).resolve().parents[1]
CLAUDE_MD = RAIZ / "CLAUDE.md"

# Valores esperados, escritos aquí a mano (no se copian del módulo).
TRAILERS = (
    "Agent-Role",
    "Agent-Provider",
    "Model",
    "Agent-Spec",
    "Issue",
    "Requested-By",
)
SPEC_DE_ROL = {
    "tester": ".claude/agents/tester.md",
    "implementador": ".claude/agents/implementador.md",
    "contexto": ".claude/agents/contexto.md",
    "orquestador": "CLAUDE.md",
}
CORREO_DIEGO = "107954399+diegovillatoromx@users.noreply.github.com"

# Autores sintéticos.
CLAUDE = ("Claude", "noreply@anthropic.com")
BOT = ("Bot Ejemplo", "bot@ejemplo.test")
DIEGO = ("Diego VillatoroMx", CORREO_DIEGO)

# Estructura del commit base en main (contenido inventado).
ARCHIVOS_BASE = {
    "CLAUDE.md": "# Reglas de prueba\n\nInstrucciones inventadas del orquestador.\n",
    ".claude/agents/tester.md": "Instrucciones inventadas del tester.\n",
    ".claude/agents/implementador.md": "Instrucciones inventadas del implementador.\n",
    ".claude/agents/contexto.md": "Instrucciones inventadas de contexto.\n",
    "tests/test_base.py": "def test_base():\n    assert 1 + 1 == 2\n",
    "src/paquete_demo/__init__.py": "",
    "src/paquete_demo/modulo.py": "VALOR = 42\n",
    "pyproject.toml": '[project]\nname = "paquete-demo"\nversion = "0.0.1"\n',
    "README.md": "# Paquete demo\n",
    "CHANGELOG.md": "# Cambios\n",
}


# ---------------------------------------------------------------------------
# Fixtures y ayudantes
# ---------------------------------------------------------------------------


@pytest.fixture
def traz():
    """Importa el módulo bajo prueba (falla por test si aún no existe)."""
    return importlib.import_module(MODULO)


def _env(autor=CLAUDE):
    nombre, correo = autor
    env = dict(os.environ)
    env.update(
        {
            "GIT_CONFIG_GLOBAL": "/dev/null",
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_AUTHOR_NAME": nombre,
            "GIT_AUTHOR_EMAIL": correo,
            "GIT_COMMITTER_NAME": nombre,
            "GIT_COMMITTER_EMAIL": correo,
        }
    )
    return env


def git(repo, *args, autor=CLAUDE):
    """Corre git en ``repo`` y devuelve la salida sin espacios al final."""
    resultado = subprocess.run(
        ["git", "-c", "commit.gpgsign=false", *args],
        cwd=repo,
        env=_env(autor),
        capture_output=True,
        text=True,
        check=True,
    )
    return resultado.stdout.strip()


def escribir(repo, archivos):
    """Escribe archivos; un valor ``None`` borra el archivo."""
    for ruta, contenido in archivos.items():
        destino = Path(repo) / ruta
        if contenido is None:
            if destino.exists():
                git(repo, "rm", "-q", ruta)
            continue
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_text(contenido, encoding="utf-8")


def sha(repo, ref="HEAD"):
    return git(repo, "rev-parse", ref)


def commit_crudo(repo, mensaje, autor=CLAUDE, archivos=None):
    """Hace un commit con el mensaje tal cual (sin trailers añadidos)."""
    if archivos:
        escribir(repo, archivos)
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "--allow-empty", "-m", mensaje, autor=autor)
    return sha(repo)


def commit_agente(
    repo,
    rol,
    archivos=None,
    *,
    autor=CLAUDE,
    quitar=(),
    valores=None,
    co_autores=(),
    antes_de_add=None,
):
    """Hace un commit de agente con los 6 trailers correctos para ``rol``.

    - ``archivos``: dict ruta -> contenido (``None`` borra el archivo).
    - ``antes_de_add``: función opcional que recibe ``repo`` (por ejemplo para
      un ``git mv``) y se llama antes de ``git add``.
    - ``quitar``: nombres de trailers que no se escriben.
    - ``valores``: dict trailer -> valor que reemplaza el valor correcto.
    - ``co_autores``: líneas extra ``Co-Authored-By`` (solo el valor).

    El hash de ``Agent-Spec`` se calcula después de ``git add`` con
    ``git rev-parse :<ruta>``, es decir, la versión del archivo en ese commit.
    Devuelve el sha completo del commit.
    """
    if archivos:
        escribir(repo, archivos)
    if antes_de_add:
        antes_de_add(repo)
    git(repo, "add", "-A")

    valores = valores or {}
    correctos = {
        "Agent-Role": rol,
        "Agent-Provider": "anthropic" if autor == CLAUDE else "github",
        "Model": "modelo-sintetico-1",
        "Issue": "#99",
        "Requested-By": "usuario-ejemplo",
    }
    if "Agent-Spec" not in valores:
        # Solo se calcula si el test no da su propio valor (el archivo podría
        # no existir en este commit).
        ruta_spec = SPEC_DE_ROL.get(rol, SPEC_DE_ROL["tester"])
        hash_spec = git(repo, "rev-parse", f":{ruta_spec}")
        correctos["Agent-Spec"] = f"{ruta_spec}@{hash_spec}"
    correctos.update(valores)

    lineas = [f"{t}: {correctos[t]}".rstrip() for t in TRAILERS if t not in quitar]
    lineas += [f"Co-Authored-By: {c}" for c in co_autores]
    mensaje = f"cambio sintético de {rol}\n\nCuerpo inventado del commit."
    if lineas:
        mensaje += "\n\n" + "\n".join(lineas)
    git(repo, "commit", "-q", "--allow-empty", "-m", mensaje, autor=autor)
    return sha(repo)


@pytest.fixture
def repo(tmp_path):
    """Repo sintético con un commit base en main y la rama feature creada."""
    ruta = tmp_path / "repo"
    ruta.mkdir()
    git(ruta, "init", "-q", "-b", "main")
    commit_crudo(ruta, "estructura base sintética", autor=DIEGO, archivos=ARCHIVOS_BASE)
    git(ruta, "checkout", "-q", "-b", "feature")
    return ruta


def base(repo):
    return sha(repo, "main")


def hallazgos(traz, repo, desde=None, hasta="HEAD"):
    desde = desde or base(repo)
    return traz.verificar_rango(desde, sha(repo, hasta), repo)


def tipos(lista):
    return {h.tipo for h in lista}


def de_tipo(lista, tipo):
    return [h for h in lista if h.tipo == tipo]


# ---------------------------------------------------------------------------
# Constantes públicas del módulo
# ---------------------------------------------------------------------------


def test_criterio_1_trailers_en_orden(traz):
    assert tuple(traz.TRAILERS) == TRAILERS


def test_criterio_2_y_6_roles_y_sus_agent_spec(traz):
    assert dict(traz.ROLES) == SPEC_DE_ROL


def test_criterio_3_correo_humano_de_diego(traz):
    assert CORREO_DIEGO in traz.CORREOS_HUMANOS


def test_criterio_4_hallazgo_tiene_commit_tipo_detalle(traz):
    h = traz.Hallazgo(commit="a" * 40, tipo="trailer_faltante", detalle="falta Model")
    assert (h.commit, h.tipo, h.detalle) == ("a" * 40, "trailer_faltante", "falta Model")


# ---------------------------------------------------------------------------
# Criterios 1, 2 y 9: documentación en CLAUDE.md
# ---------------------------------------------------------------------------


@pytest.fixture
def claude_md():
    return CLAUDE_MD.read_text(encoding="utf-8")


@pytest.mark.parametrize("trailer", TRAILERS)
def test_criterio_1_claude_md_menciona_trailer(claude_md, trailer):
    assert trailer in claude_md


def test_criterio_1_claude_md_explica_unknown_y_ruta_hash(claude_md):
    assert "unknown" in claude_md
    assert "ruta@hash" in claude_md
    assert "nunca se inventa" in claude_md


def test_criterio_2_claude_md_define_orquestador_con_spec_en_claude_md(claude_md):
    filas = [
        linea
        for linea in claude_md.splitlines()
        if "orquestador" in linea and "CLAUDE.md" in linea and linea.lstrip().startswith("|")
    ]
    assert filas, "falta la fila del rol orquestador con Agent-Spec en CLAUDE.md"


def test_criterio_3_claude_md_documenta_quien_es_humano(claude_md):
    assert CORREO_DIEGO in claude_md
    assert "Co-Authored-By" in claude_md


def test_criterio_9_claude_md_documenta_el_limite_del_check(claude_md):
    assert ".github/workflows/" in claude_md
    assert "src/modelo_bridge_lab/trazabilidad.py" in claude_md
    assert "al inicio" in claude_md
    assert "descripción del PR" in claude_md


# ---------------------------------------------------------------------------
# Casos válidos: sin hallazgos
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "rol, archivos",
    [
        ("tester", {"tests/test_nuevo.py": "def test_x():\n    pass\n"}),
        ("implementador", {"src/paquete_demo/nuevo.py": "X = 1\n"}),
        ("implementador", {"pyproject.toml": '[project]\nname = "paquete-demo"\nversion = "0.0.2"\n'}),
        ("implementador", {"src/paquete_demo/otro.py": "Y = 2\n", "pyproject.toml": "# cambio\n"}),
        ("contexto", {"README.md": "# Paquete demo\n\nMás texto.\n"}),
        ("contexto", {"CHANGELOG.md": "# Cambios\n\n- algo nuevo\n"}),
        ("orquestador", {"CLAUDE.md": "# Reglas de prueba\n\nRegla nueva.\n"}),
        ("orquestador", {".github/workflows/x.yml": "name: x\n"}),
        ("orquestador", {".claude/agents/tester.md": "Instrucciones nuevas del tester.\n"}),
    ],
)
def test_criterio_6_rol_en_sus_carpetas_no_tiene_hallazgos(traz, repo, rol, archivos):
    commit_agente(repo, rol, archivos)
    assert hallazgos(traz, repo) == []


def test_criterio_5_orquestador_cambia_claude_md_con_hash_nuevo(traz, repo):
    """Si el commit cambia su propio Agent-Spec, va el hash de la versión nueva."""
    commit_agente(repo, "orquestador", {"CLAUDE.md": "# Reglas\n\nVersión nueva.\n"})
    assert hallazgos(traz, repo) == []


def test_criterio_1_valores_unknown_son_validos(traz, repo):
    commit_agente(
        repo,
        "tester",
        {"tests/test_unknown.py": "def test_y():\n    pass\n"},
        valores={
            "Agent-Provider": "unknown",
            "Model": "unknown",
            "Issue": "unknown",
            "Requested-By": "unknown",
        },
    )
    assert hallazgos(traz, repo) == []


def test_criterio_3_agente_de_otro_proveedor_valido(traz, repo):
    commit_agente(
        repo,
        "implementador",
        {"src/paquete_demo/bot.py": "Z = 3\n"},
        autor=BOT,
        valores={"Agent-Provider": "github"},
    )
    assert hallazgos(traz, repo) == []


def test_criterio_3_clasifica_commit_de_agente(traz, repo):
    c = commit_agente(repo, "tester", {"tests/test_z.py": "def test_z():\n    pass\n"})
    assert traz.clasificar_commit(c, repo) == "agente"


def test_criterio_8_varios_commits_validos_sin_hallazgos(traz, repo):
    commit_agente(repo, "tester", {"tests/test_a.py": "def test_a():\n    pass\n"})
    commit_agente(repo, "implementador", {"src/paquete_demo/a.py": "A = 1\n"})
    commit_agente(repo, "contexto", {"README.md": "# Demo\n\nUso.\n"})
    assert hallazgos(traz, repo) == []


# ---------------------------------------------------------------------------
# Criterio 4: trailers faltantes
# ---------------------------------------------------------------------------


def test_criterio_4_commit_de_agente_sin_ningun_trailer_falla(traz, repo):
    c = commit_crudo(
        repo,
        "cambio sin trailers\n\nCuerpo inventado.",
        autor=CLAUDE,
        archivos={"tests/test_sin.py": "def test_s():\n    pass\n"},
    )
    lista = hallazgos(traz, repo)
    faltantes = de_tipo(lista, "trailer_faltante")
    assert len(faltantes) == 6
    assert all(h.commit == c for h in faltantes)
    for trailer in TRAILERS:
        assert any(trailer in h.detalle for h in faltantes), trailer
    assert traz.main(["--base", base(repo), "--head", c, "--repo", str(repo)]) == 1


def test_criterio_4_agente_sin_trailers_de_otro_proveedor_falla(traz, repo):
    commit_crudo(
        repo,
        "cambio del bot",
        autor=BOT,
        archivos={"src/paquete_demo/b.py": "B = 1\n"},
    )
    assert len(de_tipo(hallazgos(traz, repo), "trailer_faltante")) == 6


@pytest.mark.parametrize("trailer", TRAILERS)
def test_criterio_4_falta_un_trailer(traz, repo, trailer):
    c = commit_agente(
        repo,
        "tester",
        {"tests/test_falta.py": "def test_f():\n    pass\n"},
        quitar=(trailer,),
    )
    faltantes = de_tipo(hallazgos(traz, repo), "trailer_faltante")
    assert len(faltantes) == 1
    assert faltantes[0].commit == c
    assert trailer in faltantes[0].detalle


@pytest.mark.parametrize("trailer", ["Agent-Provider", "Model", "Issue", "Requested-By"])
def test_criterio_4_trailer_con_valor_vacio(traz, repo, trailer):
    commit_agente(
        repo,
        "tester",
        {"tests/test_vacio.py": "def test_v():\n    pass\n"},
        valores={trailer: ""},
    )
    assert "trailer_faltante" in tipos(hallazgos(traz, repo))


# ---------------------------------------------------------------------------
# Criterio 5: Agent-Spec
# ---------------------------------------------------------------------------

ARCHIVO_TEST = {"tests/test_spec.py": "def test_spec():\n    pass\n"}


def test_criterio_5_hash_incorrecto(traz, repo):
    commit_agente(
        repo,
        "tester",
        ARCHIVO_TEST,
        valores={"Agent-Spec": ".claude/agents/tester.md@" + "0" * 40},
    )
    assert "agent_spec" in tipos(hallazgos(traz, repo))


def test_criterio_5_hash_de_version_anterior(traz, repo):
    """El orquestador cambia tester.md; el tester usa el hash de la versión vieja."""
    hash_viejo = sha(repo, "main:.claude/agents/tester.md")
    commit_agente(repo, "orquestador", {".claude/agents/tester.md": "Versión nueva.\n"})
    c = commit_agente(
        repo,
        "tester",
        ARCHIVO_TEST,
        valores={"Agent-Spec": f".claude/agents/tester.md@{hash_viejo}"},
    )
    lista = hallazgos(traz, repo)
    assert [h.commit for h in lista if h.tipo == "agent_spec"] == [c]


def test_criterio_5_orquestador_cambia_claude_md_con_hash_viejo(traz, repo):
    hash_viejo = sha(repo, "main:CLAUDE.md")
    commit_agente(
        repo,
        "orquestador",
        {"CLAUDE.md": "# Reglas\n\nOtra versión.\n"},
        valores={"Agent-Spec": f"CLAUDE.md@{hash_viejo}"},
    )
    assert "agent_spec" in tipos(hallazgos(traz, repo))


def test_criterio_5_ruta_de_otro_rol(traz, repo):
    hash_impl = sha(repo, "main:.claude/agents/implementador.md")
    commit_agente(
        repo,
        "tester",
        ARCHIVO_TEST,
        valores={"Agent-Spec": f".claude/agents/implementador.md@{hash_impl}"},
    )
    assert "agent_spec" in tipos(hallazgos(traz, repo))


def test_criterio_5_ruta_inexistente(traz, repo):
    commit_agente(
        repo,
        "tester",
        ARCHIVO_TEST,
        valores={"Agent-Spec": ".claude/agents/no-existe.md@" + "1" * 40},
    )
    assert "agent_spec" in tipos(hallazgos(traz, repo))


def test_criterio_5_ruta_del_rol_borrada_en_ese_commit(traz, repo):
    """La ruta es la del rol, pero el archivo ya no existe en ese commit."""
    hash_viejo = sha(repo, "main:.claude/agents/tester.md")
    commit_agente(repo, "orquestador", {".claude/agents/tester.md": None})
    commit_agente(
        repo,
        "tester",
        ARCHIVO_TEST,
        valores={"Agent-Spec": f".claude/agents/tester.md@{hash_viejo}"},
    )
    assert "agent_spec" in tipos(hallazgos(traz, repo))


def test_criterio_5_agent_spec_sin_arroba(traz, repo):
    commit_agente(
        repo,
        "tester",
        ARCHIVO_TEST,
        valores={"Agent-Spec": ".claude/agents/tester.md"},
    )
    assert "agent_spec" in tipos(hallazgos(traz, repo))


def test_criterio_5_agent_spec_unknown(traz, repo):
    commit_agente(repo, "tester", ARCHIVO_TEST, valores={"Agent-Spec": "unknown"})
    assert "agent_spec" in tipos(hallazgos(traz, repo))


# ---------------------------------------------------------------------------
# Agent-Role inválido
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("rol", ["unknown", "revisor", "rol-inventado"])
def test_criterio_6_agent_role_invalido(traz, repo, rol):
    commit_agente(repo, rol, ARCHIVO_TEST)
    assert "rol_invalido" in tipos(hallazgos(traz, repo))


# ---------------------------------------------------------------------------
# Criterio 6: carpetas del rol
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "rol, archivos",
    [
        ("tester", {"src/paquete_demo/modulo.py": "VALOR = 43\n"}),
        ("tester", {"tests/test_ok.py": "def test_ok():\n    pass\n", "pyproject.toml": "# x\n"}),
        ("implementador", {"tests/test_base.py": "def test_base():\n    assert True\n"}),
        ("implementador", {"README.md": "# Paquete demo\n\nCambio.\n"}),
        ("contexto", {"docs/otro.md": "Documento inventado.\n"}),
        ("contexto", {"CLAUDE.md": "# Reglas\n\nCambio de contexto.\n"}),
        ("orquestador", {"src/paquete_demo/modulo.py": "VALOR = 44\n"}),
        ("orquestador", {"tests/test_base.py": "def test_base():\n    pass\n"}),
        ("orquestador", {"README.md": "# Demo\n\nCambio del orquestador.\n"}),
        ("orquestador", {"pyproject.toml": "# cambio del orquestador\n"}),
    ],
)
def test_criterio_6_rol_fuera_de_sus_carpetas(traz, repo, rol, archivos):
    c = commit_agente(repo, rol, archivos)
    lista = hallazgos(traz, repo)
    assert [h.commit for h in lista if h.tipo == "carpeta"] != []
    assert all(h.commit == c for h in de_tipo(lista, "carpeta"))


def test_criterio_6_tester_mueve_archivo_de_src_a_tests(traz, repo):
    def mover(r):
        git(r, "mv", "src/paquete_demo/modulo.py", "tests/modulo.py")

    commit_agente(repo, "tester", antes_de_add=mover)
    assert "carpeta" in tipos(hallazgos(traz, repo))


def test_criterio_6_tester_borra_archivo_de_src(traz, repo):
    commit_agente(repo, "tester", {"src/paquete_demo/modulo.py": None})
    assert "carpeta" in tipos(hallazgos(traz, repo))


def test_criterio_6_implementador_no_puede_tocar_carpeta_con_prefijo_parecido(traz, repo):
    """``src_extra/`` no es ``src/``: la comparación es por carpeta completa."""
    commit_agente(repo, "implementador", {"src_extra/x.py": "X = 1\n"})
    assert "carpeta" in tipos(hallazgos(traz, repo))


# Rutas con acentos o espacios. Con ``core.quotePath`` en su valor por defecto
# (``true``), ``git diff --name-only`` entrecomilla las rutas con caracteres no
# ASCII: ``src/ñ.py`` sale como ``"src/\303\261.py"``, que ya no empieza con
# ``src/``. El verificador debe ver la ruta real. Se fija ``core.quotePath=true``
# en el repo de prueba para que el resultado no dependa de la configuración
# global de quien corre los tests (en el runner de CI es el valor por defecto).


def _con_quotepath_por_defecto(repo):
    git(repo, "config", "core.quotePath", "true")


def test_criterio_6_orquestador_crea_archivo_con_acento_en_src(traz, repo):
    _con_quotepath_por_defecto(repo)
    c = commit_agente(repo, "orquestador", {"src/paquete_demo/módulo_ñ.py": "Z = 3\n"})
    carpeta = de_tipo(hallazgos(traz, repo), "carpeta")
    assert carpeta != []
    assert all(h.commit == c for h in carpeta)


def test_criterio_6_orquestador_crea_archivo_con_acento_en_tests(traz, repo):
    _con_quotepath_por_defecto(repo)
    c = commit_agente(repo, "orquestador", {"tests/prueba_ñ.py": "def test_n():\n    pass\n"})
    carpeta = de_tipo(hallazgos(traz, repo), "carpeta")
    assert carpeta != []
    assert all(h.commit == c for h in carpeta)


def test_criterio_6_implementador_crea_archivo_con_acento_en_src(traz, repo):
    _con_quotepath_por_defecto(repo)
    commit_agente(repo, "implementador", {"src/paquete_demo/módulo_ñ.py": "Z = 3\n"})
    assert hallazgos(traz, repo) == []


def test_criterio_6_tester_crea_archivo_con_acento_en_tests(traz, repo):
    _con_quotepath_por_defecto(repo)
    commit_agente(repo, "tester", {"tests/prueba_ñ.py": "def test_n():\n    pass\n"})
    assert hallazgos(traz, repo) == []


def test_criterio_6_implementador_crea_archivo_con_espacio_en_src(traz, repo):
    _con_quotepath_por_defecto(repo)
    commit_agente(repo, "implementador", {"src/paquete_demo/modulo nuevo.py": "W = 4\n"})
    assert hallazgos(traz, repo) == []


# ---------------------------------------------------------------------------
# Criterios 3 y 7: humanos y merges exentos
# ---------------------------------------------------------------------------


def test_criterio_3_humano_sin_trailers_en_src_queda_exento(traz, repo):
    c = commit_crudo(
        repo,
        "ajuste manual\n\nCuerpo inventado.",
        autor=DIEGO,
        archivos={"src/paquete_demo/modulo.py": "VALOR = 7\n"},
    )
    assert traz.clasificar_commit(c, repo) == "humano"
    assert hallazgos(traz, repo) == []


def test_criterio_3_humano_con_coautor_humano_sigue_exento(traz, repo):
    c = commit_crudo(
        repo,
        "ajuste en pareja\n\nCo-Authored-By: Ana Ejemplo <ana@ejemplo.test>",
        autor=DIEGO,
        archivos={"README.md": "# Demo\n\nEn pareja.\n"},
    )
    assert traz.clasificar_commit(c, repo) == "humano"
    assert hallazgos(traz, repo) == []


@pytest.mark.parametrize(
    "linea",
    [
        "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>",
        "Co-authored-by: GitHub Copilot <copilot@ejemplo.test>",
        "co-authored-by: Asistente <asistente@openai.ejemplo>",
        "Co-Authored-By: Gemini <gemini@ejemplo.test>",
    ],
)
def test_criterio_3_autor_diego_con_ia_coautora_es_agente(traz, repo, linea):
    c = commit_crudo(
        repo,
        f"cambio con ayuda\n\nCuerpo inventado.\n\n{linea}",
        autor=DIEGO,
        archivos={"src/paquete_demo/modulo.py": "VALOR = 8\n"},
    )
    assert traz.clasificar_commit(c, repo) == "agente"
    faltantes = de_tipo(hallazgos(traz, repo), "trailer_faltante")
    assert len(faltantes) == 6


def test_criterio_3_nombre_diego_con_otro_correo_es_agente(traz, repo):
    impostor = ("Diego VillatoroMx", "diego@ejemplo.test")
    c = commit_crudo(
        repo,
        "cambio sin trailers",
        autor=impostor,
        archivos={"src/paquete_demo/modulo.py": "VALOR = 9\n"},
    )
    assert traz.clasificar_commit(c, repo) == "agente"
    assert "trailer_faltante" in tipos(hallazgos(traz, repo))


def test_criterio_7_merge_sin_trailers_queda_exento(traz, repo):
    git(repo, "checkout", "-q", "-b", "lateral")
    commit_agente(repo, "tester", {"tests/test_lateral.py": "def test_l():\n    pass\n"})
    git(repo, "checkout", "-q", "feature")
    commit_agente(repo, "implementador", {"src/paquete_demo/c.py": "C = 1\n"})
    git(repo, "merge", "-q", "--no-ff", "lateral", "-m", "Merge rama lateral", autor=CLAUDE)
    merge = sha(repo)

    assert len(git(repo, "rev-list", "--parents", "-n", "1", merge).split()) == 3
    assert traz.clasificar_commit(merge, repo) == "merge"
    assert hallazgos(traz, repo) == []


# ---------------------------------------------------------------------------
# Criterio 8: solo los commits nuevos
# ---------------------------------------------------------------------------


def test_criterio_8_commit_malo_anterior_a_la_base_no_se_revisa(traz, repo):
    git(repo, "checkout", "-q", "main")
    commit_crudo(
        repo,
        "commit viejo de agente sin trailers",
        autor=CLAUDE,
        archivos={"src/paquete_demo/viejo.py": "V = 1\n"},
    )
    git(repo, "checkout", "-q", "-B", "feature", "main")
    commit_agente(repo, "tester", {"tests/test_nuevo.py": "def test_n():\n    pass\n"})
    assert hallazgos(traz, repo) == []


def test_criterio_8_solo_revisa_base_head(traz, repo):
    malo = commit_crudo(
        repo,
        "malo sin trailers",
        autor=CLAUDE,
        archivos={"src/paquete_demo/m.py": "M = 1\n"},
    )
    commit_agente(repo, "tester", {"tests/test_bueno.py": "def test_b():\n    pass\n"})
    # Con base = malo, el commit malo queda fuera del rango.
    assert hallazgos(traz, repo, desde=malo) == []
    # Con base = main, sí entra.
    assert {h.commit for h in hallazgos(traz, repo)} == {malo}


def test_criterio_8_con_commits_buenos_y_malos_solo_el_malo(traz, repo):
    bueno1 = commit_agente(repo, "tester", {"tests/test_1.py": "def test_1():\n    pass\n"})
    malo = commit_agente(repo, "tester", {"src/paquete_demo/m.py": "M = 2\n"})
    bueno2 = commit_agente(repo, "implementador", {"src/paquete_demo/m.py": "M = 3\n"})
    lista = hallazgos(traz, repo)
    commits = {h.commit for h in lista}
    assert commits == {malo}
    assert bueno1 not in commits and bueno2 not in commits


# ---------------------------------------------------------------------------
# main()
# ---------------------------------------------------------------------------


def test_criterio_4_main_devuelve_0_con_rango_valido(traz, repo):
    commit_agente(repo, "tester", {"tests/test_main.py": "def test_m():\n    pass\n"})
    argv = ["--base", base(repo), "--head", sha(repo), "--repo", str(repo)]
    assert traz.main(argv) == 0


def test_criterio_6_main_devuelve_1_con_rango_invalido(traz, repo):
    commit_agente(repo, "tester", {"src/paquete_demo/modulo.py": "VALOR = 0\n"})
    argv = ["--base", base(repo), "--head", sha(repo), "--repo", str(repo)]
    assert traz.main(argv) == 1
