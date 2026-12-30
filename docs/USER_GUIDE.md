# User guide

Start COSMOMINE (see the [README](../README.md)) and open http://127.0.0.1:8765. Labels show what each value is: **Public** (safe to share), **Secret** (never share or export), **System** (random, from your operating system).

## Encrypt

1. **Celestial map:** choose a catalogue, an epoch and the number of stars, then *Build map*. The defaults work.
2. **Keys:** *Generate secret key*. Save it as a protected key file, or copy it to a safe place. It disappears when you close the window.
3. **Encrypt:** type a message or choose a file, then *Encrypt* and *Download encrypted file*.
4. Send the `.cosmo` file by any route. Send the key by a *different, safe* route.

## Decrypt, also on another computer

1. **Decrypt:** choose the `.cosmo` file. COSMOMINE shows its public metadata and whether it can rebuild the same map.
2. Enter the key or passphrase, then *Decrypt*.

If the message used an imported catalogue, import the same CSV with the same id, release and epoch first.

## Messages you may see

| Message | Meaning |
|---|---|
| The secret is wrong, or the message's metadata was altered | Check the key first |
| The message or its metadata was altered | The file is damaged or was tampered with. Ask for it again |
| The reference catalogue is not installed here | Import the catalogue that the sender used |
| The installed catalogue has different content | Same name, other data. Get the sender's exact file |
| This message is authentic but was already opened here | A repeat. Choose *Open it, but warn* if you expected it |

## Command line

```
cosmomine keygen --out my.cosmokey
cosmomine encrypt letter.pdf --out letter.cosmo --key-file my.cosmokey --epoch 2026.5 --stars 64
cosmomine inspect letter.cosmo
cosmomine decrypt letter.cosmo --out letter-copy.pdf --key-file my.cosmokey
cosmomine map --epoch now
```

Replace `--key-file` with `--passphrase` to use a passphrase. For scripts, `COSMOMINE_PASSPHRASE` supplies it. `cosmomine --help` lists everything.

## Experiments

**Experiments** runs any of the five and keeps the history. Each run can be downloaded as data (JSON) or as a report (Markdown). Runs labelled *Shipped reference* came with the software; do not mix their timings with yours.
