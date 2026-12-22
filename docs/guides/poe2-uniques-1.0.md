# PoE 2 unique drafts from the bundled snapshot

The bundled file `pypoe/resources/poe2/poe2db_uniques.json` was fetched
2026-12-13T05:35:53+00:00 from the [PoE2DB unique index](https://poe2db.tw/us/Unique_item).
Its schema version is 1. The counts in this guide come only from that file.
They describe draftable names, not proof that every item drops or that every
roll was confirmed in game.

## Verified counts

- `count`: **514** rows in `uniques`.
- `list_cards`: **554** cards in the source index.
- `aliases`: **21** reviewed former-to-current names.
- `unlisted`: **10** names, each with a row in `uniques`.
- `drop_info == "Drop disabled"`: **7** rows.
- Rows with `review_note`: **2**, Igniferis and Megalomaniac.

The file's `coverage_note` says: "Index date and card count include variants.
Each row has its own detail URL and capture date. Unlisted rows do not
establish availability. Reviewed aliases resolve to one draft; check
review_note for held items."

## Unlisted drafts

The ten names in `unlisted`, all present in `uniques`, are Blessed Bonds,
Forbidden Gaze, From Nothing, Megalomaniac, Merit of Service, Reins of the Lord,
The Deepest Tower, The Road Warrior, The Wailing Wall and Wylund's Stake.

## Review notes

- **Igniferis:** the bundled `review_note` says GGG 1.0.0 Hotfix 5 temporarily
  reverted its recovery to 1 Life per 0.2 per second. Review
  [Hotfix 5](https://pathofexile2.com/community/post/2941) before refreshing.
- **Megalomaniac:** the bundled `review_note` says both PoE2DB popups omit the
  variable allocation. It points to the
  [wiki revision](https://www.poe2wiki.net/index.php?title=Megalomaniac&oldid=128840)
  and [Mobalytics](https://mobalytics.gg/poe-2/database/jewels/megalomaniac)
  for the range and assumes no fixed rolls.

## Drop-disabled rows

Seven rows have `drop_info == "Drop disabled"`: Blessed Bonds, Forbidden Gaze,
Merit of Service, The Deepest Tower, The Road Warrior, The Wailing Wall and
Wylund's Stake.

## Provenance

Earlier versions of this guide included counts from external card lists, a
previous catalogue, client `1.0.0.2.8` and base/class checks. Those sources are
not bundled and no game snapshot is present in this checkout, so those numbers
were removed. Only claims backed by `poe2db_uniques.json` remain.
