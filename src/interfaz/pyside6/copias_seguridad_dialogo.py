from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QSettings
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
)

from utilidades.configuraciones import CONFIG_CRONO, LOGGER
from utilidades.copias_seguridad import (
    ErrorCopiaSeguridad,
    crear_respaldo,
    leer_metadatos_respaldo,
    preparar_restauracion,
)
from interfaz.pyside6.iconos import obtener_icono


class DialogoCopiasSeguridad(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Copias de seguridad y restauración")
        self.setMinimumWidth(440)

        descripcion = QLabel(
            "Crea una copia de la base de datos y la configuración. Puedes "
            "elegir si incluir los adjuntos, que pueden aumentar mucho el "
            "tamaño del archivo. La restauración se aplicará al próximo inicio."
        )
        descripcion.setWordWrap(True)

        self.check_incluir_adjuntos = QCheckBox(
            "Incluir la carpeta de adjuntos (puede ocupar mucho espacio)"
        )
        self.check_incluir_adjuntos.setChecked(False)
        self._actualizar_opcion_adjuntos()

        self.boton_crear = QPushButton("Crear copia de seguridad")
        self.boton_crear.setIcon(obtener_icono("database-backup"))
        self.boton_restaurar = QPushButton("Restaurar copia de seguridad")
        self.boton_restaurar.setIcon(obtener_icono("folder-open"))
        self.boton_cerrar = QPushButton("Cerrar")
        self.boton_crear.clicked.connect(self._crear_respaldo)
        self.boton_restaurar.clicked.connect(self._restaurar_respaldo)
        self.boton_cerrar.clicked.connect(self.accept)

        botones = QHBoxLayout()
        botones.addWidget(self.boton_crear)
        botones.addWidget(self.boton_restaurar)
        botones.addStretch()
        botones.addWidget(self.boton_cerrar)

        layout = QVBoxLayout(self)
        layout.addWidget(descripcion)
        layout.addWidget(self.check_incluir_adjuntos)
        layout.addLayout(botones)

    def _actualizar_opcion_adjuntos(self):
        if CONFIG_CRONO is None:
            self.check_incluir_adjuntos.setEnabled(False)
            self.check_incluir_adjuntos.setToolTip(
                "No está configurado el archivo de configuraciones."
            )
            return

        configuracion = QSettings(str(CONFIG_CRONO), QSettings.Format.IniFormat)
        configuracion.sync()
        ruta_adjuntos = str(configuracion.value("Organizacion/ruta", "")).strip()
        disponible = (
            configuracion.status() == QSettings.Status.NoError
            and bool(ruta_adjuntos)
            and Path(ruta_adjuntos).is_dir()
        )
        self.check_incluir_adjuntos.setEnabled(disponible)
        if not disponible:
            self.check_incluir_adjuntos.setToolTip(
                "Configura primero una carpeta de adjuntos existente."
            )
        else:
            self.check_incluir_adjuntos.setToolTip("")

    def _crear_respaldo(self):
        if CONFIG_CRONO is None:
            self._mostrar_error("No está configurado el archivo de configuraciones.")
            return

        configuracion = QSettings(str(CONFIG_CRONO), QSettings.Format.IniFormat)
        configuracion.sync()
        if configuracion.status() != QSettings.Status.NoError:
            self._mostrar_error("No se pudo leer la configuración de Cronos.")
            return
        ruta_adjuntos = (
            str(configuracion.value("Organizacion/ruta", "")).strip()
            if self.check_incluir_adjuntos.isChecked()
            else None
        )
        if self.check_incluir_adjuntos.isChecked() and (
            not ruta_adjuntos or not Path(ruta_adjuntos).is_dir()
        ):
            self._mostrar_error(
                "La carpeta de adjuntos configurada no existe o no está disponible."
            )
            self._actualizar_opcion_adjuntos()
            return

        nombre = f"cronos_{datetime.now().strftime('%Y%m%d_%H%M%S')}.cronos.zip"
        destino, _ = QFileDialog.getSaveFileName(
            self,
            "Guardar copia de seguridad",
            str(Path.home() / nombre),
            "Copias de seguridad de Cronos (*.cronos.zip *.zip)",
        )
        if not destino:
            return
        if not destino.lower().endswith(".zip"):
            destino += ".cronos.zip"

        try:
            metadatos = crear_respaldo(
                CONFIG_CRONO.parent / "test_cronos.db",
                CONFIG_CRONO,
                destino,
                ruta_adjuntos,
            )
        except ErrorCopiaSeguridad as error:
            LOGGER.error("No se pudo crear el respaldo: %s", error)
            self._mostrar_error(str(error))
            return

        detalle_adjuntos = (
            " Se incluyeron los adjuntos."
            if metadatos["attachments_included"]
            else " No se incluyeron adjuntos."
        )
        QMessageBox.information(
            self,
            "Respaldo creado",
            f"La copia de seguridad se guardó correctamente en:\n{destino}"
            f"{detalle_adjuntos}",
        )

    def _restaurar_respaldo(self):
        if CONFIG_CRONO is None:
            self._mostrar_error("No está configurado el archivo de configuraciones.")
            return

        ruta, _ = QFileDialog.getOpenFileName(
            self,
            "Seleccionar copia de seguridad",
            str(Path.home()),
            "Copias de seguridad de Cronos (*.cronos.zip *.zip)",
        )
        if not ruta:
            return

        try:
            metadatos = leer_metadatos_respaldo(ruta)
        except ErrorCopiaSeguridad as error:
            LOGGER.error("No se pudo validar el respaldo: %s", error)
            self._mostrar_error(str(error))
            return

        destino_adjuntos = None
        ruta_adjuntos_actual = None
        if metadatos["attachments_included"]:
            configuracion = QSettings(str(CONFIG_CRONO), QSettings.Format.IniFormat)
            valor_actual = str(configuracion.value("Organizacion/ruta", "")).strip()
            if valor_actual and Path(valor_actual).is_dir():
                ruta_adjuntos_actual = valor_actual
            ruta_inicial = (
                metadatos.get("attachments_root")
                if metadatos.get("attachments_root")
                and Path(metadatos["attachments_root"]).is_dir()
                else valor_actual or str(Path.home())
            )
            destino_adjuntos = QFileDialog.getExistingDirectory(
                self,
                "Seleccionar destino de los adjuntos restaurados",
                ruta_inicial,
                QFileDialog.Option.ShowDirsOnly,
            )
            if not destino_adjuntos:
                return

        confirmacion = QMessageBox.question(
            self,
            "Confirmar restauración",
            "Cronos creará primero una copia del estado actual. La restauración "
            "quedará pendiente y se aplicará al próximo inicio; guarda tu "
            "trabajo y cierra la aplicación después de confirmar.\n\n"
            "¿Deseas continuar?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if confirmacion != QMessageBox.StandardButton.Yes:
            return

        try:
            respaldo_previo = preparar_restauracion(
                ruta,
                CONFIG_CRONO.parent,
                ruta_adjuntos_actual,
                destino_adjuntos,
            )
        except ErrorCopiaSeguridad as error:
            LOGGER.error("No se pudo preparar la restauración: %s", error)
            self._mostrar_error(str(error))
            return

        QMessageBox.information(
            self,
            "Restauración preparada",
            "La restauración se aplicará cuando Cronos vuelva a iniciarse.\n\n"
            f"Respaldo del estado actual:\n{respaldo_previo}",
        )
        self.accept()

    def _mostrar_error(self, mensaje: str):
        QMessageBox.critical(self, "Copias de seguridad", mensaje)
