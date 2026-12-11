from PySide6.QtCore import QDate, Qt
from PySide6.QtGui import QFont, QShowEvent
from PySide6.QtSql import QSqlDatabase
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QGridLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from interfaz.pyside6.calendario import (
    FUENTES_EVENTOS,
    EventoCalendario,
    cargar_colores_eventos,
    cargar_eventos_mes,
    exportar_eventos_icalendar,
)
from interfaz.pyside6.iconos import obtener_icono
from utilidades.configuraciones import LOGGER

MESES = (
    "enero",
    "febrero",
    "marzo",
    "abril",
    "mayo",
    "junio",
    "julio",
    "agosto",
    "septiembre",
    "octubre",
    "noviembre",
    "diciembre",
)
DÍAS_SEMANA = (
    "lunes",
    "martes",
    "miércoles",
    "jueves",
    "viernes",
    "sábado",
    "domingo",
)


class Agenda(QWidget):
    def __init__(self, conexion: QSqlDatabase):
        super().__init__()
        self.conexion = conexion
        self.eventos_mes: list[EventoCalendario] = []
        self.colores_eventos = cargar_colores_eventos()
        self._error_carga: str | None = None
        self._crear_widgets()
        self._cargar_eventos_mes()

    def showEvent(self, evento: QShowEvent):
        self._cargar_eventos_mes()
        super().showEvent(evento)

    def _crear_widgets(self):
        layout_principal = QVBoxLayout(self)

        titulo = QLabel("Agenda")
        titulo.setObjectName("TituloAgenda")
        titulo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        fuente_titulo = QFont()
        fuente_titulo.setPointSize(16)
        fuente_titulo.setBold(True)
        titulo.setFont(fuente_titulo)
        layout_principal.addWidget(titulo)

        separador_titulo = QFrame()
        separador_titulo.setObjectName("SeparadorTituloAgenda")
        separador_titulo.setFrameShape(QFrame.Shape.HLine)
        separador_titulo.setFrameShadow(QFrame.Shadow.Sunken)
        layout_principal.addWidget(separador_titulo)

        layout_filtros = QGridLayout()
        layout_principal.addLayout(layout_filtros)

        self.combo_mes = QComboBox()
        self.combo_mes.setObjectName("FiltroMesAgenda")
        for numero, nombre in enumerate(MESES, start=1):
            self.combo_mes.addItem(nombre.capitalize(), userData=numero)
        self.combo_mes.setCurrentIndex(QDate.currentDate().month() - 1)
        layout_filtros.addWidget(QLabel("Mes:"), 0, 0)
        layout_filtros.addWidget(self.combo_mes, 0, 1)

        self.spin_anio = QSpinBox()
        self.spin_anio.setObjectName("FiltroAnioAgenda")
        self.spin_anio.setRange(1900, 9999)
        self.spin_anio.setValue(QDate.currentDate().year())
        layout_filtros.addWidget(QLabel("Año:"), 0, 2)
        layout_filtros.addWidget(self.spin_anio, 0, 3)

        self.combo_origen = QComboBox()
        self.combo_origen.setObjectName("FiltroOrigenAgenda")
        self.combo_origen.addItem("Todos los orígenes", userData="")
        for clave, (etiqueta, _) in FUENTES_EVENTOS.items():
            self.combo_origen.addItem(etiqueta, userData=clave)
        layout_filtros.addWidget(QLabel("Origen:"), 0, 4)
        layout_filtros.addWidget(self.combo_origen, 0, 5)

        self.combo_asignatura = QComboBox()
        self.combo_asignatura.setObjectName("FiltroAsignaturaAgenda")
        self.combo_asignatura.addItem("Todas las asignaturas", userData="")
        layout_filtros.addWidget(QLabel("Asignatura:"), 1, 0)
        layout_filtros.addWidget(self.combo_asignatura, 1, 1, 1, 2)

        self.linea_busqueda = QLineEdit()
        self.linea_busqueda.setObjectName("BusquedaAgenda")
        self.linea_busqueda.setPlaceholderText("Buscar eventos...")
        layout_filtros.addWidget(QLabel("Buscar:"), 1, 3)
        layout_filtros.addWidget(self.linea_busqueda, 1, 4, 1, 2)

        self.boton_exportar = QPushButton("Exportar a iCalendar")
        self.boton_exportar.setObjectName("ExportarEventosAgenda")
        self.boton_exportar.setIcon(obtener_icono("calendar-range"))
        self.boton_exportar.clicked.connect(self._exportar_eventos_mes)
        layout_filtros.addWidget(self.boton_exportar, 2, 0)

        self.area_eventos = QScrollArea()
        self.area_eventos.setObjectName("AreaEventosAgenda")
        self.area_eventos.setWidgetResizable(True)
        self.contenedor_eventos = QWidget()
        self.contenedor_eventos.setObjectName("ContenedorEventosAgenda")
        self.layout_eventos = QVBoxLayout(self.contenedor_eventos)
        self.layout_eventos.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.area_eventos.setWidget(self.contenedor_eventos)
        layout_principal.addWidget(self.area_eventos, stretch=1)

        self.etiqueta_estado = QLabel()
        self.etiqueta_estado.setObjectName("EstadoAgenda")
        layout_principal.addWidget(self.etiqueta_estado)

        self.combo_mes.currentIndexChanged.connect(self._cargar_eventos_mes)
        self.spin_anio.valueChanged.connect(self._cargar_eventos_mes)
        self.combo_origen.currentIndexChanged.connect(self._actualizar_vista)
        self.combo_asignatura.currentIndexChanged.connect(self._actualizar_vista)
        self.linea_busqueda.textChanged.connect(self._actualizar_vista)

    def _cargar_eventos_mes(self, *_):
        mes = self.combo_mes.currentData()
        if not isinstance(mes, int):
            return
        inicio_mes = QDate(self.spin_anio.value(), mes, 1)
        fin_mes = QDate(
            inicio_mes.year(),
            inicio_mes.month(),
            inicio_mes.daysInMonth(),
        )
        self.colores_eventos = cargar_colores_eventos()
        try:
            self.eventos_mes = cargar_eventos_mes(
                self.conexion,
                inicio_mes,
                fin_mes,
            )
        except RuntimeError as error:
            self.eventos_mes = []
            self._error_carga = f"No se pudieron cargar los eventos: {error}"
            LOGGER.error("No se pudieron cargar los eventos de la agenda: %s", error)
        else:
            self._error_carga = None

        self._actualizar_filtro_asignatura()
        self._actualizar_vista()

    def actualizar_colores(self):
        self.colores_eventos = cargar_colores_eventos()
        self._actualizar_vista()

    def _exportar_eventos_mes(self):
        mes = self.combo_mes.currentData()
        if not isinstance(mes, int):
            return
        inicio_mes = QDate(self.spin_anio.value(), mes, 1)
        exportar_eventos_icalendar(self, self.eventos_mes, inicio_mes)

    def _actualizar_filtro_asignatura(self):
        seleccion_actual = self.combo_asignatura.currentData()
        self.combo_asignatura.blockSignals(True)
        self.combo_asignatura.clear()
        self.combo_asignatura.addItem("Todas las asignaturas", userData="")
        asignaturas = sorted(
            {evento.asignatura for evento in self.eventos_mes if evento.asignatura},
            key=str.casefold,
        )
        for asignatura in asignaturas:
            self.combo_asignatura.addItem(asignatura, userData=asignatura)
        indice = self.combo_asignatura.findData(seleccion_actual)
        self.combo_asignatura.setCurrentIndex(max(indice, 0))
        self.combo_asignatura.blockSignals(False)

    def _actualizar_vista(self, *_):
        origen = self.combo_origen.currentData()
        asignatura = self.combo_asignatura.currentData()
        busqueda = self.linea_busqueda.text().strip().casefold()
        eventos = [
            evento
            for evento in self.eventos_mes
            if (not origen or evento.fuente == origen)
            and (not asignatura or evento.asignatura == asignatura)
            and (
                not busqueda
                or busqueda in self._texto_busqueda(evento).casefold()
            )
        ]
        eventos.sort(
            key=lambda evento: (
                evento.fecha_inicio,
                evento.fecha_fin,
                evento.nombre.casefold(),
            )
        )

        self._limpiar_eventos()
        if not eventos:
            mensaje = (
                self._error_carga
                or "No hay eventos que coincidan con los filtros seleccionados."
            )
            self.layout_eventos.addWidget(QLabel(mensaje))
        else:
            mes = self.combo_mes.currentData()
            if not isinstance(mes, int):
                return
            inicio_mes = QDate(self.spin_anio.value(), mes, 1)
            fecha_anterior: QDate | None = None
            for evento in eventos:
                fecha_grupo = max(evento.fecha_inicio, inicio_mes)
                if fecha_grupo != fecha_anterior:
                    self.layout_eventos.addWidget(
                        self._crear_encabezado_fecha(fecha_grupo)
                    )
                    fecha_anterior = fecha_grupo
                self.layout_eventos.addWidget(self._crear_elemento_evento(evento))
                self.layout_eventos.addWidget(self._crear_separador())
            self.layout_eventos.addStretch()

        if self._error_carga:
            self.etiqueta_estado.setText(self._error_carga)
        else:
            cantidad = len(eventos)
            self.etiqueta_estado.setText(
                f"{cantidad} evento{'' if cantidad == 1 else 's'} en la agenda."
            )

    def _limpiar_eventos(self):
        while (elemento := self.layout_eventos.takeAt(0)) is not None:
            widget = elemento.widget()
            if widget is not None:
                widget.setParent(None)
                widget.deleteLater()

    def _crear_encabezado_fecha(self, fecha: QDate) -> QLabel:
        dia_semana = DÍAS_SEMANA[fecha.dayOfWeek() - 1].capitalize()
        etiqueta = QLabel(
            f"{dia_semana}, {fecha.day()} de {MESES[fecha.month() - 1]} "
            f"de {fecha.year()}"
        )
        etiqueta.setObjectName("FechaAgenda")
        fuente = QFont()
        fuente.setPointSize(12)
        fuente.setBold(True)
        etiqueta.setFont(fuente)
        return etiqueta

    def _crear_elemento_evento(self, evento: EventoCalendario) -> QFrame:
        elemento = QFrame()
        elemento.setObjectName("ElementoEventoAgenda")
        color = self.colores_eventos[evento.fuente].name()
        elemento.setStyleSheet(
            f"QFrame#ElementoEventoAgenda {{ border-left: 4px solid {color}; "
            "padding-left: 8px; }"
        )
        layout = QVBoxLayout(elemento)
        layout.setContentsMargins(8, 4, 4, 4)

        titulo = QLabel(evento.nombre)
        titulo.setObjectName("TituloEventoAgenda")
        fuente_titulo = QFont()
        fuente_titulo.setBold(True)
        titulo.setFont(fuente_titulo)
        layout.addWidget(titulo)

        fuente = FUENTES_EVENTOS[evento.fuente][0]
        tipo = f"{fuente} · {evento.tipo}" if evento.tipo else fuente
        if evento.asignatura:
            tipo = f"{tipo} · Asignatura: {evento.asignatura}"
        etiqueta_tipo = QLabel(tipo)
        etiqueta_tipo.setObjectName("TipoEventoAgenda")
        layout.addWidget(etiqueta_tipo)

        detalles = self._texto_intervalo(evento)
        hoy = QDate.currentDate()
        dias_restantes = evento.dias_restantes(hoy, hoy)
        if dias_restantes != "—":
            complemento = (
                dias_restantes
                if dias_restantes == "Finalizado"
                else f"{dias_restantes} para terminar"
            )
            detalles = f"{detalles} · {complemento}" if detalles else complemento
        if detalles:
            etiqueta_detalles = QLabel(detalles)
            etiqueta_detalles.setObjectName("FechasEventoAgenda")
            layout.addWidget(etiqueta_detalles)
        return elemento

    def _crear_separador(self) -> QFrame:
        separador = QFrame()
        separador.setObjectName("SeparadorEventoAgenda")
        separador.setFrameShape(QFrame.Shape.HLine)
        separador.setFrameShadow(QFrame.Shadow.Sunken)
        return separador

    @staticmethod
    def _texto_intervalo(evento: EventoCalendario) -> str:
        inicio = Agenda._formatear_fecha(evento.fecha_inicio)
        if evento.fecha_fin <= evento.fecha_inicio:
            return "Evento de un día"
        fin = Agenda._formatear_fecha(evento.fecha_fin)
        return f"Del {inicio} al {fin}"

    @staticmethod
    def _formatear_fecha(fecha: QDate) -> str:
        return (
            f"{fecha.day()} de {MESES[fecha.month() - 1]} "
            f"de {fecha.year()}"
        )

    @staticmethod
    def _texto_busqueda(evento: EventoCalendario) -> str:
        fuente = FUENTES_EVENTOS[evento.fuente][0]
        detalles = " ".join(valor for _, valor in evento.detalles)
        return " ".join(
            (evento.nombre, evento.tipo, fuente, evento.asignatura, detalles)
        )
