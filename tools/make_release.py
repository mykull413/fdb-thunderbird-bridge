"""Make the ZIP file that people download, with only what they need.

    python tools/make_release.py

It goes in dist, which git ignores, and is named after the version in addon/manifest.json. Nothing is published.
"""

import json
import os
import re
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NAME = 'fdb-thunderbird-bridge'
ONLINE = 'https://github.com/mykull413/' + NAME + '/blob/main/'
# tools/get_original.py and UPSTREAM are for the practice run.
FILES = ('install.bat', 'README.md', 'LICENSE', 'UPSTREAM', 'docs/practice-run.md', 'docs/design.md', 'tools/get_original.py',
         'helper/bridge.py', 'helper/certificate.py', 'helper/connect.py', 'helper/install.py',
         'addon/manifest.json', 'addon/background.js', 'addon/mail.js', 'addon/setup.html', 'addon/setup.js', 'addon/icon.svg')


def content(name):
    text = (ROOT / name).read_text(encoding='utf-8')

    def link(found):
        """Links to files that are not in the ZIP go to the project's page."""
        target = found.group(1)
        if target.startswith(('http', '#')):
            return found.group()
        path = os.path.normpath(os.path.join(os.path.dirname(name), target)).replace('\\', '/')
        return found.group() if path in FILES else '](' + ONLINE + path + ')'

    if name.endswith('.md'):
        text = re.sub(r'\]\(([^)]+)\)', link, text)
    return text.replace('\n', '\r\n' if name.endswith('.bat') else '\n').encode('utf-8')


def make(folder):
    version = json.loads((ROOT / 'addon' / 'manifest.json').read_text(encoding='utf-8'))['version']
    if "VERSION = '%s'" % version not in (ROOT / 'helper' / 'bridge.py').read_text(encoding='utf-8'):
        sys.exit('addon/manifest.json and helper/bridge.py name different versions.')
    folder.mkdir(exist_ok=True)
    target = folder / ('%s-%s.zip' % (NAME, version))
    with zipfile.ZipFile(target, 'w', zipfile.ZIP_DEFLATED) as out:
        for name in FILES:
            out.writestr('%s-%s/%s' % (NAME, version, name), content(name))
    return target


if __name__ == '__main__':
    print(make(ROOT / 'dist'))
