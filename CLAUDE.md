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

## Estructura del proyecto

```
src/modelo_bridge_lab/   # código del paquete
tests/                   # pruebas con pytest
pyproject.toml           # configuración del proyecto y de pytest
```

## Cómo correr las pruebas

```bash
python -m pip install -e ".[dev]"
python -m pytest
```
