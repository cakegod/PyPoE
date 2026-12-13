# PoE 2 uniques: launch snapshot review

Captured 13 December 2026 UTC. See [the next-patch workflow](../../CONTRIBUTING.md#refresh-poe-2-uniques)
for refresh, review and offline client checks. These are draftable names, not a
claim that every item drops or that every roll was confirmed in game.

## Reconciliation

- [PoE2DB](https://poe2db.tw/us/Unique_item) showed 506 named cards and 48
  cultivated cards linking back to existing items. Two pairs of duplicate
  spellings leave 504 canonical names. All 60 name/base pairs on the
  [launch list](https://poe2db.tw/us/Conquerors_of_Wraeclast_uniques) are included.
- Ten unlisted drafts bring the total to **514**. From the previous 433,
  215 rows are unchanged, 214 were refreshed and four old titles now resolve
  through aliases. There are 85 new canonical titles, including replacements.
- In the [GGG 1.0 notes and addenda](https://pathofexile2.com/community/post/683),
  50 of the 67 announced additions match exactly and “Blue Tongue” resolves
  to Bluetongue. All 116 distinct labels across the rework and rebalance
  sections resolve. Seven labels had no card-level delta; checking their
  detail pages also caught Twisted Empyrean's changed physical damage.
  Use `--name "Twisted Empyrean"` for this kind of detail-only update.
  Name coverage does **not** verify each patch-note change.
- Client `1.0.0.2.8`: `UniqueStashLayout` has 517 slots with 509 distinct
  display names (`Words.Text2`, falling back to `Text`). 498 match exactly,
  including Guiding Palm of the Eye, Heart and Mind. Three additional slots
  named Guiding Palm reuse their visual IDs; no generic draft was inferred.
  The ten remaining client names are below. The 16
  snapshot-only titles include relics, tablets, Caged Mammoth and The
  Master's Reach. All 514 base/class pairs exist in `BaseItemTypes` and
  `ItemClasses`. That check does not connect an individual unique to its
  base, verify its stats or establish availability.

## Names that need evidence

These **ten client names** appear in the announcement, but their public
details had no reliable complete modifier set. No placeholders were exported:

- Belmund's Bandolier, Cradle of Blood, Echo of Kalandra, Gatecrasher,
  Graveturn Bell, Penance, Requiem, Sable Edge, Silver Wolves Heirloom and Zalatl's Ire.

Six further **announcement labels** could not be tied to a client item
with sufficient confidence. The candidates below are search leads, **not**
aliases. Shared art, a rune name or an internal modifier label is not proof.

| Announcement | Candidate to investigate |
| --- | --- |
| Ancestral Commander | Ancestral Arbalest |
| Conqueror's Demand | Pale Sovereign's Demand |
| Ervig's Ruin | Ervig's Cane |
| Hand of the Lords | Dreamer's Benediction |
| The River | Viper's Pledge |
| Reach of Night | No confirmed match |

## Review decisions

- The snapshot's `aliases` contains the 12 former-to-current names from
  `Words`, plus nine reviewed spellings and prelaunch corrections from GGG.
  `Horns of Bynden` and `Horns of Brynden` share a base and modifiers but
  disagree on required level (1 versus 50); the current display name and its
  matching page take precedence. Both spellings of Vow of Naoma have the
  same card. The former title The Dancing Mirage also resolves there.
- Seven unlisted pages explicitly marked **Drop disabled** set
  `drop_enabled = false`: Blessed Bonds, Forbidden Gaze, Merit of Service,
  The Deepest Tower, The Road Warrior, The Wailing Wall and Wylund's Stake.
  [Reins of the Lord](https://poe2db.tw/us/Reins_of_the_Lord) has a complete
  unlisted popup. [From Nothing](https://poe2db.tw/us/From_Nothing) retains its
  previous row and capture date: the fresh popup omitted its variable line.
- Two rows have `review_note` holds. [Hotfix 5](https://pathofexile2.com/community/post/2941)
  temporarily reverts Igniferis's life recovery to 1 instead of the 4 still
  shown by PoE2DB. Its Warmth grant remains. [Megalomaniac](https://poe2db.tw/us/Megalomaniac)
  has two identical popups that omit the random allocation; the
  [wiki revision](https://www.poe2wiki.net/index.php?title=Megalomaniac&oldid=128840)
  and [Mobalytics](https://mobalytics.gg/poe-2/database/jewels/megalomaniac)
  agree on two to three random notables. No specific roll was chosen.
- One named draft follows the normal index card. It does not merge multiple
  versions: Grand Spectrum uses Ruby (not Emerald or Sapphire), Grip of
  Kulemak uses the base ring (not four additional Desecrated variants), and
  [Byrnabas](https://poe2db.tw/us/Byrnabas) uses the split resistance popup,
  not the cold-only version. Raven-Touched, alternate-base and cultivated
  cards do not produce additional drafts.
