"""Private session storage and ordinary RuneLite launches.

Store is owned by a single application worker. No UI thread mutates it.
"""
from contextlib import contextmanager
from dataclasses import dataclass, field, replace
from datetime import datetime
import fcntl
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import urllib.error
import urllib.request

from .capture import executable_candidates, xdg

APP_ID = 'runelite-multi-community'
ACCOUNTS_URL = 'https://auth.jagex.com/game-session/v1/accounts'


class AppError(RuntimeError):
    """A message safe to display without exposing service responses or credentials."""


class InvalidSecret(AppError):
    """One corrupt wallet item; other characters remain usable."""


def now():
    return datetime.now().astimezone().isoformat(timespec='microseconds')


def data_directory():
    return xdg(os.environ, 'XDG_DATA_HOME', Path.home() / '.local/share') / APP_ID


def private_directory(path):
    path.mkdir(parents=True, exist_ok=True, mode=0o700)
    if path.is_symlink() or path.stat().st_uid != os.getuid():
        raise AppError('Application data directory must be owned by you and must not be a symlink.')
    path.chmod(0o700)


def atomic_json(path, data):
    private_directory(path.parent)
    fd, name = tempfile.mkstemp(prefix='.write-', dir=path.parent)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as stream:
            json.dump(data, stream, indent=2, ensure_ascii=True)
            stream.write('\n')
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(name, path)
    finally:
        if os.path.exists(name):
            os.unlink(name)


@contextmanager
def instance_lock(directory):
    private_directory(directory)
    fd = os.open(directory / 'instance.lock', os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise AppError('RuneLite Multi is already running for this data directory.') from None
        yield
    finally:
        os.close(fd)


class SecretStore:
    """The community namespace never reads or writes the original app's wallet entries."""
    def _run(self, operation, cid, value=None):
        args = ['secret-tool', operation]
        if operation == 'store':
            args += ['--label', 'RuneLite Multi community session']
        args += ['application', APP_ID, 'character', cid]
        try:
            result = subprocess.run(args, input=value, text=True, capture_output=True, timeout=30)
        except FileNotFoundError:
            raise AppError('Install secret-tool (libsecret tools) and enable a Secret Service wallet.') from None
        except (OSError, subprocess.TimeoutExpired):
            raise AppError('The desktop wallet did not respond. Unlock it and try again.') from None
        if result.returncode:
            if operation in ('lookup', 'clear') and result.returncode == 1 and not result.stderr.strip():
                return None
            raise AppError('Cannot access the desktop wallet. Unlock it and try again.')
        return result.stdout

    def get(self, cid):
        value = self._run('lookup', cid)
        if not value or not value.strip():
            return None
        try:
            tokens = json.loads(value)
            if not isinstance(tokens, dict) or any(not isinstance(v, str) for v in tokens.values()):
                raise ValueError
            return tokens
        except (ValueError, TypeError):
            raise InvalidSecret('A saved wallet entry is invalid. Remove the character and capture it again.') from None

    def put(self, cid, tokens):
        self._run('store', cid, json.dumps(tokens))

    def delete(self, cid):
        self._run('clear', cid)


@dataclass
class Account:
    character_id: str
    display_name: str = ''
    session_id: str = field(default='', repr=False)
    access_token: str = field(default='', repr=False)
    refresh_token: str = field(default='', repr=False)
    captured_at: str = ''
    last_launched: str = ''
    source: str = ''
    status: str = 'Saved'

    @property
    def label(self):
        return self.display_name or 'Character ' + self.character_id[-6:]

    def tokens(self):
        return {'sessionId': self.session_id, 'accessToken': self.access_token,
                'refreshToken': self.refresh_token}

    def metadata(self):
        return {'characterId': self.character_id, 'displayName': self.display_name,
                'capturedAt': self.captured_at, 'lastLaunched': self.last_launched, 'source': self.source}


def default_settings():
    candidates = executable_candidates(Path.home(), os.environ)
    executable = next((str(p) for p in candidates if p.is_file() and os.access(p, os.X_OK)), '')
    return {'executable': executable or shutil.which('runelite') or '',
            'credentialFiles': [], 'captureEnabled': True}


def validate_settings(value):
    if not isinstance(value, dict):
        raise ValueError
    settings = default_settings()
    settings.update({k: v for k, v in value.items() if k in settings})
    if not isinstance(settings['executable'], str) or type(settings['captureEnabled']) is not bool:
        raise ValueError
    paths = settings['credentialFiles']
    if not isinstance(paths, list) or any(not isinstance(p, str) or not Path(p).is_absolute() for p in paths):
        raise ValueError
    return settings


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise urllib.error.HTTPError(req.full_url, code, 'Redirect refused', headers, fp)


def fetch_characters(session_id):
    request = urllib.request.Request(ACCOUNTS_URL, headers={'Authorization': 'Bearer ' + session_id})
    with urllib.request.build_opener(NoRedirect).open(request, timeout=15) as response:
        raw = response.read(1024 * 1024 + 1)
    if len(raw) > 1024 * 1024:
        raise ValueError('Response too large')
    return json.loads(raw)


class Store:
    def __init__(self, directory=None, wallet=None):
        self.directory = Path(directory) if directory is not None else data_directory()
        self.path = self.directory / 'accounts.json'
        self.wallet = wallet if wallet is not None else SecretStore()
        self.accounts = {}
        self.settings = default_settings()
        self.receipts = {}
        self.ready = False

    def load(self):
        self.ready = False
        accounts = {}
        settings, receipts = default_settings(), {}
        try:
            if self.path.exists():
                data = json.loads(self.path.read_text(encoding='utf-8'))
                if not isinstance(data, dict) or data.get('version') != 1:
                    raise ValueError
                settings = validate_settings(data.get('settings', {}))
                receipts = data.get('captureReceipts', {})
                if not isinstance(receipts, dict):
                    raise ValueError
                for source, receipt in receipts.items():
                    if (not isinstance(source, str) or not isinstance(receipt, dict)
                            or set(receipt) != {'fingerprint', 'characterId'}
                            or any(not isinstance(v, str) for v in receipt.values())):
                        raise ValueError
                rows = data['accounts']
                if not isinstance(rows, list):
                    raise ValueError
                for row in rows:
                    if not isinstance(row, dict) or any(not isinstance(v, str) for v in row.values()):
                        raise ValueError
                    cid = row['characterId']
                    if not cid or cid in accounts:
                        raise ValueError
                    accounts[cid] = Account(cid, row.get('displayName', ''),
                                            captured_at=row.get('capturedAt', ''),
                                            last_launched=row.get('lastLaunched', ''), source=row.get('source', ''))
        except (OSError, ValueError, KeyError, TypeError):
            raise AppError('Cannot read saved data. Back up accounts.json and repair it before restarting; it has not been overwritten.') from None
        for account in accounts.values():
            try:
                secret = self.wallet.get(account.character_id)
            except InvalidSecret:
                account.status = 'Invalid wallet entry - remove or recapture'
                continue
            if secret:
                account.session_id = secret.get('sessionId', '')
                account.access_token = secret.get('accessToken', '')
                account.refresh_token = secret.get('refreshToken', '')
            if not account.session_id:
                account.status = 'No saved session'
        self.accounts, self.settings, self.receipts = accounts, settings, receipts
        self.ready = True

    def save(self):
        if not self.ready:
            raise AppError('Saved data is not loaded. Retry loading before making changes.')
        atomic_json(self.path, {'version': 1, 'settings': self.settings,
                               'captureReceipts': self.receipts,
                               'accounts': [a.metadata() for a in self.accounts.values()]})

    def update_settings(self, settings):
        try:
            validated = validate_settings(settings)
        except ValueError:
            raise AppError('Settings are invalid. Choose absolute credential-file paths.') from None
        previous, self.settings = self.settings, validated
        try:
            self.save()
        except Exception:
            self.settings = previous
            raise

    def capture(self, props, source='Launcher handoff', receipt=None):
        if not self.ready:
            raise AppError('Load saved data before capturing.')
        cid, sid = props.get('JX_CHARACTER_ID'), props.get('JX_SESSION_ID')
        if not isinstance(cid, str) or not isinstance(sid, str) or not cid or not sid:
            raise AppError('Capture is missing a character or session ID.')
        if any(not isinstance(v, str) or '\0' in v for v in props.values()):
            raise AppError('Capture contains invalid credential values.')
        old = self.accounts.get(cid)
        account = Account(cid, props.get('JX_DISPLAY_NAME') or (old.display_name if old else ''), sid,
                          props.get('JX_ACCESS_TOKEN', ''), props.get('JX_REFRESH_TOKEN', ''),
                          now(), old.last_launched if old else '', source)
        changed = old is None or old.tokens() != account.tokens() or old.display_name != account.display_name
        self.wallet.put(cid, account.tokens())
        if not changed:
            account.captured_at = old.captured_at
        self.accounts[cid] = account
        previous_receipts = self.receipts.copy()
        if receipt:
            self.receipts[receipt[0]] = {'fingerprint': receipt[1], 'characterId': cid}
        try:
            self.save()
        except Exception:
            if old:
                self.accounts[cid] = old
            else:
                del self.accounts[cid]
            self.receipts = previous_receipts
            raise
        return changed

    def remove(self, cid):
        account = self.accounts[cid]
        self.wallet.delete(cid)
        del self.accounts[cid]
        previous_receipts = self.receipts.copy()
        # Forget this source only: other live clients must not replay old sessions.
        self.receipts = {source: receipt for source, receipt in self.receipts.items()
                         if receipt['characterId'] != cid}
        try:
            self.save()
        except Exception:
            self.receipts = previous_receipts
            self.accounts[cid] = replace(account, session_id='', access_token='', refresh_token='', status='No saved session')
            raise

    def check_sessions(self, fetch=fetch_characters, excluded=()):
        groups = {}
        for account in list(self.accounts.values()):
            if account.session_id:
                groups.setdefault(account.session_id, []).append(account)
            else:
                account.status = 'No saved session'
        resolved = set(excluded)
        # Prefer the most recently captured working session. An account response
        # is authoritative about which characters that session can play.
        ordered = sorted(groups.items(), key=lambda item: max(a.captured_at for a in item[1]), reverse=True)
        for session, members in ordered:
            members = [a for a in members if a.character_id not in resolved]
            if not members:
                continue
            try:
                characters = fetch(session)
                if not isinstance(characters, list) or any(not isinstance(c, dict) for c in characters):
                    raise ValueError
                for c in characters:
                    if not isinstance(c.get('accountId'), str) or not c['accountId'] or not isinstance(c.get('displayName', ''), str):
                        raise ValueError
            except urllib.error.HTTPError as error:
                error.close()
                status = 'Expired - launch again in your launcher' if error.code in (401, 403) else 'Jagex returned an error'
                for account in members:
                    account.status = status
                continue
            except (urllib.error.URLError, TimeoutError, OSError):
                for account in members:
                    account.status = 'Could not reach Jagex'
                continue
            except (ValueError, TypeError):
                for account in members:
                    account.status = 'Unexpected Jagex response'
                continue
            returned = {c['accountId'] for c in characters}
            for account in members:
                account.status = 'OK' if account.character_id in returned else 'Character not in this session'
            for character in characters:
                cid = character['accountId']
                if cid in resolved:
                    continue
                existing = self.accounts.get(cid)
                if not existing or existing.session_id != session:
                    first = members[0]
                    self.capture({'JX_CHARACTER_ID': cid, 'JX_SESSION_ID': session,
                                  'JX_DISPLAY_NAME': character.get('displayName', ''),
                                  'JX_ACCESS_TOKEN': first.access_token, 'JX_REFRESH_TOKEN': first.refresh_token},
                                 'Session check')
                    self.accounts[cid].status = 'OK'
                elif character.get('displayName'):
                    existing.display_name = character['displayName']
                resolved.add(cid)
        self.save()

    def snapshot(self):
        # Only metadata crosses from the worker into the GUI thread.
        groups, rows = {}, []
        for account in self.accounts.values():
            if account.session_id:
                groups.setdefault(account.session_id, str(len(groups) + 1))
                group = groups[account.session_id]
            else:
                group = '?'
            rows.append({**account.metadata(), 'label': account.label, 'group': group, 'status': account.status})
        return {'accounts': rows, 'settings': {**self.settings, 'credentialFiles': list(self.settings['credentialFiles'])}}


def launch(account, executable):
    if not account.session_id:
        raise AppError('No saved session. Press Play in Jagex Launcher or Bolt to capture this character again.')
    path = Path(executable).expanduser()
    if not executable or not path.is_absolute() or not path.is_file() or not os.access(path, os.X_OK):
        raise AppError('Choose an executable RuneLite AppImage or installed RuneLite program in Settings.')
    env = {k: v for k, v in os.environ.items() if not k.startswith('JX_')}
    env.update(JX_CHARACTER_ID=account.character_id, JX_SESSION_ID=account.session_id,
               JX_DISPLAY_NAME=account.display_name, JX_ACCESS_TOKEN=account.access_token,
               JX_REFRESH_TOKEN=account.refresh_token)
    try:
        process = subprocess.Popen([str(path)], cwd=path.parent, env=env, stdin=subprocess.DEVNULL,
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                   start_new_session=True)
    except OSError:
        raise AppError('RuneLite could not start. Check its executable permission and AppImage dependencies.') from None
    account.last_launched = now()
    return process
