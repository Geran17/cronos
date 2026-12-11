from PySide6.QtCore import QUrl


def normalizar_url_sitio(valor: str) -> QUrl | None:
    url = QUrl(valor.strip())
    if (
        not url.isValid()
        or url.scheme().casefold() not in {"http", "https"}
        or not url.host()
    ):
        return None
    return url
