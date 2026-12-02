from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from runelite_multi import service
from runelite_multi.capture import CaptureScanner
from runelite_multi.core import Store
from tests.test_core import Wallet


class ServiceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.wallet = Wallet()
        self.store = Store(self.root / 'data', self.wallet)
        self.store.load()
        for cid in ['one', 'two']:
            self.store.capture({'JX_CHARACTER_ID': cid, 'JX_SESSION_ID': 'synthetic-' + cid})
        (self.root / 'proc').mkdir()
        self.scanner = CaptureScanner([], self.root / 'proc')

    def engine(self):
        self.assertTrue(hasattr(service, 'Service'))
        return service.Service(self.store, self.scanner)

    def test_queue_deduplicates_and_removal_cancels_pending_character(self):
        engine = self.engine()
        engine.enqueue(['one', 'one', 'two'])
        self.assertEqual(engine.queue, ['one', 'two'])
        engine.remove(['one'])
        self.assertEqual(engine.queue, ['two'])
        self.assertNotIn('one', self.store.accounts)
        self.assertIn('one', self.scanner.suppressed)

    def test_capture_receipt_persisted_only_after_successful_wallet_write(self):
        engine = self.engine()
        path = self.root / 'credentials.properties'
        path.write_text('JX_CHARACTER_ID=three\nJX_SESSION_ID=test-token\n')
        self.scanner.paths = [path]
        self.wallet.fail = True
        with self.assertRaises(RuntimeError):
            engine.tick()
        self.assertEqual(self.scanner.accepted, {})
        self.wallet.fail = False
        engine.tick()
        self.assertIn('three', self.store.accounts)
        self.assertIn('file:' + str(path), self.store.receipts)
        self.assertEqual(self.scanner.scan(), [])

    def test_disabled_capture_does_not_read_sources(self):
        engine = self.engine()
        self.store.settings['captureEnabled'] = False
        with patch.object(self.scanner, 'scan', side_effect=AssertionError('must not scan')):
            engine.tick()
        self.assertEqual(len(self.store.accounts), 2)

    def test_missing_wallet_entry_can_recapture_unchanged_credential_file(self):
        engine = self.engine()
        path = self.root / 'credentials.properties'
        path.write_text('JX_CHARACTER_ID=three\nJX_SESSION_ID=test-token\n')
        self.scanner.paths = [path]
        engine.tick()
        self.wallet.items.pop('three')
        engine.load()
        engine.tick()
        self.assertEqual(self.store.accounts['three'].session_id, 'test-token')

    def test_removed_file_character_can_be_captured_after_restart(self):
        engine = self.engine()
        path = self.root / 'credentials.properties'
        path.write_text('JX_CHARACTER_ID=three\nJX_SESSION_ID=test-token\n')
        self.scanner.paths = [path]
        engine.tick()
        engine.remove(['three'])
        engine.tick()
        self.assertNotIn('three', self.store.accounts)
        restarted = service.Service(self.store, CaptureScanner([path], self.root / 'proc'))
        restarted.load()
        restarted.tick()
        self.assertIn('three', self.store.accounts)

    def test_queue_waits_between_launches(self):
        engine = self.engine()
        engine.enqueue(['one', 'two'])
        class Child:
            def poll(self):
                return None
        calls = []
        def start(acct, exe):
            calls.append(acct.character_id)
            return Child()
        self.store.settings['captureEnabled'] = False
        with patch('runelite_multi.service.launch', start):
            engine.tick(clock=100)
            engine.tick(clock=101)
            self.assertEqual(calls, ['one'])
            engine.tick(clock=104)
            self.assertEqual(calls, ['one', 'two'])


if __name__ == '__main__':
    unittest.main()
