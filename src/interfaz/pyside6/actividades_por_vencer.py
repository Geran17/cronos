from dataclasses import dataclass

from PySide6.QtCore import QDate, Qt
from PySide6.QtSql import QSqlDatabase, QSqlQuery

from utilidades.configuraciones import LOGGER


@dataclass(frozen=True)
class ActividadPorVencer:
    id_actividad: int
    titulo: str
    asignatura: str
    tipo: str
    fecha_limite: QDate
    estado: str


def cargar_actividades_por_vencer(
    conexion: QSqlDatabase | None,
    fecha_actual: QDate,
    dias_anticipacion: int = 7,
) -> list[ActividadPorVencer] | None:
    if dias_anticipacion < 0:
        raise ValueError("Los días de anticipación no pueden ser negativos.")
    if conexion is None:
        return None

    consulta = QSqlQuery(db=conexion)
    if not consulta.prepare("""
        SELECT
            actividad.id_actividad,
            actividad.titulo,
            actividad.fecha_limite,
            actividad.estado,
            COALESCE(asignatura.nombre, '') AS asignatura,
            COALESCE(tipo.nombre, '') AS tipo
        FROM Actividad AS actividad
        LEFT JOIN Inscripcion AS inscripcion
            ON inscripcion.id_inscripcion = actividad.id_inscripcion
        LEFT JOIN Asignatura AS asignatura
            ON asignatura.id_asignatura = inscripcion.id_asignatura
        LEFT JOIN TipoActividad AS tipo
            ON tipo.id_tipoactividad = actividad.id_tipoactividad
        WHERE actividad.fecha_limite IS NOT NULL
            AND actividad.fecha_entrega IS NULL
            AND date(actividad.fecha_limite) <= date(?, ?)
            AND (
                actividad.estado = 'Pendiente'
                OR (
                    actividad.estado = 'No Entregada'
                    AND date(actividad.fecha_limite) < date(?)
                )
            )
        ORDER BY date(actividad.fecha_limite), actividad.titulo COLLATE NOCASE
        """):
        LOGGER.error(
            "No se pudo preparar la consulta de actividades por vencer: %s",
            consulta.lastError().text(),
        )
        return None

    hoy = fecha_actual.toString(Qt.DateFormat.ISODate)
    consulta.addBindValue(hoy)
    consulta.addBindValue(f"+{dias_anticipacion} days")
    consulta.addBindValue(hoy)
    if not consulta.exec():
        LOGGER.error(
            "No se pudieron cargar las actividades por vencer: %s",
            consulta.lastError().text(),
        )
        return None

    actividades = []
    while consulta.next():
        valor_fecha = consulta.value("fecha_limite")
        fecha_limite = (
            valor_fecha
            if isinstance(valor_fecha, QDate)
            else QDate.fromString(str(valor_fecha), Qt.DateFormat.ISODate)
        )
        if not fecha_limite.isValid():
            LOGGER.error(
                "La actividad %s tiene una fecha límite inválida: %s",
                consulta.value("id_actividad"),
                valor_fecha,
            )
            continue
        actividades.append(
            ActividadPorVencer(
                id_actividad=int(consulta.value("id_actividad")),
                titulo=str(consulta.value("titulo") or ""),
                asignatura=str(consulta.value("asignatura") or ""),
                tipo=str(consulta.value("tipo") or ""),
                fecha_limite=fecha_limite,
                estado=str(consulta.value("estado") or ""),
            )
        )
    return actividades


def describir_vencimiento(
    actividad: ActividadPorVencer,
    fecha_actual: QDate,
) -> str:
    dias_restantes = fecha_actual.daysTo(actividad.fecha_limite)
    if dias_restantes < 0:
        dias_vencida = abs(dias_restantes)
        unidad = "día" if dias_vencida == 1 else "días"
        estado_fecha = f"Vencida hace {dias_vencida} {unidad}"
    elif dias_restantes == 0:
        estado_fecha = "Vence hoy"
    elif dias_restantes == 1:
        estado_fecha = "Vence mañana"
    else:
        estado_fecha = f"Vence en {dias_restantes} días"

    detalles = " · ".join(
        dato for dato in (actividad.tipo, actividad.asignatura) if dato
    )
    fecha = actividad.fecha_limite.toString("dd/MM/yyyy")
    if detalles:
        return f"{estado_fecha} · {actividad.titulo} — {detalles} · {fecha}"
    return f"{estado_fecha} · {actividad.titulo} · {fecha}"
