# Practice run

Try the bridge with your own account and no real broker. You play the broker, from a second email address of yours. Allow about 15 minutes.

You need Windows, Python, [Git](https://git-scm.com/), Thunderbird 153 or later with your account in it, and a second address you can send from.

Type the commands in one PowerShell window, opened in this project's folder. These two give the practice its own records and its own bridge settings in f-ck_data_brokers. **The first counts only in that window**, so if you open a new one, type it again.

```powershell
$env:FDB_HOME = "$HOME\.fdb_practice"
```

```powershell
python tools\get_original.py
```

## 1. Set up f-ck_data_brokers

```powershell
python .original\fuck_data_brokers.py setup
```

Use the address of the account you have in Thunderbird. The name can be made up.

## 2. Install the bridge

```powershell
.\install.bat --original .original
```

Then drag `thunderbird-bridge.xpi` onto Thunderbird's **Add-ons and Themes** page, as the installer says.

## 3. Set up the bridge's page

It opens by itself. Later, use the envelope button in Thunderbird.

1. Choose your account.
2. **Turn practice mode on**, and type your second address in the box under it. Click somewhere else to save it.
3. Press **Allow sending** and accept.

The top should say "Ready, in practice mode".

## 4. Send a letter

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

If it asks for an "app password", it was not connected in step 2. Run that step again.

## 5. Answer it

From the second address, reply with:

> We have deleted your personal information from our systems.

When the reply is in Thunderbird:

```powershell
python .original\fuck_data_brokers.py inbox
```

It should say "They say it is done."

## Cleaning up

Practice mode stays on until you turn it off on the bridge's page. While it is on, real companies get nothing.

```powershell
python .original\fuck_data_brokers.py setup --mail clear
```

Then delete the folder `.fdb_practice` in your home folder. To use the bridge with your real records, open a new window and run `install.bat` again. To stop using it, remove the add-on in Thunderbird, close Thunderbird, and run `install.bat --remove`.
