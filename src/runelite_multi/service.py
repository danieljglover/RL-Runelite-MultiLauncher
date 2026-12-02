"""Serialized application operations; called only by the GUI's single worker."""
from pathlib import Path
import os
import time

from .capture import CaptureScanner, credential_paths
from .core import AppError, launch

LAUNCH_GAP_SECONDS = 4


class Service:
    def __init__(self, store, scanner=None):
        self.store = store
        self.auto_paths = scanner is None
        self.scanner = scanner if scanner is not None else CaptureScanner([])
        self.queue = []
        self.last_launch = float('-inf')
        self.children = []

    def load(self):
        self.store.load()
        # A missing wallet entry must not be hidden by a previous successful read.
        missing = {a.character_id for a in self.store.accounts.values() if not a.session_id}
        self.store.receipts = {source: receipt for source, receipt in self.store.receipts.items()
                               if receipt['characterId'] not in missing}
        self.scanner.accepted = {source: receipt['fingerprint']
                                 for source, receipt in self.store.receipts.items()}
        self.configure_paths()
        return 'Ready. Press Play in Jagex Launcher or Bolt to capture characters.'

    def configure_paths(self):
        if self.auto_paths:
            self.scanner.paths = credential_paths(Path.home(), os.environ, self.store.settings['credentialFiles'])

    def settings(self, settings):
        self.store.update_settings(settings)
        self.configure_paths()
        return 'Settings saved.'

    def enqueue(self, ids):
        for cid in ids:
            if cid in self.store.accounts and cid not in self.queue:
                self.queue.append(cid)
        return f'{len(self.queue)} character(s) queued.'

    def cancel_queue(self):
        self.queue.clear()
        return 'Pending launches cancelled. Running clients are unaffected.'

    def remove(self, ids):
        self.queue = [cid for cid in self.queue if cid not in ids]
        for cid in ids:
            if cid in self.store.accounts:
                self.store.remove(cid)
                self.scanner.suppress(cid)
        return 'Removed. These characters will not be captured again until you restart RuneLite Multi.'

    def check(self):
        self.store.check_sessions(excluded=self.scanner.suppressed)
        return 'Session check finished. See the Session column for results.'

    def tick(self, clock=None):
        clock = time.monotonic() if clock is None else clock
        messages = []
        if self.store.settings['captureEnabled']:
            for event in self.scanner.scan():
                receipt = (event.source, event.fingerprint)
                try:
                    changed = self.store.capture(event.props, event.source, receipt)
                except AppError as error:
                    messages.append(str(error))
                    break
                self.scanner.accept(event)
                if changed:
                    messages.append('Captured ' + self.store.accounts[event.props['JX_CHARACTER_ID']].label)
            messages.extend(dict.fromkeys(self.scanner.warnings))
        for entry in list(self.children):
            process, cid, started = entry
            code = process.poll()
            if code is not None:
                self.children.remove(entry)
                if clock - started < 90:
                    account = self.store.accounts.get(cid)
                    label = account.label if account else 'RuneLite'
                    messages.append(f'{label} exited during startup (code {code}). Check RuneLite and AppImage dependencies.')
                    if account:
                        account.status = f'Client exited (code {code})'
        if self.queue and clock - self.last_launch >= LAUNCH_GAP_SECONDS:
            cid = self.queue.pop(0)
            if cid in self.store.accounts:
                account = self.store.accounts[cid]
                try:
                    process = launch(account, self.store.settings['executable'])
                    self.children.append((process, cid, clock))
                    account.status = 'Started'
                    self.store.save()
                    messages.append('Started ' + account.label)
                except AppError as error:
                    account.status = 'Launch failed'
                    messages.append(str(error))
                self.last_launch = clock
        return ' '.join(messages)

    def snapshot(self):
        return {**self.store.snapshot(), 'queue': list(self.queue), 'ready': self.store.ready}
