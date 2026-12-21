"""Fixture-only tests for FaunaMap sourcing. No private settings or live services."""

import json
import os
import tempfile
import unittest
import wave
from datetime import date
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

import numpy as np
from PIL import Image, ImageDraw

from instarocket.diagnostics.log import Journal
from instarocket.faunamap import sources as fm
from instarocket.generation.media import collect, export
from instarocket.storage import save


def picture(variant=0):
    buffer = BytesIO()
    image = Image.new("RGB", (900, 1200), "midnightblue")
    if variant >= 0:
        draw = ImageDraw.Draw(image)
        for i in range(10):
            x = (i * 174 + variant * 241) % 660
            draw.ellipse((x, i * 100, x + 130, i * 100 + 185), fill="gold")
    image.save(buffer, "WEBP")
    return buffer.getvalue()


class FaunaMediaTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / "assets").mkdir()
        self.log = Journal(self.root, "gpt-6.3-astra")
        self.library = self.root / "archive"
        self.library.mkdir()
        self.enterContext(patch.object(fm, "_library", return_value=self.library))
        self.enterContext(patch.dict(os.environ, {"TOP_OBSERVATIONS_URL": ""}))
        self.enterContext(patch("requests.get", side_effect=AssertionError("network")))

    def test_calendar_filter_handles_week_boundary(self):
        today = date(2026, 1, 2)
        self.assertEqual(fm._period("week 1 van 2026", today), (date(2025, 12, 29), today, 1))
        self.assertEqual(fm._period("deze week", today), (date(2025, 12, 29), today, 1))
        self.assertEqual(
            fm._period("vorige week", today), (date(2025, 12, 22), date(2025, 12, 28), 52)
        )
        self.assertEqual(fm._period("", today), (date(2025, 12, 27), today, None))

    def test_archive_has_real_photographer_date_and_no_private_query_string(self):
        folder = (
            self.library
            / "posts"
            / "2025-photo-of-the-week-x"
            / "runs"
            / "001"
            / "workspace"
            / "top-observations"
        )
        (folder / "images").mkdir(parents=True)
        rows = []
        for n in range(4):
            uid = str(n) * 32
            rows.append(
                {
                    "id": uid,
                    "observed": "2025-01-03" if n != 1 else "2025-01-10",
                    "photographer": "Petra" if n != 2 else "",
                    "scientific": "Alcedo atthis",
                    "species": "Common Kingfisher",
                    "names": {"nl": "IJsvogel", "de": "Eisvogel"},
                    "country": "NL",
                    "place": "Schiermonnikoog",
                    "url": f"https://faunamap.ams3.cdn.digitaloceanspaces.com/observations/{uid}/example.webp?q=private-string",
                }
            )
            (folder / "images" / f"{uid}.webp").write_bytes(picture(n if n != 3 else -1))
        save(folder / "candidates.json", {"candidates": rows})
        save(
            self.root / "project.json",
            {"blueprint": {"format": fm.PHOTO}, "prompt": "week 1 van 2025"},
        )
        board = {"scenes": [{"id": i + 1} for i in range(3)]}
        options, sheet = collect(self.log, board)
        self.assertTrue(sheet.is_file())
        self.assertEqual([len(opts) for opts in options], [1, 1, 1])
        self.assertEqual(options[0], options[2])
        photo = options[0][0]
        self.assertEqual(photo["fauna"]["species_nl"], "IJsvogel")
        self.assertEqual(photo["fauna"]["week"], 1)
        self.assertEqual(photo["fauna"]["photographer"], "Petra")
        self.assertEqual(photo["fauna"]["observed"], "2025-01-03")
        self.assertNotIn("CC", photo["license"])
        self.assertNotIn("private-string", json.dumps(photo))
        self.assertNotIn("private-string", self.log.file.read_text(encoding="utf-8"))
        with patch.object(fm, "_weekly", side_effect=AssertionError("cache missed")):
            self.assertEqual(collect(self.log, board)[0], options)

    def test_feed_restricted_to_single_host_and_no_secret_in_error(self):
        url = "https://api.faunamap.app/observations?key=private-example"
        env = self.library / ".env"
        env.write_text("OTHER=unused\nTOP_OBSERVATIONS_URL='" + url + "'\n")
        self.assertEqual(fm._endpoint(self.library), url)
        with patch.object(fm, "_get", side_effect=OSError("Problem with " + url)):
            self.assertEqual(list(fm._observations(self.log, 9)), [])
        self.assertNotIn("private-example", self.log.file.read_text(encoding="utf-8"))
        for invalid in [
            "http://api.faunamap.app/",
            "https://api.faunamap.app.fake.org/",
            "https://api.faunamap.app@fake.org/",
            "https://127.0.0.1/",
        ]:
            env.write_text("TOP_OBSERVATIONS_URL=" + invalid)
            self.assertIsNone(fm._endpoint(self.library))

    def test_week_shortlist_prioritises_named_species_and_uses_local_duplicate(self):
        matching = {"url": "kingfisher", "fauna": {"species_nl": "IJsvogel"}}
        cached = matching | {"_local": (self.library, "kingfisher.webp")}
        others = [{"url": str(i), "fauna": {"species": "Robin"}} for i in range(24)]
        with patch.object(fm, "_weekly", return_value=[*others, matching, cached]):
            groups = list(fm._week_pools(self.log, "Kies de ijsvogel uit week 1"))
        self.assertEqual(groups[0], [cached])
        self.assertEqual(list(map(len, groups)), [1, 8, 8])

    def test_web_photos_require_matching_species_and_media_licence(self):
        image = {
            "url": "https://static.inaturalist.org/photos/1/square.jpg",
            "license_code": "cc-by",
            "attribution": "Name",
            "original_dimensions": {"width": 1400, "height": 1200},
        }
        row = {
            "id": 1,
            "taxon": {"name": "Alcedo atthis"},
            "quality_grade": "research",
            "photos": [image],
        }
        results = [
            row | {"taxon": {"name": "Alcedo meninting"}},
            row | {"quality_grade": "needs_id"},
            row | {"photos": [image | {"license_code": "cc-by-nc"}]},
            row | {"photos": [image | {"url": "https://fake.org"}]},
            row,
        ]
        with patch.object(fm, "_get", return_value=json.dumps({"results": results})):
            photos = list(
                fm._naturalist({"scientific": "Alcedo atthis", "species": "Kingfisher"}, "photo")
            )
        self.assertEqual(len(photos), 1)
        self.assertIn("original.jpg", photos[0]["url"])
        self.assertEqual(photos[0]["author"], "Name")

    def test_quiz_reuses_one_photo_and_credits_the_active_audio_passage_once(self):
        (self.library / "bird.webp").write_bytes(picture())
        samples = np.zeros(12 * 24000, dtype="<i2")
        samples[9 * 24000 : 10 * 24000] = np.sin(np.arange(24000)) * 5000
        with wave.open(str(self.library / "bird.wav"), "wb") as stream:
            stream.setparams((1, 2, 24000, 0, "NONE", "not compressed"))
            stream.writeframes(samples.tobytes())

        def local(kind, *args):
            sound = kind == "audio"
            yield {
                "title": "Kingfisher",
                "author": "Recordist" if sound else "Photographer",
                "page": "https://example.test/record",
                "url": "https://example.test/record",
                "license": "CC BY 4.0",
                "license_url": "https://creativecommons.org/licenses/by/4.0/",
                "_note": "Call at 0:09",
                "_tags": "clean-background",
                "_local": (self.library, "bird.wav" if sound else "bird.webp"),
            }

        board = {
            "scenes": [
                {"id": i + 1, "scientific": "Alcedo atthis", "species_en": "Kingfisher"}
                for i in range(4)
            ]
        }
        save(self.root / "project.json", {"blueprint": {"format": fm.QUIZ}})
        with (
            patch.object(fm, "_local", local),
            patch.object(fm, "_naturalist", return_value=[]),
            patch.object(fm, "_remote", return_value=[]),
        ):
            options, _ = collect(self.log, board)
        with wave.open(str(self.root / "bird-call.wav"), "rb") as wav:
            self.assertEqual(wav.getframerate(), 24000)
            self.assertGreater(np.frombuffer(wav.readframes(24000), dtype="<i2").max(), 1000)
        self.assertEqual(len({item[0]["file"] for item in options}), 1)
        export(
            self.root,
            board,
            options,
            {"scenes": [{"choice": 1, "line": ""}] * 4, "caption": "Quiz", "hashtags": []},
        )
        text = (self.root / "post.txt").read_text(encoding="utf-8")
        self.assertEqual(text.count("Photographer"), 1)
        self.assertEqual(text.count("Recordist"), 1)

    def test_habitat_is_an_explicit_country_only_fallback(self):
        shot = {"scientific": "Alcedo atthis", "place": "Texel"}
        with (
            patch.object(fm, "_options", return_value=[]),
            patch.object(fm, "_landscape", return_value=["site"]) as site,
        ):
            with self.assertRaises(ValueError):
                fm._bird(self.log, {}, shot, "", 1)
            site.assert_not_called()
            self.assertEqual(fm._bird(self.log, {}, shot, "Netherlands", 2), ["site"])
            site.assert_called_once_with(self.log, {}, shot, "Netherlands", 2, habitat=True)
