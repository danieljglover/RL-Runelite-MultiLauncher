import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from runelite_multi import desktop


class DesktopTests(unittest.TestCase):
    def test_install_and_uninstall_with_spaces_in_paths(self):
        self.assertTrue(hasattr(desktop, 'install'))
        with tempfile.TemporaryDirectory(prefix='rl desktop ') as tmp:
            data = Path(tmp) / 'user data'
            python = '/tmp/python env/bin/python'
            with patch.dict(os.environ, {'XDG_DATA_HOME': str(data)}):
                path = desktop.install(python)
                text = path.read_text()
                self.assertIn('Exec="/tmp/python env/bin/python" -m runelite_multi', text)
                self.assertTrue((data / 'icons/hicolor/scalable/apps/runelite-multi-community.svg').is_file())
                unrelated = data / 'applications/unrelated.desktop'
                unrelated.write_text('keep')
                desktop.uninstall()
                self.assertFalse(path.exists())
                self.assertEqual(unrelated.read_text(), 'keep')

    def test_exec_special_characters_are_escaped(self):
        self.assertTrue(hasattr(desktop, 'quote_exec'))
        self.assertEqual(desktop.quote_exec('/a%/bin/python'), '"/a%%/bin/python"')
        with self.assertRaises(ValueError):
            desktop.quote_exec('/a\nb/python')


if __name__ == '__main__':
    unittest.main()
