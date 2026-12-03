"""dev-server: ``<prefix>.localhost`` resolves to loopback; cert-location WARN."""

from __future__ import annotations

from sane_cli.doctor.registry import CheckContext, CheckResult, Status

CERT_DIR_LOCAL = ".dev-certs"
CERT_DIR_HOME = "certs"


def _is_loopback(address: str) -> bool:
    return address.startswith("127.") or address in ("::1", "0:0:0:0:0:0:0:1")


def _has_cert(ctx: CheckContext, dev_host: str) -> bool:
    local = ctx.app_root / CERT_DIR_LOCAL
    home = ctx.home / CERT_DIR_HOME
    for directory in (local, home):
        if directory.is_dir() and any(directory.glob("*.pem")):
            return True
    return False


def dev_server(ctx: CheckContext) -> CheckResult:
    """Loopback resolution of the dev hostname + HTTPS cert presence (WARN)."""
    if ctx.manifest is None:
        return CheckResult(
            Status.WARN,
            "cannot evaluate: manifest is invalid",
            remedy="fix the manifest-schema failures first",
        )
    dev_host = f"{ctx.manifest.app_prefix}.localhost"
    addresses = ctx.resolver(dev_host)
    if not addresses:
        return CheckResult(
            Status.FAIL,
            f"{dev_host} does not resolve",
            remedy=f"add this line to /etc/hosts: 127.0.0.1 {dev_host}",
        )
    off_loopback = [addr for addr in addresses if not _is_loopback(addr)]
    if off_loopback:
        return CheckResult(
            Status.FAIL,
            f"{dev_host} resolves off-loopback ({', '.join(off_loopback)})",
            remedy=f"add this line to /etc/hosts: 127.0.0.1 {dev_host} (check VPN/DNS hijacking)",
        )
    if not _has_cert(ctx, dev_host):
        return CheckResult(
            Status.WARN,
            f"{dev_host} resolves to loopback, but no HTTPS certificate found "
            f"({CERT_DIR_LOCAL}/ or ~/.sane/{CERT_DIR_HOME}/) — HTTP fallback active",
            remedy=f"mkcert -cert-file {CERT_DIR_LOCAL}/{dev_host}.pem "
            f"-key-file {CERT_DIR_LOCAL}/{dev_host}-key.pem {dev_host}",
        )
    return CheckResult(Status.OK, f"{dev_host} resolves to loopback; HTTPS cert present")
