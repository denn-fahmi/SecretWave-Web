(() => {
  // Password show/hide toggles
  document.querySelectorAll(".pw-toggle").forEach((btn) => {
    btn.addEventListener("click", () => {
      const target = document.getElementById(btn.dataset.target);
      if (!target) return;
      const isHidden = target.type === "password";
      target.type = isHidden ? "text" : "password";
      btn.textContent = isHidden ? "Sembunyi" : "Lihat";
    });
  });

  // Dashboard Capacity Calculator
  const calcDuration = document.getElementById("calcDuration");
  const calcRate = document.getElementById("calcRate");
  const calcChannels = document.getElementById("calcChannels");
  const calcOutput = document.getElementById("calcOutput");
  const calcBits = document.getElementById("calcBits");

  function updateCalculator() {
    if (!calcDuration || !calcRate || !calcChannels) return;
    const dur = Math.max(0, Number(calcDuration.value) || 0);
    const rate = Number(calcRate.value) || 44100;
    const ch = Number(calcChannels.value) || 1;
    const totalSamples = Math.floor(dur * rate * ch);
    const availBits = Math.max(0, totalSamples - 32);
    const availBytes = Math.floor(availBits / 8);
    const kb = (availBytes / 1024).toFixed(1);
    calcOutput.textContent = `${availBytes.toLocaleString("id-ID")} byte (≈ ${kb} KB)`;
    calcBits.textContent = `${availBits.toLocaleString("id-ID")} bit tersedia (dikurangi 32 bit header)`;
  }

  if (calcDuration) {
    [calcDuration, calcRate, calcChannels].forEach((el) =>
      el.addEventListener("input", updateCalculator)
    );
    updateCalculator();
  }

  // Helper to wire drag-and-drop on a dropzone
  function wireDropzone(dropzoneId, inputId, fileNameId, onFileChosen) {
    const dz = document.getElementById(dropzoneId);
    const input = document.getElementById(inputId);
    const label = document.getElementById(fileNameId);
    if (!dz || !input) return;

    dz.addEventListener("dragover", (e) => {
      e.preventDefault();
      dz.classList.add("dragover");
    });
    dz.addEventListener("dragleave", () => dz.classList.remove("dragover"));
    dz.addEventListener("drop", (e) => {
      e.preventDefault();
      dz.classList.remove("dragover");
      if (e.dataTransfer.files && e.dataTransfer.files.length > 0) {
        input.files = e.dataTransfer.files;
        handleChange();
      }
    });
    input.addEventListener("change", handleChange);

    function handleChange() {
      const file = input.files && input.files[0];
      if (!file) return;
      label.textContent = `${file.name} (${(file.size / 1024).toFixed(1)} KB)`;
      onFileChosen(file);
    }
  }

  function showAlert(el, msg, type = "error") {
    el.textContent = msg;
    el.className = `alert alert-${type}`;
    el.classList.remove("hidden");
  }

  function hideEl(el) {
    if (el) el.classList.add("hidden");
  }

  function b64ToBlob(b64, contentType) {
    const binStr = atob(b64);
    const len = binStr.length;
    const bytes = new Uint8Array(len);
    for (let i = 0; i < len; i++) {
      bytes[i] = binStr.charCodeAt(i);
    }
    return new Blob([bytes], { type: contentType });
  }

  // --- EMBED PAGE ---
  const embedForm = document.getElementById("embedForm");
  if (embedForm) {
    const embedInput = document.getElementById("embedAudioInput");
    const embedWavInfo = document.getElementById("embedWavInfo");
    const embedErr = document.getElementById("embedError");
    const embedMsg = document.getElementById("embedMessage");
    const msgByteCount = document.getElementById("msgByteCount");
    const embedBtn = document.getElementById("embedSubmitBtn");
    const embedEmpty = document.getElementById("embedEmptyState");
    const embedResult = document.getElementById("embedResultPanel");
    const origAudioPreview = document.getElementById("origAudioPreview");
    const stegoAudioPreview = document.getElementById("stegoAudioPreview");
    const downloadBtn = document.getElementById("downloadStegoBtn");

    let origUrl = null;
    let stegoUrl = null;
    let currentCapacityBytes = null;

    function updateByteCounter() {
      const bytesLen = new TextEncoder().encode(embedMsg.value).length;
      if (currentCapacityBytes !== null) {
        msgByteCount.textContent = `${bytesLen.toLocaleString("id-ID")} / maks ${currentCapacityBytes.toLocaleString("id-ID")} byte`;
      } else {
        msgByteCount.textContent = `${bytesLen.toLocaleString("id-ID")} byte UTF-8`;
      }
    }

    embedMsg.addEventListener("input", updateByteCounter);

    wireDropzone("embedDropzone", "embedAudioInput", "embedFileName", async (file) => {
      hideEl(embedErr);
      if (origUrl) URL.revokeObjectURL(origUrl);
      origUrl = URL.createObjectURL(file);
      origAudioPreview.src = origUrl;

      const fd = new FormData();
      fd.append("audio", file);
      try {
        const res = await fetch("/api/inspect", { method: "POST", body: fd });
        const data = await res.json();
        if (!data.ok) {
          hideEl(embedWavInfo);
          currentCapacityBytes = null;
          updateByteCounter();
          showAlert(embedErr, data.error, "error");
          return;
        }
        const info = data.info;
        currentCapacityBytes = info.capacity_bytes;
        document.getElementById("infoRate").textContent = `${info.sample_rate.toLocaleString("id-ID")} Hz`;
        document.getElementById("infoChannels").textContent = info.channel_label;
        document.getElementById("infoDuration").textContent = `${info.duration_sec} dtk`;
        document.getElementById("infoCapacity").textContent = `${info.capacity_bytes.toLocaleString("id-ID")} byte`;
        embedWavInfo.classList.remove("hidden");
        updateByteCounter();
      } catch (_err) {
        showAlert(embedErr, "Gagal membaca metadata file WAV.", "error");
      }
    });

    embedForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      hideEl(embedErr);

      if (!embedInput.files || !embedInput.files[0]) {
        showAlert(embedErr, "Pilih file WAV 16-bit terlebih dahulu.", "error");
        return;
      }

      embedBtn.disabled = true;
      embedBtn.textContent = "Memproses Enkripsi & Penyisipan...";

      try {
        const fd = new FormData(embedForm);
        const res = await fetch("/api/embed", { method: "POST", body: fd });
        const data = await res.json();
        if (!data.ok) {
          showAlert(embedErr, data.error, "error");
          return;
        }

        const st = data.stats;
        document.getElementById("resMse").textContent = st.mse.toFixed(6);
        document.getElementById("resPsnr").textContent = st.psnr_display;
        document.getElementById("resModified").textContent =
          `${st.modified_samples.toLocaleString("id-ID")} / ${st.total_samples.toLocaleString("id-ID")}`;
        document.getElementById("resBits").textContent =
          `${st.embedded_bits.toLocaleString("id-ID")} bit (${st.payload_bytes.toLocaleString("id-ID")} B ciphertext)`;

        const stegoBlob = b64ToBlob(data.stego_wav_b64, "audio/wav");
        if (stegoUrl) URL.revokeObjectURL(stegoUrl);
        stegoUrl = URL.createObjectURL(stegoBlob);
        stegoAudioPreview.src = stegoUrl;
        downloadBtn.href = stegoUrl;
        downloadBtn.download = data.filename;

        embedEmpty.classList.add("hidden");
        embedResult.classList.remove("hidden");
      } catch (_err) {
        showAlert(embedErr, "Terjadi kesalahan koneksi saat memproses penyisipan.", "error");
      } finally {
        embedBtn.disabled = false;
        embedBtn.textContent = "Enkripsi & Sisipkan ke Audio WAV";
      }
    });
  }

  // --- EXTRACT PAGE ---
  const extractForm = document.getElementById("extractForm");
  if (extractForm) {
    const extractInput = document.getElementById("extractAudioInput");
    const extractWavInfo = document.getElementById("extractWavInfo");
    const extractErr = document.getElementById("extractError");
    const extractBtn = document.getElementById("extractSubmitBtn");
    const extractEmpty = document.getElementById("extractEmptyState");
    const extractResult = document.getElementById("extractResultPanel");
    const statusBanner = document.getElementById("extractStatusBanner");
    const plaintextBox = document.getElementById("extractedPlaintext");
    const copyBtn = document.getElementById("copyPlaintextBtn");

    wireDropzone("extractDropzone", "extractAudioInput", "extractFileName", async (file) => {
      hideEl(extractErr);
      const fd = new FormData();
      fd.append("audio", file);
      try {
        const res = await fetch("/api/inspect", { method: "POST", body: fd });
        const data = await res.json();
        if (!data.ok) {
          hideEl(extractWavInfo);
          showAlert(extractErr, data.error, "error");
          return;
        }
        const info = data.info;
        document.getElementById("extRate").textContent = `${info.sample_rate.toLocaleString("id-ID")} Hz`;
        document.getElementById("extChannels").textContent = info.channel_label;
        document.getElementById("extDuration").textContent = `${info.duration_sec} dtk`;
        document.getElementById("extSamples").textContent = info.total_samples.toLocaleString("id-ID");
        extractWavInfo.classList.remove("hidden");
      } catch (_err) {
        showAlert(extractErr, "Gagal membaca metadata file WAV.", "error");
      }
    });

    extractForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      hideEl(extractErr);

      if (!extractInput.files || !extractInput.files[0]) {
        showAlert(extractErr, "Pilih file WAV stego terlebih dahulu.", "error");
        return;
      }

      extractBtn.disabled = true;
      extractBtn.textContent = "Mengekstrak & Mendekripsi...";

      try {
        const fd = new FormData(extractForm);
        const res = await fetch("/api/extract", { method: "POST", body: fd });
        const data = await res.json();
        if (!data.ok) {
          extractResult.classList.add("hidden");
          extractEmpty.classList.remove("hidden");
          showAlert(extractErr, data.error, "error");
          return;
        }

        document.getElementById("extPayloadBytes").textContent = `${data.meta.payload_bytes.toLocaleString("id-ID")} byte`;
        document.getElementById("extTotalBits").textContent = `${data.meta.extracted_bits.toLocaleString("id-ID")} bit`;
        plaintextBox.value = data.plaintext;

        if (data.warning) {
          showAlert(statusBanner, data.warning, "warn");
        } else {
          showAlert(statusBanner, "Pesan rahasia berhasil diekstrak dan didekripsi!", "success");
        }

        extractEmpty.classList.add("hidden");
        extractResult.classList.remove("hidden");
      } catch (_err) {
        showAlert(extractErr, "Terjadi kesalahan koneksi saat mengekstrak pesan.", "error");
      } finally {
        extractBtn.disabled = false;
        extractBtn.textContent = "Ekstrak & Dekripsi Pesan";
      }
    });

    if (copyBtn) {
      copyBtn.addEventListener("click", async () => {
        if (!plaintextBox.value) return;
        await navigator.clipboard.writeText(plaintextBox.value);
        const orig = copyBtn.textContent;
        copyBtn.textContent = "Tersalin!";
        setTimeout(() => (copyBtn.textContent = orig), 1500);
      });
    }
  }
})();
