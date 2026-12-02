"""Read RuneLite handoffs from native Jagex Launcher, Bolt and custom homes."""
from dataclasses import dataclass, field
import hashlib
import os
from pathlib import Path
import re

JX_KEYS = ('JX_CHARACTER_ID', 'JX_SESSION_ID', 'JX_DISPLAY_NAME',
           'JX_ACCESS_TOKEN', 'JX_REFRESH_TOKEN')
MAX_CREDENTIAL_BYTES = 1024 * 1024


def xdg(environ, key, fallback):
    value = environ.get(key, '')
    return Path(value) if value and Path(value).is_absolute() else Path(fallback)


def credential_paths(home, environ, extra):
    home = Path(home)
    data = xdg(environ, 'XDG_DATA_HOME', home / '.local/share')
    # Native Jagex Launcher leaves RuneLite's Java user.home unchanged.
    paths = [home / '.runelite/credentials.properties',
             data / 'bolt-launcher/.runelite/credentials.properties',
             home / '.var/app/com.adamcake.Bolt/data/bolt-launcher/.runelite/credentials.properties']
    paths.extend(Path(p).expanduser() for p in extra if p)
    return list(dict.fromkeys(paths))


def executable_candidates(home, environ):
    data = xdg(environ, 'XDG_DATA_HOME', Path(home) / '.local/share')
    return [data / 'Jagex Launcher/games/runelite/RuneLite.AppImage',
            Path(home) / '.local/opt/runelite/RuneLite.AppImage',
            Path(home) / 'Applications/RuneLite.AppImage']


def unescape_java(text):
    def replace(match):
        value = match.group(1)
        if value.startswith('u') and len(value) == 5:
            try:
                return chr(int(value[1:], 16))
            except ValueError:
                pass
        return {'t': '\t', 'n': '\n', 'r': '\r', 'f': '\f'}.get(value, value)
    return re.sub(r'\\(u[0-9a-fA-F]{4}|.)', replace, text)


def parse_properties(text):
    props, pending = {}, ''
    for physical in text.splitlines():
        line = pending + physical.lstrip()
        trailing = len(line) - len(line.rstrip('\\'))
        if trailing % 2:
            pending = line[:-1]
            continue
        pending = ''
        if not line or line[0] in '#!':
            continue
        match = re.match(r'((?:\\.|[^\\=:\s])*)\s*[=:]?\s*(.*)$', line)
        if match:
            props[unescape_java(match[1])] = unescape_java(match[2])
    return props


@dataclass(repr=False)
class Capture:
    source: str
    fingerprint: str
    props: dict = field(repr=False)


class CaptureScanner:
    def __init__(self, paths, proc=Path('/proc'), uid=None):
        self.paths = list(paths)
        self.proc = Path(proc)
        self.uid = os.getuid() if uid is None else uid
        self.accepted = {}
        self.suppressed = set()
        self.warnings = []

    def accept(self, event):
        self.accepted[event.source] = event.fingerprint

    def suppress(self, character_id):
        self.suppressed.add(character_id)

    def _event(self, source, raw, props, identity=''):
        if not props.get('JX_SESSION_ID') or not props.get('JX_CHARACTER_ID'):
            return None
        if props['JX_CHARACTER_ID'] in self.suppressed:
            return None
        fingerprint = hashlib.sha256(identity.encode() + raw).hexdigest()
        if self.accepted.get(source) == fingerprint:
            return None
        return Capture(source, fingerprint, {k: props.get(k, '') for k in JX_KEYS})

    def scan(self):
        self.warnings = []
        events, paths, processes = [], set(self.paths), []
        live_sources = set()
        try:
            entries = list(self.proc.iterdir())
        except OSError:
            entries = []
            self.warnings.append('Cannot read /proc. Check process permissions or add a credential file in Settings.')
        for entry in entries:
            if not entry.name.isdigit():
                continue
            try:
                if entry.stat().st_uid != self.uid:
                    continue
                args = (entry / 'cmdline').read_bytes()[:MAX_CREDENTIAL_BYTES].decode(errors='replace').split('\0')
                if not any('runelite' in arg.lower() for arg in args):
                    continue
                for arg in args:
                    if arg.startswith('-Duser.home='):
                        home = Path(arg.split('=', 1)[1])
                        if home.is_absolute():
                            paths.add(home / '.runelite/credentials.properties')
                stat = (entry / 'stat').read_text()
                identity = stat.rsplit(')', 1)[1].split()[19]
                raw = (entry / 'environ').read_bytes()[:MAX_CREDENTIAL_BYTES]
                env = dict(item.split('=', 1) for item in raw.decode(errors='replace').split('\0') if '=' in item)
                source = 'process:' + entry.name
                live_sources.add(source)
                event = self._event(source, raw, env, identity)
                if event:
                    processes.append(event)
            except PermissionError:
                self.warnings.append('A RuneLite process is unreadable. Check /proc permissions or configure a credential file.')
            except (OSError, IndexError, ValueError):
                continue
        # Read files first: a fresh launcher handoff takes precedence over old file credentials.
        for path in sorted(paths):
            try:
                with path.open('rb') as stream:
                    raw = stream.read(MAX_CREDENTIAL_BYTES + 1)
                if len(raw) > MAX_CREDENTIAL_BYTES:
                    self.warnings.append('A credential file is too large to read. Check Settings.')
                    continue
                event = self._event('file:' + str(path), raw, parse_properties(raw.decode('utf-8-sig')))
                if event:
                    events.append(event)
            except FileNotFoundError:
                continue
            except (OSError, UnicodeError):
                self.warnings.append('A credential file could not be read. Check file access in Settings.')
        self.accepted = {k: v for k, v in self.accepted.items()
                         if not k.startswith('process:') or k in live_sources}
        return events + processes
