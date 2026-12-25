"""The helper: a mail server for this computer only, with Thunderbird behind it.

Thunderbird starts this program and talks to it over standard input and output (native messaging). The original program,
f-ck_data_brokers, talks to it over SMTP and IMAP on 127.0.0.1. The helper keeps no mail. It keeps a small record of the
letters that went through it (letters.json): which address, which Message-IDs and when, so that replies can be matched and
no letter goes out twice.
"""

import base64
import binascii
import calendar
import concurrent.futures
import contextlib
import email
import email.policy
import hashlib
import hmac
import json
import os
import re
import secrets
import socket
import socketserver
import ssl
import struct
import sys
import tempfile
import threading
import time
from collections import OrderedDict
from pathlib import Path

import certificate

VERSION = '0.2.0'
USER = 'thunderbird-bridge'
FIRST_PORT = int(os.environ.get('FDB_BRIDGE_FIRST_PORT', 28025))
PORTS = range(FIRST_PORT, FIRST_PORT + 100, 10)  # tried in order at first start, then kept: the original program saves them
SEND_WAIT = float(os.environ.get('FDB_BRIDGE_SEND_WAIT', 50))   # the original program gives up after 60 seconds of silence
READ_WAIT = 300                          # looking through a large mailbox; the line is kept alive meanwhile
LARGEST = 2 * 1024 * 1024                # a letter is a few thousand characters


def home():
    """Where the certificate, password and record are kept: in the person's own folder, as the original program requires."""
    return Path(os.environ.get('FDB_BRIDGE_HOME') or Path.home() / '.fdb_thunderbird_bridge')


def write(path, text):
    """Replace a file in one step, readable by this person only."""
    fd, temporary = tempfile.mkstemp(dir=str(path.parent))
    try:
        with os.fdopen(fd, 'w', encoding='utf-8', newline='\n') as out:
            out.write(text)
        os.replace(temporary, str(path))
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(temporary)
        raise


class Problem(Exception):
    """Something the person can act on. Its text is shown to them."""


def settings():
    """The ports, the made-up password and the certificate, made at the first start and kept. Also returns the listening
    sockets when the ports are new: they are held from the moment they are chosen, so nobody else can take them."""
    folder = home()
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    path, held = folder / 'bridge.json', {}
    if path.exists():
        try:
            saved = json.loads(path.read_text(encoding='utf-8'))
            if not (all(isinstance(saved[key], int) for key in ('smtp', 'imap')) and len(saved['password']) >= 20):
                raise ValueError()
        except (ValueError, KeyError, TypeError):
            raise Problem('The settings in ' + str(path) + ' cannot be read. Move that file away and restart Thunderbird to make new ones.') from None
    else:
        for port in PORTS:
            try:
                held['smtp'] = listener(port)
                held['imap'] = listener(port + 1)
                break
            except OSError:
                if 'smtp' in held:
                    held.pop('smtp').close()
        else:
            raise Problem('No free ports were found between %d and %d.' % (PORTS[0], PORTS[-1] + 1))
        saved = {'smtp': port, 'imap': port + 1, 'password': secrets.token_urlsafe(24)}
        write(path, json.dumps(saved, indent=1))
    if not ((folder / 'certificate.pem').exists() and (folder / 'key.pem').exists()):
        public, private = certificate.make()
        write(folder / 'key.pem', private)
        write(folder / 'certificate.pem', public)
    return saved, held


def listener(port):
    made = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    if os.name == 'nt':  # otherwise another program could take over a port in use
        made.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
    else:
        made.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        made.bind(('127.0.0.1', port))
        made.listen(16)
    except OSError:
        made.close()
        raise
    return made


# ---------------------------------------------------------------- Thunderbird

class Thunderbird:
    """The add-on at the other end of standard input and output: a 4-byte length, then JSON."""

    def __init__(self, incoming, outgoing):
        self.incoming, self.outgoing = incoming, outgoing
        self.lock, self.waiting, self.number = threading.Lock(), {}, 0
        self.settings = {}

    def tell(self, message):
        data = json.dumps(message).encode('utf-8')
        with self.lock:
            self.outgoing.write(struct.pack('=I', len(data)) + data)
            self.outgoing.flush()

    def ask(self, kind, **details):
        """Ask the add-on for something. Returns a future; its result is the add-on's answer."""
        future = concurrent.futures.Future()
        with self.lock:
            self.number += 1
            number = self.number
            self.waiting[number] = future
        try:
            self.tell(dict(details, id=number, type=kind))
        except (OSError, ValueError):
            self.waiting.pop(number, None)
            future.set_exception(Problem('Thunderbird is not answering.'))
        return future

    def listen(self):
        """Take the add-on's messages until Thunderbird closes the line."""
        while True:
            size = self.incoming.read(4)
            if len(size) < 4:
                return
            data = self.incoming.read(struct.unpack('=I', size)[0])
            message = json.loads(data.decode('utf-8'))
            if message.get('type') == 'settings':
                self.settings = message
                continue
            future = self.waiting.pop(message.get('id'), None)
            if future and message.get('error'):
                future.set_exception(Problem(str(message['error'])))
            elif future:
                future.set_result(message)


# ---------------------------------------------------------------- the record of letters

class Letters:
    """What went through the bridge. A letter is written down before Thunderbird is asked to send it, so that a letter whose
    fate is unknown (Thunderbird closed, the answer came too late) is looked for before it is ever sent again."""

    def __init__(self, path):
        self.path, self.lock, self.busy = path, threading.RLock(), {}
        try:
            self.all = json.loads(path.read_text(encoding='utf-8')) if path.exists() else []
            if not isinstance(self.all, list):
                raise ValueError()
        except ValueError:
            raise Problem('The record of sent letters, ' + str(path) + ', cannot be read. Without it a letter could go out twice, '
                          'so nothing is sent. Move that file away only if no letter is waiting.') from None

    def save(self):
        write(self.path, json.dumps(self.all, indent=1))

    def open(self, key):
        """An earlier try at this same letter that the original program never heard the end of."""
        with self.lock:
            return next((one for one in reversed(self.all) if one['key'] == key and one['state'] in ('sending', 'sent')), None)

    def begin(self, key, to, ident):
        with self.lock:
            one = {'key': key, 'to': to, 'program_id': ident, 'thunderbird_id': '', 'at': int(time.time()), 'state': 'sending'}
            self.all.append(one)
            self.save()
            return one

    def update(self, one, **changes):
        with self.lock:
            one.update(changes)
            self.save()

    def wanted(self):
        """What a message must have to do with, for the original program to be shown it."""
        with self.lock:
            return {'addresses': sorted({one['to'] for one in self.all}),
                    'ids': sorted({ident.strip('<>') for one in self.all for ident in (one['thunderbird_id'], one['program_id']) if ident})}

    def translate(self, raw):
        """Put the original program's Message-IDs back where Thunderbird's stand."""
        with self.lock:
            pairs = [(one['thunderbird_id'], one['program_id']) for one in self.all if one['thunderbird_id'] and one['program_id']]
        for theirs, original in pairs:
            raw = raw.replace(theirs.strip('<>').encode(), original.strip('<>').encode())
        return raw


# ---------------------------------------------------------------- the two mail servers

class Bridge:
    def __init__(self, thunderbird, saved, held):
        self.thunderbird, self.password = thunderbird, saved['password']
        self.letters = Letters(home() / 'letters.json')
        self.sending = threading.Lock()
        self.kept, self.kept_size = OrderedDict(), 0
        self.tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        self.tls.minimum_version = ssl.TLSVersion.TLSv1_2
        self.tls.load_cert_chain(str(home() / 'certificate.pem'), str(home() / 'key.pem'))
        for name, handler in (('smtp', Smtp), ('imap', Imap)):
            try:
                server = Server(held.get(name) or listener(saved[name]), handler, self)
            except OSError:
                raise Problem('Port %d on this computer is in use by another program, or by a second Thunderbird. Close it and restart Thunderbird. '
                              'To choose new ports, move %s away; the original program must then be set up again.' % (saved[name], home() / 'bridge.json')) from None
            threading.Thread(target=server.serve_forever, daemon=True).start()

    def signed_in(self, user, password):
        return hmac.compare_digest(user.encode(), USER.encode()) & hmac.compare_digest(password.encode(), self.password.encode())

    # Refusals are temporary ones (4xx). The original program then stops and keeps the letter. A permanent one would make it
    # record the broker's address as dead.

    def refuse_sender(self, sender):
        ready = self.thunderbird.settings
        if not ready.get('ready'):
            return 'The bridge is not set up yet. Open its page in Thunderbird'
        if sender.lower() not in ready.get('from', ()):
            return 'The account chosen in the bridge cannot send from this address. Open its page in Thunderbird and choose the matching account'
        return ''

    def refuse_recipient(self, address):
        allowed = self.thunderbird.settings.get('allowed')
        if allowed is not None and address.lower() not in allowed:
            return 'Practice mode is on, so this letter was kept. The bridge writes only to the practice addresses on its page in Thunderbird'
        return ''

    def send(self, sender, recipients, raw):
        """Hand one letter to Thunderbird. Returns the record, or raises Problem when it is not known to be sent."""
        message = email.message_from_bytes(raw, policy=email.policy.default)
        to = [one.addr_spec for one in message['To'].addresses] if message['To'] else []
        if len(to) != 1 or to[0].lower() not in [one.lower() for one in recipients] or message.is_multipart() or message.get_content_type() != 'text/plain':
            raise Problem('The bridge sends plain letters to one address only')
        subject, body = str(message['Subject'] or ''), message.get_content().replace('\r\n', '\n')
        key = hashlib.sha256('\0'.join((to[0].lower(), subject, body)).encode('utf-8')).hexdigest()
        ident = str(message['Message-ID'] or '').strip()
        with self.sending:
            one, future = self.letters.open(key), None
            if one:
                self.letters.update(one, program_id=ident)
                future = self.letters.busy.get(key)          # still on its way from the last try
                if one['state'] == 'sending' and not future:
                    found = self.answer(self.thunderbird.ask('find', to=to[0], subject=subject, body=body, since=(one['at'] - 120) * 1000))
                    if found.get('messageId'):
                        self.letters.update(one, thunderbird_id=found['messageId'], state='sent')
                if one['state'] == 'sent':
                    return one
            else:
                one = self.letters.begin(key, to[0].lower(), ident)
            if not future:
                future = self.thunderbird.ask('send', **{'from': sender, 'to': to[0], 'bcc': [r for r in recipients if r.lower() != to[0].lower()], 'subject': subject, 'body': body})
                self.letters.busy[key] = future

                def done(finished):  # also when the answer comes after everyone stopped waiting
                    self.letters.busy.pop(key, None)
                    if not finished.exception():
                        self.letters.update(one, thunderbird_id=finished.result().get('messageId') or '', state='sent')
                future.add_done_callback(done)
            self.answer(future)
            # The future wakes this thread before it runs `done`, so the record is written here too.
            self.letters.update(one, thunderbird_id=future.result().get('messageId') or '', state='sent')
            return one

    @staticmethod
    def answer(future):
        try:
            return future.result(SEND_WAIT)
        except concurrent.futures.TimeoutError:
            raise Problem('Thunderbird did not finish in time. The bridge will look for this letter in Sent before sending it again') from None

    def search(self, folder, since):
        """The messages in a folder that could be about a letter. Thunderbird does the looking, so the rest stays there."""
        wanted = self.letters.wanted()
        future = self.thunderbird.ask('search', folder=folder, since=since * 1000, **wanted)
        return future, wanted

    def message(self, found, wanted):
        """One message as the original program should see it, or None when it is gone or not about a letter."""
        number = found['id']
        if number not in self.kept:
            try:
                raw = base64.b64decode(self.answer(self.thunderbird.ask('read', message=number))['raw'])
            except (Problem, KeyError, binascii.Error):
                return None
            self.kept[number] = raw
            self.kept_size += len(raw)
            while self.kept_size > 50 * 1024 * 1024 and len(self.kept) > 1:
                self.kept_size -= len(self.kept.popitem(last=False)[1])
        raw = self.kept[number]
        if found.get('bounce'):  # bounces of the person's other mail are nobody's business
            low = raw.lower()
            if not any(mark.lower().encode() in low for mark in wanted['ids'] + wanted['addresses']):
                return None
        return self.letters.translate(raw)


class Server(socketserver.ThreadingTCPServer):
    daemon_threads = True

    def __init__(self, listening, handler, bridge):
        self.bridge = bridge
        super().__init__(listening.getsockname(), handler, bind_and_activate=False)
        self.socket.close()
        self.socket = listening

    def handle_error(self, request, client_address):
        log('A connection ended early: ' + type(sys.exc_info()[1]).__name__)


class Handler(socketserver.StreamRequestHandler):
    def setup(self):
        self.request.settimeout(20)
        self.request = self.server.bridge.tls.wrap_socket(self.request, server_side=True)
        self.request.settimeout(300)
        self.bridge = self.server.bridge
        super().setup()

    def finish(self):
        try:
            super().finish()
        finally:
            self.request.close()

    def say(self, line):
        self.wfile.write(line.encode('utf-8') + b'\r\n')

    def lines(self):
        while True:
            line = self.rfile.readline(65536)
            if not line.endswith(b'\n'):
                return
            yield line.decode('utf-8', 'replace').rstrip('\r\n')


class Smtp(Handler):
    def handle(self):
        signed_in, sender, recipients, unconfirmed = False, None, [], None
        self.say('220 Thunderbird Bridge')
        for line in self.lines():
            if unconfirmed:  # it went on, so it has read that the letter was accepted
                self.bridge.letters.update(unconfirmed, state='confirmed')
                unconfirmed = None
            verb = line.upper()
            if verb.startswith('EHLO'):
                self.say('250-Thunderbird Bridge\r\n250-8BITMIME\r\n250-SIZE %d\r\n250 AUTH PLAIN' % LARGEST)
            elif verb.startswith('AUTH PLAIN '):
                try:
                    _, user, password = base64.b64decode(line.split()[2], validate=True).decode('utf-8').split('\0')
                    signed_in = self.bridge.signed_in(user, password)
                except ValueError:
                    signed_in = False
                self.say('235 Signed in' if signed_in else '535 Wrong name or password. They are on the bridge\'s page in Thunderbird')
            elif verb == 'QUIT':
                self.say('221 Bye')
                return
            elif verb in ('RSET', 'NOOP'):
                sender, recipients = (sender, recipients) if verb == 'NOOP' else (None, [])
                self.say('250 OK')
            elif not signed_in:
                self.say('530 Sign in first')
            elif verb.startswith('MAIL FROM:'):
                address = self.address(line)
                refused = self.bridge.refuse_sender(address)
                sender, recipients = (None if refused else address), []
                self.say('451 ' + refused if refused else '250 OK')
            elif verb.startswith('RCPT TO:') and sender:
                address = self.address(line)
                refused = self.bridge.refuse_recipient(address)
                if not refused:
                    recipients.append(address)
                self.say('451 ' + refused if refused else '250 OK')
            elif verb == 'DATA' and recipients:
                self.say('354 Go ahead')
                raw = self.data()
                if raw is None:
                    return
                try:
                    if len(raw) > LARGEST:
                        raise Problem('This letter is too large')
                    unconfirmed = self.bridge.send(sender, recipients, raw)
                    log('A letter was sent')
                    self.say('250 Sent by Thunderbird')
                except Problem as problem:
                    log('A letter was not sent')
                    self.say('451 ' + ' '.join(str(problem).split())[:400])
                sender, recipients = None, []
            else:
                self.say('503 Not now')

    @staticmethod
    def address(line):
        found = re.search(r'<([^<>\s]*)>', line)
        return found.group(1) if found else ''

    def data(self):
        out, size = [], 0
        while True:
            line = self.rfile.readline(65536)
            if not line:
                return None
            if line == b'.\r\n':
                return b''.join(out)
            size += len(line)
            if size <= LARGEST + 65536:
                out.append(line[1:] if line.startswith(b'.') else line)


FOLDERS = {'INBOX': 'inbox', 'JUNK': 'junk'}
MONTHS = 'JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC'.split()


class Imap(Handler):
    """Just enough IMAP to be read from. There is no command here that changes anything."""

    def handle(self):
        signed_in, folder, shown = False, None, []
        self.say('* OK Thunderbird Bridge')
        for line in self.lines():
            tag, _, command = line.partition(' ')
            verb = command.upper()
            if verb == 'CAPABILITY':
                self.say('* CAPABILITY IMAP4rev1')
            elif verb == 'NOOP':
                pass
            elif verb == 'LOGOUT':
                self.say('* BYE')
                self.say(tag + ' OK Bye')
                return
            elif verb.startswith('LOGIN '):
                words = re.findall(r'"((?:[^"\\]|\\.)*)"|(\S+)', command[6:])
                given = [re.sub(r'\\(.)', r'\1', quoted) or plain for quoted, plain in words]
                signed_in = len(given) == 2 and self.bridge.signed_in(*given)
                if not signed_in:
                    self.say(tag + ' NO Wrong name or password. They are on the bridge\'s page in Thunderbird')
                    continue
                if not self.bridge.thunderbird.settings.get('ready'):
                    # Said here and not later: the original program reads a refused search as "No new replies".
                    signed_in = False
                    self.say(tag + ' NO The bridge is not set up yet. Open its page in Thunderbird')
                    continue
            elif not signed_in:
                self.say(tag + ' NO Sign in first')
                continue
            elif verb.startswith('LIST '):
                self.say('* LIST () "/" "INBOX"')
                self.say('* LIST (\\Junk) "/" "Junk"')
            elif verb.startswith('EXAMINE '):
                folder, shown = FOLDERS.get(verb[8:].strip('" ')), []
                if not folder:
                    self.say(tag + ' NO The bridge has only INBOX and Junk')
                    continue
                self.say('* 0 EXISTS')
            elif verb == 'CLOSE':
                folder, shown = None, []
            elif verb.startswith('SEARCH ') and folder:
                try:
                    shown = self.search(folder, verb)
                except Problem as problem:
                    # Hang up, so the original program reports it. After a plain NO it would say "No new replies".
                    log('A search did not finish')
                    self.say('* BYE ' + ' '.join(str(problem).split())[:200])
                    return
                self.say(('* SEARCH ' + ' '.join(str(n + 1) for n in range(len(shown)))).rstrip())
            elif verb.startswith('FETCH ') and folder:
                asked = re.fullmatch(r'FETCH ([0-9,]+) \(.*BODY\.PEEK\[(HEADER[^\]]*)?\].*\)', verb)
                numbers = [int(n) for n in asked.group(1).split(',') if n] if asked else []
                if not asked or not all(1 <= n <= len(shown) for n in numbers):
                    self.say(tag + ' BAD The bridge cannot do that')
                    continue
                for number in numbers:
                    stamp, raw = shown[number - 1]
                    if asked.group(2):
                        raw = re.split(rb'\r?\n\r?\n', raw, maxsplit=1)[0] + b'\r\n\r\n'
                    moment = time.gmtime(stamp)
                    arrived = time.strftime('%d-', moment) + MONTHS[moment.tm_mon - 1].title() + time.strftime('-%Y %H:%M:%S +0000', moment)
                    self.wfile.write(('* %d FETCH (INTERNALDATE "%s" BODY[%s] {%d}\r\n' % (number, arrived, asked.group(2) or '', len(raw))).encode() + raw + b')\r\n')
            else:
                self.say(tag + ' BAD The bridge cannot do that')
                continue
            self.say(tag + ' OK Done')

    def search(self, folder, verb):
        asked = re.fullmatch(r'SEARCH SINCE "?(\d{1,2})-([A-Z]{3})-(\d{4})"?', verb)
        if not asked or asked.group(2) not in MONTHS:
            raise Problem('The bridge can only search by date')
        since = calendar.timegm((int(asked.group(3)), MONTHS.index(asked.group(2)) + 1, int(asked.group(1)), 0, 0, 0))
        future, wanted = self.bridge.search(folder, since)
        until = time.monotonic() + READ_WAIT
        while True:
            try:
                found = future.result(15)['found']
                break
            except concurrent.futures.TimeoutError:
                if time.monotonic() > until:
                    raise Problem('Thunderbird took too long to look through the mailbox') from None
                self.say('* OK Still looking')  # the original program hangs up after two silent minutes
        shown, spoke = [], time.monotonic()
        for one in found:
            raw = self.bridge.message(one, wanted)
            if raw is not None:
                shown.append((one['date'] / 1000, raw))
            if time.monotonic() - spoke > 15:
                self.say('* OK Still reading')
                spoke = time.monotonic()
        return shown


def log(text):
    """Notes for finding a fault, in Thunderbird's console. Never an address, a subject or a word of anyone's mail."""
    with contextlib.suppress(OSError, ValueError):
        sys.stderr.write(time.strftime('%H:%M:%S ') + text + '\n')
        sys.stderr.flush()


def main():
    incoming, outgoing = sys.stdin.buffer, sys.stdout.buffer
    sys.stdout = sys.stderr  # a stray print must not end up in the conversation with Thunderbird
    if os.name == 'nt':
        import msvcrt
        msvcrt.setmode(incoming.fileno(), os.O_BINARY)
        msvcrt.setmode(outgoing.fileno(), os.O_BINARY)
    thunderbird = Thunderbird(incoming, outgoing)
    try:
        saved, held = settings()
        Bridge(thunderbird, saved, held)
    except (Problem, OSError) as problem:
        thunderbird.tell({'type': 'problem', 'text': str(problem)})
        return
    thunderbird.tell({'type': 'ready', 'version': VERSION, 'smtp': saved['smtp'], 'imap': saved['imap'], 'user': USER,
                      'password': saved['password'], 'certificate': str(home() / 'certificate.pem')})
    thunderbird.listen()
    os._exit(0)  # Thunderbird has closed: nothing can be sent or read any more


if __name__ == '__main__':
    main()
