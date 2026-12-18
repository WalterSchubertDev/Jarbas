import os
import unittest
from unittest.mock import patch

import numpy as np
from scipy.io import wavfile

from gemini import ask
from voz import PRESETS, ROOT, render


class Tests(unittest.TestCase):
    def test_presets(self):
        rate, raw = wavfile.read(ROOT / "amostras/Original.wav")
        x = raw / 32767.
        results = []
        for name in PRESETS:
            y = render(x, rate, name)
            self.assertEqual(len(x), len(y))
            self.assertTrue(np.isfinite(y).all())
            self.assertLessEqual(abs(y).max(), 1)
            self.assertGreater(y.std(), .01)
            self.assertFalse(any(np.allclose(y, prev) for prev in results))
            results.append(y)
        np.testing.assert_allclose(x, render(x, rate, "Disco", 0), atol=1e-6)

    @patch.dict(os.environ, GEMINI_API_KEY="test")
    @patch("google.genai.models.Models.generate_content")
    def test_gemini(self, generate):
        generate.return_value.text = " Olá! "
        self.assertEqual(ask("Teste"), "Olá!")
        self.assertEqual(generate.call_args.kwargs["contents"], "Teste")
        self.assertEqual(ask(np.zeros((80000, 1))), "Olá!")
        data = generate.call_args.kwargs["contents"].inline_data
        self.assertEqual(data.mime_type, "audio/wav")
        self.assertEqual(data.data[:4], b"RIFF")

    @patch.dict(os.environ, GEMINI_API_KEY="")
    def test_no_key(self):
        with self.assertRaisesRegex(ValueError, "GEMINI_API_KEY"):
            ask("Olá")
