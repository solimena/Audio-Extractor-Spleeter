"""Audio Extractor & Stem Separator.

Core logic of the Colab notebook, kept in a plain module so it can be tested.

Pipeline: input (YouTube URL / direct URL / local file) -> WAV -> Demucs
stem separation -> optional MP3 conversion -> ZIP.

Requires on PATH: ffmpeg. Python packages: demucs>=4.1.0, yt-dlp.
"""

from __future__ import annotations

import re
import shutil
import sys
import subprocess
import urllib.parse
import urllib.request
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterable, Optional, Sequence

__all__ = [
    "AudioExtractorError",
    "STEM_MODES",
    "StemMode",
    "is_youtube_url",
    "is_http_url",
    "safe_filename",
    "first_uploaded",
    "download_audio",
    "convert_to_wav",
    "prepare_input",
    "build_demucs_command",
    "separate_audio",
    "convert_to_mp3",
    "create_zip",
    "run_pipeline",
]

Runner = Callable[..., "subprocess.CompletedProcess[str]"]

WAV_SAMPLE_RATE = 44100
MP3_BITRATE = "192k"
MEDIA_EXTENSIONS = {
    ".wav", ".mp3", ".m4a", ".aac", ".flac", ".ogg", ".opus", ".wma",
    ".aif", ".aiff", ".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v",
}


class AudioExtractorError(RuntimeError):
    """Raised for any user-facing failure in the pipeline."""


@dataclass(frozen=True)
class StemMode:
    model: str
    extra_args: tuple
    stems: tuple


# Number of stems -> Demucs model, extra CLI args, expected output stem names.
STEM_MODES = {
    2: StemMode("htdemucs", ("--two-stems=vocals",), ("vocals", "no_vocals")),
    4: StemMode("htdemucs", (), ("vocals", "drums", "bass", "other")),
    6: StemMode("htdemucs_6s", (), ("vocals", "drums", "bass", "guitar", "piano", "other")),
}


# --------------------------------------------------------------------------
# Small helpers
# --------------------------------------------------------------------------

def is_youtube_url(text: str) -> bool:
    """True for youtube.com / youtu.be / music.youtube.com URLs."""
    try:
        host = (urllib.parse.urlparse(text.strip()).hostname or "").lower()
    except ValueError:
        return False
    return host in {"youtu.be", "youtube.com"} or host.endswith(".youtube.com")


def is_http_url(text: str) -> bool:
    parsed = urllib.parse.urlparse(text.strip())
    return parsed.scheme in {"http", "https"} and bool(parsed.netloc)


def safe_filename(name: str, default: str = "audio") -> str:
    """Strip directories and characters that are unsafe in file names.

    Keeps letters (any language), digits, space and ``. _ -``.
    """
    name = Path(str(name).replace("\\", "/")).name
    name = re.sub(r"[^\w .\-]", "_", name, flags=re.UNICODE).strip(" .")
    return name or default


def first_uploaded(value) -> Optional[dict]:
    """Return the first uploaded file from an ipywidgets FileUpload value.

    ipywidgets 7 gives a dict {name: info}; ipywidgets 8 gives a tuple of
    dicts with a ``name`` key. Both are supported. Returns None if empty.
    """
    if not value:
        return None
    if isinstance(value, dict):
        name, info = next(iter(value.items()))
        info = dict(info)
        info.setdefault("name", name)
        return info
    return dict(next(iter(value)))


def _run(cmd: Sequence, runner: Runner, what: str) -> "subprocess.CompletedProcess[str]":
    """Run a command (never through a shell) and raise a readable error."""
    cmd = [str(c) for c in cmd]
    try:
        result = runner(cmd, capture_output=True, text=True, stdin=subprocess.DEVNULL)
    except FileNotFoundError as exc:
        raise AudioExtractorError(f"{what}: '{cmd[0]}' not found. Is it installed?") from exc
    if result.returncode != 0:
        tail = (result.stderr or result.stdout or "").strip().splitlines()[-8:]
        raise AudioExtractorError(f"{what} failed (exit {result.returncode}):\n" + "\n".join(tail))
    return result


def _unique_path(path: Path) -> Path:
    if not path.exists():
        return path
    for i in range(2, 10_000):
        candidate = path.with_name(f"{path.stem}_{i}{path.suffix}")
        if not candidate.exists():
            return candidate
    raise AudioExtractorError(f"Too many files named {path.name}")


# --------------------------------------------------------------------------
# Input stage
# --------------------------------------------------------------------------

def download_audio(source: str, out_dir, runner: Runner = subprocess.run) -> list:
    """Fetch audio for a YouTube URL. Returns the list of WAV files created."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    cmd = [
        "yt-dlp", "--no-playlist", "--restrict-filenames",
        "--extract-audio", "--audio-format", "wav",
        "-o", str(out_dir / "%(title).100s.%(ext)s"),
        "--", source.strip(),
    ]
    _run(cmd, runner, "yt-dlp download")
    wavs = sorted(out_dir.glob("*.wav"))
    if not wavs:
        raise AudioExtractorError("yt-dlp finished but produced no WAV file.")
    return wavs


def _download_file(url: str, dest: Path) -> Path:
    req = urllib.request.Request(url, headers={"User-Agent": "audio-extractor/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=60) as resp, open(dest, "wb") as fh:
            shutil.copyfileobj(resp, fh)
    except OSError as exc:
        raise AudioExtractorError(f"Could not download {url}: {exc}") from exc
    return dest


def convert_to_wav(src, out_dir, runner: Runner = subprocess.run) -> Path:
    """Convert any audio/video file to 44.1 kHz stereo WAV (video track dropped)."""
    src, out_dir = Path(src), Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    dst = _unique_path(out_dir / f"{safe_filename(src.stem)}.wav")
    cmd = [
        "ffmpeg", "-nostdin", "-y", "-i", src, "-vn",
        "-ar", WAV_SAMPLE_RATE, "-ac", 2, dst,
    ]
    _run(cmd, runner, f"ffmpeg conversion of {src.name}")
    return dst


def prepare_input(source: str, work_dir, runner: Runner = subprocess.run) -> list:
    """Turn any supported input into a list of WAV files in ``work_dir/input``.

    ``source`` may be a YouTube URL, a direct http(s) URL or a local path.
    """
    source = (source or "").strip()
    if not source:
        raise AudioExtractorError("No input provided.")

    work_dir = Path(work_dir)
    raw_dir = work_dir / "raw"
    wav_dir = work_dir / "input"
    raw_dir.mkdir(parents=True, exist_ok=True)
    wav_dir.mkdir(parents=True, exist_ok=True)

    if is_youtube_url(source):
        # yt-dlp already writes WAV; move them into the input folder.
        found = download_audio(source, raw_dir / "youtube", runner)
        out = []
        for wav in found:
            target = _unique_path(wav_dir / safe_filename(wav.name))
            shutil.move(str(wav), target)
            out.append(target)
        return out

    if is_http_url(source):
        name = safe_filename(Path(urllib.parse.urlparse(source).path).name, "download")
        local = _download_file(source, _unique_path(raw_dir / name))
    else:
        local = Path(source).expanduser()
        if not local.is_file():
            raise AudioExtractorError(f"File not found: {source}")

    if local.suffix.lower() not in MEDIA_EXTENSIONS:
        raise AudioExtractorError(
            f"Unsupported file type '{local.suffix}'. Supported: "
            + ", ".join(sorted(MEDIA_EXTENSIONS))
        )
    return [convert_to_wav(local, wav_dir, runner)]


# --------------------------------------------------------------------------
# Separation stage
# --------------------------------------------------------------------------

def build_demucs_command(wav, stems: int, out_dir, device: Optional[str] = None) -> list:
    """Build the Demucs CLI command (list form, no shell)."""
    if stems not in STEM_MODES:
        raise AudioExtractorError(f"stems must be one of {sorted(STEM_MODES)}, got {stems!r}")
    mode = STEM_MODES[stems]
    cmd = [sys.executable, "-m", "demucs", "-n", mode.model, *mode.extra_args, "-o", str(out_dir)]
    if device:
        cmd += ["-d", device]
    cmd.append(str(wav))
    return [str(c) for c in cmd]


def separate_audio(wav_files: Iterable, stems: int = 2, out_dir="processed_files",
                   device: Optional[str] = None, runner: Runner = subprocess.run) -> Path:
    """Separate each WAV with Demucs.

    Output layout: ``out_dir/<track>/<stem>.wav`` (flat per-track folders, so
    several songs and different stem names never overwrite each other).
    """
    wav_files = [Path(w) for w in wav_files]
    if not wav_files:
        raise AudioExtractorError("No WAV files to separate.")
    mode = STEM_MODES.get(stems)
    if mode is None:
        raise AudioExtractorError(f"stems must be one of {sorted(STEM_MODES)}, got {stems!r}")

    out_dir = Path(out_dir)
    tmp = out_dir / "_demucs_raw"
    for wav in wav_files:
        cmd = build_demucs_command(wav, stems, tmp, device)
        _run(cmd, runner, f"Demucs separation of {wav.name}")

        # Demucs writes <tmp>/<model>/<track name>/<stem>.wav
        produced = tmp / mode.model / wav.stem
        missing = [s for s in mode.stems if not (produced / f"{s}.wav").is_file()]
        if missing:
            raise AudioExtractorError(
                f"Demucs did not produce the expected stems for {wav.name}: missing {missing}"
            )
        target = _unique_path(out_dir / safe_filename(wav.stem))
        target.mkdir(parents=True, exist_ok=True)
        for stem in mode.stems:
            shutil.move(str(produced / f"{stem}.wav"), target / f"{stem}.wav")

    shutil.rmtree(tmp, ignore_errors=True)
    return out_dir


# --------------------------------------------------------------------------
# Output stage
# --------------------------------------------------------------------------

def convert_to_mp3(src_dir, out_dir, runner: Runner = subprocess.run) -> Path:
    """Convert every WAV under ``src_dir`` to MP3, preserving sub-folders."""
    src_dir, out_dir = Path(src_dir), Path(out_dir)
    wavs = sorted(src_dir.rglob("*.wav"))
    if not wavs:
        raise AudioExtractorError(f"No WAV files found in {src_dir}")
    for wav in wavs:
        dst = out_dir / wav.relative_to(src_dir).with_suffix(".mp3")
        dst.parent.mkdir(parents=True, exist_ok=True)
        cmd = ["ffmpeg", "-nostdin", "-y", "-i", wav, "-ar", WAV_SAMPLE_RATE,
               "-b:a", MP3_BITRATE, dst]
        _run(cmd, runner, f"MP3 conversion of {wav.name}")
    return out_dir


def create_zip(src_dir, zip_path) -> Path:
    """Zip a folder (paths inside the archive are relative to ``src_dir``)."""
    src_dir, zip_path = Path(src_dir), Path(zip_path)
    files = [p for p in sorted(src_dir.rglob("*")) if p.is_file()]
    if not files:
        raise AudioExtractorError(f"Nothing to zip in {src_dir}")
    zip_path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for path in files:
            zf.write(path, path.relative_to(src_dir).as_posix())
    return zip_path


def run_pipeline(source: str, stems: int = 2, as_mp3: bool = False,
                 work_dir="/content/work", zip_dir=None,
                 device: Optional[str] = None, runner: Runner = subprocess.run,
                 progress: Optional[Callable[[str, float], None]] = None) -> Path:
    """Full pipeline. Returns the path of the ZIP with the separated stems.

    The work folder is wiped at the start so runs never mix old and new files.
    ``progress(stage, fraction)`` is called with stage in
    ``prepare | separate | convert | zip | done`` and fraction in 0..1.
    """
    def report(stage: str, fraction: float) -> None:
        if progress is not None:
            progress(stage, fraction)

    if stems not in STEM_MODES:
        raise AudioExtractorError(f"stems must be one of {sorted(STEM_MODES)}, got {stems!r}")
    work_dir = Path(work_dir)
    if work_dir.exists():
        shutil.rmtree(work_dir)
    work_dir.mkdir(parents=True)

    report("prepare", 0.0)
    wavs = prepare_input(source, work_dir, runner)
    report("separate", 0.15)
    stems_dir = separate_audio(wavs, stems, work_dir / "stems", device, runner)
    result_dir = stems_dir
    name = "stems_wav.zip"
    if as_mp3:
        report("convert", 0.8)
        result_dir = convert_to_mp3(stems_dir, work_dir / "stems_mp3", runner)
        name = "stems_mp3.zip"
    report("zip", 0.92)
    zip_path = create_zip(result_dir, Path(zip_dir or work_dir.parent) / name)
    report("done", 1.0)
    return zip_path
