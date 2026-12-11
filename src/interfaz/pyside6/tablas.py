from collections.abc import Callable

from PySide6.QtCore import QItemSelectionModel, QSortFilterProxyModel, Qt
from PySide6.QtSql import QSqlQuery, QSqlRelationalTableModel
from PySide6.QtWidgets import (
    QHeaderView,
    QMenu,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QTableView,
)

from interfaz.pyside6.iconos import obtener_icono
from utilidades.configuraciones import LOGGER

ICONOS_MENU_CONTEXTUAL = {
    "Agregar": "plus",
    "Asociar": "link",
    "Editar": "pencil",
    "Eliminar": "trash",
    "Importar CSV": "file-up",
}


class ModeloPaginado(QSortFilterProxyModel):
    def __init__(self, parent=None, tamano_pagina: int = 50):
        super().__init__(parent)
        if tamano_pagina < 1:
            raise ValueError("El tamaño de página debe ser mayor que cero.")
        self.tamano_pagina = tamano_pagina
        self.pagina = 0

    def filterAcceptsRow(self, source_row: int, source_parent) -> bool:
        inicio = self.pagina * self.tamano_pagina
        return inicio <= source_row < inicio + self.tamano_pagina

    def sort(self, column: int, order=Qt.SortOrder.AscendingOrder):
        modelo = self.sourceModel()
        if modelo is not None and column >= 0:
            modelo.sort(column, order)
        self.invalidate()

    def establecer_pagina(self, pagina: int):
        self.pagina = max(0, pagina)
        self.invalidate()


class DelegadoFacultadSiglas(QStyledItemDelegate):
    def __init__(
        self,
        modelo: QSqlRelationalTableModel,
        tabla_calendario: str,
        campo_clave: str,
        parent=None,
    ):
        super().__init__(parent)
        self.modelo = modelo
        self.campo_clave = campo_clave
        self.siglas_por_registro: dict[str, str] = {}
        self.tabla_calendario = tabla_calendario
        self.modelo.modelReset.connect(self.actualizar_facultades)
        self.actualizar_facultades()

    def actualizar_facultades(self):
        self.siglas_por_registro.clear()
        consulta = QSqlQuery(db=self.modelo.database())
        sql = (
            f"SELECT calendario.{self.campo_clave}, "
            "COALESCE(NULLIF(TRIM(facultad.siglas), ''), facultad.nombre) "
            f"FROM {self.tabla_calendario} AS calendario "
            "JOIN Facultad AS facultad "
            "ON facultad.id_facultad = calendario.id_facultad"
        )
        if not consulta.exec(sql):
            LOGGER.error(
                "No se pudieron cargar las siglas de facultad para %s: %s",
                self.tabla_calendario,
                consulta.lastError().text(),
            )
            return
        while consulta.next():
            self.siglas_por_registro[str(consulta.value(0))] = str(
                consulta.value(1) or ""
            )

    def initStyleOption(self, option: QStyleOptionViewItem, index):
        super().initStyleOption(option, index)
        modelo_indice = index
        if isinstance(index.model(), QSortFilterProxyModel):
            modelo_indice = index.model().mapToSource(index)
        clave = self.modelo.record(modelo_indice.row()).value(self.campo_clave)
        option.text = self.siglas_por_registro.get(str(clave), "")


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
            nombre_icono = ICONOS_MENU_CONTEXTUAL.get(texto)
            if nombre_icono is not None:
                accion.setIcon(obtener_icono(nombre_icono))
            accion.triggered.connect(
                lambda _checked=False, operacion=callback: operacion()
            )
        _ejecutar_menu_contextual(
            menu,
            tabla.viewport().mapToGlobal(posicion),
        )

    tabla.customContextMenuRequested.connect(mostrar_menu)
