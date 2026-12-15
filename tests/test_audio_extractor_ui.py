import re
import shutil
import subprocess
import sys
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import audio_extractor as ae  # noqa: E402
import audio_extractor_ui as ui  # noqa: E402

needs_ffmpeg = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not installed")


# --------------------------------------------------------------------------
# Texts (i18n)
# --------------------------------------------------------------------------

def test_every_language_has_the_same_keys():
    reference = set(ui.STRINGS["en"])
    for lang, table in ui.STRINGS.items():
        assert set(table) == reference, f"{lang}: keys differ from English"


def test_every_language_has_the_same_stem_labels():
    reference = set(ui.STEM_LABELS["en"])
    for lang, table in ui.STEM_LABELS.items():
        assert set(table) == reference, lang


def test_all_stems_of_all_modes_have_labels():
    for lang in ui.LANGS:
        for mode in ae.STEM_MODES.values():
            for stem in mode.stems:
                assert stem in ui.STEM_LABELS[lang]


def test_languages_declared_match_tables():
    assert set(ui.LANGS) == set(ui.STRINGS) == set(ui.STEM_LABELS)


def test_supported_languages():
    assert list(ui.LANGS) == ["en", "it", "de", "fr", "es", "pt", "zh", "ar"]


def test_translations_are_actually_translated():
    # Guards against pasting English text into another language by mistake.
    for lang in ui.LANGS:
        if lang == "en":
            continue
        for key in ("title", "subtitle", "go", "err_failed", "stage_separate", "legal"):
            assert ui.STRINGS[lang][key] != ui.STRINGS["en"][key], f"{lang}.{key} is still English"


@pytest.mark.parametrize("lang", list(ui.LANGS))
def test_every_language_renders_a_full_result_and_error(lang):
    out = ui.render_result_html(lang, {"Song": [("vocals", None), ("no_vocals", None)]}, 65)
    assert ui.stem_label(lang, "vocals") in out and ui.format_duration(65, lang) in out
    assert ui.tr(lang, "err_failed") in ui.render_error_html(lang, "err_failed").replace("&#x27;", "'")


def test_format_duration_is_localised():
    assert ui.format_duration(72, "en") == "1 min 12 s"
    assert ui.format_duration(72, "zh") == "1 分钟 12 秒"
    assert ui.format_duration(5, "ar") == "5 ث"


@pytest.mark.parametrize("tags,expected", [
    ("it-IT", "it"), ("pt-BR", "pt"), ("zh-Hant-TW", "zh"), ("zh-CN", "zh"), ("ar-EG", "ar"),
    ("fr-CH,de;q=0.8,en;q=0.5", "fr"), ("ja,ko", "en"), ("ja,de-AT", "de"), ("EN-us", "en"),
    ("de_DE", "de"), ("", "en"), (None, "en"), (["es-MX", "en"], "es"), ("xx-YY", "en"),
])
def test_match_language(tags, expected):
    assert ui.match_language(tags) == expected


def test_detect_browser_language():
    assert ui.detect_browser_language(lambda js: "de-CH,de,en") == "de"
    assert ui.detect_browser_language(lambda js: "ja") == "en"
    assert ui.detect_browser_language(lambda js: None) == "en"

    def broken(js):
        raise RuntimeError("no frontend")
    assert ui.detect_browser_language(broken) == "en"


def test_detect_browser_language_outside_colab_is_english():
    assert ui.detect_browser_language() == "en"  # google.colab is not installed here


def test_rtl_languages():
    assert ui.is_rtl("ar") and not ui.is_rtl("en") and not ui.is_rtl("zh")
    assert ".ae-rtl" in ui.build_css("dark") and "direction:rtl" in ui.build_css("light")


def test_no_empty_strings():
    for lang, table in ui.STRINGS.items():
        for key, text in table.items():
            assert text.strip(), f"{lang}.{key} is empty"


def test_placeholders_are_the_same_in_every_language():
    pattern = re.compile(r"\{(\w+)\}")
    for key in ui.STRINGS["en"]:
        expected = set(pattern.findall(ui.STRINGS["en"][key]))
        for lang, table in ui.STRINGS.items():
            assert set(pattern.findall(table[key])) == expected, f"{lang}.{key}"


def test_hint_exists_for_each_stem_count():
    for n in ae.STEM_MODES:
        for lang in ui.LANGS:
            assert ui.tr(lang, f"hint_{n}") != f"hint_{n}"


def test_tr_formats_and_falls_back():
    assert "1 min 5 s" in ui.tr("en", "done_in", time="1 min 5 s")
    assert ui.tr("xx", "go") == ui.tr("en", "go")        # unknown language
    assert ui.tr("en", "no_such_key") == "no_such_key"   # unknown key


def test_stem_label_fallback():
    assert ui.stem_label("it", "vocals") == "Voce"
    assert ui.stem_label("xx", "vocals") == "Vocals"
    assert ui.stem_label("en", "synth_lead") == "Synth lead"


@pytest.mark.parametrize("seconds,expected", [(0, "0 s"), (45, "45 s"), (72, "1 min 12 s"),
                                              (3600, "60 min 0 s"), (-3, "0 s"), (59.6, "1 min 0 s")])
def test_format_duration(seconds, expected):
    assert ui.format_duration(seconds) == expected


# --------------------------------------------------------------------------
# Themes
# --------------------------------------------------------------------------

def test_dark_is_the_default_theme():
    assert ui.DEFAULT_THEME == "dark"
    assert ui.build_css() == ui.build_css("dark")


def test_themes_define_the_same_colors():
    assert set(ui.THEMES["dark"]) == set(ui.THEMES["light"])


def test_css_uses_the_theme_colors_and_is_scoped():
    for theme, colors in ui.THEMES.items():
        css = ui.build_css(theme)
        assert colors["bg"] in css and colors["accent"] in css
        assert ".ae-root" in css
    assert ui.build_css("dark") != ui.build_css("light")
    assert ui.build_css("nope") == ui.build_css("dark")


def test_themes_are_valid_hex_colors():
    for theme in ui.THEMES.values():
        for value in theme.values():
            assert re.fullmatch(r"#[0-9a-f]{6}", value)


# --------------------------------------------------------------------------
# HTML rendering
# --------------------------------------------------------------------------

def test_progress_is_clamped_and_localised():
    low = ui.render_progress_html("en", "separate", -1)
    high = ui.render_progress_html("it", "separate", 7)
    assert "width:0%" in low and 'aria-valuenow="0"' in low
    assert "width:100%" in high
    assert "Separo" in high and "Separating" in low


def test_result_html_escapes_untrusted_names():
    evil = '<img src=x onerror=alert(1)>'
    out = ui.render_result_html("en", {evil: [("vocals", "data:audio/mpeg;base64,AAA")]}, 5)
    assert evil not in out
    assert "&lt;img" in out
    assert out.count("<audio") == 1


def test_result_html_escapes_data_uri_quotes():
    out = ui.render_result_html("en", {"t": [("vocals", 'x" onerror="y')]}, 1)
    assert 'onerror="y' not in out


def test_result_html_without_preview_has_no_player():
    out = ui.render_result_html("en", {"Song": [("vocals", None), ("no_vocals", None)]}, 70)
    assert "<audio" not in out
    assert "Vocals" in out and "Backing track" in out
    assert "1 min 10 s" in out


def test_result_html_is_translated():
    out = ui.render_result_html("it", {"Song": [("no_vocals", None)]}, 3)
    assert "Base" in out and "Fatto in 3 s" in out


def test_error_html_escapes_details_and_is_optional():
    out = ui.render_error_html("en", "err_failed", "<script>alert(1)</script>")
    assert "<script>" not in out and "&lt;script&gt;" in out
    assert "<details>" in out
    assert "<details>" not in ui.render_error_html("en", "err_empty_url")


# --------------------------------------------------------------------------
# Result listing and previews
# --------------------------------------------------------------------------

def _touch(path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"x")


def test_list_stems_order_and_structure(tmp_path):
    for name in ["other", "bass", "vocals", "drums", "piano", "guitar"]:
        _touch(tmp_path / "Song A" / f"{name}.wav")
    _touch(tmp_path / "Song B" / "no_vocals.wav")
    _touch(tmp_path / "Song B" / "vocals.wav")
    _touch(tmp_path / "Song B" / "notes.txt")
    result = ui.list_stems(tmp_path)
    assert list(result) == ["Song A", "Song B"]
    assert [s for s, _ in result["Song A"]] == ["vocals", "drums", "bass", "guitar", "piano", "other"]
    assert [s for s, _ in result["Song B"]] == ["vocals", "no_vocals"]


def test_list_stems_missing_dir(tmp_path):
    assert ui.list_stems(tmp_path / "nope") == {}


def test_preview_uri_success_and_failures():
    ok = lambda *a, **k: SimpleNamespace(returncode=0, stdout=b"ID3abc")
    assert ui.make_preview_data_uri("a.wav", runner=ok).startswith("data:audio/mpeg;base64,")
    assert ui.make_preview_data_uri("a.wav", runner=lambda *a, **k: SimpleNamespace(returncode=1, stdout=b"")) is None
    assert ui.make_preview_data_uri("a.wav", runner=lambda *a, **k: SimpleNamespace(returncode=0, stdout=b"")) is None

    def missing(*a, **k):
        raise FileNotFoundError("ffmpeg")
    assert ui.make_preview_data_uri("a.wav", runner=missing) is None


def test_preview_command_limits_duration():
    seen = {}

    def runner(cmd, **kw):
        seen["cmd"] = cmd
        return SimpleNamespace(returncode=0, stdout=b"x")
    ui.make_preview_data_uri("a.wav", seconds=30, runner=runner)
    assert seen["cmd"][seen["cmd"].index("-t") + 1] == "30"


@needs_ffmpeg
def test_preview_real_ffmpeg(tmp_path):
    wav = tmp_path / "t.wav"
    subprocess.run(["ffmpeg", "-nostdin", "-y", "-f", "lavfi", "-i", "sine=frequency=440:duration=1",
                    str(wav)], check=True, capture_output=True)
    uri = ui.make_preview_data_uri(wav)
    assert uri and uri.startswith("data:audio/mpeg;base64,") and len(uri) > 200


# --------------------------------------------------------------------------
# Widgets (skipped when ipywidgets is not installed)
# --------------------------------------------------------------------------

@pytest.fixture
def make_ui(tmp_path, monkeypatch):
    pytest.importorskip("ipywidgets")
    monkeypatch.setattr(ui, "make_preview_data_uri", lambda *a, **k: "data:audio/mpeg;base64,AAA")
    calls = SimpleNamespace(pipeline=[], downloads=[])

    def fake_pipeline(source, stems, as_mp3, work_dir, zip_dir, progress=None, **_):
        calls.pipeline.append(dict(source=source, stems=stems, as_mp3=as_mp3))
        progress("prepare", 0.0)
        progress("separate", 0.5)
        for name in ae.STEM_MODES[stems].stems:
            _touch(Path(work_dir) / "stems" / "Song" / f"{name}.wav")
        z = Path(zip_dir) / "stems_wav.zip"
        with zipfile.ZipFile(z, "w") as zf:
            zf.writestr("x", "x")
        return z

    def build(**kw):
        opts = dict(work_dir=str(tmp_path / "work"), upload_dir=str(tmp_path / "up"),
                    zip_dir=str(tmp_path), pipeline=fake_pipeline,
                    downloader=calls.downloads.append, show=False)
        opts.update(kw)
        return ui.build_ui(**opts), calls

    return build


def test_ui_defaults(make_ui):
    u, _ = make_ui()
    assert u.state.theme == "dark" and u.state.lang == "en"
    assert u.theme.value == "dark"
    assert ui.THEMES["dark"]["bg"] in u.css.value
    assert "Separate audio tracks" in u.header.value
    assert u.upload.layout.display == "none" and u.url.layout.display != "none"
    assert u.dl.layout.display == "none"
    assert "ae-root" in u.root._dom_classes


def test_ui_switching_language_keeps_choices(make_ui):
    u, _ = make_ui()
    u.stems.value, u.format.value, u.theme.value, u.source.value = 4, "mp3", "light", "file"
    u.lang.value = "it"
    assert (u.stems.value, u.format.value, u.theme.value, u.source.value) == (4, "mp3", "light", "file")
    assert u.state.theme == "light"
    assert u.go.description == "Separa audio"
    assert "Separa le tracce audio" in u.header.value
    assert "Voce, batteria" in u.hint.value
    assert [lbl for lbl, _ in u.theme.options] == ["Scuro", "Chiaro"]
    u.lang.value = "en"
    assert u.go.description == "Separate audio" and u.stems.value == 4


def test_ui_theme_switch_changes_css(make_ui):
    u, _ = make_ui()
    u.theme.value = "light"
    assert ui.THEMES["light"]["bg"] in u.css.value
    assert ui.THEMES["dark"]["surface"] not in u.css.value


def test_ui_default_is_auto_detected_from_the_browser(make_ui):
    u, _ = make_ui(language_detector=lambda: "fr")
    assert u.state.lang == "fr" and u.go.description == ui.tr("fr", "go")
    u, _ = make_ui(language_detector=lambda: "ja")           # unsupported -> English
    assert u.state.lang == "en"
    u, _ = make_ui(default_lang="it", language_detector=lambda: "fr")  # explicit wins
    assert u.state.lang == "it"


def test_ui_without_colab_defaults_to_english(make_ui):
    u, _ = make_ui()
    assert u.state.lang == "en"


def test_ui_right_to_left_is_toggled(make_ui):
    u, _ = make_ui()
    assert "ae-rtl" not in u.root._dom_classes
    u.lang.value = "ar"
    assert "ae-rtl" in u.root._dom_classes
    u.lang.value = "zh"
    assert "ae-rtl" not in u.root._dom_classes
    u2, _ = make_ui(default_lang="ar")
    assert "ae-rtl" in u2.root._dom_classes


def test_ui_default_language_and_theme_can_be_set(make_ui):
    u, _ = make_ui(default_lang="it", default_theme="light")
    assert u.state.lang == "it" and u.theme.value == "light"
    u2, _ = make_ui(default_lang="zz", default_theme="zz")
    assert u2.state.lang == "en" and u2.state.theme == "dark"


def test_ui_source_toggle_shows_the_right_input(make_ui):
    u, _ = make_ui()
    u.source.value = "file"
    assert u.url.layout.display == "none" and u.upload.layout.display != "none"
    u.source.value = "url"
    assert u.url.layout.display != "none" and u.upload.layout.display == "none"


def test_ui_stem_hint_follows_selection(make_ui):
    u, _ = make_ui()
    for n in (4, 6, 2):
        u.stems.value = n
        assert ui.tr("en", f"hint_{n}") in u.hint.value


def test_ui_empty_and_invalid_url_never_reach_the_pipeline(make_ui):
    u, calls = make_ui()
    u.process()
    assert "Enter a link first" in u.status.value
    u.url.value = "not a link"
    u.process()
    assert "look valid" in u.status.value
    assert calls.pipeline == []
    assert not u.go.disabled


@pytest.mark.parametrize("lang", list(ui.LANGS))
def test_ui_can_start_and_switch_to_every_language(make_ui, lang):
    u, _ = make_ui()
    u.stems.value = 6
    u.lang.value = lang
    assert u.go.description == ui.tr(lang, "go")
    assert u.stems.value == 6 and ui.tr(lang, "hint_6") in u.hint.value.replace("&#x27;", "'")
    u2, _ = make_ui(default_lang=lang)
    assert u2.go.description == ui.tr(lang, "go")


def test_ui_error_messages_are_translated(make_ui):
    u, _ = make_ui(default_lang="it")
    u.process()
    assert "Inserisci prima un link" in u.status.value


def test_ui_no_file_selected(make_ui):
    u, calls = make_ui()
    u.source.value = "file"
    u.process()
    assert "Choose a file" in u.status.value and calls.pipeline == []


def test_ui_full_run_with_url(make_ui):
    u, calls = make_ui()
    u.url.value = "https://youtu.be/abc"
    u.stems.value = 4
    u.format.value = "mp3"
    u.process()
    assert calls.pipeline == [dict(source="https://youtu.be/abc", stems=4, as_mp3=True)]
    assert "Done in" in u.status.value
    assert "Song" in u.status.value and u.status.value.count("<audio") == 4
    assert u.dl.layout.display != "none"
    assert not u.go.disabled
    u.download()
    assert len(calls.downloads) == 1 and calls.downloads[0].endswith("stems_wav.zip")


def test_ui_accepts_a_local_path(make_ui, tmp_path):
    f = tmp_path / "song.mp3"
    f.write_bytes(b"x")
    u, calls = make_ui()
    u.url.value = str(f)
    u.process()
    assert calls.pipeline[0]["source"] == str(f)


def test_ui_upload_ipywidgets8_format_is_saved_safely(make_ui, tmp_path):
    u, calls = make_ui()
    u.source.value = "file"
    u.upload.value = ({"name": "../../evil name.mp3", "content": memoryview(b"abc"),
                  "type": "audio/mpeg", "size": 3,
                  "last_modified": datetime.now(timezone.utc)},)
    u.process()
    saved = Path(calls.pipeline[0]["source"])
    assert saved.parent == tmp_path / "up"
    assert saved.read_bytes() == b"abc"
    assert ".." not in saved.name


def test_ui_pipeline_error_is_shown_not_raised(make_ui):
    def boom(*a, **k):
        raise ae.AudioExtractorError("Demucs separation of a.wav failed (exit 1):\nCUDA out of memory")
    u, _ = make_ui(pipeline=boom)
    u.url.value = "https://example.com/a.mp3"
    u.process()
    assert "Something went wrong" in u.status.value and "CUDA out of memory" in u.status.value
    assert not u.go.disabled and u.dl.layout.display == "none"


def test_ui_unexpected_error_is_shown_not_raised(make_ui):
    def boom(*a, **k):
        raise ValueError("odd <b>")
    u, _ = make_ui(pipeline=boom)
    u.url.value = "https://example.com/a.mp3"
    u.process()
    assert "ValueError" in u.status.value and "<b>" not in u.status.value
    assert not u.go.disabled


def test_ui_download_button_hidden_again_on_new_run(make_ui):
    u, _ = make_ui()
    u.url.value = "https://youtu.be/abc"
    u.process()
    assert u.dl.layout.display != "none"
    u.url.value = ""
    u.process()
    assert u.dl.layout.display == "none"
