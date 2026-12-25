"""The installer, with a pretend registry: nothing outside a temporary folder is written."""

import contextlib
import io
import json
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'helper'))
import install  # noqa: E402


class Install(unittest.TestCase):
    def test_install_and_remove(self):
        registry = {}
        pretend = types.SimpleNamespace(
            HKEY_CURRENT_USER='user', REG_SZ=1, CreateKey=lambda root, path: contextlib.nullcontext((root, path)),
            SetValueEx=lambda key, name, _, kind, value: registry.update({key: value}), DeleteKey=lambda root, path: registry.pop((root, path)))
        with tempfile.TemporaryDirectory() as folder, mock.patch.dict(sys.modules, winreg=pretend), mock.patch.object(sys, 'platform', 'win32'), \
                mock.patch.dict(os.environ, FDB_BRIDGE_HOME=folder), contextlib.redirect_stdout(io.StringIO()):
            with mock.patch.object(sys, 'argv', ['install.py']):
                install.main()
            (key, path), = registry.items()
            self.assertEqual(key, ('user', 'Software\\Mozilla\\NativeMessagingHosts\\fdb_thunderbird_bridge'))
            about = json.loads(Path(path).read_text(encoding='utf-8'))
            self.assertIn('bridge.py', Path(about['path']).read_text(encoding='utf-8'))
            addon = json.loads((ROOT / 'addon' / 'manifest.json').read_text(encoding='utf-8'))
            self.assertEqual(about['allowed_extensions'], [addon['applications']['gecko']['id']])
            letters = Path(folder, 'letters.json')
            letters.write_text('[]', encoding='utf-8')
            with mock.patch.object(sys, 'argv', ['install.py', '--remove']):
                install.main()
            self.assertEqual(registry, {})
            self.assertEqual([one.name for one in Path(folder).iterdir()], ['letters.json'])


if __name__ == '__main__':
    unittest.main()
