# Practice run

Try the bridge with your own account and no real broker. You play the broker, from a second email address of yours. Allow about 15 minutes.

You need Windows, Python, Thunderbird 153 or later with your account in it, and a second address you can send from.

Type the commands in one PowerShell window, opened in this project's folder. The first line gives the practice its own records, apart from any real ones. **It counts only in that window**, so if you open a new one, type it again.

```powershell
$env:FDB_HOME = "$HOME\.fdb_practice"
```

## 1. Install

```powershell
python helper\install.py
```

This writes two files into `.fdb_thunderbird_bridge` in your home folder and one entry in your own part of the Windows registry. `python helper\install.py --remove` undoes it.

In Thunderbird: **Tools > Developer Tools > Debug Add-ons > Load Temporary Add-on**, then pick `addon\manifest.json`. The bridge's page opens. The add-on is gone after Thunderbird restarts; load it again to go on.

## 2. Set up the bridge

On its page:

1. Choose your account.
2. Press **Allow sending** and accept.
3. **Leave practice mode on**, and type your second address in the box under it. Click somewhere else to save it.

The top should say "Ready, in practice mode".

## 3. Set up f-ck_data_brokers

```powershell
python tools\get_original.py
```

```powershell
python .original\fuck_data_brokers.py setup
```

Use the address of the account you chose. The name can be made up.

```powershell
python .original\fuck_data_brokers.py setup --mail smtp
```

Copy each answer from section 4 of the bridge's page.

## 4. Send a letter

Give the program the bridge's password, for this window only:

```powershell
$env:FDB_SMTP_PASS = (Get-Content "$HOME\.fdb_thunderbird_bridge\bridge.json" -Raw | ConvertFrom-Json).password
```

Put your second address in place of `second@example.com`:

```powershell
python .original\fuck_data_brokers.py add "Practice Broker" second@example.com
```

```powershell
python .original\fuck_data_brokers.py letters --match "Practice Broker"
```

```powershell
python .original\fuck_data_brokers.py send
```

The letter should arrive at your second address.

If it asks for an "app password", it means the bridge's made-up password, not one from your email provider. The first line of this step fills it in for that window, so the question should not appear.

## 5. Answer it

From the second address, reply with:

> We have deleted your personal information from our systems.

When the reply is in Thunderbird:

```powershell
python .original\fuck_data_brokers.py inbox
```

It should say "They say it is done."

## Cleaning up

Remove the add-on on the Debug Add-ons page, run `python helper\install.py --remove`, and delete the folder `.fdb_practice` in your home folder.
