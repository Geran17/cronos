from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from interfaz.pyside6.iconos import obtener_icono


class PanelBienvenida(QWidget):
    solicitar_seleccion_estudiante = Signal()
    solicitar_organizacion_archivos = Signal()

    def __init__(self):
        super().__init__()
        self.setObjectName("PanelBienvenida")

        layout_principal = QVBoxLayout(self)
        layout_principal.setContentsMargins(36, 32, 36, 28)
        layout_principal.addStretch(1)

        titulo = QLabel("¡Bienvenido a Cronos!")
        fuente = titulo.font()
        fuente.setPointSize(24)
        fuente.setBold(True)
        titulo.setFont(fuente)
        titulo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout_principal.addWidget(titulo)

        descripcion = QLabel(
            "Tu espacio para organizar y consultar tu vida académica."
        )
        descripcion.setAlignment(Qt.AlignmentFlag.AlignCenter)
        descripcion.setWordWrap(True)
        layout_principal.addWidget(descripcion)

        tarjeta_inicio = QFrame()
        tarjeta_inicio.setFrameShape(QFrame.Shape.StyledPanel)
        layout_inicio = QVBoxLayout(tarjeta_inicio)

        encabezado = QLabel("Para comenzar")
        fuente_encabezado = encabezado.font()
        fuente_encabezado.setPointSize(14)
        fuente_encabezado.setBold(True)
        encabezado.setFont(fuente_encabezado)
        layout_inicio.addWidget(encabezado)

        pasos = QLabel(
            "1. Selecciona tu estudiante en «Dime quién eres».\n"
            "2. Completa tu matrícula e inscripciones.\n"
            "3. Administra tus actividades y consulta los calendarios."
        )
        pasos.setWordWrap(True)
        layout_inicio.addWidget(pasos)
        layout_principal.addWidget(tarjeta_inicio)

        tarjeta_archivos = QFrame()
        tarjeta_archivos.setFrameShape(QFrame.Shape.StyledPanel)
        layout_archivos = QVBoxLayout(tarjeta_archivos)

        encabezado_archivos = QLabel("Organización de archivos y adjuntos")
        fuente_archivos = encabezado_archivos.font()
        fuente_archivos.setPointSize(14)
        fuente_archivos.setBold(True)
        encabezado_archivos.setFont(fuente_archivos)
        layout_archivos.addWidget(encabezado_archivos)

        instrucciones_archivos = QLabel(
            "1. En «Organización de archivos», elige y guarda la carpeta base.\n"
            "2. En Actividades, abre «Adjuntos» y selecciona los archivos. "
            "Puedes copiarlos para conservar los originales o moverlos a Cronos.\n"
            "3. Cronos los ordena por carrera y plan, año, período, asignatura y "
            "sección, tipo de actividad y actividad.\n"
            "4. Si cambias la estructura de la actividad, Cronos actualiza la "
            "ubicación del adjunto. Si un archivo se movió por fuera de la "
            "aplicación, usa «Localizar archivo» para volver a asociarlo."
        )
        instrucciones_archivos.setWordWrap(True)
        layout_archivos.addWidget(instrucciones_archivos)
        layout_principal.addWidget(tarjeta_archivos)

        encabezado_accesos = QLabel("Acceso rápido")
        fuente_accesos = encabezado_accesos.font()
        fuente_accesos.setPointSize(14)
        fuente_accesos.setBold(True)
        encabezado_accesos.setFont(fuente_accesos)
        layout_principal.addWidget(encabezado_accesos)

        layout_botones = QHBoxLayout()
        self.boton_seleccionar_estudiante = QPushButton("Dime quién eres")
        self.boton_seleccionar_estudiante.setIcon(obtener_icono("user-round"))
        self.boton_seleccionar_estudiante.setObjectName(
            "BotonSeleccionarEstudiante"
        )
        self.boton_seleccionar_estudiante.clicked.connect(
            self.solicitar_seleccion_estudiante
        )
        layout_botones.addWidget(self.boton_seleccionar_estudiante)

        self.boton_organizacion_archivos = QPushButton(
            "Organización de archivos"
        )
        self.boton_organizacion_archivos.setIcon(obtener_icono("folder-tree"))
        self.boton_organizacion_archivos.setObjectName(
            "BotonOrganizacionArchivos"
        )
        self.boton_organizacion_archivos.clicked.connect(
            self.solicitar_organizacion_archivos
        )
        layout_botones.addWidget(self.boton_organizacion_archivos)
        layout_principal.addLayout(layout_botones)

        layout_principal.addStretch(1)
