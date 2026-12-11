from PySide6.QtCore import QEvent, QObject, QSettings, QTimer, Qt
from PySide6.QtWidgets import QColorDialog, QFileDialog, QMessageBox, QWidget

from utilidades.configuraciones import CONFIG_CRONO, LOGGER


class PersistenciaGeometriaDialogos(QObject):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.configuracion = (
            QSettings(str(CONFIG_CRONO), QSettings.Format.IniFormat)
            if CONFIG_CRONO is not None
            else None
        )
        self._temporizadores: dict[int, QTimer] = {}

    def eventFilter(self, objeto, evento):
        if not self._es_dialogo_persistible(objeto):
            return False

        identificador = id(objeto)
        clave = self._clave(objeto)
        if evento.type() == QEvent.Type.Show:
            if not objeto.property("_cronos_geometria_restaurada"):
                objeto.setProperty("_cronos_restaurando_geometria", True)
                self._restaurar(objeto, clave)
                objeto.setProperty("_cronos_restaurando_geometria", False)
                objeto.setProperty("_cronos_geometria_restaurada", True)
        elif (
            evento.type() in (QEvent.Type.Move, QEvent.Type.Resize)
            and objeto.property("_cronos_geometria_restaurada")
            and not objeto.property("_cronos_restaurando_geometria")
        ):
            self._programar_guardado(identificador, objeto, clave)
        elif evento.type() in (QEvent.Type.Close, QEvent.Type.Hide):
            self._guardar_inmediatamente(identificador, objeto, clave)

        return False

    @staticmethod
    def _es_dialogo_persistible(objeto) -> bool:
        return (
            isinstance(objeto, QWidget)
            and objeto.isWindow()
            and objeto.windowModality() != Qt.WindowModality.NonModal
            and not isinstance(objeto, (QMessageBox, QFileDialog, QColorDialog))
        )

    @staticmethod
    def _clave(objeto: QWidget) -> str:
        tipo = type(objeto)
        nombre = f"{tipo.__module__}.{tipo.__qualname__}"
        return f"Dialogos/{nombre}/geometria"

    def _restaurar(self, objeto: QWidget, clave: str):
        if self.configuracion is None:
            return
        geometria = self.configuracion.value(clave)
        if geometria is not None and not objeto.restoreGeometry(geometria):
            LOGGER.warning("No se pudo restaurar la geometría del diálogo %s", clave)
            self.configuracion.remove(clave)
            self.configuracion.sync()
            if self.configuracion.status() != QSettings.Status.NoError:
                LOGGER.error(
                    "No se pudo eliminar la geometría inválida del diálogo %s: %s",
                    clave,
                    self.configuracion.status().name,
                )

    def _programar_guardado(self, identificador: int, objeto: QWidget, clave: str):
        temporizador = self._temporizadores.get(identificador)
        if temporizador is None:
            temporizador = QTimer(self)
            temporizador.setSingleShot(True)
            temporizador.timeout.connect(
                lambda: self._guardar_programado(identificador, objeto, clave)
            )
            self._temporizadores[identificador] = temporizador
        temporizador.start(300)

    def _guardar_programado(self, identificador: int, objeto: QWidget, clave: str):
        temporizador = self._temporizadores.pop(identificador, None)
        if temporizador is not None:
            temporizador.deleteLater()
        self._guardar(objeto, clave)

    def _guardar_inmediatamente(
        self,
        identificador: int,
        objeto: QWidget,
        clave: str,
    ):
        temporizador = self._temporizadores.pop(identificador, None)
        if temporizador is not None:
            temporizador.stop()
            temporizador.deleteLater()
        if objeto.property("_cronos_geometria_restaurada"):
            self._guardar(objeto, clave)

    def _guardar(self, objeto: QWidget, clave: str):
        if self.configuracion is None:
            return
        self.configuracion.setValue(clave, objeto.saveGeometry())
        self.configuracion.sync()
        if self.configuracion.status() != QSettings.Status.NoError:
            LOGGER.error(
                "No se pudo guardar la geometría del diálogo %s: %s",
                clave,
                self.configuracion.status().name,
            )
