#!/usr/bin/env python3
"""Hermetic offline unit tests for database.anime.kanso builder and validator."""

import gzip
import json
import os
import sqlite3
import sys
import tempfile
import unittest

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_SCRIPTS_DIR = os.path.join(_REPO_ROOT, "scripts")
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

import build_mappings  # noqa: E402
import correlate_mappings  # noqa: E402
import harvest_services  # noqa: E402
import validate_mappings  # noqa: E402


class TestMappingsPipeline(unittest.TestCase):
    def _write_seed(self, path):
        conn = sqlite3.connect(path)
        conn.execute(
            "CREATE TABLE anime (mal_id INTEGER PRIMARY KEY, mal_dub_id INTEGER, anilist_id INTEGER, "
            "kitsu_id INTEGER, anidb_id INTEGER, simkl_id INTEGER, thetvdb_id INTEGER, "
            "themoviedb_id INTEGER, imdb_id INTEGER, trakt_id INTEGER, mal_title TEXT, "
            "mal_picture TEXT, thetvdb_season INTEGER, thetvdb_part INTEGER, "
            "duration INTEGER, score REAL, status TEXT, anime_media_type TEXT, "
            "global_media_type TEXT, anime_media_episodes TEXT, global_media_episodes TEXT, UNIQUE(mal_id))"
        )
        conn.execute("CREATE TABLE activities (sync_id INTEGER PRIMARY KEY, last_updated TEXT NOT NULL)")
        conn.execute("INSERT INTO activities VALUES (1, '1700000000')")
        # Seed legacy show with trakt_id + dirty '' imdb_id that must be cleaned to NULL
        conn.execute(
            "INSERT INTO anime (mal_id, anilist_id, thetvdb_id, themoviedb_id, imdb_id, trakt_id, mal_title, "
            "thetvdb_season, anime_media_type, global_media_type, anime_media_episodes, global_media_episodes) "
            "VALUES (21, 21, 81797, 37854, '', 37696, 'One Piece', 'a', 'TV', 'show', '1 - 1100', '1 - 1100')"
        )
        # Seed synthetic orphan shell whose duplicate anilist_id (101) gets claimed by real mal_id=100 and must be pruned
        conn.execute(
            "INSERT INTO anime (mal_id, anilist_id, anime_media_type) "
            "VALUES (66863, 101, 'TV')"
        )
        conn.commit()
        conn.close()

    def _write_fixtures(self, fdir):
        manami = {
            "data": [
                {
                    "sources": [
                        "https://myanimelist.net/anime/100",
                        "https://anilist.co/anime/101",
                        "https://anidb.net/anime/102",
                        "https://kitsu.app/anime/103",
                        "https://simkl.com/anime/104",
                    ],
                    "title": "Test Saga Season 1",
                    "type": "TV",
                    "episodes": 12,
                    "status": "FINISHED",
                    "animeSeason": {"year": 2023, "season": "FALL"},
                    "picture": "https://cdn.myanimelist.net/images/anime/12/34567.jpg",
                    "duration": {"value": 1440, "unit": "SECONDS"},
                    "score": {"median": 8.456},
                    "tags": ["action", "fantasy", "mostly teen cast"],
                    "studios": ["wit studio"],
                },
                {
                    "sources": [
                        "https://myanimelist.net/anime/200",
                        "https://anilist.co/anime/201",
                    ],
                    "title": "Test Saga Season 2",
                    "type": "TV",
                    "episodes": 12,
                    "status": "UPCOMING",
                    "picture": "https://cdn.myanimelist.net/images/anime/99/88888.jpg",
                    "duration": {"value": 24, "unit": "MINUTES"},
                    "relatedAnime": ["https://myanimelist.net/anime/100"],
                },
                {
                    "sources": [
                        "https://myanimelist.net/anime/300",
                        "https://anilist.co/anime/201",  # intentional UNIQUE collision test with mal_id=200
                        "https://anidb.net/anime/302",
                    ],
                    "title": "Split Cour Show",
                    "type": "TV",
                    "episodes": 13,
                    "status": "ONGOING",
                },
                {
                    "sources": [
                        "https://myanimelist.net/anime/500",
                    ],
                    "title": "Simkl Hydrated Show",
                    "type": "TV",
                    "episodes": 12,
                    "status": "FINISHED",
                },
                {
                    "sources": ["https://myanimelist.net/anime/309", "https://anilist.co/anime/491"],
                    "title": "Overwrite Guard Show",
                    "type": "TV",
                    "episodes": 13,
                    "status": "FINISHED",
                },
                {
                    "sources": ["https://myanimelist.net/anime/600"],
                    "title": "PlexAniBridge TV Fill",
                    "type": "TV",
                    "episodes": 12,
                    "status": "FINISHED",
                },
                {
                    "sources": ["https://myanimelist.net/anime/601"],
                    "title": "PlexAniBridge Movie Guard",
                    "type": "MOVIE",
                    "episodes": 1,
                    "status": "FINISHED",
                },
                {
                    "sources": ["https://myanimelist.net/anime/700"],
                    "title": "Legacy Saga (Kyuu Saga)",
                    "type": "TV",
                    "episodes": 12,
                    "status": "FINISHED",
                    "synonyms": ["000", "LS", "Legacy Saga Full English Title &amp; Extra"],
                },
                {
                    "sources": ["https://myanimelist.net/anime/701"],
                    "title": "Legacy Saga 2nd Season",
                    "type": "TV",
                    "episodes": 12,
                    "status": "FINISHED",
                },
            ]
        }
        with open(os.path.join(fdir, "manami.json"), "w", encoding="utf-8") as f:
            json.dump(manami, f)

        fribb = [
            {
                "type": "TV",
                "mal_id": 100,
                "anilist_id": 101,
                "anidb_id": 102,
                "tvdb_id": 777001,
                "themoviedb_id": {"tv": 888001},
                "imdb_id": ["tt1234567"],
                "season": {"tvdb": 1},
            },
            {
                "type": "TV",
                "mal_id": 300,
                "anidb_id": 302,
                "tvdb_id": 999001,
                "episode_offset": 12,
                "season": {"tvdb": 1},
            },
            {
                "type": "TV",
                "mal_id": 400,
                "anidb_id": 402,
            },
            {
                "type": "TV",
                "mal_id": 309,
                "tvdb_id": 189011,
                "themoviedb_id": {"tv": 35767},
                "imdb_id": ["tt14642362"],
                "season": {"tvdb": 1},
            },
            {
                "type": "TV",
                "anilist_id": 491,
                "anidb_id": 2841,
                "tvdb_id": 167921,
                "themoviedb_id": {"tv": 56389},
                "imdb_id": ["tt0367414"],
                "season": {"tvdb": 0},
            },
            {
                "type": "TV",
                "mal_id": 700,
                "tvdb_id": 700700,
                "season": {"tvdb": 1},
            },
            {
                "type": "TV",
                "mal_id": 701,
                "tvdb_id": 700700,
                "season": {"tvdb": 2},
            },
        ]
        with open(os.path.join(fdir, "fribb.json"), "w", encoding="utf-8") as f:
            json.dump(fribb, f)

        pab = [
            {
                "mal_id": [600],
                "tvdb_id": 600001,
                "tmdb_show_id": 600002,
                "imdb_id": ["tt6000001"],
                "tvdb_mappings": {"s2": "e1-e12"},
            },
            {
                "mal_id": [601],
                "tvdb_id": 777001,
                "tmdb_show_id": 888001,
                "imdb_id": ["tt1234567"],
                "tvdb_mappings": {"s0": "e1"},
            },
        ]
        with open(os.path.join(fdir, "plexanibridge.json"), "w", encoding="utf-8") as f:
            json.dump(pab, f)

        with open(os.path.join(fdir, "arm.json"), "w", encoding="utf-8") as f:
            json.dump([{"mal_id": 400, "anilist_id": 401, "annict_id": 1, "syobocal_tid": 2}], f)

        wikidata = {
            "results": {
                "bindings": [
                    {
                        "mal": {"type": "literal", "value": "400"},
                        "imdb": {"type": "literal", "value": "tt9998887"},
                        "tvdb": {"type": "literal", "value": "444001"},
                        "tmdbTv": {"type": "literal", "value": "555001"},
                    }
                ]
            }
        }
        with open(os.path.join(fdir, "wikidata.json"), "w", encoding="utf-8") as f:
            json.dump(wikidata, f)

        anidb_xml = """<?xml version="1.0" encoding="utf-8"?>
<animetitles>
  <anime aid="402">
    <title xml:lang="en" type="official">AniDB Restored Official EN</title>
    <title xml:lang="x-jat" type="main">AniDB Restored Main</title>
  </anime>
</animetitles>""".encode("utf-8")
        with open(os.path.join(fdir, "anidb_titles.xml.gz"), "wb") as f:
            f.write(gzip.compress(anidb_xml))

        xml_str = """<?xml version="1.0" encoding="utf-8"?>
<anime-list>
  <anime anidbid="102" tvdbid="777001" defaulttvdbseason="1" tmdbtv="888001" imdbid="tt1234567">
    <name>Test Saga Season 1</name>
    <mapping-list>
      <mapping anidbseason="1" tvdbseason="0">;13-1;14-0;</mapping>
    </mapping-list>
  </anime>
  <anime anidbid="99999" tvdbid="movie" defaulttvdbseason="0">
    <name>Non-integer sentinel skip check</name>
  </anime>
</anime-list>"""
        with open(os.path.join(fdir, "anime_lists.xml"), "w", encoding="utf-8") as f:
            f.write(xml_str)

        with open(os.path.join(fdir, "kometa.json"), "w", encoding="utf-8") as f:
            json.dump({"102": {"mal_id": 100, "tvdb_id": 777001, "tvdb_season": 1}}, f)

        with open(os.path.join(fdir, "mal_dubs.json"), "w", encoding="utf-8") as f:
            json.dump({"dubbed": [100, 200]}, f)

        anilist_batch = [
            {
                "id": 201,
                "idMal": 200,
                "status": "NOT_YET_RELEASED",
                "episodes": 12,
                "duration": 24,
                "format": "TV",
                "season": "SPRING",
                "seasonYear": 2024,
                "genres": ["Action", "Adventure"],
                "startDate": {"year": 2024, "month": 4, "day": 6},
                "studios": {"nodes": [{"name": "MAPPA"}]},
                "title": {"romaji": "Test Saga Season 2", "english": "Test Saga II"},
                "relations": {
                    "edges": [
                        {"relationType": "PREQUEL", "node": {"id": 101, "idMal": 100, "format": "TV"}}
                    ]
                },
            }
        ]
        with open(os.path.join(fdir, "anilist_batch.json"), "w", encoding="utf-8") as f:
            json.dump(anilist_batch, f)

        malsync_rules = {
            "300": {
                "tvdbId": 999001,
                "rules": [
                    {
                        "source": "tvdb", "season": 1, "provider": "mal", "id": 300,
                        "start": 13, "end": 25, "episodeStart": 1, "type": "cour", "absoluteStart": 13,
                    }
                ],
            }
        }
        with open(os.path.join(fdir, "malsync_rules.json"), "w", encoding="utf-8") as f:
            json.dump(malsync_rules, f)

        simkl_items = {
            "500": {
                "title": "Simkl Hydrated Show",
                "total_episodes": 12,
                "ids": {
                    "mal": "500",
                    "simkl": 504,
                    "tvdb": "666001",
                    "tmdb": "777002",
                    "imdb": "tt5000500",
                },
            },
            "300": {
                "title": "Wrong Show Guard",
                "ids": {"mal": "99999", "simkl": 999, "tvdb": "111", "imdb": "tt0000111"},
            },
        }
        with open(os.path.join(fdir, "simkl_items.json"), "w", encoding="utf-8") as f:
            json.dump(simkl_items, f)

        with open(os.path.join(fdir, "trakt_items.json"), "w", encoding="utf-8") as f:
            json.dump({"500": {"trakt_id": 99500}}, f)

        afl_items = [
            {
                "slug": "test-saga",
                "title": "Test Saga Season 1",
                "max_ep": 24,
                "episodes": {
                    "5": "Mixed Canon/Filler",
                    "14": "Filler",
                    "15": "Filler",
                    "16": "Recap",
                },
            },
            {
                "slug": "simkl-hydrated-show",
                "html": (
                    "<h1>Simkl Hydrated Show Filler List</h1>"
                    '<table class="EpisodeList"><tbody>'
                    '<tr><td class="Number">1</td><td class="Title">Canon</td><td class="Type"><span>Manga Canon</span></td></tr>'
                    '<tr><td class="Number">2</td><td class="Title">Beach</td><td class="Type"><span>Filler</span></td></tr>'
                    '<tr><td class="Number">3</td><td class="Title">Pool</td><td class="Type"><span>Mostly Filler</span></td></tr>'
                    "<tr><td class=\"Number\">4</td><td class=\"Title\">Summary</td><td class=\"Type\"><span>Recap</span></td></tr>"
                    "</tbody></table>"
                ),
            },
            {
                "slug": "legacy-saga",
                "title": "Legacy Saga",
                "max_ep": 24,
                "episodes": {
                    "14": "Filler",
                },
            },
        ]
        with open(os.path.join(fdir, "animefillerlist.json"), "w", encoding="utf-8") as f:
            json.dump(afl_items, f)

    def test_hermetic_build_inheritance_indexes_and_validation(self):
        with tempfile.TemporaryDirectory() as tmp:
            seed_p = os.path.join(tmp, "seed.db")
            fdir = os.path.join(tmp, "fixtures")
            os.makedirs(fdir, exist_ok=True)
            self._write_seed(seed_p)
            self._write_fixtures(fdir)

            out_db = os.path.join(tmp, "dist", "anime_mappings.db")
            manifest_p = os.path.join(tmp, "dist", "manifest.json")

            ns = build_mappings.argparse.Namespace(
                seed=seed_p,
                output=out_db,
                compress_xz=True,
                manifest=manifest_p,
                cache_dir=os.path.join(tmp, "cache"),
                offline_fixtures=fdir,
                api_budget_seconds=0.0,
                max_api_items=10,
            )
            manifest = build_mappings.build_pipeline(ns)
            self.assertEqual(manifest["pruned_seed_shells"], 1)
            self.assertEqual(manifest["total_rows"], 11)  # seed 21 + 100, 200, 300, 309, 400, 500, 600, 601, 700, 701 (66863 pruned)
            self.assertGreaterEqual(manifest["rule_count"], 2)
            self.assertGreaterEqual(manifest["alias_count"], 1)
            self.assertGreaterEqual(manifest["franchise_link_count"], 2)
            self.assertEqual(manifest["schedule_id_count"], 1)

            errs = validate_mappings.validate_database(
                out_db,
                baseline_path=seed_p,
                xz_path=f"{out_db}.xz",
                manifest_path=manifest_p,
                min_rows=11,
            )
            self.assertEqual(errs, [], f"Validation unexpectedly failed: {errs}")

            conn = sqlite3.connect(out_db)
            conn.row_factory = sqlite3.Row
            try:
                # 1. Seed trakt_id preserved & dirty '' imdb_id cleaned to NULL; phantom shell 66863 pruned
                r21 = conn.execute("SELECT * FROM anime WHERE mal_id=21").fetchone()
                self.assertEqual(r21["trakt_id"], 37696)
                self.assertIsNone(r21["imdb_id"])
                self.assertEqual(r21["thetvdb_season"], "a")
                self.assertIsNone(conn.execute("SELECT mal_id FROM anime WHERE mal_id=66863").fetchone())

                # 2. Manami picture, score, dub, genres, studios, & animeSeason year/season populated
                r100 = conn.execute("SELECT * FROM anime WHERE mal_id=100").fetchone()
                self.assertEqual(r100["mal_picture"], "12/34567.jpg")
                self.assertEqual(r100["score"], 8.46)
                self.assertEqual(r100["mal_dub_id"], 100)
                self.assertEqual(r100["thetvdb_id"], 777001)
                self.assertEqual(r100["year"], 2023)
                self.assertEqual(r100["anime_season"], "FALL")
                self.assertEqual(r100["episodes"], 12)
                self.assertEqual(r100["genres"], "Action, Fantasy")
                self.assertEqual(r100["studios"], "WIT Studio")

                # 3. Direct AniList PREQUEL inheritance populated mal_id=200 + AniList rich metadata + symmetric SEQUEL link
                r200 = conn.execute("SELECT * FROM anime WHERE mal_id=200").fetchone()
                self.assertEqual(r200["thetvdb_id"], 777001)
                self.assertEqual(r200["themoviedb_id"], 888001)
                self.assertEqual(r200["imdb_id"], "tt1234567")
                self.assertEqual(r200["thetvdb_season"], 2)
                self.assertEqual(r200["year"], 2024)
                self.assertEqual(r200["anime_season"], "SPRING")
                self.assertEqual(r200["title_english"], "Test Saga II")
                self.assertEqual(r200["genres"], "Action, Adventure")
                self.assertEqual(r200["studios"], "MAPPA")
                self.assertEqual(r200["start_date"], "2024-04-06")
                self.assertEqual(r200["episodes"], 12)

                links_200 = {(r["related_mal_id"], r["relation_type"]) for r in conn.execute("SELECT * FROM franchise_links WHERE mal_id=200")}
                self.assertIn((100, "PREQUEL"), links_200)
                links_100 = {(r["related_mal_id"], r["relation_type"]) for r in conn.execute("SELECT * FROM franchise_links WHERE mal_id=100")}
                self.assertIn((200, "SEQUEL"), links_100)

                # 4. Split-cour episode offset applied, non-unique sibling IDs preserved + deterministic primary lookup
                r300 = conn.execute("SELECT * FROM anime WHERE mal_id=300").fetchone()
                self.assertEqual(r300["global_media_episodes"], "13 - 25")
                self.assertEqual(r300["anilist_id"], 201)  # preserved in v2.6 non-unique index
                primary_al201 = conn.execute("SELECT mal_id FROM anime WHERE anilist_id=201 ORDER BY mal_id ASC LIMIT 1").fetchone()[0]
                self.assertEqual(primary_al201, 200)
                self.assertIsNone(r300["simkl_id"])  # mismatched Simkl mal=99999 rejected
                r309 = conn.execute("SELECT * FROM anime WHERE mal_id=309").fetchone()
                self.assertEqual(r309["thetvdb_id"], 189011)
                self.assertEqual(r309["themoviedb_id"], 35767)
                self.assertEqual(r309["imdb_id"], "tt14642362")
                self.assertEqual(r309["thetvdb_season"], 1)

                # 5. ARM + Wikidata + AniDB titles + schedule_ids + anime_aliases backfill for mal_id=400
                r400 = conn.execute("SELECT * FROM anime WHERE mal_id=400").fetchone()
                self.assertEqual(r400["anilist_id"], 401)
                self.assertEqual(r400["thetvdb_id"], 444001)
                self.assertEqual(r400["themoviedb_id"], 555001)
                self.assertEqual(r400["imdb_id"], "tt9998887")
                self.assertEqual(r400["global_media_type"], "show")
                self.assertEqual(r400["mal_title"], "AniDB Restored Main")
                aliases_400 = {r["title"] for r in conn.execute("SELECT title FROM anime_aliases WHERE mal_id=400")}
                self.assertNotIn("AniDB Restored Main", aliases_400)  # primary title kept on anime table only
                self.assertIn("AniDB Restored Official EN", aliases_400)
                s400 = conn.execute("SELECT * FROM schedule_ids WHERE mal_id=400").fetchone()
                self.assertEqual(s400["annict_id"], 1)
                self.assertEqual(s400["syobocal_tid"], 2)

                # 6. Simkl + Trakt hydration for mal_id=500
                r500 = conn.execute("SELECT * FROM anime WHERE mal_id=500").fetchone()
                self.assertEqual(r500["simkl_id"], 504)
                self.assertEqual(r500["thetvdb_id"], 666001)
                self.assertEqual(r500["themoviedb_id"], 777002)
                self.assertEqual(r500["imdb_id"], "tt5000500")
                self.assertEqual(r500["trakt_id"], 99500)

                # 6b. PlexAniBridge fills TV/ONA & seasons while guarding MOVIE against parent TV IMDb/TMDB
                r600 = conn.execute("SELECT * FROM anime WHERE mal_id=600").fetchone()
                self.assertEqual(r600["thetvdb_id"], 600001)
                self.assertEqual(r600["themoviedb_id"], 600002)
                self.assertEqual(r600["imdb_id"], "tt6000001")
                self.assertEqual(r600["thetvdb_season"], 2)
                r601 = conn.execute("SELECT * FROM anime WHERE mal_id=601").fetchone()
                self.assertIsNone(r601["thetvdb_id"])
                self.assertIsNone(r601["themoviedb_id"])
                self.assertIsNone(r601["imdb_id"])

                # 7. tvdb_rules skips range_start=0 sentinels and populates MALSync + XML rules
                rules = conn.execute("SELECT * FROM tvdb_rules ORDER BY mal_id, rule_type").fetchall()
                sources = {r["source"] for r in rules}
                self.assertIn("anime_lists_xml", sources)
                self.assertIn("malsync_rules", sources)
                self.assertEqual(conn.execute("SELECT COUNT(*) FROM tvdb_rules WHERE range_start < 1").fetchone()[0], 0)

                # 8. filler_ranges maps multi-season SEQUEL & TVDB-sibling chains and unescapes/filters aliases
                fr_100 = conn.execute("SELECT ep_start, ep_end, filler_type FROM filler_ranges WHERE mal_id=100 ORDER BY ep_start").fetchall()
                self.assertEqual([tuple(r) for r in fr_100], [(5, 5, "Mixed Canon/Filler")])
                fr_200 = conn.execute("SELECT ep_start, ep_end, filler_type FROM filler_ranges WHERE mal_id=200 ORDER BY ep_start").fetchall()
                self.assertEqual([tuple(r) for r in fr_200], [(2, 3, "Filler"), (4, 4, "Recap")])
                fr_500 = conn.execute("SELECT ep_start, ep_end, filler_type FROM filler_ranges WHERE mal_id=500 ORDER BY ep_start").fetchall()
                self.assertEqual([tuple(r) for r in fr_500], [(2, 3, "Filler"), (4, 4, "Recap")])
                fr_700 = conn.execute("SELECT ep_start, ep_end FROM filler_ranges WHERE mal_id=700").fetchall()
                self.assertEqual(fr_700, [])
                fr_701 = conn.execute("SELECT ep_start, ep_end, filler_type FROM filler_ranges WHERE mal_id=701").fetchall()
                self.assertEqual([tuple(r) for r in fr_701], [(2, 2, "Filler")])
                aliases_700 = {r["title"] for r in conn.execute("SELECT title FROM anime_aliases WHERE mal_id=700")}
                self.assertNotIn("000", aliases_700)
                self.assertIn("Legacy Saga Full English Title & Extra", aliases_700)
                self.assertEqual(manifest["schema_version"], "2.9")
                self.assertEqual(manifest["filler_show_count"], 3)
                self.assertEqual(manifest["filler_range_count"], 6)
                like_plan = " | ".join(
                    str(r[-1])
                    for r in conn.execute("EXPLAIN QUERY PLAN SELECT mal_id FROM anime WHERE mal_title LIKE 'Test%'").fetchall()
                )
                self.assertIn("SEARCH anime USING COVERING INDEX ix_mal_title", like_plan)
                fts_ids = [r[0] for r in conn.execute("SELECT rowid FROM anime_fts WHERE anime_fts MATCH '\"Test Saga II\"'").fetchall()]
                self.assertEqual(fts_ids, [200])
                season_plan = " | ".join(
                    str(r[-1])
                    for r in conn.execute(
                        "EXPLAIN QUERY PLAN SELECT mal_id FROM anime "
                        "WHERE year = 2024 AND anime_season = 'SPRING' AND anime_media_type = 'TV' "
                        "ORDER BY score DESC, mal_id DESC"
                    ).fetchall()
                )
                self.assertNotIn("TEMP B-TREE", season_plan)
                self.assertNotIn("SCAN anime", season_plan)
            finally:
                conn.close()

    def test_validator_rejects_missing_index_or_dirty_imdb(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad_db = os.path.join(tmp, "bad.db")
            conn = sqlite3.connect(bad_db)
            conn.execute(
                "CREATE TABLE anime (mal_id INTEGER PRIMARY KEY, mal_dub_id INTEGER, anilist_id INTEGER, "
                "kitsu_id INTEGER, anidb_id INTEGER, simkl_id INTEGER, thetvdb_id INTEGER, "
                "themoviedb_id INTEGER, imdb_id TEXT, trakt_id INTEGER, mal_title TEXT, "
                "mal_picture TEXT, thetvdb_season INTEGER, thetvdb_part INTEGER, "
                "duration INTEGER, score REAL, status TEXT, anime_media_type TEXT, "
                "global_media_type TEXT, anime_media_episodes TEXT, global_media_episodes TEXT, "
                "year INTEGER, anime_season TEXT, episodes INTEGER, title_english TEXT, "
                "genres TEXT, studios TEXT, start_date TEXT, trakt_slug TEXT)"
            )
            conn.execute("CREATE TABLE activities (sync_id INTEGER PRIMARY KEY, last_updated TEXT NOT NULL)")
            conn.execute("INSERT INTO activities VALUES (1, '1700000000')")
            conn.execute("CREATE TABLE tvdb_rules (mal_id INTEGER, tvdb_id INTEGER, season INTEGER, rule_type TEXT, range_start INTEGER, range_end INTEGER, ep_start INTEGER, absolute_start INTEGER, source TEXT)")
            conn.execute("CREATE TABLE anime_aliases (mal_id INTEGER, title TEXT)")
            conn.execute("CREATE TABLE franchise_links (mal_id INTEGER, related_mal_id INTEGER, relation_type TEXT, source TEXT)")
            conn.execute("CREATE TABLE schedule_ids (mal_id INTEGER PRIMARY KEY, syobocal_tid INTEGER, annict_id INTEGER)")
            conn.execute("CREATE TABLE filler_ranges (mal_id INTEGER NOT NULL, ep_start INTEGER NOT NULL, ep_end INTEGER NOT NULL, filler_type TEXT NOT NULL, PRIMARY KEY (mal_id, ep_start, ep_end)) WITHOUT ROWID")
            conn.execute("CREATE VIRTUAL TABLE anime_fts USING fts5(mal_title, title_english, aliases_text)")
            conn.execute("CREATE TABLE build_meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
            conn.execute("INSERT INTO anime (mal_id, thetvdb_id, imdb_id, trakt_id, anime_media_type) VALUES (1, 'movie', 'bad_imdb', 5555, 'TV')")
            conn.execute("INSERT INTO anime (mal_id, imdb_id, trakt_id, anime_media_type) VALUES (2, 'tt9999999', 5555, 'TV')")
            conn.execute("INSERT INTO anime (mal_id) VALUES (66863)")
            conn.execute("INSERT INTO anime_fts (rowid, mal_title, title_english, aliases_text) VALUES (1, 'A', '', ''), (2, 'B', '', ''), (66863, '', '', '')")
            conn.execute("INSERT INTO franchise_links VALUES (1, 999999, 'SEQUEL', 'anilist')")
            conn.execute("INSERT INTO filler_ranges VALUES (1, 5, 2, 'InvalidType')")
            conn.commit()
            conn.close()

            errs = validate_mappings.validate_database(bad_db, min_rows=1)
            joined = "\n".join(errs)
            self.assertIn("thetvdb_id contains 1 non-integer", joined)
            self.assertIn("malformed non-ttNNNNN", joined)
            self.assertIn("empty orphan rows", joined)
            self.assertIn("dangling mal_id references", joined)
            self.assertIn("Missing/unused index for themoviedb_id", joined)
            self.assertIn("invalid episode bounds", joined)
            self.assertIn("invalid filler_type values", joined)
            self.assertIn("same-kind trakt_id disjoint", joined)

    def test_hydrate_trakt_ids_skips_cached_misses_to_fetch_uncached_backlog(self):
        import unittest.mock as mock
        with tempfile.TemporaryDirectory() as tmp:
            cache = build_mappings.ApiCache(tmp)
            cache.set("trakt", 900, 0)
            cache.set("trakt", 800, 4444)
            records = {
                900: build_mappings.empty_record(900) | {"imdb_id": "tt0000900"},
                800: build_mappings.empty_record(800) | {"imdb_id": "tt0000800"},
                801: build_mappings.empty_record(801) | {"imdb_id": "tt0000800", "trakt_id": 4444},
                700: build_mappings.empty_record(700) | {"imdb_id": "tt0000700"},
                701: build_mappings.empty_record(701) | {"imdb_id": "tt0000700"},
            }
            payload = json.dumps([{"show": {"ids": {"trakt": 7777}}}]).encode("utf-8")
            with mock.patch.dict(os.environ, {}, clear=False), \
                 mock.patch.object(build_mappings, "TRAKT_CLIENT_ID", "test_cid"), \
                 mock.patch.object(build_mappings, "_http_get_bytes", return_value=(payload, 200, {})) as mock_get:
                build_mappings.hydrate_trakt_ids(records, cache, max_items=1, delay_seconds=0.0)
            self.assertEqual(records[800]["trakt_id"], 4444)
            self.assertEqual(records[701]["trakt_id"], 7777)
            self.assertEqual(records[700]["trakt_id"], 7777)
            self.assertEqual(mock_get.call_count, 1)

    def test_sanitize_trakt_collisions_respects_namespaces_and_clears_leaks(self):
        records = {
            # Same-IMDb leak across TV & MOVIE (like FLCL) -> clear leaked MOVIE trakt_id
            227: build_mappings.empty_record(227) | {"anime_media_type": "TV", "global_media_type": "show", "imdb_id": "tt0279077", "trakt_id": 5857},
            33010: build_mappings.empty_record(33010) | {"anime_media_type": "MOVIE", "global_media_type": "movie", "imdb_id": "tt0279077", "trakt_id": 5857},
            # Independent TV & MOVIE with different IMDb/TMDb legitimately sharing Trakt namespace #8630
            2814: build_mappings.empty_record(2814) | {"anime_media_type": "TV", "global_media_type": "show", "imdb_id": "tt0414728", "themoviedb_id": 8676, "trakt_id": 8630},
            2264: build_mappings.empty_record(2264) | {"anime_media_type": "MOVIE", "global_media_type": "movie", "imdb_id": "tt0119406", "themoviedb_id": 8853, "trakt_id": 8630},
            # Ungrounded orphan leaking trakt_id from a grounded franchise
            1222: build_mappings.empty_record(1222) | {"anime_media_type": "TV", "global_media_type": "show", "imdb_id": "tt2147761", "trakt_id": 22476},
            8337: build_mappings.empty_record(8337) | {"anime_media_type": "SPECIAL", "global_media_type": "movie", "trakt_id": 22476},
            # 1-vs-1 IMDb tie within 'show' namespace -> TV beats ONA
            4382: build_mappings.empty_record(4382) | {"anime_media_type": "TV", "global_media_type": "show", "imdb_id": "tt0816407", "themoviedb_id": 42511, "trakt_id": 61784},
            5118: build_mappings.empty_record(5118) | {"anime_media_type": "ONA", "global_media_type": "show", "imdb_id": "tt1386581", "themoviedb_id": 95710, "trakt_id": 61784},
            # Disjoint TMDB within 'movie' namespace -> MOVIE beats SPECIAL recap
            1367: build_mappings.empty_record(1367) | {"anime_media_type": "MOVIE", "global_media_type": "movie", "imdb_id": "tt1133559", "themoviedb_id": 30983, "trakt_id": 25439, "trakt_slug": "conan-movie-08"},
            7304: build_mappings.empty_record(7304) | {"anime_media_type": "SPECIAL", "global_media_type": "movie", "imdb_id": "tt1133559", "themoviedb_id": 39203, "trakt_id": 25439, "trakt_slug": "conan-movie-08"},
        }
        cleared = build_mappings.sanitize_trakt_collisions(records)
        self.assertGreaterEqual(cleared, 4)
        self.assertEqual(records[227]["trakt_id"], 5857)
        self.assertIsNone(records[33010]["trakt_id"])
        self.assertEqual(records[2814]["trakt_id"], 8630)
        self.assertEqual(records[2264]["trakt_id"], 8630)
        self.assertEqual(records[1222]["trakt_id"], 22476)
        self.assertIsNone(records[8337]["trakt_id"])
        self.assertEqual(records[4382]["trakt_id"], 61784)
        self.assertIsNone(records[5118]["trakt_id"])
        self.assertEqual(records[1367]["trakt_id"], 25439)
        self.assertIsNone(records[7304]["trakt_id"])
        self.assertIsNone(records[7304]["trakt_slug"])

    def test_hydration_prioritizes_tv_ongoing_finished_over_special_upcoming(self):
        import unittest.mock as mock
        with tempfile.TemporaryDirectory() as tmp:
            cache = build_mappings.ApiCache(tmp)
            records = {
                99001: build_mappings.empty_record(99001) | {
                    "anime_media_type": "SPECIAL", "status": "FINISHED", "imdb_id": "tt0099001"
                },
                99002: build_mappings.empty_record(99002) | {
                    "anime_media_type": "TV", "status": "UPCOMING", "imdb_id": "tt0099002"
                },
                99003: build_mappings.empty_record(99003) | {
                    "anime_media_type": "TV", "status": "FINISHED", "imdb_id": "tt0099003"
                },
                99004: build_mappings.empty_record(99004) | {
                    "anime_media_type": "TV", "status": "ONGOING", "imdb_id": "tt0099004"
                },
            }
            payload = json.dumps([{"show": {"ids": {"trakt": 8888}}}]).encode("utf-8")
            with mock.patch.object(build_mappings, "TRAKT_CLIENT_ID", "test_cid"), \
                 mock.patch.object(build_mappings, "_http_get_bytes", return_value=(payload, 200, {})) as mock_get:
                build_mappings.hydrate_trakt_ids(records, cache, max_items=1, delay_seconds=0.0)
            self.assertEqual(mock_get.call_count, 1)
            self.assertIn("tt0099004", mock_get.call_args[0][0])
            self.assertEqual(records[99004]["trakt_id"], 8888)
            self.assertIsNone(records[99001]["trakt_id"])
            self.assertIsNone(records[99002]["trakt_id"])
            self.assertIsNone(records[99003]["trakt_id"])

    def test_v25_trakt_title_year_fallback_and_concurrent_hydration(self):
        import unittest.mock as mock
        with tempfile.TemporaryDirectory() as tmp:
            cache = build_mappings.ApiCache(tmp)
            records = {
                61001: build_mappings.empty_record(61001) | {
                    "mal_title": "Brand New Fantasy", "anime_media_type": "TV",
                    "status": "ONGOING", "year": 2025,
                },
                61002: build_mappings.empty_record(61002) | {
                    "mal_title": "Wrong Year Show", "anime_media_type": "TV",
                    "status": "FINISHED", "year": 2025, "thetvdb_id": 444444,
                },
                61003: build_mappings.empty_record(61003) | {
                    "mal_title": "Hero Tales: Season 1", "anime_media_type": "TV",
                    "status": "FINISHED", "year": 2024,
                },
            }

            def _fake_http(url, headers=None, timeout=12, retries=1):
                if "search/show" in url and "Brand%20New%20Fantasy" in url:
                    return json.dumps([
                        {"show": {"title": "Brand New Fantasy", "year": 2025, "ids": {"trakt": 91001, "tvdb": 51001, "tmdb": 61001, "imdb": "tt51001"}}}
                    ]).encode("utf-8"), 200, {}
                if "search/show" in url and "Wrong%20Year%20Show" in url:
                    # Year disagrees (2020) and TVDB disagrees (999999) -> must reject
                    return json.dumps([
                        {"show": {"title": "Wrong Year Show", "year": 2020, "ids": {"trakt": 99999, "tvdb": 999999}}}
                    ]).encode("utf-8"), 200, {}
                if "api.ani.zip" in url and "61003" in url:
                    return json.dumps({"mappings": {"thetvdb_id": 77703, "themoviedb_id": 88803}, "episodeCount": 12}).encode("utf-8"), 200, {}
                if url.endswith("/shows"):
                    return b'<a href="/shows/hero-tales">Hero Tales</a>', 200, {}
                if url.endswith("/shows/hero-tales"):
                    return (
                        b'<h1>Hero Tales Filler List</h1>'
                        b'<table class="EpisodeList"><tr><td class="Number">4</td>'
                        b'<td class="Type"><span>Filler</span></td></tr></table>'
                    ), 200, {}
                return b"{}", 200, {}

            with mock.patch.object(build_mappings, "TRAKT_CLIENT_ID", "test_cid"), \
                 mock.patch.object(build_mappings, "SIMKL_CLIENT_ID", ""), \
                 mock.patch.object(build_mappings, "_http_get_bytes", side_effect=_fake_http):
                ep_counts = {61003: 12}
                build_mappings.hydrate_anizip_and_malsync(records, cache, ep_counts, max_items=10)
                self.assertEqual(records[61003]["thetvdb_id"], 77703)
                self.assertEqual(records[61003]["themoviedb_id"], 88803)

                build_mappings.hydrate_trakt_ids(records, cache, max_items=10, delay_seconds=0.0)
                self.assertEqual(records[61001]["trakt_id"], 91001)
                self.assertEqual(records[61001]["thetvdb_id"], 51001)
                self.assertEqual(records[61001]["imdb_id"], "tt51001")
                self.assertIsNone(records[61002]["trakt_id"])

                fr, matched = build_mappings.hydrate_and_map_filler_ranges(
                    records, {}, {}, cache, ep_counts,
                )
                self.assertEqual(matched, 1)
                self.assertEqual(fr, [(61003, 4, 4, "Filler")])

    def test_v26_english_trakt_fallback_pab_rules_and_afl_dedup(self):
        import unittest.mock as mock
        with tempfile.TemporaryDirectory() as tmp:
            cache = build_mappings.ApiCache(tmp)
            records = {
                62001: build_mappings.empty_record(62001) | {
                    "mal_title": "Ore dake Level Up",
                    "title_english": "Solo Fantasy",
                    "anime_media_type": "TV",
                    "status": "FINISHED",
                    "year": 2025,
                },
                62002: build_mappings.empty_record(62002) | {
                    "mal_title": "Multi Season PAB",
                    "anime_media_type": "TV",
                    "status": "FINISHED",
                },
            }
            pab_rules = []
            pab_blob = json.dumps({
                "1": {
                    "mal_id": 62002,
                    "tvdb_id": 888999,
                    "tvdb_mappings": {"s0": "e1", "s1": "e1-e12", "s2": "e1-e13"},
                }
            }).encode("utf-8")
            build_mappings.merge_plexanibridge(records, pab_blob, rules=pab_rules)
            self.assertEqual(len(pab_rules), 2)
            self.assertEqual(pab_rules[0]["season"], 1)
            self.assertEqual(pab_rules[1]["ep_start"], 13)

            def _fake_http(url, headers=None, timeout=12, retries=1):
                if "query=Solo%20Fantasy" in url:
                    return json.dumps([
                        {"show": {"title": "Solo Fantasy", "year": 2025, "ids": {"trakt": 92001, "slug": "solo-fantasy", "tvdb": 52001}}}
                    ]).encode("utf-8"), 200, {}
                return b"[]", 200, {}

            with mock.patch.object(build_mappings, "TRAKT_CLIENT_ID", "test_cid"), \
                 mock.patch.object(build_mappings, "_http_get_bytes", side_effect=_fake_http):
                build_mappings.hydrate_trakt_ids(records, cache, max_items=10, delay_seconds=0.0)
            self.assertEqual(records[62001]["trakt_id"], 92001)
            self.assertEqual(records[62001]["trakt_slug"], "solo-fantasy")

            # AFL canonical slug deduplication (non-variant base beats -definitive-filler-list)
            shows = [
                {"slug": "solo-fantasy-definitive-filler-list", "title": "Solo Fantasy", "max_ep": 12, "episodes": {"2": "Recap"}},
                {"slug": "solo-fantasy", "title": "Solo Fantasy", "max_ep": 12, "episodes": {"2": "Filler", "3": "Filler"}},
            ]
            fr, matched = build_mappings._map_afl_shows_to_ranges(shows, records, {}, {}, {62001: 12})
            self.assertEqual(matched, 1)
            self.assertEqual(fr, [(62001, 2, 3, "Filler")])

    def test_v27_anibridge_v3_consensus_and_canonical_tvdb_rules(self):
        # Verify AniBridge v3 range parser and multi-source consensus correlation
        self.assertEqual(harvest_services._parse_ep_range_spec("9-30"), [(9, 30)])
        self.assertEqual(harvest_services._parse_ep_range_spec("1156-"), [(1156, None)])
        self.assertEqual(harvest_services._parse_ep_range_spec("1"), [(1, 1)])

        val, src, conflict = correlate_mappings._pick_consensus([
            ("anibridge_v3", 5.0, 424536),
            ("animelists_xml", 4.5, 424536),
            ("seed", 1.5, 999999),
        ])
        self.assertEqual(val, 424536)
        self.assertEqual(src, "anibridge_v3")
        self.assertTrue(conflict)

        # Verify _is_complete_anilist_payload rejects old v2.2 cache payloads lacking startDate.month/genres/studios
        self.assertFalse(harvest_services._is_complete_anilist_payload({"id": 101, "startDate": {"year": 2020}}))
        self.assertTrue(harvest_services._is_complete_anilist_payload({
            "id": 101,
            "genres": ["Action"],
            "studios": {"nodes": []},
            "startDate": {"year": 2020, "month": 4, "day": 1},
            "description": "Test synopsis",
            "countryOfOrigin": "JP",
            "trailer": None,
        }))

    def test_v28_phantom_mal_pruning_dub_status_html_and_pic_hygiene(self):
        # 1. Picture & synopsis cleaners
        self.assertIsNone(correlate_mappings._clean_picture_url("pics/no_pic.png"))
        self.assertIsNone(correlate_mappings._clean_picture_url("primary/haru-no-kaze-1.jpg"))
        self.assertEqual(correlate_mappings._clean_picture_url("1689/108450.jpg"), "1689/108450.jpg")
        self.assertEqual(
            correlate_mappings._clean_picture_url("https://s4.anilist.co/file/cover.jpg"),
            "https://s4.anilist.co/file/cover.jpg",
        )
        self.assertEqual(
            correlate_mappings._clean_synopsis("Line 1<br><i>Italic</i> &amp; text"),
            "Line 1\nItalic & text",
        )
        self.assertEqual(build_mappings.SCHEMA_VERSION, "2.9")

        # 2. End-to-end correlate_all_services: phantom mal_id > max_auth + 5000 pruned,
        #    is_incomplete_dub -> 'INCOMPLETE', non-movie NULL-tvdb rule pruned while MOVIE S0 kept.
        with tempfile.TemporaryDirectory() as td:
            data_dir = os.path.join(td, "data")
            os.makedirs(data_dir)
            # Fribb DB (authoritative) with mal_id=60787 (real Xingchen Bian 6) and mal_id=5 (movie)
            f_conn = sqlite3.connect(os.path.join(data_dir, "anime_metadata_fribb_ids.db"))
            f_conn.execute(
                "CREATE TABLE fribb_entries (mal_id INTEGER, anilist_id INTEGER, kitsu_id INTEGER, "
                "anidb_id INTEGER, simkl_id INTEGER, thetvdb_id INTEGER, themoviedb_id INTEGER, "
                "imdb_id TEXT, livechart_id INTEGER, anisearch_id INTEGER, anime_planet_id TEXT, "
                "animenewsnetwork_id INTEGER, animecountdown_id INTEGER, type TEXT)"
            )
            f_conn.execute("INSERT INTO fribb_entries VALUES (60787, 168082, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, 'ONA')")
            f_conn.execute("INSERT INTO fribb_entries VALUES (5, 5, NULL, NULL, NULL, NULL, 11299, 'tt0275277', NULL, NULL, NULL, NULL, NULL, 'MOVIE')")
            f_conn.commit()
            f_conn.close()

            # Wikidata DB injecting phantom typo mal_id=607871 sharing anilist_id=168082
            w_conn = sqlite3.connect(os.path.join(data_dir, "anime_metadata_wikidata_ids.db"))
            w_conn.execute(
                "CREATE TABLE wikidata_entries (mal_id INTEGER, anilist_id INTEGER, anidb_id INTEGER, "
                "kitsu_id INTEGER, thetvdb_id INTEGER, themoviedb_id INTEGER, imdb_id TEXT, "
                "trakt_slug TEXT, start_date TEXT, title_en TEXT)"
            )
            w_conn.execute("INSERT INTO wikidata_entries VALUES (607871, 168082, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL)")
            w_conn.commit()
            w_conn.close()

            # MAL-Dubs DB using real harvest_services column name 'is_incomplete_dub'
            d_conn = sqlite3.connect(os.path.join(data_dir, "anime_metadata_mal_dubs.db"))
            d_conn.execute("CREATE TABLE mal_dubs (mal_id INTEGER PRIMARY KEY, is_dubbed INTEGER NOT NULL, is_incomplete_dub INTEGER NOT NULL)")
            d_conn.execute("INSERT INTO mal_dubs VALUES (60787, 0, 1)")
            d_conn.execute("INSERT INTO mal_dubs VALUES (5, 1, 0)")
            d_conn.commit()
            d_conn.close()

            # AniList catalog with HTML synopsis & picture
            a_conn = sqlite3.connect(os.path.join(data_dir, "anime_metadata_anilist_catalog.db"))
            a_conn.execute(
                "CREATE TABLE anilist_media (anilist_id INTEGER PRIMARY KEY, mal_id INTEGER, title_romaji TEXT, "
                "title_english TEXT, title_native TEXT, title_user_preferred TEXT, synonyms_json TEXT, "
                "format TEXT, status TEXT, episodes INTEGER, duration INTEGER, season TEXT, season_year INTEGER, "
                "start_date TEXT, end_date TEXT, genres_csv TEXT, studios_csv TEXT, cover_image_large TEXT, "
                "cover_image_medium TEXT, banner_image TEXT, synopsis TEXT, trailer_yt_id TEXT, country_of_origin TEXT)"
            )
            a_conn.execute(
                "INSERT INTO anilist_media VALUES (168082, 60787, 'Xingchen Bian 6', 'Stellar Transformations 6', "
                "'星辰变', 'Xingchen Bian 6', '[]', 'ONA', 'FINISHED', 28, 24, 'SPRING', 2025, '2025-04-01', '2025-07-01', "
                "'Action', 'Studio', 'https://s4.anilist.co/xb6.jpg', NULL, NULL, 'Line1<br><i>Hero</i>', 'yt123', 'CN')"
            )
            a_conn.execute(
                "INSERT INTO anilist_media VALUES (5, 5, 'Cowboy Bebop: Tengoku no Tobira', 'Cowboy Bebop: The Movie', "
                "'カウボーイビバップ', 'Cowboy Bebop', '[]', 'MOVIE', 'FINISHED', 1, 115, 'FALL', 2001, '2001-09-01', '2001-09-01', "
                "'Action', 'Bones', 'https://s4.anilist.co/cb.jpg', NULL, NULL, 'Movie<br>Plot', NULL, 'JP')"
            )
            a_conn.execute("CREATE TABLE anilist_relations (from_mal_id INTEGER, to_mal_id INTEGER, relation_type TEXT)")
            a_conn.commit()
            a_conn.close()

            # AniBridge rules: 1 MOVIE S0 rule (keep) + 1 ONA rule with NULL anime.thetvdb_id (prune)
            ab_conn = sqlite3.connect(os.path.join(data_dir, "anime_metadata_anibridge_mappings.db"))
            ab_conn.execute("CREATE TABLE anibridge_mal_summary (mal_id INTEGER PRIMARY KEY, anilist_id INTEGER, anidb_id INTEGER, anidb_scope TEXT, thetvdb_id INTEGER, thetvdb_season INTEGER, themoviedb_id INTEGER, tmdb_movie_id INTEGER, imdb_id TEXT)")
            ab_conn.execute(
                "CREATE TABLE anibridge_tvdb_rules (mal_id INTEGER, tvdb_id INTEGER, season INTEGER, part INTEGER, "
                "rule_type TEXT, range_start INTEGER, range_end INTEGER, ep_start INTEGER, source TEXT)"
            )
            ab_conn.execute("INSERT INTO anibridge_tvdb_rules VALUES (5, 76885, 0, 1, 'explicit', 3, 3, 1, 'anibridge_v3')")
            ab_conn.execute("INSERT INTO anibridge_tvdb_rules VALUES (60787, 99999, 1, 1, 'explicit', 1, 28, 1, 'anibridge_v3')")
            ab_conn.execute("CREATE TABLE anibridge_secondary_tvdb_rules (source_provider TEXT, source_id INTEGER, tvdb_id INTEGER, season INTEGER, part INTEGER, rule_type TEXT, range_start INTEGER, range_end INTEGER, ep_start INTEGER)")
            ab_conn.execute("CREATE TABLE anibridge_tmdb_rules (mal_id INTEGER, season INTEGER, part INTEGER, rule_type TEXT, range_start INTEGER, range_end INTEGER, ep_start INTEGER)")
            ab_conn.execute("INSERT INTO anibridge_tmdb_rules VALUES (60787, 1, 1, 'explicit', 1, 28, 1)")
            ab_conn.commit()
            ab_conn.close()

            # Seed DB injecting phantom mal_id=168082 and placeholder pics/no_pic.png
            seed_db = os.path.join(td, "seed.db")
            s_conn = sqlite3.connect(seed_db)
            s_conn.execute("CREATE TABLE anime (mal_id INTEGER PRIMARY KEY, anilist_id INTEGER, mal_title TEXT, mal_picture TEXT)")
            s_conn.execute("INSERT INTO anime VALUES (168082, 168082, 'Xingchen Bian 6', 'pics/no_pic.png')")
            s_conn.execute("INSERT INTO anime VALUES (60787, 168082, 'Xingchen Bian 6', 'pics/no_pic.png')")
            s_conn.commit()
            s_conn.close()

            out_map = os.path.join(td, "anime_mappings.db")
            out_meta = os.path.join(td, "anime_metadata.db")
            rep = os.path.join(td, "report.json")
            with unittest.mock.patch.object(build_mappings, "hydrate_and_map_filler_ranges", return_value=([], 0)):
                correlate_mappings.correlate_all_services(data_dir, seed_db, out_map, out_meta, rep, compress_xz=False)

            mc = sqlite3.connect(out_map)
            mids = {r[0] for r in mc.execute("SELECT mal_id FROM anime").fetchall()}
            self.assertEqual(mids, {5, 60787})  # Both 168082 and 607871 pruned!
            pic_60787 = mc.execute("SELECT mal_picture FROM anime WHERE mal_id=60787").fetchone()[0]
            self.assertEqual(pic_60787, "https://s4.anilist.co/xb6.jpg")
            rules = mc.execute("SELECT mal_id, season, source FROM tvdb_rules ORDER BY mal_id").fetchall()
            self.assertEqual(rules, [(5, 0, "anibridge_v3"), (60787, 1, "anibridge_v3_tmdb")])  # MOVIE S0 + TMDB kept, ONA NULL-tvdb pruned!
            mc.close()

            md = sqlite3.connect(out_meta)
            dub_60787 = md.execute("SELECT dub_status, synopsis FROM anime_metadata WHERE mal_id=60787").fetchone()
            dub_5 = md.execute("SELECT dub_status FROM anime_metadata WHERE mal_id=5").fetchone()[0]
            self.assertEqual(dub_60787[0], "INCOMPLETE")
            self.assertEqual(dub_60787[1], "Line1\nHero")
            self.assertEqual(dub_5, "COMPLETE")
            md.close()

    def test_trakt_tvdb_slug_backfill_and_simkl_cross_entry_guard(self):
        """Trakt TVDB lookup + unique-trakt_id slug backfill + Simkl cross-MAL guard must all work cleanly."""
        import time
        import harvest_services

        with tempfile.TemporaryDirectory() as td:
            data_dir = os.path.join(td, "data")
            cache_dir = os.path.join(td, "cache")
            os.makedirs(data_dir)
            os.makedirs(cache_dir)

            seed_db = os.path.join(td, "seed.db")
            sc = sqlite3.connect(seed_db)
            sc.execute(
                "CREATE TABLE anime (mal_id INTEGER PRIMARY KEY, mal_title TEXT, anime_media_type TEXT, "
                "global_media_type TEXT, status TEXT, score REAL, year INTEGER, thetvdb_id INTEGER, "
                "themoviedb_id INTEGER, imdb_id TEXT, trakt_id INTEGER, trakt_slug TEXT, simkl_id INTEGER)"
            )
            # 101: TV show with ONLY thetvdb_id (needs /search/tvdb lookup)
            sc.execute("INSERT INTO anime VALUES (101, 'TVDB Only Show', 'TV', 'show', 'FINISHED', 8.5, 2024, 464419, NULL, NULL, NULL, NULL, NULL)")
            # 102 & 103: share trakt_id=163705 without trakt_slug (should backfill BOTH in 1 HTTP call!)
            sc.execute("INSERT INTO anime VALUES (102, 'Shared Trakt S1', 'TV', 'show', 'FINISHED', 8.6, 2022, 384541, 105248, 'tt12590266', 163705, NULL, 9991)")
            sc.execute("INSERT INTO anime VALUES (103, 'Shared Trakt S2', 'TV', 'show', 'UPCOMING', 8.2, 2026, 384541, 105248, 'tt12590266', 163705, NULL, 9992)")
            # 104: Movie whose Simkl entry returns a different mal_id (should keep simkl_id, NOT bleed foreign imdb/tmdb)
            sc.execute("INSERT INTO anime VALUES (104, 'Sequel Movie III', 'MOVIE', 'movie', 'FINISHED', 8.7, 2020, NULL, NULL, NULL, NULL, NULL, NULL)")
            sc.commit()
            sc.close()

            def _fake_http_get(url, headers=None, timeout=12, retries=1):
                if "/search/tvdb/464419" in url:
                    return json.dumps([{"show": {"ids": {"trakt": 207850, "slug": "lord-of-the-mysteries", "tvdb": 464419, "tmdb": 232230, "imdb": "tt28618556"}}}]).encode(), 200, {}
                if "/shows/163705" in url:
                    return json.dumps({"ids": {"trakt": 163705, "slug": "cyberpunk-edgerunners", "tvdb": 384541, "tmdb": 105248, "imdb": "tt12590266"}}).encode(), 200, {}
                return b"[]", 200, {}

            def _fake_simkl(mid):
                if mid == 104:
                    return {"title": "Movie I", "ids": {"simkl": 52810, "mal": "25537", "imdb": "tt9999999", "tmdb": "111111"}}
                return {}

            with unittest.mock.patch.object(build_mappings, "TRAKT_CLIENT_ID", "test-trakt-key"), \
                 unittest.mock.patch.object(build_mappings, "SIMKL_CLIENT_ID", "test-simkl-key"), \
                 unittest.mock.patch.object(build_mappings, "_http_get_bytes", side_effect=_fake_http_get), \
                 unittest.mock.patch.object(build_mappings, "_fetch_simkl_record", side_effect=_fake_simkl), \
                 unittest.mock.patch("time.sleep", return_value=None):
                harvest_services.harvest_trakt_anizip_simkl_filler(
                    data_dir,
                    cache_dir,
                    seed_db,
                    max_anizip_items=0,
                    fetch_live_filler=False,
                    max_trakt_items=50,
                    max_trakt_slugs=50,
                    max_simkl_items=50,
                    trakt_budget_seconds=60,
                    simkl_budget_seconds=60,
                )

            tc = sqlite3.connect(os.path.join(data_dir, "anime_metadata_trakt_ids.db"))
            trows = {r[0]: r for r in tc.execute("SELECT mal_id, trakt_id, trakt_slug, themoviedb_id, imdb_id FROM trakt_mappings").fetchall()}
            tc.close()
            self.assertEqual(trows[101][1:5], (207850, "lord-of-the-mysteries", 232230, "tt28618556"))
            self.assertEqual(trows[102][1:3], (163705, "cyberpunk-edgerunners"))
            self.assertEqual(trows[103][1:3], (163705, "cyberpunk-edgerunners"))

            skc = sqlite3.connect(os.path.join(data_dir, "anime_metadata_simkl_catalog.db"))
            sk104 = skc.execute("SELECT simkl_id, imdb_id, themoviedb_id FROM simkl_entries WHERE mal_id=104").fetchone()
            skc.close()
            self.assertEqual(sk104, (52810, None, None))

    def test_v29_sqlite_api_cache_migration_ttl_negative_cache_and_slim_metadata(self):
        """SQLite ApiCache migration, ONGOING/UPCOMING TTL, Kitsu/AniList negative caches, and slim v2.9 metadata DB."""
        import time
        import harvest_services
        import correlate_mappings
        import validate_mappings

        with tempfile.TemporaryDirectory() as td:
            cache_dir = os.path.join(td, "cache")
            data_dir = os.path.join(td, "data")
            os.makedirs(cache_dir)
            os.makedirs(data_dir)

            # 1. Legacy flat JSON migration -> SQLite api_cache.db + status inference + stale TTL query
            old_ts = time.time() - (10 * 86400)
            fresh_ts = time.time() - 60
            with open(os.path.join(cache_dir, "anilist_by_id__10.json"), "w", encoding="utf-8") as f:
                json.dump({"fetched_at": old_ts, "data": {"id": 10, "idMal": 10, "status": "RELEASING"}}, f)
            with open(os.path.join(cache_dir, "anilist_by_id__20.json"), "w", encoding="utf-8") as f:
                json.dump({"fetched_at": old_ts, "data": {"id": 20, "idMal": 20, "status": "FINISHED"}}, f)
            with open(os.path.join(cache_dir, "kitsu__77.json"), "w", encoding="utf-8") as f:
                json.dump({"fetched_at": old_ts, "data": {"kitsu_id": 77, "attributes": {"status": "current"}, "external_mappings": {}}}, f)
            with open(os.path.join(cache_dir, "jikan__88.json"), "w", encoding="utf-8") as f:
                json.dump({"fetched_at": fresh_ts, "data": {"mal_id": 88, "status": "Currently Airing"}}, f)

            cache = build_mappings.ApiCache(cache_dir)
            try:
                migrated = cache.migrate_flat_json_dir(remove_migrated=True)
                self.assertEqual(migrated, 4)
                self.assertFalse(os.path.exists(os.path.join(cache_dir, "anilist_by_id__10.json")))
                self.assertEqual(cache.get_stale_keys("anilist_by_id", ("ONGOING", "UPCOMING"), 7 * 86400), ["10"])
                self.assertEqual(cache.get_stale_keys("kitsu", ("ONGOING", "UPCOMING"), 7 * 86400), ["77"])
                self.assertEqual(cache.get_stale_keys("jikan", ("ONGOING", "UPCOMING"), 7 * 86400), [])
            finally:
                cache.close()

            # 2. Kitsu negative-caches dead IDs (9999) so a second harvest makes 0 HTTP requests
            seed_db = os.path.join(td, "seed.db")
            sc = sqlite3.connect(seed_db)
            sc.execute("CREATE TABLE anime (mal_id INTEGER PRIMARY KEY, kitsu_id INTEGER, anilist_id INTEGER, start_date TEXT, title_english TEXT)")
            sc.execute("INSERT INTO anime VALUES (10, 9999, 10, '2025-01-01', 'Show 10')")
            sc.execute("INSERT INTO anime VALUES (20, NULL, 9998, '2020-01-01', 'Show 20')")
            sc.commit()
            sc.close()

            kitsu_calls = []

            def _fake_kitsu(kids):
                kitsu_calls.append(list(kids))
                return [], {}, True

            with unittest.mock.patch.object(harvest_services, "_fetch_kitsu_20_batch", side_effect=_fake_kitsu):
                harvest_services.harvest_kitsu_catalog(data_dir, cache_dir, seed_db, max_http_batches=10)
                harvest_services.harvest_kitsu_catalog(data_dir, cache_dir, seed_db, max_http_batches=10)
            self.assertEqual(kitsu_calls, [[9999]])  # Dead Kitsu ID queried once, then negatively cached!

            # 3. AniList UPDATED_AT_DESC sweep + negative-caching missing id_in (9998)
            al_id_calls = []
            recent_calls = []

            def _fake_al_recent(pages=5):
                recent_calls.append(pages)
                return [{
                    "id": 10, "idMal": 10, "status": "FINISHED", "episodes": 12, "duration": 24,
                    "format": "TV", "season": "WINTER", "seasonYear": 2025, "genres": ["Action"],
                    "startDate": {"year": 2025, "month": 1, "day": 5},
                    "endDate": {"year": 2025, "month": 3, "day": 28},
                    "studios": {"nodes": [{"name": "MAPPA"}]},
                    "title": {"romaji": "Show 10", "english": "Show Ten", "native": "ショー10"},
                    "coverImage": {"large": "https://s4.anilist.co/10.jpg", "medium": "https://s4.anilist.co/10m.jpg"},
                    "bannerImage": "https://s4.anilist.co/b10.jpg",
                    "description": "Updated synopsis", "countryOfOrigin": "JP",
                    "trailer": {"id": "yt10", "site": "youtube"},
                    "synonyms": [], "relations": {"edges": []},
                }], 25, True

            def _fake_al_batch(chunks, var_field="id_in"):
                al_id_calls.append((var_field, [x for c in chunks for x in c]))
                return [], 25, True

            with unittest.mock.patch.object(harvest_services, "_fetch_anilist_recent_updates_batch", side_effect=_fake_al_recent), \
                 unittest.mock.patch.object(harvest_services, "_fetch_anilist_5page_batch", side_effect=_fake_al_batch), \
                 unittest.mock.patch("time.sleep", return_value=None):
                harvest_services.harvest_anilist_catalog(data_dir, cache_dir, seed_db, max_http_batches=5)
                harvest_services.harvest_anilist_catalog(data_dir, cache_dir, seed_db, max_http_batches=5)

            self.assertEqual(len(recent_calls), 2)
            id_in_only = [ids for vf, ids in al_id_calls if vf == "id_in"]
            self.assertEqual(id_in_only, [[9998]])  # 10 refreshed by UPDATED_AT_DESC; 9998 negatively cached!

            # 4. Slim anime_metadata.db schema + deterministic content_sha256
            out_map = os.path.join(td, "anime_mappings.db")
            out_meta = os.path.join(td, "anime_metadata.db")
            rep = os.path.join(td, "report.json")
            with unittest.mock.patch.object(build_mappings, "hydrate_and_map_filler_ranges", return_value=([], 0)):
                correlate_mappings.correlate_all_services(
                    data_dir, seed_db, out_map, out_meta, rep, compress_xz=False, cache_dir=cache_dir
                )

            mc = sqlite3.connect(out_meta)
            tables = {
                r[0] for r in mc.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
                if not r[0].startswith("sqlite_")
            }
            mcols = {r[1] for r in mc.execute("PRAGMA table_info(anime_metadata)").fetchall()}
            bmeta = dict(mc.execute("SELECT key, value FROM build_meta").fetchall())
            mc.close()
            self.assertEqual(tables, {"anime_metadata", "external_ids", "build_meta"})
            self.assertNotIn("provenance_json", mcols)
            self.assertEqual(len(bmeta.get("content_sha256", "")), 64)
            # Validator accepts slim schema (ignoring high row-count thresholds in synthetic 2-row test)
            v_errs = validate_mappings.validate_metadata_database(out_meta, min_rows=1)
            self.assertFalse(any("dropped duplicate" in e or "provenance_json" in e or "content_sha256" in e for e in v_errs))

    def test_service_db_atomic_content_hash_gating_outage_failsafe_and_filler_rehydration(self):
        """Atomic .tmp swap skips identical rewrites, bulk outage preserves data/*.db, and filler DB rehydrates offline."""
        import harvest_services

        with tempfile.TemporaryDirectory() as td:
            data_dir = os.path.join(td, "data")
            cache_dir = os.path.join(td, "cache")
            os.makedirs(data_dir)
            os.makedirs(cache_dir)

            # 1. Atomic write + content_sha256 skip when logical data is unchanged
            db_path = os.path.join(data_dir, "anime_metadata_sample.db")
            c1 = harvest_services._init_service_db(db_path, "Sample", "https://example.test")
            c1.execute("CREATE TABLE items (id INTEGER PRIMARY KEY, name TEXT)")
            c1.execute("INSERT INTO items VALUES (1, 'Alpha')")
            changed1 = harvest_services._finalize_service_db(c1, 1)
            self.assertTrue(changed1)
            self.assertTrue(os.path.isfile(db_path))
            self.assertFalse(os.path.exists(f"{db_path}.tmp"))
            with open(db_path, "rb") as f:
                raw_v1 = f.read()

            c2 = harvest_services._init_service_db(db_path, "Sample", "https://example.test")
            c2.execute("CREATE TABLE items (id INTEGER PRIMARY KEY, name TEXT)")
            c2.execute("INSERT INTO items VALUES (1, 'Alpha')")
            changed2 = harvest_services._finalize_service_db(c2, 1)
            self.assertFalse(changed2)
            with open(db_path, "rb") as f:
                self.assertEqual(f.read(), raw_v1)

            # Changing data replaces db_path atomically
            c3 = harvest_services._init_service_db(db_path, "Sample", "https://example.test")
            c3.execute("CREATE TABLE items (id INTEGER PRIMARY KEY, name TEXT)")
            c3.execute("INSERT INTO items VALUES (1, 'Alpha'), (2, 'Beta')")
            changed3 = harvest_services._finalize_service_db(c3, 2)
            self.assertTrue(changed3)
            chk = sqlite3.connect(db_path)
            self.assertEqual(chk.execute("SELECT COUNT(*) FROM items").fetchone()[0], 2)
            chk.close()

            # 2. Bulk harvester outage preserves existing valid data/*.db
            def _boom(_dd, _cd):
                raise RuntimeError("upstream 503")

            res = harvest_services._run_bulk_harvester(_boom, "anime_metadata_sample.db", data_dir, cache_dir)
            self.assertEqual(res, 0)
            self.assertTrue(os.path.isfile(db_path))

            # 3. Filler DB rehydrates offline even with empty cache and no seed DB
            filler_db = os.path.join(data_dir, "anime_metadata_filler_ranges.db")
            fc = harvest_services._init_service_db(filler_db, "AnimeFillerList", "https://www.animefillerlist.com/shows")
            fc.execute("CREATE TABLE filler_shows (slug TEXT PRIMARY KEY, title TEXT, max_ep INTEGER, episodes_json TEXT NOT NULL)")
            fc.execute("CREATE TABLE filler_ranges (mal_id INTEGER NOT NULL, ep_start INTEGER NOT NULL, ep_end INTEGER NOT NULL, filler_type TEXT NOT NULL, PRIMARY KEY (mal_id, ep_start))")
            fc.execute("INSERT INTO filler_shows VALUES ('naruto', 'Naruto', 220, '{\"1\":\"Manga Canon\"}')")
            fc.execute("INSERT INTO filler_ranges VALUES (20, 26, 26, 'Recap')")
            harvest_services._finalize_service_db(fc, 1)

            harvest_services.harvest_trakt_anizip_simkl_filler(
                data_dir,
                cache_dir,
                seed_db_path="",
                max_anizip_items=0,
                fetch_live_filler=False,
                max_trakt_items=0,
                max_simkl_items=0,
                max_trakt_slugs=0,
                trakt_budget_seconds=10,
                simkl_budget_seconds=10,
            )
            fc2 = sqlite3.connect(filler_db)
            self.assertEqual(fc2.execute("SELECT COUNT(*) FROM filler_shows").fetchone()[0], 1)
            self.assertEqual(fc2.execute("SELECT mal_id, ep_start, filler_type FROM filler_ranges").fetchall(), [(20, 26, "Recap")])
            fc2.close()


if __name__ == "__main__":
    unittest.main()
