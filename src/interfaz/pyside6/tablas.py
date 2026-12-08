from collections.abc import Callable

from PySide6.QtCore import QItemSelectionModel, Qt
from PySide6.QtWidgets import (
    QHeaderView,
    QMenu,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QTableView,
)


class DelegadoAlineacionNumerica(QStyledItemDelegate):
    def initStyleOption(self, option: QStyleOptionViewItem, index):
        super().initStyleOption(option, index)
        option.displayAlignment = (
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        )


def configurar_tabla(
    tabla: QTableView,
    columnas_numericas: tuple[int, ...] = (),
):
    encabezado = tabla.horizontalHeader()
    encabezado.setSortIndicator(-1, Qt.SortOrder.AscendingOrder)
    encabezado.setSectionResizeMode(
        QHeaderView.ResizeMode.ResizeToContents
    )
    tabla.setSortingEnabled(True)
    for columna in columnas_numericas:
        tabla.setItemDelegateForColumn(
            columna,
            DelegadoAlineacionNumerica(tabla),
        )
    tabla.resizeColumnsToContents()


def _ejecutar_menu_contextual(menu: QMenu, posicion):
    menu.exec(posicion)


def configurar_menu_contextual(
    tabla: QTableView,
    acciones: tuple[tuple[str, Callable[[], None]], ...],
):
    tabla.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)

    def mostrar_menu(posicion):
        indice = tabla.indexAt(posicion)
        if not indice.isValid():
            return

        seleccion = tabla.selectionModel()
        filas_seleccionadas = {fila.row() for fila in seleccion.selectedRows()}
        if indice.row() not in filas_seleccionadas:
            seleccion.clearSelection()
            tabla.selectRow(indice.row())
        seleccion.setCurrentIndex(
            indice,
            QItemSelectionModel.SelectionFlag.NoUpdate,
        )

        menu = QMenu(tabla)
        for texto, callback in acciones:
            accion = menu.addAction(texto)
            accion.triggered.connect(
                lambda _checked=False, operacion=callback: operacion()
            )
        _ejecutar_menu_contextual(
            menu,
            tabla.viewport().mapToGlobal(posicion),
        )

    tabla.customContextMenuRequested.connect(mostrar_menu)
