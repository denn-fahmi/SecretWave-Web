"""Unit and integration tests for SecretWave Web."""

from __future__ import annotations

import base64
import io
import os
import sys
import unittest
import wave
import numpy as np

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app import _build_demo_wav, create_app
from core.crypto_engine import decrypt_message, encrypt_message
from core.wav_stego import embed_lsb, extract_lsb, inspect_wav


def make_wav_bytes(samples: np.ndarray, channels: int = 1, rate: int = 44100, sampwidth: int = 2) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(channels)
        wf.setsampwidth(sampwidth)
        wf.setframerate(rate)
        if sampwidth == 2:
            wf.writeframes(samples.astype("<i2").tobytes())
        else:
            wf.writeframes(samples.astype(np.uint8).tobytes())
    return buf.getvalue()


class TestCryptoEngine(unittest.TestCase):
    def test_xor_matches_proposal_simulation(self):
        # Proposal BAB III 3.5: plaintext FAHMI + key KUNCI -> [13, 20, 6, 14, 0]
        ct = encrypt_message("FAHMI", "KUNCI", mode="xor")
        self.assertEqual(list(ct), [0x0D, 0x14, 0x06, 0x0E, 0x00])
        pt, is_clean = decrypt_message(ct, "KUNCI", mode="xor")
        self.assertEqual(pt, "FAHMI")
        self.assertTrue(is_clean)

    def test_aes_roundtrip_and_wrong_password(self):
        secret = "Pesan rahasia UAS Kriptografi: nilai MSE & PSNR harus optimal!"
        ct = encrypt_message(secret, "PassKuat123!", mode="aes")
        pt, is_clean = decrypt_message(ct, "PassKuat123!", mode="aes")
        self.assertEqual(pt, secret)
        self.assertTrue(is_clean)

        with self.assertRaises(ValueError):
            decrypt_message(ct, "SalahPass", mode="aes")


class TestWavStego(unittest.TestCase):
    def test_embed_extract_mono_with_negative_samples(self):
        rng = np.random.default_rng(42)
        samples = rng.integers(-32768, 32767, size=4000, dtype=np.int16)
        wav_in = make_wav_bytes(samples, channels=1, rate=44100)

        payload = encrypt_message("FAHMI", "KUNCI", mode="xor")
        stego_wav, stats = embed_lsb(wav_in, payload)

        self.assertEqual(stats["channels"], 1)
        self.assertEqual(stats["payload_bytes"], 5)
        self.assertEqual(stats["embedded_bits"], 72)  # 32 header + 40 data
        self.assertLessEqual(stats["mse"], 1.0)
        self.assertGreater(stats["psnr_db"], 90.0)

        extracted, meta = extract_lsb(stego_wav)
        self.assertEqual(extracted, payload)
        self.assertEqual(meta["payload_bytes"], 5)
        pt, clean = decrypt_message(extracted, "KUNCI", mode="xor")
        self.assertEqual(pt, "FAHMI")
        self.assertTrue(clean)

    def test_embed_extract_stereo_aes(self):
        rng = np.random.default_rng(99)
        samples = rng.integers(-20000, 20000, size=20000, dtype=np.int16)
        wav_in = make_wav_bytes(samples, channels=2, rate=44100)

        info = inspect_wav(wav_in)
        self.assertEqual(info.channels, 2)
        self.assertEqual(info.capacity_bytes, (20000 - 32) // 8)

        secret = "Uji audio stereo 16-bit dengan UTF-8: α = 0,5 & Δ = ±1 🎵"
        ct = encrypt_message(secret, "kunciStereo", mode="aes")
        stego_wav, _stats = embed_lsb(wav_in, ct)

        extracted, _meta = extract_lsb(stego_wav)
        pt, clean = decrypt_message(extracted, "kunciStereo", mode="aes")
        self.assertEqual(pt, secret)
        self.assertTrue(clean)

    def test_reject_non_wav_and_8bit_wav(self):
        with self.assertRaises(ValueError):
            inspect_wav(b"ID3\x03\x00fake mp3 content")

        samples_8bit = np.array([128, 130, 120, 125] * 20, dtype=np.uint8)
        wav_8bit = make_wav_bytes(samples_8bit, channels=1, rate=22050, sampwidth=1)
        with self.assertRaises(ValueError):
            inspect_wav(wav_8bit)

    def test_reject_capacity_overflow(self):
        samples = np.zeros(100, dtype=np.int16)  # capacity = (100-32)//8 = 8 bytes
        wav_in = make_wav_bytes(samples)
        with self.assertRaises(ValueError):
            embed_lsb(wav_in, b"A" * 9)


class TestFlaskApp(unittest.TestCase):
    def setUp(self):
        self.app = create_app()
        self.client = self.app.test_client()

    def test_pages_render(self):
        for route in ("/", "/embed", "/extract"):
            resp = self.client.get(route)
            self.assertEqual(resp.status_code, 200)

    def test_sample_wav_and_end_to_end_api(self):
        sample_resp = self.client.get("/api/sample-wav")
        self.assertEqual(sample_resp.status_code, 200)
        demo_wav = sample_resp.data

        inspect_resp = self.client.post(
            "/api/inspect",
            data={"audio": (io.BytesIO(demo_wav), "demo.wav")},
            content_type="multipart/form-data",
        )
        self.assertEqual(inspect_resp.status_code, 200)
        inspect_json = inspect_resp.get_json()
        self.assertTrue(inspect_json["ok"])
        self.assertEqual(inspect_json["info"]["sample_rate"], 44100)

        embed_resp = self.client.post(
            "/api/embed",
            data={
                "audio": (io.BytesIO(demo_wav), "demo.wav"),
                "message": "Rahasia UAS Kriptografi 2026",
                "password": "my-secret-password",
                "mode": "aes",
            },
            content_type="multipart/form-data",
        )
        self.assertEqual(embed_resp.status_code, 200)
        embed_json = embed_resp.get_json()
        self.assertTrue(embed_json["ok"])
        self.assertGreater(embed_json["stats"]["psnr_db"], 90.0)

        stego_bytes = base64.b64decode(embed_json["stego_wav_b64"])

        extract_resp = self.client.post(
            "/api/extract",
            data={
                "audio": (io.BytesIO(stego_bytes), "demo_stego.wav"),
                "password": "my-secret-password",
                "mode": "aes",
            },
            content_type="multipart/form-data",
        )
        self.assertEqual(extract_resp.status_code, 200)
        extract_json = extract_resp.get_json()
        self.assertTrue(extract_json["ok"])
        self.assertEqual(extract_json["plaintext"], "Rahasia UAS Kriptografi 2026")

        bad_pw_resp = self.client.post(
            "/api/extract",
            data={
                "audio": (io.BytesIO(stego_bytes), "demo_stego.wav"),
                "password": "wrong-password",
                "mode": "aes",
            },
            content_type="multipart/form-data",
        )
        self.assertEqual(bad_pw_resp.status_code, 400)
        self.assertFalse(bad_pw_resp.get_json()["ok"])


if __name__ == "__main__":
    unittest.main()
