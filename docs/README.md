# `database.anime.kanso` Documentation

Automated multi-source SQLite anime ID mapping & metadata pipeline (`v1.0.0`).

- **Pipeline:** `scripts/harvest_services.py` (14 active sources) -> `scripts/correlate_mappings.py` -> `scripts/validate_mappings.py` -> `dist/{anime_mappings.db,anime_mappings.db.xz,anime_metadata.db.xz,manifest.json,correlation_report.json}`.
- **Consumers:** `service.kanso` (daily sync from GitHub Releases `latest` tag -> read-only `mappings.db` + `anime_metadata.db`), `metadata.anime.kanso`, and `plugin.video.kanso`.
- **Automation:** Daily `06:00 UTC` workflow (`.github/workflows/update-mappings.yml`) + live README metrics renderer (`scripts/render_readme_metrics.py`).
