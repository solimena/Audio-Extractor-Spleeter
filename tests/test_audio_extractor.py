import json
import math
import shutil
import struct
import subprocess
import sys
import wave
import zipfile
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import audio_extractor as ae  # noqa: E402

HAS_FFMPEG = shutil.which("ffmpeg") is not None
needs_ffmpeg = pytest.mark.skipif(not HAS_FFMPEG, reason="ffmpeg not installed")


# --------------------------------------------------------------------------
# Helpers / fakes
# --------------------------------------------------------------------------

def make_wav(path: Path, seconds: float = 0.3, rate: int = 8000) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        n = int(seconds * rate)
        w.writeframes(b"".join(
            struct.pack("<h", int(8000 * math.sin(2 * math.pi * 440 * i / rate)))
            for i in range(n)
        ))
    return path


def ok(stdout="", stderr=""):
    return SimpleNamespace(returncode=0, stdout=stdout, stderr=stderr)


def fail(stderr="boom", code=1):
    return SimpleNamespace(returncode=code, stdout="", stderr=stderr)


class FakeRunner:
    """Stands in for subprocess.run: fakes yt-dlp and Demucs, runs real ffmpeg."""

    def __init__(self, demucs_fails=False, skip_stems=()):
        self.calls = []
        self.demucs_fails = demucs_fails
        self.skip_stems = set(skip_stems)

    def __call__(self, cmd, **kwargs):
        self.calls.append(cmd)
        assert isinstance(cmd, list), "commands must never go through a shell string"
        assert not kwargs.get("shell")
        if cmd[0] == "yt-dlp":
            template = cmd[cmd.index("-o") + 1]
            make_wav(Path(template.replace("%(title).100s", "My_Song").replace("%(ext)s", "wav")))
            return ok()
        if "demucs" in cmd:
            if self.demucs_fails:
                return fail("CUDA out of memory")
            model = cmd[cmd.index("-n") + 1]
            out = Path(cmd[cmd.index("-o") + 1])
            track = Path(cmd[-1]).stem
            two = any(a.startswith("--two-stems") for a in cmd)
            if two:
                names = ["vocals", "no_vocals"]
            elif model == "htdemucs_6s":
                names = ["vocals", "drums", "bass", "guitar", "piano", "other"]
            else:
                names = ["vocals", "drums", "bass", "other"]
            for n in names:
                if n not in self.skip_stems:
                    make_wav(out / model / track / f"{n}.wav")
            return ok()
        return subprocess.run(cmd, **kwargs)  # real ffmpeg


# --------------------------------------------------------------------------
# Pure helpers
# --------------------------------------------------------------------------

@pytest.mark.parametrize("url", [
    "https://www.youtube.com/watch?v=abc",
    "https://youtu.be/abc",
    "http://m.youtube.com/watch?v=abc",
    "https://music.youtube.com/watch?v=abc",
    "  https://youtu.be/abc  ",
])
def test_is_youtube_url_true(url):
    assert ae.is_youtube_url(url)


@pytest.mark.parametrize("text", [
    "https://example.com/song.mp3",
    "https://notyoutube.com/watch",
    "https://evil.com/?u=youtube.com",
    "/content/youtube.com.mp3",
    "",
])
def test_is_youtube_url_false(text):
    assert not ae.is_youtube_url(text)


def test_is_http_url():
    assert ae.is_http_url("https://example.com/a.mp3")
    assert ae.is_http_url("http://example.com/a.mp3")
    assert not ae.is_http_url("ftp://example.com/a.mp3")
    assert not ae.is_http_url("/tmp/a.mp3")
    assert not ae.is_http_url("https://")


@pytest.mark.parametrize("raw,expected", [
    ("song.mp3", "song.mp3"),
    ("../../etc/passwd", "passwd"),
    ("C:\\Users\\me\\a b.wav", "a b.wav"),
    ("we$ird 'name'.wav", "we_ird _name_.wav"),
    ("canción ñ.mp3", "canción ñ.mp3"),
    ("", "audio"),
    ("...", "audio"),
])
def test_safe_filename(raw, expected):
    assert ae.safe_filename(raw) == expected


def test_first_uploaded_supports_both_ipywidgets_versions():
    v7 = {"a.mp3": {"content": b"x", "metadata": {}}}
    v8 = ({"name": "b.mp3", "content": b"y"},)
    assert ae.first_uploaded(v7)["name"] == "a.mp3"
    assert ae.first_uploaded(v7)["content"] == b"x"
    assert ae.first_uploaded(v8)["name"] == "b.mp3"
    assert ae.first_uploaded({}) is None
    assert ae.first_uploaded(()) is None
    assert ae.first_uploaded(None) is None


def test_stem_modes_are_consistent():
    assert set(ae.STEM_MODES) == {2, 4, 6}
    for n, mode in ae.STEM_MODES.items():
        assert len(mode.stems) == n
        assert "vocals" in mode.stems


def test_build_demucs_command_2_stems():
    cmd = ae.build_demucs_command("a.wav", 2, "out")
    assert cmd[1:3] == ["-m", "demucs"]
    assert "--two-stems=vocals" in cmd
    assert cmd[cmd.index("-n") + 1] == "htdemucs"
    assert cmd[-1] == "a.wav"
    assert "-d" not in cmd


def test_build_demucs_command_6_stems_and_device():
    cmd = ae.build_demucs_command("a.wav", 6, "out", device="cpu")
    assert cmd[cmd.index("-n") + 1] == "htdemucs_6s"
    assert cmd[cmd.index("-d") + 1] == "cpu"
    assert not any(a.startswith("--two-stems") for a in cmd)


def test_build_demucs_command_filename_with_quotes_stays_one_argument():
    cmd = ae.build_demucs_command("it's $HOME \"x\".wav", 2, "out")
    assert cmd[-1] == "it's $HOME \"x\".wav"


def test_build_demucs_command_rejects_bad_stems():
    with pytest.raises(ae.AudioExtractorError):
        ae.build_demucs_command("a.wav", 5, "out")


# --------------------------------------------------------------------------
# Input stage
# --------------------------------------------------------------------------

def test_prepare_input_empty():
    with pytest.raises(ae.AudioExtractorError, match="No input"):
        ae.prepare_input("   ", "unused")


def test_prepare_input_missing_file(tmp_path):
    with pytest.raises(ae.AudioExtractorError, match="not found"):
        ae.prepare_input(str(tmp_path / "nope.mp3"), tmp_path / "w")


def test_prepare_input_rejects_unsupported_extension(tmp_path):
    f = tmp_path / "notes.txt"
    f.write_text("hi")
    with pytest.raises(ae.AudioExtractorError, match="Unsupported"):
        ae.prepare_input(str(f), tmp_path / "w")


def test_prepare_input_youtube_uses_ytdlp_and_returns_wavs(tmp_path):
    runner = FakeRunner()
    wavs = ae.prepare_input("https://youtu.be/abc", tmp_path / "w", runner)
    assert [w.name for w in wavs] == ["My_Song.wav"]
    assert wavs[0].is_file()
    cmd = runner.calls[0]
    assert cmd[0] == "yt-dlp"
    assert "--no-playlist" in cmd
    assert cmd[-2:] == ["--", "https://youtu.be/abc"]  # URL cannot be parsed as an option


def test_download_audio_failure_is_readable(tmp_path):
    with pytest.raises(ae.AudioExtractorError, match="yt-dlp download failed"):
        ae.download_audio("https://youtu.be/x", tmp_path, lambda *a, **k: fail("HTTP 403"))


def test_download_audio_no_output(tmp_path):
    with pytest.raises(ae.AudioExtractorError, match="no WAV"):
        ae.download_audio("https://youtu.be/x", tmp_path, lambda *a, **k: ok())


def test_missing_binary_gives_friendly_error(tmp_path):
    def runner(*a, **k):
        raise FileNotFoundError("ffmpeg")
    with pytest.raises(ae.AudioExtractorError, match="not found"):
        ae.convert_to_wav(tmp_path / "a.mp3", tmp_path / "o", runner)


@needs_ffmpeg
def test_convert_to_wav_real_ffmpeg(tmp_path):
    src = make_wav(tmp_path / "src.wav", rate=8000)
    out = ae.convert_to_wav(src, tmp_path / "out")
    with wave.open(str(out)) as w:
        assert w.getframerate() == 44100
        assert w.getnchannels() == 2


@needs_ffmpeg
def test_prepare_input_local_non_wav_is_converted(tmp_path):
    # Previously only .wav was processed: mp3 uploads were silently ignored.
    wav = make_wav(tmp_path / "in.wav")
    mp3 = tmp_path / "in song.mp3"
    subprocess.run(["ffmpeg", "-nostdin", "-y", "-i", str(wav), str(mp3)],
                   check=True, capture_output=True)
    wavs = ae.prepare_input(str(mp3), tmp_path / "w")
    assert len(wavs) == 1 and wavs[0].suffix == ".wav" and wavs[0].is_file()


@needs_ffmpeg
def test_prepare_input_video_returns_wav_list(tmp_path):
    # Previously returned a path string for .mp4/.mov and crashed in separation.
    video = tmp_path / "clip.mp4"
    subprocess.run(
        ["ffmpeg", "-nostdin", "-y", "-f", "lavfi", "-i", "sine=frequency=440:duration=0.3",
         "-f", "lavfi", "-i", "color=c=black:s=64x64:d=0.3", "-shortest", str(video)],
        check=True, capture_output=True)
    wavs = ae.prepare_input(str(video), tmp_path / "w")
    assert isinstance(wavs, list) and wavs[0].suffix == ".wav"


def test_prepare_input_duplicate_names_not_overwritten(tmp_path):
    runner = FakeRunner()
    a = make_wav(tmp_path / "a" / "same.wav")
    b = make_wav(tmp_path / "b" / "same.wav")
    out1 = ae.prepare_input(str(a), tmp_path / "w", runner)
    out2 = ae.prepare_input(str(b), tmp_path / "w", runner)
    assert out1[0] != out2[0]


# --------------------------------------------------------------------------
# Separation stage
# --------------------------------------------------------------------------

@pytest.mark.parametrize("stems", [2, 4, 6])
def test_separate_audio_layout(tmp_path, stems):
    wav = make_wav(tmp_path / "in" / "Song.wav")
    out = ae.separate_audio([wav], stems, tmp_path / "out", runner=FakeRunner())
    produced = sorted(p.name for p in (out / "Song").glob("*.wav"))
    assert produced == sorted(f"{s}.wav" for s in ae.STEM_MODES[stems].stems)
    assert not (out / "_demucs_raw").exists()


def test_separate_audio_multiple_songs_do_not_collide(tmp_path):
    w1 = make_wav(tmp_path / "in" / "One.wav")
    w2 = make_wav(tmp_path / "in" / "Two.wav")
    out = ae.separate_audio([w1, w2], 4, tmp_path / "out", runner=FakeRunner())
    assert (out / "One" / "vocals.wav").is_file()
    assert (out / "Two" / "vocals.wav").is_file()


def test_separate_audio_demucs_failure_raises(tmp_path):
    wav = make_wav(tmp_path / "Song.wav")
    with pytest.raises(ae.AudioExtractorError, match="out of memory"):
        ae.separate_audio([wav], 2, tmp_path / "out", runner=FakeRunner(demucs_fails=True))


def test_separate_audio_missing_stem_raises(tmp_path):
    # Previously a silently incomplete run still produced a ZIP.
    wav = make_wav(tmp_path / "Song.wav")
    runner = FakeRunner(skip_stems={"drums"})
    with pytest.raises(ae.AudioExtractorError, match="missing"):
        ae.separate_audio([wav], 4, tmp_path / "out", runner=runner)


def test_separate_audio_validates_arguments(tmp_path):
    with pytest.raises(ae.AudioExtractorError):
        ae.separate_audio([], 2, tmp_path)
    with pytest.raises(ae.AudioExtractorError):
        ae.separate_audio([tmp_path / "a.wav"], 3, tmp_path)


def test_separate_audio_tricky_filename(tmp_path):
    wav = make_wav(tmp_path / "in" / "it's a $HOME \"song\".wav")
    runner = FakeRunner()
    ae.separate_audio([wav], 2, tmp_path / "out", runner=runner)
    assert runner.calls[0][-1] == str(wav)


# --------------------------------------------------------------------------
# Output stage
# --------------------------------------------------------------------------

@needs_ffmpeg
def test_convert_to_mp3_preserves_structure(tmp_path):
    src = tmp_path / "stems"
    make_wav(src / "One" / "vocals.wav")
    make_wav(src / "Two" / "vocals.wav")  # same base name in two songs
    out = ae.convert_to_mp3(src, tmp_path / "mp3")
    assert (out / "One" / "vocals.mp3").is_file()
    assert (out / "Two" / "vocals.mp3").is_file()


def test_convert_to_mp3_empty_dir(tmp_path):
    with pytest.raises(ae.AudioExtractorError, match="No WAV"):
        ae.convert_to_mp3(tmp_path, tmp_path / "o")


def test_convert_to_mp3_ffmpeg_failure(tmp_path):
    make_wav(tmp_path / "s" / "a" / "vocals.wav")
    with pytest.raises(ae.AudioExtractorError, match="MP3 conversion"):
        ae.convert_to_mp3(tmp_path / "s", tmp_path / "o", lambda *a, **k: fail("bad"))


def test_create_zip_relative_paths(tmp_path):
    make_wav(tmp_path / "s" / "Song" / "vocals.wav")
    z = ae.create_zip(tmp_path / "s", tmp_path / "out" / "x.zip")
    with zipfile.ZipFile(z) as zf:
        assert zf.namelist() == ["Song/vocals.wav"]
        assert zf.testzip() is None


def test_create_zip_empty(tmp_path):
    (tmp_path / "s").mkdir()
    with pytest.raises(ae.AudioExtractorError, match="Nothing to zip"):
        ae.create_zip(tmp_path / "s", tmp_path / "x.zip")


# --------------------------------------------------------------------------
# End to end (Demucs / yt-dlp faked, ffmpeg real)
# --------------------------------------------------------------------------

@needs_ffmpeg
def test_pipeline_local_wav_2_stems(tmp_path):
    src = make_wav(tmp_path / "My Song.wav")
    z = ae.run_pipeline(str(src), 2, False, tmp_path / "work", tmp_path / "zips", runner=FakeRunner())
    assert z.name == "stems_wav.zip"
    with zipfile.ZipFile(z) as zf:
        assert sorted(zf.namelist()) == ["My Song/no_vocals.wav", "My Song/vocals.wav"]


@needs_ffmpeg
def test_pipeline_mp3_6_stems(tmp_path):
    src = make_wav(tmp_path / "Song.wav")
    z = ae.run_pipeline(str(src), 6, True, tmp_path / "work", tmp_path / "zips", runner=FakeRunner())
    assert z.name == "stems_mp3.zip"
    with zipfile.ZipFile(z) as zf:
        names = zf.namelist()
        assert len(names) == 6 and all(n.endswith(".mp3") for n in names)


@needs_ffmpeg
def test_pipeline_youtube(tmp_path):
    z = ae.run_pipeline("https://youtu.be/abc", 2, False, tmp_path / "work",
                        tmp_path / "zips", runner=FakeRunner())
    with zipfile.ZipFile(z) as zf:
        assert "My_Song/vocals.wav" in zf.namelist()


@needs_ffmpeg
def test_pipeline_clears_previous_run(tmp_path):
    work = tmp_path / "work"
    s1 = make_wav(tmp_path / "First.wav")
    s2 = make_wav(tmp_path / "Second.wav")
    ae.run_pipeline(str(s1), 2, False, work, tmp_path / "z", runner=FakeRunner())
    z = ae.run_pipeline(str(s2), 2, False, work, tmp_path / "z", runner=FakeRunner())
    with zipfile.ZipFile(z) as zf:
        assert all(n.startswith("Second/") for n in zf.namelist())


@needs_ffmpeg
def test_pipeline_reports_progress_in_order(tmp_path):
    src = make_wav(tmp_path / "Song.wav")
    events = []
    ae.run_pipeline(str(src), 2, True, tmp_path / "w", tmp_path / "z",
                    runner=FakeRunner(), progress=lambda st, f: events.append((st, f)))
    stages = [e[0] for e in events]
    assert stages == ["prepare", "separate", "convert", "zip", "done"]
    fractions = [e[1] for e in events]
    assert fractions == sorted(fractions) and fractions[-1] == 1.0


@needs_ffmpeg
def test_pipeline_progress_skips_convert_for_wav(tmp_path):
    src = make_wav(tmp_path / "Song.wav")
    stages = []
    ae.run_pipeline(str(src), 2, False, tmp_path / "w", tmp_path / "z",
                    runner=FakeRunner(), progress=lambda st, f: stages.append(st))
    assert "convert" not in stages


def test_pipeline_invalid_stems_fails_fast(tmp_path):
    runner = FakeRunner()
    with pytest.raises(ae.AudioExtractorError):
        ae.run_pipeline("x.wav", 5, False, tmp_path / "w", runner=runner)
    assert runner.calls == []


# --------------------------------------------------------------------------
# Notebook sanity
# --------------------------------------------------------------------------

NOTEBOOK = Path(__file__).resolve().parent.parent / "Audio_Extractor_and_Spleeter.ipynb"


def _code_cells():
    nb = json.loads(NOTEBOOK.read_text(encoding="utf-8"))
    return nb, ["".join(c["source"]) for c in nb["cells"] if c["cell_type"] == "code"]


def test_notebook_is_valid_json_with_code():
    nb, cells = _code_cells()
    assert nb["nbformat"] == 4
    assert cells


def test_notebook_code_cells_compile():
    import ast
    _, cells = _code_cells()
    for src in cells:
        cleaned = "\n".join(
            (line[: len(line) - len(line.lstrip())] + "pass"
             if line.lstrip().startswith(("!", "%")) else line)
            for line in src.splitlines()
        )
        ast.parse(cleaned)


def test_notebook_no_longer_uses_spleeter():
    _, cells = _code_cells()
    joined = "\n".join(cells).lower()
    # The repo name contains "Spleeter"; what must be gone is the library itself.
    assert "pip install" in joined
    assert "spleeter separate" not in joined
    assert "import spleeter" not in joined
    assert not any("pip install" in l.lower() and "spleeter" in l.lower()
                   for l in joined.splitlines())
    assert "demucs" in joined
