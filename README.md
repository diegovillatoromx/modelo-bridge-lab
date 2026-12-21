# modelo-bridge-lab

Es un laboratorio para aprender cómo trabajan los agentes de código. Todos los
datos son sintéticos (inventados).

## Qué simula

El paso de datos entre dos capas:

- **MODELO:** la capa de origen, donde se preparan los registros.
- **BRIDGE:** la capa de destino. Recibe los registros de MODELO y rechaza los
  duplicados por llave única: si llega un registro cuya llave ya existe, no se
  inserta.

## Cómo se trabaja

1. **Issue:** toda tarea empieza con un issue hecho con el formulario "Tarea"
   (Objetivo y Criterios de aceptación, una línea por criterio).
2. **Subagentes:** la sesión principal (el orquestador) crea una rama
   `feature/...` y llama a los subagentes en orden: tester → implementador →
   CI → revisor.
3. **PR:** el PR va contra `main`, usa la plantilla y dice `Closes #N` con el
   número del issue. El check `pytest` tiene que estar en verde.
4. **Merge:** Diego revisa y fusiona. Después, el subagente contexto actualiza
   este README y el `CHANGELOG.md`.

## Subagentes

| Subagente | Qué hace |
|-----------|----------|
| tester | Escribe las pruebas desde los criterios del issue, antes del código. Solo toca `tests/`. |
| implementador | Escribe el código en `src/` hasta que pasen las pruebas. Nunca toca `tests/`. Máximo 2 intentos si falla la CI. |
| revisor | No edita (por instrucción). Revisa cada criterio (cumple / no cumple / riesgo), busca datos reales y firma `[revisor]`. |
| contexto | Después del merge, actualiza `README.md` y `CHANGELOG.md`. |

**Qué se cumple de verdad:**

- En las sesiones de Claude Duet los subagentes se usan como instrucciones: sus
  herramientas **no se limitan**. Lo que dice la tabla depende de que cada agente
  siga su archivo.
- El campo `tools` de un subagente solo se aplica si Claude Code arranca dentro
  de la carpeta del repo.
- Lo único garantizado hoy son las reglas de GitHub sobre `main`: PR obligatorio
  y check `pytest` obligatorio.

Las definiciones están en `.claude/agents/`. Las reglas completas, el flujo paso
a paso y qué hacer si un test parece estar mal están en [`CLAUDE.md`](CLAUDE.md).

## Cómo correr las pruebas

```bash
python -m pip install -e ".[dev]"
python -m pytest
```

## Historial de cambios

Ver [`CHANGELOG.md`](CHANGELOG.md).
