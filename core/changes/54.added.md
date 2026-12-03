**HEIC profile pictures in the Docker image**: the backend image decodes HEIC
uploads (iPhone photos) to WebP. pillow-heif is built there from its source
against libheif 1.23.7 and libde265 1.1.3, both built from source with every
encoder off, so the image has no x265 and no GPL code; `scripts/image-test.sh`
checks both in CI and lists every library the app loads with its licence.
Outside the image, `sane-core[heic]` stays opt-in; its floor is now
`pillow-heif>=1.9.0`.
