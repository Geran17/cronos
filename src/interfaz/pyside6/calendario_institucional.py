import csv

from PySide6.QtCore import QDate, QEvent, Qt
from PySide6.QtGui import QFont
from PySide6.QtSql import QSqlQuery, QSqlRelation, QSqlRelationalTableModel
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDateEdit,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTableView,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from interfaz.pyside6.auxiliares import obtener_conexion
from interfaz.pyside6.iconos import crear_titulo_con_icono, obtener_icono
from interfaz.pyside6.tablas import (
    DelegadoFacultadSiglas,
    ModeloPaginado,
    configurar_menu_contextual,
    configurar_tabla,
)
from interfaz.pyside6.estilos import (
    ESTILO_PUSH_BUTTON_AGREGAR,
    ESTILO_PUSH_BUTTON_EDITAR,
    ESTILO_PUSH_BUTTON_ELIMINAR,
)
from interfaz.pyside6.persistencia_archivos import (
    guardar_ultima_ubicacion,
    obtener_directorio_inicial,
)
from utilidades.configuraciones import CONFIG_CRONO, LOGGER

CLAVE_UBICACION_IMPORTACION = "DialogosArchivos/CalendarioInstitucional/importacion"
INDICES_COLUMNAS = {
    "id_evento": 0,
    "id_facultad": 1,
    "fecha_inicio": 2,
    "fecha_fin": 3,
    "descripcion": 4,
    "tipo_evento": 5,
    "es_fijo": 6,
    "estado": 7,
    "observaciones": 8,
    "fecha_registro": 9,
}
VALORES_EVENTO_FIJO = {
    "1": 1,
    "true": 1,
    "sí": 1,
    "si": 1,
    "yes": 1,
    "0": 0,
    "false": 0,
    "no": 0,
}


def _convertir_a_entero(valor: object) -> int:
    if isinstance(valor, int):
        return valor
    if isinstance(valor, str):
        return int(valor)
    raise TypeError(
        f"Se esperaba un entero o texto numérico, se recibió {type(valor).__name__}."
    )


def _leer_calendario_institucional_csv(ruta: str) -> list[dict[str, object]]:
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
            raise ValueError("El CSV debe incluir encabezados.")

        encabezados = [encabezado.strip().casefold() for encabezado in lector.fieldnames]
        if len(set(encabezados)) != len(encabezados):
            raise ValueError("El CSV contiene encabezados duplicados.")
        columnas = dict(zip(encabezados, lector.fieldnames))
        requeridas = {"facultad", "fecha_inicio", "descripcion", "tipo_evento"}
        if not requeridas.issubset(columnas):
            faltantes = ", ".join(sorted(requeridas - columnas.keys()))
            raise ValueError(f"El CSV debe incluir las columnas: {faltantes}.")

        eventos = []
        for registro in lector:
            numero_fila = lector.line_num
            if None in registro:
                raise ValueError(
                    f"La fila {numero_fila} tiene más columnas de las esperadas."
                )
            if all(valor is None or not valor.strip() for valor in registro.values()):
                continue

            fila = {
                campo: (registro.get(columnas[campo]) or "").strip()
                for campo in requeridas
            }
            for campo in requeridas:
                if not fila[campo]:
                    raise ValueError(
                        f"La fila {numero_fila} debe incluir el campo {campo}."
                    )

            fecha_inicio = QDate.fromString(
                str(fila["fecha_inicio"]),
                Qt.DateFormat.ISODate,
            )
            if (
                not fecha_inicio.isValid()
                or fecha_inicio.toString(Qt.DateFormat.ISODate) != fila["fecha_inicio"]
            ):
                raise ValueError(
                    f"La fecha de inicio de la fila {numero_fila} debe usar AAAA-MM-DD."
                )

            fecha_fin_texto = (
                (registro.get(columnas["fecha_fin"]) or "").strip()
                if "fecha_fin" in columnas
                else ""
            )
            fecha_fin = None
            if fecha_fin_texto:
                fecha_fin = QDate.fromString(fecha_fin_texto, Qt.DateFormat.ISODate)
                if (
                    not fecha_fin.isValid()
                    or fecha_fin.toString(Qt.DateFormat.ISODate) != fecha_fin_texto
                ):
                    raise ValueError(
                        f"La fecha de fin de la fila {numero_fila} debe usar AAAA-MM-DD."
                    )
                if fecha_fin < fecha_inicio:
                    raise ValueError(
                        f"La fecha de fin de la fila {numero_fila} "
                        "no puede ser anterior a la fecha de inicio."
                    )

            fecha_registro_texto = (
                (registro.get(columnas["fecha_registro"]) or "").strip()
                if "fecha_registro" in columnas
                else ""
            )
            fecha_registro = None
            if fecha_registro_texto:
                fecha_registro = QDate.fromString(
                    fecha_registro_texto,
                    Qt.DateFormat.ISODate,
                )
                if (
                    not fecha_registro.isValid()
                    or fecha_registro.toString(Qt.DateFormat.ISODate)
                    != fecha_registro_texto
                ):
                    raise ValueError(
                        f"La fecha de registro de la fila {numero_fila} "
                        "debe usar AAAA-MM-DD."
                    )

            fijo_texto = (
                (registro.get(columnas["es_fijo"]) or "").strip().casefold()
                if "es_fijo" in columnas
                else ""
            )
            if fijo_texto and fijo_texto not in VALORES_EVENTO_FIJO:
                raise ValueError(
                    f"El campo es_fijo de la fila {numero_fila} "
                    "debe ser sí/no o 1/0."
                )

            evento: dict[str, object] = {
                "numero_fila": numero_fila,
                "facultad": fila["facultad"],
                "fecha_inicio": fecha_inicio.toString(Qt.DateFormat.ISODate),
                "fecha_fin": fecha_fin.toString(Qt.DateFormat.ISODate) if fecha_fin else None,
                "descripcion": fila["descripcion"],
                "tipo_evento": fila["tipo_evento"],
                "es_fijo": VALORES_EVENTO_FIJO.get(fijo_texto, 0),
                "estado": (
                    (registro.get(columnas["estado"]) or "").strip()
                    if "estado" in columnas
                    else ""
                )
                or "Activo",
                "observaciones": (
                    (registro.get(columnas["observaciones"]) or "").strip() or None
                    if "observaciones" in columnas
                    else None
                ),
                "fecha_registro": (
                    fecha_registro.toString(Qt.DateFormat.ISODate)
                    if fecha_registro
                    else None
                ),
            }
            eventos.append(evento)

        if not eventos:
            raise ValueError("El CSV no contiene eventos institucionales para importar.")
        return eventos


class CalendarioInstitucional(QWidget):
    def __init__(self):
        super().__init__()

        conexion = obtener_conexion()
        self.modelo: QSqlRelationalTableModel | None = None
        self.modelo_paginado = ModeloPaginado(self)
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
        layout_tabla = QVBoxLayout()
        layout_main.addLayout(layout_tabla)

        label_titulo = crear_titulo_con_icono(
            "Calendario Institucional",
            "building",
        )
        layout_titulo.addWidget(label_titulo)
        font = QFont()
        font.setPointSize(14)
        label_titulo.setFont(font)
        frame_linea = QFrame()
        frame_linea.setFrameShape(QFrame.Shape.HLine)
        layout_titulo.addWidget(frame_linea)

        self.line_buscar = QLineEdit()
        self.line_buscar.setPlaceholderText(
            "Busca por facultad, descripción, tipo, estado o fecha"
        )
        self.line_buscar.textChanged.connect(self.on_buscar)
        layout_operaciones.addWidget(self.line_buscar)

        self.push_importar = QPushButton("Importar CSV")
        self.push_importar.setIcon(obtener_icono("file-up"))
        self.push_importar.clicked.connect(self.on_importar_csv)
        self.push_importar.setToolTip(
            "Importa eventos institucionales desde un archivo CSV"
        )
        layout_operaciones.addWidget(self.push_importar)

        self.push_agregar = QPushButton("Agregar")
        self.push_agregar.setIcon(obtener_icono("plus"))
        self.push_agregar.clicked.connect(self.on_dialogo_agregar)
        self.push_agregar.setToolTip("Agrega un evento al calendario institucional")
        self.push_agregar.setStyleSheet(ESTILO_PUSH_BUTTON_AGREGAR)
        layout_operaciones.addWidget(self.push_agregar)

        self.push_editar = QPushButton("Editar")
        self.push_editar.setIcon(obtener_icono("pencil"))
        self.push_editar.clicked.connect(self.on_dialogo_editar)
        self.push_editar.setToolTip("Edita el evento seleccionado")
        self.push_editar.setStyleSheet(ESTILO_PUSH_BUTTON_EDITAR)
        layout_operaciones.addWidget(self.push_editar)

        self.push_eliminar = QPushButton("Eliminar")
        self.push_eliminar.setIcon(obtener_icono("trash"))
        self.push_eliminar.clicked.connect(self.on_dialogo_eliminar)
        self.push_eliminar.setToolTip("Elimina el evento seleccionado")
        self.push_eliminar.setStyleSheet(ESTILO_PUSH_BUTTON_ELIMINAR)
        layout_operaciones.addWidget(self.push_eliminar)

        layout_filtros = QHBoxLayout()
        layout_main.addLayout(layout_filtros)
        layout_filtros.addWidget(QLabel("Año"))
        self.combo_filtro_anio = QComboBox()
        self.combo_filtro_anio.addItem("Todos", userData="*")
        self.combo_filtro_anio.currentIndexChanged.connect(
            lambda _indice: self._aplicar_filtros()
        )
        layout_filtros.addWidget(self.combo_filtro_anio)
        layout_filtros.addStretch()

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

    def configurar_tabla(self):
        if self.modelo is None:
            LOGGER.warning("El modelo del calendario institucional no se pudo cargar")
            return

        self.modelo.setTable("Calendario_Institucional")
        self.modelo.setRelation(
            INDICES_COLUMNAS["id_facultad"],
            QSqlRelation("Facultad", "id_facultad", "nombre"),
        )
        self.modelo.setJoinMode(QSqlRelationalTableModel.JoinMode.LeftJoin)
        self.modelo.setEditStrategy(QSqlRelationalTableModel.EditStrategy.OnManualSubmit)
        if not self.modelo.select():
            LOGGER.error(
                "Error al cargar el calendario institucional: %s",
                self.modelo.lastError().text(),
            )

        encabezados = (
            "Id",
            "Facultad",
            "Fecha inicio",
            "Fecha fin",
            "Descripción",
            "Tipo de evento",
            "Fijo",
            "Estado",
            "Observaciones",
            "Fecha de registro",
        )
        for columna, encabezado in enumerate(encabezados):
            self.modelo.setHeaderData(columna, Qt.Orientation.Horizontal, encabezado)

        self.modelo_paginado.setSourceModel(self.modelo)
        self.tabla.setModel(self.modelo_paginado)
        configurar_tabla(self.tabla, (INDICES_COLUMNAS["es_fijo"],))
        self.tabla.setItemDelegateForColumn(
            INDICES_COLUMNAS["id_facultad"],
            DelegadoFacultadSiglas(
                self.modelo,
                "Calendario_Institucional",
                "id_evento",
                self.tabla,
            ),
        )
        self.tabla.setColumnHidden(INDICES_COLUMNAS["id_evento"], True)
        self.tabla.setColumnHidden(INDICES_COLUMNAS["observaciones"], True)
        self.tabla.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.tabla.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.tabla.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.modelo.modelReset.connect(self._actualizar_paginacion)
        self.modelo.modelReset.connect(self._cargar_anios)
        self._cargar_anios()
        self._actualizar_paginacion()
        configurar_menu_contextual(
            self.tabla,
            (
                ("Importar CSV", self.on_importar_csv),
                ("Agregar", self.on_dialogo_agregar),
                ("Editar", self.on_dialogo_editar),
                ("Eliminar", self.on_dialogo_eliminar),
            ),
        )

    def on_buscar(self, texto: str):
        if self.line_buscar.text() != texto:
            self.line_buscar.blockSignals(True)
            self.line_buscar.setText(texto)
            self.line_buscar.blockSignals(False)
        self._aplicar_filtros(texto)

    def _cargar_anios(self):
        if self.modelo is None:
            return
        anio_actual = self.combo_filtro_anio.currentData()
        self.combo_filtro_anio.blockSignals(True)
        self.combo_filtro_anio.clear()
        self.combo_filtro_anio.addItem("Todos", userData="*")
        consulta = QSqlQuery(db=self.modelo.database())
        if not consulta.exec(
            "SELECT DISTINCT substr(fecha_inicio, 1, 4) AS anio "
            "FROM Calendario_Institucional ORDER BY anio DESC"
        ):
            LOGGER.error(
                "No se pudieron cargar los años del calendario institucional: %s",
                consulta.lastError().text(),
            )
        else:
            while consulta.next():
                anio = str(consulta.value("anio") or "")
                if anio:
                    self.combo_filtro_anio.addItem(anio, userData=anio)
        indice = self.combo_filtro_anio.findData(anio_actual)
        self.combo_filtro_anio.setCurrentIndex(indice if indice >= 0 else 0)
        self.combo_filtro_anio.blockSignals(False)

    def _aplicar_filtros(self, texto: str | None = None):
        if self.modelo is None:
            return

        patron = (texto if texto is not None else self.line_buscar.text()).replace(
            "'",
            "''",
        )
        condiciones = []
        if patron:
            patron = f"'%{patron}%'"
            condiciones.append(
                "Calendario_Institucional.id_facultad IN ("
                "SELECT id_facultad FROM Facultad "
                f"WHERE nombre LIKE {patron} OR siglas LIKE {patron}) "
                f"OR Calendario_Institucional.fecha_inicio LIKE {patron} "
                f"OR Calendario_Institucional.fecha_fin LIKE {patron} "
                f"OR Calendario_Institucional.descripcion LIKE {patron} "
                f"OR Calendario_Institucional.tipo_evento LIKE {patron} "
                f"OR Calendario_Institucional.estado LIKE {patron} "
                f"OR Calendario_Institucional.observaciones LIKE {patron} "
                f"OR Calendario_Institucional.fecha_registro LIKE {patron}"
            )
        anio = self.combo_filtro_anio.currentData()
        if anio not in (None, "*"):
            anio_sql = str(anio).replace("'", "''")
            condiciones.append(
                "substr(Calendario_Institucional.fecha_inicio, 1, 4) = "
                f"'{anio_sql}'"
            )
        self.modelo.setFilter(" AND ".join(f"({condicion})" for condicion in condiciones))

        if not self.modelo.select():
            LOGGER.error(
                "Error al buscar en el calendario institucional: %s",
                self.modelo.lastError().text(),
            )
        else:
            self.modelo_paginado.establecer_pagina(0)
            self._actualizar_paginacion()

    def _cantidad_paginas(self) -> int:
        if self.modelo is None:
            return 1
        return max(
            1,
            (
                self.modelo.rowCount() + self.modelo_paginado.tamano_pagina - 1
            )
            // self.modelo_paginado.tamano_pagina,
        )

    def _actualizar_paginacion(self, *_):
        paginas = self._cantidad_paginas()
        self.modelo_paginado.establecer_pagina(
            min(self.modelo_paginado.pagina, paginas - 1)
        )
        cantidad = self.modelo.rowCount() if self.modelo is not None else 0
        self.label_pagina.setText(
            f"Página {self.modelo_paginado.pagina + 1} de {paginas} "
            f"({cantidad} registros)"
        )
        self.button_pagina_anterior.setEnabled(self.modelo_paginado.pagina > 0)
        self.button_pagina_siguiente.setEnabled(
            self.modelo_paginado.pagina + 1 < paginas
        )

    def _cambiar_pagina(self, desplazamiento: int):
        pagina = self.modelo_paginado.pagina + desplazamiento
        if not 0 <= pagina < self._cantidad_paginas():
            return
        self.modelo_paginado.establecer_pagina(pagina)
        self.tabla.clearSelection()
        self._actualizar_paginacion()

    def on_dialogo_agregar(self):
        if self.modelo is None:
            return
        self.dialog = DialogoCalendarioInstitucional(self.modelo, self.tabla)
        self.dialog.setWindowModality(Qt.WindowModality.ApplicationModal)
        self.dialog.show()

    def on_importar_csv(self):
        if self.modelo is None:
            return

        ruta, _ = QFileDialog.getOpenFileName(
            self,
            "Importar calendario institucional desde CSV",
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
            eventos = _leer_calendario_institucional_csv(ruta)
        except (OSError, UnicodeError, csv.Error, ValueError) as error:
            LOGGER.error("Error al leer el CSV del calendario institucional: %s", error)
            QMessageBox.warning(self, "Error al importar", str(error))
            return

        facultades_por_clave: dict[str, set[int]] = {}
        consulta_facultades = QSqlQuery(db=self.modelo.database())
        if not consulta_facultades.exec(
            "SELECT id_facultad, nombre, siglas FROM Facultad"
        ):
            error = consulta_facultades.lastError().text()
            LOGGER.error("No se pudieron cargar las facultades: %s", error)
            QMessageBox.warning(self, "Error al importar", error)
            return
        while consulta_facultades.next():
            facultad_id = _convertir_a_entero(
                consulta_facultades.value("id_facultad")
            )
            for etiqueta in (
                consulta_facultades.value("nombre"),
                consulta_facultades.value("siglas"),
            ):
                clave = str(etiqueta or "").strip().casefold()
                if clave:
                    facultades_por_clave.setdefault(clave, set()).add(facultad_id)

        for evento in eventos:
            nombre_facultad = str(evento["facultad"])
            ids_facultad = facultades_por_clave.get(
                nombre_facultad.casefold(),
                set(),
            )
            numero_fila = evento["numero_fila"]
            if not ids_facultad:
                QMessageBox.warning(
                    self,
                    "Error al importar",
                    f"No existe la facultad «{nombre_facultad}» (fila {numero_fila}).",
                )
                return
            if len(ids_facultad) > 1:
                QMessageBox.warning(
                    self,
                    "Error al importar",
                    f"La facultad «{nombre_facultad}» es ambigua (fila {numero_fila}).",
                )
                return
            evento["id_facultad"] = next(iter(ids_facultad))

        base_datos = self.modelo.database()
        if not base_datos.transaction():
            error = base_datos.lastError().text()
            LOGGER.error(
                "No se pudo iniciar la importación del calendario institucional: %s",
                error,
            )
            QMessageBox.warning(self, "Error al importar", error)
            return

        consulta = QSqlQuery(db=base_datos)
        if not consulta.prepare(
            "INSERT INTO Calendario_Institucional "
            "(id_facultad, fecha_inicio, fecha_fin, descripcion, tipo_evento, "
            "es_fijo, estado, observaciones, fecha_registro) "
            "VALUES (:id_facultad, :fecha_inicio, :fecha_fin, :descripcion, "
            ":tipo_evento, :es_fijo, :estado, :observaciones, :fecha_registro)"
        ):
            base_datos.rollback()
            error = consulta.lastError().text()
            LOGGER.error(
                "No se pudo preparar la importación del calendario institucional: %s",
                error,
            )
            QMessageBox.warning(self, "Error al importar", error)
            return

        for evento in eventos:
            valores = {
                ":id_facultad": evento["id_facultad"],
                ":fecha_inicio": evento["fecha_inicio"],
                ":fecha_fin": evento["fecha_fin"],
                ":descripcion": evento["descripcion"],
                ":tipo_evento": evento["tipo_evento"],
                ":es_fijo": evento["es_fijo"],
                ":estado": evento["estado"],
                ":observaciones": evento["observaciones"],
                ":fecha_registro": evento["fecha_registro"],
            }
            for campo, valor in valores.items():
                consulta.bindValue(campo, valor)
            if not consulta.exec():
                base_datos.rollback()
                error = consulta.lastError().text()
                numero_fila = evento["numero_fila"]
                LOGGER.error(
                    "Error al importar la fila %s del calendario institucional: %s",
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
            LOGGER.error(
                "No se pudo confirmar la importación del calendario institucional: %s",
                error,
            )
            QMessageBox.warning(self, "Error al importar", error)
            return

        self.combo_filtro_anio.setCurrentIndex(0)
        self.line_buscar.clear()
        if not self.modelo.select():
            error = self.modelo.lastError().text()
            LOGGER.error(
                "No se pudo actualizar el calendario institucional: %s",
                error,
            )
            QMessageBox.warning(
                self,
                "Error",
                "Se importaron los eventos, pero no se pudo actualizar la tabla: "
                f"{error}",
            )
            return

        self.tabla.resizeColumnsToContents()
        QMessageBox.information(
            self,
            "Importación completada",
            f"Se importaron {len(eventos)} eventos institucionales.",
        )

    def on_dialogo_editar(self):
        index = self.tabla.currentIndex()
        if not index.isValid():
            QMessageBox.information(
                self,
                "Seleccione",
                "Seleccione un evento para editar",
            )
            return
        if self.modelo is None:
            return

        fila = self.modelo_paginado.mapToSource(index).row()
        self.dialog = DialogoCalendarioInstitucional(
            self.modelo,
            self.tabla,
            fila=fila,
        )
        self.dialog.setWindowModality(Qt.WindowModality.ApplicationModal)
        self.dialog.show()

    def editar_por_id(self, id_evento: int):
        if self.modelo is None:
            return None

        self.modelo.setFilter(
            f"Calendario_Institucional.id_evento = {int(id_evento)}"
        )
        if not self.modelo.select():
            error = self.modelo.lastError().text()
            LOGGER.error("No se pudo cargar el evento institucional: %s", error)
            QMessageBox.warning(self, "Error", error)
            self._aplicar_filtros()
            return None
        if self.modelo.rowCount() == 0:
            self._aplicar_filtros()
            QMessageBox.information(
                self,
                "Evento no disponible",
                "El evento institucional ya no existe.",
            )
            return None

        self.dialog = DialogoCalendarioInstitucional(
            self.modelo,
            self.tabla,
            fila=0,
        )
        self.dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.dialog.installEventFilter(self)
        self.dialog.setWindowModality(Qt.WindowModality.ApplicationModal)
        self.dialog.show()
        return self.dialog

    def eventFilter(self, objeto, evento):
        if (
            objeto is self.dialog
            and evento.type() == QEvent.Type.Close
        ):
            objeto.removeEventFilter(self)
            self._aplicar_filtros(self.line_buscar.text())
        return super().eventFilter(objeto, evento)

    def on_dialogo_eliminar(self):
        index = self.tabla.currentIndex()
        if not index.isValid():
            QMessageBox.information(
                self,
                "Seleccione",
                "Seleccione un evento para eliminar",
            )
            return
        if self.modelo is None:
            return

        respuesta = QMessageBox.question(
            self,
            "Eliminar evento institucional",
            "¿Está seguro de eliminar el evento seleccionado?",
        )
        if respuesta != QMessageBox.StandardButton.Yes:
            return

        fila = self.modelo_paginado.mapToSource(index).row()
        if not self.modelo.removeRow(fila) or not self.modelo.submitAll():
            error = self.modelo.lastError().text()
            LOGGER.error("Error al eliminar evento institucional: %s", error)
            self.modelo.revertAll()
            QMessageBox.warning(
                self,
                "Error",
                f"No se pudo eliminar el evento institucional: {error}",
            )
            return

        if not self.modelo.select():
            LOGGER.error(
                "Error al actualizar el calendario institucional: %s",
                self.modelo.lastError().text(),
            )
        else:
            self.tabla.resizeColumnsToContents()
        self.tabla.clearSelection()


class DialogoCalendarioInstitucional(QWidget):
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
        self.setWindowTitle(
            "Editar evento institucional" if fila is not None else "Agregar evento institucional"
        )

        self._crear_formulario()
        if not self._cargar_facultades():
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

        layout_grid.addWidget(QLabel("Facultad *"), 0, 0)
        self.combo_facultad = QComboBox()
        layout_grid.addWidget(self.combo_facultad, 0, 1)

        layout_grid.addWidget(QLabel("Descripción *"), 1, 0)
        self.text_descripcion = QTextEdit()
        self.text_descripcion.setPlaceholderText("Descripción del evento institucional")
        layout_grid.addWidget(self.text_descripcion, 1, 1)

        layout_grid.addWidget(QLabel("Tipo de evento *"), 2, 0)
        self.line_tipo_evento = QLineEdit()
        self.line_tipo_evento.setPlaceholderText("Ej. Feriado, ceremonia, cierre")
        layout_grid.addWidget(self.line_tipo_evento, 2, 1)

        layout_grid.addWidget(QLabel("Fecha de inicio *"), 3, 0)
        self.date_inicio = QDateEdit()
        self._configurar_fecha(self.date_inicio)
        layout_grid.addWidget(self.date_inicio, 3, 1)

        layout_grid.addWidget(QLabel("Fecha de fin"), 4, 0)
        self.check_fecha_fin = QCheckBox("Indicar fecha")
        self.date_fin = QDateEdit()
        self._configurar_fecha(self.date_fin)
        self.date_fin.setEnabled(False)
        self.check_fecha_fin.toggled.connect(self.date_fin.setEnabled)
        layout_fecha_fin = QHBoxLayout()
        layout_fecha_fin.addWidget(self.check_fecha_fin)
        layout_fecha_fin.addWidget(self.date_fin)
        layout_grid.addLayout(layout_fecha_fin, 4, 1)

        layout_grid.addWidget(QLabel("Estado *"), 5, 0)
        self.line_estado = QLineEdit("Activo")
        self.line_estado.setPlaceholderText("Estado del evento")
        layout_grid.addWidget(self.line_estado, 5, 1)

        layout_grid.addWidget(QLabel("Fecha de registro"), 6, 0)
        self.check_fecha_registro = QCheckBox("Indicar fecha")
        self.date_registro = QDateEdit()
        self._configurar_fecha(self.date_registro)
        self.date_registro.setEnabled(False)
        self.check_fecha_registro.toggled.connect(self.date_registro.setEnabled)
        layout_fecha_registro = QHBoxLayout()
        layout_fecha_registro.addWidget(self.check_fecha_registro)
        layout_fecha_registro.addWidget(self.date_registro)
        layout_grid.addLayout(layout_fecha_registro, 6, 1)

        layout_grid.addWidget(QLabel("Evento fijo"), 7, 0)
        self.check_es_fijo = QCheckBox("Se repite cada año")
        layout_grid.addWidget(self.check_es_fijo, 7, 1)

        layout_grid.addWidget(QLabel("Observaciones"), 8, 0)
        self.text_observaciones = QTextEdit()
        self.text_observaciones.setPlaceholderText("Notas adicionales")
        layout_grid.addWidget(self.text_observaciones, 8, 1)

        layout_buttons.addStretch()
        self.button_aplicar = QPushButton("Aplicar")
        self.button_aplicar.clicked.connect(self.on_aplicar)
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

    def _cargar_facultades(self) -> bool:
        consulta = QSqlQuery(db=self.modelo.database())
        if not consulta.exec(
            "SELECT id_facultad, siglas, nombre FROM Facultad ORDER BY siglas"
        ):
            self._mostrar_error(
                "No se pudieron cargar las facultades",
                consulta.lastError().text(),
            )
            return False

        while consulta.next():
            facultad_id = consulta.value("id_facultad")
            siglas = consulta.value("siglas")
            nombre = consulta.value("nombre")
            self.combo_facultad.addItem(
                f"{siglas} - {nombre}",
                userData=facultad_id,
            )

        if not self.combo_facultad.count():
            QMessageBox.information(
                self,
                "Datos insuficientes",
                "Debes registrar una facultad antes de agregar eventos institucionales.",
            )
            return False
        return True

    def _cargar_campos(self) -> bool:
        if self.fila is None:
            return True

        registro = self.modelo.record(self.fila)
        consulta = QSqlQuery(db=self.modelo.database())
        if not consulta.prepare(
            "SELECT id_facultad FROM Calendario_Institucional "
            "WHERE id_evento = :id_evento"
        ):
            self._mostrar_error(
                "No se pudo cargar la facultad del evento",
                consulta.lastError().text(),
            )
            return False
        consulta.bindValue(":id_evento", registro.value("id_evento"))
        if not consulta.exec() or not consulta.next():
            self._mostrar_error(
                "No se pudo cargar el evento seleccionado",
                consulta.lastError().text() or "El evento ya no existe.",
            )
            return False

        indice_facultad = self.combo_facultad.findData(consulta.value("id_facultad"))
        if indice_facultad >= 0:
            self.combo_facultad.setCurrentIndex(indice_facultad)

        self.text_descripcion.setPlainText(str(registro.value("descripcion") or ""))
        self.line_tipo_evento.setText(str(registro.value("tipo_evento") or ""))
        self.line_estado.setText(str(registro.value("estado") or ""))
        self.check_es_fijo.setChecked(bool(registro.value("es_fijo")))
        self.text_observaciones.setPlainText(
            str(registro.value("observaciones") or "")
        )
        self._cargar_fecha(self.date_inicio, registro.value("fecha_inicio"))
        self._cargar_fecha_opcional(
            self.check_fecha_fin,
            self.date_fin,
            registro.value("fecha_fin"),
        )
        self._cargar_fecha_opcional(
            self.check_fecha_registro,
            self.date_registro,
            registro.value("fecha_registro"),
        )
        return True

    @staticmethod
    def _cargar_fecha(campo: QDateEdit, valor):
        texto = str(valor or "")
        fecha = QDate.fromString(texto, Qt.DateFormat.ISODate)
        if fecha.isValid():
            campo.setDate(fecha)
        else:
            LOGGER.warning("Fecha de inicio institucional no válida: %s", texto)

    @staticmethod
    def _cargar_fecha_opcional(check: QCheckBox, campo: QDateEdit, valor):
        texto = str(valor or "")
        if not texto:
            return
        fecha = QDate.fromString(texto, Qt.DateFormat.ISODate)
        if fecha.isValid():
            check.setChecked(True)
            campo.setDate(fecha)
        else:
            LOGGER.warning("Fecha institucional no válida: %s", texto)

    def on_aplicar(self):
        descripcion = self.text_descripcion.toPlainText().strip()
        tipo_evento = self.line_tipo_evento.text().strip()
        estado = self.line_estado.text().strip()
        if not descripcion or not tipo_evento or not estado:
            QMessageBox.warning(
                self,
                "Advertencia",
                "La descripción, el tipo de evento y el estado son obligatorios.",
            )
            return
        if self.combo_facultad.currentData() is None:
            QMessageBox.warning(self, "Advertencia", "Selecciona una facultad.")
            return

        fecha_inicio = self.date_inicio.date()
        fecha_fin = self.date_fin.date() if self.check_fecha_fin.isChecked() else None
        if fecha_fin is not None and fecha_fin < fecha_inicio:
            QMessageBox.warning(
                self,
                "Advertencia",
                "La fecha de fin no puede ser anterior a la fecha de inicio.",
            )
            return

        fecha_registro = (
            self.date_registro.date()
            if self.check_fecha_registro.isChecked()
            else None
        )
        if self.fila is None:
            self.fila = self.modelo.rowCount()
            if not self.modelo.insertRow(self.fila):
                self._mostrar_error(
                    "No se pudo agregar el evento institucional",
                    self.modelo.lastError().text(),
                )
                return

        valores = (
            ("id_facultad", self.combo_facultad.currentData()),
            ("fecha_inicio", fecha_inicio.toString(Qt.DateFormat.ISODate)),
            (
                "fecha_fin",
                fecha_fin.toString(Qt.DateFormat.ISODate) if fecha_fin else None,
            ),
            ("descripcion", descripcion),
            ("tipo_evento", tipo_evento),
            ("es_fijo", int(self.check_es_fijo.isChecked())),
            ("estado", estado),
            ("observaciones", self.text_observaciones.toPlainText().strip() or None),
            (
                "fecha_registro",
                fecha_registro.toString(Qt.DateFormat.ISODate) if fecha_registro else None,
            ),
        )
        for campo, valor in valores:
            if not self.modelo.setData(
                self.modelo.index(self.fila, INDICES_COLUMNAS[campo]),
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
            self._mostrar_error("No se pudo guardar el evento institucional", error)
            return

        if not self.modelo.select():
            LOGGER.error(
                "Error al actualizar el calendario institucional: %s",
                self.modelo.lastError().text(),
            )
        else:
            self.tabla.resizeColumnsToContents()
        self.tabla.clearSelection()
        self.close()

    def _mostrar_error(self, mensaje: str, error: str):
        LOGGER.error("%s: %s", mensaje, error)
        QMessageBox.warning(self, "Error", f"{mensaje}: {error}")
