# Thunderbird Bridge for f-ck_data_brokers

Use [f-ck_data_brokers](https://github.com/gary23w/f-ck_data_brokers) with the email accounts you already have in Thunderbird, **without an app password**.

> **This is a prototype.** It works in our tests, and in a practice run with a real Yahoo account. It has not been used with real brokers. To try it safely, follow [the practice run](docs/practice-run.md).
>
> This is an unofficial companion project. It is not made or endorsed by the authors of f-ck_data_brokers.

## Why

f-ck_data_brokers can send your deletion requests and read the replies, but signing in to a mailbox usually takes an app password. Some providers, Outlook.com among them, do not accept one. Thunderbird already signs in to those accounts.

## How it works

```
f-ck_data_brokers  <->  helper on your computer (127.0.0.1)  <->  Thunderbird add-on  <->  your email account
```

The original program can already use a mail server on your own computer. The helper looks like one, and passes the work to Thunderbird. The original program is not changed.

- Your email password is never asked for. The original program is given a password made up for the bridge.
- Practice mode is on at first: the bridge then writes only to your own addresses.
- Only messages that could be about your letters are passed on. The rest of your mailbox stays in Thunderbird.
- Thunderbird must be open when letters are sent or replies are read.
- It needs Windows, Python, and Thunderbird 153 or later.

More in [docs/design.md](docs/design.md).

## Install

You need Windows, [Python](https://www.python.org/downloads/) 3.8 or later, Thunderbird 153 or later with your account in it, and [f-ck_data_brokers](https://github.com/gary23w/f-ck_data_brokers). Run the `setup` of f-ck_data_brokers first, with the address of that account.

1. Download this project and double-click **`install.bat`**. It asks where f-ck_data_brokers is and connects it. Administrator rights are not needed.
2. In Thunderbird, open **Add-ons and Themes** and drag the file `thunderbird-bridge.xpi` onto the page. The installer opens the folder it is in.
3. On the page that opens, choose your account and press **Allow sending**.

Then use f-ck_data_brokers as usual: `send`, `inbox`, `auto --send --inbox`. It will not ask for a password. Practice mode is on until you turn it off on the bridge's page (the envelope button in Thunderbird).

To update, do steps 1 and 2 again and restart Thunderbird. To remove it, run `install.bat --remove`.

## Which version of the original works?

[UPSTREAM](UPSTREAM) names the last commit of the original program that passed our tests. Once this project is on GitHub, a daily check tries the original's newest code: if it passes, that file moves forward; if not, it stays put and an issue is opened.

## Running the tests

You need Python 3.8 or later, Git and OpenSSL (Git for Windows includes it).

```
python tools/get_original.py
python -m unittest discover -s tests/compat -v
```

To try the original's newest code, run `python tools/get_original.py main` first.

The tests run the real program against a stand-in mail server, and against our helper, with a made-up person and broker. No email is sent, and your own f-ck_data_brokers records are not touched.

On Windows, `python tests/thunderbird/trial.py` tests the whole chain with a second, hidden Thunderbird that has an empty profile.

## What is where

| Folder | What is in it |
| --- | --- |
| `install.bat` | Installs, updates or removes the bridge |
| `addon/` | The Thunderbird add-on |
| `helper/` | The local mail server, and its installer |
| `tests/compat/` | Tests against the unmodified original program |
| `tests/thunderbird/` | The whole chain, with a real Thunderbird |
| `tools/get_original.py` | Downloads the original program for the tests |
| `tools/thunderbird-check/` | A test add-on: can Thunderbird and your provider do what the bridge needs? |
| `docs/` | The design and the practice run |

## Reporting a problem

Never post real email addresses, letters, broker replies or your `state.json`. Describe what happened with made-up names.

## License

[MIT](LICENSE)
