"""Resolve QGIS UI language once per plugin load, before any
background work."""

from .catalog import EN


def language(locale):
    return (
        "ja"
        if str(locale)
        .strip()
        .lower()
        .replace("-", "_")
        .split("_")[0]
        .split(".")[0]
        == "ja"
        else "en"
    )


def qgis_locale():
    try:
        from qgis.core import QgsApplication, QgsSettings
        from qgis.PyQt.QtCore import QLocale
    except ImportError:
        return "en"
    app = QgsApplication.instance()
    if app is not None:
        current = getattr(app, "translation", None)
        actual = current() if callable(current) else current
        if actual:
            return str(actual)
        settings = QgsSettings()
        if settings.value("locale/overrideFlag", False, type=bool):
            configured = settings.value("locale/userLocale", "")
            if configured:
                return configured
        fallback = getattr(QgsApplication, "locale", None)
        value = fallback() if callable(fallback) else None
        if value:
            return value
    return QLocale.system().name()


LANGUAGE = language(qgis_locale())


def tr(text):
    (
        "Translate catalog keys only. Interpolation of user data comes "
        "afterwards."
    )
    return text if LANGUAGE == "ja" else EN.get(text, text)


# Historic values are retained in analytical files. Translate only when read
# for display.
def stored_status(text):
    for key in (
        "単日・暫定",
        "確認根拠あり",
        "暫定プレビュー（領域または高さ基準未確認）",
        "観測支持域採用・高さ根拠あり（全河道ではありません）",
    ):
        if text in (key, EN[key]):
            return tr(key)
    return text


def bi(ja, en):
    """Paired labels for import, review and cartography."""
    return ja if LANGUAGE == "ja" else en
