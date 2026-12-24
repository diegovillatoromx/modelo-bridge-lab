# CLAUDE.md

Este archivo es lo primero que lee cualquier agente de código al entrar al repo.
Aquí están las reglas del laboratorio y una descripción corta de qué hace.

## Qué es este laboratorio

`modelo-bridge-lab` es un laboratorio para aprender cómo trabajan los agentes de código.

Simula el paso de datos entre dos capas:

- **MODELO:** la capa de origen, donde se preparan los registros.
- **BRIDGE:** la capa de destino. Recibe los registros de MODELO y **rechaza los
  duplicados por llave única**: si llega un registro cuya llave ya existe, no se
  inserta.

## Reglas

1. **Nunca hagas push a `main`.** Trabaja siempre en una rama `feature/...`,
   abre un pull request contra `main` y espera. El merge lo hace Diego.
2. **Antes de escribir código, muestra el plan y espera el OK.** Primero se
   explica qué se va a hacer; solo después de la aprobación se codifica.
3. **Solo datos sintéticos.** Nada de datos reales, ni nombres de sistemas,
   tablas, clientes o personas del trabajo. Todo lo que aparezca en el repo debe
   ser inventado.
4. **Explica lo que haces.** Diego está aprendiendo: cada cambio, commit y PR
   debe venir con una explicación en español sencillo de qué se hizo y por qué.
5. Toda tarea empieza con un issue. Los PR deben referenciarlo con 'Closes #N' en la descripción.
6. **Formato de issue obligatorio.** Todo issue lleva las secciones `## Objetivo` y
   `## Criterios de aceptación` (una línea por criterio), como el formulario
   `.github/ISSUE_TEMPLATE/tarea.yml`. El formulario solo obliga en la web de
   GitHub: un agente que crea issues por la API debe seguir este formato a mano.
7. **Firma en GitHub.** Todo comentario que un agente publique en GitHub (en un
   issue, un PR o una revisión) empieza con su rol entre corchetes, en la primera
   línea y una sola vez, por ejemplo `[orquestador]`, `[revisor]` o `[contexto]`.
   Va al inicio para que se vea quién habla antes de leer. Todos publican con el
   mismo usuario de GitHub, así que la firma es lo único que dice quién escribió.
8. **Hilos de revisión.** Los agentes responden los comentarios de revisión, pero
   **nunca resuelven los hilos**. Cada hilo lo resuelve quien hizo el comentario:
   así esa persona confirma que la respuesta le basta. Los hilos que abre un
   agente (por ejemplo `[revisor]`) los resuelve Diego. Como todos publican con el
   mismo usuario de GitHub, GitHub deja que cualquiera resuelva cualquier hilo:
   esta regla depende de que el agente la siga.
9. **Trazabilidad en commits.** Todo commit de un agente termina con seis
   trailers que dicen quién lo hizo, con qué instrucciones y para qué issue. El
   check `trazabilidad` de la CI los verifica. Los detalles están en la sección
   "Trazabilidad de commits" más abajo.

## Trazabilidad de commits

Un *trailer* es una línea `Clave: valor` en el último párrafo del mensaje de
commit, como el `Co-Authored-By` que ya usamos. Todo commit de agente lleva estos
seis, sin importar el proveedor (Anthropic, GitHub, etc.):

| Trailer | Qué dice | Ejemplo |
|---------|----------|---------|
| `Agent-Role` | El rol cuyo trabajo entra en el commit | `tester` |
| `Agent-Provider` | Quién provee el agente | `anthropic`, `github` |
| `Model` | El id del modelo | `unknown` si no se conoce |
| `Agent-Spec` | El archivo de instrucciones del rol, como `ruta@hash` | `.claude/agents/tester.md@<hash>` |
| `Issue` | El issue de la tarea | `#17` |
| `Requested-By` | El usuario de GitHub que pidió la tarea | `diegovillatoromx` |

Si un dato no se conoce se escribe `unknown`, **nunca se inventa**. Hay dos
excepciones: `Agent-Role` y `Agent-Spec` no aceptan `unknown`, porque sin ellos el
check no puede saber qué carpetas tocaba el rol ni qué instrucciones siguió, y el
agente siempre los conoce.

Ejemplo del final de un mensaje de commit:

```
Agent-Role: tester
Agent-Provider: anthropic
Model: unknown
Agent-Spec: .claude/agents/tester.md@1f2e3d4c5b6a79881f2e3d4c5b6a79881f2e3d4c
Issue: #17
Requested-By: diegovillatoromx
Co-Authored-By: Claude <noreply@anthropic.com>
```

### Roles, instrucciones y carpetas

| Rol | `Agent-Spec` apunta a | Solo puede tocar |
|-----|-----------------------|------------------|
| `tester` | `.claude/agents/tester.md` | `tests/` |
| `implementador` | `.claude/agents/implementador.md` | `src/` y `pyproject.toml` |
| `contexto` | `.claude/agents/contexto.md` | `README.md` y `CHANGELOG.md` |
| `orquestador` | `CLAUDE.md` | todo lo demás (por ejemplo `CLAUDE.md`, `.github/`, `.claude/`) |

- El **orquestador** es la sesión principal. No tiene archivo propio en
  `.claude/agents/`: sus instrucciones son este `CLAUDE.md`.
- El **revisor** no hace commits, así que no aparece en la tabla.
- `Agent-Role` es el rol cuyo trabajo entra en el commit, aunque el commit lo
  haga otra sesión. Por ejemplo, los cambios de contexto llevan
  `Agent-Role: contexto` aunque los suba el orquestador.
- El hash de `Agent-Spec` es el hash del archivo **en ese mismo commit**. Se saca
  después de `git add` con `git rev-parse :<ruta>` (por ejemplo
  `git rev-parse :.claude/agents/tester.md`). Si el commit cambia ese mismo
  archivo, va el hash de la versión nueva.

### Quién cuenta como humano

Un commit cuenta como **humano** solo si su autor tiene el correo de GitHub de
Diego (`107954399+diegovillatoromx@users.noreply.github.com`, el que usan todos sus
commits en `main`) **y** no tiene una IA en `Co-Authored-By` (Claude, Copilot,
OpenAI, Gemini, etc.). Cualquier otro commit cuenta como de agente y necesita los
seis trailers. Si Diego hace commits desde su computadora, debe configurar git con
ese mismo correo.

### Qué revisa el check `trazabilidad`

El workflow `.github/workflows/trazabilidad.yml` corre
`src/modelo_bridge_lab/trazabilidad.py` en cada PR hacia `main`. Solo revisa los
commits nuevos del PR, desde donde la rama se separó de `main`; los commits
anteriores nunca se revisan ni se reescriben. En cada commit de agente revisa:

1. Que estén los seis trailers, aunque digan `unknown`.
2. Que `Agent-Role` sea uno de los cuatro roles.
3. Que `Agent-Spec` apunte al archivo de ese rol y que el hash coincida con el
   archivo real en ese commit.
4. Que todos los archivos tocados (creados, cambiados, borrados o movidos) estén
   en las carpetas del rol.

Quedan exentos los merges (commits con más de un padre) y los commits humanos.

### Límite del check

El check corre con el código del propio PR. Un PR que modifique el verificador
(`src/modelo_bridge_lab/trazabilidad.py`) o cualquier archivo de
`.github/workflows/` podría debilitarlo y pasar en verde de todos modos. Por eso,
cuando un PR toque alguno de esos archivos, el orquestador lo **avisa al inicio
de la descripción del PR**, antes de `Closes #N`, para que Diego lo revise línea
por línea. Y como los trailers se pueden escribir mal a propósito, esto es una
regla con verificación, no una garantía: el check solo confirma que los datos
sean coherentes.

## Flujo de trabajo con subagentes

Cada tarea pasa por estos pasos, en este orden:

```
orquestador → tester → implementador → CI → revisor → humano → contexto
```

1. **Orquestador** (la sesión principal de Claude): crea o lee el issue, crea la
   rama `feature/...`, llama a cada subagente, hace push y abre el PR con la
   plantilla y `Closes #N`.
2. **tester** (`.claude/agents/tester.md`): escribe las pruebas desde los criterios
   de aceptación, antes del código. Al menos un test por criterio. Solo edita
   `tests/`. Commits `test:`.
3. **implementador** (`.claude/agents/implementador.md`): escribe el código en
   `src/` hasta que pasen las pruebas. Nunca modifica `tests/`. Commits `feat:` o
   `fix:`. Si la CI falla, máximo 2 intentos de corrección; luego se detiene y avisa.
4. **CI**: los checks `pytest` y `trazabilidad` corren en el PR. La regla de
   `main` no deja fusionar si `pytest` está en rojo (y lo mismo con
   `trazabilidad` en cuanto Diego lo agregue a esa regla).
5. **revisor** (`.claude/agents/revisor.md`): solo lee (por instrucción; ver
   "Qué está garantizado" más abajo). Devuelve el texto de la
   revisión con checklist por criterio (cumple / no cumple / riesgo), revisión de
   datos reales y firma `[revisor]`. **El orquestador publica ese texto tal cual**
   en el PR. Como el PR y la revisión salen del mismo usuario de GitHub, queda
   como comentario: GitHub no deja aprobar el propio PR.
6. **Humano**: Diego revisa, aprueba y hace el merge.
7. **contexto** (`.claude/agents/contexto.md`): actualiza `README.md` y
   `CHANGELOG.md`. Nada lo lanza solo: tras el merge, alguien le pide a una sesión
   que lo corra. Sus cambios van en otra rama `feature/...` con su PR.

### Si un test parece estar mal

1. El implementador se detiene y avisa qué test cree que está mal, por qué y con
   cuál criterio choca. Esto no cuenta como uno de sus 2 intentos.
2. El orquestador se lo pasa a Diego, que decide si el error está en el test o en
   el código.
3. Si es el test, el orquestador vuelve a llamar al tester, que lo corrige con un
   commit `test:` (sigue siendo el único que toca `tests/`).
4. El revisor confirma después que el test corregido no se debilitó solo para pasar.

### Qué está garantizado y qué es solo instrucción

- **Garantizado hoy:** solo las reglas de GitHub sobre `main`. Todo cambio entra
  por un PR (no se puede hacer push directo) y el check `pytest` tiene que estar
  en verde para fusionar.
- **Solo instrucción:** todo lo que dicen los subagentes. En las sesiones de
  Claude Duet los archivos de `.claude/agents/` se usan como instrucciones: la
  sesión corre un agente general que sigue el `.md`, y sus herramientas **no se
  limitan**. Por ejemplo, el revisor tiene `tools: Read, Grep, Glob`, pero en
  Duet podría editar; que no lo haga depende de que siga sus instrucciones. Lo
  mismo vale para las carpetas que toca cada agente, el máximo de 2 intentos,
  los prefijos de commit, las firmas de los comentarios, quién resuelve los
  hilos de revisión y el orden del flujo.
- **Verificado por la CI:** las carpetas de cada rol y los trailers de los
  commits de agente (regla 9). El check `trazabilidad` lo confirma después de
  cada push, pero solo bloquea el merge si está en la regla de `main`, y tiene
  el límite descrito en "Límite del check".
- **El campo `tools`** de un subagente solo se aplica si Claude Code arranca
  dentro de la carpeta del repo, porque solo así carga `.claude/agents/`.
- Los campos obligatorios del formulario de issue solo obligan en la web de
  GitHub (ver la regla 6).

## Estructura del proyecto

```
.claude/agents/          # subagentes: tester, implementador, revisor, contexto
.github/ISSUE_TEMPLATE/  # formulario de issue (tarea.yml) y config.yml
.github/                 # plantilla de PR y workflows (pytest y trazabilidad)
src/modelo_bridge_lab/   # código del paquete
tests/                   # pruebas con pytest
pyproject.toml           # configuración del proyecto y de pytest
```

## Cómo correr las pruebas

```bash
python -m pip install -e ".[dev]"
python -m pytest
```
