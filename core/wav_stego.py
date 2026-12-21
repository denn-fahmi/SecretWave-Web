"""WAV 16-bit PCM Least Significant Bit (LSB) steganography & quality metrics."""

from __future__ import annotations

import io
import math
import struct
import wave
from dataclasses import dataclass
import numpy as np

HEADER_BITS = 32
PCM_16_MAX = 32767.0


@dataclass(frozen=True)
class WavInfo:
    """Metadata and capacity summary of a 16-bit PCM WAV file."""

    channels: int
    sample_width: int
    sample_rate: int
    num_frames: int
    total_samples: int
    duration_sec: float
    capacity_bits: int
    capacity_bytes: int

    def to_dict(self) -> dict:
        return {
            "channels": self.channels,
            "channel_label": "Mono" if self.channels == 1 else ("Stereo" if self.channels == 2 else f"{self.channels} Kanal"),
            "sample_width_bits": self.sample_width * 8,
            "sample_rate": self.sample_rate,
            "num_frames": self.num_frames,
            "total_samples": self.total_samples,
            "duration_sec": round(self.duration_sec, 3),
            "capacity_bits": self.capacity_bits,
            "capacity_bytes": self.capacity_bytes,
        }


def _read_wav_16bit(wav_bytes: bytes) -> tuple[WavInfo, np.ndarray]:
    """Validate and decode a 16-bit uncompressed PCM WAV byte buffer."""
    if not wav_bytes:
        raise ValueError("File audio kosong.")

    try:
        with wave.open(io.BytesIO(wav_bytes), "rb") as wf:
            channels = wf.getnchannels()
            sampwidth = wf.getsampwidth()
            framerate = wf.getframerate()
            nframes = wf.getnframes()
            comptype = wf.getcomptype()
            raw_frames = wf.readframes(nframes)
    except (wave.Error, EOFError) as exc:
        raise ValueError(
            "File tidak valid atau bukan format WAV PCM (lossless). "
            "Format lossy seperti MP3/AAC/OGG tidak didukung karena merusak bit LSB."
        ) from exc

    if comptype != "NONE":
        raise ValueError(
            f"Kompresi WAV '{comptype}' tidak didukung. Gunakan WAV PCM uncompressed."
        )
    if sampwidth != 2:
        raise ValueError(
            f"Kedalaman bit audio adalah {sampwidth * 8}-bit. "
            "Sistem hanya mendukung WAV PCM 16-bit."
        )
    if nframes <= 0 or framerate <= 0:
        raise ValueError("File WAV tidak memiliki sampel audio yang valid.")

    samples = np.frombuffer(raw_frames, dtype="<i2").copy()
    total_samples = int(samples.size)
    capacity_bits = max(0, total_samples - HEADER_BITS)
    capacity_bytes = capacity_bits // 8
    duration_sec = nframes / float(framerate)

    info = WavInfo(
        channels=channels,
        sample_width=sampwidth,
        sample_rate=framerate,
        num_frames=nframes,
        total_samples=total_samples,
        duration_sec=duration_sec,
        capacity_bits=capacity_bits,
        capacity_bytes=capacity_bytes,
    )
    return info, samples


def inspect_wav(wav_bytes: bytes) -> WavInfo:
    """Return WAV 16-bit metadata and embedding capacity."""
    info, _ = _read_wav_16bit(wav_bytes)
    return info


def _write_wav_16bit(info: WavInfo, samples: np.ndarray) -> bytes:
    """Encode 16-bit int samples back into a clean standard WAV container."""
    out = io.BytesIO()
    with wave.open(out, "wb") as wf:
        wf.setnchannels(info.channels)
        wf.setsampwidth(info.sample_width)
        wf.setframerate(info.sample_rate)
        wf.setcomptype("NONE", "not compressed")
        wf.writeframes(samples.astype("<i2", copy=False).tobytes())
    return out.getvalue()


def compute_audio_quality(orig_samples: np.ndarray, stego_samples: np.ndarray) -> dict:
    """Compute MSE, PSNR (dB, MAX=32767), and modified sample count."""
    diff = orig_samples.astype(np.float64) - stego_samples.astype(np.float64)
    mse = float(np.mean(diff * diff))
    modified_samples = int(np.count_nonzero(diff))

    if mse == 0.0:
        psnr = None
        psnr_display = "∞ (Identik)"
    else:
        psnr = float(10.0 * math.log10((PCM_16_MAX ** 2) / mse))
        psnr_display = f"{psnr:.2f} dB"

    return {
        "mse": round(mse, 8),
        "psnr_db": round(psnr, 4) if psnr is not None else None,
        "psnr_display": psnr_display,
        "modified_samples": modified_samples,
        "total_samples": int(orig_samples.size),
    }


def embed_lsb(wav_bytes: bytes, payload_bytes: bytes) -> tuple[bytes, dict]:
    """Embed a 32-bit length header + payload bytes into 16-bit WAV LSBs.

    Formula per sample: stego = (sample & ~1) | bit
    """
    info, orig_samples = _read_wav_16bit(wav_bytes)
    if not payload_bytes:
        raise ValueError("Payload pesan kosong.")

    if len(payload_bytes) > info.capacity_bytes:
        raise ValueError(
            f"Ukuran payload ({len(payload_bytes)} byte) melebihi kapasitas audio "
            f"({info.capacity_bytes} byte). Gunakan file WAV yang lebih panjang atau pesan lebih pendek."
        )

    header = struct.pack(">I", len(payload_bytes))
    full_bytes = header + payload_bytes
    bits = np.unpackbits(np.frombuffer(full_bytes, dtype=np.uint8), bitorder="big")
    total_bits = int(bits.size)

    stego_samples = orig_samples.copy()
    mask_clear_lsb = np.int16(-2)  # ~1 in signed 16-bit two's complement
    stego_samples[:total_bits] = (stego_samples[:total_bits] & mask_clear_lsb) | bits.astype(np.int16)

    stego_wav_bytes = _write_wav_16bit(info, stego_samples)
    quality = compute_audio_quality(orig_samples, stego_samples)
    stats = {
        **info.to_dict(),
        **quality,
        "payload_bytes": len(payload_bytes),
        "embedded_bits": total_bits,
    }
    return stego_wav_bytes, stats


def extract_lsb(wav_bytes: bytes) -> tuple[bytes, dict]:
    """Extract 32-bit length header and payload bytes from 16-bit WAV LSBs."""
    info, samples = _read_wav_16bit(wav_bytes)
    if info.total_samples < HEADER_BITS:
        raise ValueError("File WAV terlalu pendek untuk menampung header 32-bit.")

    header_bits = (samples[:HEADER_BITS] & 1).astype(np.uint8)
    header_bytes = np.packbits(header_bits, bitorder="big").tobytes()
    payload_len = struct.unpack(">I", header_bytes)[0]

    if payload_len == 0 or payload_len > info.capacity_bytes:
        raise ValueError(
            "Header panjang pesan tidak valid. Kemungkinan file WAV ini tidak berisi pesan rahasia, "
            "atau file pernah mengalami kompresi/penyuntingan."
        )

    total_bits = HEADER_BITS + payload_len * 8
    payload_bits = (samples[HEADER_BITS:total_bits] & 1).astype(np.uint8)
    payload_bytes = np.packbits(payload_bits, bitorder="big").tobytes()

    meta = {
        **info.to_dict(),
        "payload_bytes": int(payload_len),
        "extracted_bits": int(total_bits),
    }
    return payload_bytes, meta
