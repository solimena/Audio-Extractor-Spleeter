"""Colab / Jupyter user interface for audio_extractor.

Everything that can be tested without a notebook (texts, themes, HTML
rendering, previews) is a plain function. ``build_ui()`` assembles the
ipywidgets around them.

Languages: English, Italian, German, French, Spanish, Portuguese, Chinese (Simplified), Arabic (right to left). Themes: ``dark`` (default)
and ``light``. To add a language, add one entry to ``STRINGS`` and
``STEM_LABELS``; a test checks that no key is missing.
"""

from __future__ import annotations

import base64
import html
import os
import subprocess
import time
from pathlib import Path
from types import SimpleNamespace
from typing import Callable, Dict, List, Optional, Tuple

import audio_extractor as ae

__all__ = [
    "LANGS", "RTL_LANGS", "THEMES", "STRINGS", "STEM_LABELS", "DEFAULT_LANG", "DEFAULT_THEME",
    "tr", "stem_label", "format_duration", "is_rtl", "match_language",
    "detect_browser_language", "build_css", "list_stems",
    "make_preview_data_uri", "render_header", "render_step_label", "render_hint",
    "render_progress_html", "render_error_html", "render_result_html", "build_ui",
]

DEFAULT_LANG = "en"
DEFAULT_THEME = "dark"
LANGS = {"en": "English", "it": "Italiano", "de": "Deutsch", "fr": "Français",
         "es": "Español", "pt": "Português", "zh": "中文", "ar": "العربية"}
RTL_LANGS = frozenset({"ar"})  # written right to left
PREVIEW_SECONDS = 60

# --------------------------------------------------------------------------
# Texts
# --------------------------------------------------------------------------

STRINGS: Dict[str, Dict[str, str]] = {
    "en": {
        "title": "Separate audio tracks",
        "subtitle": "Vocals, drums, bass and more as separate files.",
        "language": "Language",
        "step_source": "Source",
        "src_url": "Link",
        "src_file": "File",
        "url_placeholder": "https://www.youtube.com/watch?v=...",
        "step_stems": "Stems",
        "stems_2": "2 stems",
        "stems_4": "4 stems",
        "stems_6": "6 stems",
        "hint_2": "Vocals and backing track. Ideal for karaoke.",
        "hint_4": "Vocals, drums, bass and other instruments.",
        "hint_6": "Adds guitar and piano to the four-stem split.",
        "step_format": "Format",
        "fmt_wav": "WAV (best quality)",
        "fmt_mp3": "MP3 (smaller)",
        "go": "Separate audio",
        "legal": "Only use content you have the rights to.",
        "theme_dark": "Dark",
        "theme_light": "Light",
        "stage_prepare": "Preparing the audio…",
        "stage_separate": "Separating the stems. This is the slow part…",
        "stage_convert": "Converting to MP3…",
        "stage_zip": "Packing the files…",
        "stage_done": "Done",
        "done_in": "Done in {time}",
        "preview_note": "Previews play the first {seconds} seconds. The download has the full tracks.",
        "download_zip": "Download ZIP",
        "err_empty_url": "Enter a link first.",
        "err_invalid_url": "That link doesn't look valid. Check it and try again.",
        "err_no_file": "Choose a file to upload first.",
        "err_failed": "Something went wrong. Check the details below and try again.",
        "err_details": "Details",
        "upload": "Choose file",
        "unit_min": "min",
        "unit_sec": "s",
    },
    "it": {
        "title": "Separa le tracce audio",
        "subtitle": "Voce, batteria, basso e altro in file separati.",
        "language": "Lingua",
        "step_source": "Sorgente",
        "src_url": "Link",
        "src_file": "File",
        "url_placeholder": "https://www.youtube.com/watch?v=...",
        "step_stems": "Tracce",
        "stems_2": "2 tracce",
        "stems_4": "4 tracce",
        "stems_6": "6 tracce",
        "hint_2": "Voce e base. Ideale per il karaoke.",
        "hint_4": "Voce, batteria, basso e altri strumenti.",
        "hint_6": "Aggiunge chitarra e piano alle quattro tracce.",
        "step_format": "Formato",
        "fmt_wav": "WAV (qualità massima)",
        "fmt_mp3": "MP3 (più leggero)",
        "go": "Separa audio",
        "legal": "Usa solo contenuti di cui hai i diritti.",
        "theme_dark": "Scuro",
        "theme_light": "Chiaro",
        "stage_prepare": "Preparo l'audio…",
        "stage_separate": "Separo le tracce. È la parte più lenta…",
        "stage_convert": "Converto in MP3…",
        "stage_zip": "Preparo i file…",
        "stage_done": "Fatto",
        "done_in": "Fatto in {time}",
        "preview_note": "Le anteprime riproducono i primi {seconds} secondi. Il download contiene le tracce complete.",
        "download_zip": "Scarica ZIP",
        "err_empty_url": "Inserisci prima un link.",
        "err_invalid_url": "Questo link non sembra valido. Controllalo e riprova.",
        "err_no_file": "Scegli prima un file da caricare.",
        "err_failed": "Qualcosa è andato storto. Guarda i dettagli qui sotto e riprova.",
        "err_details": "Dettagli",
        "upload": "Scegli file",
        "unit_min": "min",
        "unit_sec": "s",
    },
    "de": {
        "title": "Audiospuren trennen",
        "subtitle": "Gesang, Schlagzeug, Bass und mehr als einzelne Dateien.",
        "language": "Sprache",
        "step_source": "Quelle",
        "src_url": "Link",
        "src_file": "Datei",
        "url_placeholder": "https://www.youtube.com/watch?v=...",
        "step_stems": "Spuren",
        "stems_2": "2 Spuren",
        "stems_4": "4 Spuren",
        "stems_6": "6 Spuren",
        "hint_2": "Gesang und Begleitung. Ideal für Karaoke.",
        "hint_4": "Gesang, Schlagzeug, Bass und andere Instrumente.",
        "hint_6": "Fügt Gitarre und Klavier zu den vier Spuren hinzu.",
        "step_format": "Format",
        "fmt_wav": "WAV (beste Qualität)",
        "fmt_mp3": "MP3 (kleiner)",
        "go": "Audio trennen",
        "legal": "Verwende nur Inhalte, für die du die Rechte hast.",
        "theme_dark": "Dunkel",
        "theme_light": "Hell",
        "stage_prepare": "Audio wird vorbereitet…",
        "stage_separate": "Spuren werden getrennt. Das dauert am längsten…",
        "stage_convert": "Wird in MP3 umgewandelt…",
        "stage_zip": "Dateien werden gepackt…",
        "stage_done": "Fertig",
        "done_in": "Fertig in {time}",
        "preview_note": "Die Vorschau spielt die ersten {seconds} Sekunden ab. Der Download enthält die vollständigen Spuren.",
        "download_zip": "ZIP herunterladen",
        "err_empty_url": "Gib zuerst einen Link ein.",
        "err_invalid_url": "Dieser Link sieht ungültig aus. Prüfe ihn und versuche es erneut.",
        "err_no_file": "Wähle zuerst eine Datei zum Hochladen aus.",
        "err_failed": "Etwas ist schiefgelaufen. Sieh dir unten die Details an und versuche es erneut.",
        "err_details": "Details",
        "upload": "Datei wählen",
        "unit_min": "min",
        "unit_sec": "s",
    },
    "fr": {
        "title": "Séparer les pistes audio",
        "subtitle": "Voix, batterie, basse et plus encore dans des fichiers séparés.",
        "language": "Langue",
        "step_source": "Source",
        "src_url": "Lien",
        "src_file": "Fichier",
        "url_placeholder": "https://www.youtube.com/watch?v=...",
        "step_stems": "Pistes",
        "stems_2": "2 pistes",
        "stems_4": "4 pistes",
        "stems_6": "6 pistes",
        "hint_2": "Voix et accompagnement. Idéal pour le karaoké.",
        "hint_4": "Voix, batterie, basse et autres instruments.",
        "hint_6": "Ajoute la guitare et le piano aux quatre pistes.",
        "step_format": "Format",
        "fmt_wav": "WAV (qualité maximale)",
        "fmt_mp3": "MP3 (plus léger)",
        "go": "Séparer l'audio",
        "legal": "N'utilise que des contenus dont tu détiens les droits.",
        "theme_dark": "Sombre",
        "theme_light": "Clair",
        "stage_prepare": "Préparation de l'audio…",
        "stage_separate": "Séparation des pistes. C'est l'étape la plus longue…",
        "stage_convert": "Conversion en MP3…",
        "stage_zip": "Préparation des fichiers…",
        "stage_done": "Terminé",
        "done_in": "Terminé en {time}",
        "preview_note": "Les aperçus lisent les {seconds} premières secondes. Le téléchargement contient les pistes complètes.",
        "download_zip": "Télécharger le ZIP",
        "err_empty_url": "Saisis d'abord un lien.",
        "err_invalid_url": "Ce lien ne semble pas valide. Vérifie-le et réessaie.",
        "err_no_file": "Choisis d'abord un fichier à envoyer.",
        "err_failed": "Une erreur s'est produite. Consulte les détails ci-dessous et réessaie.",
        "err_details": "Détails",
        "upload": "Choisir un fichier",
        "unit_min": "min",
        "unit_sec": "s",
    },
    "es": {
        "title": "Separar pistas de audio",
        "subtitle": "Voz, batería, bajo y más en archivos separados.",
        "language": "Idioma",
        "step_source": "Origen",
        "src_url": "Enlace",
        "src_file": "Archivo",
        "url_placeholder": "https://www.youtube.com/watch?v=...",
        "step_stems": "Pistas",
        "stems_2": "2 pistas",
        "stems_4": "4 pistas",
        "stems_6": "6 pistas",
        "hint_2": "Voz y pista instrumental. Ideal para karaoke.",
        "hint_4": "Voz, batería, bajo y otros instrumentos.",
        "hint_6": "Añade guitarra y piano a las cuatro pistas.",
        "step_format": "Formato",
        "fmt_wav": "WAV (máxima calidad)",
        "fmt_mp3": "MP3 (más ligero)",
        "go": "Separar audio",
        "legal": "Usa solo contenido sobre el que tengas derechos.",
        "theme_dark": "Oscuro",
        "theme_light": "Claro",
        "stage_prepare": "Preparando el audio…",
        "stage_separate": "Separando las pistas. Es la parte más lenta…",
        "stage_convert": "Convirtiendo a MP3…",
        "stage_zip": "Preparando los archivos…",
        "stage_done": "Listo",
        "done_in": "Listo en {time}",
        "preview_note": "Las vistas previas reproducen los primeros {seconds} segundos. La descarga incluye las pistas completas.",
        "download_zip": "Descargar ZIP",
        "err_empty_url": "Introduce primero un enlace.",
        "err_invalid_url": "Este enlace no parece válido. Revísalo e inténtalo de nuevo.",
        "err_no_file": "Elige primero un archivo para subir.",
        "err_failed": "Algo salió mal. Mira los detalles de abajo e inténtalo de nuevo.",
        "err_details": "Detalles",
        "upload": "Elegir archivo",
        "unit_min": "min",
        "unit_sec": "s",
    },
    "pt": {
        "title": "Separar faixas de áudio",
        "subtitle": "Voz, bateria, baixo e mais em arquivos separados.",
        "language": "Idioma",
        "step_source": "Origem",
        "src_url": "Link",
        "src_file": "Arquivo",
        "url_placeholder": "https://www.youtube.com/watch?v=...",
        "step_stems": "Faixas",
        "stems_2": "2 faixas",
        "stems_4": "4 faixas",
        "stems_6": "6 faixas",
        "hint_2": "Voz e base instrumental. Ideal para karaokê.",
        "hint_4": "Voz, bateria, baixo e outros instrumentos.",
        "hint_6": "Adiciona guitarra e piano às quatro faixas.",
        "step_format": "Formato",
        "fmt_wav": "WAV (qualidade máxima)",
        "fmt_mp3": "MP3 (mais leve)",
        "go": "Separar áudio",
        "legal": "Use apenas conteúdo sobre o qual você tem direitos.",
        "theme_dark": "Escuro",
        "theme_light": "Claro",
        "stage_prepare": "Preparando o áudio…",
        "stage_separate": "Separando as faixas. É a parte mais demorada…",
        "stage_convert": "Convertendo para MP3…",
        "stage_zip": "Preparando os arquivos…",
        "stage_done": "Pronto",
        "done_in": "Pronto em {time}",
        "preview_note": "As prévias tocam os primeiros {seconds} segundos. O download tem as faixas completas.",
        "download_zip": "Baixar ZIP",
        "err_empty_url": "Digite um link primeiro.",
        "err_invalid_url": "Este link não parece válido. Confira e tente de novo.",
        "err_no_file": "Escolha primeiro um arquivo para enviar.",
        "err_failed": "Algo deu errado. Veja os detalhes abaixo e tente de novo.",
        "err_details": "Detalhes",
        "upload": "Escolher arquivo",
        "unit_min": "min",
        "unit_sec": "s",
    },
    "zh": {
        "title": "分离音轨",
        "subtitle": "将人声、鼓、贝斯等分成单独的文件。",
        "language": "语言",
        "step_source": "来源",
        "src_url": "链接",
        "src_file": "文件",
        "url_placeholder": "https://www.youtube.com/watch?v=...",
        "step_stems": "音轨",
        "stems_2": "2 个音轨",
        "stems_4": "4 个音轨",
        "stems_6": "6 个音轨",
        "hint_2": "人声和伴奏，适合卡拉OK。",
        "hint_4": "人声、鼓、贝斯和其他乐器。",
        "hint_6": "在四个音轨的基础上增加吉他和钢琴。",
        "step_format": "格式",
        "fmt_wav": "WAV（最佳音质）",
        "fmt_mp3": "MP3（体积更小）",
        "go": "分离音频",
        "legal": "请只使用你拥有权利的内容。",
        "theme_dark": "深色",
        "theme_light": "浅色",
        "stage_prepare": "正在准备音频…",
        "stage_separate": "正在分离音轨，这一步最耗时…",
        "stage_convert": "正在转换为 MP3…",
        "stage_zip": "正在打包文件…",
        "stage_done": "完成",
        "done_in": "已完成，用时 {time}",
        "preview_note": "试听只播放前 {seconds} 秒，下载的文件包含完整音轨。",
        "download_zip": "下载 ZIP",
        "err_empty_url": "请先输入链接。",
        "err_invalid_url": "这个链接似乎无效，请检查后重试。",
        "err_no_file": "请先选择要上传的文件。",
        "err_failed": "出了点问题。请查看下面的详细信息，然后重试。",
        "err_details": "详细信息",
        "upload": "选择文件",
        "unit_min": "分钟",
        "unit_sec": "秒",
    },
    "ar": {
        "title": "فصل المسارات الصوتية",
        "subtitle": "الغناء والطبول والباس وغيرها في ملفات منفصلة.",
        "language": "اللغة",
        "step_source": "المصدر",
        "src_url": "رابط",
        "src_file": "ملف",
        "url_placeholder": "https://www.youtube.com/watch?v=...",
        "step_stems": "المسارات",
        "stems_2": "مساران",
        "stems_4": "4 مسارات",
        "stems_6": "6 مسارات",
        "hint_2": "الغناء والموسيقى المصاحبة. مثالي للكاريوكي.",
        "hint_4": "الغناء والطبول والباس وآلات أخرى.",
        "hint_6": "يضيف الغيتار والبيانو إلى المسارات الأربعة.",
        "step_format": "الصيغة",
        "fmt_wav": "WAV (أعلى جودة)",
        "fmt_mp3": "MP3 (حجم أصغر)",
        "go": "فصل الصوت",
        "legal": "استخدم فقط المحتوى الذي تملك حقوقه.",
        "theme_dark": "داكن",
        "theme_light": "فاتح",
        "stage_prepare": "جارٍ تجهيز الصوت…",
        "stage_separate": "جارٍ فصل المسارات. هذه أطول خطوة…",
        "stage_convert": "جارٍ التحويل إلى MP3…",
        "stage_zip": "جارٍ تجهيز الملفات…",
        "stage_done": "تم",
        "done_in": "تم في {time}",
        "preview_note": "المعاينة تشغّل أول {seconds} ثانية فقط. يحتوي التنزيل على المسارات كاملة.",
        "download_zip": "تنزيل ZIP",
        "err_empty_url": "أدخل رابطًا أولًا.",
        "err_invalid_url": "يبدو أن هذا الرابط غير صالح. تحقق منه وحاول مرة أخرى.",
        "err_no_file": "اختر ملفًا للرفع أولًا.",
        "err_failed": "حدث خطأ ما. اطّلع على التفاصيل أدناه وحاول مرة أخرى.",
        "err_details": "التفاصيل",
        "upload": "اختيار ملف",
        "unit_min": "د",
        "unit_sec": "ث",
    },
}

STEM_LABELS: Dict[str, Dict[str, str]] = {
    "en": {"vocals": "Vocals", "no_vocals": "Backing track", "drums": "Drums",
           "bass": "Bass", "guitar": "Guitar", "piano": "Piano", "other": "Other"},
    "it": {"vocals": "Voce", "no_vocals": "Base", "drums": "Batteria",
           "bass": "Basso", "guitar": "Chitarra", "piano": "Piano", "other": "Altro"},
    "de": {"vocals": "Gesang", "no_vocals": "Begleitung", "drums": "Schlagzeug",
           "bass": "Bass", "guitar": "Gitarre", "piano": "Klavier", "other": "Andere"},
    "fr": {"vocals": "Voix", "no_vocals": "Accompagnement", "drums": "Batterie",
           "bass": "Basse", "guitar": "Guitare", "piano": "Piano", "other": "Autre"},
    "es": {"vocals": "Voz", "no_vocals": "Pista instrumental", "drums": "Batería",
           "bass": "Bajo", "guitar": "Guitarra", "piano": "Piano", "other": "Otro"},
    "pt": {"vocals": "Voz", "no_vocals": "Base instrumental", "drums": "Bateria",
           "bass": "Baixo", "guitar": "Guitarra", "piano": "Piano", "other": "Outro"},
    "zh": {"vocals": "人声", "no_vocals": "伴奏", "drums": "鼓",
           "bass": "贝斯", "guitar": "吉他", "piano": "钢琴", "other": "其他"},
    "ar": {"vocals": "الغناء", "no_vocals": "الموسيقى المصاحبة", "drums": "الطبول",
           "bass": "الباس", "guitar": "الغيتار", "piano": "البيانو", "other": "أخرى"},
}

STEM_ORDER = ["vocals", "no_vocals", "drums", "bass", "guitar", "piano", "other"]


def tr(lang: str, key: str, **kwargs) -> str:
    """Translate ``key``; falls back to English, then to the key itself."""
    table = STRINGS.get(lang) or STRINGS[DEFAULT_LANG]
    text = table.get(key, STRINGS[DEFAULT_LANG].get(key, key))
    return text.format(**kwargs) if kwargs else text


def stem_label(lang: str, stem: str) -> str:
    table = STEM_LABELS.get(lang) or STEM_LABELS[DEFAULT_LANG]
    return table.get(stem, stem.replace("_", " ").capitalize())


def format_duration(seconds: float, lang: str = DEFAULT_LANG) -> str:
    seconds = max(0, int(round(seconds)))
    minutes, sec = divmod(seconds, 60)
    unit_s = tr(lang, "unit_sec")
    if not minutes:
        return f"{sec} {unit_s}"
    return f"{minutes} {tr(lang, 'unit_min')} {sec} {unit_s}"


def is_rtl(lang: str) -> bool:
    return lang in RTL_LANGS


def match_language(tags, supported=None, default: str = DEFAULT_LANG) -> str:
    """Pick a supported language from a browser language list.

    ``tags`` is e.g. ``"fr-CH,fr;q=0.9,en;q=0.8"`` (or a list). The first tag
    whose primary part is supported wins; anything else gives ``default``.
    """
    supported = supported or LANGS
    if not tags:
        return default
    parts = tags.split(",") if isinstance(tags, str) else list(tags)
    for part in parts:
        tag = str(part).split(";")[0].strip().lower().replace("_", "-")
        primary = tag.split("-")[0]
        if primary in supported:
            return primary
    return default


def detect_browser_language(eval_js: Optional[Callable[[str], str]] = None) -> str:
    """Language of the user's browser (Colab), or English if it can't be read."""
    try:
        if eval_js is None:
            from google.colab import output  # only exists on Colab
            eval_js = output.eval_js
        tags = eval_js("navigator.languages ? navigator.languages.join(',') : navigator.language")
    except Exception:
        return DEFAULT_LANG
    return match_language(tags)


# --------------------------------------------------------------------------
# Themes
# --------------------------------------------------------------------------

THEMES: Dict[str, Dict[str, str]] = {
    "dark": {
        "bg": "#1f1f1f", "surface": "#2a2a2a", "border": "#3d3d3d", "text": "#ececec",
        "muted": "#a3a3a3", "accent": "#4c9aff", "primary": "#efefef", "on_primary": "#191919",
        "ok": "#5fd18a", "ok_bg": "#1d3a2a", "danger": "#ff8a80", "danger_bg": "#3d2222",
    },
    "light": {
        "bg": "#fafaf9", "surface": "#ffffff", "border": "#dcdcd8", "text": "#1f1f1f",
        "muted": "#6b6b66", "accent": "#1a6fe0", "primary": "#191919", "on_primary": "#ffffff",
        "ok": "#1e7a43", "ok_bg": "#e3f3e9", "danger": "#b3261e", "danger_bg": "#fbe9e7",
    },
}


def build_css(theme: str = DEFAULT_THEME) -> str:
    """CSS for the whole interface, scoped to ``.ae-root``."""
    c = THEMES.get(theme) or THEMES[DEFAULT_THEME]
    return f"""
.ae-root{{background:{c['bg']};color:{c['text']};border-radius:14px;padding:18px;
  max-width:560px;font-family:system-ui,-apple-system,'Segoe UI',Roboto,sans-serif;
  box-sizing:border-box;border:1px solid {c['border']}}}
.ae-root *{{box-sizing:border-box}}
.ae-root .widget-html-content,.ae-root .widget-label,.ae-root .widget-html{{color:{c['text']}}}
.ae-title{{font-size:20px;font-weight:600;margin:0 0 2px}}
.ae-sub{{font-size:13px;color:{c['muted']};margin:0 0 14px;line-height:1.45}}
.ae-label{{font-size:13px;color:{c['muted']};margin:16px 0 8px;display:flex;align-items:center;gap:8px}}
.ae-num{{width:20px;height:20px;border-radius:50%;background:{c['surface']};border:1px solid {c['border']};
  display:inline-flex;align-items:center;justify-content:center;font-size:12px;color:{c['text']}}}
.ae-hint{{font-size:12px;color:{c['muted']};margin:6px 0 0;line-height:1.4}}
.ae-legal{{font-size:12px;color:{c['muted']};margin:10px 0 0;text-align:center}}
.ae-root .ae-seg button,.ae-root .ae-seg .widget-toggle-button{{background:{c['surface']}!important;
  color:{c['muted']}!important;border:1px solid {c['border']}!important;box-shadow:none!important;
  font-size:13px;height:36px;line-height:34px}}
.ae-root .ae-seg button.mod-active,.ae-root .ae-seg .widget-toggle-button.mod-active{{
  background:{c['bg']}!important;color:{c['text']}!important;border-color:{c['accent']}!important;font-weight:600}}
.ae-root .ae-input input,.ae-root .ae-input .widget-text{{background:{c['surface']}!important;
  color:{c['text']}!important;border:1px solid {c['border']}!important;border-radius:8px;height:38px;padding:0 10px}}
.ae-root .ae-input input:focus{{border-color:{c['accent']}!important;outline:none}}
.ae-root .ae-select select{{background:{c['surface']}!important;color:{c['text']}!important;
  border:1px solid {c['border']}!important;border-radius:8px;height:30px}}
.ae-root button.ae-primary{{background:{c['primary']}!important;color:{c['on_primary']}!important;
  border:0!important;border-radius:10px;height:44px;font-size:15px;font-weight:600;box-shadow:none!important}}
.ae-root button.ae-primary:disabled{{opacity:.55}}
.ae-root button.ae-secondary{{background:{c['surface']}!important;color:{c['text']}!important;
  border:1px solid {c['border']}!important;border-radius:10px;height:40px;box-shadow:none!important}}
.ae-bar{{height:4px;border-radius:2px;background:{c['surface']};margin:8px 0 6px;overflow:hidden}}
.ae-bar>i{{display:block;height:4px;background:{c['accent']};border-radius:2px}}
.ae-bar.ok>i{{background:{c['ok']}}}
.ae-status{{font-size:14px;margin:0}}
.ae-ok{{color:{c['ok']};font-weight:600;font-size:15px;margin:0}}
.ae-err{{background:{c['danger_bg']};color:{c['danger']};border-radius:8px;padding:10px 12px;
  font-size:13px;line-height:1.45;margin-top:12px}}
.ae-err details{{margin-top:6px;color:{c['muted']}}}
.ae-err pre{{white-space:pre-wrap;font-size:12px;margin:6px 0 0;color:{c['text']}}}
.ae-track{{font-size:13px;color:{c['muted']};margin:12px 0 2px}}
.ae-stem{{display:flex;align-items:center;gap:12px;padding:8px 0;border-top:1px solid {c['border']}}}
.ae-stem b{{font-size:14px;font-weight:600;width:96px;flex:none}}
.ae-stem audio{{flex:1;min-width:0;height:34px}}
.ae-note{{font-size:12px;color:{c['muted']};margin:8px 0 0}}
.ae-root.ae-rtl{{direction:rtl;text-align:right}}
.ae-rtl .ae-input input{{direction:ltr;text-align:left}}
"""


# --------------------------------------------------------------------------
# Rendering (pure functions returning HTML strings; all user text is escaped)
# --------------------------------------------------------------------------

def _e(text) -> str:
    return html.escape(str(text), quote=True)


def render_header(lang: str) -> str:
    return (f'<div class="ae-title">{_e(tr(lang, "title"))}</div>'
            f'<div class="ae-sub">{_e(tr(lang, "subtitle"))}</div>')


def render_step_label(lang: str, number: int, key: str) -> str:
    return f'<div class="ae-label"><span class="ae-num">{number}</span>{_e(tr(lang, key))}</div>'


def render_hint(lang: str, stems: int) -> str:
    return f'<div class="ae-hint">{_e(tr(lang, f"hint_{stems}"))}</div>'


def render_progress_html(lang: str, stage: str, fraction: float) -> str:
    pct = int(round(min(max(fraction, 0.0), 1.0) * 100))
    return (f'<p class="ae-status">{_e(tr(lang, "stage_" + stage))}</p>'
            f'<div class="ae-bar" role="progressbar" aria-valuenow="{pct}" aria-valuemin="0" '
            f'aria-valuemax="100"><i style="width:{pct}%"></i></div>')


def render_error_html(lang: str, message_key: str, details: str = "") -> str:
    body = f'<div class="ae-err" role="alert">{_e(tr(lang, message_key))}'
    if details:
        body += (f'<details><summary>{_e(tr(lang, "err_details"))}</summary>'
                 f'<pre>{_e(details)}</pre></details>')
    return body + "</div>"


def render_result_html(lang: str, tracks: Dict[str, List[Tuple[str, Optional[str]]]],
                       elapsed: float) -> str:
    """``tracks`` maps a track name to [(stem name, audio data URI or None)]."""
    out = [f'<p class="ae-ok">{_e(tr(lang, "done_in", time=format_duration(elapsed, lang)))}</p>',
           '<div class="ae-bar ok"><i style="width:100%"></i></div>']
    for track, stems in tracks.items():
        out.append(f'<div class="ae-track">{_e(track)}</div>')
        for stem, uri in stems:
            player = (f'<audio controls preload="none" src="{_e(uri)}"></audio>'
                      if uri else "")
            out.append(f'<div class="ae-stem"><b>{_e(stem_label(lang, stem))}</b>{player}</div>')
    out.append(f'<p class="ae-note">{_e(tr(lang, "preview_note", seconds=PREVIEW_SECONDS))}</p>')
    return "".join(out)


# --------------------------------------------------------------------------
# Results and previews
# --------------------------------------------------------------------------

def list_stems(stems_dir) -> Dict[str, List[Tuple[str, Path]]]:
    """Map each track folder to its stem files, in a stable, friendly order."""
    stems_dir = Path(stems_dir)
    result: Dict[str, List[Tuple[str, Path]]] = {}
    if not stems_dir.is_dir():
        return result
    for track_dir in sorted(p for p in stems_dir.iterdir() if p.is_dir()):
        items = [(f.stem, f) for f in track_dir.glob("*.wav")]
        items.sort(key=lambda it: (STEM_ORDER.index(it[0]) if it[0] in STEM_ORDER else 99, it[0]))
        if items:
            result[track_dir.name] = items
    return result


def make_preview_data_uri(wav, seconds: int = PREVIEW_SECONDS,
                          runner=subprocess.run) -> Optional[str]:
    """Small MP3 preview (first ``seconds``) as a data URI, or None on failure."""
    cmd = ["ffmpeg", "-nostdin", "-v", "error", "-t", str(seconds), "-i", str(wav),
           "-ac", "2", "-ar", "44100", "-b:a", "96k", "-f", "mp3", "pipe:1"]
    try:
        res = runner(cmd, capture_output=True)
    except OSError:
        return None
    if res.returncode != 0 or not res.stdout:
        return None
    return "data:audio/mpeg;base64," + base64.b64encode(res.stdout).decode("ascii")


# --------------------------------------------------------------------------
# Widgets
# --------------------------------------------------------------------------

def build_ui(default_lang: str = "auto", default_theme: str = DEFAULT_THEME,
             work_dir: str = "/content/work", upload_dir: str = "/content/uploads",
             zip_dir: str = "/content", pipeline: Optional[Callable] = None,
             downloader: Optional[Callable[[str], None]] = None, show: bool = True,
             language_detector: Optional[Callable[[], str]] = None):
    """Create the interface. Returns a namespace with ``root`` and the widgets.

    ``default_lang="auto"`` uses the browser language (English if unknown or
    unsupported). ``pipeline``, ``downloader`` and ``language_detector`` can be
    replaced (used by the tests).
    """
    import ipywidgets as w

    pipeline = pipeline or ae.run_pipeline
    if downloader is None:
        def downloader(path: str) -> None:
            from google.colab import files  # only exists on Colab
            files.download(path)

    if default_lang == "auto":
        default_lang = (language_detector or detect_browser_language)()
    state = SimpleNamespace(lang=default_lang if default_lang in LANGS else DEFAULT_LANG,
                            theme=default_theme if default_theme in THEMES else DEFAULT_THEME,
                            zip_path=None)
    T = lambda key, **kw: tr(state.lang, key, **kw)  # noqa: E731
    full = lambda: w.Layout(width="100%")  # one Layout per widget: they must not be shared

    css = w.HTML(layout=w.Layout(height="0px", margin="0"))
    header = w.HTML()
    lang_dd = w.Dropdown(options=[(n, c) for c, n in LANGS.items()], value=state.lang,
                         layout=w.Layout(width="130px", margin="0 8px 0 0"))
    lang_dd.add_class("ae-select")
    theme_tb = w.ToggleButtons(options=[("dark", "dark"), ("light", "light")], value=state.theme,
                               layout=w.Layout(width="auto"))
    theme_tb.add_class("ae-seg")
    top = w.HBox([lang_dd, theme_tb], layout=w.Layout(justify_content="flex-end", margin="0 0 8px 0"))

    lbl1, lbl2, lbl3 = w.HTML(), w.HTML(), w.HTML()
    source_tb = w.ToggleButtons(options=[("", "url"), ("", "file")], value="url", layout=full())
    source_tb.add_class("ae-seg")
    url_in = w.Text(layout=full())
    url_in.add_class("ae-input")
    upload = w.FileUpload(accept="audio/*,video/*", multiple=False, layout=full())
    upload.layout.display = "none"
    stems_tb = w.ToggleButtons(options=[("", 2), ("", 4), ("", 6)], value=2, layout=full())
    stems_tb.add_class("ae-seg")
    hint = w.HTML()
    format_tb = w.ToggleButtons(options=[("", "wav"), ("", "mp3")], value="wav", layout=full())
    format_tb.add_class("ae-seg")
    go = w.Button(layout=w.Layout(width="100%", margin="18px 0 0 0"))
    go.add_class("ae-primary")
    legal = w.HTML()
    status = w.HTML(layout=w.Layout(margin="12px 0 0 0"))
    dl = w.Button(layout=w.Layout(width="100%", margin="10px 0 0 0", display="none"))
    dl.add_class("ae-secondary")

    root = w.VBox([css, top, header, lbl1, source_tb, url_in, upload, lbl2, stems_tb, hint,
                   lbl3, format_tb, go, legal, status, dl], layout=w.Layout(width="100%"))
    root.add_class("ae-root")

    guard = SimpleNamespace(busy=False)

    def set_options(widget, options) -> None:
        """Relabel a selection widget without losing the selected value."""
        value = widget.value
        guard.busy = True
        try:
            widget.options = options
            widget.value = value
        finally:
            guard.busy = False

    def apply_theme() -> None:
        css.value = f"<style>{build_css(state.theme)}</style>"

    def apply_texts() -> None:
        if is_rtl(state.lang):
            root.add_class("ae-rtl")
        else:
            root.remove_class("ae-rtl")
        header.value = render_header(state.lang)
        lbl1.value = render_step_label(state.lang, 1, "step_source")
        lbl2.value = render_step_label(state.lang, 2, "step_stems")
        lbl3.value = render_step_label(state.lang, 3, "step_format")
        set_options(source_tb, [(T("src_url"), "url"), (T("src_file"), "file")])
        set_options(stems_tb, [(T("stems_2"), 2), (T("stems_4"), 4), (T("stems_6"), 6)])
        set_options(format_tb, [(T("fmt_wav"), "wav"), (T("fmt_mp3"), "mp3")])
        set_options(theme_tb, [(T("theme_dark"), "dark"), (T("theme_light"), "light")])
        url_in.placeholder = T("url_placeholder")
        upload.description = T("upload")
        hint.value = render_hint(state.lang, stems_tb.value)
        go.description = T("go")
        dl.description = T("download_zip")
        legal.value = f'<div class="ae-legal">{_e(T("legal"))}</div>'

    def on_lang(change) -> None:
        state.lang = change["new"]
        apply_texts()

    def on_theme(change) -> None:
        if guard.busy:
            return
        state.theme = change["new"]
        apply_theme()

    def on_source(change) -> None:
        if guard.busy:
            return
        use_url = change["new"] == "url"
        url_in.layout.display = "" if use_url else "none"
        upload.layout.display = "none" if use_url else ""
        status.value = ""

    def on_stems(change) -> None:
        if guard.busy:
            return
        hint.value = render_hint(state.lang, change["new"])

    def resolve_source() -> Tuple[Optional[str], Optional[str]]:
        """Return (source, error_key)."""
        if source_tb.value == "url":
            text = url_in.value.strip()
            if not text:
                return None, "err_empty_url"
            if ae.is_http_url(text) or Path(text).expanduser().is_file():
                return text, None
            return None, "err_invalid_url"
        info = ae.first_uploaded(upload.value)
        if info is None:
            return None, "err_no_file"
        os.makedirs(upload_dir, exist_ok=True)
        path = os.path.join(upload_dir, ae.safe_filename(info["name"]))
        with open(path, "wb") as fh:
            fh.write(bytes(info["content"]))
        return path, None

    def on_process(_=None) -> None:
        dl.layout.display = "none"
        source, err = resolve_source()
        if err:
            status.value = render_error_html(state.lang, err)
            return
        go.disabled = True
        started = time.monotonic()

        def progress(stage: str, fraction: float) -> None:
            status.value = render_progress_html(state.lang, stage, fraction)

        try:
            progress("prepare", 0.0)
            zip_path = pipeline(source, stems=stems_tb.value, as_mp3=(format_tb.value == "mp3"),
                                work_dir=work_dir, zip_dir=zip_dir, progress=progress)
            tracks = {}
            for track, items in list_stems(Path(work_dir) / "stems").items():
                tracks[track] = [(stem, make_preview_data_uri(path)) for stem, path in items]
            status.value = render_result_html(state.lang, tracks, time.monotonic() - started)
            state.zip_path = str(zip_path)
            dl.layout.display = ""
        except ae.AudioExtractorError as exc:
            status.value = render_error_html(state.lang, "err_failed", str(exc))
        except Exception as exc:  # unexpected: show it instead of failing silently
            status.value = render_error_html(state.lang, "err_failed", f"{type(exc).__name__}: {exc}")
        finally:
            go.disabled = False

    def on_download(_=None) -> None:
        if state.zip_path:
            downloader(state.zip_path)

    lang_dd.observe(on_lang, names="value")
    theme_tb.observe(on_theme, names="value")
    source_tb.observe(on_source, names="value")
    stems_tb.observe(on_stems, names="value")
    go.on_click(on_process)
    dl.on_click(on_download)

    apply_theme()
    apply_texts()
    if show:
        from IPython.display import display
        display(root)

    return SimpleNamespace(root=root, state=state, status=status, go=go, dl=dl, url=url_in,
                           upload=upload, source=source_tb, stems=stems_tb, format=format_tb,
                           lang=lang_dd, theme=theme_tb, hint=hint, header=header, css=css,
                           process=on_process, download=on_download)
