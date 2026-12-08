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
