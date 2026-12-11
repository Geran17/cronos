import os
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QColor, QDesktopServices
from PySide6.QtSql import QSqlDatabase
from PySide6.QtWidgets import (
    QFileDialog,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMenu,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from interfaz.pyside6.adjuntos import (
    RepositorioAdjuntos,
    _convertir_a_entero,
    crear_repositorio_adjuntos,
)
from interfaz.pyside6.iconos import obtener_icono
from interfaz.pyside6.persistencia_archivos import (
    guardar_ultima_ubicacion,
    obtener_directorio_inicial,
)
from utilidades.configuraciones import CONFIG_CRONO, LOGGER

CLAVE_UBICACION_LOCALIZAR = "DialogosArchivos/BuscadorAdjuntos/localizar"
CLAVE_UBICACION_COPIAR = "DialogosArchivos/BuscadorAdjuntos/copiar"


class BuscadorAdjuntos(QWidget):
    ENCABEZADOS = (
        "Archivo",
        "Tamaño",
        "Fecha de creación",
        "Fecha de modificación",
        "Actividad",
        "Asignatura",
        "Ruta",
    )

    def __init__(self, conexion: QSqlDatabase, parent=None):
        super().__init__(parent)
        self.conexion = conexion
        self.repositorio: RepositorioAdjuntos | None = None
        self._crear_interfaz()
        self._cargar_adjuntos()

    def _crear_interfaz(self):
        layout_principal = QVBoxLayout(self)
        layout_busqueda = QHBoxLayout()
        self.line_buscar = QLineEdit()
        self.line_buscar.setPlaceholderText(
            "Buscar por archivo, actividad, asignatura o ruta…"
        )
        self.line_buscar.textChanged.connect(self._filtrar)
        layout_busqueda.addWidget(self.line_buscar, stretch=1)
        self.boton_actualizar = QPushButton("Actualizar")
        self.boton_actualizar.clicked.connect(self._cargar_adjuntos)
        layout_busqueda.addWidget(self.boton_actualizar)
        layout_principal.addLayout(layout_busqueda)

        self.tabla = QTableWidget(0, len(self.ENCABEZADOS))
        self.tabla.setHorizontalHeaderLabels(self.ENCABEZADOS)
        self.tabla.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.tabla.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.tabla.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.tabla.horizontalHeader().setStretchLastSection(True)
        self.tabla.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tabla.customContextMenuRequested.connect(self._mostrar_menu_contextual)
        layout_principal.addWidget(self.tabla, stretch=1)

        self.etiqueta_estado = QLabel()
        layout_principal.addWidget(self.etiqueta_estado)

    def _cargar_adjuntos(self):
        self.tabla.setRowCount(0)
        self.repositorio = crear_repositorio_adjuntos(self.conexion)
        repositorio = self.repositorio
        if repositorio is None:
            self.etiqueta_estado.setText(
                "Configura la ruta base en Organización de Archivos para consultar adjuntos."
            )
            return

        try:
            adjuntos = repositorio.listar_todos()
        except RuntimeError as error:
            self._mostrar_error("No se pudieron cargar los adjuntos", error)
            return

        metadatos_por_adjunto: dict[int, tuple[str, str, str, bool]] = {}
        try:
            for adjunto in adjuntos:
                id_adjunto = _convertir_a_entero(adjunto["id"])
                if id_adjunto not in metadatos_por_adjunto:
                    metadatos_por_adjunto[id_adjunto] = self._metadatos_archivo(
                        repositorio,
                        id_adjunto,
                    )
                tamano, fecha_creacion, fecha_modificacion, presente = (
                    metadatos_por_adjunto[id_adjunto]
                )

                fila = self.tabla.rowCount()
                self.tabla.insertRow(fila)
                item_nombre = QTableWidgetItem(str(adjunto["nombre"]))
                item_nombre.setData(
                    Qt.ItemDataRole.UserRole,
                    (
                        id_adjunto,
                        _convertir_a_entero(adjunto["id_actividad"]),
                        presente,
                    ),
                )
                if not presente:
                    item_nombre.setForeground(QColor("red"))
                    item_nombre.setToolTip("Archivo no encontrado en la ruta registrada.")
                self.tabla.setItem(fila, 0, item_nombre)
                self.tabla.setItem(fila, 1, QTableWidgetItem(tamano))
                self.tabla.setItem(fila, 2, QTableWidgetItem(fecha_creacion))
                self.tabla.setItem(fila, 3, QTableWidgetItem(fecha_modificacion))
                self.tabla.setItem(fila, 4, QTableWidgetItem(str(adjunto["actividad"])))
                asignatura = " - ".join(
                    parte
                    for parte in (
                        str(adjunto["codigo_asignatura"]),
                        str(adjunto["asignatura"]),
                    )
                    if parte
                )
                self.tabla.setItem(fila, 5, QTableWidgetItem(asignatura))
                self.tabla.setItem(
                    fila,
                    6,
                    QTableWidgetItem(str(adjunto["ruta_relativa"])),
                )
        except (RuntimeError, ValueError) as error:
            self.tabla.setRowCount(0)
            self._mostrar_error("No se pudieron leer los datos de los adjuntos", error)
            return

        self.tabla.resizeColumnsToContents()
        self._filtrar(self.line_buscar.text())

    @staticmethod
    def _metadatos_archivo(
        repositorio: RepositorioAdjuntos,
        id_adjunto: int,
    ) -> tuple[str, str, str, bool]:
        try:
            ruta = repositorio.ruta_archivo(id_adjunto)
            if not ruta.is_file():
                return "No disponible", "No disponible", "No disponible", False
            informacion = ruta.stat()
        except OSError:
            return "No disponible", "No disponible", "No disponible", False

        fecha_creacion = getattr(informacion, "st_birthtime", None)
        if fecha_creacion is None and os.name == "nt":
            fecha_creacion = informacion.st_ctime
        texto_creacion = (
            datetime.fromtimestamp(fecha_creacion).strftime("%Y-%m-%d %H:%M:%S")
            if isinstance(fecha_creacion, (int, float))
            else "No disponible"
        )
        fecha_modificacion = datetime.fromtimestamp(
            informacion.st_mtime
        ).strftime("%Y-%m-%d %H:%M:%S")
        return (
            BuscadorAdjuntos._formatear_tamano(informacion.st_size),
            texto_creacion,
            fecha_modificacion,
            True,
        )

    @staticmethod
    def _formatear_tamano(tamano: int) -> str:
        if tamano < 1024:
            return f"{tamano} B"
        valor = float(tamano)
        for unidad in ("KB", "MB", "GB", "TB"):
            valor /= 1024
            if valor < 1024 or unidad == "TB":
                return f"{valor:.1f} {unidad}"
        return f"{tamano} B"

    def _filtrar(self, texto: str):
        filtro = texto.strip().casefold()
        visibles = 0
        for fila in range(self.tabla.rowCount()):
            coincide = not filtro or any(
                filtro in (
                    self.tabla.item(fila, columna).text().casefold()
                    if self.tabla.item(fila, columna) is not None
                    else ""
                )
                for columna in range(self.tabla.columnCount())
            )
            self.tabla.setRowHidden(fila, not coincide)
            visibles += int(coincide)
        self.etiqueta_estado.setText(
            f"{visibles} de {self.tabla.rowCount()} asociaciones"
        )

    def _seleccion_actual(self) -> tuple[int, int, bool] | None:
        fila = self.tabla.currentRow()
        if fila < 0:
            return None
        item = self.tabla.item(fila, 0)
        if item is None:
            return None
        datos = item.data(Qt.ItemDataRole.UserRole)
        if not isinstance(datos, tuple) or len(datos) != 3:
            return None
        try:
            return (
                _convertir_a_entero(datos[0]),
                _convertir_a_entero(datos[1]),
                bool(datos[2]),
            )
        except TypeError:
            return None

    def _mostrar_menu_contextual(self, posicion):
        indice = self.tabla.indexAt(posicion)
        if not indice.isValid():
            return
        self.tabla.selectRow(indice.row())
        menu = self._crear_menu_contextual()
        if menu is not None:
            menu.exec(self.tabla.viewport().mapToGlobal(posicion))

    def _crear_menu_contextual(self) -> QMenu | None:
        seleccion = self._seleccion_actual()
        repositorio = self.repositorio
        if seleccion is None or repositorio is None:
            return None
        _, _, presente = seleccion
        menu = QMenu(self.tabla)
        accion_abrir = menu.addAction("Abrir")
        accion_abrir.setIcon(obtener_icono("external-link"))
        accion_copiar = menu.addAction("Copiar a carpeta…")
        accion_copiar.setIcon(obtener_icono("folder-open"))
        accion_localizar = menu.addAction("Localizar archivo…")
        accion_localizar.setIcon(obtener_icono("search"))
        accion_renombrar = menu.addAction("Renombrar")
        accion_renombrar.setIcon(obtener_icono("pencil"))
        menu.addSeparator()
        accion_quitar = menu.addAction("Quitar asociación de la actividad")
        accion_quitar.setIcon(obtener_icono("trash"))
        accion_abrir.setEnabled(presente)
        accion_copiar.setEnabled(presente)
        accion_localizar.setEnabled(not presente)
        accion_renombrar.setEnabled(presente)
        accion_abrir.triggered.connect(self._abrir)
        accion_copiar.triggered.connect(self._copiar)
        accion_localizar.triggered.connect(self._localizar)
        accion_renombrar.triggered.connect(self._renombrar)
        accion_quitar.triggered.connect(self._quitar_asociacion)
        return menu

    def _abrir(self):
        seleccion = self._seleccion_actual()
        repositorio = self.repositorio
        if seleccion is None or repositorio is None:
            return
        id_adjunto, _, _ = seleccion
        try:
            ruta = repositorio.ruta_archivo(id_adjunto)
            if not ruta.is_file():
                raise ValueError(f"No se encontró el archivo adjunto: {ruta}")
            if not QDesktopServices.openUrl(QUrl.fromLocalFile(str(ruta))):
                raise RuntimeError(
                    "El sistema no pudo abrir el archivo con una aplicación asociada."
                )
        except (OSError, RuntimeError, ValueError) as error:
            self._mostrar_error("No se pudo abrir el archivo", error)

    def _copiar(self):
        seleccion = self._seleccion_actual()
        repositorio = self.repositorio
        if seleccion is None or repositorio is None:
            return
        directorio = QFileDialog.getExistingDirectory(
            self,
            "Copiar adjunto a una carpeta",
            obtener_directorio_inicial(CONFIG_CRONO, CLAVE_UBICACION_COPIAR),
        )
        if not directorio:
            return
        guardar_ultima_ubicacion(
            CONFIG_CRONO,
            CLAVE_UBICACION_COPIAR,
            directorio,
            es_directorio=True,
        )
        id_adjunto, _, _ = seleccion
        try:
            ruta = repositorio.copiar_a(id_adjunto, Path(directorio))
            QMessageBox.information(self, "Archivo copiado", f"Se copió el archivo a:\n{ruta}")
        except (OSError, RuntimeError, ValueError) as error:
            self._mostrar_error("No se pudo copiar el archivo", error)

    def _localizar(self):
        seleccion = self._seleccion_actual()
        repositorio = self.repositorio
        if seleccion is None or repositorio is None:
            return
        ruta, _ = QFileDialog.getOpenFileName(
            self,
            "Localizar archivo adjunto",
            obtener_directorio_inicial(CONFIG_CRONO, CLAVE_UBICACION_LOCALIZAR),
        )
        if not ruta:
            return
        guardar_ultima_ubicacion(
            CONFIG_CRONO,
            CLAVE_UBICACION_LOCALIZAR,
            ruta,
        )
        id_adjunto, _, _ = seleccion
        try:
            repositorio.localizar(id_adjunto, Path(ruta))
            self._cargar_adjuntos()
        except (OSError, RuntimeError, ValueError) as error:
            self._mostrar_error("No se pudo localizar el archivo", error)

    def _renombrar(self):
        seleccion = self._seleccion_actual()
        repositorio = self.repositorio
        if seleccion is None or repositorio is None:
            return
        item_nombre = self.tabla.item(self.tabla.currentRow(), 0)
        if item_nombre is None:
            return
        nombre, aceptado = QInputDialog.getText(
            self,
            "Renombrar adjunto",
            "Nuevo nombre:",
            text=item_nombre.text(),
        )
        if not aceptado:
            return
        id_adjunto, _, _ = seleccion
        try:
            repositorio.renombrar(id_adjunto, nombre)
            self._cargar_adjuntos()
        except (OSError, RuntimeError, ValueError) as error:
            self._mostrar_error("No se pudo renombrar el adjunto", error)

    def _quitar_asociacion(self):
        seleccion = self._seleccion_actual()
        repositorio = self.repositorio
        if seleccion is None or repositorio is None:
            return
        id_adjunto, id_actividad, _ = seleccion
        item_actividad = self.tabla.item(self.tabla.currentRow(), 4)
        actividad = item_actividad.text() if item_actividad is not None else ""
        respuesta = QMessageBox.question(
            self,
            "Quitar asociación",
            "¿Quitar el adjunto de la actividad "
            f"«{actividad}»? Si no está asociado a otras actividades, también se borrará el archivo.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if respuesta != QMessageBox.StandardButton.Yes:
            return
        try:
            repositorio.eliminar_asociacion(id_actividad, id_adjunto)
            self._cargar_adjuntos()
        except (OSError, RuntimeError, ValueError) as error:
            self._mostrar_error("No se pudo quitar la asociación", error)

    def _mostrar_error(self, titulo: str, error: object):
        LOGGER.error("%s: %s", titulo, error)
        QMessageBox.warning(self, titulo, str(error))
