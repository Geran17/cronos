import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QDate, QSettings, QSize, Qt, Signal
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication, QDialog, QLabel, QMessageBox, QWidget

from interfaz.pyside6 import copias_seguridad_dialogo
from interfaz.pyside6 import mainWindow
from interfaz.pyside6.actividades_por_vencer import ActividadPorVencer
from interfaz.pyside6.bienvenida import PanelBienvenida
from interfaz.pyside6.copias_seguridad_dialogo import DialogoCopiasSeguridad
from interfaz.pyside6.iconos import obtener_icono
from interfaz.pyside6.mainWindow import DockMenu, MainWindow, TabPrincipal


def _configurar_contadores_de_prueba(monkeypatch, valores=None):
    class ConsultaContadores:
        def __init__(self, db=None):
            self.db = db

        def exec(self, _consulta):
            return True

        def next(self):
            return True

        def value(self, columna):
            return (valores or {}).get(columna, 0)

    monkeypatch.setattr(mainWindow, "obtener_conexion", lambda: object())
    monkeypatch.setattr(mainWindow, "QSqlQuery", ConsultaContadores)


@pytest.fixture
def aplicacion(monkeypatch):
    monkeypatch.setattr(
        mainWindow,
        "cargar_actividades_por_vencer",
        lambda *_args, **_kwargs: [],
    )
    return QApplication.instance() or QApplication([])


def test_color_de_iconos_se_adapta_a_la_paleta(aplicacion):
    paleta_original = aplicacion.palette()
    paleta_clara = QPalette(paleta_original)
    paleta_clara.setColor(QPalette.ColorRole.Text, QColor("#17202a"))
    paleta_oscura = QPalette(paleta_original)
    paleta_oscura.setColor(QPalette.ColorRole.Text, QColor("#f5f7fa"))

    try:
        aplicacion.setPalette(paleta_clara)
        imagen_clara = obtener_icono("house").pixmap(QSize(24, 24)).toImage()
        aplicacion.setPalette(paleta_oscura)
        imagen_oscura = obtener_icono("house").pixmap(QSize(24, 24)).toImage()
    finally:
        aplicacion.setPalette(paleta_original)

    assert imagen_clara != imagen_oscura


def test_inclusion_de_adjuntos_en_respaldo_es_opcional(
    aplicacion,
    monkeypatch,
    tmp_path,
):
    ruta_adjuntos = tmp_path / "adjuntos"
    ruta_adjuntos.mkdir()
    ruta_configuracion = tmp_path / "crono.ini"
    configuracion = QSettings(
        str(ruta_configuracion),
        QSettings.Format.IniFormat,
    )
    configuracion.setValue("Organizacion/ruta", str(ruta_adjuntos))
    configuracion.sync()
    monkeypatch.setattr(copias_seguridad_dialogo, "CONFIG_CRONO", ruta_configuracion)

    dialogo = DialogoCopiasSeguridad()

    assert dialogo.check_incluir_adjuntos.isEnabled()
    assert not dialogo.check_incluir_adjuntos.isChecked()


def test_menu_calendarios_contiene_subitems(aplicacion):
    menu = DockMenu(TabPrincipal())

    assert menu.item_calendarios.text(0) == "Calendarios"
    assert menu.item_calendarios.childCount() == 2
    assert menu.item_calendario_academico.text(0) == "Calendario Académico"
    assert menu.item_calendario_institucional.text(0) == "Calendario Institucional"
    assert not menu.item_calendarios.icon(0).isNull()
    assert not menu.item_calendario_academico.icon(0).isNull()
    assert not menu.item_calendario_institucional.icon(0).isNull()
    assert menu.item_calendario_academico.data(
        0,
        Qt.ItemDataRole.UserRole,
    ) == {"name": "calendario_academico"}
    assert menu.item_calendario_institucional.data(
        0,
        Qt.ItemDataRole.UserRole,
    ) == {"name": "calendario_institucional"}


def test_panel_muestra_contadores_y_guion_sin_contador(
    aplicacion,
    monkeypatch,
):
    _configurar_contadores_de_prueba(
        monkeypatch,
        {"actividades": 20, "inscripciones": 2},
    )
    menu = DockMenu(TabPrincipal())

    assert menu.tree_menu.headerItem().text(1) == "Registros"
    assert menu.item_actividades_estudiante.text(1) == "20"
    assert menu.item_inscripciones.text(1) == "2"
    assert menu.item_agenda.text(1) == "--"
    assert menu.item_webs.text(1) == "--"


def test_subitem_calendario_academico_abre_una_pestana(aplicacion, monkeypatch):
    class VistaCalendario(QWidget):
        pass

    monkeypatch.setattr(mainWindow, "CalendarioAcademico", VistaCalendario)
    tabs = TabPrincipal()
    menu = DockMenu(tabs)

    menu.on_item_clicked(menu.item_calendario_academico, 0)
    menu.on_item_clicked(menu.item_calendario_academico, 0)

    assert tabs.count() == 1
    assert tabs.tabText(0) == "Calendario Académico"


def test_subitem_calendario_institucional_abre_una_pestana(aplicacion, monkeypatch):
    class VistaCalendario(QWidget):
        pass

    monkeypatch.setattr(mainWindow, "CalendarioInstitucional", VistaCalendario)
    tabs = TabPrincipal()
    menu = DockMenu(tabs)

    menu.on_item_clicked(menu.item_calendario_institucional, 0)
    menu.on_item_clicked(menu.item_calendario_institucional, 0)

    assert tabs.count() == 1
    assert tabs.tabText(0) == "Calendario Institucional"


def test_subitem_buscador_adjuntos_abre_una_pestana(aplicacion, monkeypatch):
    class Buscador(QWidget):
        def __init__(self, _conexion):
            super().__init__()

    monkeypatch.setattr(mainWindow, "BuscadorAdjuntos", Buscador)
    _configurar_contadores_de_prueba(monkeypatch)
    tabs = TabPrincipal()
    menu = DockMenu(tabs)

    menu.on_item_clicked(menu.item_buscador_adjuntos, 0)
    menu.on_item_clicked(menu.item_buscador_adjuntos, 0)

    assert tabs.count() == 1
    assert tabs.tabText(0) == "Buscador de adjuntos"


def test_subitem_calendario_abre_una_pestana(aplicacion, monkeypatch):
    class VistaCalendario(QWidget):
        solicitar_edicion = Signal(str, int)
        solicitar_agregar = Signal(str)

        def __init__(self, _conexion):
            super().__init__()

    monkeypatch.setattr(mainWindow, "Calendario", VistaCalendario)
    _configurar_contadores_de_prueba(monkeypatch)
    tabs = TabPrincipal()
    menu = DockMenu(tabs)

    menu.on_item_clicked(menu.item_calendario, 0)
    menu.on_item_clicked(menu.item_calendario, 0)

    assert tabs.count() == 1
    assert tabs.tabText(0) == "Calendario"


def test_subitem_agenda_abre_una_pestana(aplicacion, monkeypatch):
    class VistaAgenda(QWidget):
        def __init__(self, _conexion):
            super().__init__()
            QLabel("Agenda", self)

    monkeypatch.setattr(mainWindow, "Agenda", VistaAgenda)
    _configurar_contadores_de_prueba(monkeypatch)
    tabs = TabPrincipal()
    menu = DockMenu(tabs)

    menu.on_item_clicked(menu.item_agenda, 0)
    menu.on_item_clicked(menu.item_agenda, 0)

    assert tabs.count() == 1
    assert tabs.tabText(0) == "Agenda"
    assert [
        etiqueta.text()
        for etiqueta in tabs.widget(0).findChildren(QLabel)
    ] == ["Agenda"]


def test_subitem_bienvenida_abre_una_pestana(aplicacion, monkeypatch):
    class VistaBienvenida(QWidget):
        solicitar_seleccion_estudiante = Signal()
        solicitar_organizacion_archivos = Signal()

    monkeypatch.setattr(mainWindow, "PanelBienvenida", VistaBienvenida)
    tabs = TabPrincipal()
    menu = DockMenu(tabs)

    menu.on_item_clicked(menu.item_bienvenida, 0)
    menu.on_item_clicked(menu.item_bienvenida, 0)

    assert tabs.count() == 1
    assert tabs.tabText(0) == "Bienvenida"

    accesos = []
    monkeypatch.setattr(
        menu,
        "on_item_clicked",
        lambda item, columna: accesos.append(
            (item.data(0, Qt.ItemDataRole.UserRole), columna)
        ),
    )
    bienvenida = tabs.widget(0)
    bienvenida.solicitar_seleccion_estudiante.emit()
    bienvenida.solicitar_organizacion_archivos.emit()
    assert accesos == [
        ({"name": "quien_eres"}, 0),
        ({"name": "organizacion_archivo"}, 0),
    ]


def test_panel_bienvenida_incluye_instrucciones_y_accesos(aplicacion):
    panel = PanelBienvenida()
    textos = [etiqueta.text() for etiqueta in panel.findChildren(QLabel)]
    assert "Organización de archivos y adjuntos" in textos
    assert any("copiarlos para conservar los originales" in texto for texto in textos)

    accesos = []
    panel.solicitar_seleccion_estudiante.connect(
        lambda: accesos.append("estudiante")
    )
    panel.solicitar_organizacion_archivos.connect(
        lambda: accesos.append("archivos")
    )
    panel.boton_seleccionar_estudiante.click()
    panel.boton_organizacion_archivos.click()

    assert accesos == ["estudiante", "archivos"]


def test_ventana_principal_crea_menubar_y_statusbar(
    aplicacion,
    monkeypatch,
    tmp_path,
):
    monkeypatch.setattr(mainWindow, "CONFIG_CRONO", tmp_path / "crono.ini")
    ventana = MainWindow()

    acciones_barra = {
        accion.text(): accion
        for accion in ventana.menuBar().actions()
    }
    menus = {
        texto: accion.menu()
        for texto, accion in acciones_barra.items()
        if accion.menu() is not None
    }
    assert tuple(acciones_barra) == (
        "Inicio",
        "Agenda",
        "Calendario",
        "Académicos",
        "Calendarios",
        "Estudiante",
        "Archivos",
        "Configuración",
        "Ver",
    )
    assert ventana.barra_herramientas.toolButtonStyle() == (
        Qt.ToolButtonStyle.ToolButtonIconOnly
    )
    acciones_herramientas = {
        accion.text(): accion
        for accion in ventana.barra_herramientas.actions()
    }
    assert set(acciones_herramientas) == {
        "Agenda",
        "Calendario",
        "Actividades",
        "Buscador de adjuntos",
        "Dashboard",
    }
    assert all(
        not accion.icon().isNull()
        and accion.toolTip() == accion.text()
        for accion in acciones_herramientas.values()
    )
    assert not menus["Inicio"].actions()[0].icon().isNull()
    assert {
        accion.text()
        for accion in menus["Inicio"].actions()
    } == {"Bienvenida", "Dashboard"}
    assert {
        accion.text()
        for accion in menus["Configuración"].actions()
    } == {
        "Sitios web",
        "Duración extendida",
        "Colores del calendario",
        "Organización de archivos",
        "Copias de seguridad y restauración",
    }
    acciones_calendario = {
        accion.text(): accion
        for accion in menus["Calendarios"].actions()
    }
    assert set(acciones_calendario) == {
        "Calendario Académico",
        "Calendario Institucional",
    }

    seleccionadas = []
    monkeypatch.setattr(
        ventana.dock_menu,
        "on_item_clicked",
        lambda item, columna: seleccionadas.append(
            (item.data(0, Qt.ItemDataRole.UserRole), columna)
        ),
    )
    for etiqueta, nombre in (
        ("Agenda", "agenda"),
        ("Calendario", "calendario"),
        ("Actividades", "actividades_estudiante"),
        ("Buscador de adjuntos", "buscador_adjuntos"),
        ("Dashboard", "dashboard"),
    ):
        acciones_herramientas[etiqueta].trigger()
        assert seleccionadas[-1] == ({"name": nombre}, 0)

    seleccionadas.clear()
    menus["Inicio"].actions()[0].trigger()
    assert seleccionadas == [({"name": "bienvenida"}, 0)]
    acciones_barra["Agenda"].trigger()
    assert seleccionadas[-1] == ({"name": "agenda"}, 0)
    acciones_barra["Calendario"].trigger()
    assert seleccionadas[-1] == ({"name": "calendario"}, 0)
    acciones_calendario["Calendario Académico"].trigger()
    assert seleccionadas[-1] == ({"name": "calendario_academico"}, 0)
    menus["Configuración"].actions()[2].trigger()
    assert seleccionadas[-1] == ({"name": "colores_calendario"}, 0)

    assert ventana.tab_principal.count() == 1
    assert ventana.tab_principal.tabText(0) == "Bienvenida"
    assert ventana.statusBar().currentMessage() == "Sección: Bienvenida"
    ventana.tab_principal.addTab(QWidget(), "Prueba")
    ventana.tab_principal.setCurrentIndex(1)
    assert ventana.statusBar().currentMessage() == "Sección: Prueba"
    ventana.tab_principal._cerrar_pestana(0)
    ventana.tab_principal._cerrar_pestana(0)
    assert ventana.statusBar().currentMessage() == "Listo"

    ventana.show()
    aplicacion.processEvents()
    accion_panel = menus["Ver"].actions()[0]
    assert accion_panel.text() == "Panel de acciones"
    assert accion_panel.isChecked()
    ventana.dock_menu.close()
    aplicacion.processEvents()
    assert not ventana.dock_menu.isVisible()
    assert not accion_panel.isChecked()
    accion_panel.trigger()
    aplicacion.processEvents()
    assert ventana.dock_menu.isVisible()
    assert accion_panel.isChecked()

    ventana.close()
    ventana.deleteLater()
    aplicacion.processEvents()


def test_dashboard_abre_actividad_seleccionada(aplicacion, monkeypatch, tmp_path):
    class DashboardFalso(QWidget):
        solicitar_abrir_actividad = Signal(int)

    actividades_abiertas = []

    class ActividadesFalsas(QWidget):
        def editar_por_id(self, id_actividad):
            actividades_abiertas.append(id_actividad)

    monkeypatch.setattr(mainWindow, "CONFIG_CRONO", tmp_path / "crono.ini")
    monkeypatch.setattr(mainWindow, "Dashboard", DashboardFalso)
    monkeypatch.setattr(mainWindow, "Actividades", ActividadesFalsas)
    _configurar_contadores_de_prueba(monkeypatch)
    ventana = MainWindow()

    ventana.dock_menu.on_item_clicked(ventana.dock_menu.item_dashboard, 0)
    dashboard = ventana.tab_principal.currentWidget()
    dashboard.solicitar_abrir_actividad.emit(42)

    assert ventana.tab_principal.tabText(ventana.tab_principal.currentIndex()) == (
        "Actividades"
    )
    assert actividades_abiertas == [42]

    ventana.close()
    ventana.deleteLater()
    aplicacion.processEvents()


def test_aviso_de_vencimientos_es_no_modal_y_se_muestra_una_vez_al_dia(
    aplicacion,
    monkeypatch,
    tmp_path,
):
    hoy = QDate.currentDate()
    actividad = ActividadPorVencer(
        7,
        "Entrega del informe",
        "Programación",
        "Tarea",
        hoy.addDays(1),
        "Pendiente",
    )
    monkeypatch.setattr(mainWindow, "CONFIG_CRONO", tmp_path / "crono.ini")
    monkeypatch.setattr(
        mainWindow,
        "cargar_actividades_por_vencer",
        lambda _conexion, _hoy, dias_anticipacion=7: (
            [actividad] if dias_anticipacion == 3 else []
        ),
    )
    _configurar_contadores_de_prueba(monkeypatch)
    ventana = MainWindow()

    ventana._alertar_actividades_urgentes()
    aviso = ventana._dialogo_vencimientos
    assert not aviso.isModal()
    assert "1 actividad" in aviso.text()
    assert "Entrega del informe" in aviso.informativeText()

    ventana._alertar_actividades_urgentes()
    assert len(ventana.findChildren(QMessageBox)) == 1

    aviso.close()
    ventana.close()
    ventana.deleteLater()
    aplicacion.processEvents()


def test_acciones_contextuales_abren_el_modulo_de_origen(
    aplicacion,
    monkeypatch,
    tmp_path,
):
    class VistaCalendario(QWidget):
        solicitar_edicion = Signal(str, int)
        solicitar_agregar = Signal(str)

        def __init__(self, _conexion):
            super().__init__()

    class ModuloGestion(QWidget):
        def __init__(self):
            super().__init__()
            self.ediciones = []
            self.agregados = 0

        def editar_por_id(self, id_evento):
            self.ediciones.append(id_evento)

        def on_dialogo_agregar(self):
            self.agregados += 1

    monkeypatch.setattr(mainWindow, "CONFIG_CRONO", tmp_path / "crono.ini")
    monkeypatch.setattr(mainWindow, "Calendario", VistaCalendario)
    monkeypatch.setattr(mainWindow, "CalendarioAcademico", ModuloGestion)
    monkeypatch.setattr(mainWindow, "Actividades", ModuloGestion)
    _configurar_contadores_de_prueba(monkeypatch)
    ventana = MainWindow()

    ventana.dock_menu.on_item_clicked(ventana.dock_menu.item_calendario, 0)
    calendario = ventana.tab_principal.currentWidget()
    calendario.solicitar_edicion.emit("academico", 42)
    modulo_academico = ventana.tab_principal.currentWidget()
    assert ventana.tab_principal.tabText(
        ventana.tab_principal.currentIndex()
    ) == "Calendario Académico"
    assert modulo_academico.ediciones == [42]

    calendario.solicitar_agregar.emit("actividad")
    modulo_actividades = ventana.tab_principal.currentWidget()
    assert ventana.tab_principal.tabText(
        ventana.tab_principal.currentIndex()
    ) == "Actividades"
    assert modulo_actividades.agregados == 1

    ventana.close()
    ventana.deleteLater()
    aplicacion.processEvents()


def test_configuracion_de_colores_actualiza_calendario_abierto(
    aplicacion,
    monkeypatch,
    tmp_path,
):
    class CalendarioAbierto(QWidget):
        def __init__(self):
            super().__init__()
            self.actualizaciones = 0

        def actualizar_colores(self):
            self.actualizaciones += 1

    class DialogoColores:
        def __init__(self, _parent):
            pass

        def exec(self):
            return QDialog.DialogCode.Accepted

    monkeypatch.setattr(mainWindow, "CONFIG_CRONO", tmp_path / "crono.ini")
    monkeypatch.setattr(mainWindow, "Calendario", CalendarioAbierto)
    monkeypatch.setattr(mainWindow, "DialogoColoresCalendario", DialogoColores)
    ventana = MainWindow()
    calendario = CalendarioAbierto()
    ventana.dock_menu._agregar_tab(calendario, "Calendario")

    ventana.dock_menu.on_item_clicked(
        ventana.dock_menu.item_colores_calendario,
        0,
    )

    assert calendario.actualizaciones == 1
    ventana.close()
    ventana.deleteLater()
    aplicacion.processEvents()


def test_acciones_directas_abren_agenda_y_calendario(
    aplicacion,
    monkeypatch,
    tmp_path,
):
    class AgendaFalsa(QWidget):
        def __init__(self, _conexion):
            super().__init__()

    class CalendarioFalso(QWidget):
        solicitar_edicion = Signal(str, int)
        solicitar_agregar = Signal(str)

        def __init__(self, _conexion):
            super().__init__()

    monkeypatch.setattr(mainWindow, "CONFIG_CRONO", tmp_path / "crono.ini")
    monkeypatch.setattr(mainWindow, "Agenda", AgendaFalsa)
    monkeypatch.setattr(mainWindow, "Calendario", CalendarioFalso)
    _configurar_contadores_de_prueba(monkeypatch)
    ventana = MainWindow()
    acciones = {
        accion.text(): accion
        for accion in ventana.menuBar().actions()
    }

    acciones["Agenda"].trigger()
    assert ventana.tab_principal.tabText(
        ventana.tab_principal.currentIndex()
    ) == "Agenda"
    acciones["Calendario"].trigger()
    assert ventana.tab_principal.tabText(
        ventana.tab_principal.currentIndex()
    ) == "Calendario"
    acciones["Agenda"].trigger()
    assert ventana.tab_principal.count() == 3

    ventana.close()
    ventana.deleteLater()
    aplicacion.processEvents()
