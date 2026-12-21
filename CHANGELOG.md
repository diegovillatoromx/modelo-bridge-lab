# Changelog

Aquí se anota, en orden del más reciente al más antiguo, lo que cambia en el repo
con cada PR fusionado: la fecha, el número del PR, el issue que cerró y en pocas
líneas qué cambió. Lo actualiza el subagente `contexto` después de cada merge.

## 2026-12-21: PR #7 (cierra el issue #6)

Subagentes y plantillas del repo: ahora cada tarea sigue un flujo fijo con issue,
subagentes, PR y revisión.

- Cuatro subagentes en `.claude/agents/`: tester, implementador, revisor (solo
  lectura) y contexto.
- Formulario de issue `.github/ISSUE_TEMPLATE/tarea.yml` con Objetivo y Criterios
  de aceptación obligatorios; `config.yml` apaga los issues en blanco.
- Plantilla de PR `.github/pull_request_template.md` con `Closes #N` y checklist.
- `CLAUDE.md` describe el flujo orquestador → tester → implementador → CI →
  revisor → humano → contexto, la regla 6 (issues creados por API siguen el
  formato a mano) y qué hacer si un test parece estar mal.
