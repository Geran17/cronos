import shutil
from pathlib import Path
from uuid import uuid4

from PySide6.QtCore import QSettings, QUrl, Qt
from PySide6.QtGui import QColor, QDesktopServices
from PySide6.QtSql import QSqlDatabase, QSqlQuery
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QMessageBox,
    QPushButton,
    QRadioButton,
    QScrollArea,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from interfaz.pyside6 import auxiliares
from interfaz.pyside6.persistencia_archivos import (
    guardar_ultima_ubicacion,
    obtener_directorio_inicial,
)
from utilidades.configuraciones import CONFIG_CRONO, LOGGER

CLAVE_ULTIMA_UBICACION_ADJUNTOS = "Organizacion/ultima_ubicacion_adjuntos"


def _convertir_a_entero(valor: object) -> int:
    if isinstance(valor, int):
        return valor
    if isinstance(valor, str):
        return int(valor)
    raise TypeError(
        f"Se esperaba un entero o texto numérico, se recibió {type(valor).__name__}."
    )


def crear_repositorio_adjuntos(
    conexion: QSqlDatabase,
) -> "RepositorioAdjuntos | None":
    if CONFIG_CRONO is None:
        return None
    settings = QSettings(str(CONFIG_CRONO), QSettings.Format.IniFormat)
    ruta_base = settings.value("Organizacion/ruta", "")
    if not ruta_base:
        return None
    return RepositorioAdjuntos(conexion, Path(str(ruta_base)))


class RepositorioAdjuntos:
    def __init__(self, conexion: QSqlDatabase, directorio_base: Path):
        self.conexion = conexion
        self.directorio_base = directorio_base.expanduser().resolve()

    def listar(self, id_actividad: int) -> list[dict[str, object]]:
        consulta = self._ejecutar(
            "SELECT archivo.id_adjunto, archivo.nombre, archivo.ruta_relativa, "
            "relacion.comentario "
            "FROM ActividadAdjunto AS relacion "
            "JOIN ArchivoAdjunto AS archivo USING (id_adjunto) "
            "WHERE relacion.id_actividad = ? ORDER BY archivo.nombre",
            (id_actividad,),
        )
        adjuntos = []
        while consulta.next():
            adjuntos.append(
                {
                    "id": _convertir_a_entero(consulta.value("id_adjunto")),
                    "nombre": str(consulta.value("nombre")),
                    "ruta_relativa": str(consulta.value("ruta_relativa")),
                    "comentario": str(consulta.value("comentario") or ""),
                }
            )
        return adjuntos

    def listar_todos(self) -> list[dict[str, object]]:
        consulta = self._ejecutar(
            "SELECT archivo.id_adjunto, archivo.nombre, archivo.ruta_relativa, "
            "actividad.id_actividad, actividad.titulo AS actividad, "
            "COALESCE(asignatura.codigo, '') AS codigo_asignatura, "
            "COALESCE(asignatura.nombre, '') AS asignatura "
            "FROM ArchivoAdjunto AS archivo "
            "JOIN ActividadAdjunto AS relacion USING (id_adjunto) "
            "JOIN Actividad AS actividad USING (id_actividad) "
            "LEFT JOIN Inscripcion AS inscripcion "
            "ON inscripcion.id_inscripcion = actividad.id_inscripcion "
            "LEFT JOIN Asignatura AS asignatura "
            "ON asignatura.id_asignatura = inscripcion.id_asignatura "
            "ORDER BY archivo.nombre, actividad.titulo, asignatura.codigo"
        )
        adjuntos = []
        while consulta.next():
            adjuntos.append(
                {
                    "id": _convertir_a_entero(consulta.value("id_adjunto")),
                    "nombre": str(consulta.value("nombre")),
                    "ruta_relativa": str(consulta.value("ruta_relativa")),
                    "id_actividad": _convertir_a_entero(
                        consulta.value("id_actividad")
                    ),
                    "actividad": str(consulta.value("actividad") or ""),
                    "codigo_asignatura": str(
                        consulta.value("codigo_asignatura") or ""
                    ),
                    "asignatura": str(consulta.value("asignatura") or ""),
                }
            )
        return adjuntos

    def sincronizar_ruta_actividad(self, id_actividad: int):
        carpeta_destino = self._carpeta_actividad(id_actividad)
        consulta = self._ejecutar(
            "SELECT archivo.id_adjunto, archivo.ruta_relativa, archivo.nombre, "
            "relacion.comentario, "
            "(SELECT COUNT(*) FROM ActividadAdjunto AS otras "
            "WHERE otras.id_adjunto = archivo.id_adjunto) AS cantidad_asociaciones "
            "FROM ActividadAdjunto AS relacion "
            "JOIN ArchivoAdjunto AS archivo USING (id_adjunto) "
            "WHERE relacion.id_actividad = ?",
            (id_actividad,),
        )
        adjuntos = []
        while consulta.next():
            adjuntos.append(
                (
                    _convertir_a_entero(consulta.value("id_adjunto")),
                    str(consulta.value("ruta_relativa")),
                    str(consulta.value("nombre")),
                    str(consulta.value("comentario") or ""),
                    _convertir_a_entero(consulta.value("cantidad_asociaciones")),
                )
            )

        for id_adjunto, ruta_relativa, nombre, comentario, cantidad in adjuntos:
            origen = self._ruta_absoluta(ruta_relativa)
            if origen.parent == carpeta_destino:
                continue
            if not origen.is_file():
                continue

            carpeta_destino.mkdir(parents=True, exist_ok=True)
            destino = self._ruta_adjunto_disponible(carpeta_destino / nombre)
            ruta_nueva = destino.relative_to(self.directorio_base).as_posix()
            shutil.copy2(origen, destino)
            try:
                if not self.conexion.transaction():
                    raise RuntimeError(
                        "No se pudo iniciar la transacción para actualizar la ruta del adjunto."
                    )
                if cantidad == 1:
                    self._ejecutar(
                        "UPDATE ArchivoAdjunto SET ruta_relativa = ? "
                        "WHERE id_adjunto = ?",
                        (ruta_nueva, id_adjunto),
                    )
                else:
                    consulta_existente = self._ejecutar(
                        "INSERT INTO ArchivoAdjunto (ruta_relativa, nombre) VALUES (?, ?)",
                        (ruta_nueva, nombre),
                    )
                    nuevo_id_adjunto = _convertir_a_entero(
                        consulta_existente.lastInsertId()
                    )
                    self._ejecutar(
                        "UPDATE ActividadAdjunto SET id_adjunto = ?, comentario = ? "
                        "WHERE id_actividad = ? AND id_adjunto = ?",
                        (nuevo_id_adjunto, comentario, id_actividad, id_adjunto),
                    )
                self._confirmar_transaccion(
                    "No se pudo guardar la nueva ruta del adjunto."
                )
            except (RuntimeError, ValueError):
                self.conexion.rollback()
                destino.unlink(missing_ok=True)
                raise

            if cantidad == 1:
                try:
                    origen.unlink()
                except OSError as error:
                    LOGGER.error(
                        "No se pudo quitar el archivo adjunto de su ruta anterior %s: %s",
                        origen,
                        error,
                    )
                    raise RuntimeError(
                        f"Se actualizó el adjunto, pero no se pudo borrar su archivo anterior: {origen}"
                    ) from error

    def agregar(
        self,
        id_actividad: int,
        ruta_origen: Path,
        mover: bool = False,
    ) -> int:
        origen = ruta_origen.expanduser().absolute()
        if not origen.is_file():
            raise ValueError(f"El archivo seleccionado no existe: {origen}")

        carpeta = self._carpeta_actividad(id_actividad)
        carpeta.mkdir(parents=True, exist_ok=True)
        nombre = auxiliares.limpiar_cadena(origen.name, "_").strip()
        if not nombre or nombre in (".", ".."):
            raise ValueError("El nombre del archivo no es válido.")

        destino = carpeta / nombre
        mismo_archivo = origen.resolve() == destino.resolve()
        if not mismo_archivo:
            destino = self._ruta_disponible(destino)

        ruta_relativa = destino.relative_to(self.directorio_base).as_posix()
        archivo_transferido = False
        if not mismo_archivo:
            if mover:
                shutil.move(str(origen), str(destino))
            else:
                shutil.copy2(origen, destino)
            archivo_transferido = True

        try:
            if not self.conexion.transaction():
                raise RuntimeError("No se pudo iniciar la transacción para agregar el adjunto.")
            consulta = self._ejecutar(
                "SELECT id_adjunto FROM ArchivoAdjunto WHERE ruta_relativa = ?",
                (ruta_relativa,),
            )
            if consulta.next():
                id_adjunto = _convertir_a_entero(consulta.value("id_adjunto"))
            else:
                consulta = self._ejecutar(
                    "INSERT INTO ArchivoAdjunto (ruta_relativa, nombre) VALUES (?, ?)",
                    (ruta_relativa, destino.name),
                )
                id_adjunto = _convertir_a_entero(consulta.lastInsertId())
            self._asociar(id_actividad, id_adjunto)
            self._confirmar_transaccion("No se pudo guardar el adjunto.")
            return id_adjunto
        except (RuntimeError, ValueError):
            self.conexion.rollback()
            if archivo_transferido:
                if mover:
                    shutil.move(str(destino), str(origen))
                else:
                    destino.unlink(missing_ok=True)
            raise

    def clonar(self, id_adjunto: int, actividades_destino: list[int]):
        if not actividades_destino:
            raise ValueError("Seleccione al menos una actividad de destino.")
        if not self.conexion.transaction():
            raise RuntimeError("No se pudo iniciar la transacción para clonar el adjunto.")
        try:
            for id_actividad in actividades_destino:
                self._asociar(id_actividad, id_adjunto)
            self._confirmar_transaccion("No se pudo guardar la asociación del adjunto.")
        except (RuntimeError, ValueError):
            self.conexion.rollback()
            raise

    def guardar_comentario(self, id_actividad: int, id_adjunto: int, comentario: str):
        self._ejecutar(
            "UPDATE ActividadAdjunto SET comentario = ? "
            "WHERE id_actividad = ? AND id_adjunto = ?",
            (comentario, id_actividad, id_adjunto),
        )

    def renombrar(self, id_adjunto: int, nuevo_nombre: str):
        nombre = auxiliares.limpiar_cadena(nuevo_nombre.strip(), "_").strip()
        if not nombre or nombre in (".", ".."):
            raise ValueError("El nombre del archivo no es válido.")

        consulta = self._ejecutar(
            "SELECT ruta_relativa, nombre FROM ArchivoAdjunto WHERE id_adjunto = ?",
            (id_adjunto,),
        )
        if not consulta.next():
            raise ValueError("El adjunto seleccionado ya no existe.")
        ruta_anterior = str(consulta.value("ruta_relativa"))
        nombre_anterior = str(consulta.value("nombre"))
        if nombre == nombre_anterior:
            return

        archivo_anterior = self._ruta_absoluta(ruta_anterior)
        archivo_nuevo = archivo_anterior.with_name(nombre)
        if archivo_nuevo.exists():
            raise ValueError(f"Ya existe un archivo llamado {nombre} en esa carpeta.")

        archivo_anterior.rename(archivo_nuevo)
        ruta_nueva = archivo_nuevo.relative_to(self.directorio_base).as_posix()
        if not self.conexion.transaction():
            archivo_nuevo.rename(archivo_anterior)
            raise RuntimeError("No se pudo iniciar la transacción para renombrar el adjunto.")
        try:
            self._ejecutar(
                "UPDATE ArchivoAdjunto SET nombre = ?, ruta_relativa = ? "
                "WHERE id_adjunto = ?",
                (nombre, ruta_nueva, id_adjunto),
            )
            self._confirmar_transaccion("No se pudo guardar el nuevo nombre del adjunto.")
        except (RuntimeError, ValueError):
            self.conexion.rollback()
            archivo_nuevo.rename(archivo_anterior)
            raise

    def copiar_a(self, id_adjunto: int, directorio_destino: Path) -> Path:
        ruta_relativa, nombre = self._obtener_ruta_y_nombre(id_adjunto)
        origen = self._ruta_absoluta(ruta_relativa)
        carpeta = directorio_destino.expanduser().resolve()
        carpeta.mkdir(parents=True, exist_ok=True)
        destino = self._ruta_disponible(carpeta / nombre)
        shutil.copy2(origen, destino)
        return destino

    def localizar(self, id_adjunto: int, ruta_encontrada: Path):
        origen = ruta_encontrada.expanduser().absolute()
        if not origen.is_file():
            raise ValueError(f"No se encontró un archivo válido en: {origen}")

        ruta_relativa, nombre_actual = self._obtener_ruta_y_nombre(id_adjunto)
        ruta_registrada = self._ruta_absoluta(ruta_relativa)
        destino = ruta_registrada.parent / origen.name
        if origen.resolve() == destino.resolve():
            ruta_nueva = destino.relative_to(self.directorio_base).as_posix()
            if ruta_nueva == ruta_relativa and destino.name == nombre_actual:
                return
            self._actualizar_ruta_adjunto(id_adjunto, destino.name, ruta_nueva)
            return
        destino = self._ruta_disponible(destino)
        destino.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(origen), str(destino))
        ruta_nueva = destino.relative_to(self.directorio_base).as_posix()

        try:
            self._actualizar_ruta_adjunto(id_adjunto, destino.name, ruta_nueva)
        except (RuntimeError, ValueError):
            shutil.move(str(destino), str(origen))
            raise

    def _actualizar_ruta_adjunto(self, id_adjunto: int, nombre: str, ruta_nueva: str):
        if not self.conexion.transaction():
            raise RuntimeError("No se pudo iniciar la transacción para localizar el adjunto.")
        try:
            self._ejecutar(
                "UPDATE ArchivoAdjunto SET nombre = ?, ruta_relativa = ? "
                "WHERE id_adjunto = ?",
                (nombre, ruta_nueva, id_adjunto),
            )
            self._confirmar_transaccion("No se pudo actualizar la ruta del adjunto.")
        except (RuntimeError, ValueError):
            self.conexion.rollback()
            raise

    def archivo_existe(self, id_adjunto: int) -> bool:
        ruta_relativa, _ = self._obtener_ruta_y_nombre(id_adjunto)
        return self._ruta_absoluta(ruta_relativa).is_file()

    def ruta_archivo(self, id_adjunto: int) -> Path:
        ruta_relativa, _ = self._obtener_ruta_y_nombre(id_adjunto)
        return self._ruta_absoluta(ruta_relativa)

    def eliminar_asociacion(self, id_actividad: int, id_adjunto: int):
        relacion = self._ejecutar(
            "SELECT 1 FROM ActividadAdjunto "
            "WHERE id_actividad = ? AND id_adjunto = ?",
            (id_actividad, id_adjunto),
        )
        if not relacion.next():
            raise ValueError("El adjunto ya no está asociado a esta actividad.")
        consulta = self._ejecutar(
            "SELECT ruta_relativa FROM ArchivoAdjunto WHERE id_adjunto = ?",
            (id_adjunto,),
        )
        if not consulta.next():
            raise ValueError("El adjunto seleccionado ya no existe.")
        ruta_relativa = str(consulta.value("ruta_relativa"))
        conteo = self._ejecutar(
            "SELECT COUNT(*) AS cantidad FROM ActividadAdjunto WHERE id_adjunto = ?",
            (id_adjunto,),
        )
        conteo.next()
        es_ultimo = _convertir_a_entero(conteo.value("cantidad")) == 1
        archivo = self._ruta_absoluta(ruta_relativa)
        temporal = archivo.with_name(f".{archivo.name}.eliminando-{uuid4().hex}")

        if not self.conexion.transaction():
            raise RuntimeError("No se pudo iniciar la transacción para eliminar el adjunto.")
        try:
            if es_ultimo and archivo.exists():
                archivo.replace(temporal)

            self._ejecutar(
                "DELETE FROM ActividadAdjunto "
                "WHERE id_actividad = ? AND id_adjunto = ?",
                (id_actividad, id_adjunto),
            )
            if es_ultimo:
                self._ejecutar(
                    "DELETE FROM ArchivoAdjunto WHERE id_adjunto = ?",
                    (id_adjunto,),
                )
            self._confirmar_transaccion("No se pudo eliminar el adjunto.")
        except (RuntimeError, ValueError, OSError):
            self.conexion.rollback()
            if temporal.exists():
                temporal.replace(archivo)
            raise

        if temporal.exists():
            try:
                temporal.unlink()
            except OSError as error:
                LOGGER.error("No se pudo eliminar el archivo temporal %s: %s", temporal, error)
                raise RuntimeError(
                    f"Se quitó el adjunto, pero no se pudo borrar el archivo temporal: {temporal}"
                ) from error

    def _carpeta_actividad(self, id_actividad: int) -> Path:
        rutas = auxiliares.generar_rutas_actividad(id_actividad)
        if not rutas:
            raise ValueError("No se pudo determinar la carpeta de la actividad.")
        ruta = Path(rutas[0])
        if ruta.is_absolute():
            raise ValueError("La ruta generada para la actividad debe ser relativa.")
        carpeta = (self.directorio_base / ruta).resolve()
        try:
            carpeta.relative_to(self.directorio_base)
        except ValueError as error:
            raise ValueError("La ruta de la actividad queda fuera de la carpeta base.") from error
        return carpeta

    def _ruta_absoluta(self, ruta_relativa: str) -> Path:
        ruta = Path(ruta_relativa)
        if ruta.is_absolute():
            raise ValueError("La ruta guardada del adjunto no es relativa.")
        archivo = (self.directorio_base / ruta).resolve()
        try:
            archivo.relative_to(self.directorio_base)
        except ValueError as error:
            raise ValueError("La ruta del adjunto queda fuera de la carpeta base.") from error
        return archivo

    def _obtener_ruta_y_nombre(self, id_adjunto: int) -> tuple[str, str]:
        consulta = self._ejecutar(
            "SELECT ruta_relativa, nombre FROM ArchivoAdjunto WHERE id_adjunto = ?",
            (id_adjunto,),
        )
        if not consulta.next():
            raise ValueError("El adjunto seleccionado ya no existe.")
        return str(consulta.value("ruta_relativa")), str(consulta.value("nombre"))

    def _asociar(self, id_actividad: int, id_adjunto: int):
        self._ejecutar(
            "INSERT OR IGNORE INTO ActividadAdjunto (id_actividad, id_adjunto) "
            "VALUES (?, ?)",
            (id_actividad, id_adjunto),
        )

    def _ruta_disponible(self, ruta: Path) -> Path:
        if not ruta.exists():
            return ruta
        numero = 2
        while True:
            candidata = ruta.with_name(f"{ruta.stem} ({numero}){ruta.suffix}")
            if not candidata.exists():
                return candidata
            numero += 1

    def _ruta_adjunto_disponible(self, ruta: Path) -> Path:
        numero = 1
        while True:
            candidata = (
                ruta
                if numero == 1
                else ruta.with_name(f"{ruta.stem} ({numero}){ruta.suffix}")
            )
            numero += 1
            if candidata.exists():
                continue
            relativa = candidata.relative_to(self.directorio_base).as_posix()
            consulta = self._ejecutar(
                "SELECT 1 FROM ArchivoAdjunto WHERE ruta_relativa = ?",
                (relativa,),
            )
            if not consulta.next():
                return candidata

    def _ejecutar(self, sql: str, valores: tuple = ()) -> QSqlQuery:
        consulta = QSqlQuery(self.conexion)
        if not consulta.prepare(sql):
            raise RuntimeError(consulta.lastError().text())
        for valor in valores:
            consulta.addBindValue(valor)
        if not consulta.exec():
            raise RuntimeError(consulta.lastError().text())
        return consulta

    def _confirmar_transaccion(self, mensaje: str):
        if not self.conexion.commit():
            raise RuntimeError(f"{mensaje} {self.conexion.lastError().text()}")


class DialogoAdjuntos(QDialog):
    def __init__(
        self,
        conexion: QSqlDatabase,
        actividades: list[dict[str, object]],
        parent=None,
    ):
        super().__init__(parent)
        self.setWindowTitle("Administrar archivos adjuntos")
        self.resize(800, 520)
        self.actividades = actividades
        self.botones_actividad: dict[int, QRadioButton] = {}
        self.repositorio = self._crear_repositorio(conexion)

        layout_principal = QVBoxLayout(self)
        layout_principal.addWidget(QLabel("Actividad:"))
        self.etiqueta_estado = QLabel()
        if self.repositorio is None:
            self.etiqueta_estado.setText(
                "Configura la ruta base en Organización de Archivos para administrar adjuntos."
            )
        layout_principal.addWidget(self.etiqueta_estado)
        self.area_actividades = QScrollArea()
        self.area_actividades.setWidgetResizable(True)
        self.area_actividades.setMaximumHeight(120)
        contenedor_actividades = QWidget()
        self.layout_actividades = QVBoxLayout(contenedor_actividades)
        self.area_actividades.setWidget(contenedor_actividades)
        layout_principal.addWidget(self.area_actividades)

        self.tabla = QTableWidget(0, 3)
        self.tabla.setHorizontalHeaderLabels(("Archivo", "Comentario", "Ruta"))
        self.tabla.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.tabla.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.tabla.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.tabla.horizontalHeader().setStretchLastSection(True)
        layout_principal.addWidget(self.tabla, stretch=1)

        layout_acciones = QHBoxLayout()
        self.boton_agregar = QPushButton("Agregar")
        self.boton_agregar.clicked.connect(self._agregar)
        layout_acciones.addWidget(self.boton_agregar)
        self.boton_clonar = QPushButton("Clonar a actividad")
        self.boton_clonar.clicked.connect(self._clonar)
        layout_acciones.addWidget(self.boton_clonar)
        self.boton_copiar = QPushButton("Copiar a carpeta…")
        self.boton_copiar.clicked.connect(self._copiar)
        layout_acciones.addWidget(self.boton_copiar)
        self.boton_abrir = QPushButton("Abrir")
        self.boton_abrir.clicked.connect(self._abrir)
        layout_acciones.addWidget(self.boton_abrir)
        self.boton_localizar = QPushButton("Localizar archivo…")
        self.boton_localizar.clicked.connect(self._localizar)
        layout_acciones.addWidget(self.boton_localizar)
        self.boton_renombrar = QPushButton("Renombrar")
        self.boton_renombrar.clicked.connect(self._renombrar)
        layout_acciones.addWidget(self.boton_renombrar)
        self.boton_comentario = QPushButton("Comentario")
        self.boton_comentario.clicked.connect(self._editar_comentario)
        layout_acciones.addWidget(self.boton_comentario)
        self.boton_eliminar = QPushButton("Eliminar")
        self.boton_eliminar.clicked.connect(self._eliminar)
        layout_acciones.addWidget(self.boton_eliminar)
        layout_acciones.addStretch()
        layout_principal.addLayout(layout_acciones)

        botones_dialogo = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        botones_dialogo.rejected.connect(self.reject)
        layout_principal.addWidget(botones_dialogo)

        for actividad in actividades:
            id_actividad = _convertir_a_entero(actividad["id"])
            titulo = str(actividad.get("titulo") or "")
            boton = QRadioButton(f"{titulo} (#{id_actividad})")
            boton.toggled.connect(
                lambda seleccionado, identificador=id_actividad: (
                    self._cargar_adjuntos(identificador) if seleccionado else None
                )
            )
            self.layout_actividades.addWidget(boton)
            self.botones_actividad[id_actividad] = boton

        self.tabla.itemSelectionChanged.connect(self._actualizar_acciones)
        if self.botones_actividad:
            next(iter(self.botones_actividad.values())).setChecked(True)
        self._actualizar_acciones()

    def _crear_repositorio(self, conexion: QSqlDatabase) -> RepositorioAdjuntos | None:
        return crear_repositorio_adjuntos(conexion)

    def _actividad_actual(self) -> int | None:
        for id_actividad, boton in self.botones_actividad.items():
            if boton.isChecked():
                return id_actividad
        return None

    def _adjunto_actual(self) -> int | None:
        fila = self.tabla.currentRow()
        if fila < 0:
            return None
        item = self.tabla.item(fila, 0)
        if item is None:
            return None
        valor = item.data(Qt.ItemDataRole.UserRole)
        return _convertir_a_entero(valor) if valor is not None else None

    def _cargar_adjuntos(self, id_actividad: int):
        self.tabla.setRowCount(0)
        repositorio = self.repositorio
        if repositorio is None:
            self._actualizar_acciones()
            return
        try:
            repositorio.sincronizar_ruta_actividad(id_actividad)
            adjuntos = repositorio.listar(id_actividad)
        except (OSError, RuntimeError, ValueError) as error:
            self._mostrar_error("No se pudieron cargar los adjuntos", error)
            try:
                adjuntos = repositorio.listar(id_actividad)
            except RuntimeError as error_listar:
                self._mostrar_error("No se pudieron cargar los adjuntos", error_listar)
                return
        for adjunto in adjuntos:
            fila = self.tabla.rowCount()
            self.tabla.insertRow(fila)
            item_nombre = QTableWidgetItem(str(adjunto["nombre"]))
            item_nombre.setData(Qt.ItemDataRole.UserRole, adjunto["id"])
            item_nombre.setToolTip(str(adjunto["ruta_relativa"]))
            if not repositorio.archivo_existe(
                _convertir_a_entero(adjunto["id"])
            ):
                item_nombre.setForeground(QColor("red"))
                item_nombre.setToolTip(
                    f"Archivo no encontrado: {adjunto['ruta_relativa']}"
                )
            self.tabla.setItem(fila, 0, item_nombre)
            self.tabla.setItem(fila, 1, QTableWidgetItem(str(adjunto["comentario"])))
            self.tabla.setItem(fila, 2, QTableWidgetItem(str(adjunto["ruta_relativa"])))
        self._actualizar_acciones()

    def _agregar(self):
        id_actividad = self._actividad_actual()
        if id_actividad is None or self.repositorio is None:
            self._mostrar_error(
                "No se pudieron agregar archivos",
                ValueError("Configura primero la ruta base en Organización de Archivos."),
            )
            return
        rutas, _ = QFileDialog.getOpenFileNames(
            self,
            "Seleccionar archivos",
            self._directorio_inicial_selector(),
        )
        if not rutas:
            return
        self._guardar_ultima_ubicacion(rutas[0])
        pregunta = QMessageBox(self)
        pregunta.setWindowTitle("Agregar adjuntos")
        pregunta.setText("¿Quieres copiar o mover los archivos a la carpeta de la actividad?")
        boton_copiar = pregunta.addButton("Copiar", QMessageBox.ButtonRole.AcceptRole)
        boton_mover = pregunta.addButton("Mover", QMessageBox.ButtonRole.DestructiveRole)
        pregunta.addButton(QMessageBox.StandardButton.Cancel)
        pregunta.setDefaultButton(boton_copiar)
        pregunta.exec()
        boton_elegido = pregunta.clickedButton()
        if boton_elegido not in (boton_copiar, boton_mover):
            return
        mover = boton_elegido == boton_mover
        errores = []
        for ruta in rutas:
            try:
                self.repositorio.agregar(id_actividad, Path(ruta), mover=mover)
            except (OSError, RuntimeError, ValueError) as error:
                errores.append(f"{Path(ruta).name}: {error}")
        self._cargar_adjuntos(id_actividad)
        if errores:
            self._mostrar_error("Algunos archivos no se pudieron agregar", "\n".join(errores))

    def _directorio_inicial_selector(self) -> str:
        directorio_predeterminado = (
            self.repositorio.directorio_base if self.repositorio is not None else None
        )
        return obtener_directorio_inicial(
            CONFIG_CRONO,
            CLAVE_ULTIMA_UBICACION_ADJUNTOS,
            directorio_predeterminado,
        )

    def _guardar_ultima_ubicacion(self, ruta_archivo: str):
        if CONFIG_CRONO is None:
            LOGGER.warning("No se pudo guardar la última ubicación: no hay archivo de configuración")
            return

        directorio = Path(ruta_archivo).expanduser().absolute().parent
        configuracion = QSettings(str(CONFIG_CRONO), QSettings.Format.IniFormat)
        configuracion.setValue(
            CLAVE_ULTIMA_UBICACION_ADJUNTOS,
            str(directorio),
        )
        configuracion.sync()
        if configuracion.status() != QSettings.Status.NoError:
            LOGGER.error(
                "No se pudo guardar la última ubicación de adjuntos: %s",
                configuracion.status().name,
            )
            QMessageBox.warning(
                self,
                "Error",
                "No se pudo guardar la última ubicación del selector de archivos.",
            )

    def _clonar(self):
        id_actividad = self._actividad_actual()
        id_adjunto = self._adjunto_actual()
        if id_actividad is None or id_adjunto is None or self.repositorio is None:
            return
        destinos = [
            actividad
            for actividad in self.actividades
            if _convertir_a_entero(actividad["id"]) != id_actividad
        ]
        if not destinos:
            QMessageBox.information(
                self,
                "Sin destinos",
                "Selecciona más actividades en la tabla para poder clonar el adjunto.",
            )
            return

        dialogo = QDialog(self)
        dialogo.setWindowTitle("Clonar adjunto a actividades")
        layout = QVBoxLayout(dialogo)
        checks = []
        for actividad in destinos:
            check = QCheckBox(
                f"{actividad.get('titulo') or 'Actividad'} (#{actividad['id']})"
            )
            layout.addWidget(check)
            checks.append((check, _convertir_a_entero(actividad["id"])))
        botones = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        botones.accepted.connect(dialogo.accept)
        botones.rejected.connect(dialogo.reject)
        layout.addWidget(botones)
        if dialogo.exec() != QDialog.DialogCode.Accepted:
            return

        ids_destino = [id_ for check, id_ in checks if check.isChecked()]
        try:
            self.repositorio.clonar(id_adjunto, ids_destino)
            QMessageBox.information(self, "Adjunto clonado", "Se vinculó el adjunto seleccionado.")
        except (RuntimeError, ValueError) as error:
            self._mostrar_error("No se pudo clonar el adjunto", error)

    def _copiar(self):
        id_adjunto = self._adjunto_actual()
        if id_adjunto is None or self.repositorio is None:
            return
        clave_ubicacion_copiar = "DialogosArchivos/Adjuntos/copiar"
        directorio = QFileDialog.getExistingDirectory(
            self,
            "Copiar adjunto a una carpeta",
            obtener_directorio_inicial(CONFIG_CRONO, clave_ubicacion_copiar),
        )
        if not directorio:
            return
        guardar_ultima_ubicacion(
            CONFIG_CRONO,
            clave_ubicacion_copiar,
            directorio,
            es_directorio=True,
        )
        try:
            ruta = self.repositorio.copiar_a(id_adjunto, Path(directorio))
            QMessageBox.information(self, "Archivo copiado", f"Se copió el archivo a:\n{ruta}")
        except (OSError, RuntimeError, ValueError) as error:
            self._mostrar_error("No se pudo copiar el archivo", error)

    def _localizar(self):
        id_adjunto = self._adjunto_actual()
        if id_adjunto is None or self.repositorio is None:
            return
        id_actividad = self._actividad_actual()
        if id_actividad is None:
            return
        ruta, _ = QFileDialog.getOpenFileName(
            self,
            "Localizar archivo adjunto",
            self._directorio_inicial_selector(),
        )
        if not ruta:
            return
        self._guardar_ultima_ubicacion(ruta)
        try:
            self.repositorio.localizar(id_adjunto, Path(ruta))
            self._cargar_adjuntos(id_actividad)
        except (OSError, RuntimeError, ValueError) as error:
            self._mostrar_error("No se pudo localizar el archivo", error)

    def _abrir(self):
        id_adjunto = self._adjunto_actual()
        if id_adjunto is None or self.repositorio is None:
            return
        try:
            ruta = self.repositorio.ruta_archivo(id_adjunto)
            if not ruta.is_file():
                raise ValueError(f"No se encontró el archivo adjunto: {ruta}")
            if not QDesktopServices.openUrl(QUrl.fromLocalFile(str(ruta))):
                raise RuntimeError(
                    "El sistema no pudo abrir el archivo con una aplicación asociada."
                )
        except (OSError, RuntimeError, ValueError) as error:
            self._mostrar_error("No se pudo abrir el archivo", error)

    def _renombrar(self):
        id_adjunto = self._adjunto_actual()
        if id_adjunto is None or self.repositorio is None:
            return
        id_actividad = self._actividad_actual()
        item_nombre = self.tabla.item(self.tabla.currentRow(), 0)
        if id_actividad is None or item_nombre is None:
            return
        nombre_actual = item_nombre.text()
        nombre, aceptado = QInputDialog.getText(
            self,
            "Renombrar adjunto",
            "Nuevo nombre:",
            text=nombre_actual,
        )
        if not aceptado:
            return
        try:
            self.repositorio.renombrar(id_adjunto, nombre)
            self._cargar_adjuntos(id_actividad)
        except (OSError, RuntimeError, ValueError) as error:
            self._mostrar_error("No se pudo renombrar el adjunto", error)

    def _editar_comentario(self):
        id_actividad = self._actividad_actual()
        id_adjunto = self._adjunto_actual()
        if id_actividad is None or id_adjunto is None or self.repositorio is None:
            return
        item_comentario = self.tabla.item(self.tabla.currentRow(), 1)
        if item_comentario is None:
            return
        comentario_actual = item_comentario.text()
        comentario, aceptado = QInputDialog.getMultiLineText(
            self,
            "Comentario del adjunto",
            "Comentario:",
            comentario_actual,
        )
        if not aceptado:
            return
        try:
            self.repositorio.guardar_comentario(id_actividad, id_adjunto, comentario)
            self._cargar_adjuntos(id_actividad)
        except RuntimeError as error:
            self._mostrar_error("No se pudo guardar el comentario", error)

    def _eliminar(self):
        id_actividad = self._actividad_actual()
        id_adjunto = self._adjunto_actual()
        if id_actividad is None or id_adjunto is None or self.repositorio is None:
            return
        respuesta = QMessageBox.question(
            self,
            "Eliminar adjunto",
            "¿Quitar este adjunto de la actividad?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if respuesta != QMessageBox.StandardButton.Yes:
            return
        try:
            self.repositorio.eliminar_asociacion(id_actividad, id_adjunto)
            self._cargar_adjuntos(id_actividad)
        except (OSError, RuntimeError, ValueError) as error:
            self._mostrar_error("No se pudo eliminar el adjunto", error)

    def _actualizar_acciones(self):
        actividad_actual = self._actividad_actual()
        adjunto_seleccionado = self._adjunto_actual() is not None
        repositorio = self.repositorio
        hay_repositorio = repositorio is not None
        self.boton_agregar.setEnabled(hay_repositorio and actividad_actual is not None)
        self.boton_clonar.setEnabled(hay_repositorio and adjunto_seleccionado)
        archivo_presente = False
        id_adjunto = self._adjunto_actual()
        if repositorio is not None and id_adjunto is not None:
            try:
                archivo_presente = repositorio.archivo_existe(id_adjunto)
            except (RuntimeError, ValueError) as error:
                self._mostrar_error("No se pudo verificar el archivo", error)
        self.boton_copiar.setEnabled(
            hay_repositorio and adjunto_seleccionado and archivo_presente
        )
        self.boton_abrir.setEnabled(
            hay_repositorio and adjunto_seleccionado and archivo_presente
        )
        self.boton_localizar.setEnabled(
            hay_repositorio and adjunto_seleccionado and not archivo_presente
        )
        self.boton_renombrar.setEnabled(
            hay_repositorio and adjunto_seleccionado and archivo_presente
        )
        self.boton_comentario.setEnabled(hay_repositorio and adjunto_seleccionado)
        self.boton_eliminar.setEnabled(hay_repositorio and adjunto_seleccionado)

    def _mostrar_error(self, titulo: str, error: object):
        mensaje = str(error)
        LOGGER.error("%s: %s", titulo, mensaje)
        QMessageBox.warning(self, titulo, mensaje)
