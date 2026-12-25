"""Install the bridge, for this Windows user only. Administrator rights are not needed. Run it again to update.

    python helper/install.py                      install, asking what it needs to know
    python helper/install.py --original FOLDER    also say where f-ck_data_brokers is
    python helper/install.py --remove             undo it

What it writes:
  * the folder .fdb_thunderbird_bridge in your home folder: the helper, the add-on file, the certificate, the settings;
  * one entry in your own part of the Windows registry, which tells Thunderbird where the helper is:
    HKEY_CURRENT_USER\\Software\\Mozilla\\NativeMessagingHosts\\fdb_thunderbird_bridge
  * if you agree, the mail settings of f-ck_data_brokers, through its own setup command.
"""

import argparse
import json
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

import bridge
import connect

NAME = 'fdb_thunderbird_bridge'
ADDON = 'bridge@thunderbird-bridge.invalid'
ENTRY = 'Software\\Mozilla\\NativeMessagingHosts\\' + NAME
HERE = Path(__file__).resolve().parent
PROGRAM = ('bridge.py', 'certificate.py')


def package(source, target):
    """An add-on file is a zip of its folder. Thunderbird can be using the old one, so it is only replaced when something changed."""
    wanted = {path.name: path.read_bytes() for path in sorted(source.iterdir()) if path.suffix in ('.json', '.js', '.html', '.svg')}
    try:
        with zipfile.ZipFile(target) as old:
            if {name: old.read(name) for name in old.namelist()} == wanted:
                return
    except (OSError, zipfile.BadZipFile):
        pass
    new = target.with_suffix('.new')
    with zipfile.ZipFile(new, 'w', zipfile.ZIP_DEFLATED) as out:
        for name, content in wanted.items():
            out.writestr(name, content)
    try:
        new.replace(target)
    except OSError:
        new.unlink()
        raise bridge.Problem('The old add-on file is in use. Close Thunderbird, run this again, then open Thunderbird.') from None


def write(folder):
    """Copy the helper, so it keeps working when the download is moved or deleted, and pack the add-on."""
    program, start = folder / 'program', folder / 'start.bat'
    for path in (sys.executable, program):
        if '%' in str(path) or '"' in str(path):
            raise bridge.Problem('The bridge cannot be started from a folder with % in its name: ' + str(path))
    program.mkdir(mode=0o700, parents=True, exist_ok=True)
    for name in PROGRAM:
        shutil.copyfile(HERE / name, program / name)
    package(HERE.parent / 'addon', folder / 'thunderbird-bridge.xpi')
    start.write_bytes(('@echo off\r\nchcp 65001 >nul\r\n"%s" -u "%s"\r\n' % (sys.executable, program / 'bridge.py')).encode('utf-8'))
    about = folder / (NAME + '.json')
    about.write_text(json.dumps({'name': NAME, 'description': 'Thunderbird Bridge for f-ck_data_brokers', 'path': str(start),
                                 'type': 'stdio', 'allowed_extensions': [ADDON]}, indent=1), encoding='utf-8')
    return about


def prepare():
    """Choose the ports, password and certificate now, so the original program can be connected before Thunderbird starts."""
    saved, held = bridge.settings()
    for listening in held.values():
        listening.close()
    return saved


def ask(question, default=''):
    try:
        return input(question).strip() or default
    except EOFError:
        return default


def connect_original(saved, place, talk):
    program = connect.find(place)
    if place and not program:
        raise bridge.Problem('There is no ' + connect.SCRIPT + ' in ' + place)
    while talk and not program:
        place = ask('\nWhere is f-ck_data_brokers? Drag its folder here and press Enter (or just Enter to skip): ')
        if not place:
            break
        program = connect.find(place)
        if not program:
            print('There is no ' + connect.SCRIPT + ' in that folder.')
    if not program:
        print('\nf-ck_data_brokers was not connected. Run this again to do it, or type the answers from the bridge\'s page in Thunderbird.')
        return False
    if not connect.knows_the_person(program):
        print('\nf-ck_data_brokers does not know you yet. Run its "setup" first, then run this again to connect it.')
        return False
    if talk and ask('\nThis replaces the mail settings saved in f-ck_data_brokers with the bridge. Go on? (Y/n) ', 'y').lower() not in ('y', 'yes'):
        print('Its mail settings were not changed.')
        return False
    connect.connect(program, saved)
    print('\nf-ck_data_brokers now uses the bridge, and will not ask for a password.')
    return True


def remove(registry):
    folder = bridge.home()
    try:
        (folder / 'thunderbird-bridge.xpi').unlink(missing_ok=True)  # first, so that nothing is half removed when it is in use
    except PermissionError:
        raise bridge.Problem('Thunderbird is using the add-on file. Close Thunderbird, then run this again. Nothing was removed.') from None
    try:
        registry.DeleteKey(registry.HKEY_CURRENT_USER, ENTRY)
    except FileNotFoundError:
        pass
    for name in PROGRAM:
        (folder / 'program' / name).unlink(missing_ok=True)
    shutil.rmtree(folder / 'program' / '__pycache__', ignore_errors=True)
    if (folder / 'program').is_dir():
        (folder / 'program').rmdir()
    for name in ('start.bat', NAME + '.json'):
        (folder / name).unlink(missing_ok=True)
    print('Removed. Two things are left for you:\n'
          '  * in Thunderbird, remove the add-on under Add-ons and Themes;\n'
          '  * in f-ck_data_brokers, run "setup --mail clear".\n'
          'Your record of sent letters is still in ' + str(folder) + '. Without it, some replies cannot be matched, so delete it only when you are done.')


def main():
    options = argparse.ArgumentParser(description='Install the Thunderbird Bridge for f-ck_data_brokers.')
    options.add_argument('--original', default='', metavar='FOLDER', help='where f-ck_data_brokers is')
    options.add_argument('--quiet', action='store_true', help='ask nothing; connect only what --original names')
    options.add_argument('--remove', action='store_true', help='undo the installation')
    options = options.parse_args()
    if sys.platform != 'win32':
        sys.exit('The installer works on Windows only for now.')
    import winreg
    talk = not options.quiet
    try:
        if options.remove:
            return remove(winreg)
        about = write(bridge.home())
        saved = prepare()
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, ENTRY) as entry:
            winreg.SetValueEx(entry, '', 0, winreg.REG_SZ, str(about))
        print('The helper is installed.')
        if talk or options.original:
            connect_original(saved, options.original, talk)
    except (bridge.Problem, OSError, subprocess.SubprocessError) as problem:
        sys.exit('\nThat did not work: ' + str(problem))
    addon = bridge.home() / 'thunderbird-bridge.xpi'
    print('\nNow the add-on, in Thunderbird:\n'
          '  1. Open the menu, then Add-ons and Themes.\n'
          '  2. Drag this file onto that page and accept: ' + str(addon) + '\n'
          '  3. On the page that opens, choose your account and press Allow sending.\n'
          'If you are updating, restart Thunderbird afterwards.')
    if talk:
        os.spawnl(os.P_NOWAIT, os.path.join(os.environ['SystemRoot'], 'explorer.exe'), 'explorer', '/select,"%s"' % addon)
    return None


if __name__ == '__main__':
    main()
