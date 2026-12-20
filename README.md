# SecretWave Web

Aplikasi web lokal untuk menyembunyikan pesan teks rahasia ke dalam file audio **WAV 16-bit PCM** menggunakan metode steganografi **Least Significant Bit (LSB)** yang dikombinasikan dengan enkripsi berbasis password (**AES-256-GCM** dan **XOR Cipher**).

## Fitur Utama
- **Embed Message:** Validasi WAV 16-bit lossless, perhitungan kapasitas otomatis, enkripsi pesan (AES-256-GCM / XOR), penyisipan header panjang 32-bit + payload bit ke LSB sampel audio, evaluasi kualitas (**MSE** & **PSNR**), pemutar audio perbandingan, dan unduh file WAV stego.
- **Extract Message:** Pembacaan 32-bit header panjang pesan, ekstraksi LSB, dan dekripsi sesuai password pengguna.
- **Sample WAV Generator:** Tautan unduh file `sample_demo_5s_mono.wav` langsung dari Dashboard untuk pengujian cepat.

## Cara Menjalankan
```bash
cd secretwave_web
pip install -r requirements.txt
python app.py
```
Buka browser ke `http://127.0.0.1:5000`.

## Menjalankan Unit Test
```bash
python -m unittest discover -s tests -v
```
