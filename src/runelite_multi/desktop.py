"""Install an application-menu entry for this Python environment, without root."""
import os
from pathlib import Path
import sys

from .capture import xdg
from .core import APP_ID


def quote_exec(value):
    if any(c in value for c in '\n\r\0='):
        raise ValueError('The Python executable path cannot contain newlines, NUL or equals signs.')
    value = value.replace('%', '%%')
    value = ''.join('\\' + c if c in '\\"`$' else c for c in value)
    return '"' + value.replace('\\', '\\\\') + '"'


def locations():
    data = xdg(os.environ, 'XDG_DATA_HOME', Path.home() / '.local/share')
    return (data / 'applications' / (APP_ID + '.desktop'),
            data / 'icons/hicolor/scalable/apps' / (APP_ID + '.svg'))


def install(python=None):
    executable = quote_exec(python or sys.executable)
    desktop, icon = locations()
    icon.parent.mkdir(parents=True, exist_ok=True)
    icon.write_bytes(Path(__file__).with_name('icon.svg').read_bytes())
    desktop.parent.mkdir(parents=True, exist_ok=True)
    desktop.write_text('[Desktop Entry]\nType=Application\nName=RuneLite Multi\n'
                       'Comment=Launch RuneLite characters across your Jagex accounts\n'
                       f'Exec={executable} -m runelite_multi\nIcon={APP_ID}\n'
                       'Terminal=false\nCategories=Game;\nStartupNotify=true\n', encoding='utf-8')
    return desktop


def uninstall():
    for path in locations():
        path.unlink(missing_ok=True)
