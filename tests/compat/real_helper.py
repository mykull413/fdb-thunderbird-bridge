"""The real helper, with a stand-in for Thunderbird on the other end of its standard input and output.

Looks the same to a test as fake_bridge.Bridge, so the same tests run against both.
"""

import base64
import email
import email.policy
import itertools
import json
import os
import struct
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

from fake_bridge import Bridge

# Tests run side by side. Each helper gets ports of its own, so none can take another's while it restarts.
PORTS = itertools.count(29025, 100)
HELPER = Path(__file__).resolve().parents[2] / 'helper' / 'bridge.py'


class HelperBridge:
    def __init__(self, address='person@example.com', home=None, **env):
        self.home = Path(home or tempfile.mkdtemp(prefix='bridge-helper-'))
        self.env = dict(os.environ, **{'FDB_BRIDGE_HOME': str(self.home), 'FDB_BRIDGE_FIRST_PORT': str(next(PORTS)), **env})
        self.settings = {'type': 'settings', 'ready': True, 'from': [address], 'allowed': None}
        self.sent, self.ids, self.changes, self.errors = [], {}, [], []
        self.folders = {'INBOX': [], 'Junk': []}   # what is in the person's mailbox, IDs as Thunderbird knows them
        self.asked = []                            # every question the helper put to Thunderbird
        self.mood = 'well'                         # 'slow': sends, but answers late. 'dies': sends, then closes. 'refuses': does not send
        self.release = threading.Event()
        self.start()

    def start(self):
        self.process = subprocess.Popen([sys.executable, '-u', str(HELPER)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=self.env)
        self.log = []
        threading.Thread(target=lambda pipe: self.log.extend(pipe), args=(self.process.stderr,), daemon=True).start()
        self.ready = self.read()
        self.tell(self.settings)
        threading.Thread(target=self.serve, args=(self.process,), daemon=True).start()

    def read(self):
        size = self.process.stdout.read(4)
        return json.loads(self.process.stdout.read(struct.unpack('=I', size)[0])) if len(size) == 4 else None

    def tell(self, message):
        data = json.dumps(message).encode()
        self.process.stdin.write(struct.pack('=I', len(data)) + data)
        self.process.stdin.flush()

    def change(self, **settings):
        self.settings.update(settings)
        self.tell(self.settings)
        time.sleep(0.2)

    def serve(self, process):
        while process is self.process:
            question = self.read()
            if question is None:
                return
            self.asked.append(question)
            threading.Thread(target=self.reply, args=(question,), daemon=True).start()

    def reply(self, question):
        try:
            answer = getattr(self, 'on_' + question['type'])(question)
        except Exception as problem:
            answer = {'error': str(problem)}
        try:
            if answer is not None:
                self.tell(dict(answer, id=question['id']))
        except (OSError, ValueError):
            pass

    def on_send(self, question):
        if self.mood == 'refuses':
            raise RuntimeError('Thunderbird could not send this')
        message = email.message.EmailMessage()
        message['From'], message['To'], message['Subject'] = question['from'], question['to'], question['subject']
        message.set_content(question['body'])
        ident = 'thunderbird-%d@mail.example' % (len(self.sent) + 1)
        self.sent.append(message)
        # What the program put on it is known only to the helper; the test reads it from the helper's record.
        self.ids['<' + ident + '>'] = ''
        if self.mood == 'dies':
            self.process.kill()
            return None
        if self.mood == 'slow':
            self.release.wait(20)
        return {'messageId': ident}

    def on_find(self, question):
        for number, message in enumerate(self.sent):
            if (message['To'], message['Subject']) == (question['to'], question['subject']):
                return {'messageId': 'thunderbird-%d@mail.example' % (number + 1)}
        return {'messageId': None}

    def on_search(self, question):
        if self.mood == 'refuses':
            raise RuntimeError('Thunderbird could not look')
        folder = 'INBOX' if question['folder'] == 'inbox' else 'Junk'
        domains = {address.split('@')[1] for address in question['addresses']}
        found = []
        for number, raw in enumerate(self.folders[folder]):
            message = email.message_from_bytes(raw, policy=email.policy.default)
            sender = message['From'].addresses[0].addr_spec.lower()
            thread = str(message['In-Reply-To'] or '') + str(message['References'] or '')
            bounce = sender.split('@')[0] == 'mailer-daemon'
            if bounce or 'req-' in str(message['Subject']) or sender.split('@')[1] in domains or any(ident in thread for ident in question['ids']):
                found.append({'id': (0 if folder == 'INBOX' else 1000) + number, 'date': int(time.time() * 1000), 'bounce': bounce})
        return {'found': found}

    def on_read(self, question):
        folder, number = ('Junk', question['message'] - 1000) if question['message'] >= 1000 else ('INBOX', question['message'])
        return {'raw': base64.b64encode(self.folders[folder][number]).decode()}

    deliver = Bridge.deliver
    thunderbird_id = Bridge.thunderbird_id

    @property
    def certificate(self):
        return self.ready['certificate']

    @property
    def user(self):
        return self.ready['user']

    @property
    def password(self):
        return self.ready['password']

    @property
    def smtp_port(self):
        return self.ready['smtp']

    @property
    def imap_port(self):
        return self.ready['imap']

    def letters(self):
        path = self.home / 'letters.json'
        return json.loads(path.read_text(encoding='utf-8')) if path.exists() else []

    def close(self):
        process, self.process = self.process, None
        for pipe in (process.stdin,):
            try:
                pipe.close()
            except OSError:
                pass
        try:
            process.wait(5)
        except subprocess.TimeoutExpired:
            process.kill()
            self.errors.append('The helper did not stop when Thunderbird closed')
            process.wait(5)
        process.stdout.close()
        process.stderr.close()
