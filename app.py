"""Flask web application for SecretWave Web (WAV 16-bit LSB + XOR/AES)."""

from __future__ import annotations

import base64
import io
import math
import os
import wave
import numpy as np
from flask import Flask, jsonify, render_template, request, send_file
from werkzeug.exceptions import RequestEntityTooLarge
from werkzeug.utils import secure_filename

from core.crypto_engine import decrypt_message, encrypt_message
from core.wav_stego import embed_lsb, extract_lsb, inspect_wav


def _build_demo_wav(duration_sec: float = 5.0, sample_rate: int = 44100) -> bytes:
    """Generate a pleasant 16-bit mono chord WAV sample for testing/demo."""
    t = np.linspace(0.0, duration_sec, int(sample_rate * duration_sec), endpoint=False)
    # Soft C-major ambient chord with gentle fade in/out
    signal = (
        0.35 * np.sin(2.0 * math.pi * 261.63 * t)
        + 0.25 * np.sin(2.0 * math.pi * 329.63 * t)
        + 0.20 * np.sin(2.0 * math.pi * 392.00 * t)
    )
    fade_samples = min(int(0.15 * sample_rate), signal.size // 4)
    if fade_samples > 0:
        fade_in = np.linspace(0.0, 1.0, fade_samples)
        fade_out = np.linspace(1.0, 0.0, fade_samples)
        signal[:fade_samples] *= fade_in
        signal[-fade_samples:] *= fade_out

    pcm = np.clip(signal * 16000.0, -32767, 32767).astype("<i2")
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm.tobytes())
    return buf.getvalue()


def create_app() -> Flask:
    # static_folder dipakai saat lokal; di Vercel file di public/ disajikan langsung oleh CDN
    app = Flask(__name__, static_folder="public/static", static_url_path="/static")
    app.config["MAX_CONTENT_LENGTH"] = 3 * 1024 * 1024  # 3 MB (batas body 4.5 MB di Vercel, hasil stego dikirim base64 +33%)

    @app.errorhandler(RequestEntityTooLarge)
    def handle_large_file(_err):
        return jsonify({"ok": False, "error": "Ukuran file melebihi batas maksimal 3 MB."}), 413

    @app.get("/")
    def index():
        return render_template("index.html", active_page="home")

    @app.get("/embed")
    def embed_page():
        return render_template("embed.html", active_page="embed")

    @app.get("/extract")
    def extract_page():
        return render_template("extract.html", active_page="extract")

    @app.get("/api/sample-wav")
    def download_sample_wav():
        demo_bytes = _build_demo_wav(duration_sec=5.0, sample_rate=44100)
        return send_file(
            io.BytesIO(demo_bytes),
            mimetype="audio/wav",
            as_attachment=True,
            download_name="sample_demo_5s_mono.wav",
        )

    @app.post("/api/inspect")
    def api_inspect():
        uploaded = request.files.get("audio")
        if not uploaded or not uploaded.filename:
            return jsonify({"ok": False, "error": "Silakan pilih file WAV terlebih dahulu."}), 400

        try:
            wav_bytes = uploaded.read()
            info = inspect_wav(wav_bytes)
            return jsonify({"ok": True, "filename": secure_filename(uploaded.filename), "info": info.to_dict()})
        except ValueError as exc:
            return jsonify({"ok": False, "error": str(exc)}), 400

    @app.post("/api/embed")
    def api_embed():
        uploaded = request.files.get("audio")
        message = request.form.get("message", "")
        password = request.form.get("password", "")
        mode = request.form.get("mode", "aes")

        if not uploaded or not uploaded.filename:
            return jsonify({"ok": False, "error": "File audio WAV penampung wajib diunggah."}), 400

        try:
            wav_bytes = uploaded.read()
            ciphertext = encrypt_message(message, password, mode=mode)
            stego_wav, stats = embed_lsb(wav_bytes, ciphertext)
        except ValueError as exc:
            return jsonify({"ok": False, "error": str(exc)}), 400

        base_name = os.path.splitext(secure_filename(uploaded.filename))[0] or "audio"
        out_filename = f"{base_name}_stego.wav"
        stego_b64 = base64.b64encode(stego_wav).decode("ascii")

        return jsonify({
            "ok": True,
            "filename": out_filename,
            "mode": mode.lower(),
            "stats": stats,
            "stego_wav_b64": stego_b64,
        })

    @app.post("/api/extract")
    def api_extract():
        uploaded = request.files.get("audio")
        password = request.form.get("password", "")
        mode = request.form.get("mode", "aes")

        if not uploaded or not uploaded.filename:
            return jsonify({"ok": False, "error": "File audio WAV stego wajib diunggah."}), 400

        try:
            wav_bytes = uploaded.read()
            payload_bytes, meta = extract_lsb(wav_bytes)
            plaintext, is_clean = decrypt_message(payload_bytes, password, mode=mode)
        except ValueError as exc:
            return jsonify({"ok": False, "error": str(exc)}), 400

        warning = None
        if not is_clean:
            warning = (
                "Hasil dekripsi XOR mengandung karakter kontrol/UTF-8 tidak valid. "
                "Kemungkinan password atau mode dekripsi tidak sesuai."
            )

        return jsonify({
            "ok": True,
            "mode": mode.lower(),
            "plaintext": plaintext,
            "is_clean": is_clean,
            "warning": warning,
            "meta": meta,
        })

    return app


app = create_app()

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True)
