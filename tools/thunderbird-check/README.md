# Bridge check

A small Thunderbird add-on that answers one question: can Thunderbird, with your email provider, do what the bridge needs? It is a test tool, not the bridge.

It sends **one** message, from you to yourself, and only after you press the button and allow it. It never writes to a data broker. The report holds only yes, no, counts and times, so it is safe to share.

## Run it

You need Thunderbird 153 or later, with the account already working in it.

1. In Thunderbird, open **Tools > Developer Tools > Debug Add-ons**. If there is no menu bar, press Alt.
2. Choose **Load Temporary Add-on** and pick `manifest.json` in this folder. A "Bridge check" tab opens.
3. Check that the right account is selected.
4. Press **Check reading**.
5. Press **Send one test message to myself**, and allow it when Thunderbird asks.
6. Press **Copy report**.

The add-on is gone after you restart Thunderbird, or press Remove on the same Debug Add-ons page.

## Reading the report

| Line | If it says NO |
| --- | --- |
| The provider kept the Message-ID | Replies may quote an ID the bridge does not expect. It would have to learn the provider's ID from the Sent folder or the reply. |
| The provider's sender checks are visible | The original program cannot tell a forged reply from a real one. Look at the inbox count from step 1, since mail to yourself may skip these checks. |
| Reading did not mark anything as read | The bridge would have to restore the unread mark. |
| The spam folder can be found | Replies filed as spam would be missed. |
