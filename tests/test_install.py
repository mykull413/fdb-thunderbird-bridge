"""The installer, with a pretend registry: nothing outside a temporary folder is written."""

import contextlib
import io
import json
import mmap
import os
import sys
import tempfile
import types
import unittest
import zipfile
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'helper'), str(ROOT / 'tools')]
import bridge  # noqa: E402
import connect  # noqa: E402
import install  # noqa: E402
import make_release  # noqa: E402


class Install(unittest.TestCase):
    def test_install_and_remove(self):
        registry = {}
        pretend = types.SimpleNamespace(
            HKEY_CURRENT_USER='user', REG_SZ=1, CreateKey=lambda root, path: contextlib.nullcontext((root, path)),
            SetValueEx=lambda key, name, _, kind, value: registry.update({key: value}), DeleteKey=lambda root, path: registry.pop((root, path)))
        with tempfile.TemporaryDirectory() as folder, mock.patch.dict(sys.modules, winreg=pretend), mock.patch.object(sys, 'platform', 'win32'), \
                mock.patch.dict(os.environ, FDB_BRIDGE_HOME=folder), contextlib.redirect_stdout(io.StringIO()):
            with mock.patch.object(sys, 'argv', ['install.py', '--quiet']):
                install.main()
            (key, path), = registry.items()
            self.assertEqual(key, ('user', 'Software\\Mozilla\\NativeMessagingHosts\\fdb_thunderbird_bridge'))
            about = json.loads(Path(path).read_text(encoding='utf-8'))
            self.assertIn(str(Path(folder, 'program', 'bridge.py')), Path(about['path']).read_text(encoding='utf-8'))
            with zipfile.ZipFile(Path(folder, 'thunderbird-bridge.xpi')) as packed:
                wanted = {one.name for one in (ROOT / 'addon').iterdir() if one.name != 'README.md'}
                self.assertEqual(set(packed.namelist()), wanted)
            before = Path(folder, 'bridge.json').read_text(encoding='utf-8')
            with mock.patch.object(sys, 'argv', ['install.py', '--quiet']):
                install.main()
            self.assertEqual(Path(folder, 'bridge.json').read_text(encoding='utf-8'), before, 'An update changed the ports or password')
            addon = json.loads((ROOT / 'addon' / 'manifest.json').read_text(encoding='utf-8'))
            self.assertEqual(about['allowed_extensions'], [addon['applications']['gecko']['id']])
            letters = Path(folder, 'letters.json')
            letters.write_text('[]', encoding='utf-8')
            with mock.patch.object(sys, 'argv', ['install.py', '--remove']):
                install.main()
            self.assertEqual(registry, {})
            self.assertEqual({one.name for one in Path(folder).iterdir()}, {'letters.json', 'bridge.json', 'certificate.pem', 'key.pem'})

    @unittest.skipUnless(sys.platform == 'win32', 'Windows locks files in use')
    def test_the_addon_file_is_in_use(self):
        with tempfile.TemporaryDirectory() as folder:
            source, target = Path(folder, 'addon'), Path(folder, 'bridge.xpi')
            source.mkdir()
            (source / 'mail.js').write_text('one', encoding='utf-8')
            install.package(source, target)
            with open(target, 'rb') as file, mmap.mmap(file.fileno(), 0, access=mmap.ACCESS_READ):  # as Thunderbird does
                install.package(source, target)  # nothing new, so nothing to write
                (source / 'mail.js').write_text('two', encoding='utf-8')
                with self.assertRaisesRegex(bridge.Problem, 'Close Thunderbird'):
                    install.package(source, target)
                with zipfile.ZipFile(target) as packed:
                    self.assertEqual(packed.read('mail.js'), b'one')
            install.package(source, target)
            with zipfile.ZipFile(target) as packed:
                self.assertEqual(packed.read('mail.js'), b'two')
            self.assertEqual({one.name for one in Path(folder).iterdir()}, {'addon', 'bridge.xpi'})

    @unittest.skipUnless(sys.platform == 'win32', 'Windows locks files in use')
    def test_removing_while_the_addon_file_is_in_use(self):
        registry = mock.Mock()
        with tempfile.TemporaryDirectory() as folder, mock.patch.dict(os.environ, FDB_BRIDGE_HOME=folder), contextlib.redirect_stdout(io.StringIO()):
            install.write(Path(folder))
            before = sorted(Path(folder).rglob('*'))
            with open(Path(folder, 'thunderbird-bridge.xpi'), 'rb') as file, mmap.mmap(file.fileno(), 0, access=mmap.ACCESS_READ):
                with self.assertRaisesRegex(bridge.Problem, 'Close Thunderbird'):
                    install.remove(registry)
            registry.DeleteKey.assert_not_called()
            self.assertEqual(sorted(Path(folder).rglob('*')), before, 'It stopped halfway')
            install.remove(registry)
            install.remove(registry)  # a second time does no harm
            self.assertEqual(list(Path(folder).iterdir()), [])

    def test_the_release_has_what_it_needs(self):
        with tempfile.TemporaryDirectory() as folder:
            with zipfile.ZipFile(make_release.make(Path(folder))) as packed:
                names = {name.split('/', 1)[1] for name in packed.namelist()}
        for part in ('addon', 'helper'):
            self.assertEqual({one for one in names if one.startswith(part)},
                             {part + '/' + one.name for one in (ROOT / part).iterdir() if one.is_file() and one.name != 'README.md'})
        self.assertFalse([one for one in names if one.startswith('tests')])

    def test_finding_the_original(self):
        with tempfile.TemporaryDirectory() as folder:
            self.assertIsNone(connect.find(folder))
            script = Path(folder, 'fuck_data_brokers.py')
            script.write_text('', encoding='utf-8')
            for typed in (folder, '"%s"' % folder, str(script)):  # dragging a folder into a window adds quotes
                self.assertEqual(Path(connect.find(typed)[1]).name, script.name)

    def test_never_types_into_a_first_setup(self):
        with mock.patch.object(connect, 'find', return_value=['x']), mock.patch.object(connect, 'knows_the_person', return_value=False), \
                mock.patch.object(connect, 'connect') as typed, contextlib.redirect_stdout(io.StringIO()):
            self.assertFalse(install.connect_original({}, 'x', False))
        typed.assert_not_called()


if __name__ == '__main__':
    unittest.main()
