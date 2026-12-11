from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from PySide6.QtCore import QDate, QSettings, Qt, Signal
from PySide6.QtGui import QColor, QShowEvent, QTextCharFormat
from PySide6.QtSql import QSqlDatabase, QSqlQuery
from PySide6.QtWidgets import (
    QCalendarWidget,
    QDialog,
    QDialogButtonBox,
    QColorDialog,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QMenu,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)
from interfaz.pyside6.iconos import obtener_icono

from utilidades.configuraciones import CONFIG_CRONO, LOGGER

FUENTES_EVENTOS = {
    "institucional": ("Institucional", QColor("#f6caca")),
    "academico": ("Académico", QColor("#cce8d2")),
    "actividad": ("Actividad", QColor("#cfe1fa")),
}
COLOR_EVENTO_COMBINADO = QColor("#e6d5f5")
CLAVE_COLORES_CALENDARIO = "Calendario/colores"
CLAVES_COLORES_CALENDARIO = (
    *FUENTES_EVENTOS,
    "combinado",
)


def cargar_colores_eventos() -> dict[str, QColor]:
    colores = {
        clave: QColor(color)
        for clave, (_, color) in FUENTES_EVENTOS.items()
    }
    colores["combinado"] = QColor(COLOR_EVENTO_COMBINADO)
    if CONFIG_CRONO is None:
        return colores

    configuracion = QSettings(str(CONFIG_CRONO), QSettings.Format.IniFormat)
    for clave in colores:
        valor = configuracion.value(f"{CLAVE_COLORES_CALENDARIO}/{clave}")
        if valor is None:
            continue
        color = QColor(str(valor))
        if color.isValid():
            colores[clave] = color
        else:
            LOGGER.warning(
                "El color de calendario guardado para %s no es válido: %s",
                clave,
                valor,
            )
    return colores


class DialogoColoresCalendario(QDialog):
    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setWindowTitle("Colores del calendario")
        self.configuracion = (
            QSettings(str(CONFIG_CRONO), QSettings.Format.IniFormat)
            if CONFIG_CRONO is not None
            else None
        )
        self.colores = cargar_colores_eventos()
        self.botones_color: dict[str, QPushButton] = {}

        layout = QFormLayout(self)
        for clave in CLAVES_COLORES_CALENDARIO:
            etiqueta = (
                FUENTES_EVENTOS[clave][0]
                if clave in FUENTES_EVENTOS
                else "Más de un tipo de evento"
            )
            boton = QPushButton()
            boton.clicked.connect(
                lambda _checked=False, clave=clave: self._seleccionar_color(clave)
            )
            self.botones_color[clave] = boton
            layout.addRow(f"{etiqueta}:", boton)
            self._actualizar_boton(clave)

        botones = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save
            | QDialogButtonBox.StandardButton.Cancel
        )
        botones.accepted.connect(self._guardar)
        botones.rejected.connect(self.reject)
        layout.addRow(botones)

    def _actualizar_boton(self, clave: str):
        color = self.colores[clave]
        boton = self.botones_color[clave]
        boton.setText(color.name(QColor.NameFormat.HexRgb))
        boton.setStyleSheet(f"background-color: {color.name()};")

    def _seleccionar_color(self, clave: str):
        color = QColorDialog.getColor(
            self.colores[clave],
            self,
            f"Seleccionar color: {self.botones_color[clave].text()}",
        )
        if not color.isValid():
            return
        self.colores[clave] = color
        self._actualizar_boton(clave)

    def _guardar(self):
        if self.configuracion is None:
            mensaje = "No está configurado el archivo de configuraciones."
            LOGGER.error(mensaje)
            QMessageBox.warning(self, "Error", mensaje)
            return

        for clave, color in self.colores.items():
            self.configuracion.setValue(
                f"{CLAVE_COLORES_CALENDARIO}/{clave}",
                color.name(QColor.NameFormat.HexRgb),
            )
        self.configuracion.sync()
        if self.configuracion.status() != QSettings.Status.NoError:
            mensaje = (
                "No se pudieron guardar los colores del calendario: "
                f"{self.configuracion.status().name}"
            )
            LOGGER.error(mensaje)
            QMessageBox.warning(self, "Error", mensaje)
            return
        self.accept()


@dataclass(frozen=True)
class EventoCalendario:
    id_registro: int
    nombre: str
    tipo: str
    fuente: str
    fecha_inicio: QDate
    fecha_fin: QDate
    asignatura: str = ""
    finalizado: bool = False
    detalles: tuple[tuple[str, str], ...] = ()

    def dias_restantes(self, referencia: QDate, hoy: QDate) -> str:
        if self.finalizado or (
            self.fuente == "actividad" and self.fecha_fin < hoy
        ):
            return "Finalizado"
        if self.fecha_fin <= self.fecha_inicio:
            return "—"
        if self.fecha_fin < hoy:
            return "Finalizado"
        dias = referencia.daysTo(self.fecha_fin)
        return f"{dias} día" if dias == 1 else f"{dias} días"


def cargar_eventos_mes(
    conexion: QSqlDatabase,
    inicio_mes: QDate,
    fin_mes: QDate,
) -> list[EventoCalendario]:
    eventos: list[EventoCalendario] = []
    intervalo = (
        inicio_mes.toString(Qt.DateFormat.ISODate),
        fin_mes.toString(Qt.DateFormat.ISODate),
    )

    consultas = (
        (
            "institucional",
            "SELECT evento.id_evento, evento.descripcion, evento.tipo_evento, "
            "evento.fecha_inicio, evento.fecha_fin, "
            "COALESCE(facultad.siglas, facultad.nombre), evento.es_fijo, "
            "evento.estado, evento.observaciones, evento.fecha_registro "
            "FROM Calendario_Institucional AS evento "
            "JOIN Facultad AS facultad ON facultad.id_facultad = evento.id_facultad "
            "WHERE evento.fecha_inicio <= ? "
            "AND COALESCE(evento.fecha_fin, evento.fecha_inicio) >= ?",
        ),
        (
            "academico",
            "SELECT evento.id_calendario, evento.actividad, "
            "evento.periodo_academico, evento.detalle, evento.fecha_inicio, "
            "evento.fecha_fin, evento.hora, evento.texto_original, "
            "COALESCE(facultad.siglas, facultad.nombre) "
            "FROM Calendario_Academico AS evento "
            "JOIN Facultad AS facultad ON facultad.id_facultad = evento.id_facultad "
            "WHERE evento.fecha_inicio <= ? "
            "AND COALESCE(evento.fecha_fin, evento.fecha_inicio) >= ?",
        ),
        (
            "actividad",
            "SELECT actividad.id_actividad, actividad.titulo, tipo.nombre, "
            "COALESCE(actividad.fecha_inicio, actividad.fecha_limite, "
            "actividad.fecha_entrega), "
            "COALESCE(actividad.fecha_limite, actividad.fecha_inicio, "
            "actividad.fecha_entrega), actividad.estado, asignatura.nombre, "
            "tipo.siglas, actividad.fecha_inicio, actividad.fecha_limite, "
            "actividad.fecha_entrega, actividad.dias_desarrollo, actividad.puntaje, "
            "actividad.cantidad_adjuntos, asignatura.codigo, asignatura.nombre, "
            "inscripcion.semestre, inscripcion.periodo, inscripcion.seccion, "
            "inscripcion.estado, actividad.descripcion "
            "FROM Actividad AS actividad "
            "JOIN TipoActividad AS tipo "
            "ON tipo.id_tipoactividad = actividad.id_tipoactividad "
            "JOIN Inscripcion AS inscripcion "
            "ON inscripcion.id_inscripcion = actividad.id_inscripcion "
            "JOIN Asignatura AS asignatura "
            "ON asignatura.id_asignatura = inscripcion.id_asignatura "
            "WHERE COALESCE(actividad.fecha_inicio, actividad.fecha_limite, "
            "actividad.fecha_entrega) <= ? "
            "AND COALESCE(actividad.fecha_limite, actividad.fecha_inicio, "
            "actividad.fecha_entrega) >= ? "
            "AND (actividad.fecha_inicio IS NOT NULL "
            "OR actividad.fecha_limite IS NOT NULL "
            "OR actividad.fecha_entrega IS NOT NULL)",
        ),
    )

    for fuente, sql in consultas:
        consulta = QSqlQuery(conexion)
        if not consulta.prepare(sql):
            raise RuntimeError(consulta.lastError().text())
        consulta.addBindValue(intervalo[1])
        consulta.addBindValue(intervalo[0])
        if not consulta.exec():
            raise RuntimeError(consulta.lastError().text())

        while consulta.next():
            id_registro, nombre, tipo, inicio_valor, fin_valor, detalles = (
                _leer_datos_evento(consulta, fuente)
            )
            inicio = _convertir_fecha(inicio_valor, fuente, nombre)
            fin = _convertir_fecha(fin_valor, fuente, nombre) or inicio
            if inicio is None or fin is None:
                continue
            if fin < inicio:
                LOGGER.warning(
                    "Se omitió un evento con intervalo inválido: %s (%s)",
                    nombre,
                    fuente,
                )
                continue
            estado_finalizado = (
                fuente == "actividad"
                and str(consulta.value(5) or "")
                in {"Entregada", "Calificada", "No Entregada"}
            )
            asignatura = str(consulta.value(6) or "") if fuente == "actividad" else ""
            eventos.append(
                EventoCalendario(
                    id_registro=id_registro,
                    nombre=nombre,
                    tipo=tipo,
                    fuente=fuente,
                    fecha_inicio=inicio,
                    fecha_fin=fin,
                    asignatura=asignatura,
                    finalizado=estado_finalizado,
                    detalles=detalles,
                )
            )

    return sorted(
        eventos,
        key=lambda evento: (
            evento.fecha_inicio,
            evento.fecha_fin,
            evento.nombre.casefold(),
        ),
    )


def _escapar_texto_icalendar(valor: str) -> str:
    return (
        valor.replace("\\", "\\\\")
        .replace(";", "\\;")
        .replace(",", "\\,")
        .replace("\r\n", "\\n")
        .replace("\n", "\\n")
        .replace("\r", "\\n")
    )


def _plegar_linea_icalendar(linea: str) -> str:
    partes = []
    linea_actual = ""
    octetos = 0
    for caracter in linea:
        longitud = len(caracter.encode("utf-8"))
        if octetos + longitud > 75:
            partes.append(linea_actual)
            linea_actual = " "
            octetos = 1
        linea_actual += caracter
        octetos += longitud
    partes.append(linea_actual)
    return "\r\n".join(partes)


def serializar_eventos_icalendar(eventos: list[EventoCalendario]) -> str:
    marca_tiempo = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    lineas = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//Cronos//Calendario//ES",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
    ]
    for evento in eventos:
        fin_exclusivo = evento.fecha_fin.addDays(1)
        if not fin_exclusivo.isValid():
            raise ValueError(
                f"No se puede exportar la fecha final del evento: {evento.nombre}"
            )
        descripcion = [
            f"Origen: {FUENTES_EVENTOS[evento.fuente][0]}",
            f"Tipo: {evento.tipo}" if evento.tipo else "",
            f"Asignatura: {evento.asignatura}" if evento.asignatura else "",
            *(
                f"{etiqueta}: {valor}"
                for etiqueta, valor in evento.detalles
                if valor
            ),
        ]
        lineas.extend(
            (
                "BEGIN:VEVENT",
                f"UID:{evento.fuente}-{evento.id_registro}@cronos",
                f"DTSTAMP:{marca_tiempo}",
                f"DTSTART;VALUE=DATE:{evento.fecha_inicio.toString('yyyyMMdd')}",
                f"DTEND;VALUE=DATE:{fin_exclusivo.toString('yyyyMMdd')}",
                f"SUMMARY:{_escapar_texto_icalendar(evento.nombre)}",
                "DESCRIPTION:"
                + _escapar_texto_icalendar(
                    "\n".join(detalle for detalle in descripcion if detalle)
                ),
                "END:VEVENT",
            )
        )
    lineas.append("END:VCALENDAR")
    return "\r\n".join(_plegar_linea_icalendar(linea) for linea in lineas) + "\r\n"


def exportar_eventos_icalendar(
    parent: QWidget,
    eventos: list[EventoCalendario],
    inicio_mes: QDate,
) -> None:
    nombre = f"cronos_{inicio_mes.toString('yyyy-MM')}.ics"
    destino, _ = QFileDialog.getSaveFileName(
        parent,
        "Exportar eventos del mes",
        str(Path.home() / nombre),
        "Calendario iCalendar (*.ics)",
    )
    if not destino:
        return
    if Path(destino).suffix.casefold() != ".ics":
        destino += ".ics"

    try:
        contenido = serializar_eventos_icalendar(eventos)
        with open(destino, "w", encoding="utf-8", newline="") as archivo:
            archivo.write(contenido)
    except (OSError, ValueError) as error:
        LOGGER.error("No se pudo exportar el calendario iCalendar: %s", error)
        QMessageBox.warning(
            parent,
            "Error al exportar",
            f"No se pudieron exportar los eventos: {error}",
        )
        return

    QMessageBox.information(
        parent,
        "Exportación completada",
        f"Los eventos se exportaron correctamente en:\n{destino}",
    )


def _leer_datos_evento(consulta: QSqlQuery, fuente: str):
    if fuente == "institucional":
        id_evento = int(consulta.value(0))
        nombre = str(consulta.value(1) or "")
        tipo = str(consulta.value(2) or "")
        inicio, fin = consulta.value(3), consulta.value(4)
        detalles = (
            ("Facultad", str(consulta.value(5) or "No especificada")),
            ("Descripción", nombre),
            ("Tipo de evento", tipo),
            ("Fecha de inicio", str(inicio or "No especificada")),
            ("Fecha de fin", str(fin or "No especificada")),
            ("Evento fijo", "Sí" if consulta.value(6) else "No"),
            ("Estado", str(consulta.value(7) or "No especificado")),
            ("Observaciones", str(consulta.value(8) or "No especificadas")),
            ("Fecha de registro", str(consulta.value(9) or "No especificada")),
        )
    elif fuente == "academico":
        id_evento = int(consulta.value(0))
        nombre = str(consulta.value(1) or "")
        tipo = str(consulta.value(2) or "")
        inicio, fin = consulta.value(4), consulta.value(5)
        detalles = (
            ("Facultad", str(consulta.value(8) or "No especificada")),
            ("Actividad", nombre),
            ("Período académico", tipo),
            ("Fecha de inicio", str(inicio or "No especificada")),
            ("Fecha de fin", str(fin or "No especificada")),
            ("Hora", str(consulta.value(6) or "No especificada")),
            ("Detalle", str(consulta.value(3) or "Sin detalle")),
            ("Texto original", str(consulta.value(7) or "No especificado")),
        )
    else:
        id_evento = int(consulta.value(0))
        nombre = str(consulta.value(1) or "")
        tipo = str(consulta.value(2) or "")
        inicio, fin = consulta.value(3), consulta.value(4)
        codigo_asignatura = str(consulta.value(14) or "")
        nombre_asignatura = str(consulta.value(15) or "")
        asignatura = (
            f"{codigo_asignatura} - {nombre_asignatura}"
            if codigo_asignatura
            else nombre_asignatura
        )
        detalles = (
            ("Título", nombre),
            ("Tipo de actividad", tipo),
            ("Siglas del tipo", str(consulta.value(7) or "No especificadas")),
            ("Asignatura", asignatura or "No especificada"),
            ("Semestre", str(consulta.value(16) or "No especificado")),
            ("Período", str(consulta.value(17) or "No especificado")),
            ("Sección", str(consulta.value(18) or "No especificada")),
            ("Estado de inscripción", str(consulta.value(19) or "No especificado")),
            ("Estado de actividad", str(consulta.value(5) or "No especificado")),
            ("Fecha de inicio", str(consulta.value(8) or "No especificada")),
            ("Fecha límite", str(consulta.value(9) or "No especificada")),
            ("Fecha de entrega", str(consulta.value(10) or "No especificada")),
            (
                "Días de desarrollo",
                "No especificados"
                if consulta.value(11) is None
                else str(consulta.value(11)),
            ),
            (
                "Puntaje",
                "No especificado"
                if consulta.value(12) is None
                else str(consulta.value(12)),
            ),
            ("Adjuntos", str(consulta.value(13) or "0")),
            ("Descripción", str(consulta.value(20) or "Sin descripción")),
        )
    return id_evento, nombre, tipo, inicio, fin, detalles


def _convertir_fecha(valor: object, fuente: str, nombre: str) -> QDate | None:
    if valor is None or not str(valor):
        return None
    texto = str(valor)
    fecha = QDate.fromString(texto, Qt.DateFormat.ISODate)
    if not fecha.isValid() or fecha.toString(Qt.DateFormat.ISODate) != texto:
        LOGGER.warning(
            "Se omitió una fecha no válida en el evento %s (%s): %s",
            nombre,
            fuente,
            texto,
        )
        return None
    return fecha


class Calendario(QWidget):
    solicitar_edicion = Signal(str, int)
    solicitar_agregar = Signal(str)

    def __init__(self, conexion: QSqlDatabase):
        super().__init__()
        self.conexion = conexion
        self.eventos_mes: list[EventoCalendario] = []
        self._eventos_visibles: list[EventoCalendario] = []
        self.colores_eventos = cargar_colores_eventos()
        self._marcas_leyenda: dict[str, QLabel] = {}
        self._crear_widgets()
        self._mostrar_eventos_del_mes()

    def showEvent(self, evento: QShowEvent):
        self._mostrar_eventos_del_mes()
        super().showEvent(evento)

    def _crear_widgets(self):
        layout_principal = QVBoxLayout(self)
        layout_calendario = QHBoxLayout()

        self.calendario = QCalendarWidget()
        self.calendario.setObjectName("CalendarioNavegable")
        self.calendario.setGridVisible(True)
        self.calendario.setMinimumHeight(260)
        self.calendario.clicked.connect(self._mostrar_eventos_del_dia)
        self.calendario.currentPageChanged.connect(self._mostrar_eventos_del_mes)
        layout_calendario.addWidget(self.calendario, stretch=1)

        layout_leyenda = QVBoxLayout()
        layout_leyenda.addWidget(QLabel("Eventos"))
        for clave, (etiqueta, _) in FUENTES_EVENTOS.items():
            marca = QLabel(f"  {etiqueta}")
            marca.setObjectName(f"Leyenda_{clave}")
            self._marcas_leyenda[clave] = marca
            layout_leyenda.addWidget(marca)
        marca_combinado = QLabel("  Más de un tipo de evento")
        marca_combinado.setObjectName("Leyenda_combinado")
        self._marcas_leyenda["combinado"] = marca_combinado
        layout_leyenda.addWidget(marca_combinado)
        self._actualizar_leyenda()
        layout_leyenda.addStretch()
        layout_calendario.addLayout(layout_leyenda)
        layout_principal.addLayout(layout_calendario)

        self.etiqueta_contexto = QLabel()
        layout_contexto = QHBoxLayout()
        layout_contexto.addWidget(self.etiqueta_contexto, stretch=1)
        self.boton_exportar = QPushButton("Exportar a iCalendar")
        self.boton_exportar.setObjectName("ExportarEventosCalendario")
        self.boton_exportar.setIcon(obtener_icono("calendar-range"))
        self.boton_exportar.clicked.connect(self._exportar_eventos_mes)
        layout_contexto.addWidget(self.boton_exportar)
        layout_principal.addLayout(layout_contexto)

        self.tabla_eventos = QTableWidget(0, 4)
        self.tabla_eventos.setObjectName("TablaEventosCalendario")
        self.tabla_eventos.setHorizontalHeaderLabels(
            ("Evento", "Asignatura", "Tipo de evento", "Días para terminar")
        )
        self.tabla_eventos.setEditTriggers(
            QTableWidget.EditTrigger.NoEditTriggers
        )
        self.tabla_eventos.setSelectionBehavior(
            QTableWidget.SelectionBehavior.SelectRows
        )
        self.tabla_eventos.setSelectionMode(
            QTableWidget.SelectionMode.SingleSelection
        )
        self.tabla_eventos.setContextMenuPolicy(
            Qt.ContextMenuPolicy.CustomContextMenu
        )
        self.tabla_eventos.customContextMenuRequested.connect(
            self._mostrar_menu_contextual
        )
        self.tabla_eventos.horizontalHeader().setStretchLastSection(True)
        layout_principal.addWidget(self.tabla_eventos, stretch=1)

        self.etiqueta_estado = QLabel()
        self.etiqueta_estado.setObjectName("EstadoCalendario")
        layout_principal.addWidget(self.etiqueta_estado)

    def _mostrar_eventos_del_mes(self, *_):
        self.colores_eventos = cargar_colores_eventos()
        self._actualizar_leyenda()
        year = self.calendario.yearShown()
        month = self.calendario.monthShown()
        inicio_mes = QDate(year, month, 1)
        fin_mes = QDate(year, month, inicio_mes.daysInMonth())
        self.etiqueta_contexto.setText(
            f"Eventos del mes: {inicio_mes.toString('MMMM yyyy')}"
        )
        self._cargar_eventos(inicio_mes, fin_mes)
        self._poblar_tabla(self.eventos_mes, QDate.currentDate())

    def actualizar_colores(self):
        self.colores_eventos = cargar_colores_eventos()
        self._actualizar_leyenda()
        year = self.calendario.yearShown()
        month = self.calendario.monthShown()
        inicio_mes = QDate(year, month, 1)
        fin_mes = QDate(year, month, inicio_mes.daysInMonth())
        self._marcar_fechas(inicio_mes, fin_mes)

    def _exportar_eventos_mes(self):
        inicio_mes = QDate(
            self.calendario.yearShown(),
            self.calendario.monthShown(),
            1,
        )
        exportar_eventos_icalendar(self, self.eventos_mes, inicio_mes)

    def _actualizar_leyenda(self):
        for clave, marca in self._marcas_leyenda.items():
            marca.setStyleSheet(
                f"background-color: {self.colores_eventos[clave].name()}; "
                "padding: 6px;"
            )

    def _mostrar_eventos_del_dia(self, fecha: QDate):
        self.etiqueta_contexto.setText(
            f"Eventos del día: {fecha.toString(Qt.DateFormat.ISODate)}"
        )
        eventos = [
            evento
            for evento in self.eventos_mes
            if evento.fecha_inicio <= fecha <= evento.fecha_fin
        ]
        self._poblar_tabla(eventos, fecha)

    def _cargar_eventos(self, inicio_mes: QDate, fin_mes: QDate):
        try:
            self.eventos_mes = cargar_eventos_mes(
                self.conexion,
                inicio_mes,
                fin_mes,
            )
        except RuntimeError as error:
            self.eventos_mes = []
            LOGGER.error("No se pudieron cargar los eventos del calendario: %s", error)
            self.etiqueta_estado.setText(
                f"No se pudieron cargar los eventos: {error}"
            )
        else:
            self.etiqueta_estado.setText(
                f"{len(self.eventos_mes)} eventos en el mes."
            )
        self._marcar_fechas(inicio_mes, fin_mes)

    def _marcar_fechas(self, inicio_mes: QDate, fin_mes: QDate):
        self.calendario.setDateTextFormat(QDate(), QTextCharFormat())
        fuentes_por_fecha: dict[QDate, set[str]] = {}
        for evento in self.eventos_mes:
            fecha = max(evento.fecha_inicio, inicio_mes)
            fin = min(evento.fecha_fin, fin_mes)
            while fecha <= fin:
                fuentes_por_fecha.setdefault(fecha, set()).add(evento.fuente)
                fecha = fecha.addDays(1)

        for fecha, fuentes in fuentes_por_fecha.items():
            formato = QTextCharFormat()
            color = (
                self.colores_eventos["combinado"]
                if len(fuentes) > 1
                else self.colores_eventos[next(iter(fuentes))]
            )
            formato.setBackground(color)
            formato.setFontWeight(700)
            self.calendario.setDateTextFormat(fecha, formato)

    def _poblar_tabla(
        self,
        eventos: list[EventoCalendario],
        referencia: QDate,
    ):
        hoy = QDate.currentDate()
        self._eventos_visibles = list(eventos)
        self.tabla_eventos.setRowCount(len(eventos))
        for fila, evento in enumerate(eventos):
            nombre = QTableWidgetItem(evento.nombre)
            tipo_etiqueta = FUENTES_EVENTOS[evento.fuente][0]
            tipo = (
                f"{tipo_etiqueta} · {evento.tipo}"
                if evento.tipo
                else tipo_etiqueta
            )
            self.tabla_eventos.setItem(fila, 0, nombre)
            self.tabla_eventos.setItem(
                fila,
                1,
                QTableWidgetItem(evento.asignatura or "—"),
            )
            self.tabla_eventos.setItem(fila, 2, QTableWidgetItem(tipo))
            self.tabla_eventos.setItem(
                fila,
                3,
                QTableWidgetItem(evento.dias_restantes(referencia, hoy)),
            )
            nombre.setToolTip(
                f"{evento.fecha_inicio.toString(Qt.DateFormat.ISODate)}"
                f" – {evento.fecha_fin.toString(Qt.DateFormat.ISODate)}"
            )
        self.tabla_eventos.resizeColumnsToContents()

    def _mostrar_menu_contextual(self, posicion):
        indice = self.tabla_eventos.indexAt(posicion)
        evento = None
        if indice.isValid():
            self.tabla_eventos.setCurrentCell(indice.row(), 0)
            if indice.row() < len(self._eventos_visibles):
                evento = self._eventos_visibles[indice.row()]

        menu = self._crear_menu_contextual(evento)
        menu.exec(self.tabla_eventos.viewport().mapToGlobal(posicion))

    def _crear_menu_contextual(self, evento: EventoCalendario | None) -> QMenu:
        menu = QMenu(self.tabla_eventos)
        if evento is not None:
            accion_ficha = menu.addAction(
                "Ver ficha del evento",
                lambda evento=evento: self._mostrar_ficha(evento),
            )
            accion_ficha.setIcon(obtener_icono("list-todo"))
            accion_editar = menu.addAction(
                "Editar en su módulo",
                lambda evento=evento: self.solicitar_edicion.emit(
                    evento.fuente,
                    evento.id_registro,
                ),
            )
            accion_editar.setIcon(obtener_icono("pencil"))
            menu.addSeparator()

        menu_agregar = menu.addMenu("Agregar evento")
        menu_agregar.setIcon(obtener_icono("plus"))
        for fuente, etiqueta in (
            ("institucional", "Evento institucional"),
            ("academico", "Evento académico"),
            ("actividad", "Actividad"),
        ):
            accion_agregar = menu_agregar.addAction(
                etiqueta,
                lambda _checked=False, fuente=fuente: (
                    self.solicitar_agregar.emit(fuente)
                ),
            )
            nombre_icono = {
                "institucional": "building",
                "academico": "calendar-days",
                "actividad": "list-todo",
            }[fuente]
            accion_agregar.setIcon(obtener_icono(nombre_icono))
        return menu

    def _mostrar_ficha(self, evento: EventoCalendario):
        self._crear_dialogo_ficha(evento).exec()

    def _crear_dialogo_ficha(self, evento: EventoCalendario) -> QDialog:
        dialogo = QDialog(self)
        dialogo.setWindowTitle(f"Ficha del evento: {evento.nombre}")
        layout = QVBoxLayout(dialogo)
        scroll = QScrollArea(dialogo)
        scroll.setWidgetResizable(True)
        contenido = QWidget()
        formulario = QFormLayout(contenido)
        for etiqueta, valor in evento.detalles:
            campo = QLabel(valor)
            campo.setWordWrap(True)
            campo.setTextInteractionFlags(
                Qt.TextInteractionFlag.TextSelectableByMouse
            )
            formulario.addRow(f"{etiqueta}:", campo)
        scroll.setWidget(contenido)
        layout.addWidget(scroll)

        botones = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        botones.rejected.connect(dialogo.reject)
        botones.accepted.connect(dialogo.accept)
        layout.addWidget(botones)
        dialogo.resize(480, 360)
        return dialogo
