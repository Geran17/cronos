import re
from pathlib import Path
from utilidades.configuraciones import BASE_DATOS_CRONO, LOGGER
from PySide6.QtSql import QSqlDatabase, QSqlTableModel, QSqlQuery
from typing import Optional

NOMBRE_CONEXION = "cronos"
# Incluye: / \ : * ? " < > | y caracteres de control
CARACTERES_INVALIDOS = re.compile(r'[\\/:*?"<>|\x00-\x1f]')


def obtener_conexion() -> QSqlDatabase | None:
    """Devuelve la conexión compartida de Cronos, creándola solo una vez."""
    if not BASE_DATOS_CRONO.exists():
        LOGGER.warning("No existe la base de datos: %s", str(BASE_DATOS_CRONO))
        return None

    if QSqlDatabase.contains(NOMBRE_CONEXION):
        conexion = QSqlDatabase.database(NOMBRE_CONEXION)
    else:
        conexion = QSqlDatabase.addDatabase("QSQLITE", NOMBRE_CONEXION)
        conexion.setDatabaseName(str(BASE_DATOS_CRONO))

    if not conexion.isOpen() and not conexion.open():
        LOGGER.error("No se pudo abrir la base de datos: %s", conexion.lastError().text())
        return None

    return conexion


def conectar_modelo() -> QSqlTableModel | None:

    conexion = obtener_conexion()
    if conexion is None:
        return None

    # Ahora conectamos el modelo
    modelo = QSqlTableModel(db=conexion)

    return modelo


def obtener_estructura_actividad(id_actividad: int) -> list:
    padres: list = []

    sql: str = """
    SELECT 
        c.nombre                               AS carrera,
        COALESCE(m.plan, 'Sin Plan')           AS plan,
        COALESCE(strftime('%Y', i.fecha_inscripcion), 'SinAno') AS ano,
        i.periodo							   AS periodo,
        a.codigo							   AS codigo,
        a.nombre                               AS asignatura,
        COALESCE(i.seccion, 'Unica')           AS seccion,
		ta.siglas							   AS siglas,
        ta.nombre                              AS tipo_actividad,
		act.titulo							   As actividad
    FROM Actividad act
    INNER JOIN Inscripcion i       ON act.id_inscripcion = i.id_inscripcion
    INNER JOIN Asignatura a        ON i.id_asignatura = a.id_asignatura
    INNER JOIN TipoActividad ta    ON act.id_tipoactividad = ta.id_tipoactividad
    INNER JOIN Malla_Curricular mc ON i.id_asignatura = mc.id_asignatura
    INNER JOIN Carrera c           ON mc.id_carrera = c.id_carrera
    INNER JOIN Matricula m         ON c.id_carrera = m.id_carrera
    WHERE act.id_actividad = :id_act;
    """

    if id_actividad == 0 or id_actividad is None:
        return padres

    db = obtener_conexion()
    if db is None:
        return padres

    query = QSqlQuery(db=db)
    # prepraramos la consulta
    query.prepare(sql)
    # le pasamos el parametro
    query.bindValue(":id_act", id_actividad)

    # ejecutamos
    if not query.exec():
        LOGGER.error("Error al obtener los datos: %s", query.lastError().text())
        return padres
    else:
        while query.next():
            dato: dict = {
                'carrera': query.value('carrera'),
                'plan': query.value('plan'),
                'ano': query.value('ano'),
                'periodo': query.value('periodo'),
                'codigo': query.value('codigo'),
                'asignatura': query.value('asignatura'),
                'seccion': query.value('seccion'),
                'siglas': query.value('siglas'),
                'tipo_actividad': query.value('tipo_actividad'),
                'actividad': query.value('actividad'),
            }
            padres.append(dato)

    return padres


def generar_rutas_actividad(id_actividad: int) -> list[Path]:
    rutas: list[Path] = []

    if id_actividad == 0 or id_actividad is None:
        return rutas

    datos = obtener_estructura_actividad(id_actividad=id_actividad)

    if datos is None:
        return rutas

    dato: dict = {}
    for dato in datos:
        # datos para generar la ruta
        carrera: str = dato.get('carrera', "Desconocido")
        plan: str = dato.get('plan', "Desconocido")
        ano: str = dato.get('ano', "Desconocido")
        periodo: str = dato.get('periodo', 'Desconocido')
        codigo: str = dato.get('codigo', 'Desconocido')
        asignatura: str = dato.get('asignatura', 'Desconocido')
        seccion: str = dato.get('seccion', "Desconocido")
        siglas: str = dato.get('siglas', 'Desconocido')
        tipo_actividad: str = dato.get('tipo_actividad', "Desconocido")
        actividad: str = dato.get('actividad', "Desconocido")
        # generamos los ruta
        ruta_inicial: str = limpiar_cadena(f"{carrera} - {plan}")
        # agregamos ano, periodo
        rut = Path(ruta_inicial).joinpath(ano).joinpath(limpiar_cadena(periodo))
        # codigo, asignatura, seccion
        rut = rut.joinpath(limpiar_cadena(f"{codigo} - {asignatura} - {seccion}"))
        # agregamos siglas, tipo_actividad
        rut = rut.joinpath(limpiar_cadena(f"{siglas} - {tipo_actividad}"))
        # actividad
        rut = rut.joinpath(limpiar_cadena(actividad))
        # agregamos a las rutas
        rutas.append(rut)

    return rutas


def limpiar_cadena(cadena: str, reemplazo: Optional[str] = "") -> str:
    """
    Recibe una cadena y reemplaza los caracteres problemáticos
    para nombres de directorios.

    reemplazo=""  -> elimina los caracteres inválidos
    reemplazo=" " -> los cambia por un espacio
    """
    if not isinstance(cadena, str):
        raise TypeError("El parámetro debe ser una cadena de texto")

    reemplazo = reemplazo or ""
    return CARACTERES_INVALIDOS.sub(reemplazo, cadena)
