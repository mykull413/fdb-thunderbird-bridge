"""Download the original program into .original, which git ignores.

    python tools/get_original.py            the version named in UPSTREAM, the last one known to work
    python tools/get_original.py main       its latest code
    python tools/get_original.py COMMIT     one exact version

Prints the commit it fetched. Only .original is written to.
"""

import re
import subprocess
import sys
from pathlib import Path

SOURCE = 'https://github.com/gary23w/f-ck_data_brokers.git'
ROOT = Path(__file__).resolve().parents[1]
PLACE = ROOT / '.original'


def git(*args):
    return subprocess.run(['git', '-C', str(PLACE), *args], check=True, stdout=subprocess.PIPE, text=True).stdout.strip()


def main():
    wanted = sys.argv[1] if len(sys.argv) > 1 else (ROOT / 'UPSTREAM').read_text(encoding='ascii').strip()
    if wanted != 'main' and not re.fullmatch(r'[0-9a-f]{40}', wanted):
        sys.exit('Give "main" or a full 40-character commit.')
    if not (PLACE / '.git').is_dir():
        PLACE.mkdir(exist_ok=True)
        git('init', '--quiet')
    # A changed copy would make the tests say something about code nobody else has.
    if git('status', '--porcelain'):
        sys.exit('.original has changes in it. Move them somewhere else first.')
    git('fetch', '--quiet', '--depth', '1', SOURCE, wanted)
    git('-c', 'advice.detachedHead=false', 'checkout', '--quiet', 'FETCH_HEAD')
    print(git('rev-parse', 'HEAD'))


if __name__ == '__main__':
    main()
