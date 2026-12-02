import os
from pathlib import Path
import tempfile
import unittest

from runelite_multi import capture


class CaptureTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.proc = self.root / 'proc'
        self.proc.mkdir()

    def test_java_properties_escapes_and_continuation(self):
        self.assertTrue(hasattr(capture, 'parse_properties'))
        result = capture.parse_properties('# hi\nJX_CHARACTER_ID=one\nJX_SESSION_ID=abc\\\n  def\nJX_DISPLAY_NAME=Some\\u0020Name\n')
        self.assertEqual(result['JX_SESSION_ID'], 'abcdef')
        self.assertEqual(result['JX_DISPLAY_NAME'], 'Some Name')

    def test_native_and_flatpak_bolt_paths_follow_xdg(self):
        self.assertTrue(hasattr(capture, 'credential_paths'))
        paths = capture.credential_paths(self.root, {'XDG_DATA_HOME': str(self.root / 'data')}, [])
        self.assertIn(self.root / '.runelite/credentials.properties', paths)
        self.assertIn(self.root / 'data/bolt-launcher/.runelite/credentials.properties', paths)
        self.assertIn(self.root / '.var/app/com.adamcake.Bolt/data/bolt-launcher/.runelite/credentials.properties', paths)

    def make_process(self, name='renamed-client', token='session-one', home=None, start='123'):
        p = self.proc / '1234'
        p.mkdir(exist_ok=True)
        (p / 'comm').write_text(name)
        (p / 'stat').write_text('1234 (client name) ' + ' '.join(['S'] + ['0'] * 18 + [start]))
        args = ['java', '-jar', 'RuneLite.jar']
        if home:
            args.insert(1, '-Duser.home=' + str(home))
        (p / 'cmdline').write_bytes('\0'.join(args).encode() + b'\0')
        (p / 'environ').write_bytes(f'JX_CHARACTER_ID=one\0JX_SESSION_ID={token}\0JX_DISPLAY_NAME=One\0'.encode())
        return p

    def test_process_capture_not_tied_to_launcher_or_comm_and_retries_until_accepted(self):
        self.assertTrue(hasattr(capture, 'CaptureScanner'))
        self.make_process()
        scanner = capture.CaptureScanner([], self.proc)
        first = scanner.scan()
        self.assertEqual(first[0].props['JX_SESSION_ID'], 'session-one')
        self.assertEqual(len(scanner.scan()), 1)
        scanner.accept(first[0])
        self.assertEqual(scanner.scan(), [])
        self.make_process(token='session-two', start='124')
        self.assertEqual(scanner.scan()[0].props['JX_SESSION_ID'], 'session-two')

    def test_file_retried_after_partial_write_and_wallet_failure(self):
        self.assertTrue(hasattr(capture, 'CaptureScanner'))
        path = self.root / 'credentials.properties'
        scanner = capture.CaptureScanner([path], self.proc)
        path.write_text('JX_CHARACTER_ID=one\n')
        self.assertEqual(scanner.scan(), [])
        path.write_text('JX_CHARACTER_ID=one\nJX_SESSION_ID=secret\n')
        self.assertEqual(len(scanner.scan()), 1)
        event = scanner.scan()[0]
        scanner.accept(event)
        self.assertEqual(scanner.scan(), [])

    def test_custom_runelite_home_discovery_without_process_credentials(self):
        self.assertTrue(hasattr(capture, 'CaptureScanner'))
        home = self.root / 'custom-home'
        (home / '.runelite').mkdir(parents=True)
        (home / '.runelite/credentials.properties').write_text('JX_CHARACTER_ID=two\nJX_SESSION_ID=custom\n')
        p = self.make_process(home=home)
        (p / 'environ').write_bytes(b'')
        scanner = capture.CaptureScanner([], self.proc)
        self.assertEqual(scanner.scan()[0].props['JX_SESSION_ID'], 'custom')

    def test_ignore_other_users_processes(self):
        self.assertTrue(hasattr(capture, 'CaptureScanner'))
        self.make_process()
        scanner = capture.CaptureScanner([], self.proc, uid=os.getuid() + 1)
        self.assertEqual(scanner.scan(), [])

    def test_removed_character_stays_suppressed_for_session(self):
        self.assertTrue(hasattr(capture, 'CaptureScanner'))
        self.make_process()
        scanner = capture.CaptureScanner([], self.proc)
        scanner.suppress('one')
        self.assertEqual(scanner.scan(), [])


if __name__ == '__main__':
    unittest.main()
