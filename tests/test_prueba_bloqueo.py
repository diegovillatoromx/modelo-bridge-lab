"""Test que FALLA A PROPÓSITO.

Sirve solo para comprobar que la regla de protección de `main` bloquea el merge
de un PR cuando las pruebas salen en rojo (issue #4). Este archivo nunca debe
llegar a `main`: el PR se cierra sin fusionar.
"""


def test_falla_a_proposito():
    # Datos sintéticos: dos registros inventados con la misma llave.
    registros = [
        {"llave": "REG-001", "valor": 10},
        {"llave": "REG-001", "valor": 20},
    ]
    llaves_unicas = {r["llave"] for r in registros}

    # Esta afirmación es falsa a propósito: hay 1 llave única, no 2.
    assert len(llaves_unicas) == 2, "Falla a propósito para probar la regla de main"
