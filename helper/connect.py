"""Point f-ck_data_brokers at the bridge, by answering its own setup questions.

This runs its documented command, "setup --mail smtp --remember", and types the answers. It keeps the bridge's made-up
password in the Windows password manager. Nothing in the original program or its files is changed by us.
"""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import bridge

SCRIPT, COMMAND = 'fuck_data_brokers.py', 'fuck-data-brokers'
SAVED = 'Saved the mail settings'


def find(place=''):
    """How to start the original program: from its folder or file, or as an installed command. None when it is not there."""
    if place:
        path = Path(place.strip().strip('"')).expanduser()
        path = path / SCRIPT if path.is_dir() else path
        return [sys.executable, str(path.resolve())] if path.is_file() and path.name == SCRIPT else None
    installed = shutil.which(COMMAND)
    return [installed] if installed else None


def run(program, *args, typed):
    # Mail settings in the environment would win over the saved ones, and are not ours to save.
    env = {key: value for key, value in os.environ.items() if not key.startswith(('FDB_SMTP_', 'FDB_IMAP_', 'FDB_MAIL_'))}
    done = subprocess.run([*program, *args], input=typed, env=dict(env, PYTHONIOENCODING='utf-8'), capture_output=True,
                          encoding='utf-8', errors='replace', timeout=60)
    return done.stdout + done.stderr


def knows_the_person(program):
    """Whether its own setup was done. Without a profile it would take our answers for the person's name and address."""
    call = {'jsonrpc': '2.0', 'id': 1, 'method': 'tools/call', 'params': {'name': 'fdb_status', 'arguments': {}}}
    said = run(program, 'mcp', typed=json.dumps(call) + '\n')
    try:
        return bool(json.loads(json.loads(said.splitlines()[0])['result']['content'][0]['text'])['you'])
    except (IndexError, KeyError, TypeError, ValueError):
        raise bridge.Problem('f-ck_data_brokers did not answer as expected:\n' + said[-500:]) from None


def connect(program, saved):
    answers = ['127.0.0.1:%d' % saved['smtp'], 'ssl', bridge.USER, '127.0.0.1:%d' % saved['imap'], 'ssl', bridge.USER,
               str(bridge.home() / 'certificate.pem'), saved['password'], '']
    said = run(program, 'setup', '--mail', 'smtp', '--remember', typed='\n'.join(answers) + '\n')
    if SAVED not in said:
        raise bridge.Problem('f-ck_data_brokers did not save the settings. It said:\n' + said.replace(saved['password'], '(password)')[-500:])
