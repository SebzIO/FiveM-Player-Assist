"""Interface translations.

The English text is the key: `tr("Added detection: {name}", name=...)` looks the text
up in the current language's catalog (ui/locales/<code>.py) and falls back to English
when a translation is missing, so an incomplete catalog never breaks the app.

The language is chosen once at startup (see `install`): the user's setting, or the
Windows display language when the setting is "auto". Changing it takes a restart.
"""
from __future__ import annotations

from PySide6.QtCore import QLocale, QTranslator

from ui.locales import es, fr, pt_BR, ro, tr as tr_locale

AUTO = "auto"
DEFAULT_LANGUAGE = "en"

# Shown in the language picker in each language's own name.
LANGUAGE_NAMES: dict[str, str] = {
    "en": "English",
    "es": "Español",
    "fr": "Français",
    "pt-BR": "Português (Brasil)",
    "ro": "Română",
    "tr": "Türkçe",
}

CATALOGS: dict[str, dict[str, str]] = {
    "en": {},
    "es": es.TRANSLATIONS,
    "fr": fr.TRANSLATIONS,
    "pt-BR": pt_BR.TRANSLATIONS,
    "ro": ro.TRANSLATIONS,
    "tr": tr_locale.TRANSLATIONS,
}

# Texts Qt draws itself on the standard buttons this app uses; catalogs translate them too.
QT_STANDARD_TEXTS = ("OK", "&OK", "Save", "Cancel", "Close", "Discard", "&Yes", "&No")

_current_language = DEFAULT_LANGUAGE
_catalog: dict[str, str] = {}
_qt_translator: QTranslator | None = None


def language_for_locale(name: str) -> str | None:
    """Map a locale name such as 'es-MX', 'pt_PT' or 'tr' to a supported language."""
    base = name.replace("_", "-").split("-", 1)[0].lower()
    if base == "pt":
        return "pt-BR"  # the only Portuguese translation
    return base if base in LANGUAGE_NAMES else None


def detect_system_language() -> str:
    """The first supported language in the system's UI language list, else English."""
    for name in QLocale.system().uiLanguages():
        language = language_for_locale(name)
        if language:
            return language
    return DEFAULT_LANGUAGE


def resolve_language(setting: str) -> str:
    """The language to use for a config value: a language code, or 'auto'."""
    if setting in LANGUAGE_NAMES:
        return setting
    return detect_system_language()


def set_language(language: str) -> None:
    global _current_language, _catalog
    _current_language = language if language in LANGUAGE_NAMES else DEFAULT_LANGUAGE
    _catalog = CATALOGS[_current_language]


def current_language() -> str:
    return _current_language


def tr(text: str, **values: object) -> str:
    translated = _catalog.get(text) or text
    return translated.format(**values) if values else translated


class _QtTextTranslator(QTranslator):
    """Translates the texts Qt draws itself, such as standard dialog buttons (OK, Cancel, Yes...)."""

    def translate(self, context, source_text, disambiguation=None, n=-1):  # noqa: N802 - Qt API
        if context in ("QPlatformTheme", "QDialogButtonBox", "QMessageBox", "QProgressDialog"):
            translated = _catalog.get(source_text)
            if translated:
                return translated
        # Not translated: give back Qt's own English text. An empty string would count
        # as a translation and leave the button blank.
        return source_text


def install(app, setting: str) -> str:
    """Choose the language for this run and hook Qt's own texts into it. Returns the language used."""
    global _qt_translator
    set_language(resolve_language(setting))
    if _qt_translator is None:
        _qt_translator = _QtTextTranslator(app)
        app.installTranslator(_qt_translator)
    return _current_language
