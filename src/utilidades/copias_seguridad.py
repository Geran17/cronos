import json
import os
import platform
import shutil
import sqlite3
import stat
import tempfile
import zipfile
from datetime import datetime
from pathlib import Path, PurePosixPath, PureWindowsPath
from uuid import uuid4

from PySide6.QtCore import QSettings

from utilidades.rutas_configuracion import obtener_directorio_configuracion

FORMATO_RESPALDO = "cronos-backup"
VERSION_RESPALDO = 1
ARCHIVO_MANIFIESTO = "manifest.json"
ARCHIVO_BASE_DATOS = "database.sqlite3"
ARCHIVO_CONFIGURACION = "crono.ini"
DIRECTORIO_ADJUNTOS = "attachments"
DIRECTORIO_RESTAURACION = ".restauracion_pendiente"
ARCHIVO_MARCADOR_RESTAURACION = "restauracion_pendiente.json"


class ErrorCopiaSeguridad(RuntimeError):
    pass


def crear_respaldo(
    ruta_base_datos: str | Path,
    ruta_configuracion: str | Path,
    destino: str | Path,
    directorio_adjuntos: str | Path | None = None,
) -> dict:
    base_datos = Path(ruta_base_datos)
    configuracion = Path(ruta_configuracion)
    archivo_destino = Path(destino).expanduser().absolute()
    carpeta_adjuntos = (
        Path(directorio_adjuntos).expanduser().resolve()
        if directorio_adjuntos is not None
        else None
    )

    if not base_datos.is_file():
        raise ErrorCopiaSeguridad(f"No existe la base de datos: {base_datos}")
    if not configuracion.is_file():
        raise ErrorCopiaSeguridad(
            f"No existe el archivo de configuración: {configuracion}"
        )
    if carpeta_adjuntos is not None and not carpeta_adjuntos.is_dir():
        raise ErrorCopiaSeguridad(
            f"No existe la carpeta de adjuntos: {carpeta_adjuntos}"
        )
    ruta_destino = archivo_destino.resolve()
    if ruta_destino in {base_datos.resolve(), configuracion.resolve()}:
        raise ErrorCopiaSeguridad(
            "El destino del respaldo no puede reemplazar la base de datos "
            "ni la configuración."
        )
    if carpeta_adjuntos is not None and ruta_destino.is_relative_to(carpeta_adjuntos):
        raise ErrorCopiaSeguridad(
            "El destino del respaldo no puede estar dentro de la carpeta de adjuntos."
        )

    archivo_destino.parent.mkdir(parents=True, exist_ok=True)
    archivo_temporal = archivo_destino.with_name(
        f".{archivo_destino.name}.{uuid4().hex}.tmp"
    )
    try:
        with tempfile.TemporaryDirectory(prefix="cronos-respaldo-") as temporal:
            copia_base_datos = Path(temporal) / ARCHIVO_BASE_DATOS
            _crear_copia_sqlite(base_datos, copia_base_datos)
            metadatos = {
                "format": FORMATO_RESPALDO,
                "version": VERSION_RESPALDO,
                "created_at": datetime.now().astimezone().isoformat(),
                "attachments_included": carpeta_adjuntos is not None,
                "attachments_root": (
                    str(carpeta_adjuntos) if carpeta_adjuntos is not None else None
                ),
            }
            with zipfile.ZipFile(
                archivo_temporal,
                "w",
                compression=zipfile.ZIP_DEFLATED,
                compresslevel=6,
            ) as archivo_zip:
                archivo_zip.writestr(
                    ARCHIVO_MANIFIESTO,
                    json.dumps(metadatos, ensure_ascii=False, indent=2),
                )
                archivo_zip.write(copia_base_datos, ARCHIVO_BASE_DATOS)
                archivo_zip.write(configuracion, ARCHIVO_CONFIGURACION)
                if carpeta_adjuntos is not None:
                    _agregar_adjuntos(
                        archivo_zip,
                        carpeta_adjuntos,
                        {
                            archivo_destino.resolve(),
                            archivo_temporal.resolve(),
                            base_datos.resolve(),
                            configuracion.resolve(),
                        },
                        {
                            configuracion.resolve().parent / "copias_seguridad",
                            configuracion.resolve().parent / DIRECTORIO_RESTAURACION,
                        },
                    )
        os.replace(archivo_temporal, archivo_destino)
    except ErrorCopiaSeguridad:
        archivo_temporal.unlink(missing_ok=True)
        raise
    except (OSError, sqlite3.Error, zipfile.BadZipFile) as error:
        archivo_temporal.unlink(missing_ok=True)
        raise ErrorCopiaSeguridad(f"No se pudo crear el respaldo: {error}") from error

    return metadatos


def leer_metadatos_respaldo(ruta_respaldo: str | Path) -> dict:
    try:
        with zipfile.ZipFile(ruta_respaldo, "r") as archivo_zip:
            metadatos = _validar_contenido_zip(archivo_zip)
            if archivo_zip.testzip() is not None:
                raise ErrorCopiaSeguridad(
                    "El respaldo está dañado: no se pudo verificar su contenido."
                )
            with tempfile.TemporaryDirectory(prefix="cronos-validar-") as temporal:
                base_datos = Path(temporal) / ARCHIVO_BASE_DATOS
                configuracion = Path(temporal) / ARCHIVO_CONFIGURACION
                base_datos.write_bytes(archivo_zip.read(ARCHIVO_BASE_DATOS))
                configuracion.write_bytes(archivo_zip.read(ARCHIVO_CONFIGURACION))
                _validar_base_datos(base_datos)
                _validar_configuracion(configuracion)
            return metadatos
    except ErrorCopiaSeguridad:
        raise
    except (OSError, sqlite3.Error, zipfile.BadZipFile, json.JSONDecodeError) as error:
        raise ErrorCopiaSeguridad(f"No se pudo leer el respaldo: {error}") from error


def preparar_restauracion(
    ruta_respaldo: str | Path,
    directorio_configuracion: str | Path,
    directorio_adjuntos_actual: str | Path | None = None,
    destino_adjuntos: str | Path | None = None,
) -> Path:
    carpeta_configuracion = Path(directorio_configuracion).resolve()
    marcador = carpeta_configuracion / ARCHIVO_MARCADOR_RESTAURACION
    if marcador.exists():
        raise ErrorCopiaSeguridad(
            "Ya hay una restauración pendiente. Reinicie Cronos antes de preparar otra."
        )

    metadatos = leer_metadatos_respaldo(ruta_respaldo)
    incluye_adjuntos = metadatos["attachments_included"]
    carpeta_destino_adjuntos: Path | None = None
    if incluye_adjuntos:
        if destino_adjuntos is None:
            raise ErrorCopiaSeguridad(
                "Seleccione dónde restaurar la carpeta de adjuntos."
            )
        carpeta_destino_adjuntos = Path(destino_adjuntos).expanduser().resolve()
        if not carpeta_destino_adjuntos.is_dir():
            raise ErrorCopiaSeguridad(
                f"No existe la carpeta de destino: {carpeta_destino_adjuntos}"
            )
        if _rutas_se_superponen(carpeta_destino_adjuntos, carpeta_configuracion):
            raise ErrorCopiaSeguridad(
                "La carpeta de adjuntos no puede coincidir ni superponerse "
                "con la carpeta de configuración de Cronos."
            )

    carpeta_configuracion.mkdir(parents=True, exist_ok=True)
    carpeta_respaldos = carpeta_configuracion / "copias_seguridad"
    carpeta_respaldos.mkdir(parents=True, exist_ok=True)
    sello_tiempo = datetime.now().strftime("%Y%m%d_%H%M%S")
    respaldo_previo = carpeta_respaldos / (
        f"antes_de_restaurar_{sello_tiempo}_{uuid4().hex[:8]}.cronos.zip"
    )
    ruta_adjuntos_actual = (
        Path(directorio_adjuntos_actual).expanduser()
        if directorio_adjuntos_actual is not None
        else None
    )
    if ruta_adjuntos_actual is not None and not ruta_adjuntos_actual.is_dir():
        ruta_adjuntos_actual = None
    crear_respaldo(
        carpeta_configuracion / "test_cronos.db",
        carpeta_configuracion / "crono.ini",
        respaldo_previo,
        ruta_adjuntos_actual,
    )

    raiz_staging = carpeta_configuracion / DIRECTORIO_RESTAURACION
    raiz_staging.mkdir(parents=True, exist_ok=True)
    carpeta_staging = raiz_staging / uuid4().hex
    carpeta_staging.mkdir()
    try:
        with zipfile.ZipFile(ruta_respaldo, "r") as archivo_zip:
            archivo_zip.extract(
                ARCHIVO_BASE_DATOS,
                carpeta_staging,
            )
            archivo_zip.extract(
                ARCHIVO_CONFIGURACION,
                carpeta_staging,
            )
            if incluye_adjuntos:
                carpeta_adjuntos_staging = carpeta_staging / DIRECTORIO_ADJUNTOS
                for miembro in archivo_zip.infolist():
                    ruta_miembro = PurePosixPath(miembro.filename)
                    if (
                        miembro.is_dir()
                        or ruta_miembro.parts[0] != DIRECTORIO_ADJUNTOS
                        or len(ruta_miembro.parts) == 1
                    ):
                        continue
                    ruta_relativa = Path(*ruta_miembro.parts[1:])
                    destino = carpeta_adjuntos_staging / ruta_relativa
                    destino.parent.mkdir(parents=True, exist_ok=True)
                    with archivo_zip.open(miembro) as origen, destino.open(
                        "wb"
                    ) as salida:
                        shutil.copyfileobj(origen, salida)

        if carpeta_destino_adjuntos is not None:
            configuracion_restaurada = QSettings(
                str(carpeta_staging / ARCHIVO_CONFIGURACION),
                QSettings.Format.IniFormat,
            )
            configuracion_restaurada.setValue(
                "Organizacion/ruta",
                str(carpeta_destino_adjuntos),
            )
            configuracion_restaurada.sync()
            if configuracion_restaurada.status() != QSettings.Status.NoError:
                raise ErrorCopiaSeguridad(
                    "No se pudo actualizar la ruta de adjuntos del respaldo."
                )

        datos_marcador = {
            "version": VERSION_RESPALDO,
            "staging": carpeta_staging.name,
            "attachments_included": incluye_adjuntos,
            "attachments_target": (
                str(carpeta_destino_adjuntos)
                if carpeta_destino_adjuntos is not None
                else None
            ),
        }
        marcador_temporal = marcador.with_name(f".{marcador.name}.{uuid4().hex}.tmp")
        marcador_temporal.write_text(
            json.dumps(datos_marcador, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        os.replace(marcador_temporal, marcador)
    except ErrorCopiaSeguridad:
        shutil.rmtree(carpeta_staging, ignore_errors=True)
        raise
    except (OSError, sqlite3.Error, zipfile.BadZipFile) as error:
        shutil.rmtree(carpeta_staging, ignore_errors=True)
        raise ErrorCopiaSeguridad(
            f"No se pudo preparar la restauración: {error}"
        ) from error

    return respaldo_previo


def aplicar_restauracion_pendiente(
    directorio_configuracion: str | Path | None = None,
) -> bool:
    carpeta_configuracion = (
        Path(directorio_configuracion).expanduser().resolve()
        if directorio_configuracion is not None
        else obtener_directorio_configuracion(platform.system()).resolve()
    )
    marcador = carpeta_configuracion / ARCHIVO_MARCADOR_RESTAURACION
    if not marcador.is_file():
        return False

    try:
        datos = json.loads(marcador.read_text(encoding="utf-8"))
        if (
            not isinstance(datos, dict)
            or datos.get("version") != VERSION_RESPALDO
            or not isinstance(datos.get("staging"), str)
        ):
            raise ErrorCopiaSeguridad(
                "El marcador de restauración pendiente no es válido."
            )
        nombre_staging = datos["staging"]
        if Path(nombre_staging).name != nombre_staging:
            raise ErrorCopiaSeguridad("La ruta temporal de restauración no es válida.")
        raiz_staging = carpeta_configuracion / DIRECTORIO_RESTAURACION
        carpeta_staging = (raiz_staging / nombre_staging).resolve()
        if not carpeta_staging.is_relative_to(raiz_staging.resolve()):
            raise ErrorCopiaSeguridad(
                "La ruta temporal de restauración está fuera de su carpeta."
            )

        base_datos_staging = carpeta_staging / ARCHIVO_BASE_DATOS
        configuracion_staging = carpeta_staging / ARCHIVO_CONFIGURACION
        _validar_base_datos(base_datos_staging)
        _validar_configuracion(configuracion_staging)

        incluye_adjuntos = datos.get("attachments_included")
        if not isinstance(incluye_adjuntos, bool):
            raise ErrorCopiaSeguridad(
                "El marcador no especifica correctamente los adjuntos."
            )
        if incluye_adjuntos:
            destino_adjuntos = Path(
                str(datos.get("attachments_target", ""))
            ).expanduser()
            if (
                not destino_adjuntos.is_absolute()
                or destino_adjuntos.resolve() != destino_adjuntos
                or not destino_adjuntos.is_dir()
                or _rutas_se_superponen(
                    destino_adjuntos,
                    carpeta_configuracion,
                )
            ):
                raise ErrorCopiaSeguridad(
                    "La carpeta de destino de los adjuntos ya no es válida."
                )
            _copiar_adjuntos(carpeta_staging / DIRECTORIO_ADJUNTOS, destino_adjuntos)

        _reemplazar_archivo(
            base_datos_staging, carpeta_configuracion / "test_cronos.db"
        )
        _reemplazar_archivo(configuracion_staging, carpeta_configuracion / "crono.ini")
        marcador.unlink()
        shutil.rmtree(carpeta_staging, ignore_errors=True)
        return True
    except ErrorCopiaSeguridad:
        raise
    except (OSError, sqlite3.Error, json.JSONDecodeError) as error:
        raise ErrorCopiaSeguridad(
            f"No se pudo aplicar la restauración pendiente: {error}"
        ) from error


def _crear_copia_sqlite(origen: Path, destino: Path):
    with sqlite3.connect(origen) as conexion_origen:
        with sqlite3.connect(destino) as conexion_destino:
            conexion_origen.backup(conexion_destino)
    _validar_base_datos(destino)


def _validar_base_datos(ruta: Path):
    if not ruta.is_file():
        raise ErrorCopiaSeguridad("El archivo de base de datos no está presente.")
    with sqlite3.connect(ruta) as conexion:
        resultado = conexion.execute("PRAGMA integrity_check").fetchone()
        if resultado is None or resultado[0] != "ok":
            raise ErrorCopiaSeguridad("La base de datos del respaldo está dañada.")
        tablas = {
            fila[0]
            for fila in conexion.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            )
        }
        if not {"Facultad", "Actividad"}.issubset(tablas):
            raise ErrorCopiaSeguridad(
                "La base de datos no tiene el esquema de Cronos esperado."
            )


def _validar_configuracion(ruta: Path):
    if not ruta.is_file():
        raise ErrorCopiaSeguridad(
            "El archivo de configuración no está presente en el respaldo."
        )
    configuracion = QSettings(str(ruta), QSettings.Format.IniFormat)
    configuracion.sync()
    if configuracion.status() != QSettings.Status.NoError:
        raise ErrorCopiaSeguridad(
            "El archivo de configuración del respaldo no se puede leer."
        )


def _validar_contenido_zip(archivo_zip: zipfile.ZipFile) -> dict:
    nombres = [miembro.filename for miembro in archivo_zip.infolist()]
    if len(nombres) != len(set(nombres)):
        raise ErrorCopiaSeguridad("El respaldo contiene rutas duplicadas.")

    for miembro in archivo_zip.infolist():
        ruta = PurePosixPath(miembro.filename)
        ruta_windows = PureWindowsPath(miembro.filename)
        modo = miembro.external_attr >> 16
        if (
            not miembro.filename
            or "\\" in miembro.filename
            or ruta.is_absolute()
            or ruta_windows.is_absolute()
            or ruta_windows.drive
            or ":" in miembro.filename
            or ".." in ruta.parts
            or stat.S_ISLNK(modo)
        ):
            raise ErrorCopiaSeguridad("El respaldo contiene una ruta no permitida.")
        if (
            miembro.filename
            not in {
                ARCHIVO_MANIFIESTO,
                ARCHIVO_BASE_DATOS,
                ARCHIVO_CONFIGURACION,
            }
            and ruta.parts[0] != DIRECTORIO_ADJUNTOS
        ):
            raise ErrorCopiaSeguridad("El respaldo contiene archivos no reconocidos.")

    necesarios = {
        ARCHIVO_MANIFIESTO,
        ARCHIVO_BASE_DATOS,
        ARCHIVO_CONFIGURACION,
    }
    if not necesarios.issubset(nombres):
        raise ErrorCopiaSeguridad(
            "El archivo no contiene la base de datos y configuración requeridas."
        )

    metadatos = json.loads(archivo_zip.read(ARCHIVO_MANIFIESTO))
    if (
        not isinstance(metadatos, dict)
        or metadatos.get("format") != FORMATO_RESPALDO
        or metadatos.get("version") != VERSION_RESPALDO
        or not isinstance(metadatos.get("attachments_included"), bool)
    ):
        raise ErrorCopiaSeguridad(
            "El formato o la versión del respaldo no es compatible."
        )
    if not metadatos["attachments_included"] and any(
        PurePosixPath(nombre).parts[0] == DIRECTORIO_ADJUNTOS for nombre in nombres
    ):
        raise ErrorCopiaSeguridad(
            "El respaldo declara que no incluye adjuntos, pero contiene archivos."
        )
    return metadatos


def _agregar_adjuntos(
    archivo_zip: zipfile.ZipFile,
    carpeta_adjuntos: Path,
    rutas_excluidas: set[Path],
    directorios_excluidos: set[Path],
):
    for raiz, directorios, archivos in os.walk(
        carpeta_adjuntos,
        followlinks=False,
    ):
        ruta_raiz = Path(raiz)
        if any(
            ruta_raiz.resolve() == excluido.resolve()
            or ruta_raiz.resolve().is_relative_to(excluido.resolve())
            for excluido in directorios_excluidos
        ):
            directorios[:] = []
            continue
        directorios[:] = [
            nombre
            for nombre in directorios
            if not (ruta_raiz / nombre).is_symlink()
            and not any(
                (ruta_raiz / nombre).resolve() == excluido.resolve()
                or (ruta_raiz / nombre).resolve().is_relative_to(excluido.resolve())
                for excluido in directorios_excluidos
            )
        ]
        for nombre in archivos:
            archivo = ruta_raiz / nombre
            if archivo.is_symlink() or not archivo.is_file():
                continue
            ruta_resuelta = archivo.resolve()
            if ruta_resuelta in rutas_excluidas:
                continue
            ruta_relativa = archivo.relative_to(carpeta_adjuntos)
            archivo_zip.write(
                archivo,
                f"{DIRECTORIO_ADJUNTOS}/{ruta_relativa.as_posix()}",
            )


def _reemplazar_archivo(origen: Path, destino: Path):
    temporal = destino.with_name(f".{destino.name}.{uuid4().hex}.tmp")
    try:
        shutil.copy2(origen, temporal)
        os.replace(temporal, destino)
    finally:
        temporal.unlink(missing_ok=True)


def _copiar_adjuntos(origen: Path, destino: Path):
    destino.mkdir(parents=True, exist_ok=True)
    if not origen.is_dir():
        return
    for raiz, directorios, archivos in os.walk(origen, followlinks=False):
        ruta_raiz = Path(raiz)
        directorios[:] = [
            nombre for nombre in directorios if not (ruta_raiz / nombre).is_symlink()
        ]
        for nombre in archivos:
            archivo_origen = ruta_raiz / nombre
            if archivo_origen.is_symlink() or not archivo_origen.is_file():
                continue
            ruta_relativa = archivo_origen.relative_to(origen)
            archivo_destino = destino / ruta_relativa
            if _contiene_enlace_simbolico(destino, archivo_destino.parent):
                raise ErrorCopiaSeguridad(
                    "La carpeta de restauración contiene un enlace simbólico "
                    "que impide copiar los adjuntos de forma segura."
                )
            archivo_destino.parent.mkdir(parents=True, exist_ok=True)
            if _contiene_enlace_simbolico(destino, archivo_destino.parent):
                raise ErrorCopiaSeguridad(
                    "La carpeta de restauración contiene un enlace simbólico "
                    "que impide copiar los adjuntos de forma segura."
                )
            shutil.copy2(archivo_origen, archivo_destino)


def _contiene_enlace_simbolico(raiz: Path, directorio: Path) -> bool:
    actual = directorio
    while actual != raiz:
        if actual.is_symlink():
            return True
        actual = actual.parent
    return raiz.is_symlink()


def _rutas_se_superponen(primera: Path, segunda: Path) -> bool:
    return (
        primera == segunda
        or primera.is_relative_to(segunda)
        or segunda.is_relative_to(primera)
    )
