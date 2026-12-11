import webbrowser
from pathlib import Path
from PySide6.QtGui import QAction, QCloseEvent, QFont

from utilidades.configuraciones import (
    CONFIG_CRONO,
    LOGGER,
    clave_duracion_extendida,
)
from PySide6.QtWidgets import (
    QMainWindow,
    QApplication,
    QDockWidget,
    QWidget,
    QTabWidget,
    QVBoxLayout,
    QHBoxLayout,
    QTreeWidgetItem,
    QTreeWidget,
    QGridLayout,
    QListWidget,
    QListWidgetItem,
    QLineEdit,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QPushButton,
    QMessageBox,
    QSpinBox,
    QFileDialog,
    QTextEdit,
    QToolBar,
)
from PySide6.QtSql import QSqlQuery
from PySide6.QtCore import QDate, QSettings, QSize, QTimer, Qt, Signal
from interfaz.pyside6.facultades import Facultades
from interfaz.pyside6.carreras import Carreras
from interfaz.pyside6.asignaturas import Asignaturas
from interfaz.pyside6.horas_semanales import HorasSemanales
from interfaz.pyside6.prerequisitos import Prerequisitos
from interfaz.pyside6.malla_curricular import MallaCurricular
from interfaz.pyside6.profesores import Profesores
from interfaz.pyside6.estudiante import DialogoEstudiante
from interfaz.pyside6.matriculacion import Matriculacion
from interfaz.pyside6.inscripciones import Inscripciones
from interfaz.pyside6.tipos_actividades import TiposActividades
from interfaz.pyside6.actividades import Actividades
from interfaz.pyside6.persistencia_archivos import (
    guardar_ultima_ubicacion,
    obtener_directorio_inicial,
)
from interfaz.pyside6.calendario_academico import CalendarioAcademico
from interfaz.pyside6.calendario_institucional import CalendarioInstitucional
from interfaz.pyside6.calendario import Calendario, DialogoColoresCalendario
from interfaz.pyside6.agenda import Agenda
from interfaz.pyside6.actividades_por_vencer import (
    cargar_actividades_por_vencer,
    describir_vencimiento,
)
from interfaz.pyside6.sitio_web import normalizar_url_sitio
from interfaz.pyside6.dashboard import Dashboard
from interfaz.pyside6.buscador_adjuntos import BuscadorAdjuntos
from interfaz.pyside6.bienvenida import PanelBienvenida
from interfaz.pyside6.auxiliares import obtener_conexion
from interfaz.pyside6.persistencia_dialogos import PersistenciaGeometriaDialogos
from interfaz.pyside6.copias_seguridad_dialogo import DialogoCopiasSeguridad
from interfaz.pyside6.iconos import obtener_icono

CLAVE_UBICACION_CARPETA_ORGANIZACION = "DialogosArchivos/Organizacion/seleccionar_carpeta"

# ==================================================================================================
# Ventana Principal de la Aplicacion: Cronos
# ==================================================================================================
"""
Descripción del módulo o sección principal

Author: Geran
Date: 2026-11-09
Version: 1.0

"""


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        aplicacion = QApplication.instance()
        self.persistencia_dialogos = PersistenciaGeometriaDialogos(self)
        if aplicacion is not None:
            aplicacion.installEventFilter(self.persistencia_dialogos)

        self.setWindowTitle("Cronos -- Organiza tus actividades de la Facu !!!!")
        self.resize(900, 600)

        self.tab_principal = TabPrincipal()
        self.setCentralWidget(self.tab_principal)

        self.dock_menu = DockMenu(self.tab_principal)
        self.dock_menu.solicitar_edicion_evento.connect(self._editar_evento_desde_calendario)
        self.dock_menu.solicitar_agregar_evento.connect(self._agregar_evento_desde_calendario)
        self.dock_menu.solicitar_abrir_sitio.connect(self._abrir_sitio_web)
        self.dock_menu.solicitar_abrir_actividad.connect(
            self._abrir_actividad_desde_vencimiento
        )
        self.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea, self.dock_menu)
        self._crear_menu_bar()
        self._crear_barra_herramientas()
        self.statusBar().setObjectName("StatusBarPrincipal")
        self.statusBar().showMessage("Listo")

        # Configuramos la variable "self.setting"
        # --------------------------------------------------
        self.setting: QSettings | None = None

        if CONFIG_CRONO is not None:
            self.setting = QSettings(str(CONFIG_CRONO), QSettings.Format.IniFormat)
            geo = self.setting.value("MainWindow/geometria")
            if geo is not None:
                self.restoreGeometry(geo)

        self.tab_principal.currentChanged.connect(self._guardar_pestana_actual)
        self.tab_principal.currentChanged.connect(self._actualizar_barra_estado)
        self._restaurar_ultima_pestana()
        QTimer.singleShot(0, self._alertar_actividades_urgentes)

    def _crear_menu_bar(self):
        menus = (
            (
                "Inicio",
                (
                    ("Bienvenida", self.dock_menu.item_bienvenida),
                    ("Dashboard", self.dock_menu.item_dashboard),
                ),
            ),
            (
                "Académicos",
                (
                    ("Facultades", self.dock_menu.item_facultades),
                    ("Carreras", self.dock_menu.item_carreras),
                    ("Profesores", self.dock_menu.item_profesores),
                    ("Asignaturas", self.dock_menu.item_asiganturas),
                    ("Horas Semanales", self.dock_menu.item_horasemanales),
                    ("Prerrequisitos", self.dock_menu.item_prerequisitos),
                    ("Malla Curricular", self.dock_menu.item_malla_curricular),
                ),
            ),
            (
                "Calendarios",
                (
                    ("Calendario Académico", self.dock_menu.item_calendario_academico),
                    (
                        "Calendario Institucional",
                        self.dock_menu.item_calendario_institucional,
                    ),
                ),
            ),
            (
                "Estudiante",
                (
                    ("Dime quién eres", self.dock_menu.item_quien_eres),
                    ("Matriculación", self.dock_menu.item_matriculacion),
                    ("Inscripciones", self.dock_menu.item_inscripciones),
                    ("Tipos de actividades", self.dock_menu.item_tipos_actividades),
                    ("Actividades", self.dock_menu.item_actividades_estudiante),
                ),
            ),
            (
                "Archivos",
                (("Buscador de adjuntos", self.dock_menu.item_buscador_adjuntos),),
            ),
            (
                "Configuración",
                (
                    ("Sitios web", self.dock_menu.item_webs),
                    ("Duración extendida", self.dock_menu.item_duracion_extendida),
                    ("Colores del calendario", self.dock_menu.item_colores_calendario),
                    ("Organización de archivos", self.dock_menu.item_organizacion),
                    (
                        "Copias de seguridad y restauración",
                        self.dock_menu.item_copias_seguridad,
                    ),
                ),
            ),
        )
        for titulo, elementos in menus:
            menu = self.menuBar().addMenu(titulo)
            for etiqueta, elemento in elementos:
                accion = QAction(etiqueta, self)
                accion.setIcon(elemento.icon(0))
                accion.triggered.connect(
                    lambda _seleccionado=False, item=elemento: (
                        self.dock_menu.on_item_clicked(item, 0)
                    )
                )
                menu.addAction(accion)
            if titulo == "Inicio":
                for etiqueta, elemento in (
                    ("Agenda", self.dock_menu.item_agenda),
                    ("Calendario", self.dock_menu.item_calendario),
                ):
                    accion = QAction(etiqueta, self)
                    accion.triggered.connect(
                        lambda _seleccionado=False, item=elemento: (
                            self.dock_menu.on_item_clicked(item, 0)
                        )
                    )
                    self.menuBar().addAction(accion)

        menu_ver = self.menuBar().addMenu("Ver")
        accion_panel = self.dock_menu.toggleViewAction()
        accion_panel.setText("Panel de acciones")
        accion_panel.setIcon(obtener_icono("panel-left"))
        menu_ver.addAction(accion_panel)

    def _crear_barra_herramientas(self):
        self.barra_herramientas = QToolBar("Accesos rápidos", self)
        self.barra_herramientas.setObjectName("BarraHerramientasPrincipal")
        self.barra_herramientas.setMovable(False)
        self.barra_herramientas.setFloatable(False)
        self.barra_herramientas.setIconSize(QSize(22, 22))
        self.barra_herramientas.setToolButtonStyle(
            Qt.ToolButtonStyle.ToolButtonIconOnly
        )

        accesos = (
            ("Agenda", self.dock_menu.item_agenda),
            ("Calendario", self.dock_menu.item_calendario),
            ("Actividades", self.dock_menu.item_actividades_estudiante),
            ("Buscador de adjuntos", self.dock_menu.item_buscador_adjuntos),
            ("Dashboard", self.dock_menu.item_dashboard),
        )
        for etiqueta, elemento in accesos:
            accion = QAction(elemento.icon(0), etiqueta, self)
            accion.setToolTip(etiqueta)
            accion.setStatusTip(etiqueta)
            accion.triggered.connect(
                lambda _seleccionado=False, item=elemento: (
                    self.dock_menu.on_item_clicked(item, 0)
                )
            )
            self.barra_herramientas.addAction(accion)

        self.addToolBar(Qt.ToolBarArea.TopToolBarArea, self.barra_herramientas)

    def _abrir_actividad_desde_vencimiento(self, id_actividad: int):
        self.dock_menu.on_item_clicked(self.dock_menu.item_actividades_estudiante, 0)
        for indice in range(self.tab_principal.count()):
            if self.tab_principal.tabText(indice) != "Actividades":
                continue
            pagina = self.tab_principal.widget(indice)
            if isinstance(pagina, Actividades):
                pagina.editar_por_id(id_actividad)
                return

        LOGGER.error(
            "No se pudo abrir la actividad por vencer %s desde el Dashboard",
            id_actividad,
        )
        QMessageBox.warning(
            self,
            "Actividad no disponible",
            "No se pudo abrir la actividad seleccionada.",
        )

    def _alertar_actividades_urgentes(self):
        if self.setting is None:
            return

        hoy = QDate.currentDate()
        clave_aviso = "Alertas/ultima_fecha_vencimientos"
        fecha_hoy = hoy.toString(Qt.DateFormat.ISODate)
        if str(self.setting.value(clave_aviso, "")) == fecha_hoy:
            return

        actividades = cargar_actividades_por_vencer(
            obtener_conexion(),
            hoy,
            dias_anticipacion=3,
        )
        if actividades is None or not actividades:
            return

        self.setting.setValue(clave_aviso, fecha_hoy)
        self.setting.sync()
        if self.setting.status() != QSettings.Status.NoError:
            LOGGER.error(
                "No se pudo guardar la fecha del aviso de vencimientos: %s",
                self.setting.status().name,
            )

        dialogo = QMessageBox(self)
        dialogo.setIcon(QMessageBox.Icon.Warning)
        dialogo.setWindowTitle("Actividades por vencer")
        cantidad = len(actividades)
        if cantidad == 1:
            dialogo.setText(
                "Tienes 1 actividad vencida o con vencimiento dentro de los "
                "próximos 3 días."
            )
        else:
            dialogo.setText(
                f"Tienes {cantidad} actividades vencidas o con vencimiento "
                "dentro de los próximos 3 días."
            )
        detalles = [
            describir_vencimiento(actividad, hoy)
            for actividad in actividades[:5]
        ]
        if cantidad > len(detalles):
            detalles.append(f"Y {cantidad - len(detalles)} actividades más.")
        dialogo.setInformativeText("\n".join(detalles))
        boton_dashboard = dialogo.addButton(
            "Ver Dashboard",
            QMessageBox.ButtonRole.AcceptRole,
        )
        dialogo.addButton(QMessageBox.StandardButton.Close)
        dialogo.buttonClicked.connect(
            lambda boton: self.dock_menu.on_item_clicked(
                self.dock_menu.item_dashboard,
                0,
            )
            if boton is boton_dashboard
            else None
        )
        dialogo.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        dialogo.setModal(False)
        self._dialogo_vencimientos = dialogo
        dialogo.show()

    def _actualizar_barra_estado(self, indice: int):
        titulo = self.tab_principal.tabText(indice) if indice >= 0 else ""
        self.statusBar().showMessage(f"Sección: {titulo}" if titulo else "Listo")

    def _guardar_pestana_actual(self, indice: int):
        if self.setting is None:
            return

        titulo = self.tab_principal.tabText(indice) if indice >= 0 else ""
        self.setting.setValue("MainWindow/ultima_pestana", titulo)

    def _restaurar_ultima_pestana(self):
        titulo = (
            str(self.setting.value("MainWindow/ultima_pestana", ""))
            if self.setting is not None
            else ""
        )
        items = {
            "Bienvenida": self.dock_menu.item_bienvenida,
            "Dashboard": self.dock_menu.item_dashboard,
            "Calendario": self.dock_menu.item_calendario,
            "Agenda": self.dock_menu.item_agenda,
            "Facultades": self.dock_menu.item_facultades,
            "Carreras": self.dock_menu.item_carreras,
            "Profesores": self.dock_menu.item_profesores,
            "Asignaturas": self.dock_menu.item_asiganturas,
            "Horas Semanales": self.dock_menu.item_horasemanales,
            "Prerrequisitos": self.dock_menu.item_prerequisitos,
            "Malla Curricular": self.dock_menu.item_malla_curricular,
            "Matriculación": self.dock_menu.item_matriculacion,
            "Inscripciones": self.dock_menu.item_inscripciones,
            "Tipos de actividades": self.dock_menu.item_tipos_actividades,
            "Actividades": self.dock_menu.item_actividades_estudiante,
            "Calendario Académico": self.dock_menu.item_calendario_academico,
            "Calendario Institucional": self.dock_menu.item_calendario_institucional,
            "Buscador de adjuntos": self.dock_menu.item_buscador_adjuntos,
        }
        if not titulo:
            self.dock_menu.on_item_clicked(self.dock_menu.item_bienvenida, 0)
            return

        item = items.get(titulo)
        if item is None:
            LOGGER.warning("No se pudo restaurar la pestaña guardada: %s", titulo)
            if self.setting is not None:
                self.setting.remove("MainWindow/ultima_pestana")
            item = self.dock_menu.item_bienvenida

        self.dock_menu.on_item_clicked(item, 0)

    def _pagina_de_gestion_eventos(self, fuente: str):
        destinos = {
            "institucional": (
                self.dock_menu.item_calendario_institucional,
                "Calendario Institucional",
            ),
            "academico": (
                self.dock_menu.item_calendario_academico,
                "Calendario Académico",
            ),
            "actividad": (
                self.dock_menu.item_actividades_estudiante,
                "Actividades",
            ),
        }
        destino = destinos.get(fuente)
        if destino is None:
            LOGGER.error("Fuente de evento desconocida: %s", fuente)
            return None

        item, titulo = destino
        self.dock_menu.on_item_clicked(item, 0)
        for indice in range(self.tab_principal.count()):
            if self.tab_principal.tabText(indice) == titulo:
                return self.tab_principal.widget(indice)
        return None

    def _editar_evento_desde_calendario(self, fuente: str, id_evento: int):
        pagina = self._pagina_de_gestion_eventos(fuente)
        if pagina is None:
            return
        editar_por_id = getattr(pagina, "editar_por_id", None)
        if editar_por_id is None:
            LOGGER.error("La página de gestión no permite editar eventos: %s", fuente)
            return
        editar_por_id(id_evento)

    def _agregar_evento_desde_calendario(self, fuente: str):
        pagina = self._pagina_de_gestion_eventos(fuente)
        if pagina is None:
            return
        agregar = getattr(pagina, "on_dialogo_agregar", None)
        if agregar is None:
            LOGGER.error("La página de gestión no permite agregar eventos: %s", fuente)
            return
        agregar()

    def _abrir_sitio_web(self, sigla: str, nombre: str, valor_url: str):
        url = normalizar_url_sitio(valor_url)
        if url is None:
            mensaje = f"La URL configurada para «{nombre}» no es válida."
            LOGGER.warning(mensaje)
            QMessageBox.warning(self, "URL no válida", mensaje)
            return

        if not webbrowser.open(url.toString(), new=2):
            mensaje = f"No se pudo abrir «{nombre}» en el navegador predeterminado."
            LOGGER.error("No se pudo abrir el sitio %s/%s", sigla, nombre)
            QMessageBox.warning(self, "Error al abrir el sitio", mensaje)

    def closeEvent(self, event: QCloseEvent) -> None:
        if self.setting is not None:
            self._guardar_pestana_actual(self.tab_principal.currentIndex())
            self.setting.setValue("MainWindow/geometria", self.saveGeometry())
            self.setting.sync()
        return super().closeEvent(event)


class TabPrincipal(QTabWidget):
    def __init__(self):
        super().__init__()
        self.setTabsClosable(True)
        self.setTabPosition(QTabWidget.TabPosition.South)
        self.setMovable(True)
        self.tabCloseRequested.connect(self._cerrar_pestana)

    def _cerrar_pestana(self, indice: int):
        pagina = self.widget(indice)
        self.removeTab(indice)
        if pagina is not None:
            pagina.deleteLater()


class DockMenu(QDockWidget):
    solicitar_edicion_evento = Signal(str, int)
    solicitar_agregar_evento = Signal(str)
    solicitar_abrir_sitio = Signal(str, str, str)
    solicitar_abrir_actividad = Signal(int)

    def __init__(self, tab_principal: TabPrincipal):
        super().__init__()

        self.tab_principal = tab_principal
        self.setWindowTitle("Menu Principal")
        self.setObjectName("DockMenu")
        # widget que contendra el menu
        self.widget_principal = QWidget()

        self._cargar_menu()

    @staticmethod
    def _configurar_item_menu(
        item: QTreeWidgetItem,
        etiqueta: str,
        nombre_icono: str,
    ):
        item.setText(0, etiqueta)
        item.setText(1, "--")
        item.setTextAlignment(
            1,
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
        )
        item.setIcon(0, obtener_icono(nombre_icono))

    def _cargar_menu(self):

        layout_v = QVBoxLayout()
        self.widget_principal.setLayout(layout_v)

        self.tree_menu = QTreeWidget()
        self.tree_menu.setColumnCount(2)
        self.tree_menu.setHeaderLabels(["Panel de Acciones", "Registros"])
        self.tree_menu.setIconSize(QSize(18, 18))
        layout_v.addWidget(self.tree_menu)

        # Incio
        # --------------------------------------------------
        self.item_inicio = QTreeWidgetItem()
        self._configurar_item_menu(self.item_inicio, "Inicio", "house")
        self.tree_menu.addTopLevelItem(self.item_inicio)

        self.item_bienvenida = QTreeWidgetItem()
        self._configurar_item_menu(self.item_bienvenida, "Bienvenida", "hand")
        self.item_bienvenida.setToolTip(0, "Abre el panel de bienvenida de Cronos")
        self.item_bienvenida.setData(
            0,
            Qt.ItemDataRole.UserRole,
            {"name": "bienvenida"},
        )
        self.item_inicio.addChild(self.item_bienvenida)

        self.item_dashboard = QTreeWidgetItem()
        self._configurar_item_menu(self.item_dashboard, "Dashboard", "layout-dashboard")
        self.item_dashboard.setData(0, Qt.ItemDataRole.UserRole, {'name': 'dashboard'})
        self.item_inicio.addChild(self.item_dashboard)

        self.item_calendario = QTreeWidgetItem()
        self._configurar_item_menu(self.item_calendario, "Calendario", "calendar-days")
        self.item_calendario.setData(0, Qt.ItemDataRole.UserRole, {'name': 'calendario'})
        self.item_inicio.addChild(self.item_calendario)

        self.item_agenda = QTreeWidgetItem()
        self._configurar_item_menu(self.item_agenda, "Agenda", "calendar-range")
        self.item_agenda.setToolTip(0, "Abre la agenda")
        self.item_agenda.setData(0, Qt.ItemDataRole.UserRole, {'name': 'agenda'})
        self.item_inicio.addChild(self.item_agenda)

        # espandimos
        self.item_inicio.setExpanded(True)

        # Academicos
        # --------------------------------------------------

        self.item_academicos = QTreeWidgetItem()
        self._configurar_item_menu(self.item_academicos, "Académicos", "graduation-cap")
        self.item_academicos.setToolTip(0, "Accede a las funciones academicas")
        self.tree_menu.addTopLevelItem(self.item_academicos)

        # Item falsatantes: Facultades, Carreras, Asignaturas, PreRequisitos, Malla Curricular
        self.item_facultades = QTreeWidgetItem()
        self._configurar_item_menu(self.item_facultades, "Facultades", "building")
        self.item_facultades.setToolTip(0, " Organiza las Facultades a las que vas !!!")
        self.item_facultades.setData(0, Qt.ItemDataRole.UserRole, {"name": "facultades"})
        self.item_academicos.addChild(self.item_facultades)

        self.item_carreras = QTreeWidgetItem()
        self._configurar_item_menu(self.item_carreras, "Carreras", "school")
        self.item_carreras.setToolTip(0, "Carga y administra las carreras que llevas")
        self.item_carreras.setData(0, Qt.ItemDataRole.UserRole, {"name": "carreras"})
        self.item_academicos.addChild(self.item_carreras)

        self.item_profesores = QTreeWidgetItem()
        self._configurar_item_menu(self.item_profesores, "Profesores", "users-round")
        self.item_profesores.setToolTip(0, "Carga y administra los profesores")
        self.item_profesores.setData(0, Qt.ItemDataRole.UserRole, {"name": "profesores"})
        self.item_academicos.addChild(self.item_profesores)

        self.item_asiganturas = QTreeWidgetItem()
        self._configurar_item_menu(self.item_asiganturas, "Asignaturas", "book-open")
        self.item_asiganturas.setToolTip(
            0, "Carga y administra las asignaturas de las carreras que llevas"
        )
        self.item_asiganturas.setData(0, Qt.ItemDataRole.UserRole, {"name": "asignaturas"})
        self.item_academicos.addChild(self.item_asiganturas)

        self.item_horasemanales = QTreeWidgetItem()
        self._configurar_item_menu(self.item_horasemanales, "Horas Semanales", "clock")
        self.item_horasemanales.setToolTip(
            0, "Carga y administra las Horas Semanales de asignaturas"
        )
        self.item_horasemanales.setData(0, Qt.ItemDataRole.UserRole, {"name": "horasemanales"})
        self.item_academicos.addChild(self.item_horasemanales)

        self.item_prerequisitos = QTreeWidgetItem()
        self._configurar_item_menu(self.item_prerequisitos, "Prerrequisitos", "list-checks")
        self.item_prerequisitos.setToolTip(
            0, "Carga y administra los prerequisitos de las asiganturas"
        )
        self.item_prerequisitos.setData(0, Qt.ItemDataRole.UserRole, {"name": "prerequisitos"})
        self.item_academicos.addChild(self.item_prerequisitos)

        self.item_malla_curricular = QTreeWidgetItem()
        self._configurar_item_menu(self.item_malla_curricular, "Malla Curricular", "network")
        self.item_malla_curricular.setToolTip(0, "Explora las mallas curriculares de las carreras")
        self.item_malla_curricular.setData(
            0,
            Qt.ItemDataRole.UserRole,
            {"name": "malla_curricular"},
        )
        self.item_academicos.addChild(self.item_malla_curricular)

        # Calendarios
        # --------------------------------------------------

        self.item_calendarios = QTreeWidgetItem()
        self._configurar_item_menu(self.item_calendarios, "Calendarios", "calendar-range")
        self.item_calendarios.setToolTip(0, "Consulta los calendarios académicos e institucionales")
        self.tree_menu.addTopLevelItem(self.item_calendarios)

        self.item_calendario_academico = QTreeWidgetItem()
        self._configurar_item_menu(
            self.item_calendario_academico,
            "Calendario Académico",
            "calendar-days",
        )
        self.item_calendario_academico.setData(
            0,
            Qt.ItemDataRole.UserRole,
            {"name": "calendario_academico"},
        )
        self.item_calendarios.addChild(self.item_calendario_academico)

        self.item_calendario_institucional = QTreeWidgetItem()
        self._configurar_item_menu(
            self.item_calendario_institucional,
            "Calendario Institucional",
            "building",
        )
        self.item_calendario_institucional.setData(
            0,
            Qt.ItemDataRole.UserRole,
            {"name": "calendario_institucional"},
        )
        self.item_calendarios.addChild(self.item_calendario_institucional)
        self.item_calendarios.setExpanded(True)

        # Estudiante
        # --------------------------------------------------

        self.item_estudiante = QTreeWidgetItem()
        self._configurar_item_menu(self.item_estudiante, "Estudiante", "user-round")
        self.tree_menu.addTopLevelItem(self.item_estudiante)

        self.item_quien_eres = QTreeWidgetItem()
        self._configurar_item_menu(self.item_quien_eres, "Dime quién eres", "user-round")
        self.item_quien_eres.setToolTip(0, "Selecciona el estudiante que usara la aplicacion")
        self.item_quien_eres.setData(0, Qt.ItemDataRole.UserRole, {"name": "quien_eres"})
        self.item_estudiante.addChild(self.item_quien_eres)

        self.item_matriculacion = QTreeWidgetItem()
        self._configurar_item_menu(self.item_matriculacion, "Matriculación", "clipboard-list")
        self.item_matriculacion.setToolTip(0, "Registra la matricula del estudiante en una carrera")
        self.item_matriculacion.setData(0, Qt.ItemDataRole.UserRole, {"name": "matriculacion"})
        self.item_estudiante.addChild(self.item_matriculacion)

        self.item_inscripciones = QTreeWidgetItem()
        self._configurar_item_menu(self.item_inscripciones, "Inscripciones", "list-checks")
        self.item_inscripciones.setToolTip(0, "Administra las inscripciones del estudiante")
        self.item_inscripciones.setData(0, Qt.ItemDataRole.UserRole, {"name": "inscripciones"})
        self.item_estudiante.addChild(self.item_inscripciones)

        self.item_tipos_actividades = QTreeWidgetItem()
        self._configurar_item_menu(
            self.item_tipos_actividades,
            "Tipos de actividades",
            "tags",
        )
        self.item_tipos_actividades.setToolTip(0, "Administra los tipos de actividades academicas")
        self.item_tipos_actividades.setData(
            0,
            Qt.ItemDataRole.UserRole,
            {"name": "tipos_actividades"},
        )
        self.item_estudiante.addChild(self.item_tipos_actividades)

        self.item_actividades_estudiante = QTreeWidgetItem()
        self._configurar_item_menu(self.item_actividades_estudiante, "Actividades", "list-todo")
        self.item_actividades_estudiante.setToolTip(
            0,
            "Administra las actividades asociadas al estudiante",
        )
        self.item_actividades_estudiante.setData(
            0,
            Qt.ItemDataRole.UserRole,
            {"name": "actividades_estudiante"},
        )
        self.item_estudiante.addChild(self.item_actividades_estudiante)
        self.item_estudiante.setExpanded(True)

        self.item_archivos = QTreeWidgetItem()
        self._configurar_item_menu(self.item_archivos, "Archivos", "folder-open")
        self.tree_menu.addTopLevelItem(self.item_archivos)

        self.item_buscador_adjuntos = QTreeWidgetItem()
        self._configurar_item_menu(
            self.item_buscador_adjuntos,
            "Buscador de adjuntos",
            "file-search",
        )
        self.item_buscador_adjuntos.setToolTip(
            0,
            "Busca y administra archivos asociados a actividades",
        )
        self.item_buscador_adjuntos.setData(
            0,
            Qt.ItemDataRole.UserRole,
            {"name": "buscador_adjuntos"},
        )
        self.item_archivos.addChild(self.item_buscador_adjuntos)
        self.item_archivos.setExpanded(True)

        # Configuraciones
        # --------------------------------------------------
        self.item_configuraciones = QTreeWidgetItem()
        self._configurar_item_menu(self.item_configuraciones, "Configuraciones", "settings")
        self.tree_menu.addTopLevelItem(self.item_configuraciones)

        self.item_webs = QTreeWidgetItem()
        self._configurar_item_menu(self.item_webs, "Sitios web", "globe")
        self.item_webs.setData(0, Qt.ItemDataRole.UserRole, {"name": "webs"})
        self.item_webs.setToolTip(0, "Agregar sitios webs que quieras mostrar de la facultad")
        self.item_configuraciones.addChild(self.item_webs)

        self.item_duracion_extendida = QTreeWidgetItem()
        self._configurar_item_menu(
            self.item_duracion_extendida,
            "Duración extendida",
            "timer",
        )
        self.item_duracion_extendida.setData(
            0,
            Qt.ItemDataRole.UserRole,
            {"name": "duracion_extendida"},
        )
        self.item_configuraciones.addChild(self.item_duracion_extendida)

        self.item_colores_calendario = QTreeWidgetItem()
        self._configurar_item_menu(
            self.item_colores_calendario,
            "Colores del calendario",
            "palette",
        )
        self.item_colores_calendario.setData(
            0,
            Qt.ItemDataRole.UserRole,
            {"name": "colores_calendario"},
        )
        self.item_colores_calendario.setToolTip(
            0,
            "Personaliza los colores de los eventos del calendario",
        )
        self.item_configuraciones.addChild(self.item_colores_calendario)

        self.item_organizacion = QTreeWidgetItem()
        self._configurar_item_menu(
            self.item_organizacion,
            "Organización de archivos",
            "folder-tree",
        )
        self.item_organizacion.setData(
            0,
            Qt.ItemDataRole.UserRole,
            {"name": "organizacion_archivo"},
        )
        self.item_configuraciones.addChild(self.item_organizacion)

        self.item_copias_seguridad = QTreeWidgetItem()
        self._configurar_item_menu(
            self.item_copias_seguridad,
            "Copias de seguridad y restauración",
            "database-backup",
        )
        self.item_copias_seguridad.setData(
            0,
            Qt.ItemDataRole.UserRole,
            {"name": "copias_seguridad"},
        )
        self.item_copias_seguridad.setToolTip(
            0,
            "Crea y restaura copias de seguridad de Cronos",
        )
        self.item_configuraciones.addChild(self.item_copias_seguridad)

        font_tree_menu = QFont()
        font_tree_menu.setPointSize(10)
        self.tree_menu.setFont(font_tree_menu)
        self.tree_menu.resizeColumnToContents(0)
        self._actualizar_contadores()
        self.tree_menu.resizeColumnToContents(1)

        # ┌────────────────────────────────────────────────────────────┐
        # │ Conexion con los eventos
        # └────────────────────────────────────────────────────────────┘

        self.tree_menu.itemClicked.connect(self.on_item_clicked)

        self.setWidget(self.widget_principal)

    def _actualizar_contadores(self):
        conexion = obtener_conexion()
        if conexion is None:
            return

        consulta = QSqlQuery(db=conexion)
        if not consulta.exec(
            """
            SELECT
                (SELECT COUNT(*) FROM Facultad) AS facultades,
                (SELECT COUNT(*) FROM Carrera) AS carreras,
                (SELECT COUNT(*) FROM Profesor) AS profesores,
                (SELECT COUNT(*) FROM Asignatura) AS asignaturas,
                (SELECT COUNT(*) FROM HorasSemanales) AS horas_semanales,
                (SELECT COUNT(*) FROM Prerequisito) AS prerequisitos,
                (SELECT COUNT(*) FROM Malla_Curricular) AS malla_curricular,
                (SELECT COUNT(*) FROM Calendario_Academico) AS calendario_academico,
                (SELECT COUNT(*) FROM Calendario_Institucional) AS calendario_institucional,
                (SELECT COUNT(*) FROM Estudiante) AS estudiante,
                (SELECT COUNT(*) FROM Matricula) AS matriculacion,
                (SELECT COUNT(*) FROM Inscripcion) AS inscripciones,
                (SELECT COUNT(*) FROM TipoActividad) AS tipos_actividades,
                (SELECT COUNT(*) FROM Actividad) AS actividades,
                (SELECT COUNT(*) FROM ArchivoAdjunto) AS adjuntos
            """
        ):
            LOGGER.error(
                "No se pudieron actualizar los contadores del panel: %s",
                consulta.lastError().text(),
            )
            return
        if not consulta.next():
            LOGGER.error("La consulta de contadores no devolvió resultados.")
            return

        elementos = (
            (self.item_facultades, "facultades"),
            (self.item_carreras, "carreras"),
            (self.item_profesores, "profesores"),
            (self.item_asiganturas, "asignaturas"),
            (self.item_horasemanales, "horas_semanales"),
            (self.item_prerequisitos, "prerequisitos"),
            (self.item_malla_curricular, "malla_curricular"),
            (self.item_calendario_academico, "calendario_academico"),
            (self.item_calendario_institucional, "calendario_institucional"),
            (self.item_quien_eres, "estudiante"),
            (self.item_matriculacion, "matriculacion"),
            (self.item_inscripciones, "inscripciones"),
            (self.item_tipos_actividades, "tipos_actividades"),
            (self.item_actividades_estudiante, "actividades"),
            (self.item_buscador_adjuntos, "adjuntos"),
        )
        for item, columna in elementos:
            item.setText(1, str(consulta.value(columna)))

    # ┌────────────────────────────────────────────────────────────┐
    # │ Eventos
    # └────────────────────────────────────────────────────────────┘

    def on_item_clicked(self, item: QTreeWidgetItem, column: int):
        self._actualizar_contadores()
        datos = item.data(0, Qt.ItemDataRole.UserRole)  # datos esta en forma de diccionario
        # print(f"Clic en '{item.text(0)}' col={column} datos={datos}")

        if datos is None:
            return

        if datos['name'] == "facultades":
            if not self._existe_tab(widget=self.tab_principal, titulo="Facultades"):
                tab_facultad = Facultades()
                self._agregar_tab(tab_facultad, "Facultades")
        elif datos['name'] == "carreras":
            if not self._existe_tab(widget=self.tab_principal, titulo="Carreras"):
                tab_facultad = Carreras()
                self._agregar_tab(tab_facultad, "Carreras")
        elif datos['name'] == "profesores":
            if not self._existe_tab(widget=self.tab_principal, titulo="Profesores"):
                tab_profesores = Profesores()
                self._agregar_tab(tab_profesores, "Profesores")
        elif datos['name'] == "asignaturas":
            if not self._existe_tab(widget=self.tab_principal, titulo="Asignaturas"):
                tab_asignaturas = Asignaturas()
                self._agregar_tab(tab_asignaturas, "Asignaturas")
        elif datos['name'] == "horasemanales":
            if not self._existe_tab(widget=self.tab_principal, titulo="Horas Semanales"):
                tab_horas = HorasSemanales()
                self._agregar_tab(tab_horas, "Horas Semanales")
        elif datos['name'] == "prerequisitos":
            if not self._existe_tab(widget=self.tab_principal, titulo="Prerrequisitos"):
                tab_prerequisitos = Prerequisitos()
                self._agregar_tab(tab_prerequisitos, "Prerrequisitos")
        elif datos['name'] == "malla_curricular":
            if not self._existe_tab(widget=self.tab_principal, titulo="Malla Curricular"):
                tab_malla = MallaCurricular()
                self._agregar_tab(tab_malla, "Malla Curricular")
        elif datos['name'] == "matriculacion":
            if not self._existe_tab(widget=self.tab_principal, titulo="Matriculación"):
                tab_matriculacion = Matriculacion()
                self._agregar_tab(tab_matriculacion, "Matriculación")
        elif datos['name'] == "inscripciones":
            if not self._existe_tab(widget=self.tab_principal, titulo="Inscripciones"):
                tab_inscripciones = Inscripciones()
                self._agregar_tab(tab_inscripciones, "Inscripciones")
        elif datos['name'] == "tipos_actividades":
            if not self._existe_tab(widget=self.tab_principal, titulo="Tipos de actividades"):
                tab_tipos_actividades = TiposActividades()
                self._agregar_tab(tab_tipos_actividades, "Tipos de actividades")
        elif datos['name'] == "actividades_estudiante":
            if not self._existe_tab(widget=self.tab_principal, titulo="Actividades"):
                tab_actividades = Actividades()
                self._agregar_tab(tab_actividades, "Actividades")
        elif datos['name'] == "calendario_academico":
            if not self._existe_tab(
                widget=self.tab_principal,
                titulo="Calendario Académico",
            ):
                tab_calendario = CalendarioAcademico()
                self._agregar_tab(tab_calendario, "Calendario Académico")
        elif datos['name'] == "calendario_institucional":
            if not self._existe_tab(
                widget=self.tab_principal,
                titulo="Calendario Institucional",
            ):
                tab_calendario = CalendarioInstitucional()
                self._agregar_tab(tab_calendario, "Calendario Institucional")
        elif datos['name'] == "buscador_adjuntos":
            conexion = obtener_conexion()
            if conexion is None:
                QMessageBox.warning(
                    self,
                    "Error",
                    "No se pudo acceder a la base de datos del estudiante.",
                )
                return
            if not self._existe_tab(
                widget=self.tab_principal,
                titulo="Buscador de adjuntos",
            ):
                self._agregar_tab(
                    BuscadorAdjuntos(conexion),
                    "Buscador de adjuntos",
                )
        elif datos['name'] == "calendario":
            conexion = obtener_conexion()
            if conexion is None:
                QMessageBox.warning(
                    self,
                    "Error",
                    "No se pudo acceder a la base de datos del estudiante.",
                )
                return
            if not self._existe_tab(
                widget=self.tab_principal,
                titulo="Calendario",
            ):
                calendario = Calendario(conexion)
                calendario.solicitar_edicion.connect(self.solicitar_edicion_evento.emit)
                calendario.solicitar_agregar.connect(self.solicitar_agregar_evento.emit)
                self._agregar_tab(calendario, "Calendario")
        elif datos['name'] == "agenda":
            conexion = obtener_conexion()
            if conexion is None:
                QMessageBox.warning(
                    self,
                    "Error",
                    "No se pudo acceder a la base de datos del estudiante.",
                )
                return
            if not self._existe_tab(
                widget=self.tab_principal,
                titulo="Agenda",
            ):
                self._agregar_tab(Agenda(conexion), "Agenda")
        elif datos['name'] == "quien_eres":
            conexion = obtener_conexion()
            if conexion is None:
                QMessageBox.warning(
                    self,
                    "Error",
                    "No se pudo acceder a la base de datos del estudiante.",
                )
                return

            self.dialogo_estudiante = DialogoEstudiante(conexion, self)
            if self.dialogo_estudiante.carga_valida:
                self.dialogo_estudiante.exec()
        elif datos['name'] == "organizacion_archivo":
            self.dialog_organizacion = DialogoOrganizacionArchivos(self)
            self.dialog_organizacion.exec()
        elif datos['name'] == "copias_seguridad":
            DialogoCopiasSeguridad(self).exec()
        elif datos['name'] == "webs":
            self.dialogo_webs = SitiosWebs()
            self.dialogo_webs.solicitar_abrir_sitio.connect(
                self.solicitar_abrir_sitio.emit
            )
            self.dialogo_webs.setWindowModality(Qt.WindowModality.ApplicationModal)
            self.dialogo_webs.show()
        elif datos['name'] == "duracion_extendida":
            self.dialogo_duracion_extendida = DialogoDuracionExtendida(self)
            self.dialogo_duracion_extendida.exec()
        elif datos['name'] == "colores_calendario":
            dialogo = DialogoColoresCalendario(self)
            if dialogo.exec() == QDialog.DialogCode.Accepted:
                for indice in range(self.tab_principal.count()):
                    pagina = self.tab_principal.widget(indice)
                    if isinstance(pagina, (Calendario, Agenda)):
                        pagina.actualizar_colores()
        elif datos['name'] == "bienvenida":
            if not self._existe_tab(
                widget=self.tab_principal,
                titulo="Bienvenida",
            ):
                panel_bienvenida = PanelBienvenida()
                panel_bienvenida.solicitar_seleccion_estudiante.connect(
                    lambda: self.on_item_clicked(self.item_quien_eres, 0)
                )
                panel_bienvenida.solicitar_organizacion_archivos.connect(
                    lambda: self.on_item_clicked(self.item_organizacion, 0)
                )
                self._agregar_tab(panel_bienvenida, "Bienvenida")
        elif datos['name'] == 'dashboard':
            if not self._existe_tab(widget=self.tab_principal, titulo="Dashboard"):
                tab_dashboard = Dashboard()
                tab_dashboard.solicitar_abrir_actividad.connect(
                    self.solicitar_abrir_actividad.emit
                )
                self._agregar_tab(widget=tab_dashboard, titulo="Dashboard")

    # ┌──────────────────────────────────────────────────┐
    # │ Metodos Privados
    # └──────────────────────────────────────────────────┘

    def _agregar_tab(self, widget: QWidget, titulo: str):
        indice = self.tab_principal.addTab(widget, titulo)
        self.tab_principal.setCurrentIndex(indice)

    def _existe_tab(self, widget: QTabWidget, titulo: str) -> bool:
        for i in range(widget.count()):
            if widget.tabText(i) == titulo:
                widget.setCurrentIndex(i)
                return True
        return False


# ┌──────────────────────────────────────────────────┐
# │ Dialogos
# └──────────────────────────────────────────────────┘


class DialogoOrganizacionArchivos(QDialog):
    def __init__(self, parent: QWidget | None):
        super().__init__(parent)
        self.setWindowTitle("Organizacion de Archivos")
        self.setting = (
            QSettings(str(CONFIG_CRONO), QSettings.Format.IniFormat)
            if CONFIG_CRONO is not None
            else None
        )

        # cargamos los widgets
        self._crear_widgets()

    def _crear_widgets(self):
        # Layouts
        # --------------------------------------------------
        layout_main = QVBoxLayout()
        layout_campos = QHBoxLayout()
        layout_main.addLayout(layout_campos)
        layout_info = QVBoxLayout()
        layout_main.addLayout(layout_info)

        # Widgets
        # --------------------------------------------------

        self.line_ruta = QLineEdit()
        self.line_ruta.setPlaceholderText("Selecciona la ubicacion")
        if self.setting is not None:
            ruta_guardada = self.setting.value("Organizacion/ruta", "")
            self.line_ruta.setText(str(ruta_guardada))
        layout_campos.addWidget(self.line_ruta, stretch=1)

        self.push_buscar = QPushButton("Buscar")
        self.push_buscar.setIcon(obtener_icono("search"))
        self.push_buscar.clicked.connect(self._on_buscar)
        layout_campos.addWidget(self.push_buscar, stretch=0)

        info: str = """
        <h4>Carpeta base para los archivos adjuntos</h4>
        <p>Selecciona una carpeta existente donde Cronos guardará los archivos que
        agregues a tus actividades. Al adjuntar un archivo, podrás elegir si quieres
        copiarlo o moverlo desde su ubicación actual.</p>
        <h4>Cómo se organiza</h4>
        <p>Cronos crea automáticamente subcarpetas según la carrera, el año, el
        período, la asignatura, el tipo de actividad y la actividad.</p>
        <p><b>Ejemplo:</b><br>
        <code>Adjuntos/&lt;Carrera&gt; - &lt;Plan&gt;/&lt;Año&gt;/&lt;Período&gt;/
        &lt;Código&gt; - &lt;Asignatura&gt; - &lt;Sección&gt;/
        &lt;Siglas&gt; - &lt;Tipo&gt;/&lt;Actividad&gt;/archivo.pdf</code></p>
        <h4>Antes de cambiar la carpeta</h4>
        <p>Cambiar esta ruta no traslada los archivos existentes. Para conservar el
        acceso a ellos, haz primero una copia de seguridad que incluya los adjuntos,
        o copia todo el contenido de la carpeta actual a la nueva manteniendo la
        estructura de subcarpetas. No borres la carpeta anterior hasta comprobar
        que puedes abrir los adjuntos desde Cronos.</p>
        """

        text_info = QTextEdit()
        text_info.setText(info)
        text_info.setEnabled(False)
        layout_info.addWidget(text_info)

        botones = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        botones.accepted.connect(self._guardar)
        botones.rejected.connect(self.reject)

        layout_main.addWidget(botones)

        self.setLayout(layout_main)

    def _guardar(self):
        # obtenemos la ruta seleccionada por el usuario
        ruta = self.line_ruta.text()

        # verificamos que setting no sea none
        if self.setting is None:
            mensaje = "No está configurado el archivo de configuraciones."
            LOGGER.error(mensaje)
            QMessageBox.warning(self, "Error", mensaje)
            return

        # verificamos que exista y sea un directorio
        if Path(ruta).exists() and Path(ruta).is_dir():
            self.setting.setValue("Organizacion/ruta", ruta)
            self.setting.sync()
            if self.setting.status() != QSettings.Status.NoError:
                mensaje = "No se pudo guardar la ruta de organizacion de archivos."
                LOGGER.error(mensaje)
                QMessageBox.warning(self, "Error", mensaje)
                return
        else:
            QMessageBox.warning(
                self, "Advertencia", "La ruta seleccionada no existe o no es un directorio"
            )
            return

        self.accept()

    def _on_buscar(self):
        ruta = QFileDialog.getExistingDirectory(
            self,
            "Seleccionar carpeta",
            obtener_directorio_inicial(
                CONFIG_CRONO,
                CLAVE_UBICACION_CARPETA_ORGANIZACION,
                self.line_ruta.text(),
            ),
            QFileDialog.Option.ShowDirsOnly | QFileDialog.Option.DontResolveSymlinks,
        )
        if ruta:
            guardar_ultima_ubicacion(
                CONFIG_CRONO,
                CLAVE_UBICACION_CARPETA_ORGANIZACION,
                ruta,
                es_directorio=True,
            )
            self.line_ruta.setText(f"{ruta}")


class DialogoDuracionExtendida(QDialog):
    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setWindowTitle("Duración extendida")
        self.setting = (
            QSettings(str(CONFIG_CRONO), QSettings.Format.IniFormat)
            if CONFIG_CRONO is not None
            else None
        )

        layout = QFormLayout(self)
        self.combo_carrera = QComboBox()
        layout.addRow("Carrera:", self.combo_carrera)

        self.spin_duracion = QSpinBox()
        self.spin_duracion.setRange(0, 2_147_483_647)
        self.spin_duracion.setSuffix(" años")
        layout.addRow("Años de duración extendida:", self.spin_duracion)

        botones = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        self.button_guardar = botones.button(QDialogButtonBox.StandardButton.Save)
        botones.accepted.connect(self._guardar)
        botones.rejected.connect(self.reject)
        layout.addRow(botones)

        self._cargar_carreras()
        self.combo_carrera.currentIndexChanged.connect(self._cargar_duracion)
        if self.combo_carrera.count():
            self._cargar_duracion()
        elif self.button_guardar is not None:
            self.button_guardar.setEnabled(False)

    def _guardar(self):
        if self.setting is None:
            mensaje = "No está configurado el archivo de configuraciones."
            LOGGER.error(mensaje)
            QMessageBox.warning(self, "Error", mensaje)
            return

        id_carrera = self.combo_carrera.currentData()
        if not isinstance(id_carrera, int):
            mensaje = "Seleccione una carrera para guardar la duración extendida."
            QMessageBox.warning(self, "Advertencia", mensaje)
            return

        clave = clave_duracion_extendida(id_carrera)
        self.setting.setValue(clave, self.spin_duracion.value())
        self.setting.sync()
        if self.setting.status() != QSettings.Status.NoError:
            mensaje = "No se pudo guardar la duración extendida en las configuraciones."
            LOGGER.error(mensaje)
            QMessageBox.warning(self, "Error", mensaje)
            return
        self.accept()

    def _cargar_carreras(self):
        conexion = obtener_conexion()
        if conexion is None:
            mensaje = "No se pudieron cargar las carreras: no hay conexión a la base de datos."
            LOGGER.error(mensaje)
            QMessageBox.warning(self, "Error", mensaje)
            return

        consulta = QSqlQuery(db=conexion)
        if not consulta.exec("SELECT id_carrera, codigo, nombre FROM Carrera ORDER BY codigo"):
            error = consulta.lastError().text()
            LOGGER.error("No se pudieron cargar las carreras: %s", error)
            QMessageBox.warning(
                self,
                "Error",
                f"No se pudieron cargar las carreras: {error}",
            )
            return

        while consulta.next():
            self.combo_carrera.addItem(
                f"{consulta.value('codigo')} - {consulta.value('nombre')}",
                userData=int(consulta.value("id_carrera")),
            )

        if self.combo_carrera.count() == 0:
            QMessageBox.information(
                self,
                "Sin carreras",
                "Registre una carrera antes de configurar su duración extendida.",
            )

    def _cargar_duracion(self, _indice: int = -1):
        id_carrera = self.combo_carrera.currentData()
        if self.setting is None or not isinstance(id_carrera, int):
            self.spin_duracion.setValue(0)
            return

        clave = clave_duracion_extendida(id_carrera)
        duracion = self.setting.value(clave, 0, type=int)
        if isinstance(duracion, int):
            self.spin_duracion.setValue(duracion)
        else:
            LOGGER.warning(
                "La duración extendida configurada para la carrera %s no es un entero",
                id_carrera,
            )
            self.spin_duracion.setValue(0)


class SitiosWebs(QWidget):
    solicitar_abrir_sitio = Signal(str, str, str)

    def __init__(self):
        super().__init__()
        self.setWindowTitle("Sitios Webs")
        self._sitio_editado: tuple[str, str] | None = None

        # cargamos el formulario
        self._crear_formulario()
        # cargamos en el combobox las facultades
        self._cargar_facultades()

    # ┌──────────────────────────────────────────────────┐
    # │ Eventos
    # └──────────────────────────────────────────────────┘

    def on_agregar(self):
        nombre_sitio = self.line_nombre_sitio.text().strip()
        url_sitio = normalizar_url_sitio(self.line_url_sitio.text())
        sigla = self._sigla_facultad_actual()
        if not nombre_sitio or sigla is None:
            QMessageBox.warning(
                self,
                "Datos incompletos",
                "Seleccione una facultad e indique el nombre del sitio.",
            )
            return
        if "/" in nombre_sitio or "\\" in nombre_sitio:
            QMessageBox.warning(
                self,
                "Nombre no válido",
                "El nombre del sitio no puede contener barras.",
            )
            return
        if url_sitio is None:
            QMessageBox.warning(
                self,
                "URL no válida",
                "Ingrese una URL completa que comience con http:// o https://.",
            )
            return

        setting = self._crear_configuracion()
        if setting is None:
            return
        setting.setValue(
            f"{sigla}/{nombre_sitio}",
            url_sitio.toString(),
        )
        if self._sitio_editado is not None and self._sitio_editado != (
            sigla,
            nombre_sitio,
        ):
            setting.remove(
                f"{self._sitio_editado[0]}/{self._sitio_editado[1]}"
            )
        setting.sync()
        if setting.status() != QSettings.Status.NoError:
            mensaje = f"No se pudo guardar el sitio web: {setting.status().name}"
            LOGGER.error(mensaje)
            QMessageBox.warning(self, "Error", mensaje)
            return
        self._sitio_editado = (sigla, nombre_sitio)
        self._cargar_lista()
        coincidencias = self.lista_sitios.findItems(
            nombre_sitio,
            Qt.MatchFlag.MatchExactly,
        )
        if coincidencias:
            self.lista_sitios.setCurrentItem(coincidencias[0])

    def change_combox(self, facultad):
        if len(facultad) > 0:
            self._sitio_editado = None
            self._cargar_lista()

    def double_click_lista(self, item: QListWidgetItem):
        if item is None:
            return
        sigla = self._sigla_facultad_actual()
        if sigla is None:
            return
        setting = self._crear_configuracion()
        if setting is None:
            return
        valor_url = setting.value(f"{sigla}/{item.text()}")
        if not isinstance(valor_url, str):
            LOGGER.warning(
                "No se encontró una URL válida para el sitio %s de %s",
                item.text(),
                sigla,
            )
            return
        self._sitio_editado = (sigla, item.text())
        self.line_nombre_sitio.setText(item.text())
        self.line_url_sitio.setText(valor_url)

    def click_remover(self):
        item = self.lista_sitios.currentItem()
        nombre = item.text() if item is not None else self.line_nombre_sitio.text().strip()
        sigla = self._sigla_facultad_actual()
        if not nombre or sigla is None:
            return
        setting = self._crear_configuracion()
        if setting is None:
            return
        setting.remove(f"{sigla}/{nombre}")
        setting.sync()
        if setting.status() != QSettings.Status.NoError:
            mensaje = f"No se pudo eliminar el sitio web: {setting.status().name}"
            LOGGER.error(mensaje)
            QMessageBox.warning(self, "Error", mensaje)
            return
        self._cargar_lista()
        self.line_nombre_sitio.setText("")
        self.line_url_sitio.setText("")
        self._sitio_editado = None
        self._sitio_editado = None

    def click_nuevo(self):
        self.line_nombre_sitio.setText("")
        self.line_url_sitio.setText("")
        self.lista_sitios.setCurrentRow(-1)
        self._sitio_editado = None

    def abrir_sitio_seleccionado(self):
        item = self.lista_sitios.currentItem()
        sigla = self._sigla_facultad_actual()
        if item is None or sigla is None:
            QMessageBox.information(
                self,
                "Seleccione un sitio",
                "Seleccione un sitio de la lista para abrirlo.",
            )
            return

        setting = self._crear_configuracion()
        if setting is None:
            return
        valor_url = setting.value(f"{sigla}/{item.text()}")
        url = normalizar_url_sitio(
            valor_url if isinstance(valor_url, str) else ""
        )
        if url is None:
            mensaje = f"La URL guardada para «{item.text()}» no es válida."
            LOGGER.warning(mensaje)
            QMessageBox.warning(self, "URL no válida", mensaje)
            return

        self.solicitar_abrir_sitio.emit(
            sigla,
            item.text(),
            url.toString(),
        )
        self.close()

    def _sigla_facultad_actual(self) -> str | None:
        datos = self.combo_facultades.currentData()
        if not isinstance(datos, dict):
            return None
        sigla = datos.get("sigla")
        if not isinstance(sigla, str) or not sigla.strip():
            return None
        return sigla.strip()

    def _crear_configuracion(self) -> QSettings | None:
        if CONFIG_CRONO is None:
            mensaje = "No está configurado el archivo de configuraciones."
            LOGGER.error(mensaje)
            QMessageBox.warning(self, "Error", mensaje)
            return None
        return QSettings(str(CONFIG_CRONO), QSettings.Format.IniFormat)

    # ┌──────────────────────────────────────────────────┐
    # │ Metodos
    # └──────────────────────────────────────────────────┘
    def _cargar_lista(self):
        self.lista_sitios.clear()
        sigla = self._sigla_facultad_actual()
        if sigla is None:
            return
        setting = self._crear_configuracion()
        if setting is None:
            return
        setting.beginGroup(sigla)
        claves = sorted(setting.childKeys(), key=str.casefold)
        setting.endGroup()
        for clave in claves:
            self.lista_sitios.addItem(clave)
        self._actualizar_boton_abrir()

    def _actualizar_boton_abrir(self, *_):
        self.button_abrir.setEnabled(self.lista_sitios.currentItem() is not None)

    def _cargar_facultades(self):
        conexion = obtener_conexion()
        if conexion is None:
            mensaje = "No se pudieron cargar facultades: no hay conexión a la base de datos."
            LOGGER.error(mensaje)
            QMessageBox.warning(self, "Error", mensaje)
            return

        query = QSqlQuery(db=conexion)
        if query.exec("SELECT nombre, siglas FROM Facultad ORDER BY siglas"):
            while query.next():
                sigla = query.value("siglas")
                nombre = query.value("nombre")
                self.combo_facultades.addItem(f"{sigla} - {nombre}", userData={"sigla": sigla})
        else:
            LOGGER.error("Error al realizar la consulta: %s", query.lastError().text())
            return

    # ┌──────────────────────────────────────────────────┐
    # │ Formulario
    # └──────────────────────────────────────────────────┘

    def _crear_formulario(self):
        # Layouts
        # --------------------------------------------------
        layout_main = QVBoxLayout()
        layout_grid = QGridLayout()
        layout_main.addLayout(layout_grid)
        layout_operaciones = QHBoxLayout()
        layout_main.addLayout(layout_operaciones)

        # Widgets
        # --------------------------------------------------
        label_facultades = QLabel("Facultades: ")
        layout_grid.addWidget(label_facultades, 0, 0)

        self.combo_facultades = QComboBox()
        self.combo_facultades.currentTextChanged.connect(self.change_combox)
        layout_grid.addWidget(self.combo_facultades, 1, 0)

        label_nombre_sitio = QLabel("Nombre del Sitio: ")
        layout_grid.addWidget(label_nombre_sitio, 2, 0)

        self.line_nombre_sitio = QLineEdit()
        self.line_nombre_sitio.setPlaceholderText(
            "Escribe el nombre del sitio: evento, notocias, ect"
        )
        layout_grid.addWidget(self.line_nombre_sitio, 3, 0)

        label_url = QLabel("URL del Sitio: ")
        layout_grid.addWidget(label_url, 4, 0)

        self.line_url_sitio = QLineEdit()
        self.line_url_sitio.setPlaceholderText("https://www.facen.una.py/evento/")
        layout_grid.addWidget(self.line_url_sitio, 5, 0)

        label_lista_sitios = QLabel("Lista Sitios: ")
        layout_grid.addWidget(label_lista_sitios, 6, 0)

        self.lista_sitios = QListWidget()
        self.lista_sitios.setToolTip("Doble click para cargar los datos")
        self.lista_sitios.itemDoubleClicked.connect(self.double_click_lista)
        self.lista_sitios.currentItemChanged.connect(self._actualizar_boton_abrir)
        layout_grid.addWidget(self.lista_sitios, 7, 0)

        layout_operaciones.addStretch()

        self.button_abrir = QPushButton("Abrir")
        self.button_abrir.setIcon(obtener_icono("external-link"))
        self.button_abrir.setObjectName("AbrirSitioWeb")
        self.button_abrir.setEnabled(False)
        self.button_abrir.clicked.connect(self.abrir_sitio_seleccionado)
        layout_operaciones.addWidget(self.button_abrir)

        self.button_agregar = QPushButton("Agregar")
        self.button_agregar.setIcon(obtener_icono("plus"))
        self.button_agregar.clicked.connect(self.on_agregar)
        layout_operaciones.addWidget(self.button_agregar)

        self.button_remover = QPushButton("Remover")
        self.button_remover.setIcon(obtener_icono("trash"))
        self.button_remover.clicked.connect(self.click_remover)
        layout_operaciones.addWidget(self.button_remover)

        self.button_nuevo = QPushButton("Nuevo")
        self.button_nuevo.setIcon(obtener_icono("file-plus"))
        self.button_nuevo.clicked.connect(self.click_nuevo)
        layout_operaciones.addWidget(self.button_nuevo)

        # Agregmos el layout principal
        self.setLayout(layout_main)
