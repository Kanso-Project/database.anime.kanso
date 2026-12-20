# `database.anime.kanso` Upstream Source Vetting & Approved Sources (`docs/AGENTS_UPSTREAM_SOURCES.md`)

Supporting domain rules referenced from [AGENTS.md](../AGENTS.md) (pointer-extracted to keep the always-on rules file lean). These rules are binding exactly as if they were inline in `AGENTS.md`.

---

## 1. Active-Only Upstream Source Vetting Protocol
- **Mandatory Upstream Liveness Audit**: Only integrate or query upstream data sources that are actively maintained and updated. Before adding any aggregator or dataset, verify via the GitHub API or upstream headers that `archived == false` and commits/releases are current.
- **Permanently Retired Sources (Never Re-Introduce)**:
  - `manami-project/anime-offline-database` — Archived on `2026-07-04` (read-only at release `2026-27`). Never use as a primary source for catalog discovery or volatile metadata.
  - `eliasbenb/PlexAniBridge-Mappings` — Archived on `2026-04-05`. Replaced by its active official v3 successor **`anibridge/anibridge-mappings`** (`https://github.com/anibridge/anibridge-mappings/releases/tag/v3`).
  - `MALSync/MAL-Sync-Backup` (GitHub raw) — Dead (`HTTP 451` DMCA takedown). Use `anibridge/anibridge-mappings` v3, `Anime-Lists/anime-lists` XML, and live `api.ani.zip` / `api.malsync.moe`.
- **Approved Active Sources (15 Per-Service Databases)**:
  1. **AniList GraphQL API** (`https://graphql.anilist.co` — 50/page x 5-alias batching via `id_in` and `idMal_in`) -> `data/anime_metadata_anilist_catalog.db`
  2. **Kitsu Edge API** (`https://kitsu.app/api/edge/anime?page[limit]=20&include=mappings`) -> `data/anime_metadata_kitsu_catalog.db`
  3. **AniBridge Mappings v3** (`https://github.com/anibridge/anibridge-mappings/releases/download/v3/mappings.min.json`) -> `data/anime_metadata_anibridge_mappings.db`
  4. **AniDB Official Daily Titles** (`https://anidb.net/api/anime-titles.xml.gz`) -> `data/anime_metadata_anidb_titles.db`
  5. **Fribb Anime-Lists** (`https://raw.githubusercontent.com/Fribb/anime-lists/master/anime-list-full.json`) -> `data/anime_metadata_fribb_ids.db`
  6. **ARM (`kawaiioverflow/arm`)** (`https://raw.githubusercontent.com/kawaiioverflow/arm/master/arm.json`) -> `data/anime_metadata_arm_ids.db`
  7. **Kometa Anime-IDs** (`https://raw.githubusercontent.com/Kometa-Team/Anime-IDs/master/anime_ids.json`) -> `data/anime_metadata_kometa_ids.db`
  8. **ScudLee Anime-Lists XML** (`https://raw.githubusercontent.com/Anime-Lists/anime-lists/master/anime-list-full.xml`) -> `data/anime_metadata_animelists_xml.db`
  9. **Wikidata Live SPARQL** (`https://query.wikidata.org/sparql`) -> `data/anime_metadata_wikidata_ids.db`
  10. **MAL-Dubs** (`https://raw.githubusercontent.com/MAL-Dubs/MAL-Dubs/main/data/dubInfo.json`) -> `data/anime_metadata_mal_dubs.db`
  11. **Simkl API** (`https://api.simkl.com`) -> `data/anime_metadata_simkl_catalog.db`
  12. **Trakt API** (`https://api.trakt.tv`) -> `data/anime_metadata_trakt_ids.db`
  13. **AnimeFillerList** (`https://www.animefillerlist.com/shows`) -> `data/anime_metadata_filler_ranges.db`
  14. **AniZip API** (`https://api.ani.zip/mappings`) -> `data/anime_metadata_anizip_mappings.db`
  15. **MyAnimeList / Tenrai / Jikan v4** (`https://api.tenrai.org/v1/anime`) -> `data/anime_metadata_mal_catalog.db`
