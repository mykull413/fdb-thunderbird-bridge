# Thunderbird Bridge for f-ck_data_brokers

Send deletion requests with [f-ck_data_brokers](https://github.com/gary23w/f-ck_data_brokers) through the email account you already use in Thunderbird. **No app password needed.**

fdb-thunderbird-bridge is a standalone local mail bridge and Thunderbird add-on that [f-ck_data_brokers](https://github.com/gary23w/f-ck_data_brokers) can use to read and write from any email that is set up within Thunderbird.

**IMPORTANT: Thunderbird must be running (at least in the background) for this add-on to work.**

## Install

You need:

- Windows
- [Python](https://www.python.org/downloads/) 3.8 or later
- Thunderbird 153 or later, with your email account in it
- [f-ck_data_brokers](https://github.com/gary23w/f-ck_data_brokers), with its `setup` done for the same email address

Then:

1. Download the ZIP file from the [latest release](https://github.com/mykull413/fdb-thunderbird-bridge/releases/latest), and unzip it.
2. Double-click **`install.bat`** and follow the questions.
3. In Thunderbird, open **Add-ons and Themes** and drag in `thunderbird-bridge.xpi`. The installer opens its folder for you.
4. On the page that opens in Thunderbird (**Data broker bridge**), choose your account and press **Allow sending**.

## Use

Keep Thunderbird open and use f-ck_data_brokers as usual, for example `send` and `inbox`.

To try it without writing to a real company, turn on practice mode (the envelope button in Thunderbird) and follow [the practice run](docs/practice-run.md).

## Privacy

- The bridge never asks for your email password.
- It cannot move, delete or change your emails. It only reads mail and sends letters.
- It runs on your own computer, and only programs on your computer can connect to it.
- Programs need a password to use it. The installer makes a random one that works only on your computer.
- It passes on only messages that could be about your letters. The rest stay in Thunderbird.

## Update or remove

**Update:** repeat the install steps with the new download, then restart Thunderbird.

**Remove:**

1. Remove the add-on in Thunderbird, then close Thunderbird.
2. Run `install.bat --remove` from the unzipped download.
3. Run `setup --mail clear` in f-ck_data_brokers.

## Report a problem

Tell us your email provider, your Windows and Thunderbird versions, the step that went wrong, and the message you saw.

**Take out personal details first.** Don't post names, email addresses, letters, replies, or files from `.fuck_data_brokers` or `.fdb_thunderbird_bridge`.

## More

- [How it works](docs/design.md)
- [Working on the code](CONTRIBUTING.md)
- [MIT license](LICENSE)
