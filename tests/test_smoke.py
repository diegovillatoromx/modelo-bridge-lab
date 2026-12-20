"""Prueba de humo: confirma que el paquete se puede importar."""

import modelo_bridge_lab


def test_el_paquete_tiene_version():
    assert modelo_bridge_lab.__version__ == "0.1.0"
