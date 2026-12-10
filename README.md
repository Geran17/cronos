# Cronos

Cronos es una aplicación de escritorio para organizar información académica
universitaria. Permite administrar facultades, carreras, profesores,
asignaturas, tipos de actividades, prerrequisitos y mallas curriculares,
además de gestionar información del estudiante, matrículas e inscripciones.
El color elegido para cada tipo de actividad se guarda en `crono.ini`.

La interfaz está desarrollada con PySide6 y los datos se almacenan en SQLite.

## Requisitos

- Python 3.14, según la versión declarada en `Pipfile`.
- Pipenv.

## Instalación y ejecución

Desde la raíz del repositorio:

```bash
pipenv sync --dev
pipenv run python src/cronos.py
```

La aplicación crea su configuración y base de datos en el directorio de
configuración del usuario:

- Linux: `~/.config/cronos`
- macOS: `~/Library/Application Support/cronos`
- Windows: `%APPDATA%\cronos`

La aplicación recuerda el tamaño y la posición de cada diálogo modal y los
restaura cuando vuelve a abrirse.

Las tablas ajustan sus columnas al contenido, permiten ordenar desde los
encabezados y alinean los valores numéricos a la derecha.

## Importar actividades desde CSV

En la vista de actividades, usa **Importar CSV** y selecciona la inscripción a
la que pertenecen las actividades antes de elegir el archivo. El CSV debe
incluir los encabezados `titulo` y `tipo`; el tipo puede ser su nombre o sus
siglas. También admite las columnas opcionales `descripcion`, `fecha_inicio`,
`fecha_limite`, `fecha_entrega`, `puntaje` y `estado`. Las fechas usan el
formato `AAAA-MM-DD`; si se indican inicio y límite, los días de desarrollo se
calculan automáticamente. El diálogo **Agregar y continuar** conserva la
inscripción y las fechas seleccionadas al guardar cada actividad. El estado
predeterminado en el CSV es `Pendiente`.

Ejemplo:

```csv
titulo,tipo,fecha_inicio,fecha_limite,puntaje,estado
Examen parcial,EX,2025-04-01,2025-04-08,20,Pendiente
```

## Importar el calendario académico desde CSV

En la vista **Calendario Académico**, pulsa **Importar CSV** y selecciona el
archivo. Se aceptan archivos UTF-8 (con o sin BOM) separados por comas o punto
y coma. Los encabezados no distinguen mayúsculas de minúsculas.

El CSV debe incluir estas columnas:

- `facultad`: nombre o sigla de una facultad existente; la coincidencia no
  distingue mayúsculas de minúsculas.
- `periodo_academico`: período, por ejemplo `2026-1`.
- `actividad`: nombre de la actividad.
- `fecha_inicio`: fecha obligatoria en formato `AAAA-MM-DD`.

Son opcionales `fecha_fin`, `hora`, `detalle` y `texto_original`. La fecha de
fin, si se indica, debe usar el mismo formato y no puede ser anterior a la
fecha de inicio. Todas las filas se validan antes de guardar y se importan en
una única transacción; si ocurre un error, no se importa ninguna fila.

Ejemplo de uso:

```csv
facultad,periodo_academico,actividad,fecha_inicio,fecha_fin,hora,detalle,texto_original
FC,2026-1,Inicio de clases,2026-03-02,,09:00,Comienzo del período académico,Calendario institucional 2026
Facultad de Ciencias,2026-1,Exámenes finales,2026-06-22,2026-07-03,,Período de evaluaciones,Calendario institucional 2026
```

## Importar el calendario institucional desde CSV

En la vista **Calendario Institucional**, pulsa **Importar CSV** y selecciona
el archivo. Se aceptan archivos UTF-8 (con o sin BOM) separados por comas o
punto y coma. Los encabezados no distinguen mayúsculas de minúsculas.

El CSV debe incluir estas columnas:

- `facultad`: nombre o sigla de una facultad existente; la coincidencia no
  distingue mayúsculas de minúsculas.
- `fecha_inicio`: fecha obligatoria en formato `AAAA-MM-DD`.
- `descripcion`: descripción del evento.
- `tipo_evento`: categoría del evento.

Son opcionales `fecha_fin`, `es_fijo`, `estado`, `observaciones` y
`fecha_registro`. Las fechas deben usar `AAAA-MM-DD`; la fecha de fin no puede
ser anterior al inicio. `es_fijo` acepta `sí`/`no` o `1`/`0` y, si se omite,
su valor predeterminado es `no`. Si `estado` se omite o queda vacío, se usa
`Activo`. Todas las filas se validan antes de guardar y se importan en una
única transacción; si ocurre un error, no se importa ninguna fila.

Ejemplo de uso:

```csv
facultad,fecha_inicio,fecha_fin,descripcion,tipo_evento,es_fijo,estado,observaciones,fecha_registro
FC,2026-08-15,2026-08-15,Aniversario de la institución,Feriado,sí,Activo,Se repite cada año,2026-01-10
Facultad de Ciencias,2026-12-24,,Víspera de Navidad,Institucional,no,Programado,,2026-02-01
```

## Pruebas

```bash
pipenv run pytest
```

## Estructura del proyecto

- `src/interfaz/pyside6/`: ventanas y componentes de la interfaz gráfica.
- `src/nucleo/`: modelos de datos, acceso a SQLite y servicios.
- `src/utilidades/`: configuración y registro de eventos.
- `scripts/`: esquemas SQL de la base de datos.
- `data/`: scripts SQL con datos académicos iniciales.
- `tests/`: pruebas automatizadas.
