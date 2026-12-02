import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import urllib.error

from runelite_multi import core


class Wallet:
    def __init__(self):
        self.items = {}
        self.fail = False

    def get(self, cid):
        if self.fail:
            raise RuntimeError('Wallet unavailable')
        return self.items.get(cid)

    def put(self, cid, tokens):
        if self.fail:
            raise RuntimeError('Wallet unavailable')
        self.items[cid] = dict(tokens)

    def delete(self, cid):
        if self.fail:
            raise RuntimeError('Wallet unavailable')
        self.items.pop(cid, None)


class CoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.wallet = Wallet()

    def store(self):
        self.assertTrue(hasattr(core, 'Store'))
        store = core.Store(self.root / 'app', self.wallet)
        store.load()
        return store

    def props(self, cid='one', session='synthetic-session'):
        return {'JX_CHARACTER_ID': cid, 'JX_SESSION_ID': session, 'JX_DISPLAY_NAME': 'Example ' + cid}

    def test_metadata_contains_no_tokens_and_has_private_permissions(self):
        store = self.store()
        store.capture(self.props())
        data = (self.root / 'app/accounts.json').read_text()
        self.assertNotIn('synthetic-session', data)
        self.assertNotIn('JX_SESSION_ID', data)
        self.assertEqual((self.root / 'app/accounts.json').stat().st_mode & 0o777, 0o600)
        self.assertEqual((self.root / 'app').stat().st_mode & 0o777, 0o700)
        loaded = self.store()
        self.assertEqual(loaded.accounts['one'].session_id, 'synthetic-session')

    def test_failed_wallet_write_does_not_commit_capture_and_can_retry(self):
        store = self.store()
        self.wallet.fail = True
        with self.assertRaises(RuntimeError):
            store.capture(self.props())
        self.assertEqual(store.accounts, {})
        self.wallet.fail = False
        store.capture(self.props())
        self.assertIn('one', store.accounts)

    def test_failed_removal_keeps_account(self):
        store = self.store()
        store.capture(self.props())
        self.wallet.fail = True
        with self.assertRaises(RuntimeError):
            store.remove('one')
        self.assertIn('one', store.accounts)

    def test_corrupt_metadata_never_overwritten(self):
        self.assertTrue(hasattr(core, 'Store'))
        folder = self.root / 'app'
        folder.mkdir()
        path = folder / 'accounts.json'
        path.write_text('{broken')
        store = core.Store(folder, self.wallet)
        with self.assertRaises(RuntimeError):
            store.load()
        with self.assertRaises(RuntimeError):
            store.save()
        self.assertEqual(path.read_text(), '{broken')

    def test_missing_wallet_secret_marks_account_and_reload_recovers(self):
        store = self.store()
        store.capture(self.props())
        self.wallet.items.clear()
        store.load()
        self.assertEqual(store.accounts['one'].status, 'No saved session')
        store.capture(self.props(session='new-session'))
        self.assertEqual(store.accounts['one'].session_id, 'new-session')

    def test_atomic_write_failure_keeps_prior_file_and_memory(self):
        store = self.store()
        store.capture(self.props())
        before = (self.root / 'app/accounts.json').read_bytes()
        with patch('runelite_multi.core.os.replace', side_effect=OSError('disk full')):
            with self.assertRaises(OSError):
                store.capture(self.props(cid='two'))
        self.assertEqual((self.root / 'app/accounts.json').read_bytes(), before)
        self.assertNotIn('two', store.accounts)

    def test_check_sessions_discovers_members_and_marks_expired(self):
        store = self.store()
        store.capture(self.props())
        store.check_sessions(lambda sid: [{'accountId': 'one', 'displayName': 'One'},
                                          {'accountId': 'two', 'displayName': 'Two'}])
        self.assertEqual(store.accounts['two'].session_id, 'synthetic-session')
        def expired(sid):
            raise urllib.error.HTTPError('https://example.invalid', 401, 'expired', {}, None)
        store.check_sessions(expired)
        self.assertEqual(store.accounts['one'].status, 'Expired - launch again in your launcher')
        self.assertEqual(store.accounts['two'].status, store.accounts['one'].status)

    def test_network_failure_does_not_destroy_saved_session(self):
        store = self.store()
        store.capture(self.props())
        def offline(sid):
            raise urllib.error.URLError('offline')
        store.check_sessions(offline)
        self.assertEqual(store.accounts['one'].session_id, 'synthetic-session')
        self.assertEqual(store.accounts['one'].status, 'Could not reach Jagex')

    def test_launch_two_real_children_with_separate_environments(self):
        store = self.store()
        store.capture(self.props())
        store.capture(self.props(cid='two', session='second-session'))
        exe = self.root / 'fake runelite'
        exe.write_text('#!' + sys.executable + '\nimport os,json\nfrom pathlib import Path\nPath(os.environ["TEST_OUTPUT"]).write_text(json.dumps({k:v for k,v in os.environ.items() if k.startswith("JX_")}))\n')
        exe.chmod(0o700)
        for cid, token in [('one', 'synthetic-session'), ('two', 'second-session')]:
            output = self.root / (cid + '.json')
            with patch.dict(os.environ, {'TEST_OUTPUT': str(output), 'JX_SESSION_ID': 'inherited', 'JX_UNKNOWN': 'discard'}):
                process = core.launch(store.accounts[cid], str(exe))
                self.assertEqual(process.wait(timeout=5), 0)
            actual = json.loads(output.read_text())
            self.assertEqual(actual['JX_CHARACTER_ID'], cid)
            self.assertEqual(actual['JX_SESSION_ID'], token)
            self.assertNotIn('JX_UNKNOWN', actual)

    def test_lock_excludes_second_process(self):
        self.assertTrue(hasattr(core, 'instance_lock'))
        with core.instance_lock(self.root / 'app'):
            code = 'from pathlib import Path; from runelite_multi.core import instance_lock\nwith instance_lock(Path(' + repr(str(self.root / 'app')) + ')): pass\n'
            result = subprocess.run([sys.executable, '-c', code], capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('already running', result.stderr)


if __name__ == '__main__':
    unittest.main()
