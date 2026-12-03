"""Dev-server config materialization: best-effort mkcert, HTTP fallback (FR-011).

Per sane-dev/specs/dev-server-config.md: the app serves at
``<prefix>.localhost``; HTTPS via a locally trusted mkcert certificate when
available, HTTP fallback (with a notice, never a failure) otherwise.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from sane_cli.scaffold.installer import Runner, default_runner

CERT_DIR = ".dev-certs"


@dataclass(frozen=True)
class DevServerResult:
    https: bool
    notice: str


def configure(
    target: Path,
    prefix: str,
    *,
    has_mkcert: bool,
    runner: Runner = default_runner,
) -> DevServerResult:
    """Provision dev certificates best-effort; never fails the scaffold."""
    dev_host = f"{prefix}.localhost"
    cert_dir = target / CERT_DIR
    if not has_mkcert:
        return DevServerResult(
            https=False,
            notice=(
                f"mkcert not found — dev server will use http://{dev_host}. "
                "Install mkcert and re-run './scripts/dev.sh' for HTTPS."
            ),
        )
    cert_dir.mkdir(parents=True, exist_ok=True)
    args = [
        "mkcert",
        "-cert-file",
        str(cert_dir / f"{dev_host}.pem"),
        "-key-file",
        str(cert_dir / f"{dev_host}-key.pem"),
        dev_host,
    ]
    try:
        result = runner(args, cwd=target)
    except Exception:
        result = None
    if result is None or result.returncode != 0:
        return DevServerResult(
            https=False,
            notice=(
                f"mkcert could not provision a certificate — dev server will use "
                f"http://{dev_host} (HTTPS is best-effort at init)."
            ),
        )
    return DevServerResult(https=True, notice=f"dev server configured for https://{dev_host}")
