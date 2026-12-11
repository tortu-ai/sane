# secrets-kit

**Package**: `sane-secrets-kit` 0.1.0 (test helper; no entry point)
**Licence**: Apache-2.0

The conformance kit every Sane secrets provider runs in its own tests. It
drives each member of [interface version 1](../../docs/SECRETS_PROVIDERS.md)
with a canary value handed back by stand-in CLIs, and fails if the canary
reaches a command line (the provider's own subprocesses or the command it hands
back), a log record, stdout or stderr, the output of `check()`,
`references()` or `list()`, or a file written under the test's folders. It
also fails a provider whose `references()` runs anything, and one that fetches
nothing at all.

```python
from sane_secrets_kit import Key, assert_conformant, make_canary


def test_conformant(tmp_path):
    canary = make_canary()
    # put a stand-in CLI on PATH that answers with the canary
    assert_conformant(
        MyProvider(),
        keys=[Key("API_KEY")],
        settings={},
        canary=canary,
        watch=[tmp_path],
        ignore=[tmp_path / "fake-state"],
    )
```

Never give it a real credential: the point is that no real one is needed.

**Borrowed:** the plugin examples' conformance tests in sane-cli
(`cli/tests/fixtures/plugin_examples/`) and the canary-token idea from
honeytoken practice. **New:** one kit that checks argv, logs, check output and
written files for every provider, so a third-party provider proves the same
rules Sane's own do.
