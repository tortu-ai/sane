# ADR_S0020 — Profile pictures: Pillow, with pillow-heif as an opt-in extra

**Status:** Proposed (2026-12-03; Doug approved Pillow and pillow-heif by name; the opt-in packaging of pillow-heif below waits on his review)
**Date:** 2026-12-03
**Related:**
- `ADR_S0017_HTML_Sanitizer_nh3.md` — the precedent for a new sane-core runtime dependency landing via ADR (Constitution §V)
- `backend/sane_core/users/picture.py` — the code this dependency serves
- `scripts/licenses.py`, `.github/workflows/ci-licenses.yml` — Sane's licence rule: no GPL or AGPL dependency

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

**pillow-heif** (`pillow-heif>=1.0`, resolved to 1.9.0) is the HEIC decoder, but as an **opt-in extra**, `sane-core[heic]`, not a default dependency. Its source is BSD-3-Clause, and its package metadata says so, so the licence gate passes it. Its binary wheels, though, are GPL-2.0 as a whole: they bundle libheif and libde265 (LGPL-3.0) and the x265 encoder (GPL-2.0), as the wheel's own `LICENSES_bundled.txt` says. Sane is Apache-2.0 and its rule is that no dependency is GPL. As an extra:

- sane-core, its Docker image and an app that doesn't ask for it ship no GPL code; a HEIC upload there is refused as unreadable (422 `picture_unreadable`), like any other format Sane can't read;
- an app that wants HEIC depends on `sane-core[heic]` and accepts that licence for its own build;
- the dev environment installs it (dev group), so the tests decode real HEIC files. Dev tools are never shipped.

The Pillow wheels' bundled libraries (libjpeg-turbo, libpng, zlib, libwebp, libavif, libtiff, FreeType, HarfBuzz, lcms2, OpenJPEG, xz, zstd, brotli, libxcb) are all permissively licensed or dual-licensed with a permissive option (FreeType: FTL).

## Consequences

**Positive.** Location and other photo metadata never leave the upload request. Decoding is by a maintained library behind a format allowlist and an explicit pixel cap. Avatars are small and cache well. The default install stays free of GPL code.

**Negative.** Pillow is a native extension with a history of decoder CVEs; `pip-audit` already watches it, and the format allowlist keeps the rarely used decoders out of reach. HEIC needs an app's opt-in, so Sane's own console refuses the HEIC files Safari doesn't convert.

**Neutral.** Pillow's process-wide `Image.MAX_IMAGE_PIXELS` is left at its default, since apps share it; the picture code checks its own, lower cap first.

## Alternatives considered

- **pillow-heif as a default dependency.** Simplest, and what was first asked for, but it puts GPL-2.0 binaries in every Sane install. Rejected unless the licence rule changes; moving it is a one-line change.
- **pi-heif** (same author, decode-only, no x265, so its wheels are LGPL-3.0, which the rule allows). Likely the better default HEIC decoder; not adopted here because only Pillow and pillow-heif were approved. Recorded for a follow-up decision.
- **Browser-side conversion only.** Leaves the server trusting whatever bytes arrive. Rejected.
- **Keep the original, strip on the way out.** Keeps location data at rest and in backups. Rejected.

## References

- [Pillow](https://github.com/python-pillow/Pillow) (MIT-CMU)
- [pillow-heif](https://github.com/bigcat88/pillow_heif) (BSD-3-Clause source; binary wheels GPL-2.0)

---

*ADR_S0020 — Proposed 2026-12-03. Immutable once Accepted; revisions require a superseding ADR.*
