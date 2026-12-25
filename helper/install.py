"""Tell Thunderbird where the helper is. Windows only for now.

    python helper/install.py            install, for this Windows user only
    python helper/install.py --remove   undo it

Installing writes two small files into .fdb_thunderbird_bridge in your home folder and one entry in your own part of the
Windows registry: HKEY_CURRENT_USER\\Software\\Mozilla\\NativeMessagingHosts\\fdb_thunderbird_bridge. Administrator rights
are not needed. The helper runs from this folder, so run this again if you move it.
"""

import json
import sys
from pathlib import Path

import bridge

NAME = 'fdb_thunderbird_bridge'
ADDON = 'bridge@thunderbird-bridge.invalid'
ENTRY = 'Software\\Mozilla\\NativeMessagingHosts\\' + NAME


def files(folder):
    """The two files Thunderbird needs: what to start, and who may start it."""
    python, helper = Path(sys.executable).resolve(), Path(bridge.__file__).resolve()
    start = folder / 'start.bat'
    for path in (python, helper):
        if '%' in str(path) or '"' in str(path):
            raise SystemExit('Move Python or the bridge to a folder without % in its path: ' + str(path))
    about = {'name': NAME, 'description': 'Thunderbird Bridge for f-ck_data_brokers', 'path': str(start), 'type': 'stdio', 'allowed_extensions': [ADDON]}
    return {start: '@echo off\r\nchcp 65001 >nul\r\n"%s" -u "%s"\r\n' % (python, helper), folder / (NAME + '.json'): json.dumps(about, indent=1)}


def write(folder):
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    for path, text in files(folder).items():
        path.write_bytes(text.encode('utf-8'))
    return folder / (NAME + '.json')


def main():
    if sys.platform != 'win32':
        raise SystemExit('The installer works on Windows only for now.')
    import winreg
    if '--remove' in sys.argv[1:]:
        try:
            winreg.DeleteKey(winreg.HKEY_CURRENT_USER, ENTRY)
        except FileNotFoundError:
            pass
        for path in files(bridge.home()):
            path.unlink(missing_ok=True)
        print('Removed. Your record of sent letters, the certificate and the settings are still in ' + str(bridge.home()) + '.\n'
              'Keep them if you will use the bridge again: without the record, replies are harder to match.')
        return
    about = write(bridge.home())
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, ENTRY) as entry:
        winreg.SetValueEx(entry, '', 0, winreg.REG_SZ, str(about))
    print('Installed. Now add the add-on to Thunderbird, or restart Thunderbird if it is there already.')


if __name__ == '__main__':
    main()
