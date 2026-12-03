**Optional profile pictures**: `POST`, `GET` and `DELETE /api/v1/auth/me/picture`,
and `picture_url` / `picture_small_url` on `/me`. Uploads are decoded with Pillow,
cropped square and stored as clean 512 and 128 px WebP files in the media store,
with all photo metadata (EXIF and GPS, XMP, ICC) removed and the original never
kept. Included in the data export, removed by "delete my data", and removable by a
Sane admin. HEIC needs the new `heic` extra (`sane-core[heic]`, pillow-heif). The
console shows the picture, or the user's initials, through the new `Avatar`
component in `@tortu-ai/sane-ui`, and no longer asks Gravatar for one. Migration
`25d76222d6fc` adds two nullable columns to `sane.users`.
