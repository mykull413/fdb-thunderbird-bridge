"""A stand-in for the bridge: a small SMTP and IMAP server on 127.0.0.1 that never sends anything anywhere.

It behaves as the finished bridge must:
  * TLS from the first byte, and a password made up for the bridge (never the person's email password);
  * Thunderbird chooses its own Message-ID when it sends, so a reply quotes an ID the original program has never seen.
    The bridge remembers both and puts the program's ID back in the mail it hands over.

Every message is kept in memory. A recipient outside the reserved .example domain is an error in the test.
"""

import base64
import email
import email.policy
import email.utils
import re
import socketserver
import ssl
import threading
import time

USER, PASSWORD = 'bridge-user', 'made-up-for-the-bridge'


class Bridge:
    user, password = USER, PASSWORD

    def __init__(self, cert, key):
        self.certificate = cert
        self.sent = []                               # messages the program sent, as parsed emails
        self.folders = {'INBOX': [], 'Junk': []}     # raw replies waiting to be read
        self.ids = {}                                # Thunderbird's Message-ID -> the program's
        self.changes = []                            # IMAP commands that would have changed the mailbox
        self.errors = []
        self.tls = ssl.create_default_context(ssl.Purpose.CLIENT_AUTH)
        self.tls.load_cert_chain(cert, key)
        self.smtp = self._serve(Smtp)
        self.imap = self._serve(Imap)

    def _serve(self, handler):
        server = Server(('127.0.0.1', 0), handler)
        server.bridge = self
        threading.Thread(target=server.serve_forever, kwargs={'poll_interval': 0.05}, daemon=True).start()
        return server

    @property
    def smtp_port(self):
        return self.smtp.server_address[1]

    @property
    def imap_port(self):
        return self.imap.server_address[1]

    def close(self):
        for server in (self.smtp, self.imap):
            server.shutdown()
            server.server_close()

    def accept(self, raw):
        """The program handed over a letter. Thunderbird would send it, under an ID of its own."""
        message = email.message_from_bytes(raw, policy=email.policy.default)
        self.sent.append(message)
        self.ids['<thunderbird-%d@mail.example>' % len(self.sent)] = str(message['Message-ID']).strip()

    def thunderbird_id(self, number=-1):
        return list(self.ids)[number]

    def deliver(self, body, sender, subject, reply_to='', auth='dmarc=pass header.from=broker.example', folder='INBOX'):
        """Put a reply in the mailbox, as the bridge would hand it over: with the program's own ID put back."""
        number = sum(map(len, self.folders.values())) + 1
        lines = ['Authentication-Results: mx.example.com; ' + auth, 'From: ' + sender, 'To: person@example.com', 'Subject: ' + subject,
                 'Message-ID: <reply-%d@broker.example>' % number, 'Date: ' + email.utils.formatdate()]
        if reply_to:
            lines += ['In-Reply-To: ' + reply_to, 'References: ' + reply_to]
        raw = '\r\n'.join(lines + ['Content-Type: text/plain; charset=utf-8', '', body, ''])
        for theirs, original in self.ids.items():
            if original:  # the real helper does this part itself
                raw = raw.replace(theirs, original)
        self.folders[folder].append(raw.encode('utf-8'))


class Server(socketserver.ThreadingTCPServer):
    daemon_threads = True

    def handle_error(self, request, client_address):
        import sys
        problem = sys.exc_info()[1]
        if not isinstance(problem, (ssl.SSLError, ConnectionError)):  # a client that refuses the certificate hangs up
            self.bridge.errors.append(repr(problem))


class Handler(socketserver.StreamRequestHandler):
    timeout = 20

    def setup(self):
        self.request.settimeout(self.timeout)
        self.request = self.server.bridge.tls.wrap_socket(self.request, server_side=True)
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
            line = self.rfile.readline()
            if not line:
                return
            yield line.decode('utf-8', 'replace').rstrip('\r\n')


class Smtp(Handler):
    def handle(self):
        signed_in = False
        self.say('220 bridge')
        for line in self.lines():
            verb = line.upper()
            if verb.startswith('EHLO'):
                self.say('250-bridge\r\n250 AUTH PLAIN')
            elif verb.startswith('AUTH PLAIN'):
                given = base64.b64decode(line.split()[2]).decode('utf-8').split('\0')[1:]
                signed_in = given == [USER, PASSWORD]
                self.say('235 ok' if signed_in else '535 wrong password')
            elif verb.startswith('QUIT'):
                self.say('221 bye')
                return
            elif verb.startswith(('RSET', 'NOOP')):
                self.say('250 ok')
            elif not signed_in:
                self.say('530 sign in first')
            elif verb.startswith('RCPT'):
                address = re.search(r'<([^>]*)>', line).group(1)
                if not address.endswith('.example'):
                    self.bridge.errors.append('A test letter was addressed outside .example')
                    self.say('550 not in a test')
                else:
                    self.say('250 ok')
            elif verb == 'DATA':
                self.say('354 go ahead')
                data = b''
                while True:
                    piece = self.rfile.readline()
                    if piece == b'.\r\n':
                        break
                    if not piece:
                        return
                    data += piece[1:] if piece.startswith(b'..') else piece
                self.bridge.accept(data)
                self.say('250 ok')
            elif verb.startswith('MAIL'):
                self.say('250 ok')
            else:
                self.say('502 the stand-in does not know this command')


class Imap(Handler):
    def handle(self):
        signed_in, folder = False, None
        self.say('* OK bridge')
        for line in self.lines():
            tag, _, command = line.partition(' ')
            verb = command.upper()
            if verb.startswith('CAPABILITY'):
                self.say('* CAPABILITY IMAP4rev1')
            elif verb.startswith('LOGIN'):
                user, password = command.split(' ', 2)[1:]
                signed_in = user.strip('"') == USER and password.strip('"') == PASSWORD
                if not signed_in:
                    self.say(tag + ' NO wrong password')
                    continue
            elif verb.startswith('LOGOUT'):
                self.say('* BYE')
                self.say(tag + ' OK bye')
                return
            elif verb.startswith('NOOP'):
                pass
            elif not signed_in:
                self.say(tag + ' NO sign in first')
                continue
            elif verb.startswith('LIST'):
                self.say('* LIST () "/" "INBOX"')
                self.say('* LIST (\\Junk) "/" "Junk"')
            elif verb.startswith('EXAMINE'):
                name = command.split(' ', 1)[1].strip('"')
                if name not in self.bridge.folders:
                    self.say(tag + ' NO no such folder')
                    continue
                folder = self.bridge.folders[name]
                self.say('* %d EXISTS' % len(folder))
            elif verb.startswith('SEARCH'):
                self.say(('* SEARCH ' + ' '.join(str(n + 1) for n in range(len(folder)))).rstrip())
            elif verb.startswith('FETCH'):
                if 'BODY[' in verb:  # only BODY.PEEK[ leaves the unread mark alone
                    self.bridge.changes.append(command)
                for number in map(int, command.split()[1].split(',')):
                    raw, name = folder[number - 1], 'BODY[]'
                    if 'HEADER' in verb:
                        raw, name = raw.split(b'\r\n\r\n', 1)[0] + b'\r\n\r\n', 'BODY[HEADER]'
                    arrived = time.strftime('%d-%b-%Y %H:%M:%S +0000', time.gmtime())
                    self.wfile.write(('* %d FETCH (INTERNALDATE "%s" %s {%d}\r\n' % (number, arrived, name, len(raw))).encode() + raw + b')\r\n')
            else:
                if verb.startswith(('SELECT', 'STORE', 'EXPUNGE', 'APPEND', 'COPY', 'MOVE', 'DELETE')):
                    self.bridge.changes.append(command)
                self.say(tag + ' BAD the stand-in does not know this command')
                continue
            self.say(tag + ' OK done')
