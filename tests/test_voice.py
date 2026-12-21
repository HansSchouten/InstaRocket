"""Speech cache tests use no model, Codex or network."""

import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from instarocket.voice.synthesis import script, speak


class VoiceTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.enterContext(patch("instarocket.voice.synthesis.CACHE", self.root / "speech"))
        self.enterContext(patch("instarocket.voice.synthesis.install", side_effect=AssertionError))

    def test_synthesis_reuses_text_per_voice(self):
        def generate(text, file):
            file.setparams((1, 2, 22050, 0, "NONE", ""))
            file.writeframes(b"\x20\x01" * 3000)

        with patch("instarocket.voice.synthesis.engine") as engine:
            engine.return_value.synthesize_wav.side_effect = generate
            first = speak("nl_NL-pim-medium", "Daar is de vogel.")
            self.assertEqual(first, speak("nl_NL-pim-medium", "Daar  is de vogel.  "))
            self.assertNotEqual(first, speak("nl_BE-nathalie-medium", "Daar is de vogel."))
            self.assertNotEqual(first, speak("nl_NL-pim-medium", "Kijk, daar is de vogel!"))
            self.assertEqual(engine.return_value.synthesize_wav.call_count, 3)
            with self.assertRaises(ValueError):
                speak("../test", "x")

    def test_cache_survives_reopen_and_ignores_voice_change(self):
        studio = SimpleNamespace(
            base=self.root, project={"model": "gpt-6.3-astra", "prompt": "Vogelen"}
        )
        draft = {
            "voice": "nl_NL-pim-medium",
            "scenes": [
                {"title": "De zon", "line": "Vroege ochtend", "frames": 90},
                {"title": "De vogel", "line": "Kijk omhoog", "frames": 150},
            ],
        }

        def ask(log, prompt, schema):
            self.assertIn("Vogelen", prompt)
            self.assertIn("als gids", prompt)
            log.usage({"input_tokens": 110, "output_tokens": 10})
            return {"lines": ["Het is nog vroeg.", "Kijk eens naar de hoogste tak."]}

        with patch("instarocket.generation.codex.ask", side_effect=ask) as model:
            first = script(studio, draft, "als gids", lambda *_: None)
            draft["voice"] = "nl_BE-nathalie-medium"
            second = script(studio, draft, "als gids", lambda *_: None)
            model.assert_called_once()
            self.assertEqual(first["tokens"], 120)
            self.assertEqual(first["lines"], second["lines"])
            self.assertEqual(second["tokens"], 0)
            self.assertTrue(second["cached"])
            script(studio, draft, "als gids", lambda *_: None, again=True)
            self.assertEqual(model.call_count, 2)
