# wishlist scripts

Run through `npm run …` (see `../package.json` and `../OPERATIONS.md`). CI only
typechecks and tests the package; these run by hand, and the deploy runs `build`.

| Script | What it does | Runs |
|---|---|---|
| `build.ts` | Builds `dist/` for the Worker: the pages and the first list's photos, stopping on a seed the page could not show (`npm run build`) | hand |
| `photo.ts` | Takes a photo into `photos/`: 1280 px JPEG, upright, metadata stripped, because the site is public (`npm run photo -- <image> <gift-id>`) | hand |
| `seed.ts` | Writes the one-time D1 seed migration from `gifts.json` (`npm run seed`) | hand |
| `set-admin.sh` | Sets the `/admin` credentials as Worker secrets | hand |
