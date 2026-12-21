"""Symmetric message encryption (XOR Cipher and AES-256-GCM) for SecretWave Web."""

from __future__ import annotations

import os
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

PBKDF2_ITERATIONS = 100_000
AES_SALT_SIZE = 16
AES_NONCE_SIZE = 12


def _derive_aes_key(password: str, salt: bytes) -> bytes:
    """Derive a 256-bit AES key from a user password and salt using PBKDF2-SHA256."""
    kdf = PBKDF2HMAC(
        algorithm=hashes.SHA256(),
        length=32,
        salt=salt,
        iterations=PBKDF2_ITERATIONS,
    )
    return kdf.derive(password.encode("utf-8"))


def xor_transform(data: bytes, password: str) -> bytes:
    """Apply repeating-key XOR cipher to raw bytes."""
    if not password:
        raise ValueError("Password/kunci tidak boleh kosong.")
    key_bytes = password.encode("utf-8")
    key_len = len(key_bytes)
    return bytes(b ^ key_bytes[i % key_len] for i, b in enumerate(data))


def encrypt_message(plaintext: str, password: str, mode: str = "aes") -> bytes:
    """Encrypt plaintext string into ciphertext bytes using 'xor' or 'aes' mode."""
    if not plaintext:
        raise ValueError("Pesan teks tidak boleh kosong.")
    if not password:
        raise ValueError("Password/kunci tidak boleh kosong.")

    mode_norm = mode.strip().lower()
    raw = plaintext.encode("utf-8")

    if mode_norm == "xor":
        return xor_transform(raw, password)

    if mode_norm == "aes":
        salt = os.urandom(AES_SALT_SIZE)
        nonce = os.urandom(AES_NONCE_SIZE)
        key = _derive_aes_key(password, salt)
        ciphertext = AESGCM(key).encrypt(nonce, raw, None)
        return salt + nonce + ciphertext

    raise ValueError(f"Mode enkripsi '{mode}' tidak didukung. Gunakan 'xor' atau 'aes'.")


def decrypt_message(payload: bytes, password: str, mode: str = "aes") -> tuple[str, bool]:
    """Decrypt ciphertext bytes back into text.

    Returns:
        (decoded_text, is_clean_utf8): For AES, InvalidTag raises ValueError.
        For XOR, returns (text, False) when decoded bytes contain invalid UTF-8
        or control characters indicative of a mismatched key.
    """
    if not payload:
        raise ValueError("Data ciphertext kosong.")
    if not password:
        raise ValueError("Password/kunci tidak boleh kosong.")

    mode_norm = mode.strip().lower()

    if mode_norm == "xor":
        plain_bytes = xor_transform(payload, password)
        try:
            text = plain_bytes.decode("utf-8")
        except UnicodeDecodeError:
            return plain_bytes.decode("utf-8", errors="replace"), False

        # Control chars other than tab/newline/CR usually indicate wrong XOR key
        has_suspicious_ctrl = any(
            (ord(ch) < 32 and ch not in ("\n", "\r", "\t")) or ord(ch) == 127
            for ch in text
        )
        return text, not has_suspicious_ctrl

    if mode_norm == "aes":
        min_len = AES_SALT_SIZE + AES_NONCE_SIZE + 16  # 16-byte GCM tag
        if len(payload) < min_len:
            raise ValueError(
                "Ukuran payload terlalu pendek untuk format AES-256-GCM. "
                "Pastikan mode dekripsi sesuai dengan saat penyisipan."
            )
        salt = payload[:AES_SALT_SIZE]
        nonce = payload[AES_SALT_SIZE : AES_SALT_SIZE + AES_NONCE_SIZE]
        ct = payload[AES_SALT_SIZE + AES_NONCE_SIZE :]
        key = _derive_aes_key(password, salt)
        try:
            plain_bytes = AESGCM(key).decrypt(nonce, ct, None)
        except InvalidTag as exc:
            raise ValueError(
                "Dekripsi AES gagal: password salah, mode tidak cocok, atau data audio stego telah rusak."
            ) from exc

        try:
            return plain_bytes.decode("utf-8"), True
        except UnicodeDecodeError as exc:
            raise ValueError("Hasil dekripsi AES bukan teks UTF-8 yang valid.") from exc

    raise ValueError(f"Mode dekripsi '{mode}' tidak didukung. Gunakan 'xor' atau 'aes'.")
