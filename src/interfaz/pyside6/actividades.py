import csv
import math

from PySide6.QtCore import (
    QDate,
    QEvent,
    QItemSelectionModel,
    QSettings,
    QSortFilterProxyModel,
    Qt,
)
from PySide6.QtGui import QColor, QFont, QPalette
from PySide6.QtSql import QSqlQuery, QSqlRelation, QSqlRelationalTableModel
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QCompleter,
    QDateEdit,
    QDialog,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMenu,
    QMessageBox,
    QPushButton,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QTableView,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from interfaz.pyside6.auxiliares import obtener_conexion
from interfaz.pyside6.iconos import crear_titulo_con_icono, obtener_icono
from interfaz.pyside6.adjuntos import (
    DialogoAdjuntos,
    crear_repositorio_adjuntos,
)
from interfaz.pyside6.tablas import (
    configurar_menu_contextual,
    configurar_tabla,
)
from interfaz.pyside6.persistencia_archivos import (
    guardar_ultima_ubicacion,
    obtener_directorio_inicial,
)
from interfaz.pyside6.tipos_actividades import CLAVE_COLORES
from interfaz.pyside6.estilos import (
    ESTILO_PUSH_BUTTON_AGREGAR,
    ESTILO_PUSH_BUTTON_EDITAR,
    ESTILO_PUSH_BUTTON_ELIMINAR,
)
from utilidades.configuraciones import CONFIG_CRONO, LOGGER

INDICES_COLUMNAS = {
    "id_actividad": 0,
    "id_inscripcion": 1,
    "id_tipoactividad": 2,
    "titulo": 3,
    "descripcion": 4,
    "fecha_inicio": 5,
    "fecha_limite": 6,
    "fecha_entrega": 7,
    "dias_desarrollo": 8,
    "puntaje": 9,
    "estado": 10,
    "adjuntos": 11,
}
ESTADOS = ("Pendiente", "Entregada", "Calificada", "No Entregada")
TAMANO_PAGINA = 50
CLAVE_ULTIMA_CONSULTA = "Actividades/ultima_consulta"
CLAVE_UBICACION_IMPORTACION = "DialogosArchivos/Actividades/importacion"


def _convertir_a_entero(valor: object) -> int:
    if isinstance(valor, int):
        return valor
    if isinstance(valor, str):
        return int(valor)
    raise TypeError(f"Se esperaba un entero o texto numérico, se recibió {type(valor).__name__}.")


def _leer_actividades_csv(ruta: str) -> list[dict[str, object]]:
    with open(ruta, encoding="utf-8-sig", newline="") as archivo:
        muestra = archivo.read(8192)
        if not muestra.strip():
            raise ValueError("El archivo CSV está vacío.")
        archivo.seek(0)
        try:
            dialecto = csv.Sniffer().sniff(muestra, delimiters=",;")
        except csv.Error as error:
            raise ValueError("No se pudo detectar el separador del archivo CSV.") from error

        lector = csv.DictReader(archivo, dialect=dialecto)
        if not lector.fieldnames:
            raise ValueError("El archivo CSV debe incluir encabezados.")

        encabezados = [encabezado.strip().casefold() for encabezado in lector.fieldnames]
        if len(set(encabezados)) != len(encabezados):
            raise ValueError("El archivo CSV contiene encabezados duplicados.")
        columnas = dict(zip(encabezados, lector.fieldnames))
        requeridas = {"titulo", "tipo"}
        if not requeridas.issubset(columnas):
            raise ValueError("El CSV debe incluir las columnas titulo y tipo.")

        actividades = []
        for registro in lector:
            numero_fila = lector.line_num
            if None in registro:
                raise ValueError(f"La fila {numero_fila} tiene más columnas de las esperadas.")
            if all(valor is None or not valor.strip() for valor in registro.values()):
                continue

            titulo = (registro.get(columnas["titulo"]) or "").strip()
            tipo = (registro.get(columnas["tipo"]) or "").strip()
            if not titulo or not tipo:
                raise ValueError(f"La fila {numero_fila} debe incluir titulo y tipo.")

            fechas = {}
            for campo in ("fecha_inicio", "fecha_limite", "fecha_entrega"):
                valor = (registro.get(columnas[campo]) or "").strip() if campo in columnas else ""
                if valor:
                    fecha = QDate.fromString(valor, Qt.DateFormat.ISODate)
                    if not fecha.isValid():
                        raise ValueError(
                            f"La fecha {campo} de la fila {numero_fila} debe usar el formato AAAA-MM-DD."
                        )
                fechas[campo] = valor or None

            fecha_inicio = fechas["fecha_inicio"]
            fecha_limite = fechas["fecha_limite"]
            fecha_entrega = fechas["fecha_entrega"]
            if fecha_inicio and fecha_limite and fecha_limite < fecha_inicio:
                raise ValueError(
                    f"La fecha límite de la fila {numero_fila} no puede ser anterior a la fecha de inicio."
                )
            if fecha_inicio and fecha_entrega and fecha_entrega < fecha_inicio:
                raise ValueError(
                    f"La fecha de entrega de la fila {numero_fila} no puede ser anterior a la fecha de inicio."
                )

            puntaje_texto = (
                (registro.get(columnas["puntaje"]) or "").strip() if "puntaje" in columnas else ""
            )
            try:
                puntaje = float(puntaje_texto) if puntaje_texto else None
            except ValueError as error:
                raise ValueError(
                    f"El puntaje de la fila {numero_fila} debe ser un número válido."
                ) from error
            if puntaje is not None and (not math.isfinite(puntaje) or puntaje < 0):
                raise ValueError(
                    f"El puntaje de la fila {numero_fila} debe ser mayor o igual a cero."
                )

            estado = (
                (registro.get(columnas["estado"]) or "").strip() if "estado" in columnas else ""
            ) or "Pendiente"
            if estado not in ESTADOS:
                raise ValueError(
                    f"El estado de la fila {numero_fila} debe ser uno de: {', '.join(ESTADOS)}."
                )

            dias = None
            if fecha_inicio and fecha_limite:
                inicio = QDate.fromString(fecha_inicio, Qt.DateFormat.ISODate)
                limite = QDate.fromString(fecha_limite, Qt.DateFormat.ISODate)
                dias = inicio.daysTo(limite)

            actividades.append(
                {
                    "numero_fila": numero_fila,
                    "tipo": tipo,
                    "titulo": titulo,
                    "descripcion": (
                        (registro.get(columnas["descripcion"]) or "").strip() or None
                        if "descripcion" in columnas
                        else None
                    ),
                    "fecha_inicio": fecha_inicio,
                    "fecha_limite": fecha_limite,
                    "fecha_entrega": fecha_entrega,
                    "dias_desarrollo": dias,
                    "puntaje": puntaje,
                    "estado": estado,
                }
            )

        if not actividades:
            raise ValueError("El archivo CSV no contiene actividades para importar.")
        return actividades


def _formatear_inscripcion(
    codigo,
    nombre,
    fecha_inscripcion,
    periodo,
    seccion,
    estado,
) -> str:
    asignatura = f"{codigo} - {nombre}" if codigo and nombre else (nombre or codigo)
    anio = str(fecha_inscripcion)[:4] if fecha_inscripcion else None
    return " - ".join(
        str(parte)
        for parte in (
            asignatura,
            f"Año {anio}" if anio else None,
            periodo,
            seccion,
            estado,
        )
        if parte
    )


class DelegadoColorActividad(QStyledItemDelegate):
    def __init__(self, modelo: QSqlRelationalTableModel, parent=None):
        super().__init__(parent)
        self.modelo = modelo
        self.colores_por_actividad: dict[int, QColor] = {}
        self.actualizar_colores()

    def actualizar_colores(self):
        self.colores_por_actividad.clear()
        if CONFIG_CRONO is None:
            LOGGER.error("No se pudo acceder al archivo de configuraciones para los colores")
            return

        configuracion = QSettings(str(CONFIG_CRONO), QSettings.Format.IniFormat)
        consulta = QSqlQuery(db=self.modelo.database())
        if not consulta.exec("SELECT id_actividad, id_tipoactividad FROM Actividad"):
            LOGGER.error(
                "No se pudieron cargar los colores de actividades: %s",
                consulta.lastError().text(),
            )
            return

        while consulta.next():
            actividad_id = _convertir_a_entero(consulta.value("id_actividad"))
            tipo_id = consulta.value("id_tipoactividad")
            valor = configuracion.value(f"{CLAVE_COLORES}/{tipo_id}")
            if valor is None:
                continue
            color = QColor(str(valor))
            if not color.isValid():
                LOGGER.warning(
                    "El color guardado para el tipo %s no es válido: %s",
                    tipo_id,
                    valor,
                )
                continue
            self.colores_por_actividad[actividad_id] = color

    def initStyleOption(self, option: QStyleOptionViewItem, index):
        super().initStyleOption(option, index)
        if index.column() != INDICES_COLUMNAS["id_tipoactividad"]:
            return

        indice_origen = (
            index
            if index.model() is self.modelo
            else index.model().mapToSource(index)
        )
        actividad_id = self.modelo.record(indice_origen.row()).value("id_actividad")
        try:
            color = self.colores_por_actividad.get(_convertir_a_entero(actividad_id))
        except (TypeError, ValueError):
            color = None
        if color is None:
            return

        option.palette.setColor(QPalette.ColorRole.Text, color)


class DelegadoAsignaturaActividad(QStyledItemDelegate):
    def __init__(self, modelo: QSqlRelationalTableModel, parent=None):
        super().__init__(parent)
        self.modelo = modelo
        self.asignaturas_por_actividad: dict[int, str] = {}
        self.modelo.modelReset.connect(self.actualizar_asignaturas)
        self.actualizar_asignaturas()

    def actualizar_asignaturas(self):
        self.asignaturas_por_actividad.clear()
        consulta = QSqlQuery(db=self.modelo.database())
        if not consulta.exec(
            "SELECT act.id_actividad, a.codigo, a.nombre "
            "FROM Actividad AS act "
            "JOIN Inscripcion AS i ON i.id_inscripcion = act.id_inscripcion "
            "JOIN Asignatura AS a ON a.id_asignatura = i.id_asignatura"
        ):
            LOGGER.error(
                "No se pudieron cargar las asignaturas de las actividades: %s",
                consulta.lastError().text(),
            )
            return

        while consulta.next():
            actividad_id = _convertir_a_entero(consulta.value("id_actividad"))
            codigo = consulta.value("codigo")
            nombre = consulta.value("nombre")
            self.asignaturas_por_actividad[actividad_id] = (
                f"{codigo} - {nombre}" if codigo else str(nombre)
            )

    def initStyleOption(self, option: QStyleOptionViewItem, index):
        super().initStyleOption(option, index)
        indice_origen = (
            index
            if index.model() is self.modelo
            else index.model().mapToSource(index)
        )
        valor = self.modelo.record(indice_origen.row()).value("id_actividad")
        try:
            actividad_id = _convertir_a_entero(valor)
        except (TypeError, ValueError):
            return
        option.text = self.asignaturas_por_actividad.get(actividad_id, "")


class ModeloActividadesPaginado(QSortFilterProxyModel):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.pagina = 0

    def filterAcceptsRow(self, source_row: int, source_parent) -> bool:
        inicio = self.pagina * TAMANO_PAGINA
        return inicio <= source_row < inicio + TAMANO_PAGINA

    def sort(self, column: int, order=Qt.SortOrder.AscendingOrder):
        modelo = self.sourceModel()
        if modelo is not None and column >= 0:
            modelo.sort(column, order)
        self.invalidate()

    def establecer_pagina(self, pagina: int):
        self.pagina = max(0, pagina)
        self.invalidate()


class Actividades(QWidget):
    def __init__(self):
        super().__init__()

        conexion = obtener_conexion()
        self.modelo: QSqlRelationalTableModel | None = None
        self.modelo_paginado = ModeloActividadesPaginado(self)
        if conexion is not None:
            self.modelo = QSqlRelationalTableModel(db=conexion)

        self._crear()
        self.configurar_tabla()

    def _crear(self):
        layout_main = QVBoxLayout()
        layout_titulo = QVBoxLayout()
        layout_main.addLayout(layout_titulo)
        layout_operaciones = QHBoxLayout()
        layout_main.addLayout(layout_operaciones)

        label_titulo = crear_titulo_con_icono("Actividades", "list-todo")
        layout_titulo.addWidget(label_titulo)
        font = QFont()
        font.setPointSize(14)
        label_titulo.setFont(font)
        frame_linea = QFrame()
        frame_linea.setFrameShape(QFrame.Shape.HLine)
        layout_titulo.addWidget(frame_linea)

        self.line_buscar = QLineEdit()
        self.line_buscar.setPlaceholderText(
            "Busca por título, tipo, asignatura, estado, inscripción o fecha"
        )
        self.line_buscar.textChanged.connect(self.on_buscar)
        layout_operaciones.addWidget(self.line_buscar)

        self.push_agregar = QPushButton("Agregar")
        self.push_agregar.setIcon(obtener_icono("plus"))
        self.push_agregar.clicked.connect(self.on_dialogo_agregar)
        self.push_agregar.setToolTip("Agrega una nueva actividad")
        self.push_agregar.setStyleSheet(ESTILO_PUSH_BUTTON_AGREGAR)
        layout_operaciones.addWidget(self.push_agregar)

        self.push_importar_csv = QPushButton("Importar CSV")
        self.push_importar_csv.setIcon(obtener_icono("file-up"))
        self.push_importar_csv.clicked.connect(self.on_importar_csv)
        self.push_importar_csv.setToolTip("Carga actividades desde un archivo CSV")
        layout_operaciones.addWidget(self.push_importar_csv)

        self.push_editar = QPushButton("Editar")
        self.push_editar.setIcon(obtener_icono("pencil"))
        self.push_editar.clicked.connect(self.on_dialogo_editar)
        self.push_editar.setToolTip("Edita la actividad seleccionada")
        self.push_editar.setStyleSheet(ESTILO_PUSH_BUTTON_EDITAR)
        layout_operaciones.addWidget(self.push_editar)

        self.push_eliminar = QPushButton("Eliminar")
        self.push_eliminar.setIcon(obtener_icono("trash"))
        self.push_eliminar.clicked.connect(self.on_dialogo_eliminar)
        self.push_eliminar.setToolTip("Elimina la actividad seleccionada")
        self.push_eliminar.setStyleSheet(ESTILO_PUSH_BUTTON_ELIMINAR)
        layout_operaciones.addWidget(self.push_eliminar)

        layout_filtros = QHBoxLayout()
        layout_main.addLayout(layout_filtros)

        layout_filtros.addWidget(QLabel("Año"))
        self.combo_filtro_anio = QComboBox()
        self.combo_filtro_anio.addItem("Todos", userData="*")
        layout_filtros.addWidget(self.combo_filtro_anio)

        layout_filtros.addWidget(QLabel("Asignatura"))
        self.combo_filtro_asignatura = QComboBox()
        self.combo_filtro_asignatura.addItem("Todas", userData="*")
        layout_filtros.addWidget(self.combo_filtro_asignatura)

        layout_filtros.addWidget(QLabel("Tipo"))
        self.combo_filtro_tipo = QComboBox()
        self.combo_filtro_tipo.addItem("Todos", userData="*")
        layout_filtros.addWidget(self.combo_filtro_tipo)

        layout_filtros.addWidget(QLabel("Estado"))
        self.combo_filtro_estado = QComboBox()
        self.combo_filtro_estado.addItem("Todos", userData="*")
        layout_filtros.addWidget(self.combo_filtro_estado)
        layout_filtros.addStretch()

        layout_tabla = QVBoxLayout()
        layout_main.addLayout(layout_tabla)
        self.tabla = QTableView()
        layout_tabla.addWidget(self.tabla)

        layout_paginacion = QHBoxLayout()
        layout_tabla.addLayout(layout_paginacion)
        self.button_pagina_anterior = QPushButton("Anterior")
        self.button_pagina_anterior.setIcon(obtener_icono("chevron-left"))
        self.button_pagina_anterior.clicked.connect(
            lambda: self._cambiar_pagina(-1)
        )
        layout_paginacion.addWidget(self.button_pagina_anterior)
        self.label_pagina = QLabel("Página 1 de 1")
        layout_paginacion.addWidget(self.label_pagina)
        self.button_pagina_siguiente = QPushButton("Siguiente")
        self.button_pagina_siguiente.setIcon(obtener_icono("chevron-right"))
        self.button_pagina_siguiente.clicked.connect(
            lambda: self._cambiar_pagina(1)
        )
        layout_paginacion.addWidget(self.button_pagina_siguiente)
        layout_paginacion.addStretch()
        self.setLayout(layout_main)
        self.tabla.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tabla.customContextMenuRequested.connect(
            self._mostrar_menu_contextual
        )

    def _mostrar_menu_contextual(self, posicion):
        indice = self.tabla.indexAt(posicion)
        if not indice.isValid():
            return

        seleccion = self.tabla.selectionModel()
        filas_seleccionadas = {fila.row() for fila in seleccion.selectedRows()}
        if indice.row() not in filas_seleccionadas:
            seleccion.clearSelection()
            self.tabla.selectRow(indice.row())
        seleccion.setCurrentIndex(
            indice,
            QItemSelectionModel.SelectionFlag.NoUpdate,
        )

        menu = QMenu(self.tabla)
        accion_agregar = menu.addAction("Agregar", self.on_dialogo_agregar)
        accion_agregar.setIcon(obtener_icono("plus"))
        accion_importar = menu.addAction("Importar CSV", self.on_importar_csv)
        accion_importar.setIcon(obtener_icono("file-up"))
        menu.addSeparator()
        accion_editar = menu.addAction("Editar", self.on_dialogo_editar)
        accion_editar.setIcon(obtener_icono("pencil"))
        accion_eliminar = menu.addAction("Eliminar", self.on_dialogo_eliminar)
        accion_eliminar.setIcon(obtener_icono("trash"))
        menu.addSeparator()
        accion_adjuntar = menu.addAction(
            "Adjuntar archivos",
            self.on_adjuntar_archivos,
        )
        accion_adjuntar.setIcon(obtener_icono("paperclip"))
        menu_estado = menu.addMenu("Cambiar estado")
        for estado in ESTADOS:
            accion = menu_estado.addAction(estado)
            accion.triggered.connect(
                lambda _checked=False, valor=estado: (
                    self.cambiar_estado_seleccionadas(valor)
                )
            )
        self._ejecutar_menu_contextual(
            menu,
            self.tabla.viewport().mapToGlobal(posicion),
        )

    def on_adjuntar_archivos(self):
        if self.modelo is None:
            return

        actividades_seleccionadas = []
        for fila in self.tabla.selectionModel().selectedRows():
            registro = self.modelo.record(self.modelo_paginado.mapToSource(fila).row())
            actividades_seleccionadas.append(
                {
                    "id": _convertir_a_entero(registro.value("id_actividad")),
                    "titulo": str(registro.value("titulo") or ""),
                }
            )
        if not actividades_seleccionadas:
            return

        dialogo = DialogoAdjuntos(
            self.modelo.database(),
            actividades_seleccionadas,
            self,
        )
        dialogo.exec()
        self._actualizar_conteos_adjuntos()

    def _actualizar_conteos_adjuntos(self):
        if self.modelo is None:
            return

        ids_seleccionados = []
        if self.tabla.selectionModel() is not None:
            for fila in self.tabla.selectionModel().selectedRows():
                registro = self.modelo.record(self.modelo_paginado.mapToSource(fila).row())
                ids_seleccionados.append(
                    _convertir_a_entero(registro.value("id_actividad"))
                )

        if not self.modelo.select():
            error = self.modelo.lastError().text()
            LOGGER.error("No se pudieron actualizar las cantidades de adjuntos: %s", error)
            QMessageBox.warning(
                self,
                "Error",
                f"No se pudieron actualizar las cantidades de adjuntos: {error}",
            )
            return

        self._cargar_todas_las_filas()
        self._actualizar_paginacion()
        seleccion = self.tabla.selectionModel()
        if seleccion is not None:
            seleccion.clearSelection()
            ids_por_fila = {}
            for fila in range(self.modelo_paginado.rowCount()):
                indice_origen = self.modelo_paginado.mapToSource(
                    self.modelo_paginado.index(fila, 0)
                )
                id_actividad = _convertir_a_entero(
                    self.modelo.record(indice_origen.row()).value("id_actividad")
                )
                ids_por_fila[id_actividad] = fila
            for id_actividad in ids_seleccionados:
                fila = ids_por_fila.get(id_actividad)
                if fila is not None:
                    seleccion.select(
                        self.modelo_paginado.index(fila, 0),
                        QItemSelectionModel.SelectionFlag.Select
                        | QItemSelectionModel.SelectionFlag.Rows,
                    )

    @staticmethod
    def _ejecutar_menu_contextual(menu: QMenu, posicion):
        menu.exec(posicion)

    def cambiar_estado_seleccionadas(self, estado: str):
        if self.modelo is None:
            return
        if estado not in ESTADOS:
            LOGGER.error("No se puede asignar un estado de actividad no reconocido: %s", estado)
            return

        filas = self.tabla.selectionModel().selectedRows()
        if not filas:
            return
        ids_actividad = [
            _convertir_a_entero(
                self.modelo.record(self.modelo_paginado.mapToSource(fila).row()).value(
                    "id_actividad"
                )
            )
            for fila in filas
        ]
        placeholders = ", ".join("?" for _ in ids_actividad)
        consulta = QSqlQuery(db=self.modelo.database())
        if not consulta.prepare(
            "UPDATE Actividad SET estado = ? "
            f"WHERE id_actividad IN ({placeholders})"
        ):
            error = consulta.lastError().text()
            LOGGER.error("No se pudo preparar el cambio de estado: %s", error)
            QMessageBox.warning(
                self,
                "Error",
                f"No se pudo preparar el cambio de estado: {error}",
            )
            return

        consulta.addBindValue(estado)
        for actividad_id in ids_actividad:
            consulta.addBindValue(actividad_id)
        if not consulta.exec():
            error = consulta.lastError().text()
            LOGGER.error("No se pudieron cambiar los estados de las actividades: %s", error)
            QMessageBox.warning(
                self,
                "Error",
                f"No se pudieron cambiar los estados de las actividades: {error}",
            )
            return

        if not self.modelo.select():
            error = self.modelo.lastError().text()
            LOGGER.error("No se pudieron actualizar las actividades: %s", error)
            QMessageBox.warning(
                self,
                "Error",
                f"Se cambiaron los estados, pero no se pudo actualizar la tabla: {error}",
            )
            return
        self._cargar_todas_las_filas()
        self.tabla.clearSelection()
        self._actualizar_paginacion()

    def configurar_tabla(self):
        if self.modelo is None:
            LOGGER.warning("El modelo de la tabla no se pudo cargar: %s", self.modelo)
            return

        self.modelo.setTable("Actividad")
        self.modelo.setRelation(
            INDICES_COLUMNAS["id_inscripcion"],
            QSqlRelation("Inscripcion", "id_inscripcion", "seccion"),
        )
        self.modelo.setRelation(
            INDICES_COLUMNAS["id_tipoactividad"],
            QSqlRelation("TipoActividad", "id_tipoactividad", "nombre"),
        )
        self.modelo.setJoinMode(QSqlRelationalTableModel.JoinMode.LeftJoin)
        self.modelo.setEditStrategy(QSqlRelationalTableModel.EditStrategy.OnManualSubmit)
        if not self.modelo.select():
            LOGGER.error("Error al cargar las actividades: %s", self.modelo.lastError().text())
        self._cargar_todas_las_filas()

        encabezados = (
            "Id",
            "Asignatura",
            "Tipo",
            "Título",
            "Descripción",
            "Inicio",
            "Fecha límite",
            "Fecha entrega",
            "Días desarrollo",
            "Puntaje",
            "Estado",
            "Adjuntos",
        )
        for columna, encabezado in enumerate(encabezados):
            self.modelo.setHeaderData(columna, Qt.Orientation.Horizontal, encabezado)

        self.modelo_paginado.setSourceModel(self.modelo)
        self.tabla.setModel(self.modelo_paginado)
        configurar_tabla(
            self.tabla,
            (
                INDICES_COLUMNAS["dias_desarrollo"],
                INDICES_COLUMNAS["puntaje"],
                INDICES_COLUMNAS["adjuntos"],
            ),
        )
        self.tabla.setColumnHidden(INDICES_COLUMNAS["id_actividad"], True)
        self.tabla.setColumnHidden(INDICES_COLUMNAS["descripcion"], True)
        self.tabla.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.tabla.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.tabla.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.tabla.setItemDelegateForColumn(
            INDICES_COLUMNAS["id_tipoactividad"],
            DelegadoColorActividad(self.modelo, self.tabla),
        )
        self.tabla.setItemDelegateForColumn(
            INDICES_COLUMNAS["id_inscripcion"],
            DelegadoAsignaturaActividad(self.modelo, self.tabla),
        )
        self.modelo.modelReset.connect(self._al_reiniciar_modelo)
        self._cargar_filtros()
        self._restaurar_ultima_consulta()
        self._actualizar_conteos_adjuntos()
        self._actualizar_paginacion()

    def _cargar_filtros(self):
        if self.modelo is None:
            return

        consulta_anios = QSqlQuery(db=self.modelo.database())
        if not consulta_anios.exec(
            "SELECT DISTINCT COALESCE(substr(fecha_inscripcion, 1, 4), '') AS anio "
            "FROM Inscripcion ORDER BY anio DESC"
        ):
            LOGGER.error(
                "No se pudieron cargar los años para filtrar actividades: %s",
                consulta_anios.lastError().text(),
            )
        else:
            while consulta_anios.next():
                anio = str(consulta_anios.value("anio") or "")
                self.combo_filtro_anio.addItem(
                    anio if anio else "(Sin año)",
                    userData=anio,
                )

        consulta_tipos = QSqlQuery(db=self.modelo.database())
        if not consulta_tipos.exec(
            "SELECT id_tipoactividad, nombre FROM TipoActividad ORDER BY nombre"
        ):
            LOGGER.error(
                "No se pudieron cargar los tipos para filtrar actividades: %s",
                consulta_tipos.lastError().text(),
            )
        else:
            while consulta_tipos.next():
                self.combo_filtro_tipo.addItem(
                    str(consulta_tipos.value("nombre")),
                    userData=_convertir_a_entero(
                        consulta_tipos.value("id_tipoactividad")
                    ),
                )

        consulta_asignaturas = QSqlQuery(db=self.modelo.database())
        if not consulta_asignaturas.exec(
            "SELECT id_asignatura, codigo, nombre FROM Asignatura "
            "ORDER BY codigo, nombre"
        ):
            LOGGER.error(
                "No se pudieron cargar las asignaturas para filtrar actividades: %s",
                consulta_asignaturas.lastError().text(),
            )
        else:
            while consulta_asignaturas.next():
                codigo = consulta_asignaturas.value("codigo")
                nombre = consulta_asignaturas.value("nombre")
                self.combo_filtro_asignatura.addItem(
                    f"{codigo} - {nombre}" if codigo else str(nombre),
                    userData=_convertir_a_entero(
                        consulta_asignaturas.value("id_asignatura")
                    ),
                )

        for estado in ESTADOS:
            self.combo_filtro_estado.addItem(estado, userData=estado)
        self.combo_filtro_anio.currentIndexChanged.connect(self.on_buscar)
        self.combo_filtro_asignatura.currentIndexChanged.connect(self.on_buscar)
        self.combo_filtro_tipo.currentIndexChanged.connect(self.on_buscar)
        self.combo_filtro_estado.currentIndexChanged.connect(self.on_buscar)

    def on_buscar(self, *_, guardar=True, restaurar=False):
        if self.modelo is None:
            return

        texto = self.line_buscar.text()
        condiciones = []
        patron = texto.replace("'", "''")
        if patron:
            patron = f"'%{patron}%'"
            condiciones.append(
                f"Actividad.titulo LIKE {patron} "
                f"OR Actividad.descripcion LIKE {patron} "
                "OR Actividad.id_tipoactividad IN ("
                "SELECT id_tipoactividad FROM TipoActividad "
                f"WHERE nombre LIKE {patron} OR siglas LIKE {patron}) "
                f"OR Actividad.estado LIKE {patron} "
                f"OR Actividad.fecha_inicio LIKE {patron} "
                f"OR Actividad.fecha_limite LIKE {patron} "
                f"OR Actividad.fecha_entrega LIKE {patron} "
                "OR Actividad.id_inscripcion IN ("
                "SELECT id_inscripcion FROM Inscripcion "
                f"WHERE seccion LIKE {patron} OR id_asignatura IN ("
                "SELECT id_asignatura FROM Asignatura "
                f"WHERE codigo LIKE {patron} OR nombre LIKE {patron}))"
            )

        anio = self.combo_filtro_anio.currentData()
        if anio == "":
            condiciones.append(
                "Actividad.id_inscripcion IN ("
                "SELECT id_inscripcion FROM Inscripcion "
                "WHERE fecha_inscripcion IS NULL OR fecha_inscripcion = '')"
            )
        elif anio not in ("*", None):
            anio_escapado = str(anio).replace("'", "''")
            condiciones.append(
                "Actividad.id_inscripcion IN ("
                "SELECT id_inscripcion FROM Inscripcion "
                f"WHERE substr(fecha_inscripcion, 1, 4) = '{anio_escapado}')"
            )

        asignatura_id = self.combo_filtro_asignatura.currentData()
        if asignatura_id not in ("*", None):
            condiciones.append(
                "Actividad.id_inscripcion IN ("
                "SELECT id_inscripcion FROM Inscripcion "
                "WHERE id_asignatura = "
                f"{_convertir_a_entero(asignatura_id)})"
            )

        tipo_id = self.combo_filtro_tipo.currentData()
        if tipo_id not in ("*", None):
            condiciones.append(
                f"Actividad.id_tipoactividad = {_convertir_a_entero(tipo_id)}"
            )

        estado = self.combo_filtro_estado.currentData()
        if estado not in ("*", None):
            estado_escapado = str(estado).replace("'", "''")
            condiciones.append(f"Actividad.estado = '{estado_escapado}'")

        self.modelo.setFilter(" AND ".join(f"({condicion})" for condicion in condiciones))

        if not self.modelo.select():
            LOGGER.error("Error al buscar actividades: %s", self.modelo.lastError().text())
        else:
            self._cargar_todas_las_filas()
            if not restaurar:
                self.modelo_paginado.establecer_pagina(0)
            delegado = self.tabla.itemDelegateForColumn(INDICES_COLUMNAS["id_tipoactividad"])
            if isinstance(delegado, DelegadoColorActividad):
                delegado.actualizar_colores()
            self.tabla.resizeColumnsToContents()
            self.tabla.viewport().update()
            self._actualizar_paginacion()
            if guardar:
                self._guardar_ultima_consulta()

    def _cargar_todas_las_filas(self):
        if self.modelo is None:
            return
        while self.modelo.canFetchMore():
            self.modelo.fetchMore()

    def _cantidad_paginas(self) -> int:
        if self.modelo is None:
            return 1
        return max(1, (self.modelo.rowCount() + TAMANO_PAGINA - 1) // TAMANO_PAGINA)

    def _actualizar_paginacion(self):
        paginas = self._cantidad_paginas()
        self.modelo_paginado.pagina = min(self.modelo_paginado.pagina, paginas - 1)
        self.modelo_paginado.invalidate()
        self.label_pagina.setText(
            f"Página {self.modelo_paginado.pagina + 1} de {paginas}"
        )
        self.button_pagina_anterior.setEnabled(self.modelo_paginado.pagina > 0)
        self.button_pagina_siguiente.setEnabled(
            self.modelo_paginado.pagina + 1 < paginas
        )

    def _al_reiniciar_modelo(self):
        self._cargar_todas_las_filas()
        self._actualizar_paginacion()

    def _cambiar_pagina(self, desplazamiento: int):
        pagina = self.modelo_paginado.pagina + desplazamiento
        if not 0 <= pagina < self._cantidad_paginas():
            return
        self.modelo_paginado.establecer_pagina(pagina)
        self._actualizar_paginacion()
        self._guardar_ultima_consulta()

    def _restaurar_ultima_consulta(self):
        if CONFIG_CRONO is None:
            return
        configuracion = QSettings(str(CONFIG_CRONO), QSettings.Format.IniFormat)
        self.line_buscar.blockSignals(True)
        self.line_buscar.setText(
            str(configuracion.value(f"{CLAVE_ULTIMA_CONSULTA}/texto", ""))
        )
        self.line_buscar.blockSignals(False)
        for clave, combo in (
            ("anio", self.combo_filtro_anio),
            ("asignatura", self.combo_filtro_asignatura),
            ("tipo", self.combo_filtro_tipo),
            ("estado", self.combo_filtro_estado),
        ):
            combo.blockSignals(True)
            valor = configuracion.value(f"{CLAVE_ULTIMA_CONSULTA}/{clave}", "*")
            indice = combo.findData(valor)
            if indice < 0 and clave in ("asignatura", "tipo"):
                try:
                    indice = combo.findData(_convertir_a_entero(valor))
                except (TypeError, ValueError):
                    indice = -1
            combo.setCurrentIndex(max(0, indice))
            combo.blockSignals(False)
        try:
            pagina = _convertir_a_entero(
                configuracion.value(f"{CLAVE_ULTIMA_CONSULTA}/pagina", 0)
            )
        except (TypeError, ValueError):
            pagina = 0
        self.modelo_paginado.establecer_pagina(pagina)
        self.on_buscar(guardar=False, restaurar=True)

    def _guardar_ultima_consulta(self):
        if CONFIG_CRONO is None:
            return
        configuracion = QSettings(str(CONFIG_CRONO), QSettings.Format.IniFormat)
        valores = {
            "texto": self.line_buscar.text(),
            "anio": self.combo_filtro_anio.currentData(),
            "asignatura": self.combo_filtro_asignatura.currentData(),
            "tipo": self.combo_filtro_tipo.currentData(),
            "estado": self.combo_filtro_estado.currentData(),
            "pagina": self.modelo_paginado.pagina,
        }
        for clave, valor in valores.items():
            configuracion.setValue(f"{CLAVE_ULTIMA_CONSULTA}/{clave}", valor)
        configuracion.sync()
        if configuracion.status() != QSettings.Status.NoError:
            LOGGER.error(
                "No se pudo guardar la última consulta de actividades: %s",
                configuracion.status().name,
            )

    def on_dialogo_agregar(self):
        if self.modelo is None:
            return
        self.dialog = DialogoActividad(self.modelo, self.tabla)
        self.dialog.setWindowModality(Qt.WindowModality.ApplicationModal)
        self.dialog.show()

    def on_importar_csv(self):
        if self.modelo is None:
            return

        dialogo = DialogoSeleccionInscripcion(self.modelo.database(), self)
        if not dialogo.carga_valida or dialogo.exec() != QDialog.DialogCode.Accepted:
            return

        ruta, _ = QFileDialog.getOpenFileName(
            self,
            "Importar actividades desde CSV",
            obtener_directorio_inicial(CONFIG_CRONO, CLAVE_UBICACION_IMPORTACION),
            "Archivos CSV (*.csv);;Todos los archivos (*)",
        )
        if not ruta:
            return
        guardar_ultima_ubicacion(
            CONFIG_CRONO,
            CLAVE_UBICACION_IMPORTACION,
            ruta,
        )

        try:
            actividades = _leer_actividades_csv(ruta)
        except (OSError, UnicodeError, csv.Error, ValueError) as error:
            LOGGER.error("Error al leer el archivo CSV de actividades: %s", error)
            QMessageBox.warning(self, "Error al importar", str(error))
            return

        tipos_por_clave: dict[str, set[int]] = {}
        consulta_tipos = QSqlQuery(db=self.modelo.database())
        if not consulta_tipos.exec("SELECT id_tipoactividad, nombre, siglas FROM TipoActividad"):
            error = consulta_tipos.lastError().text()
            LOGGER.error("No se pudieron cargar los tipos de actividad: %s", error)
            QMessageBox.warning(self, "Error al importar", error)
            return
        while consulta_tipos.next():
            tipo_id = _convertir_a_entero(
                consulta_tipos.value("id_tipoactividad")
            )
            for etiqueta in (consulta_tipos.value("nombre"), consulta_tipos.value("siglas")):
                clave = str(etiqueta or "").strip().casefold()
                if clave:
                    tipos_por_clave.setdefault(clave, set()).add(tipo_id)

        for actividad in actividades:
            clave = str(actividad["tipo"]).casefold()
            ids_tipo = tipos_por_clave.get(clave, set())
            if not ids_tipo:
                QMessageBox.warning(
                    self,
                    "Error al importar",
                    f"No existe el tipo de actividad «{actividad['tipo']}» "
                    f"(fila {actividad['numero_fila']}).",
                )
                return
            if len(ids_tipo) > 1:
                QMessageBox.warning(
                    self,
                    "Error al importar",
                    f"El tipo de actividad «{actividad['tipo']}» es ambiguo "
                    f"(fila {actividad['numero_fila']}).",
                )
                return
            actividad["id_tipoactividad"] = next(iter(ids_tipo))

        base_datos = self.modelo.database()
        if not base_datos.transaction():
            error = base_datos.lastError().text()
            LOGGER.error("No se pudo iniciar la importación de actividades: %s", error)
            QMessageBox.warning(self, "Error al importar", error)
            return

        consulta = QSqlQuery(db=base_datos)
        sql = (
            "INSERT INTO Actividad "
            "(id_inscripcion, id_tipoactividad, titulo, descripcion, fecha_inicio, "
            "fecha_limite, fecha_entrega, dias_desarrollo, puntaje, estado) "
            "VALUES (:id_inscripcion, :id_tipoactividad, :titulo, :descripcion, "
            ":fecha_inicio, :fecha_limite, :fecha_entrega, :dias_desarrollo, "
            ":puntaje, :estado)"
        )
        if not consulta.prepare(sql):
            base_datos.rollback()
            error = consulta.lastError().text()
            LOGGER.error("No se pudo preparar la importación de actividades: %s", error)
            QMessageBox.warning(self, "Error al importar", error)
            return

        for actividad in actividades:
            valores = {
                ":id_inscripcion": dialogo.inscripcion_id,
                ":id_tipoactividad": actividad["id_tipoactividad"],
                ":titulo": actividad["titulo"],
                ":descripcion": actividad["descripcion"],
                ":fecha_inicio": actividad["fecha_inicio"],
                ":fecha_limite": actividad["fecha_limite"],
                ":fecha_entrega": actividad["fecha_entrega"],
                ":dias_desarrollo": actividad["dias_desarrollo"],
                ":puntaje": actividad["puntaje"],
                ":estado": actividad["estado"],
            }
            for campo, valor in valores.items():
                consulta.bindValue(campo, valor)
            if not consulta.exec():
                base_datos.rollback()
                error = consulta.lastError().text()
                numero_fila = actividad["numero_fila"]
                LOGGER.error(
                    "Error al importar la fila %s del CSV de actividades: %s",
                    numero_fila,
                    error,
                )
                QMessageBox.warning(
                    self,
                    "Error al importar",
                    f"No se pudo importar la fila {numero_fila}: {error}",
                )
                return

        if not base_datos.commit():
            base_datos.rollback()
            error = base_datos.lastError().text()
            LOGGER.error("No se pudo confirmar la importación de actividades: %s", error)
            QMessageBox.warning(self, "Error al importar", error)
            return

        if not self.modelo.select():
            error = self.modelo.lastError().text()
            LOGGER.error("No se pudieron actualizar las actividades: %s", error)
            QMessageBox.warning(
                self,
                "Error",
                f"Se importaron las actividades, pero no se pudo actualizar la tabla: {error}",
            )
            return

        delegado = self.tabla.itemDelegateForColumn(INDICES_COLUMNAS["id_tipoactividad"])
        if isinstance(delegado, DelegadoColorActividad):
            delegado.actualizar_colores()
        self.tabla.resizeColumnsToContents()
        self.tabla.viewport().update()
        QMessageBox.information(
            self,
            "Importación completada",
            f"Se importaron {len(actividades)} actividades.",
        )

    def on_dialogo_editar(self):
        index = self.tabla.currentIndex()
        if not index.isValid():
            QMessageBox.information(self, "Seleccione", "Seleccione una actividad para editar")
            return
        if self.modelo is None:
            return

        fila = self.modelo_paginado.mapToSource(index).row()
        self.dialog = DialogoActividad(self.modelo, self.tabla, fila=fila)
        self.dialog.setWindowModality(Qt.WindowModality.ApplicationModal)
        self.dialog.show()

    def editar_por_id(self, id_actividad: int):
        if self.modelo is None:
            return None

        self.modelo.setFilter(f"Actividad.id_actividad = {int(id_actividad)}")
        if not self.modelo.select():
            error = self.modelo.lastError().text()
            LOGGER.error("No se pudo cargar la actividad: %s", error)
            QMessageBox.warning(self, "Error", error)
            self.on_buscar(guardar=False)
            return None
        self._cargar_todas_las_filas()
        if self.modelo.rowCount() == 0:
            self.on_buscar(guardar=False)
            QMessageBox.information(
                self,
                "Actividad no disponible",
                "La actividad ya no existe.",
            )
            return None

        self.dialog = DialogoActividad(self.modelo, self.tabla, fila=0)
        self.dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.dialog.installEventFilter(self)
        self.dialog.setWindowModality(Qt.WindowModality.ApplicationModal)
        self.dialog.show()
        return self.dialog

    def eventFilter(self, objeto, evento):
        if objeto is self.dialog and evento.type() == QEvent.Type.Close:
            objeto.removeEventFilter(self)
            self.on_buscar(guardar=False)
        return super().eventFilter(objeto, evento)

    def on_dialogo_eliminar(self):
        index = self.tabla.currentIndex()
        if not index.isValid():
            QMessageBox.information(self, "Seleccione", "Seleccione una actividad para eliminar")
            return
        if self.modelo is None:
            return

        respuesta = QMessageBox.question(
            self,
            "Eliminar actividad",
            "¿Está seguro de eliminar la actividad seleccionada?",
        )
        if respuesta != QMessageBox.StandardButton.Yes:
            return

        fila = self.modelo_paginado.mapToSource(index).row()
        if not self.modelo.removeRow(fila) or not self.modelo.submitAll():
            error = self.modelo.lastError().text()
            LOGGER.error("Error al eliminar la actividad: %s", error)
            self.modelo.revertAll()
            QMessageBox.warning(self, "Error", f"No se pudo eliminar la actividad: {error}")
            return

        if not self.modelo.select():
            LOGGER.error("Error al actualizar las actividades: %s", self.modelo.lastError().text())
        else:
            self._cargar_todas_las_filas()
            delegado = self.tabla.itemDelegateForColumn(INDICES_COLUMNAS["id_tipoactividad"])
            if isinstance(delegado, DelegadoColorActividad):
                delegado.actualizar_colores()
            self.tabla.resizeColumnsToContents()
            self.tabla.viewport().update()
            self._actualizar_paginacion()
        self.tabla.clearSelection()


class DialogoActividad(QWidget):
    def __init__(
        self,
        modelo: QSqlRelationalTableModel,
        tabla: QTableView,
        fila: int | None = None,
    ):
        super().__init__()
        self.modelo = modelo
        self.tabla = tabla
        self.fila = fila
        self.inscripcion_id: int | None = None
        self.setWindowTitle(
            "Editar actividad seleccionada" if fila is not None else "Agregar actividad"
        )

        self._crear_formulario()
        if not self._cargar_catalogos():
            self.button_aplicar.setEnabled(False)
            return
        if self.fila is not None and not self._cargar_campos():
            self.button_aplicar.setEnabled(False)

    def _crear_formulario(self):
        layout_main = QVBoxLayout()
        layout_grid = QGridLayout()
        layout_main.addLayout(layout_grid)
        layout_buttons = QHBoxLayout()
        layout_main.addLayout(layout_buttons)

        layout_grid.addWidget(QLabel("Inscripción *"), 0, 0)
        layout_inscripcion = QHBoxLayout()
        self.line_inscripcion = QLineEdit()
        self.line_inscripcion.setReadOnly(True)
        self.line_inscripcion.setPlaceholderText("Selecciona una inscripción")
        layout_inscripcion.addWidget(self.line_inscripcion)
        self.button_seleccionar_inscripcion = QPushButton("Seleccionar…")
        self.button_seleccionar_inscripcion.clicked.connect(self.on_seleccionar_inscripcion)
        layout_inscripcion.addWidget(self.button_seleccionar_inscripcion)
        layout_grid.addLayout(layout_inscripcion, 0, 1)

        layout_grid.addWidget(QLabel("Tipo *"), 1, 0)
        self.combo_tipo = QComboBox()
        layout_grid.addWidget(self.combo_tipo, 1, 1)

        layout_grid.addWidget(QLabel("Título *"), 2, 0)
        self.line_titulo = QLineEdit()
        self.line_titulo.setPlaceholderText("Título de la actividad")
        layout_grid.addWidget(self.line_titulo, 2, 1)

        layout_grid.addWidget(QLabel("Estado *"), 3, 0)
        self.combo_estado = QComboBox()
        self.combo_estado.addItems(ESTADOS)
        layout_grid.addWidget(self.combo_estado, 3, 1)

        layout_grid.addWidget(QLabel("Días de desarrollo"), 4, 0)
        self.line_dias = QLineEdit()
        self.line_dias.setReadOnly(True)
        self.line_dias.setPlaceholderText("Se calcula con las fechas de inicio y límite")
        layout_grid.addWidget(self.line_dias, 4, 1)

        layout_grid.addWidget(QLabel("Puntaje"), 5, 0)
        self.line_puntaje = QLineEdit()
        self.line_puntaje.setPlaceholderText("Opcional, mayor o igual a cero")
        layout_grid.addWidget(self.line_puntaje, 5, 1)

        layout_grid.addWidget(QLabel("Fecha de inicio"), 6, 0)
        self.check_inicio = QCheckBox("Indicar fecha")
        self.date_inicio = QDateEdit()
        self._configurar_fecha(self.date_inicio)
        self.date_inicio.setEnabled(False)
        self.check_inicio.toggled.connect(self.date_inicio.setEnabled)
        self.check_inicio.toggled.connect(self._actualizar_dias_desarrollo)
        self.date_inicio.dateChanged.connect(self._actualizar_dias_desarrollo)
        layout_fecha_inicio = QHBoxLayout()
        layout_fecha_inicio.addWidget(self.check_inicio)
        layout_fecha_inicio.addWidget(self.date_inicio)
        layout_grid.addLayout(layout_fecha_inicio, 6, 1)

        layout_grid.addWidget(QLabel("Fecha límite"), 7, 0)
        self.check_limite = QCheckBox("Indicar fecha")
        self.date_limite = QDateEdit()
        self._configurar_fecha(self.date_limite)
        self.date_limite.setEnabled(False)
        self.check_limite.toggled.connect(self.date_limite.setEnabled)
        self.check_limite.toggled.connect(self._actualizar_dias_desarrollo)
        self.date_limite.dateChanged.connect(self._actualizar_dias_desarrollo)
        layout_fecha_limite = QHBoxLayout()
        layout_fecha_limite.addWidget(self.check_limite)
        layout_fecha_limite.addWidget(self.date_limite)
        layout_grid.addLayout(layout_fecha_limite, 7, 1)

        layout_grid.addWidget(QLabel("Fecha de entrega"), 8, 0)
        self.check_entrega = QCheckBox("Indicar fecha")
        self.date_entrega = QDateEdit()
        self._configurar_fecha(self.date_entrega)
        self.date_entrega.setEnabled(False)
        self.check_entrega.toggled.connect(self.date_entrega.setEnabled)
        layout_fecha_entrega = QHBoxLayout()
        layout_fecha_entrega.addWidget(self.check_entrega)
        layout_fecha_entrega.addWidget(self.date_entrega)
        layout_grid.addLayout(layout_fecha_entrega, 8, 1)

        layout_grid.addWidget(QLabel("Descripción"), 9, 0)
        self.text_descripcion = QTextEdit()
        self.text_descripcion.setPlaceholderText("Descripción de la actividad")
        layout_grid.addWidget(self.text_descripcion, 9, 1)

        layout_buttons.addStretch()
        self.button_agregar_siguiente = QPushButton("Agregar y continuar")
        self.button_agregar_siguiente.clicked.connect(lambda: self.on_aplicar(continuar=True))
        self.button_agregar_siguiente.setVisible(self.fila is None)
        layout_buttons.addWidget(self.button_agregar_siguiente)

        self.button_aplicar = QPushButton("Aplicar")
        self.button_aplicar.clicked.connect(lambda: self.on_aplicar())
        layout_buttons.addWidget(self.button_aplicar)

        self.button_cancelar = QPushButton("Cancelar")
        self.button_cancelar.clicked.connect(self.close)
        layout_buttons.addWidget(self.button_cancelar)

        self.setLayout(layout_main)

    @staticmethod
    def _configurar_fecha(campo: QDateEdit):
        campo.setCalendarPopup(True)
        campo.setDisplayFormat("yyyy-MM-dd")
        campo.setDate(QDate.currentDate())

    def _actualizar_dias_desarrollo(self, *_):
        if not self.check_inicio.isChecked() or not self.check_limite.isChecked():
            self.line_dias.clear()
            return
        dias = self.date_inicio.date().daysTo(self.date_limite.date())
        self.line_dias.setText(str(dias))

    def _cargar_catalogos(self) -> bool:
        consulta_tipos = QSqlQuery(db=self.modelo.database())
        if not consulta_tipos.exec(
            "SELECT id_tipoactividad, nombre, siglas FROM TipoActividad ORDER BY nombre"
        ):
            self._mostrar_error(
                "No se pudieron cargar los tipos de actividad",
                consulta_tipos.lastError().text(),
            )
            return False

        while consulta_tipos.next():
            tipo_id = consulta_tipos.value("id_tipoactividad")
            nombre = consulta_tipos.value("nombre")
            siglas = consulta_tipos.value("siglas")
            texto = f"{siglas} - {nombre}" if siglas else str(nombre)
            self.combo_tipo.addItem(texto, userData=tipo_id)

        if self.combo_tipo.count() == 0:
            QMessageBox.information(
                self,
                "Datos insuficientes",
                "Debes registrar al menos un tipo de actividad antes de crear una actividad.",
            )
            return False
        return True

    def on_seleccionar_inscripcion(self):
        dialogo = DialogoSeleccionInscripcion(
            self.modelo.database(),
            self,
            inscripcion_id=self.inscripcion_id,
        )
        if not dialogo.carga_valida:
            return
        if dialogo.exec() != QDialog.DialogCode.Accepted:
            return

        self.inscripcion_id = dialogo.inscripcion_id
        self.line_inscripcion.setText(dialogo.inscripcion_texto)

    def _cargar_campos(self) -> bool:
        if self.fila is None:
            return True

        registro = self.modelo.record(self.fila)
        consulta = QSqlQuery(db=self.modelo.database())
        if not consulta.prepare(
            "SELECT i.id_inscripcion, i.periodo, i.seccion, i.estado, "
            "i.fecha_inscripcion, a.codigo, a.nombre, Actividad.id_tipoactividad "
            "FROM Actividad "
            "JOIN Inscripcion i ON i.id_inscripcion = Actividad.id_inscripcion "
            "LEFT JOIN Asignatura a ON a.id_asignatura = i.id_asignatura "
            "WHERE Actividad.id_actividad = :id_actividad"
        ):
            self._mostrar_error(
                "No se pudieron cargar las relaciones de la actividad",
                consulta.lastError().text(),
            )
            return False
        consulta.bindValue(":id_actividad", registro.value("id_actividad"))
        if not consulta.exec() or not consulta.next():
            self._mostrar_error(
                "No se pudieron cargar las relaciones de la actividad",
                consulta.lastError().text() or "La actividad ya no existe.",
            )
            return False

        self.inscripcion_id = _convertir_a_entero(
            consulta.value("id_inscripcion")
        )
        self.line_inscripcion.setText(
            _formatear_inscripcion(
                consulta.value("codigo"),
                consulta.value("nombre"),
                consulta.value("fecha_inscripcion"),
                consulta.value("periodo"),
                consulta.value("seccion"),
                consulta.value("estado"),
            )
        )
        indice = self.combo_tipo.findData(consulta.value("id_tipoactividad"))
        if indice >= 0:
            self.combo_tipo.setCurrentIndex(indice)

        self.line_titulo.setText(str(registro.value("titulo") or ""))
        self.text_descripcion.setPlainText(str(registro.value("descripcion") or ""))
        self.line_puntaje.setText(self._texto_numero(registro.value("puntaje")))

        self._cargar_fecha(self.check_inicio, self.date_inicio, registro.value("fecha_inicio"))
        self._cargar_fecha(self.check_limite, self.date_limite, registro.value("fecha_limite"))
        self._cargar_fecha(self.check_entrega, self.date_entrega, registro.value("fecha_entrega"))

        indice_estado = self.combo_estado.findText(str(registro.value("estado") or "Pendiente"))
        if indice_estado >= 0:
            self.combo_estado.setCurrentIndex(indice_estado)
        self._actualizar_dias_desarrollo()
        return True

    @staticmethod
    def _cargar_fecha(check: QCheckBox, campo: QDateEdit, valor):
        texto = str(valor or "")
        if not texto:
            return
        fecha = QDate.fromString(texto, Qt.DateFormat.ISODate)
        if fecha.isValid():
            check.setChecked(True)
            campo.setDate(fecha)

    @staticmethod
    def _texto_numero(valor) -> str:
        return "" if valor is None else str(valor)

    def on_aplicar(self, continuar: bool = False):
        titulo = self.line_titulo.text().strip()
        if not titulo:
            QMessageBox.warning(self, "Advertencia", "El título de la actividad es obligatorio.")
            return
        if self.inscripcion_id is None:
            QMessageBox.warning(self, "Advertencia", "Selecciona una inscripción.")
            return
        if self.combo_tipo.currentData() is None:
            QMessageBox.warning(self, "Advertencia", "Selecciona un tipo de actividad.")
            return

        puntaje = self._leer_numero(self.line_puntaje, "El puntaje", minimo=0)
        if puntaje is False:
            return

        fecha_inicio = self._fecha_texto(self.check_inicio, self.date_inicio)
        fecha_limite = self._fecha_texto(self.check_limite, self.date_limite)
        fecha_entrega = self._fecha_texto(self.check_entrega, self.date_entrega)
        if fecha_inicio and fecha_limite and fecha_limite < fecha_inicio:
            QMessageBox.warning(
                self,
                "Advertencia",
                "La fecha límite no puede ser anterior a la fecha de inicio.",
            )
            return
        dias = (
            self.date_inicio.date().daysTo(self.date_limite.date())
            if fecha_inicio and fecha_limite
            else None
        )
        if fecha_inicio and fecha_entrega and fecha_entrega < fecha_inicio:
            QMessageBox.warning(
                self,
                "Advertencia",
                "La fecha de entrega no puede ser anterior a la fecha de inicio.",
            )
            return

        id_actividad = (
            _convertir_a_entero(
                self.modelo.record(self.fila).value("id_actividad")
            )
            if self.fila is not None
            else None
        )
        fila_guardada = self.fila
        if fila_guardada is None:
            fila_guardada = self.modelo.rowCount()
            if not self.modelo.insertRow(fila_guardada):
                self._mostrar_error(
                    "No se pudo agregar la actividad",
                    self.modelo.lastError().text(),
                )
                return

        valores = (
            ("id_inscripcion", self.inscripcion_id),
            ("id_tipoactividad", self.combo_tipo.currentData()),
            ("titulo", titulo),
            ("descripcion", self.text_descripcion.toPlainText().strip() or None),
            ("fecha_inicio", fecha_inicio),
            ("fecha_limite", fecha_limite),
            ("fecha_entrega", fecha_entrega),
            ("dias_desarrollo", dias),
            ("puntaje", puntaje),
            ("estado", self.combo_estado.currentText()),
        )
        for campo, valor in valores:
            if not self.modelo.setData(
                self.modelo.index(fila_guardada, INDICES_COLUMNAS[campo]),
                valor,
            ):
                self.modelo.revertAll()
                self._mostrar_error(
                    f"No se pudo actualizar el campo {campo}",
                    self.modelo.lastError().text(),
                )
                return

        if not self.modelo.submitAll():
            error = self.modelo.lastError().text()
            self.modelo.revertAll()
            self._mostrar_error("No se pudo guardar la actividad", error)
            return

        if id_actividad is not None:
            repositorio = crear_repositorio_adjuntos(self.modelo.database())
            if repositorio is not None:
                try:
                    repositorio.sincronizar_ruta_actividad(id_actividad)
                except (OSError, RuntimeError, ValueError) as error:
                    LOGGER.error(
                        "Se guardó la actividad %s, pero no se pudo actualizar la ruta de sus adjuntos: %s",
                        id_actividad,
                        error,
                    )
                    QMessageBox.warning(
                        self,
                        "Actividad guardada",
                        "La actividad se guardó, pero no se pudo actualizar la ubicación "
                        f"de sus adjuntos: {error}",
                    )

        if not self.modelo.select():
            LOGGER.error(
                "Error al actualizar las actividades: %s",
                self.modelo.lastError().text(),
            )
        else:
            delegado = self.tabla.itemDelegateForColumn(INDICES_COLUMNAS["id_tipoactividad"])
            if isinstance(delegado, DelegadoColorActividad):
                delegado.actualizar_colores()
            self.tabla.resizeColumnsToContents()
            self.tabla.viewport().update()
        self.tabla.clearSelection()
        if continuar and self.fila is None:
            self._limpiar_campos_para_siguiente()
        else:
            self.close()

    def _limpiar_campos_para_siguiente(self):
        self.line_titulo.clear()
        self.text_descripcion.clear()
        self.line_puntaje.clear()
        self.combo_tipo.setCurrentIndex(0)
        self.combo_estado.setCurrentIndex(0)
        self._actualizar_dias_desarrollo()

    @staticmethod
    def _fecha_texto(check: QCheckBox, campo: QDateEdit) -> str | None:
        if not check.isChecked():
            return None
        return campo.date().toString(Qt.DateFormat.ISODate)

    def _leer_numero(
        self,
        campo: QLineEdit,
        nombre: str,
        minimo: float,
    ) -> float | None | bool:
        texto = campo.text().strip()
        if not texto:
            return None
        try:
            valor = float(texto)
        except ValueError:
            QMessageBox.warning(self, "Advertencia", f"{nombre} debe ser un número válido.")
            return False
        if not math.isfinite(valor) or valor < minimo:
            QMessageBox.warning(
                self,
                "Advertencia",
                f"{nombre} debe ser mayor o igual a {minimo:g}.",
            )
            return False
        return valor

    def _mostrar_error(self, mensaje: str, error: str):
        LOGGER.error("%s: %s", mensaje, error)
        QMessageBox.warning(self, "Error", f"{mensaje}: {error}")


class DialogoSeleccionInscripcion(QDialog):
    def __init__(self, database, parent=None, inscripcion_id: int | None = None):
        super().__init__(parent)
        self.database = database
        self.inscripcion_id: int | None = None
        self.inscripcion_texto = ""
        self.inscripciones: list[tuple[int, str, str, str, str]] = []
        self.inscripciones_por_id: dict[int, tuple[int, str, str, str, str]] = {}
        self.setWindowTitle("Seleccionar inscripción")
        self.resize(800, 450)

        self._crear()
        self.carga_valida = True
        self._cargar_inscripciones(inscripcion_id)
        self.combo_anio.currentIndexChanged.connect(self._filtrar)
        self.combo_periodo.currentIndexChanged.connect(self._filtrar)
        self.combo_estado.currentIndexChanged.connect(self._filtrar)

    def _crear(self):
        layout_main = QVBoxLayout(self)
        layout_filtros = QHBoxLayout()

        layout_filtros.addWidget(QLabel("Año"))
        self.combo_anio = QComboBox()
        self.combo_anio.addItem("Todos", userData="*")
        layout_filtros.addWidget(self.combo_anio)

        layout_filtros.addWidget(QLabel("Período"))
        self.combo_periodo = QComboBox()
        self.combo_periodo.addItem("Todos", userData="*")
        layout_filtros.addWidget(self.combo_periodo)

        layout_filtros.addWidget(QLabel("Estado"))
        self.combo_estado = QComboBox()
        self.combo_estado.addItem("Todos", userData="*")
        layout_filtros.addWidget(self.combo_estado)
        layout_filtros.addStretch()
        layout_main.addLayout(layout_filtros)

        self.tabla_inscripciones = QTableWidget(0, 5)
        self.tabla_inscripciones.setHorizontalHeaderLabels(
            ("Asignatura", "Año", "Período", "Sección", "Estado")
        )
        self.tabla_inscripciones.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.tabla_inscripciones.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.tabla_inscripciones.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows
        )
        self.tabla_inscripciones.itemSelectionChanged.connect(self._actualizar_boton)
        self.tabla_inscripciones.itemDoubleClicked.connect(self._aceptar)
        self.tabla_inscripciones.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.ResizeToContents
        )
        self.tabla_inscripciones.horizontalHeader().setStretchLastSection(True)
        configurar_menu_contextual(
            self.tabla_inscripciones,
            (("Seleccionar inscripción", self._aceptar),),
        )
        layout_main.addWidget(self.tabla_inscripciones)

        layout_botones = QHBoxLayout()
        layout_botones.addStretch()
        self.button_aceptar = QPushButton("Seleccionar")
        self.button_aceptar.setEnabled(False)
        self.button_aceptar.clicked.connect(self._aceptar)
        layout_botones.addWidget(self.button_aceptar)
        button_cancelar = QPushButton("Cancelar")
        button_cancelar.clicked.connect(self.reject)
        layout_botones.addWidget(button_cancelar)
        layout_main.addLayout(layout_botones)

    def _cargar_inscripciones(self, inscripcion_id: int | None):
        consulta = QSqlQuery(db=self.database)
        if not consulta.exec(
            "SELECT i.id_inscripcion, a.codigo, a.nombre, i.fecha_inscripcion, "
            "i.periodo, i.seccion, i.estado "
            "FROM Inscripcion i "
            "LEFT JOIN Asignatura a ON a.id_asignatura = i.id_asignatura "
            "ORDER BY i.fecha_inscripcion DESC, a.codigo, i.periodo, i.seccion"
        ):
            error = consulta.lastError().text()
            LOGGER.error("No se pudieron cargar las inscripciones: %s", error)
            QMessageBox.warning(
                self,
                "Error",
                f"No se pudieron cargar las inscripciones: {error}",
            )
            self.carga_valida = False
            return

        anios = set()
        periodos = set()
        estados = set()
        fila_seleccionada = None
        while consulta.next():
            inscripcion_id_fila = _convertir_a_entero(
                consulta.value("id_inscripcion")
            )
            fecha = consulta.value("fecha_inscripcion")
            anio = str(fecha)[:4] if fecha else ""
            periodo = str(consulta.value("periodo") or "")
            codigo = consulta.value("codigo")
            nombre = consulta.value("nombre")
            seccion = str(consulta.value("seccion") or "")
            estado = str(consulta.value("estado") or "")
            asignatura = (
                f"{codigo} - {nombre}" if codigo and nombre else str(nombre or codigo or "")
            )
            texto = _formatear_inscripcion(
                codigo,
                nombre,
                fecha,
                periodo,
                seccion,
                estado,
            )
            inscripcion = (inscripcion_id_fila, texto, anio, periodo, estado)
            self.inscripciones.append(inscripcion)
            self.inscripciones_por_id[inscripcion_id_fila] = inscripcion
            anios.add(anio)
            periodos.add(periodo)
            estados.add(estado)

            fila = self.tabla_inscripciones.rowCount()
            self.tabla_inscripciones.insertRow(fila)
            valores = (
                asignatura,
                anio or "(Sin año)",
                periodo or "(Sin período)",
                seccion,
                estado,
            )
            for columna, valor in enumerate(valores):
                celda = QTableWidgetItem(valor)
                if columna == 0:
                    celda.setData(Qt.ItemDataRole.UserRole, inscripcion_id_fila)
                elif columna == 1:
                    celda.setTextAlignment(
                        Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
                    )
                self.tabla_inscripciones.setItem(fila, columna, celda)
            if inscripcion_id_fila == inscripcion_id:
                fila_seleccionada = fila

        for anio in sorted(anios - {""}, reverse=True):
            self.combo_anio.addItem(anio, userData=anio)
        if "" in anios:
            self.combo_anio.addItem("(Sin año)", userData="")
        for periodo in sorted(periodos - {""}):
            self.combo_periodo.addItem(periodo, userData=periodo)
        if "" in periodos:
            self.combo_periodo.addItem("(Sin período)", userData="")
        for estado in sorted(estados - {""}):
            self.combo_estado.addItem(estado, userData=estado)
        if "" in estados:
            self.combo_estado.addItem("(Sin estado)", userData="")

        if not self.inscripciones:
            QMessageBox.information(
                self,
                "Datos insuficientes",
                "Debes registrar al menos una inscripción antes de crear una actividad.",
            )
            self.carga_valida = False
            return

        encabezado = self.tabla_inscripciones.horizontalHeader()
        encabezado.setSortIndicator(-1, Qt.SortOrder.AscendingOrder)
        self.tabla_inscripciones.setSortingEnabled(True)
        self._filtrar()
        if fila_seleccionada is not None:
            for fila in range(self.tabla_inscripciones.rowCount()):
                item = self.tabla_inscripciones.item(fila, 0)
                if (
                    item is not None
                    and item.data(Qt.ItemDataRole.UserRole) == inscripcion_id
                ):
                    self.tabla_inscripciones.selectRow(fila)
                    self.tabla_inscripciones.scrollToItem(item)
                    break

    def _filtrar(self, *_):
        anio_seleccionado = self.combo_anio.currentData()
        periodo_seleccionado = self.combo_periodo.currentData()
        self.tabla_inscripciones.clearSelection()
        estado_seleccionado = self.combo_estado.currentData()
        for fila in range(self.tabla_inscripciones.rowCount()):
            item = self.tabla_inscripciones.item(fila, 0)
            if item is None:
                continue
            inscripcion_id = item.data(Qt.ItemDataRole.UserRole)
            inscripcion = self.inscripciones_por_id.get(inscripcion_id)
            if inscripcion is None:
                continue
            _, _, anio, periodo, estado = inscripcion
            coincide_anio = anio_seleccionado == "*" or anio == anio_seleccionado
            coincide_periodo = periodo_seleccionado == "*" or periodo == periodo_seleccionado
            coincide_estado = estado_seleccionado == "*" or estado == estado_seleccionado
            self.tabla_inscripciones.setRowHidden(
                fila,
                not (coincide_anio and coincide_periodo and coincide_estado),
            )
        self._actualizar_boton()

    def _actualizar_boton(self):
        self.button_aceptar.setEnabled(
            bool(self.tabla_inscripciones.selectionModel().selectedRows())
        )

    def _aceptar(self, *_):
        filas = self.tabla_inscripciones.selectionModel().selectedRows()
        if not filas:
            return
        fila = filas[0].row()
        item = self.tabla_inscripciones.item(fila, 0)
        if item is None:
            return
        inscripcion_id = item.data(Qt.ItemDataRole.UserRole)
        inscripcion = self.inscripciones_por_id.get(inscripcion_id)
        if inscripcion is None:
            return
        self.inscripcion_id = inscripcion[0]
        self.inscripcion_texto = inscripcion[1]
        self.accept()
