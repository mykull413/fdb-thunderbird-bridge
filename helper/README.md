# Helper

A mail server for this computer only, with Thunderbird behind it. Python 3.8 or later, nothing else to install.

- `bridge.py` is the server. Thunderbird starts it and it stops when Thunderbird closes.
- `certificate.py` makes its certificate at the first start.
- `install.py` installs, updates and removes it. `install.bat` in the main folder starts it.
- `connect.py` points f-ck_data_brokers at the bridge, through its own `setup --mail smtp --remember`.

The installer copies the helper into `.fdb_thunderbird_bridge` in your home folder, so the download can be moved or deleted. Also there: `bridge.json` (ports and the made-up password), `certificate.pem`, `key.pem`, `thunderbird-bridge.xpi` (the add-on), and `letters.json` (for each letter: the address, the Message-IDs, the time and a fingerprint of its text, so that none goes out twice).
