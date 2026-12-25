"""Does the original program, unchanged, still work with a bridge that looks like a mail server?

These tests run the program the way a person does (its commands, its MCP server and its documented FDB_ settings) and never
import its code. Each test has its own empty data folder and its own bridge. Everything stays on 127.0.0.1.

WithStandIn runs them against a stand-in that shows only what the original program needs. WithHelper runs the same tests
against our real helper. If the first fails, the original changed; if only the second fails, the fault is ours.

    python tools/get_original.py            download the version named in UPSTREAM
    python -m unittest discover -s tests/compat -v
"""

import concurrent.futures
import json
import os
import shutil
import smtplib
import ssl
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from fake_bridge import Bridge
from real_helper import HelperBridge

ROOT = Path(__file__).resolve().parents[2]
ORIGINAL = Path(os.environ.get('ORIGINAL', ROOT / '.original')).resolve() / 'fuck_data_brokers.py'
BROKER, DESK = 'Bridge Compat Test Broker', 'privacy@broker.example'
DELETED = 'We have deleted your personal information from our systems. Your request is complete.'


def openssl():
    found = shutil.which('openssl')
    git = shutil.which('git')
    if not found and git:  # Git for Windows brings its own
        for parent in Path(git).resolve().parents:
            for place in ('usr/bin/openssl.exe', 'mingw64/bin/openssl.exe'):
                if (parent / place).is_file():
                    return str(parent / place)
    return found


def make_certificate(folder, name):
    """A throwaway certificate for 127.0.0.1, made fresh for each run. No key is ever kept in the repository."""
    cert, key, config = folder / (name + '.pem'), folder / (name + '.key'), folder / (name + '.cnf')
    config.write_text('[req]\ndistinguished_name=dn\nx509_extensions=ext\nprompt=no\n[dn]\nCN=bridge-test\n[ext]\n'
                      'subjectAltName=IP:127.0.0.1\nbasicConstraints=critical,CA:TRUE\nkeyUsage=critical,digitalSignature,keyCertSign\n'
                      'subjectKeyIdentifier=hash\n', encoding='ascii')
    subprocess.run([openssl(), 'req', '-x509', '-newkey', 'rsa:2048', '-nodes', '-days', '2', '-config', str(config),
                    '-keyout', str(key), '-out', str(cert)], check=True, capture_output=True, timeout=30)
    return cert, key


def setUpModule():
    global FOLDER, CERT, KEY, OTHER_CERT
    if not ORIGINAL.is_file():
        raise RuntimeError('The original program is not here. Run: python tools/get_original.py')
    if not openssl():
        raise RuntimeError('These tests need openssl. Git for Windows includes it.')
    FOLDER = tempfile.TemporaryDirectory(prefix='bridge-compat-')
    unittest.addModuleCleanup(FOLDER.cleanup)
    CERT, KEY = make_certificate(Path(FOLDER.name), 'bridge')
    OTHER_CERT, _ = make_certificate(Path(FOLDER.name), 'other')


class Person:
    """One made-up person with the original program and an empty data folder."""

    def __init__(self, bridge, address='person@example.com'):
        self.bridge = bridge
        self.home = Path(tempfile.mkdtemp(dir=FOLDER.name)) / 'data'
        self.env = {key: value for key, value in os.environ.items() if not key.startswith('FDB_')}
        self.env.update(FDB_HOME=str(self.home.resolve()), PYTHONIOENCODING='utf-8', FDB_MAIL_CA_FILE=bridge.certificate, FDB_SMTP_PASS=bridge.password,
                        FDB_SMTP_HOST='127.0.0.1', FDB_SMTP_PORT=str(self.bridge.smtp_port), FDB_SMTP_SECURITY='ssl', FDB_SMTP_USER=bridge.user,
                        FDB_IMAP_HOST='127.0.0.1', FDB_IMAP_PORT=str(self.bridge.imap_port), FDB_IMAP_SECURITY='ssl')
        self.tool('fdb_setup', name='Test Person', email=address, place='california')
        self.run('add', BROKER, DESK, 'broker.example')
        self.tool('fdb_write_letters', match=BROKER, accept_warning='yes')

    def run(self, *command, typed=''):
        done = subprocess.run([sys.executable, str(ORIGINAL), *command], input=typed, env=self.env, cwd=FOLDER.name,
                              capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=60)
        return done.stdout + done.stderr

    def tool(self, called, /, **arguments):
        """Call one tool of the program's MCP server, its documented interface for other programs."""
        call = {'jsonrpc': '2.0', 'id': 1, 'method': 'tools/call', 'params': {'name': called, 'arguments': arguments}}
        said = self.run('mcp', typed=json.dumps(call) + '\n')
        try:
            result = json.loads(said.splitlines()[0])['result']
        except (IndexError, KeyError, ValueError):
            raise AssertionError(called + ' gave no usable answer: ' + said[:1000]) from None
        if result['isError']:
            raise AssertionError(called + ' failed: ' + result['content'][0]['text'])
        return json.loads(result['content'][0]['text'])

    def where(self):
        """Where the one request stands, in the program's own words."""
        return list(self.tool('fdb_status')['by_state'])

    def reference(self):
        """The reference in the letter's subject, as a broker sees it."""
        subject = str(self.bridge.sent[0]['Subject'])
        return subject[subject.index('req-'):][:12]


class Compatibility:
    maxDiff = None

    def person(self, address='person@example.com'):
        bridge = self.bridge(address)
        self.addCleanup(bridge.close)
        person = Person(bridge, address)
        self.addCleanup(lambda: self.assertEqual(person.bridge.errors, []))
        return person

    def sent(self, *args):
        person = self.person(*args)
        said = person.run('send')
        self.assertEqual(len(person.bridge.sent), 1, said)
        return person

    def check(self, person, expected):
        before = person.where()
        said = person.run('inbox')
        after = person.where()
        if expected is None:
            self.assertEqual(after, before, said)
        else:
            self.assertNotEqual(after, before, said)
            self.assertIn(expected, ' '.join(after).lower(), said)
        self.assertEqual(person.bridge.changes, [], 'The program tried to change the mailbox')
        return said

    def test_letter_reaches_the_bridge_once(self):
        person = self.sent()
        letter = person.bridge.sent[0]
        self.assertEqual((letter['To'], letter['From']), (DESK, 'person@example.com'))
        self.assertRegex(str(letter['Subject']), r'req-[0-9a-f]{8}')
        person.run('send')
        self.assertEqual(len(person.bridge.sent), 1, 'A second "send" sent the letter again')

    def test_reply_that_only_answers_the_message_id(self):
        person = self.sent()
        person.bridge.deliver(DELETED, DESK, 'Your privacy request', person.bridge.thunderbird_id())
        self.check(person, 'deleted')

    def test_reply_that_quotes_the_reference(self):
        person = self.sent()
        person.bridge.deliver(DELETED, DESK, 'Re: ' + person.reference())
        self.check(person, 'deleted')

    def test_reply_in_the_junk_folder(self):
        person = self.sent()
        person.bridge.deliver(DELETED, DESK, 'Re: ' + person.reference(), folder='Junk')
        self.check(person, 'deleted')

    def test_forged_reply_changes_nothing(self):
        person = self.sent()
        person.bridge.deliver(DELETED, DESK, 'Re: ' + person.reference(), auth='spf=fail; dkim=none; dmarc=fail header.from=broker.example')
        self.check(person, None)

    def test_stranger_changes_nothing(self):
        person = self.sent()
        person.bridge.deliver(DELETED, 'someone@stranger.example', 'Re: ' + person.reference(), auth='dmarc=pass header.from=stranger.example')
        self.check(person, None)

    def test_bounce_is_noticed(self):
        person = self.sent()
        letter = person.bridge.sent[0]
        body = ('Your message could not be delivered.\r\nFinal-Recipient: rfc822; ' + DESK + '\r\nAction: failed\r\nStatus: 5.1.1\r\n'
                'Diagnostic-Code: smtp; 550 5.1.1 User unknown, the address does not exist\r\n\r\n'
                'Message-ID: ' + person.bridge.thunderbird_id() + '\r\nSubject: ' + str(letter['Subject']) + '\r\nTo: ' + DESK)
        person.bridge.deliver(body, 'MAILER-DAEMON@relay.example', 'Undelivered Mail Returned to Sender', auth='none')
        # A dead address moves the request to the broker's website, since this one has a site on record.
        self.assertIn('bounced', self.check(person, 'form'))

    def test_outlook_address_is_allowed_through_the_bridge(self):
        # The program refuses password sign-in to Outlook's own server. It must not refuse the bridge's.
        # The address is never written to: it is only the From line of a letter to the stand-in.
        person = self.sent('bridge-compat-test@outlook.com')
        person.bridge.deliver(DELETED, DESK, 'Re: ' + person.reference())
        self.check(person, 'deleted')

    def test_settings_saved_with_setup(self):
        person = self.person()
        bridge = person.bridge
        for name in [name for name in person.env if name.startswith(('FDB_SMTP_', 'FDB_IMAP_')) and name != 'FDB_SMTP_PASS']:
            del person.env[name]
        answers = ['127.0.0.1:%d' % bridge.smtp_port, 'ssl', bridge.user, '127.0.0.1:%d' % bridge.imap_port, 'ssl', bridge.user, '']
        said = person.run('setup', '--mail', 'smtp', typed='\n'.join(answers) + '\n')
        said += person.run('send')
        self.assertEqual(len(bridge.sent), 1, said)
        bridge.deliver(DELETED, DESK, 'Re: ' + person.reference())
        self.check(person, 'deleted')

    def test_wrong_password_sends_nothing(self):
        person = self.person()
        person.env['FDB_SMTP_PASS'] = 'wrong'
        said = person.run('send')
        self.assertEqual(person.bridge.sent, [], said)
        person.env['FDB_SMTP_PASS'] = person.bridge.password
        said = person.run('send')
        self.assertEqual(len(person.bridge.sent), 1, 'The letter was lost after a refused password: ' + said)

    def test_unknown_certificate_sends_nothing(self):
        person = self.person()
        person.env['FDB_MAIL_CA_FILE'] = str(OTHER_CERT)
        said = person.run('send')
        self.assertEqual(person.bridge.sent, [], said)


class WithStandIn(Compatibility, unittest.TestCase):
    def bridge(self, address):
        return Bridge(str(CERT), str(KEY))

    def test_letters_carry_a_message_id(self):
        letter = self.sent().bridge.sent[0]
        self.assertRegex(str(letter['Message-ID']), r'^<[^<>]+>$')


class WithHelper(Compatibility, unittest.TestCase):
    def bridge(self, address, **env):
        return HelperBridge(address, home=tempfile.mkdtemp(dir=FOLDER.name), **env)

    def test_practice_mode_keeps_letters(self):
        person = self.person()
        person.bridge.change(allowed=['person@example.com'])
        said = person.run('send')
        self.assertEqual(person.bridge.sent, [])
        self.assertIn('Practice mode is on', said)
        person.bridge.change(allowed=['person@example.com', DESK])
        said = person.run('send')   # still waiting, and the address was not marked as dead
        self.assertEqual(len(person.bridge.sent), 1, said)

    def test_nothing_is_sent_before_setup(self):
        person = self.person()
        person.bridge.change(ready=False)
        said = person.run('send')
        self.assertEqual(person.bridge.sent, [])
        self.assertIn('not set up yet', said)
        self.assertIn('not set up yet', person.run('inbox'))

    def test_failed_look_is_reported(self):
        person = self.sent()
        person.bridge.mood = 'refuses'
        self.assertIn('Thunderbird could not look', person.run('inbox'))

    def test_letter_from_another_account_is_kept(self):
        person = self.person()
        person.bridge.change(**{'from': ['other@example.com']})
        self.assertIn('choose the matching account', person.run('send'))
        self.assertEqual(person.bridge.sent, [])

    def test_failed_send_is_tried_again(self):
        person = self.person()
        person.bridge.mood = 'refuses'
        self.assertIn('could not send this', person.run('send'))
        person.bridge.mood = 'well'
        said = person.run('send')
        self.assertEqual(len(person.bridge.sent), 1, said)

    def test_thunderbird_closing_after_the_send_does_not_send_twice(self):
        person = self.person()
        person.bridge.mood = 'dies'
        said = person.run('send')
        self.assertEqual(len(person.bridge.sent), 1, said)
        person.bridge.mood = 'well'
        person.bridge.start()
        said = person.run('send')
        self.assertIn('Sent: req-', said)
        self.assertEqual(len(person.bridge.sent), 1, 'The letter went out twice')
        # Its ID was learned from the Sent folder, so a reply is still recognised.
        person.bridge.deliver(DELETED, DESK, 'Your privacy request', person.bridge.thunderbird_id())
        self.check(person, 'deleted')

    def test_slow_answer_does_not_send_twice(self):
        bridge = self.bridge('person@example.com', FDB_BRIDGE_SEND_WAIT='1')
        self.addCleanup(bridge.close)
        person = Person(bridge)
        bridge.mood = 'slow'
        self.assertIn('did not finish in time', person.run('send'))
        bridge.release.set()
        said = person.run('send')
        self.assertIn('Sent: req-', said)
        self.assertEqual(len(bridge.sent), 1, 'The letter went out twice')

    def test_same_letter_may_go_out_again_later(self):
        # Once the program has heard that a letter was sent, an identical one is a new one.
        bridge = self.person().bridge
        for _ in range(2):
            with self.mail_server(bridge) as server:
                server.sendmail('person@example.com', [DESK], 'From: person@example.com\r\nTo: %s\r\nSubject: Reminder\r\nMessage-ID: <a@b>\r\n\r\nHello\r\n' % DESK)
        self.assertEqual(len(bridge.sent), 2)

    def mail_server(self, bridge):
        server = smtplib.SMTP_SSL('127.0.0.1', bridge.smtp_port, timeout=10, context=ssl.create_default_context(cafile=bridge.certificate))
        server.login(bridge.user, bridge.password)
        return server

    def test_other_mail_stays_in_thunderbird(self):
        person = self.sent()
        bridge = person.bridge
        bridge.deliver('See you on Sunday', 'friend@private.example', 'Dinner', auth='none')
        bridge.deliver('Your mail to friend@private.example failed', 'MAILER-DAEMON@relay.example', 'Undelivered', auth='none')
        self.check(person, None)
        self.assertNotIn(0, [one.get('message') for one in bridge.asked if one['type'] == 'read'])
        self.assertNotIn(b'example', b''.join(bridge.log), 'An address reached the log')
        self.assertNotIn('Subject', (bridge.home / 'letters.json').read_text(encoding='utf-8'))

    def test_helper_restart_keeps_ports_and_password(self):
        person = self.sent()
        before = person.bridge.ready
        person.bridge.close()
        person.bridge.start()
        self.assertEqual(person.bridge.ready, before)

    def test_first_starts_at_the_same_moment(self):
        with concurrent.futures.ThreadPoolExecutor(3) as pool:
            bridges = list(pool.map(lambda _: self.bridge('person@example.com', FDB_BRIDGE_FIRST_PORT='28525'), range(3)))
        for bridge in bridges:
            self.addCleanup(bridge.close)
        self.assertEqual(len({bridge.smtp_port for bridge in bridges}), 3)

    def test_port_in_use_is_reported(self):
        bridge = self.person().bridge
        out = subprocess.run([sys.executable, str(ROOT / 'helper' / 'bridge.py')], input=b'', capture_output=True, env=bridge.env, timeout=20).stdout
        self.assertEqual(json.loads(out[4:])['type'], 'problem')
        self.assertIn('in use by another program', json.loads(out[4:])['text'])


class Together(unittest.TestSuite):
    """The tests spend their time waiting for separate programs, so a few run at once. Nothing is shared between them."""

    def run(self, result, debug=False):
        tests = list(self)
        with concurrent.futures.ThreadPoolExecutor(min(6, os.cpu_count() or 1)) as pool:
            own = [unittest.TestResult() for _ in tests]
            list(pool.map(lambda pair: pair[0].run(pair[1]), zip(tests, own)))
        for test, one in zip(tests, own):
            result.startTest(test)
            for _, trace in one.failures:
                result.addFailure(test, (AssertionError, AssertionError('\n' + trace), None))
            for _, trace in one.errors:
                result.addError(test, (RuntimeError, RuntimeError('\n' + trace), None))
            if one.wasSuccessful():
                result.addSuccess(test)
            result.stopTest(test)
        return result


def load_tests(loader, tests, pattern):
    class Module(unittest.TestSuite):
        def run(self, result, debug=False):
            try:
                setUpModule()
                return Together([*loader.loadTestsFromTestCase(WithStandIn), *loader.loadTestsFromTestCase(WithHelper)]).run(result)
            finally:
                unittest.doModuleCleanups()
    return Module()


if __name__ == '__main__':
    unittest.main()
