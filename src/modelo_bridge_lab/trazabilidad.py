"""Verificador de trazabilidad de commits de agentes (issue #17).

¿Qué problema resuelve?
    En este laboratorio varios agentes (tester, implementador, contexto y el
    orquestador) hacen commits. Para saber después quién hizo qué, con qué
    instrucciones y para qué issue, cada commit de agente termina con seis
    *trailers* (líneas ``Clave: valor`` en el último párrafo del mensaje)::

        Agent-Role: tester
        Agent-Provider: anthropic
        Model: unknown
        Agent-Spec: .claude/agents/tester.md@<hash del archivo en ese commit>
        Issue: #17
        Requested-By: diegovillatoromx

    Este módulo revisa los commits nuevos de un PR y avisa si algo no cuadra.

¿Qué revisa?
    Solo los commits de ``git rev-list base..head`` (los nuevos del PR; los
    anteriores nunca se revisan ni se reescriben). Cada commit se clasifica:

    - ``merge``: tiene más de un padre. Queda exento.
    - ``humano``: el correo del autor está en ``CORREOS_HUMANOS`` y ningún
      ``Co-Authored-By`` menciona una IA. Queda exento.
    - ``agente``: cualquier otro. Se le revisa:

      1. Que estén los seis trailers y no estén vacíos (``unknown`` vale).
      2. Que ``Agent-Role`` sea uno de los cuatro roles de ``ROLES``.
      3. Que ``Agent-Spec`` tenga la forma ``ruta@hash``, que la ruta sea la
         del rol y que el hash sea el del archivo real en ese commit
         (``git rev-parse <sha>:<ruta>``).
      4. Que todos los archivos tocados (creados, cambiados, borrados o
         movidos) estén en las carpetas del rol.

    Cada problema se devuelve como un ``Hallazgo``.

Decisiones que conviene saber:
    - Los trailers se leen con el propio git
      (``git log -1 --format=%(trailers:only,unfold)``), así que solo cuentan
      los del último párrafo del mensaje, igual que para GitHub.
    - Las claves se comparan sin distinguir mayúsculas (git hace lo mismo).
    - Si un trailer aparece repetido, se usa **el último**.
    - Si falta ``Agent-Role`` o no es válido, no se revisan ni ``Agent-Spec``
      ni las carpetas, porque sin rol no se sabe qué esperar.
    - Para decidir si un commit es humano, ``Co-Authored-By`` se busca en
      **todo** el mensaje, no solo en los trailers. Así es más estricto: una
      IA coautora en cualquier parte del mensaje hace que el commit cuente
      como de agente.

Uso desde la terminal::

    python -m modelo_bridge_lab.trazabilidad --base main --head HEAD

Devuelve 0 si no hay hallazgos y 1 si hay al menos uno.

Límite: este archivo corre con el código del propio PR. Un PR que lo cambie
podría debilitarlo; por eso esos PR se avisan al inicio de su descripción para
que se revisen línea por línea (ver ``CLAUDE.md``).
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from dataclasses import dataclass
from os import PathLike
from typing import Union

Repo = Union[str, PathLike]

#: Los seis trailers obligatorios, en el orden en que se escriben.
TRAILERS = (
    "Agent-Role",
    "Agent-Provider",
    "Model",
    "Agent-Spec",
    "Issue",
    "Requested-By",
)

#: Cada rol y la ruta de su archivo de instrucciones (``Agent-Spec``).
ROLES = {
    "tester": ".claude/agents/tester.md",
    "implementador": ".claude/agents/implementador.md",
    "contexto": ".claude/agents/contexto.md",
    "orquestador": "CLAUDE.md",
}

#: Correos de autor que cuentan como humanos (si no hay una IA coautora).
CORREOS_HUMANOS = ("107954399+diegovillatoromx@users.noreply.github.com",)

#: Palabras que, dentro de un ``Co-Authored-By``, indican una IA.
PALABRAS_IA = (
    "claude",
    "anthropic",
    "copilot",
    "openai",
    "chatgpt",
    "gpt",
    "codex",
    "gemini",
    "cursor",
    "devin",
)

# Archivos sueltos (no carpetas) que tienen dueño fijo.
_ARCHIVOS_IMPLEMENTADOR = ("pyproject.toml",)
_ARCHIVOS_CONTEXTO = ("README.md", "CHANGELOG.md")
_CARPETAS_TESTER = ("tests/",)
_CARPETAS_IMPLEMENTADOR = ("src/",)


@dataclass(frozen=True)
class Hallazgo:
    """Un problema encontrado en un commit.

    - ``commit``: sha completo del commit.
    - ``tipo``: ``"trailer_faltante"``, ``"rol_invalido"``, ``"agent_spec"``
      o ``"carpeta"``.
    - ``detalle``: explicación en español para una persona.
    """

    commit: str
    tipo: str
    detalle: str


# ---------------------------------------------------------------------------
# Ayudantes de git
# ---------------------------------------------------------------------------


def _git(repo: Repo, *args: str, check: bool = True) -> subprocess.CompletedProcess:
    """Corre ``git <args>`` dentro de ``repo`` y devuelve el resultado."""
    return subprocess.run(
        ["git", *args],
        cwd=repo,
        capture_output=True,
        text=True,
        check=check,
    )


def _salida(repo: Repo, *args: str) -> str:
    """Corre git y devuelve su salida sin espacios al final."""
    return _git(repo, *args).stdout.strip()


def _padres(sha: str, repo: Repo) -> list[str]:
    """Devuelve la lista de padres del commit (vacía si es el primero)."""
    partes = _salida(repo, "rev-list", "--parents", "-n", "1", sha).split()
    return partes[1:]


def _mensaje(sha: str, repo: Repo) -> str:
    return _git(repo, "log", "-1", "--format=%B", sha).stdout


def _correo_autor(sha: str, repo: Repo) -> str:
    return _salida(repo, "log", "-1", "--format=%ae", sha)


def _leer_trailers(sha: str, repo: Repo) -> dict[str, str]:
    """Lee los trailers del commit con git.

    Devuelve un dict ``clave en minúsculas -> valor sin espacios``. Si una
    clave se repite, gana la última. Un trailer vacío (``Model:``) llega con
    valor ``""``.
    """
    texto = _git(repo, "log", "-1", "--format=%(trailers:only,unfold)", sha).stdout
    trailers: dict[str, str] = {}
    for linea in texto.splitlines():
        if ":" not in linea:
            continue
        clave, valor = linea.split(":", 1)
        trailers[clave.strip().lower()] = valor.strip()
    return trailers


def _archivos_tocados(sha: str, repo: Repo) -> list[str]:
    """Archivos que el commit crea, cambia o borra, comparando con su primer padre.

    Con ``--no-renames`` un archivo movido aparece dos veces: con su ruta
    vieja (borrado) y con la nueva (creado). Así se revisan ambas carpetas.

    Se usa ``-z`` para que git separe las rutas con ``\\0`` y las entregue tal
    cual. Sin ``-z``, git entrecomilla las rutas con caracteres no ASCII
    (``"src/\\303\\261.py"``) según ``core.quotePath``, y la ruta ya no
    empieza con ``src/`` ni ``tests/``: el orquestador podría tocar esas
    carpetas sin que se note y el tester o el implementador fallarían en
    falso. Por la misma razón no se usa ``strip()`` sobre la salida (una ruta
    puede empezar o terminar con espacios): solo se descartan entradas vacías.
    """
    padres = _padres(sha, repo)
    if padres:
        salida = _git(
            repo, "diff", "--name-only", "--no-renames", "-z", padres[0], sha,
        ).stdout
    else:
        salida = _git(
            repo, "diff-tree", "--root", "--no-commit-id", "--name-only",
            "-r", "--no-renames", "-z", sha,
        ).stdout
    return [ruta for ruta in salida.split("\0") if ruta]


# ---------------------------------------------------------------------------
# Clasificación
# ---------------------------------------------------------------------------


def _tiene_coautor_ia(mensaje: str) -> bool:
    """True si alguna línea ``Co-Authored-By`` del mensaje menciona una IA.

    No distingue mayúsculas ni en la clave ni en el valor.
    """
    for linea in mensaje.splitlines():
        if ":" not in linea:
            continue
        clave, valor = linea.split(":", 1)
        if clave.strip().lower() != "co-authored-by":
            continue
        valor = valor.lower()
        if any(palabra in valor for palabra in PALABRAS_IA):
            return True
    return False


def clasificar_commit(sha: str, repo: Repo) -> str:
    """Clasifica un commit como ``"merge"``, ``"humano"`` o ``"agente"``.

    - ``merge``: tiene más de un padre.
    - ``humano``: el correo del autor está en ``CORREOS_HUMANOS`` y ningún
      ``Co-Authored-By`` menciona una IA.
    - ``agente``: todo lo demás (la detección es "al revés": ante la duda,
      se trata como agente).
    """
    if len(_padres(sha, repo)) > 1:
        return "merge"
    correo = _correo_autor(sha, repo).lower()
    humanos = {c.lower() for c in CORREOS_HUMANOS}
    if correo in humanos and not _tiene_coautor_ia(_mensaje(sha, repo)):
        return "humano"
    return "agente"


# ---------------------------------------------------------------------------
# Reglas para commits de agente
# ---------------------------------------------------------------------------


def _bajo(ruta: str, carpetas: tuple[str, ...]) -> bool:
    """True si ``ruta`` está dentro de alguna carpeta (comparando carpeta completa).

    Las carpetas terminan en ``/``, así ``src_extra/x.py`` no cuenta como
    ``src/``.
    """
    return any(ruta.startswith(carpeta) for carpeta in carpetas)


def _ruta_permitida(rol: str, ruta: str) -> bool:
    """Dice si el rol puede tocar esa ruta."""
    if rol == "tester":
        return _bajo(ruta, _CARPETAS_TESTER)
    if rol == "implementador":
        return _bajo(ruta, _CARPETAS_IMPLEMENTADOR) or ruta in _ARCHIVOS_IMPLEMENTADOR
    if rol == "contexto":
        return ruta in _ARCHIVOS_CONTEXTO
    if rol == "orquestador":
        de_otros = (
            _bajo(ruta, _CARPETAS_TESTER + _CARPETAS_IMPLEMENTADOR)
            or ruta in _ARCHIVOS_IMPLEMENTADOR
            or ruta in _ARCHIVOS_CONTEXTO
        )
        return not de_otros
    return False


def _revisar_agent_spec(sha: str, rol: str, valor: str, repo: Repo) -> list[Hallazgo]:
    """Revisa que ``Agent-Spec`` sea ``ruta@hash`` del archivo real del rol."""
    esperada = ROLES[rol]
    if "@" not in valor:
        return [Hallazgo(sha, "agent_spec",
                         f"Agent-Spec «{valor}» no tiene la forma ruta@hash "
                         f"(se esperaba {esperada}@<hash>)")]
    ruta, hash_dado = valor.rsplit("@", 1)
    ruta, hash_dado = ruta.strip(), hash_dado.strip()
    if ruta != esperada:
        return [Hallazgo(sha, "agent_spec",
                         f"Agent-Spec apunta a «{ruta}», pero el rol {rol} usa {esperada}")]
    resultado = _git(repo, "rev-parse", "--verify", "-q", f"{sha}:{ruta}", check=False)
    if resultado.returncode != 0:
        return [Hallazgo(sha, "agent_spec",
                         f"Agent-Spec apunta a {ruta}, que no existe en este commit")]
    hash_real = resultado.stdout.strip()
    if hash_dado.lower() != hash_real.lower():
        return [Hallazgo(sha, "agent_spec",
                         f"el hash de Agent-Spec ({hash_dado}) no coincide con el de "
                         f"{ruta} en este commit ({hash_real})")]
    return []


def _revisar_commit_agente(sha: str, repo: Repo) -> list[Hallazgo]:
    """Aplica las cuatro reglas a un commit de agente."""
    trailers = _leer_trailers(sha, repo)
    lista: list[Hallazgo] = []

    # 1. Los seis trailers presentes y no vacíos.
    for nombre in TRAILERS:
        valor = trailers.get(nombre.lower())
        if valor is None:
            lista.append(Hallazgo(sha, "trailer_faltante", f"falta el trailer {nombre}"))
        elif valor == "":
            lista.append(Hallazgo(sha, "trailer_faltante",
                                  f"el trailer {nombre} está vacío (usa «unknown» si no se conoce)"))

    # 2. Agent-Role válido. Sin rol válido no se puede revisar lo demás.
    rol = trailers.get("agent-role", "")
    if not rol:
        return lista
    if rol not in ROLES:
        lista.append(Hallazgo(sha, "rol_invalido",
                              f"Agent-Role «{rol}» no es un rol válido "
                              f"(roles: {', '.join(ROLES)})"))
        return lista

    # 3. Agent-Spec coherente (si falta o está vacío ya se reportó arriba).
    spec = trailers.get("agent-spec", "")
    if spec:
        lista.extend(_revisar_agent_spec(sha, rol, spec, repo))

    # 4. Carpetas del rol.
    for ruta in _archivos_tocados(sha, repo):
        if not _ruta_permitida(rol, ruta):
            lista.append(Hallazgo(sha, "carpeta",
                                  f"el rol {rol} no puede tocar {ruta}"))
    return lista


# ---------------------------------------------------------------------------
# API pública
# ---------------------------------------------------------------------------


def _commits_del_rango(base: str, head: str, repo: Repo) -> list[str]:
    """Commits de ``base..head``, del más viejo al más nuevo."""
    salida = _salida(repo, "rev-list", "--reverse", f"{base}..{head}")
    return [c for c in salida.splitlines() if c]


def verificar_rango(base: str, head: str, repo: Repo = ".") -> list[Hallazgo]:
    """Revisa los commits de ``base..head`` y devuelve los hallazgos.

    Merges y commits humanos quedan exentos.
    """
    lista: list[Hallazgo] = []
    for sha in _commits_del_rango(base, head, repo):
        if clasificar_commit(sha, repo) == "agente":
            lista.extend(_revisar_commit_agente(sha, repo))
    return lista


def main(argv: list[str] | None = None) -> int:
    """Punto de entrada de la terminal. Devuelve 0 si todo está bien, 1 si no."""
    parser = argparse.ArgumentParser(
        prog="python -m modelo_bridge_lab.trazabilidad",
        description="Revisa los trailers de trazabilidad de los commits de agentes.",
    )
    parser.add_argument("--base", required=True, help="commit o rama base (no se revisa)")
    parser.add_argument("--head", required=True, help="último commit a revisar")
    parser.add_argument("--repo", default=".", help="carpeta del repositorio (por defecto .)")
    args = parser.parse_args(argv)

    commits = _commits_del_rango(args.base, args.head, args.repo)
    total = 0
    for sha in commits:
        clase = clasificar_commit(sha, args.repo)
        hallazgos = _revisar_commit_agente(sha, args.repo) if clase == "agente" else []
        total += len(hallazgos)
        if hallazgos:
            print(f"{sha[:7]} ({clase}):")
            for h in hallazgos:
                print(f"  - [{h.tipo}] {h.detalle}")
        else:
            estado = "ok" if clase == "agente" else "ok (exento)"
            print(f"{sha[:7]} ({clase}): {estado}")

    print(f"\nCommits revisados: {len(commits)}. Hallazgos: {total}.")
    return 1 if total else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
