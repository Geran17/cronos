from pathlib import Path

from PySide6.QtCore import QSettings

from interfaz.pyside6.persistencia_archivos import (
    guardar_ultima_ubicacion,
    obtener_directorio_inicial,
)


def test_persiste_y_restaura_ubicacion_de_archivos(tmp_path):
    ruta_configuracion = tmp_path / "crono.ini"
    clave = "Pruebas/ultima_ubicacion"
    directorio_inicial = tmp_path / "inicial"
    directorio_seleccionado = tmp_path / "seleccionado"
    directorio_inicial.mkdir()
    directorio_seleccionado.mkdir()
    archivo = directorio_seleccionado / "datos.csv"
    archivo.touch()

    configuracion = QSettings(
        str(ruta_configuracion),
        QSettings.Format.IniFormat,
    )
    configuracion.setValue(clave, str(directorio_inicial))
    configuracion.sync()

    assert obtener_directorio_inicial(ruta_configuracion, clave) == str(
        directorio_inicial
    )

    guardar_ultima_ubicacion(ruta_configuracion, clave, archivo)

    assert configuracion.value(clave) == str(directorio_seleccionado)
    assert obtener_directorio_inicial(ruta_configuracion, clave) == str(
        directorio_seleccionado
    )


def test_ubicacion_invalida_usa_el_directorio_predeterminado(tmp_path):
    ruta_configuracion = tmp_path / "crono.ini"
    clave = "Pruebas/ultima_ubicacion"
    predeterminado = tmp_path / "predeterminado"
    predeterminado.mkdir()

    configuracion = QSettings(
        str(ruta_configuracion),
        QSettings.Format.IniFormat,
    )
    configuracion.setValue(clave, str(tmp_path / "ya-no-existe"))
    configuracion.sync()

    assert obtener_directorio_inicial(
        ruta_configuracion,
        clave,
        predeterminado,
    ) == str(predeterminado)
