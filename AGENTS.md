# `database.anime.kanso` Project Rules & Architectural Invariants

> **Master Rules:** Follow `development.kanso/AGENTS.md` ([GitHub](https://github.com/Kanso-Project/development.kanso/blob/main/AGENTS.md)). Place optional machine-local notes in gitignored `AGENTS.local.md`.

> **Pointer-Extracted Rule Docs (binding as if inline — read the matching doc before working in that domain):**
> - [docs/AGENTS_CONSUMERS_AND_SCHEMA.md](docs/AGENTS_CONSUMERS_AND_SCHEMA.md) — consumer contracts for `plugin.video.kanso`, `service.kanso`, `context.kanso`, `metadata.anime.kanso` (7 subsystem schema contracts) and the three-tier database/provenance/packfile architecture.
> - [docs/AGENTS_UPSTREAM_SOURCES.md](docs/AGENTS_UPSTREAM_SOURCES.md) — active-only upstream vetting protocol, 15 approved sources, permanently retired sources.

## 0. Verification Commands

```bash
python3 -W default -m unittest discover -s tests -p "test_*.py" -v
python3 scripts/validate_mappings.py \
  --db dist/anime_mappings.db \
  --metadata-db dist/anime_metadata.db \
  --baseline .seed/anime_mappings.db \
  --xz dist/anime_mappings.db.xz \
  --manifest dist/manifest.json \
  --min-rows 30000 \
  --require-canonical-spots
```

## 1. Primary Purpose & Consumer Contracts
Full contracts: [docs/AGENTS_CONSUMERS_AND_SCHEMA.md §1](docs/AGENTS_CONSUMERS_AND_SCHEMA.md). Never-violate invariants:
- `database.anime.kanso` is the offline ID-interconnect, seasonal/episode routing, and metadata correlation engine; `dist/anime_mappings.db.xz` syncs to `control.mappingDB` (daily) and slim `v2.9` `dist/anime_metadata.db.xz` to `control.metadataDB` (weekly / on `content_sha256` change) via `manifest.json` on the `latest` release.
- **Don't** rename, drop, or retype any column/table consumed by `plugin.video.kanso` (`database.py`, `player.py`, `playback.py`, `divide_flavors.py`, `part_filter.py`, `source_utils.py`, `anime_filler.py`) without updating the consumer contract doc and the consumers in lockstep.
- **Do** finalize every published DB with `PRAGMA journal_mode = DELETE`, `ANALYZE`, and `VACUUM` — consumers open them strictly read-only (`file:...db?mode=ro`) and must never need `-wal`/`-shm` sidecars.

## 2. Active-Only Upstream Source Vetting
Full list: [docs/AGENTS_UPSTREAM_SOURCES.md](docs/AGENTS_UPSTREAM_SOURCES.md). Never-violate invariants:
- **Don't** add any source that is archived, stale, or DMCA-dead, and never re-introduce `manami-project/anime-offline-database`, `eliasbenb/PlexAniBridge-Mappings`, or `MALSync/MAL-Sync-Backup`.
- **Do** verify `archived == false` and current commits/releases via the GitHub API or upstream headers before adding a source, and add each new source as its own Tier-1 `data/anime_metadata_<service>_<data>.db` plus an entry in the upstream doc.

## 3. Three-Tier Database Separation & Provenance
Full architecture: [docs/AGENTS_CONSUMERS_AND_SCHEMA.md §2](docs/AGENTS_CONSUMERS_AND_SCHEMA.md). Never-violate invariants:
- Tier 1 harvests 100% of each source into its own `data/*.db` **before** correlation; Tier 2 correlates via `_pick_consensus()` and emits `dist/correlation_report.json`; Tier 3 keeps `anime_mappings.db` (interconnect) separate from slim `anime_metadata.db` (`anime_metadata`, `external_ids`, `build_meta` only).
- **Don't** commit `dist/`, `.cache/`, `.cache-pack/`, `.seed/`, `*.xz`, `*.tmp`, or `*.candidate.db`. **Do** commit Tier-1 `data/*.db` baselines with atomic `.tmp` writes and `content_sha256` gating so unchanged DBs stay byte-identical.

## 4. Full Historical & Current Catalog Completeness
- **No Historical Era Starvation (`mal_id < 55000`)**: Never hard-exclude pre-2023 or finished historical anime (`mal_id < 55000`) from API hydration or correlation. Use tiered priority queues (airing/recent missing IDs first, followed by historical catalog entries missing IDs, dates, or titles) so 100% of past and present anime are populated.
- **Cache Payload Schema Validation**: Always validate that cached `.cache/*.json` payloads contain all current schema fields (`_is_complete_anilist_payload` verifying `genres`, `studios`, and `startDate.month`) before treating them as complete cache hits.
- **Transitive Secondary-ID Bridging**: When an entry on AniList has `idMal: null` or a feed entry lacks a direct `mal_id`, bridge it via unambiguous 1-to-1 `(anilist_id, anidb_id, kitsu_id, simkl_id)` cross-links established by active ID aggregators (`Fribb`, `ARM`, `AniBridge v3`, `Kometa`, `Kitsu mappings`, `Wikidata`).

## 5. Cross-Service Data-Integrity Invariants
- **Zero Seed-Echo Triple-Voting**: When seeding `anime_metadata_trakt_ids.db` or `anime_metadata_simkl_catalog.db` from a baseline DB (`source = 'seed'`), store only `trakt_id`/`trakt_slug` or `simkl_id`. Never echo baseline `thetvdb_id`, `themoviedb_id`, or `imdb_id` into `trakt_mappings` or `simkl_entries`, and only allow `source == 'trakt_api'` / `'simkl_api'` rows to vote on external IDs.
- **Primary `anilist_id` Retention on Shared `mal_id`s**: When multiple AniList entries share the same `idMal` (e.g. split-season AniList entries mapping to a single long-running MAL entry), retain the primary (lowest) `anilist_id` in `anilist_by_mal` and select `al_rec` via the consensus-winning `anilist_id`.
- **1-to-1 Regular-Scope (`:R`) `anidb_id` Guard**: In AniDB, multiple MAL TV Specials are folded into a parent TV series's `anidb_id` under Special scope (`:S`). Only assign `anidb_id` from unclaimed 1-to-1 mappings and Regular (`:R`) scope (`anibridge_v3`), never from multi-MAL lists or `:S` scope.
- **Strict `thetvdb_id` <-> `thetvdb_season` / `ep_off` Coupling**: Filter `thetvdb_season` and `episode_offset` votes strictly to sources whose `thetvdb_id` matches the consensus-winning `anime.thetvdb_id`. Enforce `thetvdb_id = NULL` on `MOVIE` entries so movies never collide with parent TV series Season 0 TVDB IDs.
- **Canonical Bidirectional `tvdb_rules` Coordinates**:
  - Every `tvdb_rules` row across `anibridge_v3` and `anime_lists_xml` must store `ep_start` as the 1-based **local MAL episode start** and `range_start..range_end` as the 1-based **target TVDB season episode range**.
  - Forward mapping (`MAL ep E -> TVDB S, ep T`): when `ep_start <= E <= ep_start + (range_end - range_start)`, `T = range_start + (E - ep_start)`.
  - Reverse mapping (`TVDB S, ep T -> MAL ep E`): when `range_start <= T <= range_end`, `E = ep_start + (T - range_start)`.
- **100% Deterministic `global_media_type` & Typed `franchise_links`**: Every row in `anime` must have a non-null `global_media_type` (`'movie'` or `'show'`). `franchise_links` must contain only typed relation edges (`PREQUEL`, `SEQUEL`, `SIDE_STORY`, `PARENT`, `SPIN_OFF`, `ALTERNATIVE`, `SUMMARY`) with symmetric `PREQUEL <-> SEQUEL` inverses.

## 6. Verification, Testing & Release Invariants
- **Pre-Release Verification Gate**: Always run both hermetic unit tests and the strict SQLite validator before publishing or pushing pipeline changes:
  1. `python3 -W default -m unittest discover -s tests -p "test_*.py" -v`
  2. `python3 scripts/validate_mappings.py --db dist/anime_mappings.db --metadata-db dist/anime_metadata.db --baseline .seed/anime_mappings.db --xz dist/anime_mappings.db.xz --manifest dist/manifest.json --min-rows 30000 --require-canonical-spots`
- **Index & Query-Plan Invariant**: Every hot lookup column (`mal_id`, `anilist_id`, `kitsu_id`, `anidb_id`, `simkl_id`, `thetvdb_id`, `themoviedb_id`, `imdb_id`, `trakt_id`, `mal_dub_id`, `mal_title LIKE 'Prefix%'`, seasonal composite browse, TVDB sibling ordering, `anime_fts`, `anime_aliases`, `franchise_links`, `filler_ranges`) must resolve via an index `SEARCH` with zero full-table `SCAN` or `TEMP B-TREE` sort in `EXPLAIN QUERY PLAN`, followed by `ANALYZE` and `VACUUM` for read-only URI (`file:...db?mode=ro`) consumers.
- **Git Commit Signing**: Use standard signed or unsigned commits per your local Git config; automated agent environments without GPG access should pass `--no-gpg-sign`.
- **No Collected-but-Dropped Columns**: Every Tier-1 column carrying an external ID or user-visible metadata must be consumed into `dist/anime_mappings.db` or `dist/anime_metadata.db`; assert non-zero coverage in `correlation_report.json`.
- **Placeholder-Count Sync**: When altering a Tier-1 `CREATE TABLE`, update the matching `INSERT ... VALUES (?,...)` arity in the same edit and smoke-run the harvester.
- **Read-Before-Rebuild**: Incremental harvesters (`anizip`, `trakt`, `simkl`, `mal_catalog`, `filler`) load prior rows before `_init_service_db()`, which deletes the file.
- **MAL Catalog Endpoint Order**: Tenrai (`https://api.tenrai.org/v1/anime/{id}`) first, Jikan v4 fallback; checkpoint every 100 rows.
- **Test Runner & Workflow**: Run `python3 -W default -m unittest discover -s tests -p "test_*.py" -v`. Publish with `gh workflow run update-mappings.yml -R Kanso-Project/database.anime.kanso --ref main`.
