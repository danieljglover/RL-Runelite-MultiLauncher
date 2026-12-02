import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import urllib.error

from runelite_multi.capture import CaptureScanner
from runelite_multi.core import SecretStore, Store
from runelite_multi.service import Service
from tests.test_core import Wallet


class ReviewRegressions(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.proc = self.root / 'proc'
        self.proc.mkdir()
        (self.proc / 'sys/kernel/random').mkdir(parents=True)
        (self.proc / 'sys/kernel/random/boot_id').write_text('synthetic-boot-one')
        self.wallet = Wallet()
        self.store = Store(self.root / 'data', self.wallet)
        self.store.load()

    def props(self, cid, sid):
        return {'JX_CHARACTER_ID': cid, 'JX_SESSION_ID': sid, 'JX_DISPLAY_NAME': cid}

    def process(self, pid, sid, start):
        p = self.proc / str(pid)
        p.mkdir(exist_ok=True)
        (p / 'cmdline').write_bytes(b'java\0-jar\0RuneLite.jar\0')
        (p / 'stat').write_text(str(pid) + ' (java) ' + ' '.join(['S'] + ['0'] * 18 + [str(start)]))
        (p / 'environ').write_bytes(f'JX_CHARACTER_ID=one\0JX_SESSION_ID={sid}\0UNRELATED_SECRET=not-to-be-hashed\0'.encode())

    def test_restart_does_not_replay_old_running_client(self):
        self.process(100, 'old-session', 1)
        engine = Service(self.store, CaptureScanner([], self.proc))
        engine.load()
        engine.tick()
        self.process(200, 'fresh-session', 2)
        engine.tick()
        self.assertEqual(self.store.accounts['one'].session_id, 'fresh-session')
        restarted = Service(self.store, CaptureScanner([], self.proc))
        restarted.load()
        restarted.tick()
        self.assertEqual(self.store.accounts['one'].session_id, 'fresh-session')
        (self.proc / 'sys/kernel/random/boot_id').write_text('synthetic-boot-two')
        self.process(100, 'after-reboot', 1)
        for file in (self.proc / '200').iterdir():
            file.unlink()
        (self.proc / '200').rmdir()
        rebooted = Service(self.store, CaptureScanner([], self.proc))
        rebooted.load()
        rebooted.tick()
        self.assertEqual(self.store.accounts['one'].session_id, 'after-reboot')

    def test_missing_wallet_entry_does_not_replay_other_accounts_old_process(self):
        self.process(100, 'old-session', 1)
        engine = Service(self.store, CaptureScanner([], self.proc))
        engine.load()
        engine.tick()
        self.process(200, 'fresh-session', 2)
        engine.tick()
        for file in (self.proc / '200').iterdir():
            file.unlink()
        (self.proc / '200').rmdir()
        self.store.capture(self.props('two', 'unrelated'))
        self.wallet.items.pop('two')
        restarted = Service(self.store, CaptureScanner([], self.proc))
        restarted.load()
        restarted.tick()
        self.assertEqual(self.store.accounts['one'].session_id, 'fresh-session')

    def test_fresh_session_updates_existing_siblings_in_both_orders(self):
        for order in [('one', 'two'), ('two', 'one')]:
            with self.subTest(order=order):
                store = Store(self.root / ('-'.join(order)), Wallet())
                store.load()
                for cid in order:
                    store.capture(self.props(cid, 'expired'))
                store.capture(self.props('one', 'fresh'))
                def fetch(sid):
                    if sid == 'expired':
                        raise urllib.error.HTTPError('https://example.invalid', 401, 'expired', {}, None)
                    return [{'accountId': 'one', 'displayName': 'One'}, {'accountId': 'two', 'displayName': 'Two'}]
                store.check_sessions(fetch)
                self.assertEqual(store.accounts['two'].session_id, 'fresh')
                self.assertEqual(store.accounts['two'].status, 'OK')
                self.assertEqual(store.wallet.items['two']['sessionId'], 'fresh')

    def test_check_sessions_does_not_restore_removed_character(self):
        for cid in ['one', 'two']:
            self.store.capture(self.props(cid, 'shared'))
        engine = Service(self.store, CaptureScanner([], self.proc))
        engine.remove(['two'])
        response = io.BytesIO(json.dumps([{'accountId': 'one', 'displayName': 'One'},
                                         {'accountId': 'two', 'displayName': 'Two'}]).encode())
        class Opener:
            def open(self, *args, **kwargs):
                return response
        with patch('runelite_multi.core.urllib.request.build_opener', return_value=Opener()):
            engine.check()
        self.assertNotIn('two', self.store.accounts)
        self.assertNotIn('two', self.wallet.items)

    def test_fifo_credential_path_does_not_block_worker(self):
        path = self.root / 'credentials.properties'
        os.mkfifo(path)
        code = 'from pathlib import Path\nfrom runelite_multi.capture import CaptureScanner\ns=CaptureScanner([Path(' + repr(str(path)) + ')], Path(' + repr(str(self.proc)) + '))\nassert s.scan() == []\nassert s.warnings\n'
        try:
            result = subprocess.run([sys.executable, '-c', code], capture_output=True, timeout=2)
        except subprocess.TimeoutExpired:
            self.fail('Credential FIFO blocked the scanner')
        self.assertEqual(result.returncode, 0, result.stderr.decode())

    def test_invalid_wallet_entry_loads_other_rows_and_can_be_removed(self):
        for cid in ['one', 'two']:
            self.store.capture(self.props(cid, 'shared'))
        wallet = SecretStore()
        def run(operation, cid, value=None):
            if operation == 'lookup':
                return '{invalid' if cid == 'one' else '{"sessionId":"valid"}'
            return ''
        with patch.object(wallet, '_run', side_effect=run):
            store = Store(self.root / 'data', wallet)
            try:
                store.load()
            except RuntimeError:
                self.fail('One invalid wallet entry blocked every character')
            self.assertTrue(store.ready)
            self.assertEqual(store.accounts['two'].session_id, 'valid')
            self.assertEqual(store.accounts['one'].status, 'Invalid wallet entry - remove or recapture')
            store.remove('one')
            self.assertNotIn('one', store.accounts)


if __name__ == '__main__':
    unittest.main()
