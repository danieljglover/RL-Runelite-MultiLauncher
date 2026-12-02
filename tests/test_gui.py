import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from pathlib import Path
import tempfile
import time
import unittest

from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt
from runelite_multi import gui
from runelite_multi.core import Store
from runelite_multi.capture import CaptureScanner
from tests.test_core import Wallet


class GuiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_first_run_and_settings_save_without_host_credentials(self):
        self.assertTrue(hasattr(gui, 'MainWindow'))
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'proc').mkdir()
            store = Store(root / 'data', Wallet())
            scanner = CaptureScanner([], root / 'proc')
            window = gui.MainWindow(store, scanner)
            window.timer.stop()
            self.wait_idle(window)
            self.assertEqual(window.tree.topLevelItemCount(), 0)
            self.assertTrue(window.settings_button.isEnabled())
            settings = dict(window.settings)
            settings['captureEnabled'] = False
            settings['executable'] = '/tmp/example runelite'
            window.save_settings(settings)
            self.wait_idle(window)
            self.assertFalse(store.settings['captureEnabled'])
            self.assertEqual(store.settings['executable'], '/tmp/example runelite')
            window.close()
            self.app.processEvents()

    def test_checked_rows_determine_launch_selection(self):
        self.assertTrue(hasattr(gui, 'MainWindow'))
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'proc').mkdir()
            wallet = Wallet()
            store = Store(root / 'data', wallet)
            store.load()
            for cid in ['one', 'two']:
                store.capture({'JX_CHARACTER_ID': cid, 'JX_SESSION_ID': cid + '-session'})
            window = gui.MainWindow(store, CaptureScanner([], root / 'proc'))
            window.timer.stop()
            self.wait_idle(window)
            window.tree.topLevelItem(1).setCheckState(0, Qt.CheckState.Checked)
            self.assertEqual(window.targets(), ['two'])
            window.close()
            self.app.processEvents()

    def wait_idle(self, window):
        end = time.monotonic() + 5
        while window.busy and time.monotonic() < end:
            self.app.processEvents()
            time.sleep(0.005)
        self.assertFalse(window.busy)


if __name__ == '__main__':
    unittest.main()
