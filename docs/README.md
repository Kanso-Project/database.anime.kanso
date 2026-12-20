# `database.anime.kanso` Documentation

Automated multi-source SQLite anime ID mapping & slim `v2.9` metadata pipeline.

- **Pipeline:** `scripts/harvest_services.py` (15 active sources -> committed `data/*.db` baselines with `content_sha256` gating) -> `scripts/correlate_mappings.py` -> `scripts/validate_mappings.py` -> `dist/{anime_mappings.db,anime_mappings.db.xz,anime_metadata.db.xz,manifest.json,correlation_report.json}`.
- **Slim `v2.9` Metadata Companion:** `anime_metadata.db` stores `anime_metadata`, `external_ids`, and `build_meta` (`content_sha256`) without duplicating tables already in `anime_mappings.db`.
- **Consumers:** `service.kanso` (`kanso_service.sync` daily/weekly sync from GitHub Releases `latest` tag), `plugin.video.kanso` (`routes/tools_db.py`), `context.kanso`, and `metadata.anime.kanso`.
- **Automation:** Daily `06:00 UTC` workflow (`.github/workflows/update-mappings.yml`), `cache-snapshot` prerelease (`api_cache.db.zst`), and live README metrics renderer (`scripts/render_readme_metrics.py`).

## Rule Documents

| Document | Purpose |
| :--- | :--- |
| [../AGENTS.md](../AGENTS.md) | Lean always-on repo rules, verification commands, data-integrity and release invariants. |
| [AGENTS_CONSUMERS_AND_SCHEMA.md](AGENTS_CONSUMERS_AND_SCHEMA.md) | Binding consumer contracts (7 `plugin.video.kanso` subsystems, read-only SQLite URI contract) and the three-tier database/provenance/packfile architecture. |
| [AGENTS_UPSTREAM_SOURCES.md](AGENTS_UPSTREAM_SOURCES.md) | Binding active-only upstream vetting protocol, 15 approved sources, and permanently retired sources. |

- **Master Standards:** `development.kanso/AGENTS.md` ([`Kanso-Project/development.kanso`](https://github.com/Kanso-Project/development.kanso/blob/main/AGENTS.md)).
