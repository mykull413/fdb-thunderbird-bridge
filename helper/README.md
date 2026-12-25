# Helper

A mail server for this computer only, with Thunderbird behind it. Python 3.8 or later, nothing else to install.

- `bridge.py` is the server. Thunderbird starts it and it stops when Thunderbird closes.
- `certificate.py` makes its certificate at the first start.
- `install.py` tells Thunderbird where it is; `install.py --remove` undoes that.

It keeps four files in `.fdb_thunderbird_bridge` in your home folder: `bridge.json` (ports and the made-up password), `certificate.pem`, `key.pem` and `letters.json` (for each letter: the address, the Message-IDs, the time and a fingerprint of its text, so that none goes out twice).
