"""
Studio Koplo Beats — Automated Cover Koplo Factory (Versi C Engine: Koplo + Jazz Guitar + Felt Vibrating Bass + Javanese Gamelan)
Supports BOTH Local Folder/Scheduled Automation AND GitHub Actions Cloud Automation:
  - Inputs:
      1) --input <audio_file>                 (single local MP3/M4A/WAV/FLAC)
      2) --scan-dir referensi_cover           (auto-discovers next unprocessed cover songs in folder)
      3) --telegram-file-id <file_id>         (downloads reference audio privately from Telegram Bot API on cloud)
      4) --queue-json cover_queue.json        (processes next pending item in queue; exits cleanly if empty)
  - Produces per song:
      * 48kHz Versi C Master Audio (WAV + 256k MP3) with anti-clipping QA JSON (-12.83 LUFS, TP <= -1.2 dBTP)
      * Synced Karaoke Lyrics (.ass) via local Whisper or Groq Whisper API (graceful fallback if unavailable)
      * 1080p 24fps Studio Deck Video (Spinning Vinyl + Glowing Segmented LED Spectrum + Synced Lyrics)
      * High-CTR 1280x720 Cover Thumbnail
      * Optional 9:16 24fps Reff-Drop YouTube Short linking back to the Full Cover
      * Optional YouTube Auto-Upload (default privacy = `unlisted` so Content ID checks run before going public!)
      * Deduplication history persisted in `cover_history.json` (never double-uploads!)
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(PROJECT_ROOT))

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

from core.cover_koplo_engine import produce_koplo_cover_track
from core.koplo_album_renderer import (
    fetch_album_backdrops,
    fmt_mmss,
    render_deck_cards_and_thumbnail,
    render_koplo_album_video,
    render_koplo_short_video,
)

AUDIO_EXTS = {".mp3", ".m4a", ".wav", ".flac", ".ogg", ".opus", ".aac"}
HISTORY_FILE = PROJECT_ROOT / "cover_history.json"
DEFAULT_QUEUE_FILE = PROJECT_ROOT / "cover_queue.json"

STYLE_LABELS = {
    "koplo_jazz_gamelan": "Koplo Jawa · Jazz Guitar · Gamelan · Full Bass Getar",
    "koplo_modern": "Koplo Modern · Jazz Comping · Full Bass",
    "acoustic_koplo": "Akustik Koplo Yogyakarta · Gamelan Halus",
    "dj_koplo_full_bass": "DJ Koplo Full Bass · Gamelan Reff",
}


def _slugify(text: str) -> str:
    s = re.sub(r"^\d+[\s._-]+", "", text.strip())
    s = re.sub(r"[^a-zA-Z0-9]+", "_", s).strip("_").lower()
    return s or f"cover_{int(time.time())}"


def _clean_song_title(raw_name: str) -> str:
    s = Path(raw_name).stem
    s = re.sub(r"^\d+[\s._-]+", "", s).strip()
    s = re.sub(r"[_]+", " ", s).strip()
    return s.title() if s.islower() else s


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest().upper()


def _load_history() -> list[dict[str, Any]]:
    if HISTORY_FILE.exists():
        try:
            data = json.loads(HISTORY_FILE.read_text(encoding="utf-8"))
            if isinstance(data, list):
                return data
        except Exception:
            pass
    return []


def _save_history(entries: list[dict[str, Any]]) -> None:
    HISTORY_FILE.write_text(json.dumps(entries, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def _get_telegram_creds() -> tuple[str, str]:
    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.getenv("TELEGRAM_CHAT_ID", "").strip()
    bot_dir = Path(r"C:\Users\DELL\youtube_projects\data_nusantara\telegram_bot")
    if not token and (bot_dir / "bot_token.txt").exists():
        token = (bot_dir / "bot_token.txt").read_text(encoding="utf-8").strip()
    if not chat_id and (bot_dir / "user_prefs.json").exists():
        try:
            prefs = json.loads((bot_dir / "user_prefs.json").read_text(encoding="utf-8"))
            for k in prefs.keys():
                if str(k).lstrip("-").isdigit():
                    chat_id = str(k)
                    break
        except Exception:
            pass
    return token, chat_id


def _download_telegram_file(file_id: str, out_dir: Path, slug_hint: str = "tg_cover") -> Path:
    import httpx

    token, _ = _get_telegram_creds()
    if not token:
        raise RuntimeError("TELEGRAM_BOT_TOKEN tidak ditemukan untuk mengunduh file_id cover.")
    out_dir.mkdir(parents=True, exist_ok=True)
    with httpx.Client(timeout=120.0) as client:
        r = client.get(f"https://api.telegram.org/bot{token}/getFile", params={"file_id": file_id})
        r.raise_for_status()
        rj = r.json()
        if not rj.get("ok"):
            raise RuntimeError(f"Telegram getFile gagal: {rj.get('description')}")
        file_path = rj["result"]["file_path"]
        ext = Path(file_path).suffix or ".mp3"
        dest = out_dir / f"{_slugify(slug_hint)}{ext}"
        dl = client.get(f"https://api.telegram.org/file/bot{token}/{file_path}")
        dl.raise_for_status()
        dest.write_bytes(dl.content)
    print(f"  📥 Audio referensi diunduh dari Telegram: {dest.name} ({dest.stat().st_size / 1024:.0f} KB)", flush=True)
    return dest


def _notify_telegram(text: str, photo_path: Path | None = None) -> None:
    import httpx

    token, chat_id = _get_telegram_creds()
    if not token or not chat_id:
        print("  ℹ️ Telegram env tidak tersedia, skip notifikasi.", flush=True)
        return
    try:
        with httpx.Client(timeout=60.0) as client:
            if photo_path and photo_path.exists():
                with photo_path.open("rb") as pf:
                    resp = client.post(
                        f"https://api.telegram.org/bot{token}/sendPhoto",
                        data={"chat_id": chat_id, "caption": text[:1000]},
                        files={"photo": (photo_path.name, pf, "image/jpeg")},
                    )
            else:
                resp = client.post(
                    f"https://api.telegram.org/bot{token}/sendMessage",
                    data={"chat_id": chat_id, "text": text[:3900]},
                )
            rj = resp.json()
            print(f"  📨 Telegram notify ok={rj.get('ok')} | message_id={(rj.get('result') or {}).get('message_id')}", flush=True)
    except Exception as exc:
        print(f"  ⚠️ Gagal kirim notifikasi Telegram: {exc}", flush=True)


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
    """Build synced karaoke .ass lyrics via Groq Whisper API (fast) or local OpenAI Whisper fallback."""
    slice_mp3 = out_ass.with_suffix(".vox_slice.mp3")
    cmd = ["ffmpeg", "-nostdin", "-y", "-v", "error"]
    if clip_start > 0:
        cmd += ["-ss", f"{clip_start:.3f}"]
    if clip_dur and clip_dur > 0:
        cmd += ["-t", f"{clip_dur:.3f}"]
    cmd += [
        "-i", str(vocal_wav),
        "-af", "highpass=f=100,loudnorm=I=-16:TP=-1.5:LRA=11",
        "-ac", "1", "-ar", "16000", "-c:a", "libmp3lame", "-b:a", "64k", str(slice_mp3),
    ]
    subprocess.run(cmd, check=True)

    segments: list[dict[str, Any]] = []
    try:
        groq_key = os.getenv("GROQ_API_KEY", "").strip()
        if groq_key:
            import httpx
            with slice_mp3.open("rb") as af:
                r = httpx.post(
                    "https://api.groq.com/openai/v1/audio/transcriptions",
                    headers={"Authorization": f"Bearer {groq_key}"},
                    data={"model": "whisper-large-v3-turbo", "response_format": "verbose_json", "language": "id"},
                    files={"file": (slice_mp3.name, af, "audio/mpeg")},
                    timeout=120.0,
                )
            if r.status_code == 200:
                segments = r.json().get("segments") or []

        if not segments:
            try:
                import whisper
                model = whisper.load_model("base")
                res = model.transcribe(
                    str(slice_mp3),
                    language="id",
                    fp16=False,
                    condition_on_previous_text=False,
                    no_speech_threshold=0.85,
                )
                segments = res.get("segments") or []
            except Exception as exc:
                print(f"  ℹ️ Whisper lokal tidak aktif ({type(exc).__name__}), skip subtitle lirik.", flush=True)
    finally:
        slice_mp3.unlink(missing_ok=True)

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
        lines.append(f"Dialogue: 0,{_fmt_ass_time(st)},{_fmt_ass_time(en)},Lyric,,0,0,0,,{{\\fad(160,160)}}{safe_txt}")
    if not lines:
        return None
    out_ass.write_text(header + "\n".join(lines) + "\n", encoding="utf-8")
    print(f"  🎤 Lirik sinkron siap: {len(lines)} baris", flush=True)
    return out_ass


def _build_cover_metadata(
    song_title: str,
    original_artist: str,
    meta: dict[str, Any],
    style: str,
    vocal_mode: str,
) -> dict[str, Any]:
    """Generate clean, high-CTR Indonesian YouTube cover metadata with proper attribution & optional Gemini polish."""
    bpm = int(round(float(meta.get("bpm", 125))))
    key_lbl = meta.get("key") or "B major"
    is_inst = (vocal_mode == "instrumental")
    mode_tag = "Karaoke / Instrumental" if is_inst else "Aransemen Koplo Jazz Gamelan"
    artist_part = f" ({original_artist})" if original_artist else ""

    yt_title = f"{song_title}{artist_part} - Cover Koplo Jazz Gamelan Full Bass Empuk | Studio Koplo Beats"[:98]
    if is_inst:
        yt_title = f"{song_title}{artist_part} - Karaoke Koplo Jazz Gamelan Full Bass | Studio Koplo Beats"[:98]

    short_title = f"REFF GETAR! {song_title} Versi Koplo Jazz + Gamelan Jawa #Shorts #KoploJawa"[:98]

    # Build clean chapter cues from detected Reff entries
    reff_times = [float(t) for t in (meta.get("reff_entry_times") or []) if float(t) < float(meta.get("duration_sec", 0)) - 5.0]
    chapters_txt = ["00:00 - Intro & Pre-Reff (Akustik & Jazz Halus)"]
    for idx, rt in enumerate(reff_times[:3], start=1):
        chapters_txt.append(f"{fmt_mmss(rt)} - Masuk Reff {idx} (Gong Ageng + Bass Getar + Koplo Groove)")

    credit_line = (
        f"🎶 Lagu Asli / Original Song: {song_title}" + (f" — {original_artist}" if original_artist else "")
    )
    desc = "\n".join([
        f"🎧 {yt_title}",
        "",
        credit_line,
        f"🎛️ {mode_tag} oleh Studio Koplo Beats ({bpm} BPM · Kunci {key_lbl})",
        "🔊 Rekomendasi pakai headset atau speaker aktif supaya getaran sub-bass bulat, comping gitar jazz clean, dan sahut-sahutan Gender/Saron + Gong Ageng Jawa makin terasa!",
        "",
        "✨ Detail Aransemen Baru (100% Original Backing):",
        "• Kendang Koplo Jawa organik (Kempul Dut & Ketipung Tak) groove lurus anti-nabrak vokal",
        "• Bass 2 lapis: sub-bass getar bulat (headphone) + harmonik mid-bass hangat (speaker HP)",
        "• Gitar Jazz clean hollowbody bersahutan bergantian dengan Gamelan Jawa (Gender/Saron & Gong Ageng)",
        "• Mastering studio 48kHz anti-clipping",
        "",
        "⏱️ BAGIAN LAGU:",
        *chapters_txt,
        "",
        "💬 Request lagu Jawa / Pop Indonesia berikutnya di kolom komentar ya!",
        "🔔 Subscribe @StudioKoploBeats biar nggak ketinggalan cover Koplo Jazz Gamelan terbaru!",
        "",
        "#coverkoplo #koplojawa #koplojazz #gamelankoplo #fullbass #studiokoplobeats #popjawa",
    ])

    tags = [
        song_title.lower(),
        f"{song_title.lower()} koplo",
        f"{song_title.lower()} cover koplo",
        "cover koplo jazz",
        "koplo gamelan jawa",
        "koplo full bass empuk",
        "pop jawa koplo 2026",
        "studio koplo beats",
    ]
    if original_artist:
        tags.insert(1, original_artist.lower())

    return {
        "yt_title": yt_title,
        "short_title": short_title,
        "description": desc,
        "tags": tags[:15],
        "thumb_kicker": "COVER KOPLO · JAZZ · GAMELAN",
        "thumb_main_1": song_title.upper()[:22],
        "thumb_main_2": "KOPLO FULL BASS" if not is_inst else "KARAOKE FULL BASS",
        "thumb_badge": f"{bpm} BPM · {key_lbl.upper()} · 48kHz",
    }


def _upload_to_youtube(
    full_mp4: Path,
    thumb_jpg: Path,
    short_mp4: Path | None,
    seo: dict[str, Any],
    privacy: str = "unlisted",
) -> tuple[str | None, str | None]:
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    from googleapiclient.http import MediaFileUpload

    token_p = PROJECT_ROOT / "token.json"
    if not token_p.exists():
        print("  ⚠️ token.json tidak ditemukan, skip upload YouTube.", flush=True)
        return None, None

    creds = Credentials.from_authorized_user_file(str(token_p))
    if creds.expired and creds.refresh_token:
        creds.refresh(Request())
        token_p.write_text(creds.to_json(), encoding="utf-8")

    yt = build("youtube", "v3", credentials=creds)
    ch = yt.channels().list(part="snippet", mine=True).execute()["items"][0]
    print(f"  📺 Uploading ke channel: {ch['snippet']['title']} (privacy={privacy})...", flush=True)

    body = {
        "snippet": {
            "title": seo["yt_title"][:98],
            "description": seo["description"][:4900],
            "tags": seo["tags"],
            "categoryId": "10",
            "defaultLanguage": "id",
            "defaultAudioLanguage": "id",
        },
        "status": {"privacyStatus": privacy, "selfDeclaredMadeForKids": False},
    }
    media = MediaFileUpload(str(full_mp4), chunksize=12 * 1024 * 1024, resumable=True, mimetype="video/mp4")
    req = yt.videos().insert(part="snippet,status", body=body, media_body=media)
    resp = None
    while resp is None:
        status, resp = req.next_chunk()
        if status:
            print(f"     Upload Full Cover: {int(status.progress() * 100)}%", flush=True)
    vid_id = resp["id"]
    print(f"  ✅ FULL COVER UPLOADED ({privacy}): https://youtu.be/{vid_id}", flush=True)

    if thumb_jpg.exists():
        try:
            yt.thumbnails().set(videoId=vid_id, media_body=MediaFileUpload(str(thumb_jpg), mimetype="image/jpeg")).execute()
            print("  🖼️ Custom thumbnail terpasang!", flush=True)
        except Exception as exc:
            print(f"  ⚠️ Thumbnail skip: {exc}", flush=True)

    short_id = None
    if short_mp4 and short_mp4.exists():
        s_desc = (
            f"🎧 FULL COVER KOPLO JAZZ + GAMELAN:\nhttps://youtu.be/{vid_id}\n\n"
            f"🔔 Subscribe @StudioKoploBeats & komen request lagu Jawa berikutnya!\n"
            f"#Shorts #CoverKoplo #KoploJawa #GamelanKoplo #StudioKoploBeats"
        )
        s_body = {
            "snippet": {
                "title": seo["short_title"][:98],
                "description": s_desc[:4900],
                "tags": ["shorts", "cover koplo", "koplo jazz", "gamelan jawa", *seo["tags"][:6]],
                "categoryId": "10",
                "defaultLanguage": "id",
                "defaultAudioLanguage": "id",
            },
            "status": {"privacyStatus": privacy, "selfDeclaredMadeForKids": False},
        }
        s_media = MediaFileUpload(str(short_mp4), chunksize=8 * 1024 * 1024, resumable=True, mimetype="video/mp4")
        s_req = yt.videos().insert(part="snippet,status", body=s_body, media_body=s_media)
        s_resp = None
        while s_resp is None:
            _, s_resp = s_req.next_chunk()
        short_id = s_resp["id"]
        print(f"  ✅ AUTO-SHORT UPLOADED ({privacy}): https://youtube.com/shorts/{short_id}", flush=True)

    return vid_id, short_id


def process_single_cover(
    ref_audio: Path,
    song_title: str,
    original_artist: str,
    style: str,
    vocal_mode: str,
    out_root: Path,
    fps: int = 24,
    make_short: bool = True,
    make_lyrics: bool = True,
    upload: bool = False,
    privacy: str = "unlisted",
    notify_telegram: bool = False,
    preview_start: float = 0.0,
    preview_sec: float = 0.0,
    audio_only: bool = False,
    force: bool = False,
) -> dict[str, Any]:
    """Run the full Versi C cover automation pipeline for one reference audio file."""
    slug = _slugify(song_title or ref_audio.stem)
    ref_hash = _sha256_file(ref_audio)
    history = _load_history()

    if not force and preview_sec <= 0:
        for h in history:
            if h.get("source_sha256") == ref_hash and h.get("style") == style and h.get("vocal_mode") == vocal_mode:
                if (not upload) or h.get("video_id"):
                    print(f"  ⏭️ Lewati (sudah pernah diproses): {song_title} (video_id={h.get('video_id')})", flush=True)
                    return {"skipped": True, "existing": h}

    song_dir = (out_root / slug).resolve()
    song_dir.mkdir(parents=True, exist_ok=True)
    master_wav = song_dir / f"{slug}_{style}_master.wav"
    master_mp3 = song_dir / f"{slug}_{style}_master.mp3"

    clip_dur = preview_sec if preview_sec > 0 else None
    meta = produce_koplo_cover_track(
        ref_audio=ref_audio,
        out_master_wav=master_wav,
        work_dir=song_dir / "work",
        style=style,
        vocal_mode=vocal_mode,
        clip_start_sec=preview_start,
        clip_dur_sec=clip_dur,
        out_mp3_path=master_mp3,
    )
    qa = meta["qa"]
    if qa.get("clipping_detected"):
        raise RuntimeError(f"QA anti-clipping gagal pada {song_title}: TP={qa.get('true_peak_dbtp')} dBTP")

    print(
        f"  ✅ Audio Versi C lolos QA: {qa.get('integrated_lufs')} LUFS | TP {qa.get('true_peak_dbtp')} dBTP | "
        f"Jazz={qa.get('jazz_hits_total')} | Gamelan={qa.get('gamelan_hits_total')} | "
        f"Overlaps={qa.get('jazz_vs_gamelan_gap_overlaps')} | Clashes={qa.get('vocal_onset_clashes')}",
        flush=True,
    )

    seo = _build_cover_metadata(song_title, original_artist, meta, style, vocal_mode)
    (song_dir / "youtube_metadata.json").write_text(json.dumps(seo, indent=2, ensure_ascii=False), encoding="utf-8")

    out_mp4: Path | None = None
    short_mp4: Path | None = None
    thumb_jpg = song_dir / f"{slug}_thumb.jpg"

    if not audio_only:
        ass_path = None
        if make_lyrics and vocal_mode != "instrumental" and meta.get("vocal_stem"):
            ass_path = build_synced_lyrics_ass(
                Path(meta["vocal_stem"]),
                song_dir / f"{slug}_lyrics.ass",
                clip_start=preview_start,
                clip_dur=clip_dur,
            )

        style_sub = STYLE_LABELS.get(style, "Koplo Jazz Gamelan Full Bass")
        bpm_int = int(round(float(meta["bpm"])))
        tracks = [{
            "title": song_title.upper(),
            "subtitle": f"{style_sub} · {bpm_int} BPM · {meta['key']}",
            "bpm": bpm_int,
        }]
        chapters = [{"start_sec": 0.0, "title": song_title.upper()}]
        album_cfg = {
            "album_title": f"COVER KOPLO JAZZ GAMELAN · STUDIO KOPLO BEATS",
            "palette": "gold_crimson",
            "thumb_kicker": seo["thumb_kicker"],
            "thumb_main_1": seo["thumb_main_1"],
            "thumb_main_2": seo["thumb_main_2"],
            "thumb_badge": seo["thumb_badge"],
        }

        bg_paths = fetch_album_backdrops(tracks, song_dir / "backdrops")
        deck_pngs = render_deck_cards_and_thumbnail(
            album=album_cfg,
            tracks=tracks,
            chapters=chapters,
            bg_paths=bg_paths,
            out_dir=song_dir / "decks",
            thumb_jpg=thumb_jpg,
            max_decks=1,
        )

        out_mp4 = song_dir / f"{slug}_{style}_1080p.mp4"
        render_koplo_album_video(
            deck_pngs=deck_pngs,
            chapters=chapters,
            master_audio=master_wav,
            total_dur=float(meta["duration_sec"]),
            out_mp4=out_mp4,
            fps=fps,
            ass_path=ass_path,
        )

        if make_short and float(meta["duration_sec"]) >= 16.0:
            short_len = min(26.0, max(15.0, float(meta["duration_sec"]) - 2.0))
            short_st = min(float(meta["best_short_start_sec"]), max(0.0, float(meta["duration_sec"]) - short_len))
            short_mp4 = song_dir / f"{slug}_{style}_short_9x16.mp4"
            render_koplo_short_video(
                track=tracks[0],
                album=album_cfg,
                audio_path=master_wav,
                start_sec=short_st,
                clip_sec=short_len,
                hook_line_1="REFF GETAR!",
                hook_line_2="KOPLO JAZZ GAMELAN",
                bg_path=bg_paths[0],
                out_mp4=short_mp4,
                fps=fps,
                software_gl=True,
                badge_text="🎵 COVER KOPLO · JAZZ · GAMELAN",
                cta_text="🎧 FULL COVER DI CHANNEL STUDIO KOPLO BEATS!",
            )

    vid_id, short_id = None, None
    if upload and out_mp4 and out_mp4.exists():
        vid_id, short_id = _upload_to_youtube(out_mp4, thumb_jpg, short_mp4, seo, privacy=privacy)

    record = {
        "slug": slug,
        "song_title": song_title,
        "original_artist": original_artist,
        "style": style,
        "vocal_mode": vocal_mode,
        "source_name": ref_audio.name,
        "source_sha256": ref_hash,
        "bpm": meta["bpm"],
        "key": meta["key"],
        "duration_sec": meta["duration_sec"],
        "qa": qa,
        "master_mp3": str(master_mp3),
        "video_mp4": str(out_mp4) if out_mp4 else None,
        "short_mp4": str(short_mp4) if short_mp4 else None,
        "thumb_jpg": str(thumb_jpg) if thumb_jpg.exists() else None,
        "video_id": vid_id,
        "short_id": short_id,
        "privacy": privacy if vid_id else "local_only",
        "processed_at": int(time.time()),
    }

    if preview_sec <= 0:
        history.append(record)
        _save_history(history)

    if notify_telegram:
        link_txt = f"\n🔗 Full Cover ({privacy}): https://youtu.be/{vid_id}" if vid_id else "\n📁 Status: Render lokal/artifact siap review"
        if short_id:
            link_txt += f"\n📱 Short ({privacy}): https://youtube.com/shorts/{short_id}"
        _notify_telegram(
            f"🎵 COVER KOPLO VERSI C SELESAI — {song_title}\n"
            f"🎼 {meta['bpm']:.1f} BPM · {meta['key']} · {qa.get('integrated_lufs')} LUFS (Anti-Clipping)\n"
            f"🎸 Jazz={qa.get('jazz_hits_total')} hits | 🔔 Gamelan={qa.get('gamelan_hits_total')} hits{link_txt}",
            thumb_jpg if thumb_jpg.exists() else None,
        )

    return record


def main() -> int:
    ap = argparse.ArgumentParser(description="Studio Koplo Beats — Automated Cover Pipeline (Versi C Engine)")
    ap.add_argument("--input", default="", help="Path file audio referensi tunggal (.mp3/.m4a/.wav)")
    ap.add_argument("--scan-dir", default="", help="Folder berisi lagu referensi (mis. referensi_cover)")
    ap.add_argument("--telegram-file-id", default="", help="Telegram file_id audio referensi privat (untuk cloud runner)")
    ap.add_argument("--queue-json", default="", help="Path cover_queue.json untuk memproses antrean otomatis")
    ap.add_argument("--max-items", type=int, default=1, help="Maksimal jumlah lagu per eksekusi scan/queue")
    ap.add_argument("--title", default="", help="Judul lagu cover (opsional, default dari nama file)")
    ap.add_argument("--artist", default="", help="Artis / penyanyi asli untuk atribusi cover")
    ap.add_argument(
        "--style",
        choices=("koplo_jazz_gamelan", "koplo_modern", "acoustic_koplo", "dj_koplo_full_bass"),
        default="koplo_jazz_gamelan",
    )
    ap.add_argument("--vocal-mode", choices=("original_clean", "instrumental"), default="original_clean")
    ap.add_argument("--out-dir", default="output_cover_studio")
    ap.add_argument("--fps", type=int, default=24)
    ap.add_argument("--no-short", action="store_true")
    ap.add_argument("--no-lyrics", action="store_true")
    ap.add_argument("--audio-only", action="store_true")
    ap.add_argument("--preview-start", type=float, default=0.0)
    ap.add_argument("--preview-sec", type=float, default=0.0)
    ap.add_argument("--upload", action="store_true", help="Auto-upload ke YouTube channel studio koplo beats")
    ap.add_argument("--privacy", choices=("unlisted", "private", "public"), default="unlisted")
    ap.add_argument("--notify-telegram", action="store_true")
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()

    out_root = (PROJECT_ROOT / args.out_dir).resolve()
    out_root.mkdir(parents=True, exist_ok=True)
    processed: list[dict[str, Any]] = []

    # Mode 1: Direct Telegram file_id (Cloud GitHub Actions workflow_dispatch)
    if args.telegram_file_id.strip():
        dl_audio = _download_telegram_file(args.telegram_file_id.strip(), out_root / "_tg_downloads", args.title or "tg_cover")
        title = args.title.strip() or _clean_song_title(dl_audio.name)
        rec = process_single_cover(
            ref_audio=dl_audio,
            song_title=title,
            original_artist=args.artist.strip(),
            style=args.style,
            vocal_mode=args.vocal_mode,
            out_root=out_root,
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
        processed.append(rec)

    # Mode 2: Single local audio file
    elif args.input.strip():
        ref_path = Path(args.input).resolve()
        if not ref_path.exists():
            raise FileNotFoundError(f"File audio tidak ditemukan: {ref_path}")
        title = args.title.strip() or _clean_song_title(ref_path.name)
        rec = process_single_cover(
            ref_audio=ref_path,
            song_title=title,
            original_artist=args.artist.strip(),
            style=args.style,
            vocal_mode=args.vocal_mode,
            out_root=out_root,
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
        processed.append(rec)

    # Mode 3: Structured cover_queue.json (Cloud cron OR local batch queue)
    elif args.queue_json.strip():
        q_path = Path(args.queue_json)
        if not q_path.is_absolute():
            q_path = (PROJECT_ROOT / q_path).resolve()
        if not q_path.exists():
            print(f"ℹ️ Queue file belum ada ({q_path.name}), tidak ada item untuk diproses.", flush=True)
            return 0
        q_data = json.loads(q_path.read_text(encoding="utf-8"))
        items = q_data.get("items") if isinstance(q_data, dict) else q_data
        if not isinstance(items, list):
            items = []

        done_count = 0
        for item in items:
            if done_count >= max(1, args.max_items):
                break
            if str(item.get("status", "pending")).lower() != "pending":
                continue

            tg_fid = str(item.get("telegram_file_id") or "").strip()
            loc_p = str(item.get("local_path") or "").strip()
            ref_path: Path | None = None
            if tg_fid:
                ref_path = _download_telegram_file(tg_fid, out_root / "_tg_downloads", str(item.get("title") or "queue_cover"))
            elif loc_p:
                cand = Path(loc_p)
                if not cand.is_absolute():
                    cand = (PROJECT_ROOT / cand).resolve()
                if cand.exists():
                    ref_path = cand
            if not ref_path:
                print(f"  ⚠️ Item antrean dilewati (file belum tersedia): {item.get('title')}", flush=True)
                continue

            title = str(item.get("title") or "").strip() or _clean_song_title(ref_path.name)
            artist = str(item.get("artist") or "").strip()
            style = str(item.get("style") or args.style)
            vmode = str(item.get("vocal_mode") or args.vocal_mode)
            priv = str(item.get("privacy") or args.privacy)

            rec = process_single_cover(
                ref_audio=ref_path,
                song_title=title,
                original_artist=artist,
                style=style,
                vocal_mode=vmode,
                out_root=out_root,
                fps=args.fps,
                make_short=not args.no_short,
                make_lyrics=not args.no_lyrics,
                upload=args.upload,
                privacy=priv,
                notify_telegram=args.notify_telegram,
                preview_start=args.preview_start,
                preview_sec=args.preview_sec,
                audio_only=args.audio_only,
                force=args.force,
            )
            item["status"] = "done"
            item["video_id"] = rec.get("video_id")
            item["short_id"] = rec.get("short_id")
            item["completed_at"] = int(time.time())
            processed.append(rec)
            done_count += 1

        if done_count == 0:
            print("ℹ️ Tidak ada item berstatus 'pending' di cover_queue.json. Keluar dengan aman.", flush=True)
        else:
            q_path.write_text(json.dumps(q_data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    # Mode 4: Local Folder Drop Auto-Scanner (referensi_cover/)
    elif args.scan_dir.strip():
        s_dir = Path(args.scan_dir)
        if not s_dir.is_absolute():
            s_dir = (PROJECT_ROOT / s_dir).resolve()
        if not s_dir.exists():
            raise FileNotFoundError(f"Folder scan tidak ditemukan: {s_dir}")
        history = _load_history()
        done_hashes = {h.get("source_sha256") for h in history if h.get("style") == args.style and h.get("vocal_mode") == args.vocal_mode and ((not args.upload) or h.get("video_id"))}
        audio_files = sorted(p for p in s_dir.iterdir() if p.is_file() and p.suffix.lower() in AUDIO_EXTS)
        ran = 0
        for af in audio_files:
            if ran >= max(1, args.max_items):
                break
            fhash = _sha256_file(af)
            if (not args.force) and (fhash in done_hashes):
                continue
            title = _clean_song_title(af.name)
            rec = process_single_cover(
                ref_audio=af,
                song_title=title,
                original_artist=args.artist.strip(),
                style=args.style,
                vocal_mode=args.vocal_mode,
                out_root=out_root,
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
            processed.append(rec)
            ran += 1
        if ran == 0:
            print(f"ℹ️ Semua lagu di {s_dir.name} sudah pernah diproses.", flush=True)
    else:
        ap.error("Pilih salah satu sumber input: --input, --scan-dir, --telegram-file-id, atau --queue-json")

    print(f"\n✅ Auto Cover Pipeline selesai: {len(processed)} item diproses.", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
