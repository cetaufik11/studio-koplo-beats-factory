"""
Studio Koplo Beats — Cover Producer CLI (Versi C Engine: Koplo + Jazz Guitar + Felt Vibrating Bass + Javanese Gamelan)
Thin, convenient CLI wrapper around `auto_cover_pipeline.py` & `core/cover_koplo_engine.py`.
Usage:
  python build_cover_koplo.py --song negoro_angin --preview-start 51.088 --preview-sec 38.406
  python build_cover_koplo.py --input "referensi_cover/Lagu Baru.mp3" --artist "Denny Caknan"
  python build_cover_koplo.py --scan-folder --max-items 1 --upload --privacy unlisted
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(PROJECT_ROOT))

from auto_cover_pipeline import _clean_song_title, process_single_cover

COVER_PRESETS = {
    "negoro_angin": {
        "title": "Negoro Angin",
        "artist": "Denny Caknan",
        "ref_audio": PROJECT_ROOT / "referensi_cover" / "01 Negoro Angin.m4a",
        "default_style": "koplo_jazz_gamelan",
    },
    "crito_mustahil": {
        "title": "Crito Mustahil",
        "artist": "GuyonWaton",
        "ref_audio": PROJECT_ROOT / "referensi_cover" / "02 Crito Mustahil.m4a",
        "default_style": "koplo_jazz_gamelan",
    },
    "pulung": {
        "title": "Pulung",
        "artist": "Pop Jawa",
        "ref_audio": PROJECT_ROOT / "referensi_cover" / "03 Pulung.mp3",
        "default_style": "koplo_jazz_gamelan",
    },
}


def main() -> int:
    ap = argparse.ArgumentParser(description="Studio Koplo Beats — Cover Producer v3 (Versi C Engine)")
    ap.add_argument("--song", choices=list(COVER_PRESETS.keys()), default="negoro_angin")
    ap.add_argument("--input", default="", help="Override dengan file audio lokal lain (.mp3/.m4a/.wav)")
    ap.add_argument("--title", default="")
    ap.add_argument("--artist", default="")
    ap.add_argument(
        "--style",
        choices=("koplo_jazz_gamelan", "koplo_modern", "acoustic_koplo", "dj_koplo_full_bass"),
        default="koplo_jazz_gamelan",
    )
    ap.add_argument("--vocal-mode", choices=("original_clean", "instrumental"), default="original_clean")
    ap.add_argument("--preview-start", type=float, default=0.0)
    ap.add_argument("--preview-sec", type=float, default=0.0)
    ap.add_argument("--fps", type=int, default=24)
    ap.add_argument("--out-dir", default="output_cover_studio")
    ap.add_argument("--audio-only", action="store_true")
    ap.add_argument("--no-short", action="store_true")
    ap.add_argument("--no-lyrics", action="store_true")
    ap.add_argument("--upload", action="store_true")
    ap.add_argument("--privacy", choices=("unlisted", "private", "public"), default="unlisted")
    ap.add_argument("--notify-telegram", action="store_true")
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()

    if args.input.strip():
        ref_audio = Path(args.input).resolve()
        title = args.title.strip() or _clean_song_title(ref_audio.name)
        artist = args.artist.strip()
        style = args.style
    else:
        preset = COVER_PRESETS[args.song]
        ref_audio = preset["ref_audio"]
        title = args.title.strip() or preset["title"]
        artist = args.artist.strip() or preset["artist"]
        style = args.style or preset["default_style"]

    process_single_cover(
        ref_audio=ref_audio,
        song_title=title,
        original_artist=artist,
        style=style,
        vocal_mode=args.vocal_mode,
        out_root=(PROJECT_ROOT / args.out_dir).resolve(),
        fps=args.fps,
        make_short=not args.no_short,
        make_lyrics=not args.no_lyrics,
        upload=args.upload,
        privacy=args.privacy,
        notify_telegram=args.notify_telegram,
        preview_start=args.preview_start,
        preview_sec=args.preview_sec,
        audio_only=args.audio_only,
        force=args.force,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
