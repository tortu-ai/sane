**Secrets provider plugins** for `scripts/with-secrets.sh`: providers follow
interface version 1 and can be plugins found through the `sane.secrets` entry
point group, switched on only when pinned at an exact version in
`[tool.sane.secrets]`. `scripts/with-secrets.sh --check` reports whether the
provider is ready without showing a value. First plugin: an encrypted file
with SOPS and age (`plugins/secrets-sops`). See `docs/SECRETS_PROVIDERS.md`.
