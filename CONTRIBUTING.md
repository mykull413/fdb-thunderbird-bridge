# Working on the code

```
f-ck_data_brokers  <->  helper on your computer  <->  Thunderbird add-on  <->  your email account
```

The helper looks like an ordinary mail server to f-ck_data_brokers, which is not changed. [The design](docs/design.md) explains the details.

## Tests

You need Python 3.8 or later, Git and OpenSSL (Git for Windows includes it).

```
python tools/get_original.py
python -m unittest discover -s tests/compat -v
python -m unittest tests/test_install.py
```

These run the real f-ck_data_brokers with a made-up person and broker. No email is sent, and your own records are not touched.

On Windows, `python tests/thunderbird/trial.py` tests the whole chain with a second, hidden Thunderbird that has an empty profile.

## Staying up to date with the original

[UPSTREAM](UPSTREAM) names the last commit of f-ck_data_brokers that passed our tests. A daily check on GitHub tries its newest code. If that passes, the file moves forward. If not, the file stays put and an issue is opened.

To try the newest code yourself, run `python tools/get_original.py main` before the tests.

The daily check does not cover new versions of Thunderbird. Run the trial above for those.

## What is where

| Name | What it is |
| --- | --- |
| `install.bat` | Installs, updates or removes the bridge |
| `addon/` | The Thunderbird add-on |
| `helper/` | The local mail server, and its installer |
| `tests/compat/` | Tests against the unmodified f-ck_data_brokers |
| `tests/thunderbird/` | The whole chain, with a real Thunderbird |
| `tools/get_original.py` | Downloads f-ck_data_brokers for the tests |
| `tools/make_release.py` | Makes the ZIP file for a release |
| `tools/thunderbird-check/` | A test add-on: can Thunderbird and your provider do what the bridge needs? |
| `docs/` | The design and the practice run |
