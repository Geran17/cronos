import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QItemSelectionModel
from PySide6.QtGui import QStandardItem, QStandardItemModel
from PySide6.QtWidgets import QAbstractItemView, QApplication, QTableView

from interfaz.pyside6 import tablas
from interfaz.pyside6.tablas import configurar_menu_contextual


def test_menu_contextual_selecciona_y_preserva_filas(monkeypatch):
    aplicacion = QApplication.instance() or QApplication([])
    tabla = QTableView()
    tabla.resize(320, 200)
    modelo = QStandardItemModel(2, 1)
    modelo.setHorizontalHeaderLabels(("Elemento",))
    modelo.setItem(0, 0, QStandardItem("Primero"))
    modelo.setItem(1, 0, QStandardItem("Segundo"))
    tabla.setModel(modelo)
    tabla.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    tabla.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)

    acciones_ejecutadas = []
    configurar_menu_contextual(
        tabla,
        (("Agregar", lambda: acciones_ejecutadas.append("agregar")),),
    )

    def ejecutar_menu(menu, _):
        assert not menu.actions()[0].icon().isNull()
        menu.actions()[0].trigger()

    monkeypatch.setattr(
        tablas,
        "_ejecutar_menu_contextual",
        ejecutar_menu,
    )

    tabla.show()
    aplicacion.processEvents()
    posicion_segunda_fila = tabla.visualRect(modelo.index(1, 0)).center()
    tabla.customContextMenuRequested.emit(posicion_segunda_fila)
    assert [indice.row() for indice in tabla.selectionModel().selectedRows()] == [1]
    assert tabla.currentIndex().row() == 1

    tabla.selectionModel().select(
        modelo.index(0, 0),
        QItemSelectionModel.SelectionFlag.Select
        | QItemSelectionModel.SelectionFlag.Rows,
    )
    tabla.customContextMenuRequested.emit(posicion_segunda_fila)
    assert {
        indice.row() for indice in tabla.selectionModel().selectedRows()
    } == {0, 1}
    assert acciones_ejecutadas == ["agregar", "agregar"]

    tabla.close()
