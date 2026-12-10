# secrets-sops

**Package**: `sane-secrets-sops` 0.1.0, entry point `sops` in `sane.secrets`
**Licence**: Apache-2.0

A secrets provider for apps that want a file but not plain text. The app's
keys live in one file, `secrets.enc.env`, encrypted with
[SOPS](https://getsops.io) and an [age](https://age-encryption.org) key. Key
names stay readable and each value is encrypted, so the file can be committed
and reviewed. The age private key that opens it stays outside the repo.

When a command starts, `scripts/with-secrets.sh` asks SOPS to decrypt the file
into a pipe, keeps only the keys `.env.example` lists, and gives them to the
command in its environment. No plain value touches the disk or a command
line, and no account anywhere is needed.

## Turn it on

1. Install `sops` and `age` ([SOPS downloads](https://getsops.io/docs/#download)),
   and the plugin:

   ```sh
   python3 -m pip install --target .sane/secrets \
     "sane-secrets-sops @ git+https://github.com/tortu-community/sane@<tag>#subdirectory=plugins/secrets-sops"
   ```

2. Make an age key, outside the app folder, and back it up somewhere safe
   (a password manager, a printed copy):

   ```sh
   age-keygen -o ~/.config/sops/age/keys.txt   # macOS: ~/Library/Application Support/sops/age/keys.txt
   chmod 600 ~/.config/sops/age/keys.txt
   ```

   **Lose that key and every value in the file is gone.** A second
   recipient (a teammate's key, or a cloud KMS key) is the usual safety net.

3. Tell SOPS who can open the file, in `.sops.yaml` at the app root (the
   public key is the `age1…` line `age-keygen` printed):

   ```yaml
   creation_rules:
     - path_regex: secrets\.enc\.env$
       age: age1...
   ```

4. Create and fill the file; `sops edit` opens it decrypted in your editor and
   saves it encrypted:

   ```sh
   sops edit secrets.enc.env
   ```

5. Pin the plugin in the app's `pyproject.toml` and set the switch in `.env`:

   ```toml
   [tool.sane.secrets]
   sops = "0.1.0"
   ```

   ```sh
   SECRETS_PROVIDER=sops
   ```

6. Check it: `scripts/with-secrets.sh --check`.

On a server, copy the age key to the deploy user's key location (or point
`SOPS_AGE_KEY_FILE` at it), never into the app folder.

## Settings

| Setting | Default | What it is |
|---|---|---|
| `SOPS_FILE` | `secrets.enc.env` | The encrypted file, relative to the app root |
| `SOPS_AGE_KEY_FILE`, `SOPS_AGE_KEY`, `SOPS_AGE_KEY_CMD` | SOPS's own | Read by SOPS itself; set in the environment, not `.env` |

## What `--check` looks at

The `sops` CLI is on PATH; the file exists and is encrypted by SOPS; every
required key is in it (read from the names, without decrypting); the age key
exists, isn't inside the app folder and isn't readable by other users; and,
if all that is fine, that SOPS can open the file on this machine.

## Members

`references`, `launch`, `check`, plus `resolve` (values in memory), `list`
(names and the file's date) and `store`, which sets one key with
`sops set --value-stdin`, so the value reaches SOPS on stdin. That needs a
SOPS release that has `--value-stdin` (in the current SOPS docs). There's no
`retire`: `store` replaces the value in place, so nothing old is left to
archive.

## Limits

- The values end up in the command's environment, as with every provider
  today (see [the honest limit](../../docs/SECRETS_PROVIDERS.md#the-honest-limit)).
- Anyone with the repo and the age key can read every value, so the key gets
  the care a password manager's master password would.
- Rotation means re-encrypting for a new recipient (`sops updatekeys`) and
  changing the values; SOPS doesn't keep old versions.

## Credits

- [SOPS](https://github.com/getsops/sops), a CNCF project, MPL-2.0: the
  encryption, the file format and `sops set --value-stdin`. This plugin calls
  the `sops` command; it copies no SOPS code.
- [age](https://github.com/FiloSottile/age) by Filippo Valsorda, BSD-3-Clause:
  the key SOPS encrypts to.
- The plain-names, encrypted-values `.env` idea is also
  [dotenvx](https://dotenvx.com)'s; SOPS was picked for its years of use and
  its multiple-recipient rules.
