# Design

## The rule that keeps updates from breaking us

The bridge uses only what the original program documents: its mail settings (`setup --mail smtp`, or the `FDB_SMTP_`, `FDB_IMAP_` and `FDB_MAIL_CA_FILE` variables) and ordinary SMTP and IMAP. It never imports the program's code and never reads or writes its records.

## What the helper must do

Marked **tested** where `tests/compat` shows the original program needs it or works with it.

1. Listen on `127.0.0.1` only, for SMTP and for read-only IMAP.
2. Use TLS from the first byte, with a certificate for `127.0.0.1` made on the person's own computer. The program refuses a certificate it was not told to trust. (**tested**)
3. Require a password made up for the bridge, never the person's email password. (**tested**)
4. Report a letter as accepted only once Thunderbird says it was sent. The program then records it as sent and never sends it again.
5. **Translate Message-IDs.** The program puts its own Message-ID on each letter and remembers it. Thunderbird uses a different one. The helper must store both, and put the program's ID back wherever Thunderbird's appears in a message it hands over (`In-Reply-To`, `References`, and the copy of the letter inside a bounce). Without this, a reply that does not quote the `req-` reference is not recognised. (**tested**)
6. Hand over the original headers, `Authentication-Results` above all. The program uses it to refuse forged replies. (**tested**)
7. Offer the inbox and a folder flagged `\Junk`. (**tested**)
8. Show only mail that could be about a letter. The add-on picks it, so the rest never leaves Thunderbird: mail from a broker's domain, mail with a `req-` reference in its subject, mail whose headers answer a letter's Message-ID, bounces that name a letter, and mail from the privacy-request services the original program knows. (**tested**)
9. Refuse with a temporary error (4xx) whenever a letter is not sent. A permanent one would make the program record the broker's address as dead. (**tested**)
10. Hang up when a search fails. After an ordinary refusal the program says "No new replies", which would be wrong. (**tested**)
11. Write a letter down before handing it to Thunderbird. If the answer is lost, look for the letter in Sent before sending it again. (**tested**)

## What the add-on must do

Tried with [the check add-on](../tools/thunderbird-check/README.md) in Thunderbird 153.9, first against a stand-in mail server, then with a real Yahoo account over IMAP (2026-12-25). Every check passed with Yahoo: it kept the Message-ID, showed its sender checks, and sending took about 2 seconds. The check add-on has not been run with other providers.

- Send with `messages.sendMessage`, which works in the background from Thunderbird 153. It returns the Message-ID that was used. (**tried**)
- Ask for the `messages.send` permission. Thunderbird accepts it only under `optional_permissions`, and shows its question only straight after a click, so setup needs a button for it. Thunderbird describes it to the person as sending email in bulk without visual feedback, and lists what was sent in the Activity Manager. (**tried**)
- Find mail with `messages.query`, and read it with `messages.getRaw` and `messages.getHeaders`. Both include `Authentication-Results`, and reading does not mark a message as read. (**tried**)
- Talk to the helper through native messaging (`runtime.connectNative`). (**tried**)
- Stay loaded while Thunderbird is open. That is why the add-on uses Manifest V2, whose background page is not put to sleep.

## Runs with real accounts

| Date | Provider | Thunderbird | Result |
| --- | --- | --- | --- |
| 2026-12-25 | Yahoo (IMAP) | 153.9 | A letter went to a second address, and its reply was read and recorded as done |
| 2026-12-25 | Gmail | 153.9 | Five requests went to real brokers, once each. Three brokers answered within a minute, with four messages, and the bridge linked each one to its letter by Message-ID |

## Known limits

- Letters sent before the bridge was set up are not in its record. Replies to them are found only by the `req-` reference in the subject.
- A folder with thousands of messages may take more than one inbox check. The page says so when it happens. The speed with a large real mailbox has not been measured.
- If Thunderbird does not keep copies in Sent, a letter whose answer was lost could go out twice.
- When Thunderbird refuses a letter, the original program calls it a sending limit of the email provider. The real reason is in quotes in the same message.
- Only one account at a time, only its own addresses, and no per-broker addresses (`alias_domain`, SimpleLogin).

## Still open

- Whether providers other than Yahoo and Gmail keep the Message-ID Thunderbird gives a letter. One that replaces it needs another way to match replies.
- Whether to offer the add-on on addons.thunderbird.net, which would also bring updates.
- macOS and Linux.
