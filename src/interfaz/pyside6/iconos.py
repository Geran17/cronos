from functools import lru_cache
from pathlib import Path

from PySide6.QtCore import QByteArray, QRectF, QSize, Qt
from PySide6.QtGui import QIcon, QPainter, QPalette, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QApplication, QHBoxLayout, QLabel, QWidget

DIRECTORIO_ICONOS = Path(__file__).parent / "recursos" / "iconos" / "lucide"
COLOR_ICONO_BASE = "#53677d"
TAMANO_ICONO_LOGICO = 24
FACTOR_DENSIDAD = 2


def obtener_icono(nombre: str) -> QIcon:
    aplicacion = QApplication.instance()
    color = (
        aplicacion.palette().color(QPalette.ColorRole.Text).name()
        if aplicacion is not None
        else COLOR_ICONO_BASE
    )
    return _cargar_icono(nombre, color)


@lru_cache(maxsize=None)
def _cargar_icono(nombre: str, color: str) -> QIcon:
    ruta = DIRECTORIO_ICONOS / f"{nombre}.svg"
    if not ruta.is_file():
        raise FileNotFoundError(f"No existe el icono solicitado: {ruta}")

    contenido = ruta.read_text(encoding="utf-8").replace(COLOR_ICONO_BASE, color)
    renderizador = QSvgRenderer(QByteArray(contenido.encode("utf-8")))
    if not renderizador.isValid():
        raise RuntimeError(f"El archivo SVG no es válido: {ruta}")

    pixmap = QPixmap(
        TAMANO_ICONO_LOGICO * FACTOR_DENSIDAD,
        TAMANO_ICONO_LOGICO * FACTOR_DENSIDAD,
    )
    pixmap.fill(Qt.GlobalColor.transparent)
    pixmap.setDevicePixelRatio(FACTOR_DENSIDAD)
    pintor = QPainter(pixmap)
    renderizador.render(
        pintor,
        QRectF(0, 0, TAMANO_ICONO_LOGICO, TAMANO_ICONO_LOGICO),
    )
    pintor.end()
    icono = QIcon(pixmap)
    if icono.isNull():
        raise RuntimeError(f"No se pudo cargar el icono: {ruta}")
    return icono


def crear_titulo_con_icono(texto: str, nombre_icono: str) -> QWidget:
    titulo = QWidget()
    titulo.setAccessibleName(texto)
    layout = QHBoxLayout(titulo)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(8)

    icono = QLabel(titulo)
    icono.setPixmap(obtener_icono(nombre_icono).pixmap(QSize(22, 22)))
    icono.setAccessibleName(texto)
    etiqueta = QLabel(texto, titulo)
    layout.addWidget(icono, alignment=Qt.AlignmentFlag.AlignVCenter)
    layout.addWidget(etiqueta, alignment=Qt.AlignmentFlag.AlignVCenter)
    return titulo
