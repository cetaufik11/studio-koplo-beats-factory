"""
Studio Koplo Beats — Denny Caknan / Pop Jawa Cover Producer (Aransemen Sendiri + Visual 1080p LED + Synced Lyrics)
Usage:
  python build_cover_koplo.py --song negoro_angin --style koplo_modern --preview-start 45 --preview-sec 35 --send-telegram
  python build_cover_koplo.py --all-3-covers --style koplo_modern
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(PROJECT_ROOT))

from core.cover_koplo_engine import produce_koplo_cover_track
from core.koplo_album_renderer import (
    fetch_album_backdrops,
    render_deck_cards_and_thumbnail,
    render_koplo_album_video,
)

COVER_PRESETS = {
    "negoro_angin": {
        "title": "NEGORO ANGIN",
        "subtitle": "Koplo Jawa Aransemen Baru · 125 BPM",
        "ref_audio": PROJECT_ROOT / "referensi_cover" / "01 Negoro Angin.m4a",
        "vocal_stem": PROJECT_ROOT / "output_3cover_vocal_draft" / "stems" / "01_negoro_angin" / "01_negoro_angin_vocals.wav",
        "analysis_json": PROJECT_ROOT / "output_3cover_longform_draft" / "analysis" / "01_negoro_angin_analysis.json",
        "default_style": "koplo_modern",
        "mastering_preset": "koplo_vocal",
    },
    "crito_mustahil": {
        "title": "CRITO MUSTAHIL",
        "subtitle": "Akustik Koplo Aransemen Baru · 84 BPM",
        "ref_audio": PROJECT_ROOT / "referensi_cover" / "02 Crito Mustahil.m4a",
        "vocal_stem": PROJECT_ROOT / "output_3cover_vocal_draft" / "stems" / "02_crito_mustahil" / "02_crito_mustahil_vocals.wav",
        "analysis_json": PROJECT_ROOT / "output_3cover_longform_draft" / "analysis" / "02_crito_mustahil_analysis.json",
        "default_style": "acoustic_koplo",
        "mastering_preset": "koplo_vocal",
    },
    "pulung": {
        "title": "PULUNG",
        "subtitle": "DJ Koplo Full Bass Aransemen Baru · 125 BPM",
        "ref_audio": PROJECT_ROOT / "referensi_cover" / "03 Pulung.mp3",
        "vocal_stem": PROJECT_ROOT / "output_3cover_vocal_draft" / "stems" / "03_pulung" / "03_pulung_vocals.wav",
        "analysis_json": PROJECT_ROOT / "output_3cover_longform_draft" / "analysis" / "03_pulung_analysis.json",
        "default_style": "dj_koplo_full_bass",
        "mastering_preset": "koplo_horeg",
    },
}


def _fmt_ass_time(sec: float) -> str:
    sec = max(0.0, float(sec))
    h = int(sec // 3600)
    m = int((sec % 3600) // 60)
    s = sec % 60
    return f"{h}:{m:02d}:{s:05.2f}"


def build_synced_lyrics_ass(
    vocal_wav: Path,
    out_ass: Path,
    clip_start: float = 0.0,
    clip_dur: float | None = None,
) -> Path | None:
    """Transcribe vocal slice with Whisper and render crisp golden karaoke subtitles above the LED equalizer."""
    try:
        import whisper
    except Exception as exc:
        print(f"  ℹ️ Whisper lokal tidak tersedia ({exc}), skip subtitle lirik.", flush=True)
        return None

    slice_wav = out_ass.with_suffix(".vox_slice.wav")
    cmd = ["ffmpeg", "-nostdin", "-y", "-v", "error"]
    if clip_start > 0:
        cmd += ["-ss", f"{clip_start:.3f}"]
    if clip_dur and clip_dur > 0:
        cmd += ["-t", f"{clip_dur:.3f}"]
    cmd += ["-i", str(vocal_wav), "-ac", "1", "-ar", "16000", str(slice_wav)]
    subprocess.run(cmd, check=True)

    try:
        model = whisper.load_model("base")
        res = model.transcribe(str(slice_wav), language="id", fp16=False)
        segments = res.get("segments") or []
    finally:
        slice_wav.unlink(missing_ok=True)

    if not segments:
        return None

    font_name = "Arial" if sys.platform == "win32" else "DejaVu Sans"
    header = f"""[Script Info]
Title: Studio Koplo Beats Cover Lyrics
ScriptType: v4.00+
PlayResX: 1920
PlayResY: 1080
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Lyric,{font_name},46,&H0066E0FF,&H00FFFFFF,&H00000000,&HAA000000,-1,0,0,0,100,100,1,0,1,4,2,1,96,820,428,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines: list[str] = []
    for seg in segments:
        txt = str(seg.get("text") or "").strip()
        if not txt or len(txt) < 2:
            continue
        st = float(seg.get("start", 0.0))
        en = float(seg.get("end", st + 2.5))
        safe_txt = txt.replace("{", "(").replace("}", ")")
        lines.append(
            f"Dialogue: 0,{_fmt_ass_time(st)},{_fmt_ass_time(en)},Lyric,,0,0,0,,{{\\fad(160,160)}}{safe_txt}"
        )
    if not lines:
        return None
    out_ass.write_text(header + "\n".join(lines) + "\n", encoding="utf-8")
    print(f"  🎤 Lirik karaoke sinkron siap: {len(lines)} baris", flush=True)
    return out_ass


def send_video_telegram(video_path: Path, caption: str) -> None:
    import requests

    bot_dir = Path(r"C:\Users\DELL\youtube_projects\data_nusantara\telegram_bot")
    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.getenv("TELEGRAM_CHAT_ID", "").strip()
    if not token and (bot_dir / "bot_token.txt").exists():
        token = (bot_dir / "bot_token.txt").read_text(encoding="utf-8").strip()
    if not chat_id and (bot_dir / "user_prefs.json").exists():
        prefs = json.loads((bot_dir / "user_prefs.json").read_text(encoding="utf-8"))
        for k in prefs.keys():
            if str(k).lstrip("-").isdigit():
                chat_id = str(k)
                break
    if not token or not chat_id:
        print("  ⚠️ Telegram token/chat_id tidak ditemukan.", flush=True)
        return

    with video_path.open("rb") as vf:
        resp = requests.post(
            f"https://api.telegram.org/bot{token}/sendVideo",
            data={
                "chat_id": chat_id,
                "caption": caption[:1000],
                "supports_streaming": "true",
                "width": "1920",
                "height": "1080",
            },
            files={"video": (video_path.name, vf, "video/mp4")},
            timeout=180,
        )
    rj = resp.json()
    print(f"  📨 Telegram sendVideo ok={rj.get('ok')} | message_id={(rj.get('result') or {}).get('message_id')}", flush=True)


def main() -> int:
    ap = argparse.ArgumentParser(description="Studio Koplo Beats — Cover Producer (Aransemen Sendiri)")
    ap.add_argument("--song", choices=list(COVER_PRESETS.keys()), default="negoro_angin")
    ap.add_argument("--style", choices=("koplo_modern", "dj_koplo_full_bass", "acoustic_koplo"), default="")
    ap.add_argument("--vocal-mode", choices=("original_clean", "ai_female_bright", "ai_male_deep", "instrumental"), default="original_clean")
    ap.add_argument("--preview-start", type=float, default=0.0, help="Detik mulai cuplikan preview (0 = penuh)")
    ap.add_argument("--preview-sec", type=float, default=0.0, help="Durasi cuplikan preview (0 = penuh)")
    ap.add_argument("--fps", type=int, default=24)
    ap.add_argument("--out-dir", default="output_cover_studio")
    ap.add_argument("--send-telegram", action="store_true")
    args = ap.parse_args()

    preset = COVER_PRESETS[args.song]
    style = args.style or preset["default_style"]
    out_dir = (PROJECT_ROOT / args.out_dir / args.song).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    master_wav = out_dir / f"{args.song}_{style}_master.wav"
    clip_dur = args.preview_sec if args.preview_sec > 0 else None

    meta = produce_koplo_cover_track(
        ref_audio=preset["ref_audio"],
        out_master_wav=master_wav,
        work_dir=out_dir / "work",
        vocal_stem_wav=preset["vocal_stem"],
        analysis_json=preset["analysis_json"],
        style=style,
        vocal_mode=args.vocal_mode,
        mastering_preset=preset["mastering_preset"],
        clip_start_sec=args.preview_start,
        clip_dur_sec=clip_dur,
    )

    # Also build synced lyrics if vocal is active
    ass_path = None
    if args.vocal_mode != "instrumental" and preset["vocal_stem"].exists():
        ass_path = build_synced_lyrics_ass(
            preset["vocal_stem"],
            out_dir / f"{args.song}_lyrics.ass",
            clip_start=args.preview_start,
            clip_dur=clip_dur,
        )

    # Build upgraded 1080p Studio Deck (24fps LED Spectrum + Spinning Vinyl + Synced Lyrics)
    tracks = [
        {
            "title": preset["title"],
            "subtitle": f"{preset['subtitle']} · Studio Koplo Beats",
            "bpm": int(round(meta["bpm"])),
        },
        {"title": "CRITO MUSTAHIL", "subtitle": "Akustik Koplo · 84 BPM", "bpm": 84},
        {"title": "PULUNG", "subtitle": "DJ Koplo Full Bass · 125 BPM", "bpm": 125},
    ]
    # Put active song first if different
    if args.song != "negoro_angin":
        tracks = [tracks[0]]
    chapters = [{"start_sec": 0.0, "title": preset["title"]}]
    album = {
        "album_title": "COVER POP JAWA KOPLO ARANSEMEN BARU · STUDIO KOPLO BEATS",
        "palette": "gold_crimson",
        "thumb_kicker": "COVER KOPLO ARANSEMEN BARU",
        "thumb_main_1": preset["title"],
        "thumb_main_2": "KOPLO FULL BASS",
        "thumb_badge": f"{int(round(meta['bpm']))} BPM · 48kHz STUDIO",
    }

    bg_paths = fetch_album_backdrops(tracks, out_dir / "backdrops")
    deck_pngs = render_deck_cards_and_thumbnail(
        album=album,
        tracks=tracks,
        chapters=chapters,
        bg_paths=bg_paths,
        out_dir=out_dir / "decks",
        thumb_jpg=out_dir / f"{args.song}_thumb.jpg",
        max_decks=1,
    )

    out_mp4 = out_dir / f"{args.song}_{style}_1080p.mp4"
    render_koplo_album_video(
        deck_pngs=deck_pngs,
        chapters=chapters,
        master_audio=master_wav,
        total_dur=meta["duration_sec"],
        out_mp4=out_mp4,
        fps=args.fps,
        ass_path=ass_path,
    )

    print(f"\n✅ COVER STUDIO SELESAI: {out_mp4}", flush=True)
    if args.send_telegram:
        cap = (
            f"🎵 PREVIEW COVER KOPLO ARANSEMEN BARU — {preset['title']}\n"
            f"- Gaya Aransemen: {style} ({meta['bpm']:.0f} BPM, kunci {meta['key']})\n"
            f"- Instrumen 100% Baru: Gitar Akustik Karplus-Strong + Kendang Kempul/Ketipung Koplo + Sub-Bass Sidechain + Rhodes\n"
            f"- Visual Baru: 1080p 24fps LED Spectrum Glow + Spinning Vinyl + Lirik Karaoke Sinkron"
        )
        send_video_telegram(out_mp4, cap)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
