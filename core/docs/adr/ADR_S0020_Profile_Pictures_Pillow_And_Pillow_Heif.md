# ADR_S0020 — Profile pictures: Pillow, with pillow-heif as an opt-in extra (on, decode only, in the Docker image)

**Status:** Proposed (2026-12-03; Doug approved Pillow and pillow-heif by name; the opt-in packaging of pillow-heif below waits on his review. Revised 2026-12-03 before acceptance: HEIC on by default in Sane's Docker image, from a decode-only source build; see "HEIC in the Docker image")
**Date:** 2026-12-03
**Related:**
- `ADR_S0017_HTML_Sanitizer_nh3.md` — the precedent for a new sane-core runtime dependency landing via ADR (Constitution §V)
- `backend/sane_core/users/picture.py` — the code this dependency serves
- `scripts/licenses.py`, `.github/workflows/ci-licenses.yml` — Sane's licence rule: no GPL or AGPL dependency
- `deploy/docker/Dockerfile.backend` — the decode-only HEIC build; `deploy/docker/image_check.py` and `scripts/image-test.sh` — its CI check

> **Registry note.** The canonical S-series registry lives in `sane-dev/adr/`. Filed here so it lands with the code and lockfile it gates, like S0017. S0018 is taken in sane-dev and S0019 by the ZAP baseline scan, so this is S0020; mirror to `sane-dev/adr/` at OPS discretion.

---

## Context

Sane users get an optional profile picture; without one the screens show initials. An uploaded photo can't be stored or served as it arrives:

1. **It carries metadata.** A phone photo's EXIF holds the GPS position where it was taken, the device, and times; XMP and ICC profiles ride along too. Serving the file as is would publish the user's home location to everyone who sees their avatar.
2. **It is untrusted input to a decoder.** The bytes, not the file name or content type, decide what it is. Sane must decode it with a maintained library, refuse what it can't read, and guard against decompression bombs (a small file that decodes to gigabytes of pixels).
3. **It is the wrong size.** A 12–48 MP photo for a 32 px circle.
4. **iPhones shoot HEIC.** Safari usually converts to JPEG when a page asks for a file, but not always (a file shared from Files, a desktop upload of an AirDropped photo), so a HEIC decoder is worth having.

Constitution §V requires an ADR for a new runtime dependency.

## Decision

**Pillow** (`pillow>=12.0`, resolved to 13.0.0) is a sane-core runtime dependency. Every upload is decoded with it, from an allowlist of formats (JPEG, PNG, WebP, GIF, AVIF, and HEIC when available); no other Pillow plugin, including EPS (which runs Ghostscript), ever sees the bytes. The size is checked from the header before any pixel is decoded (10 MB, 50 megapixels). The first frame is kept, the EXIF orientation applied, colours converted to sRGB from an embedded ICC profile, and the picture cropped to a centred square. Two WebP files, 512 and 128 px, are encoded from fresh pixel buffers, so no metadata of any kind can carry over. The original bytes are never stored.

**WebP** is the one output format: about a third smaller than JPEG at the same quality, it keeps transparency (a PNG logo stays round-cornered), every browser Sane supports shows it, and Pillow's wheels carry the encoder.

**pillow-heif** (`pillow-heif>=1.9.0`, resolved to 1.9.0) is the HEIC decoder, as an **opt-in extra**, `sane-core[heic]`, not a default dependency. Its source is BSD-3-Clause, and its package metadata says so, so the licence gate passes it. Its binary wheels, though, are GPL-2.0 as a whole: they bundle libheif and libde265 (LGPL-3.0) and the x265 encoder (GPL-2.0), as the wheel's own `LICENSES_bundled.txt` says. Sane is Apache-2.0 and its rule is that no dependency is GPL. So:

- **outside the Docker image the extra stays opt-in.** sane-core installed from PyPI, and an app that doesn't ask for it, ship no GPL code; a HEIC upload there is refused as unreadable (422 `picture_unreadable`), like any other format Sane can't read. An app that wants HEIC depends on `sane-core[heic]` and either accepts the wheel's licence for its own build or builds pillow-heif from source, decode only, as the image does;
- **in Sane's Docker image HEIC is on**, from a decode-only source build with no GPL code in it (next section);
- the dev environment installs the wheel (dev group), so the tests decode real HEIC files. Dev tools are never shipped.

The floor is 1.9.0 because it is the first release that requires libheif 1.23.7, which has no open decode advisory (see below).

The Pillow wheels' bundled libraries (libjpeg-turbo, libpng, zlib, libwebp, libavif, libtiff, FreeType, HarfBuzz, lcms2, OpenJPEG, xz, zstd, brotli, libxcb) are all permissively licensed or dual-licensed with a permissive option (FreeType: FTL).

## HEIC in the Docker image

HEIC is on by default in `deploy/docker/Dockerfile.backend`, decode only. pillow-heif's wheel can't go in the image (x265 makes it GPL-2.0), so the image builds the chain from source:

1. **Stage `heif`**: libde265 **1.1.3** and libheif **1.23.7** from their upstream git tags, each checked against its pinned commit (`ba62bf4c…` and `12a259a5…`). libde265 is built as the library alone (no `dec265`, no SDL). libheif is built with libde265 compiled in as its only codec and everything else off: no x265, x264, kvazaar, uvg266, vvenc, AOM, SVT-AV1, rav1e or OpenJPEG/OpenJPH encoder; no dav1d, AOM, OpenH264, FFmpeg, vvdec or JPEG decoder; no uncompressed (`unci`) codec, no libsharpyuv, no header compression, no tools, tests or gdk-pixbuf loader. **Plugin loading is off** (`ENABLE_PLUGIN_LOADING=OFF`), so there is no plugin directory and libheif can never pick up a GPL plugin that shows up on the system. Only the two `.so` files, their `COPYING` (LGPL-3.0 with the GPL-3.0 text it builds on) and a `VERSION` file naming the tag, commit and source URL reach the runtime image, under `/opt/heif`.
2. **Stage `builder`**: `uv sync --extra heic --no-binary-package pillow-heif` compiles pillow-heif 1.9.0 from its sdist (hash-pinned in `uv.lock`) against that libheif (`LIBHEIF_ROOT=/opt/heif`). gcc and the headers stay in the builder stages.
3. **Runtime**: `/opt/heif/lib` goes on the loader path (`ldconfig`); nothing is added from apt. `sane_core.users.picture` registers the opener when pillow-heif imports, as before, so the image needs no flag.

**Why not Debian's packages.** bookworm (the base image) ships libheif 1.15.1, and pillow-heif 1.9.0 refuses anything older than 1.23.7 at compile time. Debian's split (`libheif1` plus `libheif-plugin-libde265`, with `--no-install-recommends` so `libheif-plugin-x265` stays out) would give decode-only without GPL, but not a new enough libheif on bookworm; trixie's is 1.23.6, also too old, and trixie's libde265 1.0.15 has open advisories with no DSA (below).

**Why not the other wheels.** pi-heif (decode-only, LGPL) is discontinued: 1.4.0 is its last release, and its wheels bundle libheif 1.23.0, which has CVE-2026-84383 (pillow-heif's README warns about it). pylibheif's wheels bundle x265 too.

### Security check of the versions (2026-12-03)

- **CVE-2026-84383 is real.** GHSA-g89c-p67h-r497, published 2026-08-25, critical (CVSS 9.8): heap buffer overflow in `scale_nearest_neighbor()` through duplicate alpha planes from nested `iden`/`auxl` items, reachable by decoding a crafted file. Affected `>= 1.22.0, <= 1.23.1`, patched in **1.23.2**. So "libheif 1.23.0" is affected, as claimed. Sources: https://github.com/strukturag/libheif/security/advisories/GHSA-g89c-p67h-r497 and https://security-tracker.debian.org/tracker/CVE-2026-84383.
- **libheif 1.23.7** (latest tag): the newest advisories, a batch published 2026-10-05 (for example GHSA-h4h8-qgvc-m7r2 and GHSA-6fqc-p7r8-2g36, both High, and GHSA-vv35-6hxg-95x8 / CVE-2026-142504), are all `<= 1.23.5`, patched in 1.23.6. No advisory on the repository's advisory page or in Debian's tracker for the libheif source package lists 1.23.6 or 1.23.7 as affected. Sources: https://github.com/strukturag/libheif/security/advisories and https://security-tracker.debian.org/tracker/source-package/libheif.
- **libde265 1.1.3** (latest tag): the newest advisories are GHSA-vm5w-mrw5-q329 (2026-09-14, `>= 1.0.16, <= 1.1.2`, patched in 1.1.3), GHSA-mm7m-v26f-wf8x and GHSA-xp3h-6f5r-8cxp (2026-09-02, `<= 1.1.1`, patched in 1.1.2). None is open against 1.1.3. Debian's tracker shows those two and CVE-2026-88373 still open in trixie's 1.0.15 (no DSA), fixed in forky/sid 1.1.3. Sources: https://github.com/strukturag/libde265/security/advisories and https://security-tracker.debian.org/tracker/source-package/libde265.
- Turning the `unci` codec, plugin loading and every codec but libde265 off also keeps several recent libheif advisories (unci CPU amplification and heap overflows, OpenJPEG and FFmpeg plugin bugs) out of reach entirely.

Trivy's OS scan of the image only sees Debian packages, and pip-audit only sees pillow-heif, so **nothing automatic watches libheif and libde265 in the image**: check both advisory pages before bumping the pinned tags, and when bumping pillow-heif (its minimum libheif moves).

### No GPL in the image: the check and its listing

`scripts/image-test.sh` runs in CI's "Docker builds" job on the image it just built. It starts the image against Postgres, uploads `tests/users/fixtures/phone.heic` (a real 792-byte HEIC with EXIF orientation and GPS) to `/api/v1/auth/me/picture`, and checks both sizes come back as WebP without the EXIF. Then `deploy/docker/image_check.py` runs inside the running app: it checks that pillow-heif is the source build (no `pillow_heif.libs`), libheif's only decoder is libde265 and it has no encoder; it `ldd`s every extension module in the venv and every library under `/opt/heif`, adds every library mapped into the app's process after the HEIC upload, and lists each one with its source and licence (Debian package from `dpkg -S` and `/usr/share/doc/<pkg>/copyright`, vendored wheel library, Python distribution metadata, or the source build's `COPYING`). It fails on any GPL licence (LGPL and the GCC runtime library exception are allowed), on any library it can't attribute, and on any Debian package whose copyright file names GPL and isn't in its reviewed list (Debian's copyright files name the licence of every file in the source package, build scripts and test suites included; the reviewed list records the library's own licence and why). The backend CI job sets `SANE_REQUIRE_HEIC=1`, so its HEIC tests fail rather than skip if the decoder goes missing.

The listing from CI's run on this change (PR #54, commit `7388536`, job "Docker builds"): 133 shared libraries linked or loaded by the running app after a HEIC upload, none GPL. Grouped here by source; the job log has one row per library.

| Source | Licence | Libraries |
|---|---|---|
| **libheif 1.23.7, source build** (`/opt/heif`) | LGPL-3.0-or-later | libheif.so.1.23.7 |
| **libde265 1.1.3, source build** (`/opt/heif`) | LGPL-3.0-or-later | libde265.so.0.2.3 |
| **pillow-heif 1.9.0, built from its sdist in the image** | BSD-3-Clause | _pillow_heif |
| Debian `libc6` (reviewed) | LGPL-2.1-or-later | ld-linux-x86-64, libc, libdl, libm, libpthread, libresolv, librt |
| Debian `libgcc-s1`, `libstdc++6` (reviewed) | GPL-3.0-or-later WITH GCC-exception-3.1 | libgcc_s, libstdc++ (pulled in by libheif and libde265, which are C++) |
| Debian `libssl3` (reviewed) | Apache-2.0 | libssl, libcrypto (Python's `_ssl`, `_hashlib`) |
| Debian `libffi8` (reviewed) | MIT | libffi |
| Debian `libbz2-1.0` (reviewed) | bzip2-1.0.6 | libbz2 |
| Debian `liblzma5` (reviewed) | 0BSD | liblzma |
| Debian `libuuid1` (reviewed) | BSD-3-Clause | libuuid |
| Debian `zlib1g` | Zlib | libz |
| Base image Python 3.11 | PSF-2.0 | libpython3.11 and 37 `lib-dynload` modules |
| Pillow 13.0.0 wheel, and its vendored libraries | MIT-CMU; MIT (libXau, libxcb, brotli, HarfBuzz, lcms2); BSD-2-Clause (libavif, OpenJPEG); BSD-3-Clause (libwebp, libsharpyuv); IJG AND BSD-3-Clause AND Zlib (libjpeg-turbo); libpng-2.0; libtiff; 0BSD (liblzma); FTL OR GPL-2.0-or-later (FreeType, FTL taken); BSD-3-Clause OR GPL-2.0-only (zstd, BSD taken) | 8 extension modules, 18 vendored libraries |
| psycopg-binary 3.3.9 wheel, and its vendored libraries | LGPL-3.0-only; PostgreSQL (libpq); Apache-2.0 (OpenSSL); MIT (krb5, com_err); OLDAP-2.8 (OpenLDAP); BSD-Attribution (Cyrus SASL); LGPL-2.1-or-later (libxcrypt, keyutils) | 2 extension modules, 14 vendored libraries |
| Other wheels' extension modules | asyncpg Apache-2.0; bcrypt Apache-2.0; cffi MIT-0; argon2-cffi-bindings MIT; charset-normalizer MIT; cryptography Apache-2.0 OR BSD-3-Clause; greenlet MIT AND PSF-2.0; httptools MIT; jiter MIT; MarkupSafe BSD-3-Clause; nh3 MIT; pydantic-core MIT; PyYAML MIT; regex Apache-2.0 AND CNRI-Python; SQLAlchemy MIT; tiktoken MIT; uvloop Apache-2.0 OR MIT; watchfiles MIT; websockets BSD-3-Clause; wrapt BSD-2-Clause | 33 modules |

"Reviewed" means the package's Debian copyright file names GPL for some file of its source package (build scripts, test suites, `debian/`, other programs), not for the library loaded here; `image_check.py` keeps the reviewed list with the reason for each. The checker also showed that pillow-heif's wheel fails it, as it should: `pillow_heif.libs/libx265` is GPL-2.0-or-later and libheif lists an x265 encoder.

### Cost

Measured on CI's Docker job (GitHub-hosted runner, no layer cache for the new stages):

- **Build time.** The `heif` stage adds about 4 minutes cold: apt (cmake, g++, git) 21–24 s, clone 1–3 s, libde265 26–34 s, libheif 163–199 s. The builder's gcc install (17–19 s) runs alongside it, and compiling pillow-heif adds a few seconds to the `uv sync` step. The whole "Build backend image" step took 5 min 22 s and 5 min 44 s on the two runs of this change, against 1 min 27 s for #51's image. The `heif` stage depends only on its pinned versions, so the GHA layer cache serves it on later builds until a pin changes, and a warm build should cost close to #51's (the pull request records the first warm run).
- **Image size.** The runtime gains `/opt/heif` (3.21 MB: the two stripped libraries and their licence texts), the loader cache layer (45 kB) and pillow-heif in the venv (about 0.3 MB), so about 3.5 MB uncompressed, under 1% of the image (the venv layer alone is 339 MB). Nothing is added from apt; gcc, cmake and the headers stay in the build stages. CI reports the image at 134.6 MB as stored (`docker image inspect`).

## Consequences

**Positive.** Location and other photo metadata never leave the upload request. Decoding is by a maintained library behind a format allowlist and an explicit pixel cap. Avatars are small and cache well. The default install and the Docker image stay free of GPL code, and the image reads HEIC photos (Safari doesn't always convert them).

**Negative.** Pillow is a native extension with a history of decoder CVEs; `pip-audit` already watches it, and the format allowlist keeps the rarely used decoders out of reach. A pip-installed sane-core still needs an app's opt-in for HEIC. The image now carries two C libraries built from source that no automatic scanner watches (see above), plus a longer, slower build.

**Neutral.** Pillow's process-wide `Image.MAX_IMAGE_PIXELS` is left at its default, since apps share it; the picture code checks its own, lower cap first.

## Alternatives considered

- **pillow-heif as a default dependency.** Simplest, and what was first asked for, but it puts GPL-2.0 binaries in every Sane install. Rejected unless the licence rule changes; moving it is a one-line change.
- **pillow-heif's wheel in the Docker image.** GPL-2.0 (x265). Rejected; the image builds it from source instead.
- **pi-heif** (same author, decode-only, no x265, so its wheels are LGPL-3.0). Discontinued at 1.4.0, and its wheels bundle libheif 1.23.0, affected by CVE-2026-84383. Rejected.
- **pylibheif.** Its wheels bundle x265 too. Rejected.
- **Debian's libheif with only the libde265 plugin.** Decode-only and GPL-free, but bookworm's libheif is 1.15.1 and pillow-heif 1.9.0 needs 1.23.7. Worth revisiting once the base image moves to a Debian with libheif 1.23.7 or newer and a patched libde265; it would also put the libraries under Trivy's scan.
- **Browser-side conversion only.** Leaves the server trusting whatever bytes arrive. Rejected.
- **Keep the original, strip on the way out.** Keeps location data at rest and in backups. Rejected.

## References

- [Pillow](https://github.com/python-pillow/Pillow) (MIT-CMU)
- [pillow-heif](https://github.com/bigcat88/pillow_heif) (BSD-3-Clause source; binary wheels GPL-2.0)
- [libheif](https://github.com/strukturag/libheif) and [libde265](https://github.com/strukturag/libde265) (LGPL-3.0); their [libheif](https://github.com/strukturag/libheif/security/advisories) and [libde265](https://github.com/strukturag/libde265/security/advisories) advisories

---

*ADR_S0020 — Proposed 2026-12-03. Immutable once Accepted; revisions require a superseding ADR.*
