"""The whole chain, with a real Thunderbird: original program <-> helper <-> add-on <-> Thunderbird <-> a stand-in provider.

    python tools/get_original.py
    python tests/thunderbird/trial.py

Windows only for now. Starts a second, hidden Thunderbird with an empty profile in a temporary folder. Your own Thunderbird,
its profile, your registry and your f-ck_data_brokers records are not used. All mail stays on 127.0.0.1. Takes about 30 seconds.
Set THUNDERBIRD to the program's path if it is not found. Give a file name to save a picture of the setup page there.
"""

import base64
import email
import email.policy
import email.utils
import json
import os
import smtplib
import socket
import socketserver
import ssl
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / 'tests' / 'compat'), str(ROOT / 'helper')]
import connect  # noqa: E402
import install  # noqa: E402
import test_original as original  # noqa: E402

PLACES = [os.environ.get('THUNDERBIRD', ''), *(os.path.join(os.environ.get(base, ''), 'Mozilla Thunderbird', 'thunderbird.exe') for base in ('ProgramFiles', 'ProgramFiles(x86)'))]
ME, DESK = 'person@example.com', original.DESK


class Provider:
    """A mail provider with one mailbox (SMTP and POP3), and a broker that answers every letter."""

    def __init__(self):
        self.sent, self.box = [], []
        self.put('friend@private.example', 'Dinner', 'See you on Sunday')
        self.put('MAILER-DAEMON@example.com', 'Undelivered', 'Your mail to friend@private.example failed')
        self.smtp, self.pop = self.serve(self.do_smtp), self.serve(self.do_pop)

    def put(self, sender, subject, body, answers=''):
        lines = ['Authentication-Results: mx.example.com; dmarc=pass header.from=' + sender.split('@')[1], 'From: ' + sender, 'To: ' + ME, 'Subject: ' + subject,
                 'Message-ID: <%d@%s>' % (len(self.box), sender.split('@')[1]), 'Date: ' + email.utils.formatdate()]
        self.box.append('\r\n'.join(lines + (['In-Reply-To: ' + answers] if answers else []) + ['Content-Type: text/plain', '', body, '']).encode())

    def serve(self, talk):
        class Handler(socketserver.StreamRequestHandler):
            def handle(handler):
                talk(handler.rfile, lambda line: handler.wfile.write((line if isinstance(line, bytes) else line.encode()) + b'\r\n'))
        server = socketserver.ThreadingTCPServer(('127.0.0.1', 0), Handler)
        server.daemon_threads = True
        threading.Thread(target=server.serve_forever, daemon=True).start()
        return server.server_address[1]

    def do_smtp(self, lines, say):
        say('220 provider')
        for line in lines:
            verb = line.strip().upper()
            if verb == b'DATA':
                say('354 go ahead')
                raw = b''
                for piece in lines:
                    if piece == b'.\r\n':
                        break
                    raw += piece[1:] if piece.startswith(b'..') else piece
                letter = email.message_from_bytes(raw, policy=email.policy.default)
                self.sent.append(letter)
                if DESK in str(letter['To']):  # no reference and a subject of its own: only the ID tells what it answers
                    self.put('support@helpdesk-for-brokers.example', 'Ticket 4711', 'We received your message.', str(letter['Message-ID']))
                    self.put(DESK, 'Your privacy request', original.DELETED, str(letter['Message-ID']))
                say('250 ok')
            elif verb == b'QUIT':
                say('221 bye')
                return
            else:
                say('250 ok')

    def do_pop(self, lines, say):
        say('+OK')
        for line in lines:
            verb, _, rest = line.decode().strip().partition(' ')
            verb, box = verb.upper(), list(self.box)
            if verb == 'CAPA':
                say('+OK\r\nUSER\r\nUIDL\r\n.')
            elif verb == 'STAT':
                say('+OK %d %d' % (len(box), sum(map(len, box))))
            elif verb in ('LIST', 'UIDL'):
                say('\r\n'.join(['+OK', *('%d %s' % (n + 1, len(raw) if verb == 'LIST' else 'u%d' % n) for n, raw in enumerate(box)), '.']))
            elif verb == 'RETR':
                say('+OK')
                say(box[int(rest) - 1] + b'.')
            else:
                say('+OK')
                if verb == 'QUIT':
                    return


def preferences(provider, port):
    server, identity = 'mail.server.server1.', 'mail.identity.id1.'
    return {
        'mail.biff.show_alert': False, 'mail.biff.play_sound': False, 'mail.biff.show_tray_icon': False,  # the made-up mail must not reach the person's screen
        'marionette.port': port, 'mail.accountmanager.accounts': 'account1,account2', 'mail.accountmanager.defaultaccount': 'account1', 'mail.accountmanager.localfoldersserver': 'server2',
        'mail.account.account1.server': 'server1', 'mail.account.account1.identities': 'id1', 'mail.account.account2.server': 'server2',
        server + 'type': 'pop3', server + 'hostname': '127.0.0.1', server + 'port': provider.pop, server + 'userName': 'person', server + 'name': 'Trial', server + 'socketType': 0,
        server + 'authMethod': 3, server + 'leave_on_server': True, server + 'check_new_mail': False, server + 'login_at_startup': False,
        'mail.server.server2.type': 'none', 'mail.server.server2.hostname': 'Local Folders', 'mail.server.server2.userName': 'nobody', 'mail.server.server2.name': 'Local Folders',
        identity + 'useremail': ME, identity + 'fullName': 'Person', identity + 'smtpServer': 'smtp1', identity + 'valid': True, identity + 'htmlSigText': 'MY-SIGNATURE',
        'mail.smtpservers': 'smtp1', 'mail.smtp.defaultserver': 'smtp1', 'mail.smtpserver.smtp1.hostname': '127.0.0.1', 'mail.smtpserver.smtp1.port': provider.smtp,
        'mail.smtpserver.smtp1.authMethod': 1, 'mail.smtpserver.smtp1.try_ssl': 0, 'mail.smtpserver.smtp1.username': '',
        'extensions.webextOptionalPermissionPrompts': False,  # nobody is there to answer
        'app.update.auto': False, 'datareporting.policy.dataSubmissionEnabled': False, 'toolkit.telemetry.enabled': False, 'mailnews.start_page.enabled': False, 'mail.shell.checkDefaultClient': False,
        # Anything meant for the internet goes to a port where nothing listens.
        'network.proxy.type': 1, 'network.proxy.http': '127.0.0.1', 'network.proxy.http_port': 9, 'network.proxy.ssl': '127.0.0.1', 'network.proxy.ssl_port': 9}


class Thunderbird:
    def __init__(self, folder, provider):
        program = next((place for place in PLACES if place and os.path.isfile(place)), None)
        if not program:
            sys.exit('Thunderbird was not found. Set THUNDERBIRD to its path.')
        with socket.create_server(('127.0.0.1', 0)) as spare:
            port = spare.getsockname()[1]
        profile = folder / 'profile'
        profile.mkdir(exist_ok=True)
        (profile / 'user.js').write_text(''.join('user_pref(%s, %s);\n' % (json.dumps(k), json.dumps(v)) for k, v in preferences(provider, port).items()), encoding='utf-8')
        self.process = subprocess.Popen([program, '--marionette', '--remote-allow-system-access', '--headless', '--no-remote', '--profile', str(profile)],
                                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=dict(os.environ, FDB_BRIDGE_HOME=str(folder / 'bridge')))
        until = time.time() + 40
        while True:
            try:
                self.line = socket.create_connection(('127.0.0.1', port), 60)
                break
            except OSError:
                if time.time() > until:
                    raise
                time.sleep(0.3)
        self.incoming, self.count = self.line.makefile('rb'), 0
        self.read()
        self.command('WebDriver:NewSession')
        self.command('Marionette:SetContext', value='chrome')

    def read(self):
        size = b''
        while (one := self.incoming.read(1)) != b':':
            size += one
        return json.loads(self.incoming.read(int(size)))

    def command(self, name, **details):
        self.count += 1
        data = json.dumps([0, self.count, name, details]).encode()
        self.line.sendall(b'%d:%s' % (len(data), data))
        _, _, problem, result = self.read()
        if problem:
            raise RuntimeError(str(problem)[:600])
        return result

    def run(self, script, *args):
        """Run a script with Thunderbird's own rights."""
        value = self.command('WebDriver:ExecuteAsyncScript', sandbox='system', newSandbox=True, args=list(args),
                             script='const done = arguments[arguments.length - 1]; (async (...args) => {' + script + '})(...arguments).then(v => done([v]), e => done("" + e + e?.stack));')['value']
        if not isinstance(value, list):
            raise RuntimeError(value)
        return value[0]

    PAGE = '''const window = Services.wm.getMostRecentWindow("mail:3pane");
        const browser = window.document.getElementById("tabmail").tabInfo.map(tab => tab.browser || tab.linkedBrowser).find(one => one?.currentURI?.spec.endsWith("setup.html"));'''

    def page(self, script):
        """Run a script in the add-on's setup page, as if the person had just clicked."""
        inside = '{ const { document } = content; const click = content.windowUtils.setHandlingUserInput(true); let value; try { value = (() => {' + script + '})(); } finally { click.destruct(); } sendAsyncMessage(%s, value); }'
        return self.run(self.PAGE + '''const name = "answer" + Math.random(); const manager = browser.messageManager;
            return new Promise(done => { manager.addMessageListener(name, message => done(message.data));
              manager.loadFrameScript("data:application/javascript;charset=utf-8," + encodeURIComponent(args[0].replace("%s", JSON.stringify(name))), false); });''', inside)

    def point_at(self, about):
        """Stand in for the registry entry the installer makes, for this Thunderbird only. After its first look, Thunderbird
        keeps the way it looks in _lookup, so both are replaced: a bridge installed on this computer must not be used."""
        self.run('''const { NativeManifests } = ChromeUtils.importESModule("resource://gre/modules/NativeManifests.sys.mjs");
            NativeManifests._lookup = NativeManifests._winLookup = async function (type, name, context) { const manifest = await this._tryPath(type, args[0], name, context, true); return manifest && { path: args[0], manifest }; };''', str(about))

    def picture(self, path):
        data = self.run(self.PAGE + '''const map = await browser.browsingContext.currentWindowGlobal.drawSnapshot(new window.DOMRect(0, 0, 900, 1250), 1, "white", true);
            const canvas = window.document.createElementNS("http://www.w3.org/1999/xhtml", "canvas"); canvas.width = map.width; canvas.height = map.height;
            canvas.getContext("2d").drawImage(map, 0, 0); return canvas.toDataURL().split(",")[1];''')
        Path(path).write_bytes(base64.b64decode(data))

    def get_mail(self, expect):
        self.run('''const { MailServices } = ChromeUtils.importESModule("resource:///modules/MailServices.sys.mjs");
            const server = MailServices.accounts.accounts.find(one => one.incomingServer.type == "pop3").incomingServer;
            const inbox = server.rootFolder.getFolderWithFlags(Ci.nsMsgFolderFlags.Inbox); server.getNewMessages(server.rootFolder, null, null);
            for (let n = 0; n < 60 && inbox.getTotalMessages(false) < args[0]; n++) { await new Promise(done => window.setTimeout(done, 100)); }
            if (inbox.getTotalMessages(false) < args[0]) { throw new Error("The mail did not arrive"); }''', expect)

    def quit(self):
        """Close as a person would, so that Thunderbird saves what it knows."""
        self.command('Marionette:Quit', flags=['eForceQuit'])
        self.process.wait(30)

    def close(self):
        subprocess.run(['taskkill', '/PID', str(self.process.pid), '/T', '/F'], capture_output=True)


def until(check, wanted, seconds=15):
    end = time.time() + seconds
    while wanted not in (said := str(check())):
        if time.time() > end:
            raise AssertionError('Expected "%s", got: %s' % (wanted, said))
        time.sleep(0.2)
    return said


def passed(text):
    print('ok  ' + text, flush=True)


def trial(folder, picture):
    provider, bird, person = Provider(), None, None
    try:
        bird = Thunderbird(folder, provider)
        bird.run('''const login = Cc["@mozilla.org/login-manager/loginInfo;1"].createInstance(Ci.nsILoginInfo);
            login.init("mailbox://127.0.0.1", null, "mailbox://127.0.0.1", "person", "any", "", ""); await Services.logins.addLoginAsync(login);''')
        assert install.bridge.home() == folder / 'bridge'
        about = install.write(folder / 'bridge')
        saved = install.prepare()
        bird.point_at(about)
        bird.get_mail(2)
        bird.command('Addon:Install', path=str(folder / 'bridge' / 'thunderbird-bridge.xpi'), temporary=False)
        status = lambda: bird.page('return document.getElementById("status").textContent') if bird.run(bird.PAGE + 'return Boolean(browser)') else ''
        until(status, 'Choose an account')
        passed('Thunderbird started the helper')

        bridge = type('Settings', (), {'smtp_port': saved['smtp'], 'imap_port': saved['imap'], 'password': saved['password'], 'user': 'thunderbird-bridge',
                                       'certificate': str(folder / 'bridge' / 'certificate.pem')})
        person = original.Person(bridge, ME)
        # From here on the program knows only what the installer told it: no settings and no password in the environment.
        for name in [name for name in person.env if name.startswith(('FDB_SMTP_', 'FDB_IMAP_', 'FDB_MAIL_'))]:
            del person.env[name]
        with mock.patch.dict(os.environ, FDB_HOME=person.env['FDB_HOME']):
            program = connect.find(str(original.ORIGINAL))
            assert connect.knows_the_person(program)
            connect.connect(program, saved)
        said = person.run('send')
        assert 'not set up yet' in said and not provider.sent, said
        passed('nothing is sent before setup')

        bird.page('const list = document.getElementById("account"); list.selectedIndex = 1; list.dispatchEvent(new content.Event("change"))')
        until(status, 'Allow sending')
        bird.page('document.getElementById("permission").click()')
        until(status, 'real brokers')
        passed('practice mode is off for a new person')
        bird.page('document.getElementById("practice").click()')
        until(status, 'practice mode')
        if picture:
            bird.picture(picture)
        assert 'Practice mode is on' in person.run('send') and not provider.sent
        passed('practice mode keeps the letter')

        bird.page('document.getElementById("practice").click()')
        until(status, 'real brokers')
        said = person.run('send')
        assert 'Sent: req-' in said and len(provider.sent) == 1, said
        letter = provider.sent[0]
        wanted = next(iter((folder / 'person').rglob('*request.eml')), None) or next(iter(person.home.rglob('*.eml')))
        written = email.message_from_bytes(wanted.read_bytes(), policy=email.policy.default)
        plain = lambda message: ''.join(message.get_content().split())
        assert (str(letter['To']), str(letter['Subject'])) == (DESK, str(written['Subject'])), (letter['To'], letter['Subject'])
        assert letter.get_content_type() == 'text/plain' and plain(letter) == plain(written), letter.get_content()
        passed('the letter went out, word for word')

        bird.get_mail(4)
        said = person.run('inbox')
        assert 'deleted' in ' '.join(person.where()), said
        passed('the reply was read and matched by its Message-ID alone')
        assert 'helpdesk' in said, said
        passed('a reply from an unknown address was found by its headers')

        # As if Thunderbird had closed between sending a letter and saying so.
        def again():
            with smtplib.SMTP_SSL('127.0.0.1', saved['smtp'], timeout=30, context=ssl.create_default_context(cafile=bridge.certificate)) as server:
                server.login(bridge.user, bridge.password)
                server.sendmail(ME, [DESK], 'From: %s\r\nTo: %s\r\nSubject: Reminder\r\nMessage-ID: <x@y>\r\n\r\nPlease answer.\r\n' % (ME, DESK))
        again()
        record = folder / 'bridge' / 'letters.json'
        letters = json.loads(record.read_text(encoding='utf-8'))
        letters[-1].update(state='sending', thunderbird_id='')
        bird.run('''const { ExtensionParent } = ChromeUtils.importESModule("resource://gre/modules/ExtensionParent.sys.mjs");
            const { AddonManager } = ChromeUtils.importESModule("resource://gre/modules/AddonManager.sys.mjs");
            await (await AddonManager.getAddonByID(args[0])).disable();''', install.ADDON)
        time.sleep(1)
        record.write_text(json.dumps(letters), encoding='utf-8')
        bird.run('''const { AddonManager } = ChromeUtils.importESModule("resource://gre/modules/AddonManager.sys.mjs");
            await (await AddonManager.getAddonByID(args[0])).enable();''', install.ADDON)
        for _ in range(40):
            try:
                again()
                break
            except (OSError, smtplib.SMTPException):
                time.sleep(0.25)
        else:
            raise AssertionError('The helper did not come back')
        assert len(provider.sent) == 2, 'The letter went out twice'
        assert json.loads(record.read_text(encoding='utf-8'))[-1]['thunderbird_id']
        passed('a letter whose fate was unknown was found in Sent, not sent again')

        bird.quit()
        assert 'refused' in (said := person.run('inbox')).lower() or 'did not work' in said.lower(), said
        passed('with Thunderbird closed, the program says so')
        bird = Thunderbird(folder, provider)
        bird.point_at(about)
        found = bird.run('''const { AddonManager } = ChromeUtils.importESModule("resource://gre/modules/AddonManager.sys.mjs");
            const one = await AddonManager.getAddonByID(args[0]); if (!one?.isActive) { return ""; } await one.disable(); await one.enable();
            Services.wm.getMostRecentWindow("mail:3pane").document.getElementById("tabmail").openTab("contentTab", { url: WebExtensionPolicy.getByID(args[0]).getURL("setup.html"), linkHandler: "single-page",
              userContextId: 0, initialBrowsingContextGroupId: WebExtensionPolicy.getByID(args[0]).browsingContextGroupId, triggeringPrincipal: WebExtensionPolicy.getByID(args[0]).extension.principal });
            return "yes";''', install.ADDON)
        assert found, 'The add-on is gone after a restart'
        passed('the add-on is still there after Thunderbird restarts')
        until(status, 'real brokers')
        passed('its account, permission and choices are too')
    finally:
        if bird:
            bird.close()
        if person:
            person.run('setup', '--mail', 'clear')  # takes the trial's password out of the Windows password manager


def main():
    with tempfile.TemporaryDirectory(prefix='bridge-trial-', ignore_cleanup_errors=True) as folder:
        original.FOLDER = tempfile.TemporaryDirectory(prefix='bridge-trial-person-', ignore_cleanup_errors=True)
        # The installer's code runs in this process: it must see the throwaway folder too, never the person's own bridge.
        with original.FOLDER, mock.patch.dict(os.environ, FDB_BRIDGE_HOME=str(Path(folder) / 'bridge')):
            trial(Path(folder), sys.argv[1] if len(sys.argv) > 1 else '')
    print('The whole chain works.')


if __name__ == '__main__':
    main()
