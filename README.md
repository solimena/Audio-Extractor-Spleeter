# 🎶 Audio Extractor and Separator for Karaoke and Personal Use

A Python-based tool to extract and process audio from videos or music files, powered by **Spleeter** for advanced vocal and instrumental separation. Ideal for creating karaoke tracks or isolating individual stems for personal use. The tool supports YouTube, direct URLs, and local files, with a user-friendly GUI or direct Python scripting.

---

## ✨ Features

1. **Input options**: YouTube URLs, direct audio/video URLs, or uploaded local files (audio such as `.wav .mp3 .m4a .flac .ogg .aiff`, video such as `.mp4 .mov .mkv .webm`). Everything is converted to 44.1 kHz stereo WAV first.

2. **Separation with [Demucs](https://github.com/facebookresearch/demucs)** (htdemucs):
   - **2 stems**: vocals + backing track (default)
   - **4 stems**: vocals, drums, bass, other
   - **6 stems**: vocals, drums, bass, guitar, piano, other
3. **Output**: WAV, or MP3 (44.1 kHz, 192 kbps). One folder per song, bundled in a ZIP.
4. **Modern interface**: three clear steps, a progress bar, audio previews of every stem and a one-click ZIP download. Available in **English, Italian, German, French, Spanish, Portuguese, Chinese (Simplified) and Arabic (right to left)**. It starts in your browser language, or in English if that language is not available (to add another language, add one block of texts in `audio_extractor_ui.py`; a test checks that none is missing), with a **dark** (default) or **light** theme, both switchable from the top of the interface.
5. **Tested**: the processing logic (`audio_extractor.py`) and the interface logic (`audio_extractor_ui.py`) are covered by an automated test suite.

> Spleeter was replaced by Demucs: Spleeter is no longer maintained and its TensorFlow/NumPy requirements break on current Colab. A GPU runtime (Colab: *Runtime > Change runtime type*) is much faster; CPU works too.

---

## 🛠️ How to use

### 1. Google Colab
1. Open `Audio_Extractor_and_Spleeter.ipynb` in [Colab](https://colab.research.google.com/github/solimena/Audio-Extractor-Spleeter/blob/main/Audio_Extractor_and_Spleeter.ipynb).
2. Run the setup cell, then the interface cell. The language is picked from your browser. To force one, or to start in the light theme, change `default_lang="it"` (also `en`, `de`, `fr`, `es`, `pt`, `zh`, `ar`) / `default_theme="light"` in the second cell.
3. Choose link or file, the number of stems and the format, then press **Separate audio** and listen to the previews.
4. Press **Download ZIP**.

### 2. In your own Python code
```python
import audio_extractor as ae

zip_path = ae.run_pipeline("https://youtu.be/...", stems=4, as_mp3=False,
                           work_dir="work", zip_dir=".")
```
Building blocks: `prepare_input()`, `separate_audio()`, `convert_to_mp3()`, `create_zip()`.
Requires `ffmpeg` on the PATH and `pip install yt-dlp "demucs>=4.1.0"`.

### 3. Run the tests
```bash
pip install -r requirements-dev.txt
python -m pytest
```
Demucs and yt-dlp are faked in the tests, so they run in seconds without a GPU or internet. Tests that need `ffmpeg` are skipped if it is not installed.

---

## 🧠 How it works

Demucs (Hybrid Transformer Demucs) works on both the waveform and the spectrogram and predicts each stem. Details: [Demucs](https://github.com/facebookresearch/demucs).

---

## ⚖️ Legal Disclaimer

- This project is intended for **personal use only**.
- Ensure compliance with copyright laws and terms of service when processing media.
- Do not distribute or share processed files from copyrighted materials without proper permissions.
- Users are responsible for any legal issues arising from misuse of this tool.

---

## 📦 Dependencies

1. **[Demucs](https://github.com/facebookresearch/demucs)** (MIT): audio separation.
2. **[yt-dlp](https://github.com/yt-dlp/yt-dlp)** (Unlicense): downloads from YouTube. Keep it updated, YouTube changes often.
3. **[FFmpeg](https://ffmpeg.org/)** (GPL or LGPL): audio and video conversion, installed separately (already on Colab).

> The repository does not bundle FFmpeg binaries.

---

## 🛡️ License

This project is licensed under the **MIT License**. See the [LICENSE](LICENSE) file for more details.

> The use of third-party tools like FFmpeg is subject to their respective licenses. Ensure compliance when using or distributing your project.

---

## 📧 Contact

If you have questions or suggestions, feel free to reach out:
- **Email**: riccardo.solimena@gmail.com
- **GitHub Issues**: [Submit an issue](https://github.com/solimena/audio-extractor-separator/issues)
