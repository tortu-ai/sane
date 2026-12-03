# SPDX-License-Identifier: Apache-2.0
"""Check the backend image: HEIC decodes without an encoder, and no GPL code loads.

Run inside the image (``scripts/image-test.sh`` does, against the running app):

    python -I image_check.py [--pid PID]

1. **HEIC decoder.** pillow-heif must be the source build against
   /opt/heif's libheif (no ``pillow_heif.libs`` from a wheel), with libde265
   as its only decoder and no HEVC/AV1 encoder (x265 is GPL-2.0).
2. **Libraries and licences.** Every shared library that the venv's
   extension modules and the HEIC chain link to (``ldd``), plus every one
   mapped into process ``--pid`` (the running app, after it has decoded a
   HEIC upload), with where it comes from and its licence:

   * a Debian package: ``dpkg -S``, then ``/usr/share/doc/<pkg>/copyright``.
     Debian's copyright files list the licence of every file in the source
     package, build scripts and test suites included, so a package whose file
     names GPL anywhere is accepted only if it is in :data:`REVIEWED_DEBIAN`
     (with the licence of the library itself and why); any other is a failure;
   * a wheel's vendored library (``<dist>.libs/``): :data:`VENDORED`, by name;
     an unknown one is a failure;
   * a Python extension module: its distribution's licence metadata;
   * libheif and libde265 under /opt/heif: their COPYING files;
   * the base image's own Python (/usr/local): PSF-2.0.

Exits 1 when anything is GPL (LGPL, and GPL with a runtime-library exception,
are allowed: Sane's rule is no GPL or AGPL code) or unknown.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
import sysconfig
from importlib import metadata
from pathlib import Path

HEIF_ROOT = Path("/opt/heif")

#: Debian packages whose copyright file names GPL for files that are not in
#: the shared library loaded here. Value: (licence of that library, why).
#: Reviewed against bookworm's copyright files.
REVIEWED_DEBIAN: dict[str, tuple[str, str]] = {
    "libc6": (
        "LGPL-2.1-or-later",
        "glibc's libraries are LGPL; its GPL covers some programs, not libc/libm",
    ),
    "libgcc-s1": (
        "GPL-3.0-or-later WITH GCC-exception-3.1",
        "the GCC runtime library exception allows linking any program",
    ),
    "libstdc++6": (
        "GPL-3.0-or-later WITH GCC-exception-3.1",
        "the GCC runtime library exception allows linking any program",
    ),
    "libcrypt1": ("LGPL-2.1-or-later", "libxcrypt; GPL covers only its autoconf files"),
    "libssl3": ("Apache-2.0", "GPL-1+ covers a vendored Perl build module"),
    "libffi8": ("MIT", "GPL covers build scripts, the test suite and debian/"),
    "libbz2-1.0": ("bzip2-1.0.6", "GPL-2 covers debian/ only"),
    "liblzma5": ("0BSD", "liblzma is public domain/0BSD; GPL covers scripts and debian/"),
    "libsqlite3-0": ("blessing", "SQLite is public domain; GPL-2+ covers debian/ only"),
    "libuuid1": ("BSD-3-Clause", "util-linux's libuuid is BSD-3-Clause; GPL covers its tools"),
    "libblkid1": ("LGPL-2.1-or-later", "util-linux's libblkid is LGPL; GPL covers its tools"),
    "libmount1": ("LGPL-2.1-or-later", "util-linux's libmount is LGPL; GPL covers its tools"),
    "libselinux1": ("public-domain", "GPL covers no file of the library"),
    "libpcre2-8-0": ("BSD-3-Clause", "GPL covers the build scripts only"),
    "libgmp10": ("LGPL-3.0-or-later OR GPL-2.0-or-later", "dual-licensed; LGPL chosen"),
    "libnettle8": ("LGPL-3.0-or-later OR GPL-2.0-or-later", "dual-licensed; LGPL chosen"),
    "libhogweed6": ("LGPL-3.0-or-later OR GPL-2.0-or-later", "dual-licensed; LGPL chosen"),
    "libidn2-0": ("LGPL-3.0-or-later OR GPL-2.0-or-later", "dual-licensed; LGPL chosen"),
    "libunistring2": ("LGPL-3.0-or-later OR GPL-2.0-or-later", "dual-licensed; LGPL chosen"),
    "libtasn1-6": ("LGPL-2.1-or-later", "GPL covers the tools, not the library"),
    "libgnutls30": ("LGPL-2.1-or-later", "GPL covers the tools and extra libs, not libgnutls"),
    "libp11-kit0": ("BSD-3-Clause", "GPL covers build files only"),
    "libkeyutils1": ("LGPL-2.1-or-later", "the library is LGPL; GPL covers the keyctl tool"),
    "libcom-err2": ("MIT", "e2fsprogs' lib/et is MIT; GPL covers the file system tools"),
    "libsasl2-2": ("BSD-Attribution", "Cyrus SASL; GPL covers build files only"),
}

#: Libraries vendored into wheels (auditwheel's ``<dist>.libs/``), by name.
VENDORED: dict[str, str] = {
    # pillow.libs
    "libXau": "MIT",
    "libxcb": "MIT",
    "libavif": "BSD-2-Clause",
    "libbrotlicommon": "MIT",
    "libbrotlidec": "MIT",
    "libfreetype": "FTL OR GPL-2.0-or-later",  # FTL chosen
    "libharfbuzz": "MIT",
    "libjpeg": "IJG AND BSD-3-Clause AND Zlib",  # libjpeg-turbo
    "liblcms2": "MIT",
    "liblzma": "0BSD",
    "libopenjp2": "BSD-2-Clause",
    "libpng16": "libpng-2.0",
    "libsharpyuv": "BSD-3-Clause",
    "libtiff": "libtiff",
    "libwebp": "BSD-3-Clause",
    "libwebpdemux": "BSD-3-Clause",
    "libwebpmux": "BSD-3-Clause",
    "libzstd": "BSD-3-Clause OR GPL-2.0-only",  # BSD chosen
    # psycopg_binary.libs
    "libpq": "PostgreSQL",
    "libssl": "Apache-2.0",
    "libcrypto": "Apache-2.0",
    "libgssapi_krb5": "MIT",
    "libkrb5": "MIT",
    "libk5crypto": "MIT",
    "libkrb5support": "MIT",
    "libcom_err": "MIT",
    "libkeyutils": "LGPL-2.1-or-later",
    "libcrypt": "LGPL-2.1-or-later",
    "liblber": "OLDAP-2.8",
    "libldap": "OLDAP-2.8",
    "libsasl2": "BSD-Attribution",
    # pillow_heif.libs: only in pillow-heif's wheel, never in the image
    "libheif": "LGPL-3.0-or-later",
    "libde265": "LGPL-3.0-or-later",
    "libx265": "GPL-2.0-or-later",
}

_GPL = re.compile(r"(?<![L])\bA?GPL|(?<!Lesser )General Public License", re.IGNORECASE)


def is_gpl(licence: str) -> bool:
    """True if every alternative of ``licence`` is GPL without an exception."""
    alternatives = re.split(r"\s+(?:OR|or)\s+|;", licence)
    return all(
        _GPL.search(alt) and not re.search(r"lesser|lgpl|exception", alt, re.IGNORECASE)
        for alt in alternatives
        if alt.strip()
    )


# ---------------------------------------------------------------------------
# Collect the libraries
# ---------------------------------------------------------------------------


def site_dirs() -> list[Path]:
    paths = sysconfig.get_paths()
    return sorted({Path(paths["purelib"]).resolve(), Path(paths["platlib"]).resolve()})


def is_shared_object(path: Path) -> bool:
    return path.is_file() and (path.suffix == ".so" or ".so." in path.name)


def ldd(path: Path) -> tuple[set[Path], list[str]]:
    """The libraries ``path`` links to, and any ldd can't find."""
    # ldd and dpkg from the image's PATH, on file paths this script found.
    out = subprocess.run(  # noqa: S603
        ["ldd", str(path)],  # noqa: S607
        capture_output=True,
        text=True,
        check=False,
    ).stdout
    found, missing = set(), []
    for line in out.splitlines():
        if "=> not found" in line:
            missing.append(f"{path}: {line.split()[0]} not found")
        elif "=>" in line:
            target = line.split("=>", 1)[1].split("(")[0].strip()
            if target:
                found.add(Path(target))
        elif line.strip().startswith("/"):
            found.add(Path(line.split("(")[0].strip()))
    return found, missing


def mapped(pid: int) -> set[Path]:
    """Shared objects mapped into a running process."""
    libs = set()
    for line in Path(f"/proc/{pid}/maps").read_text().splitlines():
        parts = line.split(maxsplit=5)
        if len(parts) == 6 and parts[5].startswith("/"):
            path = Path(parts[5].replace(" (deleted)", ""))
            if ".so" in path.name:
                libs.add(path)
    return libs


def collect(pid: int | None) -> tuple[set[Path], list[str]]:
    roots: set[Path] = set()
    for site in site_dirs():
        roots |= {p for p in site.rglob("*") if is_shared_object(p)}
    if HEIF_ROOT.is_dir():
        roots |= {p for p in (HEIF_ROOT / "lib").iterdir() if is_shared_object(p)}
    if pid is not None:
        roots |= mapped(pid)
    libs, missing = set(roots), []
    for root in sorted(roots):
        found, gone = ldd(root)
        libs |= found
        missing += gone
    return {lib.resolve() for lib in libs}, missing


# ---------------------------------------------------------------------------
# Name each library's source and licence
# ---------------------------------------------------------------------------


def dist_files() -> dict[Path, metadata.Distribution]:
    owners = {}
    for dist in metadata.distributions():
        for file in dist.files or ():
            owners[Path(dist.locate_file(file)).resolve()] = dist
    return owners


def dist_licence(dist: metadata.Distribution) -> str:
    meta = dist.metadata
    if meta.get("License-Expression"):
        return meta["License-Expression"]
    classifiers = [
        c.split(" :: ")[-1] for c in meta.get_all("Classifier") or () if c.startswith("License ::")
    ]
    if classifiers:
        return " OR ".join(classifiers)
    text = (meta.get("License") or "").strip()
    return text.splitlines()[0][:80] if text else "UNKNOWN"


def dpkg_package(path: Path) -> str | None:
    candidates = {str(path), str(path.resolve())}
    for p in list(candidates):
        if p.startswith("/usr/lib/"):
            candidates.add(p.removeprefix("/usr"))
        elif p.startswith("/lib/"):
            candidates.add("/usr" + p)
    for candidate in sorted(candidates):
        out = subprocess.run(  # noqa: S603
            ["dpkg", "-S", candidate],  # noqa: S607
            capture_output=True,
            text=True,
            check=False,
        )
        if out.returncode == 0:
            return out.stdout.split(":", 1)[0].split(",")[0].strip()
    return None


def copyright_licences(package: str) -> set[str]:
    """The licence names a package's copyright file gives (DEP-5 or prose)."""
    path = Path("/usr/share/doc") / package / "copyright"
    if not path.is_file():
        return {"UNKNOWN (no copyright file)"}
    text = path.read_text(errors="replace")
    names = {
        line.split(":", 1)[1].strip()
        for line in text.splitlines()
        if line.startswith("License:") and line.split(":", 1)[1].strip()
    }
    if not names:  # not machine-readable: say what the prose mentions
        if re.search(r"Lesser General Public License|LGPL", text):
            names.add("LGPL")
        if re.search(r"(?<!Lesser )General Public License|\bGPL", text):
            names.add("GPL")
        names = names or {"see copyright file"}
    return names


def classify(  # noqa: PLR0911 - one return per kind of library
    lib: Path, owners: dict[Path, metadata.Distribution], sites: list[Path]
) -> tuple[str, str, str]:
    """(source, licence, problem or '') for one library."""
    real = lib.resolve()
    if any(real.is_relative_to(site) for site in sites):
        if real.parent.name.endswith(".libs"):
            stem = real.name.split("-")[0].split(".so")[0]
            source = f"wheel {real.parent.name.removesuffix('.libs')} (vendored)"
            licence = VENDORED.get(stem)
            if licence is None:
                return source, "UNKNOWN", "unreviewed vendored library: add it to VENDORED"
            return source, licence, "GPL" if is_gpl(licence) else ""
        dist = owners.get(real)
        if dist is None:
            return "site-packages", "UNKNOWN", "no distribution owns it"
        licence = dist_licence(dist)
        return f"wheel {dist.metadata['Name']}", licence, "GPL" if is_gpl(licence) else ""
    if real.is_relative_to(HEIF_ROOT):
        name = real.name.split(".so")[0]
        doc = HEIF_ROOT / "share" / "doc" / name
        version = (doc / "VERSION").read_text().split()[0] if (doc / "VERSION").is_file() else "?"
        copying = (doc / "COPYING").read_text() if (doc / "COPYING").is_file() else ""
        if "GNU Lesser General Public License" not in copying:
            return f"source build {name} {version}", "UNKNOWN", "COPYING missing or not LGPL"
        return f"source build {name} {version}", "LGPL-3.0-or-later", ""
    if real.is_relative_to(Path("/usr/local/lib")) and (
        "python3" in str(real) or real.name.startswith("libpython")
    ):
        return "base image Python", "PSF-2.0", ""
    package = dpkg_package(lib)
    if package is None:
        return "?", "UNKNOWN", "no Debian package owns it"
    if package in REVIEWED_DEBIAN:
        licence, why = REVIEWED_DEBIAN[package]
        return f"deb {package} (reviewed: {why})", licence, "GPL" if is_gpl(licence) else ""
    names = copyright_licences(package)
    gpl = sorted(n for n in names if is_gpl(n))
    licence = ", ".join(sorted(names))
    if gpl:
        return f"deb {package}", licence, f"copyright names {', '.join(gpl)}: review it"
    return f"deb {package}", licence, ""


# ---------------------------------------------------------------------------
# HEIC
# ---------------------------------------------------------------------------


def check_heic() -> list[str]:
    problems = []
    try:
        import pillow_heif  # noqa: PLC0415 - optional, checked here
    except ImportError:
        return ["pillow-heif is not installed: HEIC is off in this image"]
    module = Path(pillow_heif.__file__).resolve().parent
    if (module.parent / "pillow_heif.libs").exists():
        problems.append("pillow_heif.libs exists: pillow-heif came from its GPL wheel")
    info = pillow_heif.libheif_info()
    encoders = set(info.get("encoders", {})) - {"mask"}  # mask: libheif's own, no codec
    decoders = set(info.get("decoders", {}))
    print(f"pillow-heif {pillow_heif.__version__}, libheif {info['libheif']}")
    print(f"  decoders: {info.get('decoders')}")
    print(f"  encoders: {info.get('encoders')}")
    if encoders:
        problems.append(f"libheif has encoders: {sorted(encoders)}")
    if decoders != {"libde265"}:
        problems.append(f"libheif decoders are {sorted(decoders)}, expected only libde265")
    return problems


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--pid", type=int, help="also list the libraries this process maps")
    args = parser.parse_args()

    problems = check_heic()

    libs, missing = collect(args.pid)
    problems += missing
    owners = dist_files()
    sites = site_dirs()
    rows = []
    for lib in sorted(libs, key=lambda p: p.name):
        source, licence, problem = classify(lib, owners, sites)
        rows.append((lib.name, source, licence, problem))
        if problem:
            problems.append(f"{lib}: {problem} ({licence})")

    print(f"\n{len(rows)} shared libraries:\n")
    print("| Library | Source | Licence |")
    print("|---|---|---|")
    for name, source, licence, problem in rows:
        flag = f" **{problem}**" if problem else ""
        print(f"| {name} | {source} | {licence}{flag} |")

    if problems:
        print("\nFAIL:", *problems, sep="\n  ", file=sys.stderr)
        return 1
    print("\nOK: HEIC decodes with libde265 only, and no GPL library is linked or loaded.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
