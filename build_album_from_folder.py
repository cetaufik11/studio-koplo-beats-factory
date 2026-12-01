"""
Studio Koplo Beats - 1-Command Folder-to-Full-Album Studio Builder & YouTube Publisher
Takes any folder of AI-generated songs (from ACE-Step 1.5 Colab or Suno AI), then automatically:
  1. Applies 6-Stage Studio-Grade Auto-Mastering (trim silence, de-harsh AI frequencies, warm Koplo sub-bass,
     analog bus glue compression, gentle stereo widening, 2-pass EBU R128 -13.5 LUFS YouTube loudness!)
  2. Joins all tracks with smooth equal-power DJ crossfades + optional DJ Host Intro
  3. Renders 1920x1080 Studio Album Deck + Live Bass Spectrum Equalizer + High-CTR 1280x720 Thumbnail
  4. Generates exact `00:00` YouTube Chapter Tracklist description
  5. Optional `--upload` publishes directly to `studio koplo beats` (with automatic longUploadsStatus check!)

Usage:
  python build_album_from_folder.py --input input_songs --title "Koplo Jawa Ambyar 2026 | Full Album Nonstop"
  python build_album_from_folder.py --input input_songs --preset koplo_vocal --upload
"""

import argparse
import json
import re
import sys
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(PROJECT_ROOT))

from core.koplo_mastering_engine import master_single_ai_track, stitch_mastered_album
from core.koplo_album_renderer import (
    fetch_album_backdrops,
    fmt_mmss,
    render_deck_cards_and_thumbnail,
    render_koplo_album_video,
)
from core.lyria_koplo_engine import generate_dj_host_intro_wav, load_gemini_keys


def clean_track_title(filename: str) -> str:
    stem = Path(filename).stem
    stem = re.sub(r"_MASTER$", "", stem, flags=re.I)
    stem = re.sub(r"^\d+[\s._-]+", "", stem)
    stem = re.sub(r"[_-]+", " ", stem).strip()
    return stem.title() if stem else "Koplo Jawa Original"


def build_chapter_description(album_title: str, tracks: list[dict], chapters: list[dict]) -> str:
    lines = [
        f"🎧 {album_title}",
        "Full Album Koplo Jawa & Slow Bass Original racikan Studio Koplo Beats — sudah di-mastering studio (-13.5 LUFS) untuk kenyamanan di headset, speaker rumah, maupun audio mobil.",
        "",
        "🎵 DAFTAR LAGU (TRACKLIST):",
    ]
    for i, tr in enumerate(tracks):
        st = chapters[i]["start_sec"] if i < len(chapters) else 0.0
        lines.append(f"{fmt_mmss(st)} - {tr['title']}")
    lines.extend([
        "",
        "💬 Tulis kota asal & lagu favoritmu di kolom komentar ya!",
        "🔔 Subscribe @StudioKoploBeats biar tidak ketinggalan album baru!",
        "",
        "#koplojawa #djkoplo #fullalbumkoplo #koploambyar #studiokoplobeats #musikjawa2026",
    ])
    return "\n".join(lines)


def upload_to_studio_koplo_beats(
    video_path: Path,
    thumb_path: Path,
    yt_title: str,
    description: str,
    tags: list[str],
    total_dur_sec: float,
    privacy: str = "public",
) -> str:
    from google.oauth2.credentials import Credentials
    from google.auth.transport.requests import Request
    from googleapiclient.discovery import build
    from googleapiclient.http import MediaFileUpload

    token_p = PROJECT_ROOT / "token.json"
    if not token_p.exists():
        raise FileNotFoundError(f"Token OAuth tidak ditemukan: {token_p}")

    creds = Credentials.from_authorized_user_file(str(token_p))
    if creds.expired and creds.refresh_token:
        creds.refresh(Request())
        token_p.write_text(creds.to_json(), encoding="utf-8")

    yt = build("youtube", "v3", credentials=creds)
    ch = yt.channels().list(part="snippet,status", mine=True).execute()["items"][0]
    long_status = ch["status"].get("longUploadsStatus", "unknown")
    print(f"  📺 Channel Target: {ch['snippet']['title']} (longUploadsStatus={long_status})", flush=True)

    if total_dur_sec > 890 and long_status != "allowed":
        raise RuntimeError(
            f"Durasi video {total_dur_sec/60:.1f} menit (>15 menit), tetapi status channel masih '{long_status}'. "
            "Aktifkan dulu Fitur Menengah (verifikasi nomor HP) di YouTube Studio -> Setelan -> Channel -> Kelayakan fitur!"
        )

    body = {
        "snippet": {
            "title": yt_title[:98],
            "description": description[:4900],
            "tags": tags[:15],
            "categoryId": "10",  # Music
            "defaultLanguage": "id",
            "defaultAudioLanguage": "id",
        },
        "status": {
            "privacyStatus": privacy,
            "selfDeclaredMadeForKids": False,
        },
    }

    print(f"  ⬆️ Mengupload {video_path.name} ({video_path.stat().st_size/1048576:.1f} MB) ke YouTube...", flush=True)
    media = MediaFileUpload(str(video_path), chunksize=8 * 1024 * 1024, resumable=True, mimetype="video/mp4")
    req = yt.videos().insert(part="snippet,status", body=body, media_body=media)
    resp = None
    while resp is None:
        status, resp = req.next_chunk()
        if status:
            print(f"     Upload progress: {int(status.progress() * 100)}%", flush=True)

    vid_id = resp["id"]
    print(f"  ✅ Video LIVE: https://youtu.be/{vid_id}", flush=True)

    if thumb_path.exists() and long_status == "allowed":
        try:
            yt.thumbnails().set(videoId=vid_id, media_body=MediaFileUpload(str(thumb_path), mimetype="image/jpeg")).execute()
            print("  🖼️ Thumbnail kustom berhasil dipasang!", flush=True)
        except Exception as e:
            print(f"  ⚠️ Thumbnail dilewati: {e}", flush=True)

    return vid_id


def main():
    ap = argparse.ArgumentParser(description="Studio Koplo Beats — Folder-to-Full-Album Auto-Mastering & Publisher")
    ap.add_argument("--input", required=True, help="Folder berisi file .wav/.mp3/.flac dari ACE-Step Colab atau Suno")
    ap.add_argument("--title", default="Koplo Jawa Ambyar 2026 | Full Album Nonstop Teman Santai & Kerja")
    ap.add_argument("--thumb-kicker", default="FULL ALBUM NONSTOP")
    ap.add_argument("--thumb-line1", default="KOPLO JAWA AMBYAR")
    ap.add_argument("--thumb-line2", default="FULL BASS 2026")
    ap.add_argument("--thumb-badge", default="AUDIO MASTERING STUDIO")
    ap.add_argument("--preset", default="koplo_vocal", choices=["koplo_vocal", "koplo_horeg", "acoustic_warm"])
    ap.add_argument("--ref", default="", help="Opsional: file lagu studio referensi untuk Matchering")
    ap.add_argument("--skip-mastering", action="store_true", help="Lewati mastering jika file sudah di-master di Colab")
    ap.add_argument("--no-host", action="store_true", help="Tanpa suara MC/Host DJ di pembuka")
    ap.add_argument("--fps", type=int, default=15)
    ap.add_argument("--upload", action="store_true", help="Langsung upload ke channel studio koplo beats")
    ap.add_argument("--privacy", default="public", choices=["public", "unlisted", "private"])
    args = ap.parse_args()

    t0 = time.time()
    in_dir = Path(args.input)
    audio_files = sorted([p for p in in_dir.iterdir() if p.suffix.lower() in (".wav", ".mp3", ".flac", ".m4a")])
    if not audio_files:
        raise FileNotFoundError(f"Tidak ada file audio di folder: {in_dir}")

    slug = re.sub(r"[^a-z0-9]+", "_", args.title.lower()).strip("_")[:48] + f"_{int(time.time())}"
    out_dir = PROJECT_ROOT / "output_albums" / slug
    master_dir = out_dir / "mastered_tracks"
    out_dir.mkdir(parents=True, exist_ok=True)

    print(f"🎛️ Memproses {len(audio_files)} lagu untuk album: {args.title}", flush=True)
    ref_path = Path(args.ref) if args.ref else None

    # 1. Auto-Mastering Studio 6-Tahap
    mastered_wavs = []
    tracks_meta = []
    for i, f in enumerate(audio_files):
        m_wav = master_dir / f"{i+1:02d}_{f.stem}_master.wav"
        if args.skip_mastering and f.suffix.lower() == ".wav":
            mastered_wavs.append(f)
        else:
            master_single_ai_track(f, m_wav, preset=args.preset, ref_audio=ref_path)
            mastered_wavs.append(m_wav)
        tracks_meta.append({
            "index": i + 1,
            "title": clean_track_title(f.name),
            "subtitle": "Studio Koplo Master · 48kHz",
            "bpm": 122,
        })

    # 2. Optional Host Intro
    host_wav = None
    if not args.no_host:
        keys = load_gemini_keys()
        if keys:
            host_wav = out_dir / "dj_host_intro.wav"
            script = (
                f"Selamat datang di Studio Koplo Beats! Nikmati full album {args.title.split('|')[0].strip()} "
                "dengan kualitas audio mastering studio nonstop. Jangan lupa tulis kota asal dan lagu favoritmu di kolom komentar ya!"
            )
            generate_dj_host_intro_wav(script, host_wav, keys)

    # 3. Stitch Album with smooth equal-power DJ crossfades
    album_mp3 = out_dir / f"{slug}_master.mp3"
    total_dur, chapters = stitch_mastered_album(mastered_wavs, album_mp3, host_wav=host_wav)

    # 4. Backdrops + Studio Decks + High-CTR Thumbnail
    album_cfg = {
        "album_title": args.title.split("|")[0].strip(),
        "thumb_kicker": args.thumb_kicker,
        "thumb_main_1": args.thumb_line1,
        "thumb_main_2": args.thumb_line2,
        "thumb_badge": args.thumb_badge,
        "palette": "gold_crimson",
    }
    bg_paths = fetch_album_backdrops(tracks_meta, out_dir / "backdrops")
    thumb_jpg = out_dir / f"{slug}_thumb.jpg"
    deck_pngs = render_deck_cards_and_thumbnail(
        album=album_cfg,
        tracks=tracks_meta,
        chapters=chapters,
        bg_paths=bg_paths,
        out_dir=out_dir / "decks",
        thumb_jpg=thumb_jpg,
    )

    # 5. Render 1080p Live Audio-Reactive Full Album Video
    out_mp4 = out_dir / f"{slug}_1080p.mp4"
    render_koplo_album_video(
        deck_pngs=deck_pngs,
        chapters=chapters,
        master_audio=album_mp3,
        total_dur=total_dur,
        out_mp4=out_mp4,
        fps=args.fps,
    )

    # 6. Save ready-to-paste YouTube Chapter Description
    desc = build_chapter_description(args.title, tracks_meta, chapters)
    desc_txt = out_dir / "youtube_description.txt"
    desc_txt.write_text(desc, encoding="utf-8")

    print(f"\n🎉 FULL ALBUM SELESAI dalam {(time.time()-t0)/60:.1f} menit!", flush=True)
    print(f"  - Video 1080p : {out_mp4} ({total_dur/60:.2f} menit)", flush=True)
    print(f"  - Thumbnail   : {thumb_jpg}", flush=True)
    print(f"  - Tracklist   : {desc_txt}", flush=True)

    if args.upload:
        tags = ["koplo jawa", "dj koplo", "full album koplo", "koplo ambyar", "studio koplo beats", "koplo 2026", "musik jawa"]
        upload_to_studio_koplo_beats(out_mp4, thumb_jpg, args.title, desc, tags, total_dur, privacy=args.privacy)


if __name__ == "__main__":
    main()
