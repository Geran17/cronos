from pathlib import Path


def obtener_directorio_configuracion(
    sistema: str,
    directorio_usuario: str | Path | None = None,
) -> Path:
    ruta_usuario = (
        Path(directorio_usuario)
        if directorio_usuario is not None
        else Path.home()
    )
    if sistema == "Windows":
        return ruta_usuario.joinpath("AppData", "Roaming", "cronos")
    if sistema == "Linux":
        return ruta_usuario.joinpath(".config", "cronos")
    if sistema == "Darwin":
        return ruta_usuario.joinpath("Library", "Application Support", "cronos")
    raise ValueError(f"Sistema operativo no soportado: {sistema}")
