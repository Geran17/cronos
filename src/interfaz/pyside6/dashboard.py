import textwrap
from datetime import date

from PySide6.QtWidgets import (
    QGridLayout,
    QHBoxLayout,
    QGroupBox,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QProgressBar,
    QVBoxLayout,
    QWidget,
    QTabWidget,
    QScrollArea,
    QTreeWidget,
    QTreeWidgetItem,
)
from PySide6.QtSql import QSqlQuery
from PySide6.QtCore import QDate, QSettings, Qt, Signal
from PySide6.QtGui import QFont
from interfaz.pyside6.auxiliares import obtener_conexion
from interfaz.pyside6.actividades_por_vencer import (
    cargar_actividades_por_vencer,
    describir_vencimiento,
)
from interfaz.pyside6.iconos import obtener_icono
from utilidades.configuraciones import (
    CONFIG_CRONO,
    LOGGER,
    clave_duracion_extendida,
)


class Dashboard(QWidget):
    solicitar_abrir_actividad = Signal(int)

    def __init__(self):
        super().__init__()

        self.carreras: list = []

        self.asignaturas_carreras = []

        self._crear_widget()
        self._cargar_vencimientos()
        self._lista_carreras()
        self._mostrar_carreras()

    def _crear_widget(self):
        # Layouts
        # --------------------------------------------------
        self.layout_main = QVBoxLayout()
        self.layout_dashboard = QHBoxLayout()
        self.grupo_vencimientos = QGroupBox(
            "Actividades vencidas y próximas a vencer"
        )
        self.grupo_vencimientos.setObjectName("ProximosVencimientos")
        layout_vencimientos = QVBoxLayout(self.grupo_vencimientos)
        self.lista_vencimientos = QListWidget()
        self.lista_vencimientos.setObjectName("ListaProximosVencimientos")
        self.lista_vencimientos.setMaximumHeight(150)
        self.lista_vencimientos.setCursor(Qt.CursorShape.PointingHandCursor)
        self.lista_vencimientos.itemClicked.connect(
            self._abrir_actividad_seleccionada
        )
        layout_vencimientos.addWidget(self.lista_vencimientos)
        self.layout_main.addWidget(self.grupo_vencimientos)
        self.layout_main.addLayout(self.layout_dashboard)

        # Widgets
        # --------------------------------------------------
        self.tab_carreras = QTabWidget()
        self.tab_carreras.setTabPosition(QTabWidget.TabPosition.South)
        self.layout_main.addWidget(self.tab_carreras)

        # creamos la pestana de las carreras con sus asignaturas
        self._mostrar_tab_carreras()

        self.setLayout(self.layout_main)

    def _cargar_vencimientos(self):
        self.lista_vencimientos.clear()
        actividades = cargar_actividades_por_vencer(
            obtener_conexion(),
            QDate.currentDate(),
        )
        if actividades is None:
            self.lista_vencimientos.addItem(
                "No se pudieron cargar las actividades por vencer."
            )
            return
        if not actividades:
            self.lista_vencimientos.addItem(
                "No hay actividades vencidas ni con vencimiento en los próximos 7 días."
            )
            return

        hoy = QDate.currentDate()
        for actividad in actividades:
            elemento = QListWidgetItem(describir_vencimiento(actividad, hoy))
            elemento.setData(Qt.ItemDataRole.UserRole, actividad.id_actividad)
            elemento.setToolTip("Abrir esta actividad")
            self.lista_vencimientos.addItem(elemento)

    def _abrir_actividad_seleccionada(self, elemento: QListWidgetItem):
        id_actividad = elemento.data(Qt.ItemDataRole.UserRole)
        if id_actividad is not None:
            self.solicitar_abrir_actividad.emit(int(id_actividad))

    # ┌──────────────────────────────────────────────────┐
    # │ Grupo de Funciones
    # └──────────────────────────────────────────────────┘
    def _mostrar_tab_carreras(self):
        # cargamos la lista de asignaturas de la carrera
        self._obtener_asignaturas_carrera()
        if self.asignaturas_carreras is None:
            return

        # recorremos los datos
        conjunto_carreras = {}
        datos: dict = {}
        for datos in self.asignaturas_carreras:
            conjunto_carreras[datos['id_carrera']] = datos['carrera']

        # recorremos el conjunto de carreras y agregamos la pestana
        for id_carrera, tab_name in conjunto_carreras.items():
            # creamos el scroll
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setWidget(
                TarjetaMallaCurricular(
                    id_carrera=id_carrera,
                    tab_name=tab_name,
                    asignaturas=self.asignaturas_carreras,
                )
            )
            self.tab_carreras.addTab(
                scroll,
                obtener_icono("network"),
                f"Malla Curricular de {tab_name}",
            )

        self.tab_asignaturas_princ = TarjetaAsignaturasPrincipales()
        self.tab_carreras.addTab(
            self.tab_asignaturas_princ,
            obtener_icono("list-todo"),
            "Árbol de Asignaturas de las Carreras",
        )

    def _obtener_asignaturas_carrera(self):
        conexion = obtener_conexion()
        if conexion is None:
            return self.asignaturas_carreras

        query = QSqlQuery(conexion)
        # hacemos la consulta
        if not query.exec("""
            SELECT
                c.id_carrera                AS id_carrera,
                c.nombre                    AS carrera,
                a.nombre                    AS asignatura,
                m.semestre                  AS semestre,
                COUNT(p.id_prerequisito)    AS prerequisitos
            FROM Asignatura a
            INNER JOIN Malla_Curricular m ON a.id_asignatura = m.id_asignatura
            INNER JOIN Carrera c          ON c.id_carrera     = m.id_carrera
            LEFT  JOIN Prerequisito p     ON a.id_asignatura  = p.id_asignatura
                                             AND m.id_carrera = p.id_carrera
            GROUP BY
                c.id_carrera, c.nombre,
                a.id_asignatura, a.nombre,
                m.semestre
            ORDER BY
                c.nombre, m.semestre, a.nombre;
        """):
            LOGGER.error(
                "Error al obtener las asignaturas de la carrera: %s", query.lastError().text()
            )
            return self.asignaturas_carreras

        # variable tipo diccionario que contendra los datos de las consulta
        while query.next():
            carrera: str = query.value("carrera")
            id_carrera: int = query.value("id_carrera")
            asignatura: str = query.value("asignatura")
            semestre: int = query.value("semestre")
            prerequisitos: int = query.value("prerequisitos")
            datos: dict = {
                'id_carrera': id_carrera,
                'carrera': carrera,
                'asignatura': asignatura,
                'prerequisitos': prerequisitos,
                'semestre': semestre,
            }
            self.asignaturas_carreras.append(datos)

    def _mostrar_carreras(self):
        if not self.carreras:
            return

        # agregamos las tarjetas carreras que lleva el estudiante
        for carrera in self.carreras:
            dash_carrera = TarjetaCarrera(carrera=carrera)
            self.layout_dashboard.addWidget(dash_carrera)

        # agregamos la tarjeta asignaturas
        self.tarjeta_asigantura = TarjetaAsignaturas()
        self.layout_dashboard.addWidget(self.tarjeta_asigantura)

        self.layout_dashboard.addStretch()

    def _lista_carreras(self):
        conexion = obtener_conexion()
        # verificamos que se obtenga la conexion a la base de datos
        if conexion is None:
            return
        settings = (
            QSettings(str(CONFIG_CRONO), QSettings.Format.IniFormat)
            if CONFIG_CRONO is not None
            else None
        )
        # hacemos una consulta a la base de datos
        query = QSqlQuery(db=conexion)
        if not query.exec("""
                SELECT 
                    c.id_carrera, 
                    c.codigo, 
                    c.nombre, 
                    c.descripcion, 
                    c.duracion, 
                    c.titulacion,
                    m.plan,
                    m.ano_matriculacion 
                FROM Carrera c 
                INNER JOIN Matricula m ON c.id_carrera = m.id_carrera
            """):
            error = query.lastError().text()
            LOGGER.error("Error al obtener la lista de carreras %s", error)
            return
        # si no tenemos error
        while query.next():
            # creamos el diccionario carrera
            carrera: dict = {}
            # obtenemos los datos de la carrera de la db
            id_carrera: int = query.value(0)
            codigo: str = query.value(1)
            nombre: str = query.value(2)
            descripcion: str = query.value(3)
            duracion: str = query.value(4)
            titulacion: str = query.value(5)
            plan: str = query.value(6)
            matriculacion: int = query.value(7)
            # cargamos la carrera
            carrera['id_carrera'] = id_carrera
            carrera['codigo'] = codigo
            carrera['nombre'] = nombre
            carrera['descripcion'] = descripcion
            carrera['duracion'] = duracion
            carrera['titulacion'] = titulacion
            carrera['plan'] = plan
            carrera['matriculacion'] = matriculacion
            duracion_extendida = (
                settings.value(clave_duracion_extendida(id_carrera), 0, type=int)
                if settings is not None
                else 0
            )
            if not isinstance(duracion_extendida, int):
                LOGGER.warning(
                    "La duración extendida configurada para la carrera %s no es un entero",
                    id_carrera,
                )
                duracion_extendida = 0
            carrera['duracion_extendida'] = duracion_extendida
            # Cargamos las lista
            self.carreras.append(carrera)


# ┌──────────────────────────────────────────────────┐
# │ Tarjetas
# └──────────────────────────────────────────────────┘
class TarjetaAsignaturasPrincipales(QWidget):
    def __init__(self):
        super().__init__()

        # creamos los widgets
        self._crear_widget()

    def _crear_widget(self):
        # layouts
        # --------------------------------------------------
        layout_main = QVBoxLayout()

        # Widgets
        # --------------------------------------------------
        self.tree_asignaturas = QTreeWidget()
        self._configurar_tree(tree=self.tree_asignaturas)
        self._cargar_datos_tree(tree=self.tree_asignaturas)
        primer_nodo = self.tree_asignaturas.topLevelItem(0)
        if primer_nodo is not None:
            self.tree_asignaturas.expandItem(primer_nodo)
        for column in range(self.tree_asignaturas.columnCount()):
            self.tree_asignaturas.resizeColumnToContents(column)
        layout_main.addWidget(self.tree_asignaturas)

        # agregamos el layout
        self.setLayout(layout_main)

    def _configurar_tree(self, tree: QTreeWidget):
        tree.setColumnCount(9)
        tree.setHeaderLabels(
            [
                'Carrera',
                'Directos',
                'Indirectos',
                'Dependientes',
                'Directos Apro.',
                'Indirectos Apro.',
                'Aprobados',
                'Proc. Apro.',
                '',
            ]
        )
        tree.setAlternatingRowColors(True)  # filas alternas (ayuda a leer)

    def _cargar_datos_tree(self, tree: QTreeWidget):
        datos = self._obtener_consulta()

        if datos is None:
            return

        carreras: set = set()
        dato: dict = {}

        for dato in datos:
            carreras.add(dato.get('carrera', "No regristra carrera"))

        # limpiamos dato
        dato.clear()

        for carrera in carreras:
            item_carrera = QTreeWidgetItem()
            item_carrera.setText(0, carrera)
            tree.addTopLevelItem(item_carrera)
            for dato in datos:
                if dato.get('carrera', "No registra carrera") == carrera:
                    # obtenemos los datos
                    asignatura: str = dato.get('asignatura', "Sin asignatura")
                    directos: int = dato.get('directos', 0)
                    indirectos: int = dato.get('indirectos', 0)
                    total_dependientes: int = dato.get('total_dependientes', 0)
                    directos_aprobados: int = dato.get('directos_aprobados', 0)
                    indirectos_aprobados: int = dato.get('indirectos_aprobados', 0)
                    aprobados: int = dato.get('total_aprobados', 0)
                    pre_directos: str = dato.get('prerequisito_directo', "Sin directos")
                    pre_indirectos: str = dato.get('prerequisito_indirecto', "Sin indirectos")
                    # cargamos item: asignatura
                    item_asignatura = QTreeWidgetItem()
                    item_asignatura.setText(0, asignatura)
                    # directos
                    item_asignatura.setText(1, str(directos))
                    item_asignatura.setTextAlignment(1, Qt.AlignmentFlag.AlignRight)
                    # indirectos
                    item_asignatura.setText(2, str(indirectos))
                    item_asignatura.setTextAlignment(2, Qt.AlignmentFlag.AlignRight)
                    # total_dependientes
                    item_asignatura.setText(3, str(total_dependientes))
                    item_asignatura.setTextAlignment(3, Qt.AlignmentFlag.AlignRight)
                    # directos aprobados
                    item_asignatura.setText(4, str(directos_aprobados))
                    item_asignatura.setTextAlignment(4, Qt.AlignmentFlag.AlignRight)
                    # indirectos aprobados
                    item_asignatura.setText(5, str(indirectos_aprobados))
                    item_asignatura.setTextAlignment(5, Qt.AlignmentFlag.AlignRight)
                    # indirectos aprobados
                    item_asignatura.setText(6, str(aprobados))
                    item_asignatura.setTextAlignment(6, Qt.AlignmentFlag.AlignRight)
                    # Porc. Aprb.
                    item_asignatura.setText(7, f"{str((aprobados**100) // total_dependientes)} %")
                    item_asignatura.setTextAlignment(7, Qt.AlignmentFlag.AlignCenter)
                    # Nodos Directos
                    item_directos = QTreeWidgetItem()
                    item_directos.setText(0, "Directos")
                    item_asignatura.addChild(item_directos)
                    if pre_directos.find("|") != -1:
                        for directo in pre_directos.split('|'):
                            item_directo = QTreeWidgetItem()
                            item_directo.setText(0, directo.strip())
                            item_directos.addChild(item_directo)
                    else:
                        item_directo = QTreeWidgetItem()
                        item_directo.setText(0, pre_directos.strip())
                        item_directos.addChild(item_directo)
                    # Nodos indirectos
                    item_indirectos = QTreeWidgetItem()
                    item_indirectos.setText(0, "Indirectos")
                    item_asignatura.addChild(item_indirectos)
                    if pre_indirectos.find("|") != -1:
                        for indirecto in pre_indirectos.split('|'):
                            item_indirecto = QTreeWidgetItem()
                            item_indirecto.setText(0, indirecto.strip())
                            item_indirectos.addChild(item_indirecto)
                    else:
                        item_indirecto = QTreeWidgetItem()
                        item_indirecto.setText(0, pre_indirectos.strip())
                        item_indirectos.addChild(item_indirecto)
                    # agregamos la asigantura a la carrera
                    item_carrera.addChild(item_asignatura)

    def _obtener_consulta(self) -> list | None:
        datos: list | None = []

        # obtenemos la conexion a la db
        db = obtener_conexion()

        if db is None:
            return None

        sql = '''
            WITH RECURSIVE arbol(id_carrera, id_raiz, id_asignatura, profundidad) AS (
                -- nivel 1: dependientes directos
                SELECT p.id_carrera, p.id_prerequisito, p.id_asignatura, 1
                FROM Prerequisito p

                UNION ALL

                -- niveles ≥ 2: misma carrera obligatoria
                SELECT ar.id_carrera, ar.id_raiz, p.id_asignatura, ar.profundidad + 1
                FROM arbol ar
                INNER JOIN Prerequisito p
                    ON p.id_prerequisito = ar.id_asignatura
                AND p.id_carrera      = ar.id_carrera
                WHERE ar.profundidad < 20
            ),
            nodos AS (
                SELECT id_carrera, id_raiz, id_asignatura, MIN(profundidad) AS prof
                FROM arbol
                GROUP BY id_carrera, id_raiz, id_asignatura
            ),
            aprobadas AS (
                SELECT DISTINCT id_asignatura
                FROM Inscripcion
                WHERE estado = 'Aprobado'
            )
            SELECT
                c.nombre                                                    AS carrera,
                pa.codigo                                                   AS codigo,
                pa.nombre                                                   AS asignatura,

                COUNT(CASE WHEN n.prof = 1 THEN 1 END)                      AS directos,
                COUNT(CASE WHEN n.prof = 1 AND ap.id_asignatura IS NOT NULL
                        THEN 1 END)                                      AS directos_aprobados,

                COUNT(CASE WHEN n.prof > 1 THEN 1 END)                      AS indirectos,
                COUNT(CASE WHEN n.prof > 1 AND ap.id_asignatura IS NOT NULL
                        THEN 1 END)                                      AS indirectos_aprobados,

                COUNT(*)                                                    AS total_dependientes,
                COUNT(ap.id_asignatura)                                     AS total_aprobados,

                GROUP_CONCAT(CASE WHEN n.prof = 1 THEN a.nombre END, ' | ') AS prerequisito_directo,
                GROUP_CONCAT(CASE WHEN n.prof > 1 THEN a.nombre END, ' | ') AS prerequisito_indirecto

            FROM nodos n
            INNER JOIN Asignatura pa ON pa.id_asignatura = n.id_raiz
            INNER JOIN Asignatura a  ON a.id_asignatura  = n.id_asignatura
            INNER JOIN Carrera c     ON c.id_carrera     = n.id_carrera
            LEFT  JOIN aprobadas ap  ON ap.id_asignatura = n.id_asignatura
            GROUP BY n.id_carrera, c.nombre, n.id_raiz, pa.codigo, pa.nombre
            ORDER BY c.nombre, total_dependientes DESC, pa.nombre;
        '''

        # hacemos la consulta
        query = QSqlQuery(db=db)

        if not query.exec(sql):
            LOGGER.error("Error al obtener la consulta: %s", query.lastError().text())
            return None

        while query.next():
            dato: dict = {}
            carrera: str = str(query.value('carrera'))
            codigo: str = str(query.value('codigo'))
            asignatura: str = str(query.value('asignatura'))
            directos: int = int(query.value('directos'))
            directos_aprobados: int = int(query.value('directos_aprobados'))
            indirectos: int = int(query.value('indirectos'))
            indirectos_aprobados: int = int(query.value('indirectos_aprobados'))
            total_dependientes: int = int(query.value('total_dependientes'))
            total_aprobados: int = int(query.value('total_aprobados'))
            prerequisito_directo: str = str(query.value('prerequisito_directo'))
            prerequisito_indirecto: str = str(query.value('prerequisito_indirecto'))
            # cargamos los datos
            dato['carrera'] = carrera
            dato['codigo'] = codigo
            dato['asignatura'] = asignatura
            dato['directos'] = directos
            dato['directos_aprobados'] = directos_aprobados
            dato['indirectos'] = indirectos
            dato['indirectos_aproobados'] = indirectos_aprobados
            dato['total_dependientes'] = total_dependientes
            dato['total_aprobados'] = total_aprobados
            dato['prerequisito_directo'] = prerequisito_directo
            dato['prerequisito_indirecto'] = prerequisito_indirecto
            # agregamos a la lista
            datos.append(dato)

        return datos


class TarjetaMallaCurricular(QWidget):
    '''Construimos la Malla Curricular de una Carrera
    tab_name: es el nombre de la carrera,
    asignaturas: es la lista de asignaturas que tiene la carrera
    '''

    def __init__(
        self,
        id_carrera: int,
        tab_name: str = "",
        asignaturas: list | None = None,
    ):
        super().__init__()

        self.id_carrera = id_carrera
        self.tab_name = tab_name
        self.asignaturas: list | None = asignaturas

        self._crear_widget()

    def _crear_widget(self):
        # Layouts
        # --------------------------------------------------
        layout_main = QVBoxLayout()
        layout_grid = QGridLayout()
        layout_main.addLayout(layout_grid)

        if self.tab_name is None:
            return

        if self.asignaturas is None:
            return

        col: int = 0
        datos: dict = {}
        for datos in self.asignaturas:
            if datos['carrera'] == self.tab_name:
                asig = datos['asignatura']
                sem = datos['semestre']
                pre = datos['prerequisitos']
                grupo = QGroupBox(asig)
                layout_grid.addWidget(
                    grupo,
                    sem,
                    col,
                )
                self._contenido_grupo(grupo=grupo, sem=sem, pre=pre, asig=asig)
                col += 1
                if col == 5:
                    col = 0

        self.setLayout(layout_main)

    def _contenido_grupo(self, grupo: QGroupBox, sem: int, pre: int, asig: str):
        layout_v = QVBoxLayout()
        label_sem = QLabel()
        label_pre = QLabel()
        prog = QProgressBar()
        prog.setRange(0, 100)
        apro = 0
        total_pre = 0
        text_pre = ""
        datos = self._obtener_prerequistos_aprobados(
            id_carrera=self.id_carrera,
            name_asig=asig,
        )
        # Font, para el Label Prerequisitos
        font = QFont()
        font.setPointSize(8)
        if datos is not None:
            if isinstance(datos, dict):
                apro = datos.get('aprobadas', 0)
                total_pre = datos.get('total_pre', 0)
                text_pre = textwrap.shorten(
                    text=datos.get('prerequisitos', ""), width=70, placeholder="..."
                )
        if pre == 0:
            label_sem.setText(f"[ {sem:02d} ] Semestre - Sin prerequisitos ")
            label_sem.setStyleSheet(
                "color: teal;"
            )  # si no tiene prerequisto, es porque la materia esta habiltada para la inscripcion
            if self._verificar_aprobados(
                name_asig=asig
            ):  # si esta aprobada, indicamos con el color
                label_sem.setText(f"[ {sem:02d} ] Semestre - Sin prerequisitos - 🏆")
                label_sem.setStyleSheet("color: #FF5722;")
            layout_v.addWidget(label_sem)
            grupo.setLayout(layout_v)
        if pre != 0:
            label_sem.setText(
                f"[ {sem:02d} ] Semestre - Prerequisitos aprobados [ {apro:02d} de {pre:02d}]"
            )
            # actualuizamos la barra de progreso
            self._actulizar_barra_progreso(apro=apro, total_pre=total_pre, prog=prog)
            # damos el color al label
            if not self._verificar_aprobados(name_asig=asig) and prog.value() == 100:
                label_sem.setText(
                    f"[ {sem:02d} ] Semestre - Prerequisitos aprobados [ {apro:02d} de {pre:02d}]"
                )
                label_sem.setStyleSheet("color: teal;")
            if self._verificar_aprobados(name_asig=asig) and prog.value() == 100:
                label_sem.setText(
                    f"[ {sem:02d} ] Semestre - Prerequisitos aprobados [ {apro:02d} de {pre:02d}] - 🏆"
                )
                label_sem.setStyleSheet("color: #FF5722;")
            # cargamos los preresitos de la asiganturas por debajo
            label_pre.setText(text_pre)
            label_pre.setFont(font)
            label_pre.setStyleSheet("""color: DarkGrey;""")
            # agregamos los widgets
            layout_v.addWidget(label_sem)
            layout_v.addWidget(prog)
            layout_v.addWidget(label_pre)
            grupo.setLayout(layout_v)

    def _actulizar_barra_progreso(self, apro: int, total_pre: int, prog: QProgressBar):
        # La barrra de progreso tiene que mostrar cuantas materias estan aprobadas, de los
        # prerequisitos que tiene la asignatura
        valor = round(apro * 100 // total_pre)
        prog.setValue(valor)

    def _obtener_prerequistos_aprobados(
        self,
        id_carrera: int,
        name_asig: str = "",
    ) -> dict | None:
        conexion = obtener_conexion()
        if conexion is None:
            return None

        query = QSqlQuery(db=conexion)

        # hacemos la consulta a la base de datos
        sql = """WITH aprobadas_set AS (
            SELECT DISTINCT id_asignatura
            FROM Inscripcion
            WHERE estado = 'Aprobado'
        )
        SELECT
            a.nombre                                        AS asignatura,
            GROUP_CONCAT(pa.nombre, ' | ')                  AS prerequisitos,
            COUNT(CASE WHEN ap.id_asignatura IS NOT NULL
                    THEN 1 END)                          AS aprobadas,
            COUNT(*)                                        AS total_pre
        FROM Asignatura a
        INNER JOIN Prerequisito p ON p.id_asignatura  = a.id_asignatura
                                  AND p.id_carrera    = :id_carrera
        INNER JOIN Asignatura  pa ON pa.id_asignatura = p.id_prerequisito
        LEFT  JOIN aprobadas_set ap ON ap.id_asignatura = pa.id_asignatura
        GROUP BY a.id_asignatura, a.nombre
        ORDER BY a.nombre;"""

        if not query.prepare(sql):
            LOGGER.error("Error al preparar la consulta: %s", query.lastError().text())
            return None
        query.bindValue(":id_carrera", id_carrera)
        if not query.exec():
            LOGGER.error("Error al obtener la consulta: %s", query.lastError().text())
            return None

        datos: dict = {}

        while query.next():
            if str(query.value('asignatura')) == name_asig:
                datos['asignatura'] = str(query.value('asignatura'))
                datos['prerequisitos'] = str(query.value('prerequisitos'))
                datos['aprobadas'] = int(query.value('aprobadas'))
                datos['total_pre'] = int(query.value('total_pre'))
                return datos

    def _verificar_aprobados(self, name_asig: str = "") -> bool | None:
        conexion = obtener_conexion()
        if conexion is None:
            return False

        query = QSqlQuery(db=conexion)

        # hacemos la consulta
        if not query.exec('''
            SELECT a.nombre AS asignatura, i.estado AS estado FROM Asignatura a 
            INNER JOIN Inscripcion i ON a.id_asignatura = i.id_asignatura;
        '''):
            LOGGER.error("Error al obtener la consulta: %s", query.lastError().text())
            return False

        while query.next():
            if str(query.value('asignatura')) == name_asig:
                # verificamos el estado
                if str(query.value('estado')) == "Aprobado":
                    return True

        return False


class TarjetaAsignaturas(QWidget):
    def __init__(self):
        super().__init__()

        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet("""
            TarjetaAsignaturas{
                border: 1px solid Gainsboro;
                border-radius: 4px;
            }
        """)

        self._crear_widget()

    def _crear_widget(self):
        # Layouts
        # --------------------------------------------------
        layout_main = QVBoxLayout()
        self.layout_grid = QGridLayout()
        self.layout_grid.setColumnStretch(1, 1)

        # Widgets
        # --------------------------------------------------
        self.label_titulo = QLabel("Asignaturas por Carreras")
        self._setFontTitle(self.label_titulo)
        self.label_titulo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.layout_grid.addWidget(self.label_titulo, 0, 0, 1, 2)

        self.resumen_por_carrera: dict[int, QLabel] = {}
        self.barras_por_carrera: dict[int, QProgressBar] = {}
        self._cargar_asignaturas_carreras(layout=self.layout_grid)
        layout_main.addLayout(self.layout_grid)

        self.setLayout(layout_main)

    # ┌──────────────────────────────────────────────────┐
    # │ Metodos
    # └──────────────────────────────────────────────────┘
    def _cargar_asignaturas_carreras(self, layout: QGridLayout):
        fila = 1
        conexion = obtener_conexion()

        if conexion is None:
            LOGGER.error(
                "No se pudieron cargar las asignaturas: " "no hay conexión a la base de datos"
            )
            layout.addWidget(
                QLabel("No hay conexión a la base de datos."),
                fila,
                0,
                1,
                2,
            )
            return

        # hacemos la conexion, y consultamos la base de datos
        query: QSqlQuery = QSqlQuery(db=conexion)
        if not query.exec("""
            SELECT
                c.id_carrera,
                c.nombre AS carrera,
                COUNT(DISTINCT m.id_asignatura) AS total_asignaturas,
                COUNT(
                    DISTINCT CASE
                        WHEN i.estado = 'Aprobado' THEN m.id_asignatura
                    END
                ) AS asignaturas_aprobadas
            FROM Carrera c
            INNER JOIN Matricula mt ON mt.id_carrera = c.id_carrera
            LEFT JOIN Malla_Curricular m ON m.id_carrera = c.id_carrera
            LEFT JOIN Inscripcion i ON i.id_asignatura = m.id_asignatura
            GROUP BY c.id_carrera, c.nombre
            ORDER BY c.nombre
        """):
            error = query.lastError().text()
            LOGGER.error("Error al obtener las carreras y asignaturas: %s", error)
            layout.addWidget(
                QLabel("No se pudieron cargar las carreras y asignaturas."),
                fila,
                0,
                1,
                2,
            )
            return

        while query.next():
            id_carrera = int(query.value("id_carrera"))
            nombre_carrera = str(query.value("carrera"))
            total_asignaturas = int(query.value("total_asignaturas"))
            asignaturas_aprobadas = int(query.value("asignaturas_aprobadas"))
            progreso = (
                round(asignaturas_aprobadas * 100 / total_asignaturas) if total_asignaturas else 0
            )

            grupo = QGroupBox(nombre_carrera)
            layout_grupo = QVBoxLayout(grupo)
            layout_resumen = QHBoxLayout()
            layout_resumen.addWidget(QLabel("Asignaturas aprobadas:"))
            resumen = QLabel(f"{asignaturas_aprobadas} de {total_asignaturas}")
            resumen.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            layout_resumen.addWidget(resumen)
            layout_grupo.addLayout(layout_resumen)

            barra = QProgressBar()
            barra.setRange(0, 100)
            barra.setValue(progreso)
            barra.setFormat("%p%")
            barra.setAccessibleName(f"Progreso de asignaturas aprobadas en {nombre_carrera}")
            layout_grupo.addWidget(barra)
            layout.addWidget(grupo, fila, 0, 1, 2)

            self.resumen_por_carrera[id_carrera] = resumen
            self.barras_por_carrera[id_carrera] = barra
            fila += 1

        if fila == 1:
            layout.addWidget(QLabel("No hay carreras registradas."), fila, 0, 1, 2)

    def _setFontTitle(self, label: QLabel):
        font_titulo = QFont()
        font_titulo.setItalic(True)
        font_titulo.setPointSize(12)
        font_titulo.setUnderline(True)
        font_titulo.setBold(True)
        label.setFont(font_titulo)


class TarjetaCarrera(QWidget):
    def __init__(self, carrera: dict | None = None):
        super().__init__()

        self.carrera = carrera

        self._crear_widget()
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet("""
            TarjetaCarrera{
                border: 1px solid Gainsboro;
                border-radius: 4px;
            }
        """)

    def _crear_widget(self):
        # Layouts
        # --------------------------------------------------
        layout_main = QVBoxLayout()
        layout_carrera = QGridLayout()
        layout_main.addLayout(layout_carrera)

        # Widgets
        # --------------------------------------------------

        if self.carrera is None:
            self.setLayout(layout_main)
            return

        font_titulo = QFont()
        font_titulo.setItalic(True)
        font_titulo.setPointSize(12)
        font_titulo.setUnderline(True)
        font_titulo.setBold(True)

        # muestra el nombre la carrera
        self.label_carrera = QLabel(self.carrera['nombre'])
        self.label_carrera.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.label_carrera.setFont(font_titulo)
        layout_carrera.addWidget(self.label_carrera, 0, 0, 1, 2)

        self.label_codigo = QLabel("Código:")
        self.valor_codigo = QLabel(str(self.carrera.get("codigo") or "Sin código"))
        layout_carrera.addWidget(self.label_codigo, 1, 0)
        layout_carrera.addWidget(self.valor_codigo, 1, 1)

        self.label_titulacion = QLabel("Titulación:")
        self.valor_titulacion = QLabel(str(self.carrera.get("titulacion") or "No especificada"))
        layout_carrera.addWidget(self.label_titulacion, 2, 0)
        layout_carrera.addWidget(self.valor_titulacion, 2, 1)

        self.label_duracion = QLabel("Duración (años):")
        self.valor_duracion = QLabel(str(self.carrera.get("duracion") or "No especificada"))
        layout_carrera.addWidget(self.label_duracion, 3, 0)
        layout_carrera.addWidget(self.valor_duracion, 3, 1)

        self.label_duracion_extendida = QLabel("Duración extendida (años):")
        self.valor_duracion_extendida = QLabel(str(self.carrera.get("duracion_extendida", 0)))
        layout_carrera.addWidget(self.label_duracion_extendida, 4, 0)
        layout_carrera.addWidget(self.valor_duracion_extendida, 4, 1)

        self.label_plan = QLabel("Plan:")
        self.valor_plan = QLabel(str(self.carrera.get("plan") or "No especificado"))
        layout_carrera.addWidget(self.label_plan, 5, 0)
        layout_carrera.addWidget(self.valor_plan, 5, 1)

        self.label_matriculacion = QLabel("Año de matriculación:")
        matriculacion = self.carrera.get("matriculacion")
        self.valor_matriculacion = QLabel(
            str(matriculacion) if matriculacion else "No especificado"
        )
        layout_carrera.addWidget(self.label_matriculacion, 6, 0)
        layout_carrera.addWidget(self.valor_matriculacion, 6, 1)
        for valor in (
            self.valor_codigo,
            self.valor_titulacion,
            self.valor_duracion,
            self.valor_duracion_extendida,
            self.valor_plan,
            self.valor_matriculacion,
        ):
            valor.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        layout_carrera.setColumnStretch(1, 1)

        self.label_progreso_duracion = QLabel()
        self.barra_progreso_duracion = QProgressBar()
        self.barra_progreso_duracion.setRange(0, 100)
        self.label_progreso_extendida = QLabel()
        self.barra_progreso_extendida = QProgressBar()
        self.barra_progreso_extendida.setRange(0, 100)
        layout_carrera.addWidget(self.label_progreso_duracion, 7, 0, 1, 2)
        layout_carrera.addWidget(self.barra_progreso_duracion, 8, 0, 1, 2)
        layout_carrera.addWidget(self.label_progreso_extendida, 9, 0, 1, 2)
        layout_carrera.addWidget(self.barra_progreso_extendida, 10, 0, 1, 2)
        self._actualizar_progreso()

        self.setLayout(layout_main)

    def _actualizar_progreso(self):
        if self.carrera is None:
            return

        duracion = self._entero(self.carrera.get("duracion"))
        duracion_extendida = self._entero(self.carrera.get("duracion_extendida")) or 0
        anio_matriculacion = self._entero(self.carrera.get("matriculacion"))

        if duracion is None or duracion <= 0 or anio_matriculacion is None:
            self.barra_progreso_duracion.setValue(0)
            self.barra_progreso_extendida.setValue(0)
            self.label_progreso_duracion.setText(
                "Plazo base: no disponible sin duración y año de matriculación"
            )
            self.label_progreso_extendida.setText(
                "Plazo extendido: no disponible sin duración y año de matriculación"
            )
            return

        anios_transcurridos = max(date.today().year - anio_matriculacion, 0)
        progreso_base = min(round(anios_transcurridos * 100 / duracion), 100)
        anios_restantes_base = max(duracion - anios_transcurridos, 0)
        self.barra_progreso_duracion.setValue(progreso_base)
        self.label_progreso_duracion.setText(
            f"Plazo base: {'Queda' if anios_restantes_base == 1 else 'Quedan'} "
            f"{anios_restantes_base} "
            f"{'año' if anios_restantes_base == 1 else 'años'}"
        )

        if duracion_extendida <= 0:
            self.barra_progreso_extendida.setValue(0)
            self.label_progreso_extendida.setText(
                f"Plazo extendido: no configurado; quedan {anios_restantes_base} "
                "años del plazo base"
            )
            return

        anios_extension_transcurridos = min(
            max(anios_transcurridos - duracion, 0),
            duracion_extendida,
        )
        progreso_extendido = round(anios_extension_transcurridos * 100 / duracion_extendida)
        anios_restantes_totales = max(
            duracion + duracion_extendida - anios_transcurridos,
            0,
        )
        self.barra_progreso_extendida.setValue(progreso_extendido)
        self.label_progreso_extendida.setText(
            f"Plazo extendido: {'Queda' if anios_restantes_totales == 1 else 'Quedan'} "
            f"{anios_restantes_totales} "
            f"{'año' if anios_restantes_totales == 1 else 'años'} para el plazo final"
        )

    @staticmethod
    def _entero(valor: object) -> int | None:
        if isinstance(valor, int):
            return valor
        if isinstance(valor, str):
            try:
                return int(valor)
            except ValueError:
                return None
        return None
