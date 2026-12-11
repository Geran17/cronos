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

CLAVE_UBICACION_IMPORTACION = "DialogosArchivos/CalendarioAcademico/importacion"
INDICES_COLUMNAS = {
    "id_calendario": 0,
    "id_facultad": 1,
    "periodo_academico": 2,
    "actividad": 3,
    "detalle": 4,
    "fecha_inicio": 5,
    "fecha_fin": 6,
    "hora": 7,
    "texto_original": 8,
}


def _convertir_a_entero(valor: object) -> int:
    if isinstance(valor, int):
        return valor
    if isinstance(valor, str):
        return int(valor)
    raise TypeError(
        f"Se esperaba un entero o texto numérico, se recibió {type(valor).__name__}."
    )


def _leer_calendario_academico_csv(ruta: str) -> list[dict[str, object]]:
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
        requeridas = {"facultad", "periodo_academico", "actividad", "fecha_inicio"}
        if not requeridas.issubset(columnas):
            faltantes = ", ".join(sorted(requeridas - columnas.keys()))
            raise ValueError(f"El CSV debe incluir las columnas: {faltantes}.")

        actividades = []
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

            actividad: dict[str, object] = {
                "numero_fila": numero_fila,
                "facultad": fila["facultad"],
                "periodo_academico": fila["periodo_academico"],
                "actividad": fila["actividad"],
                "fecha_inicio": fecha_inicio.toString(Qt.DateFormat.ISODate),
                "fecha_fin": fecha_fin.toString(Qt.DateFormat.ISODate) if fecha_fin else None,
            }
            for campo in ("hora", "detalle", "texto_original"):
                valor = (
                    (registro.get(columnas[campo]) or "").strip()
                    if campo in columnas
                    else ""
                )
                actividad[campo] = valor or None
            actividades.append(actividad)

        if not actividades:
            raise ValueError("El CSV no contiene actividades académicas para importar.")
        return actividades


class CalendarioAcademico(QWidget):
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
            "Calendario Académico",
            "calendar-days",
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
            "Busca por facultad, período, actividad, fecha u hora"
        )
        self.line_buscar.textChanged.connect(self.on_buscar)
        layout_operaciones.addWidget(self.line_buscar)

        self.push_importar = QPushButton("Importar CSV")
        self.push_importar.setIcon(obtener_icono("file-up"))
        self.push_importar.clicked.connect(self.on_importar_csv)
        self.push_importar.setToolTip(
            "Importa actividades académicas desde un archivo CSV"
        )
        layout_operaciones.addWidget(self.push_importar)

        self.push_agregar = QPushButton("Agregar")
        self.push_agregar.setIcon(obtener_icono("plus"))
        self.push_agregar.clicked.connect(self.on_dialogo_agregar)
        self.push_agregar.setToolTip("Agrega una actividad al calendario académico")
        self.push_agregar.setStyleSheet(ESTILO_PUSH_BUTTON_AGREGAR)
        layout_operaciones.addWidget(self.push_agregar)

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
        layout_filtros.addWidget(QLabel("Período"))
        self.combo_periodo = QComboBox()
        self.combo_periodo.addItem("Todos", userData="*")
        self.combo_periodo.currentIndexChanged.connect(
            lambda _indice: self._aplicar_filtros()
        )
        layout_filtros.addWidget(self.combo_periodo)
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
            LOGGER.warning("El modelo del calendario académico no se pudo cargar")
            return

        self.modelo.setTable("Calendario_Academico")
        self.modelo.setRelation(
            INDICES_COLUMNAS["id_facultad"],
            QSqlRelation("Facultad", "id_facultad", "nombre"),
        )
        self.modelo.setJoinMode(QSqlRelationalTableModel.JoinMode.LeftJoin)
        self.modelo.setEditStrategy(QSqlRelationalTableModel.EditStrategy.OnManualSubmit)
        if not self.modelo.select():
            LOGGER.error(
                "Error al cargar el calendario académico: %s",
                self.modelo.lastError().text(),
            )

        encabezados = (
            "Id",
            "Facultad",
            "Período académico",
            "Actividad",
            "Detalle",
            "Fecha inicio",
            "Fecha fin",
            "Hora",
            "Texto original",
        )
        for columna, encabezado in enumerate(encabezados):
            self.modelo.setHeaderData(columna, Qt.Orientation.Horizontal, encabezado)

        self.modelo_paginado.setSourceModel(self.modelo)
        self.tabla.setModel(self.modelo_paginado)
        configurar_tabla(self.tabla)
        self.tabla.setItemDelegateForColumn(
            INDICES_COLUMNAS["id_facultad"],
            DelegadoFacultadSiglas(
                self.modelo,
                "Calendario_Academico",
                "id_calendario",
                self.tabla,
            ),
        )
        self.tabla.setColumnHidden(INDICES_COLUMNAS["id_calendario"], True)
        self.tabla.setColumnHidden(INDICES_COLUMNAS["texto_original"], True)
        self.tabla.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.tabla.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.tabla.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.modelo.modelReset.connect(self._actualizar_paginacion)
        self.modelo.modelReset.connect(self._cargar_periodos)
        self._cargar_periodos()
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

    def _cargar_periodos(self):
        if self.modelo is None:
            return
        periodo_actual = self.combo_periodo.currentData()
        self.combo_periodo.blockSignals(True)
        self.combo_periodo.clear()
        self.combo_periodo.addItem("Todos", userData="*")
        consulta = QSqlQuery(db=self.modelo.database())
        if not consulta.exec(
            "SELECT DISTINCT periodo_academico FROM Calendario_Academico "
            "ORDER BY periodo_academico"
        ):
            LOGGER.error(
                "No se pudieron cargar los períodos académicos: %s",
                consulta.lastError().text(),
            )
        else:
            while consulta.next():
                periodo = str(consulta.value("periodo_academico") or "")
                self.combo_periodo.addItem(periodo, userData=periodo)
        indice = self.combo_periodo.findData(periodo_actual)
        self.combo_periodo.setCurrentIndex(indice if indice >= 0 else 0)
        self.combo_periodo.blockSignals(False)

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
                "Calendario_Academico.id_facultad IN ("
                "SELECT id_facultad FROM Facultad "
                f"WHERE nombre LIKE {patron} OR siglas LIKE {patron}) "
                f"OR Calendario_Academico.periodo_academico LIKE {patron} "
                f"OR Calendario_Academico.actividad LIKE {patron} "
                f"OR Calendario_Academico.detalle LIKE {patron} "
                f"OR Calendario_Academico.fecha_inicio LIKE {patron} "
                f"OR Calendario_Academico.fecha_fin LIKE {patron} "
                f"OR Calendario_Academico.hora LIKE {patron} "
                f"OR Calendario_Academico.texto_original LIKE {patron}"
            )
        periodo = self.combo_periodo.currentData()
        if periodo not in (None, "*"):
            periodo_sql = str(periodo).replace("'", "''")
            condiciones.append(
                f"Calendario_Academico.periodo_academico = '{periodo_sql}'"
            )
        self.modelo.setFilter(" AND ".join(f"({condicion})" for condicion in condiciones))

        if not self.modelo.select():
            LOGGER.error(
                "Error al buscar en el calendario académico: %s",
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
        self.dialog = DialogoCalendarioAcademico(self.modelo, self.tabla)
        self.dialog.setWindowModality(Qt.WindowModality.ApplicationModal)
        self.dialog.show()

    def on_importar_csv(self):
        if self.modelo is None:
            return

        ruta, _ = QFileDialog.getOpenFileName(
            self,
            "Importar calendario académico desde CSV",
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
            actividades = _leer_calendario_academico_csv(ruta)
        except (OSError, UnicodeError, csv.Error, ValueError) as error:
            LOGGER.error("Error al leer el CSV del calendario académico: %s", error)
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

        for actividad in actividades:
            nombre_facultad = str(actividad["facultad"])
            ids_facultad = facultades_por_clave.get(
                nombre_facultad.casefold(),
                set(),
            )
            numero_fila = actividad["numero_fila"]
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
            actividad["id_facultad"] = next(iter(ids_facultad))

        base_datos = self.modelo.database()
        if not base_datos.transaction():
            error = base_datos.lastError().text()
            LOGGER.error(
                "No se pudo iniciar la importación del calendario académico: %s",
                error,
            )
            QMessageBox.warning(self, "Error al importar", error)
            return

        consulta = QSqlQuery(db=base_datos)
        if not consulta.prepare(
            "INSERT INTO Calendario_Academico "
            "(id_facultad, periodo_academico, actividad, fecha_inicio, fecha_fin, "
            "hora, detalle, texto_original) "
            "VALUES (:id_facultad, :periodo_academico, :actividad, :fecha_inicio, "
            ":fecha_fin, :hora, :detalle, :texto_original)"
        ):
            base_datos.rollback()
            error = consulta.lastError().text()
            LOGGER.error(
                "No se pudo preparar la importación del calendario académico: %s",
                error,
            )
            QMessageBox.warning(self, "Error al importar", error)
            return

        for actividad in actividades:
            valores = {
                ":id_facultad": actividad["id_facultad"],
                ":periodo_academico": actividad["periodo_academico"],
                ":actividad": actividad["actividad"],
                ":fecha_inicio": actividad["fecha_inicio"],
                ":fecha_fin": actividad["fecha_fin"],
                ":hora": actividad["hora"],
                ":detalle": actividad["detalle"],
                ":texto_original": actividad["texto_original"],
            }
            for campo, valor in valores.items():
                consulta.bindValue(campo, valor)
            if not consulta.exec():
                base_datos.rollback()
                error = consulta.lastError().text()
                numero_fila = actividad["numero_fila"]
                LOGGER.error(
                    "Error al importar la fila %s del calendario académico: %s",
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
                "No se pudo confirmar la importación del calendario académico: %s",
                error,
            )
            QMessageBox.warning(self, "Error al importar", error)
            return

        self.combo_periodo.setCurrentIndex(0)
        self.line_buscar.clear()
        if not self.modelo.select():
            error = self.modelo.lastError().text()
            LOGGER.error(
                "No se pudo actualizar el calendario académico: %s",
                error,
            )
            QMessageBox.warning(
                self,
                "Error",
                "Se importaron las actividades, pero no se pudo actualizar la tabla: "
                f"{error}",
            )
            return

        self.tabla.resizeColumnsToContents()
        QMessageBox.information(
            self,
            "Importación completada",
            f"Se importaron {len(actividades)} actividades académicas.",
        )

    def on_dialogo_editar(self):
        index = self.tabla.currentIndex()
        if not index.isValid():
            QMessageBox.information(
                self,
                "Seleccione",
                "Seleccione una actividad para editar",
            )
            return
        if self.modelo is None:
            return

        fila = self.modelo_paginado.mapToSource(index).row()
        self.dialog = DialogoCalendarioAcademico(
            self.modelo,
            self.tabla,
            fila=fila,
        )
        self.dialog.setWindowModality(Qt.WindowModality.ApplicationModal)
        self.dialog.show()

    def editar_por_id(self, id_calendario: int):
        if self.modelo is None:
            return None

        self.modelo.setFilter(
            f"Calendario_Academico.id_calendario = {int(id_calendario)}"
        )
        if not self.modelo.select():
            error = self.modelo.lastError().text()
            LOGGER.error("No se pudo cargar la actividad académica: %s", error)
            QMessageBox.warning(self, "Error", error)
            self._aplicar_filtros()
            return None
        if self.modelo.rowCount() == 0:
            self._aplicar_filtros()
            QMessageBox.information(
                self,
                "Actividad no disponible",
                "La actividad académica ya no existe.",
            )
            return None

        self.dialog = DialogoCalendarioAcademico(self.modelo, self.tabla, fila=0)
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
                "Seleccione una actividad para eliminar",
            )
            return
        if self.modelo is None:
            return

        respuesta = QMessageBox.question(
            self,
            "Eliminar actividad académica",
            "¿Está seguro de eliminar la actividad seleccionada?",
        )
        if respuesta != QMessageBox.StandardButton.Yes:
            return

        fila = self.modelo_paginado.mapToSource(index).row()
        if not self.modelo.removeRow(fila) or not self.modelo.submitAll():
            error = self.modelo.lastError().text()
            LOGGER.error("Error al eliminar actividad académica: %s", error)
            self.modelo.revertAll()
            QMessageBox.warning(
                self,
                "Error",
                f"No se pudo eliminar la actividad académica: {error}",
            )
            return

        if not self.modelo.select():
            LOGGER.error(
                "Error al actualizar el calendario académico: %s",
                self.modelo.lastError().text(),
            )
        else:
            self.tabla.resizeColumnsToContents()
        self.tabla.clearSelection()


class DialogoCalendarioAcademico(QWidget):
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
            "Editar actividad académica"
            if fila is not None
            else "Agregar actividad académica"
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

        layout_grid.addWidget(QLabel("Período académico *"), 1, 0)
        self.line_periodo = QLineEdit()
        self.line_periodo.setPlaceholderText("Ej. 2026-1")
        layout_grid.addWidget(self.line_periodo, 1, 1)

        layout_grid.addWidget(QLabel("Actividad *"), 2, 0)
        self.line_actividad = QLineEdit()
        self.line_actividad.setPlaceholderText("Nombre de la actividad académica")
        layout_grid.addWidget(self.line_actividad, 2, 1)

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

        layout_grid.addWidget(QLabel("Hora"), 5, 0)
        self.line_hora = QLineEdit()
        self.line_hora.setPlaceholderText("Opcional, ej. 09:00")
        layout_grid.addWidget(self.line_hora, 5, 1)

        layout_grid.addWidget(QLabel("Detalle"), 6, 0)
        self.text_detalle = QTextEdit()
        self.text_detalle.setPlaceholderText("Información adicional")
        layout_grid.addWidget(self.text_detalle, 6, 1)

        layout_grid.addWidget(QLabel("Texto original"), 7, 0)
        self.text_original = QTextEdit()
        self.text_original.setPlaceholderText("Texto fuente, si corresponde")
        layout_grid.addWidget(self.text_original, 7, 1)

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
                "Debes registrar una facultad antes de agregar actividades al calendario.",
            )
            return False
        return True

    def _cargar_campos(self) -> bool:
        if self.fila is None:
            return True

        registro = self.modelo.record(self.fila)
        consulta = QSqlQuery(db=self.modelo.database())
        if not consulta.prepare(
            "SELECT id_facultad FROM Calendario_Academico "
            "WHERE id_calendario = :id_calendario"
        ):
            self._mostrar_error(
                "No se pudo cargar la facultad de la actividad",
                consulta.lastError().text(),
            )
            return False
        consulta.bindValue(":id_calendario", registro.value("id_calendario"))
        if not consulta.exec() or not consulta.next():
            self._mostrar_error(
                "No se pudo cargar la actividad seleccionada",
                consulta.lastError().text() or "La actividad ya no existe.",
            )
            return False

        indice_facultad = self.combo_facultad.findData(consulta.value("id_facultad"))
        if indice_facultad >= 0:
            self.combo_facultad.setCurrentIndex(indice_facultad)

        self.line_periodo.setText(str(registro.value("periodo_academico") or ""))
        self.line_actividad.setText(str(registro.value("actividad") or ""))
        self.text_detalle.setPlainText(str(registro.value("detalle") or ""))
        self.line_hora.setText(str(registro.value("hora") or ""))
        self.text_original.setPlainText(str(registro.value("texto_original") or ""))
        self._cargar_fecha(self.date_inicio, registro.value("fecha_inicio"))
        self._cargar_fecha_fin(registro.value("fecha_fin"))
        return True

    def _cargar_fecha(self, campo: QDateEdit, valor):
        texto = str(valor or "")
        fecha = QDate.fromString(texto, Qt.DateFormat.ISODate)
        if fecha.isValid():
            campo.setDate(fecha)
        else:
            LOGGER.warning("Fecha de calendario académico no válida: %s", texto)

    def _cargar_fecha_fin(self, valor):
        texto = str(valor or "")
        if not texto:
            return
        fecha = QDate.fromString(texto, Qt.DateFormat.ISODate)
        if fecha.isValid():
            self.check_fecha_fin.setChecked(True)
            self.date_fin.setDate(fecha)
        else:
            LOGGER.warning("Fecha de fin no válida en calendario académico: %s", texto)

    def on_aplicar(self):
        periodo = self.line_periodo.text().strip()
        actividad = self.line_actividad.text().strip()
        if not periodo or not actividad:
            QMessageBox.warning(
                self,
                "Advertencia",
                "El período académico y la actividad son obligatorios.",
            )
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

        if self.fila is None:
            self.fila = self.modelo.rowCount()
            if not self.modelo.insertRow(self.fila):
                self._mostrar_error(
                    "No se pudo agregar la actividad académica",
                    self.modelo.lastError().text(),
                )
                return

        valores = (
            ("id_facultad", self.combo_facultad.currentData()),
            ("periodo_academico", periodo),
            ("actividad", actividad),
            ("detalle", self.text_detalle.toPlainText().strip() or None),
            ("fecha_inicio", fecha_inicio.toString(Qt.DateFormat.ISODate)),
            (
                "fecha_fin",
                fecha_fin.toString(Qt.DateFormat.ISODate) if fecha_fin else None,
            ),
            ("hora", self.line_hora.text().strip() or None),
            ("texto_original", self.text_original.toPlainText().strip() or None),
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
            self._mostrar_error("No se pudo guardar la actividad académica", error)
            return

        if not self.modelo.select():
            LOGGER.error(
                "Error al actualizar el calendario académico: %s",
                self.modelo.lastError().text(),
            )
        else:
            self.tabla.resizeColumnsToContents()
        self.tabla.clearSelection()
        self.close()

    def _mostrar_error(self, mensaje: str, error: str):
        LOGGER.error("%s: %s", mensaje, error)
        QMessageBox.warning(self, "Error", f"{mensaje}: {error}")
