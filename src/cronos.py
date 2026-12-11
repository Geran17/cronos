import sys
import platform
from pathlib import Path

from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication, QMessageBox

from utilidades.copias_seguridad import (
    ErrorCopiaSeguridad,
    aplicar_restauracion_pendiente,
)
from utilidades.rutas_configuracion import obtener_directorio_configuracion


def _verificar_ruta_base_adjuntos(ventana, ruta_configuracion: Path | None):
    if ruta_configuracion is None:
        mensaje = "No se pudo comprobar la carpeta base de adjuntos."
    else:
        configuracion = QSettings(
            str(ruta_configuracion),
            QSettings.Format.IniFormat,
        )
        configuracion.sync()
        if configuracion.status() != QSettings.Status.NoError:
            mensaje = "No se pudo leer la ruta base de adjuntos configurada."
        else:
            ruta = str(configuracion.value("Organizacion/ruta", "")).strip()
            if not ruta:
                mensaje = (
                    "No hay una carpeta base de adjuntos configurada. "
                    "Puedes definirla desde Configuración → Organización de archivos."
                )
            elif not Path(ruta).expanduser().is_dir():
                mensaje = (
                    "No se encontró la carpeta base de adjuntos:\n"
                    f"{ruta}\n\n"
                    "Los adjuntos no estarán disponibles hasta que configures "
                    "una carpeta existente en Configuración → Organización de archivos."
                )
            else:
                return

    QMessageBox.warning(ventana, "Carpeta de adjuntos", mensaje)


def main():
    app = QApplication(sys.argv)
    try:
        aplicar_restauracion_pendiente(
            obtener_directorio_configuracion(platform.system())
        )
    except ErrorCopiaSeguridad as error:
        QMessageBox.critical(
            None,
            "Error al restaurar la copia de seguridad",
            f"No se pudo completar la restauración pendiente:\n{error}\n\n"
            "La restauración seguirá pendiente. No elimines el respaldo "
            "automático que se creó antes de aplicarla.",
        )
        return 1

    from interfaz.pyside6.mainWindow import MainWindow
    from utilidades.configuraciones import CONFIG_CRONO

    window = MainWindow()
    window.show()
    _verificar_ruta_base_adjuntos(window, CONFIG_CRONO)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
