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
4. **CI**: el check `pytest` corre en el PR. La regla de `main` no deja fusionar si
   está en rojo.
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
- **El campo `tools`** de un subagente solo se aplica si Claude Code arranca
  dentro de la carpeta del repo, porque solo así carga `.claude/agents/`.
- Los campos obligatorios del formulario de issue solo obligan en la web de
  GitHub (ver la regla 6).

## Estructura del proyecto

```
.claude/agents/          # subagentes: tester, implementador, revisor, contexto
.github/ISSUE_TEMPLATE/  # formulario de issue (tarea.yml) y config.yml
.github/                 # plantilla de PR y workflow de pruebas
src/modelo_bridge_lab/   # código del paquete
tests/                   # pruebas con pytest
pyproject.toml           # configuración del proyecto y de pytest
```

## Cómo correr las pruebas

```bash
python -m pip install -e ".[dev]"
python -m pytest
```
