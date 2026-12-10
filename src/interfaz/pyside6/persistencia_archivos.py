from pathlib import Path

from PySide6.QtCore import QSettings

from utilidades.configuraciones import LOGGER


def obtener_directorio_inicial(
    ruta_configuracion: str | Path | None,
    clave: str,
    directorio_predeterminado: str | Path | None = None,
) -> str:
    if ruta_configuracion is not None:
        configuracion = QSettings(
            str(ruta_configuracion),
            QSettings.Format.IniFormat,
        )
        ultima_ubicacion = configuracion.value(clave)
        if ultima_ubicacion:
            directorio = Path(str(ultima_ubicacion)).expanduser()
            if directorio.is_file():
                directorio = directorio.parent
            if directorio.is_dir():
                return str(directorio)
            LOGGER.warning(
                "La última ubicación del selector no existe: %s",
                directorio,
            )

    if directorio_predeterminado:
        directorio = Path(directorio_predeterminado).expanduser()
        if directorio.is_file():
            directorio = directorio.parent
        if directorio.is_dir():
            return str(directorio)

    return str(Path.home())


def guardar_ultima_ubicacion(
    ruta_configuracion: str | Path | None,
    clave: str,
    ruta_seleccionada: str | Path,
    *,
    es_directorio: bool = False,
) -> None:
    if ruta_configuracion is None:
        LOGGER.error("No se pudo guardar la última ubicación: no hay configuración.")
        return

    ruta = Path(ruta_seleccionada).expanduser().absolute()
    directorio = ruta if es_directorio else ruta.parent
    configuracion = QSettings(
        str(ruta_configuracion),
        QSettings.Format.IniFormat,
    )
    configuracion.setValue(clave, str(directorio))
    configuracion.sync()
    if configuracion.status() != QSettings.Status.NoError:
        LOGGER.error(
            "No se pudo guardar la última ubicación del selector: %s",
            configuracion.status().name,
        )
