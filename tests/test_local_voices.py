"""Model selection, local synthesis and preview timings without fetching model files."""

import tempfile
import unittest
import wave
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from instarocket.storage import save
from instarocket.studio.workspace import settings
from instarocket.voice import demos, local, synthesis
from instarocket.voice.catalog import CHATTERBOX, VOICES, signature


def clip(path):
    with wave.open(str(path), "wb") as stream:
        stream.setparams((1, 2, 24000, 0, "NONE", ""))
        stream.writeframes(b"\x00\x01" * 3000)


class LocalVoiceTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.enterContext(patch.object(local, "VOX", root / "vox"))
        self.enterContext(patch.object(local, "CHATTER", root / "chatter"))
        self.enterContext(patch.object(demos, "DEMOS", root / "demos"))
        self.enterContext(patch.object(synthesis, "CACHE", root / "speech"))
        self.enterContext(
            patch.object(synthesis, "install", side_effect=AssertionError)
        )
        local.CHATTER.mkdir()
        (local.CHATTER / "conds.pt").write_bytes(b"conds")
        (local.VOX / "voices").mkdir(parents=True)
        self.ref = local.VOX / "voices" / "sophie.wav"
        clip(self.ref)
        demos.DEMOS.mkdir()

    def test_voice_settings_and_available_profiles(self):
        for name in VOICES:
            self.assertEqual(settings({"duration": 30, "voice": name})["voice"], name)
        options = demos.voice_options()
        self.assertEqual(
            {v["model"] for v in options}, {"Piper", "VoxCPM2", "Chatterbox"}
        )
        self.assertEqual(
            [v["label"] for v in options if v["model"] == "VoxCPM2"], ["Sophie"]
        )
        self.assertTrue(all(not v["demo"] and v["seconds"] is None for v in options))
        with self.assertRaisesRegex(ValueError, "Onbekende stem"):
            synthesis.speak("en_voxcpm2-../filename", "hello")

    def test_preferred_voices_come_first_per_model(self):
        clip(local.VOX / "voices" / "oliver.wav")
        first = {}
        for voice in demos.voice_options():
            first.setdefault(voice["model"], voice["label"])
        self.assertEqual(
            first, {"Piper": "Lessac", "VoxCPM2": "Oliver", "Chatterbox": "Standaard"}
        )

    def test_speaker_file_and_cache(self):
        def vox(ref, text, path):
            self.assertEqual(ref, self.ref)
            self.assertEqual(text, "Good morning!")
            clip(path)

        with patch.object(local, "voxcpm2", side_effect=vox) as run:
            first = synthesis.speak("en_voxcpm2-sophie", "Good morning!")
            self.assertEqual(
                first, synthesis.speak("en_voxcpm2-sophie", "Good  morning!")
            )
            run.assert_called_once()
            self.ref.unlink()
            with self.assertRaisesRegex(ValueError, "VoxCPM2"):
                synthesis.speak("en_voxcpm2-sophie", "Hello!")

    def test_chatterbox_batches_only_missing_lines_and_preserves_order(self):
        batches = []

        def generate(jobs):
            batches.append([text for text, path in jobs])
            for text, path in jobs:
                clip(path)

        with patch.object(local, "chatterbox", side_effect=generate):
            cached = synthesis.speak(CHATTERBOX, "Hello.")
            paths = synthesis._speak_many(CHATTERBOX, ["Hi.", "Hello.", "Hi.", "Bye!"])
        self.assertEqual(batches, [["Hello."], ["Hi.", "Bye!"]])
        self.assertEqual(paths[0], paths[2])
        self.assertEqual(paths[1], cached)
        self.assertNotEqual(paths[2], paths[3])

    def test_broken_worker_never_creates_cached_audio(self):
        with (
            patch.object(local, "chatterbox", side_effect=RuntimeError("unavailable")),
            self.assertRaisesRegex(RuntimeError, "unavailable"),
        ):
            synthesis.speak(CHATTERBOX, "Hello.")
        self.assertEqual(list(synthesis.CACHE.iterdir()), [])

    def test_vox_reports_synthesis_only(self):
        log = (
            b"0.20.836.769 I timings: prompt eval 0.95s + generation 8.46s "
            b"+ vocoder 2.21s = total 11.62s\n0.20.838.986 I wrote sample.wav"
        )
        self.assertEqual(local.vox_time(log), 11.62)
        self.assertIsNone(local.vox_time(b"model loaded in 12.30s"))

    def test_dutch_examples_replace_english_cache_for_both_engines(self):
        phrase = "Hallo daar, hoe kan ik helpen?"
        for key in (
            "nl_NL-pim-medium",
            "nl_BE-nathalie-medium",
            "nl_voxcpm2-daan",
            "nl_voxcpm2-lotte",
            "nl_voxcpm2-eva",
            "nl_voxcpm2-mila",
        ):
            self.assertEqual(demos.demo_text(key), phrase)
        key = "nl_voxcpm2-daan"
        clip(local.VOX / "voices" / "daan.wav")
        save(
            demos.DEMOS / f"{key}.json",
            {
                "text": "Hi there, how can I help?",
                "signature": signature(key),
                "demo": "old",
                "seconds": 9,
            },
        )
        self.assertEqual(demos.demo(key)["demo"], "")
        with patch.object(local, "voxcpm2", return_value=7.5) as vox:
            path = demos.DEMOS / "test.wav"
            demos.record(key, path)
            vox.assert_called_once_with(local.VOX / "voices" / "daan.wav", phrase, path)
        self.assertEqual(demos.demo_text(CHATTERBOX), "Hi there, how can I help?")

    def test_piper_demo_excludes_engine_loading_encoding_and_cache_hits(self):
        key = "en_GB-cori-high"
        voice = SimpleNamespace(
            config=SimpleNamespace(sample_rate=22050),
            synthesize=lambda text: [
                SimpleNamespace(audio_int16_bytes=b"\x10\x02" * 22050)
            ],
        )
        with (
            patch.object(demos, "engine", return_value=voice) as engine,
            patch.object(demos, "perf_counter", side_effect=[100.0, 100.32]),
            patch.object(demos, "run", return_value=b"mp3"),
        ):
            demos.prepare([key])
            demos.prepare([key])
            engine.assert_called_once_with(key)
        self.assertEqual(demos.demo(key)["seconds"], 0.32)
        self.assertTrue(demos.demo(key)["demo"].startswith("data:audio/mpeg;base64,"))
        save(demos.DEMOS / f"{key}.json", {"text": "old", "signature": signature(key)})
        self.assertIsNone(demos.demo(key)["seconds"])
