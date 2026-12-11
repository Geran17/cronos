import os
from uuid import uuid4

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QDate
from PySide6.QtSql import QSqlDatabase
from PySide6.QtWidgets import QApplication, QFrame, QLabel, QScrollArea

from interfaz.pyside6 import agenda as modulo_agenda
from interfaz.pyside6.calendario import EventoCalendario
from interfaz.pyside6.agenda import Agenda


def test_agenda_muestra_eventos_agrupados_y_filtra(
    monkeypatch,
):
    aplicacion = QApplication.instance() or QApplication([])
    hoy = QDate.currentDate()
    inicio = QDate(hoy.year(), hoy.month(), 10)
    otro_dia = inicio.addDays(1)
    eventos = [
        EventoCalendario(
            1,
            "Semana de clases",
            "Período lectivo",
            "academico",
            inicio,
            inicio.addDays(2),
        ),
        EventoCalendario(
            2,
            "Feriado",
            "Feriado",
            "institucional",
            inicio,
            inicio,
        ),
        EventoCalendario(
            3,
            "Examen parcial",
            "Trabajo práctico",
            "actividad",
            inicio,
            inicio.addDays(1),
            asignatura="Matemática",
        ),
        EventoCalendario(
            4,
            "Entrega informe",
            "Tarea",
            "actividad",
            otro_dia,
            otro_dia,
            asignatura="Química",
            finalizado=True,
        ),
    ]
    consultas = []

    def cargar_eventos(_conexion, inicio_mes, fin_mes):
        consultas.append((inicio_mes, fin_mes))
        return [
            evento
            for evento in eventos
            if evento.fecha_inicio <= fin_mes and evento.fecha_fin >= inicio_mes
        ]

    monkeypatch.setattr(modulo_agenda, "cargar_eventos_mes", cargar_eventos)
    conexion = QSqlDatabase.addDatabase("QSQLITE", f"agenda-test-{uuid4()}")
    conexion.setDatabaseName(":memory:")
    assert conexion.open(), conexion.lastError().text()

    agenda = Agenda(conexion)
    assert isinstance(agenda.area_eventos, QScrollArea)
    assert agenda.findChild(QFrame, "SeparadorTituloAgenda") is not None
    assert len(consultas) == 1
    assert {
        etiqueta.text()
        for etiqueta in agenda.findChildren(QLabel, "TituloEventoAgenda")
    } == {
        "Semana de clases",
        "Feriado",
        "Examen parcial",
        "Entrega informe",
    }
    assert len(agenda.findChildren(QLabel, "FechaAgenda")) == 2
    assert any(
        "Matemática" in etiqueta.text()
        for etiqueta in agenda.findChildren(QLabel, "TipoEventoAgenda")
    )
    assert any(
        "Finalizado" in etiqueta.text()
        for etiqueta in agenda.findChildren(QLabel, "FechasEventoAgenda")
    )
    assert len(
        agenda.findChildren(QFrame, "SeparadorEventoAgenda")
    ) == 4
    assert agenda.boton_exportar.objectName() == "ExportarEventosAgenda"
    elementos_evento = agenda.findChildren(QFrame, "ElementoEventoAgenda")
    assert len(elementos_evento) == 4
    assert all(
        elemento.styleSheet().endswith("padding-left: 8px; }")
        for elemento in elementos_evento
    )

    agenda.combo_origen.setCurrentIndex(
        agenda.combo_origen.findData("actividad")
    )
    assert {
        etiqueta.text()
        for etiqueta in agenda.findChildren(QLabel, "TituloEventoAgenda")
    } == {"Examen parcial", "Entrega informe"}

    agenda.combo_asignatura.setCurrentIndex(
        agenda.combo_asignatura.findData("Química")
    )
    assert [
        etiqueta.text()
        for etiqueta in agenda.findChildren(QLabel, "TituloEventoAgenda")
    ] == ["Entrega informe"]

    agenda.combo_asignatura.setCurrentIndex(0)
    agenda.linea_busqueda.setText("parcial")
    assert [
        etiqueta.text()
        for etiqueta in agenda.findChildren(QLabel, "TituloEventoAgenda")
    ] == ["Examen parcial"]

    exportaciones = []
    monkeypatch.setattr(
        modulo_agenda,
        "exportar_eventos_icalendar",
        lambda padre, eventos_mes, inicio: exportaciones.append(
            (padre, eventos_mes, inicio)
        ),
    )
    agenda.boton_exportar.click()
    assert exportaciones == [
        (agenda, eventos, QDate(hoy.year(), hoy.month(), 1))
    ]

    mes_siguiente = hoy.month() % 12 + 1
    agenda.combo_mes.setCurrentIndex(mes_siguiente - 1)
    assert consultas[-1][0] == QDate(hoy.year(), mes_siguiente, 1)
    assert agenda.etiqueta_estado.text().startswith("0 eventos")
    conexion.close()
    agenda.deleteLater()
    aplicacion.processEvents()
