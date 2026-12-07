"""
Studio Koplo Beats — 1-Hour Full Album Parallel Cloud Orchestrator (16 Unique Viral Koplo Vocal Tracks!)
Designed for GitHub Actions Parallel Matrix (FREE unlimited minutes on public repo!):
  - Phase 1 (`plan`): Plans a 100% fresh 16-track 1-Hour Viral Koplo Jawa Album via Gemini Flash (zero repeats via album_history.json)
  - Phase 2 (`shard`): Runs on 8 parallel runners (2 tracks per runner, ~230s each) with ACE-Step 1.5 Turbo + optional 5Hz-LM-0.6B
    + 6-Stage Studio Koplo Auto-Mastering (-13.5 LUFS)
  - Phase 3 (`assemble`): Stitches all 16 tracks with smooth 3.5s equal-power DJ crossfades (~60 full minutes!),
    adds energetic Indonesian DJ Host Intro, renders 16 paginated 1920x1080 Studio Decks + Live Bass Spectrum Equalizer +
    High-CTR 1280x720 Thumbnail + exact `00:00` 16-track YouTube Chapters, and publishes to `studio koplo beats`!
"""

import argparse
import json
import os
import random
import re
import subprocess
import sys
import time
from pathlib import Path
import httpx

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

PROJECT_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(PROJECT_ROOT))

from cloud_acestep_worker import VIRAL_KOPLO_THEMES, THEME_ORDER
from core.lyria_koplo_engine import generate_dj_host_intro_wav, load_gemini_keys

DJ_NICHE_ROTATION = [
    {
        "niche_key": "dj_koplo_full_bass",
        "label": "DJ Koplo Full Bass Jedag-Jedug",
        "mastering_preset": "koplo_horeg",
        "themes": ["dj_koplo_full_bass_glerr", "dj_koplo_breakbeat_jawa", "joget_viral_vibe", "gengsi_stecu_vibe"],
        "yt_title_tpl": "DJ Koplo Full Bass 2026 | 1 Jam Nonstop Jedag Jedug Kendang Padat Teman Kerja (Vol. {vol})",
        "thumb_kicker": "DJ KOPLO FULL BASS",
        "thumb_main_1": "FULL BASS GLERRR",
        "thumb_main_2": "1 JAM NONSTOP",
        "thumb_badge_tpl": "{n} TRACK · KENDANG PADAT",
        "palette": "gold_crimson",
        "dj_intro_tpl": (
            "Cek sound! Disarankan pakai headset, speaker aktif, atau audio mobil biar bass glerrr-nya makin terasa! "
            "Selamat datang di Studio Koplo Beats, nikmati DJ Koplo Full Bass 1 Jam Nonstop Volume {vol} "
            "dengan kualitas audio 48 kilohertz anti pecah. Tulis kota asal dan spek sound kamu di kolom komentar ya!"
        ),
        "short_hooks": [
            ("TES BASS KOPLO!", "JEDAG JEDUG GLERRR"),
            ("PAKE HEADSET!", "KENDANG PADAT 48kHz"),
        ],
        "short_title_tpls": [
            "TES BASS! DJ Koplo Full Bass Glerrr Anti Pecah ({track}) #Shorts #DJKoplo",
            "PAKE HEADSET! DJ Koplo Jedag Jedug Kendang Padat ({track}) #Shorts #DJFullBass",
        ],
        "tags": [
            "dj koplo full bass", "dj koplo 2026", "dj koplo 1 jam nonstop", "dj remix jawa full bass",
            "dj jedag jedug koplo", "dj koplo teman kerja", "bass glerrr", "studio koplo beats",
        ],
        "hashtags": "#djkoplo #djkoplofullbass #djkoplo2026 #djremixjawa #fullbass1jam #temankerja #studiokoplobeats",
    },
    {
        "niche_key": "dj_slow_bass_mobil",
        "label": "DJ Slow Bass Empuk Audio Mobil & Teman Kerja",
        "mastering_preset": "dj_slow_bass",
        "themes": ["dj_slow_bass_mobil", "dj_slow_bass_kerja", "perantauan_vibe", "dj_koplo_breakbeat_jawa"],
        "yt_title_tpl": "DJ Slow Bass Empuk 2026 | 1 Jam Nonstop Audio Mobil, Nyetir Malam & Kerja (Vol. {vol})",
        "thumb_kicker": "AUDIO MOBIL · 48kHz",
        "thumb_main_1": "DJ SLOW BASS",
        "thumb_main_2": "EMPUK 1 JAM",
        "thumb_badge_tpl": "{n} TRACK · BASS HALUS",
        "palette": "amber_violet",
        "dj_intro_tpl": (
            "Cek audio! Disarankan pakai audio mobil, headset, atau speaker bass biar slow bass empuknya makin nyaman di telinga! "
            "Selamat datang di Studio Koplo Beats, nikmati DJ Slow Bass 1 Jam Nonstop Volume {vol} "
            "teman nyetir malam dan kerja fokus. Tulis kota tujuan atau kota asalmu di kolom komentar ya!"
        ),
        "short_hooks": [
            ("TES AUDIO MOBIL!", "SLOW BASS EMPUK"),
            ("TEMAN NYETIR MALAM!", "BASS HALUS ANTI PECAH"),
        ],
        "short_title_tpls": [
            "TES AUDIO MOBIL! DJ Slow Bass Empuk Bikin Nyaman ({track}) #Shorts #DJSlowBass",
            "ENAK BUAT NYETIR! DJ Slow Bass Halus Anti Pecah ({track}) #Shorts #AudioMobil",
        ],
        "tags": [
            "dj slow bass", "dj slow bass 1 jam nonstop", "dj audio mobil full bass", "musik teman nyetir malam",
            "dj slow bass empuk", "dj teman kerja", "dj koplo santai", "studio koplo beats",
        ],
        "hashtags": "#djslowbass #audiomobil #djslowbass1jam #temannyetir #temankerja #fullbass #studiokoplobeats",
    },
    {
        "niche_key": "cek_sound_horeg",
        "label": "DJ Cek Sound Horeg Bass Glerrr Tes Subwoofer",
        "mastering_preset": "koplo_horeg",
        "themes": ["cek_sound_horeg_glerr", "cek_sound_nrotok_carnival", "dj_koplo_full_bass_glerr", "joget_viral_vibe"],
        "yt_title_tpl": "DJ Cek Sound Horeg Full Bass Glerrr 2026 | 1 Jam Nonstop Tes Subwoofer (Vol. {vol})",
        "thumb_kicker": "CEK SOUND HOREG",
        "thumb_main_1": "BASS GLERRR",
        "thumb_main_2": "TES SUBWOOFER",
        "thumb_badge_tpl": "{n} TRACK · ANTI PECAH",
        "palette": "royal_gold",
        "dj_intro_tpl": (
            "Cek sound horeg! Siapkan subwoofer, speaker aktif, atau headset bass terbaikmu! "
            "Selamat datang di Studio Koplo Beats, nikmati Cek Sound Horeg Full Bass Glerrr 1 Jam Nonstop Volume {vol} "
            "dengan mastering sub-bass 48 hertz padat anti pecah. Tulis kota asal dan spek sound system kamu di komentar!"
        ),
        "short_hooks": [
            ("TES SUBWOOFER!", "CEK SOUND HOREG GLERRR"),
            ("BASS NROTOK!", "CEK SPEAKER ANTI PECAH"),
        ],
        "short_title_tpls": [
            "TES SUBWOOFER! Cek Sound Horeg Bass Glerrr Anti Pecah ({track}) #Shorts #CekSoundHoreg",
            "BASS NROTOK! DJ Cek Sound Full Bass Tes Speaker ({track}) #Shorts #BassGlerrr",
        ],
        "tags": [
            "cek sound horeg", "dj cek sound full bass", "bass glerrr", "tes subwoofer",
            "sound horeg 2026", "dj bass empuk anti pecah", "battle sound system", "studio koplo beats",
        ],
        "hashtags": "#ceksoundhoreg #bassglerrr #djceksound #tessubwoofer #soundhoreg #djfullbass #studiokoplobeats",
    },
]

NICHE_BY_KEY = {n["niche_key"]: n for n in DJ_NICHE_ROTATION}


def _notify_telegram(text: str, photo_path: Path | None = None):
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if not token or not chat_id:
        return
    try:
        with httpx.Client(timeout=60.0) as client:
            if photo_path and photo_path.exists():
                with photo_path.open("rb") as pf:
                    client.post(
                        f"https://api.telegram.org/bot{token}/sendPhoto",
                        data={"chat_id": chat_id, "caption": text[:1000]},
                        files={"photo": (photo_path.name, pf, "image/jpeg")},
                    )
            else:
                client.post(
                    f"https://api.telegram.org/bot{token}/sendMessage",
                    data={"chat_id": chat_id, "text": text[:4000]},
                )
    except Exception as e:
        print(f"  ⚠️ Telegram notify err: {e}", flush=True)


def _plan_single_track_gemini(idx: int, theme_key: str, used_titles: list[str], keys: list[str]) -> dict:
    cfg = VIRAL_KOPLO_THEMES[theme_key]
    bpm = cfg["bpm"] + random.choice([-2, 0, 2])
    if keys:
        from google import genai
        from google.genai import types

        avoid = ", ".join(used_titles[-20:])
        prompt = (
            f"Buat 1 lagu 100% ORIGINAL bergaya {cfg['mood']} untuk Full Album 1 Jam channel YouTube 'Studio Koplo Beats'.\n"
            f"Jangan ulangi judul ini: {avoid}\n"
            "PENTING: Jangan menyalin lirik lagu berhak cipta! Buat lirik & judul 100% BARU yang super relate, "
            "emosional, puitis, catchy seperti lagu Koplo Jawa viral (Denny Caknan / Guyon Waton / Aftershine).\n"
            "ATURAN JUDUL: DILARANG memulai judul dengan kata 'Kopling' atau 'Gass' atau akhiran 'Pt. X'. "
            "Gunakan judul romantis/puitis Jawa atau Indonesia yang elegan (contoh: 'Lintang Wengi', 'Sisa Rindu', 'Dalan Sepi', 'Langit Mendung', 'Tatu Lawas').\n"
            "Kembalikan HANYA JSON valid:\n"
            '{"title": "Judul Keren 2-4 Kata (Jawa/Indo)", '
            '"style_extra": "3-5 keyword instrumen/vokal tambahan Bahasa Inggris", '
            '"lyrics": "Lirik lengkap berdurasi 3.5-4 menit format: [verse] 4 baris, [chorus] 4-6 baris super catchy, '
            '[verse] 4 baris, [chorus] 4-6 baris, [bridge] 4 baris, [chorus] 4-6 baris."}'
        )
        for model_name in ("gemini-3.5-flash", "gemini-3.7-flash", "gemini-3.8-flash", "gemini-2.5-flash-lite"):
            for k in keys[:3]:
                try:
                    c = genai.Client(api_key=k, http_options={"api_version": "v1beta", "timeout": 25000})
                    r = c.models.generate_content(
                        model=model_name,
                        contents=prompt,
                        config=types.GenerateContentConfig(response_mime_type="application/json"),
                    )
                    raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", (r.text or "").strip())
                    raw = re.sub(r",\s*([}\]])", r"\1", raw)
                    d = json.loads(raw)
                    if d.get("title") and d.get("lyrics"):
                        clean_title = re.sub(r"^(?:Kopling|Gass)\s+", "", d["title"].strip(), flags=re.I)
                        return {
                            "index": idx + 1,
                            "theme": theme_key,
                            "title": clean_title or d["title"].strip(),
                            "subtitle": f"Koplo Jawa Original · {bpm} BPM",
                            "mood": cfg["mood"],
                            "bpm": bpm,
                            "style": f"{cfg['style']}, {d.get('style_extra', '')}, {bpm} bpm",
                            "lyrics": d["lyrics"].strip(),
                        }
                except Exception as e:
                    print(f"  ⚠️ Track {idx+1} planner retry ({model_name}): {str(e)[:70]}", flush=True)

    poetic_fallbacks = [
        "Lintang Wengi", "Dalan Sepi", "Sisa Rindu", "Langit Jogja", "Tatu Lawas",
        "Angin Sore", "Kembang Rantau", "Janji Palsu", "Pantai Kidul", "Malam Panjang",
        "Rasa Ketinggal", "Tembang Sunyi", "Cahaya Kota", "Sepi Tanpa Kowe", "Langkah Pulang",
        "Udan Gerimis", "Rindu Kampung", "Bayangan Semu", "Senja Merapi", "Cerita Lama",
    ]
    fb_title = poetic_fallbacks[idx % len(poetic_fallbacks)]
    return {
        "index": idx + 1,
        "theme": theme_key,
        "title": fb_title,
        "subtitle": f"Koplo Jawa Original · {bpm} BPM",
        "mood": cfg["mood"],
        "bpm": bpm,
        "style": f"{cfg['style']}, {bpm} bpm",
        "lyrics": cfg["default_lyrics"].strip(),
    }


def cmd_plan(args):
    out_json = Path(args.plan_json)
    out_json.parent.mkdir(parents=True, exist_ok=True)

    hist_p = PROJECT_ROOT / "album_history.json"
    history = json.loads(hist_p.read_text(encoding="utf-8")) if hist_p.exists() else []
    vol_num = len(history) + 1

    # Rotate 3 high-CTR DJ Koplo niches automatically (Vol. 2 -> DJ Koplo Full Bass, Vol. 3 -> DJ Slow Bass, Vol. 4 -> Cek Sound Horeg)
    req_niche = getattr(args, "niche", "auto") or "auto"
    if req_niche in NICHE_BY_KEY:
        niche = NICHE_BY_KEY[req_niche]
    else:
        rot_idx = max(0, vol_num - 2) % len(DJ_NICHE_ROTATION)
        niche = DJ_NICHE_ROTATION[rot_idx]

    yt_title = args.title.strip() if args.title.strip() else niche["yt_title_tpl"].format(vol=vol_num)

    keys = load_gemini_keys()
    used_titles = [t for h in history for t in h.get("track_titles", [])]
    niche_themes = niche["themes"]
    tracks = []
    for i in range(args.num_tracks):
        t_key = niche_themes[i % len(niche_themes)]
        tr = _plan_single_track_gemini(i, t_key, used_titles, keys)
        tr["subtitle"] = f"{niche['label']} · {tr['bpm']} BPM"
        used_titles.append(tr["title"])
        tracks.append(tr)
        print(f"  📝 Track {i+1:02d}/{args.num_tracks}: {tr['title']} ({tr['bpm']} BPM · {t_key})", flush=True)

    plan = {
        "vol_num": vol_num,
        "niche_key": niche["niche_key"],
        "niche_label": niche["label"],
        "mastering_preset": niche["mastering_preset"],
        "album_slug": f"{niche['niche_key']}_vol{vol_num:02d}_{int(time.time())}",
        "album_title": yt_title.split("|")[0].strip(),
        "yt_title": yt_title,
        "thumb_kicker": niche["thumb_kicker"],
        "thumb_main_1": niche["thumb_main_1"],
        "thumb_main_2": niche["thumb_main_2"],
        "thumb_badge": niche["thumb_badge_tpl"].format(n=args.num_tracks),
        "palette": niche["palette"],
        "tags": niche["tags"],
        "hashtags": niche["hashtags"],
        "short_hooks": niche["short_hooks"],
        "short_title_tpls": niche["short_title_tpls"],
        "track_duration_sec": int(args.track_sec),
        "dj_intro_script": niche["dj_intro_tpl"].format(vol=vol_num),
        "tracks": tracks,
    }
    out_json.write_text(json.dumps(plan, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"✅ Album Plan Vol.{vol_num} [{niche['niche_key']}] siap: {len(tracks)} track (~{len(tracks)*args.track_sec/60:.1f} menit) -> {out_json}", flush=True)


def cmd_shard(args):
    import torch
    from core.koplo_mastering_engine import master_single_ai_track
    plan = json.loads(Path(args.plan_json).read_text(encoding="utf-8"))
    tracks = plan["tracks"]
    dur_sec = float(plan.get("track_duration_sec", 230))

    # Split tracks cleanly across total_shards
    my_tracks = [tr for idx, tr in enumerate(tracks) if idx % args.total_shards == args.shard_index]
    print(f"⚙️ Shard {args.shard_index}/{args.total_shards}: kebagian {len(my_tracks)} track ({[t['index'] for t in my_tracks]})", flush=True)
    if not my_tracks:
        return

    acestep_root = Path(args.acestep_root).resolve()
    sys.path.insert(0, str(acestep_root))

    from acestep.handler import AceStepHandler
    from acestep.llm_inference import LLMHandler
    from acestep.inference import GenerationParams, GenerationConfig, generate_music
    from acestep.model_downloader import ensure_lm_model
    import acestep.core.generation.handler.generate_music_execute as gme
    gme._DEFAULT_GENERATION_TIMEOUT = 2400  # 40-min safe timeout for CPU runners!

    device = "cuda" if torch.cuda.is_available() else "cpu"
    dit_handler = AceStepHandler()
    status_msg, ok = dit_handler.initialize_service(
        project_root=str(acestep_root),
        config_path="acestep-v15-turbo",
        device=device,
    )
    print(f"  🎹 DiT init ({device}): ok={ok}", flush=True)
    if not ok:
        raise RuntimeError(f"DiT init gagal: {status_msg}")

    llm_handler = LLMHandler()
    thinking_enabled = False
    if args.use_lm:
        try:
            ckpt_dir = acestep_root / "checkpoints"
            dl_ok, _ = ensure_lm_model("acestep-5Hz-lm-0.6B", checkpoints_dir=ckpt_dir)
            if dl_ok:
                _, lm_ok = llm_handler.initialize(
                    checkpoint_dir=str(ckpt_dir),
                    lm_model_path="acestep-5Hz-lm-0.6B",
                    backend="pt",
                    device=device,
                )
                thinking_enabled = bool(lm_ok)
                print(f"  🧠 5Hz-LM-0.6B aktif: {thinking_enabled}", flush=True)
        except Exception as e:
            print(f"  ⚠️ 5Hz-LM fallback DiT-only: {str(e)[:90]}", flush=True)

    out_dir = Path(args.out_dir).resolve()
    raw_dir = out_dir / "_raw"
    raw_dir.mkdir(parents=True, exist_ok=True)

    for tr in my_tracks:
        t0 = time.time()
        idx = int(tr["index"])
        print(f"\n🎵 [Shard {args.shard_index}] Generating Track {idx:02d}: '{tr['title']}' ({tr['bpm']} BPM, {dur_sec:.0f}s, LM={thinking_enabled})...", flush=True)
        params = GenerationParams(
            caption=tr["style"],
            lyrics=tr["lyrics"],
            vocal_language="id",
            bpm=int(tr["bpm"]),
            duration=dur_sec,
            inference_steps=8,
            thinking=thinking_enabled,
            use_cot_caption=False,
        )
        cfg = GenerationConfig(batch_size=1, use_random_seed=True, audio_format="wav")
        res = generate_music(dit_handler, llm_handler, params, cfg, save_dir=str(raw_dir))
        if not res.success or not res.audios:
            raise RuntimeError(f"Track {idx:02d} gagal: {res.error}")

        raw_p = Path(res.audios[0]["path"])
        master_wav = out_dir / f"track_{idx:02d}_master.wav"
        m_preset = plan.get("mastering_preset", "koplo_horeg")
        stats = master_single_ai_track(raw_p, master_wav, preset=m_preset)

        # Export 256k studio MP3 for compact fast shard artifact transfer (~7 MB/track vs 40 MB WAV)
        master_mp3 = out_dir / f"track_{idx:02d}_master.mp3"
        subprocess.run(
            ["ffmpeg", "-y", "-i", str(master_wav), "-c:a", "libmp3lame", "-b:a", "256k", "-ar", "48000", "-ac", "2", str(master_mp3)],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True,
        )
        master_wav.unlink(missing_ok=True)
        raw_p.unlink(missing_ok=True)
        print(f"  ✅ Track {idx:02d} selesai dalam {time.time()-t0:.1f}s ({stats['duration_sec']:.1f}s mastered)", flush=True)


def cmd_assemble(args):
    from core.koplo_mastering_engine import find_loudest_bass_drop_window, stitch_mastered_album
    from core.koplo_album_renderer import (
        fetch_album_backdrops,
        fmt_mmss,
        render_deck_cards_and_thumbnail,
        render_koplo_album_video,
        render_koplo_short_video,
    )
    t_all = time.time()
    plan = json.loads(Path(args.plan_json).read_text(encoding="utf-8"))
    tracks_dir = Path(args.tracks_dir)
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    # Collect all generated mastered tracks in exact numerical order (01..16)
    found = {}
    for p in tracks_dir.rglob("track_*_master.*"):
        m = re.search(r"track_(\d+)_master", p.name)
        if m and p.suffix.lower() in (".mp3", ".wav"):
            found[int(m.group(1))] = p

    ordered_tracks = []
    ordered_audio = []
    for tr in plan["tracks"]:
        idx = int(tr["index"])
        if idx in found:
            ordered_tracks.append(tr)
            ordered_audio.append(found[idx])
        else:
            print(f"  ⚠️ Track {idx:02d} tidak ditemukan, dilewati.", flush=True)

    if not ordered_audio:
        raise RuntimeError(f"Tidak ada track audio di {tracks_dir}!")

    print(f"💿 Merakit Full Album dari {len(ordered_audio)} lagu mastered...", flush=True)

    # Convert shard MP3s cleanly to 48kHz WAV for lossless crossfade stitching
    wav_dir = out_dir / "_wavs"
    wav_dir.mkdir(exist_ok=True)
    wav_paths = []
    for i, ap in enumerate(ordered_audio):
        w = wav_dir / f"t_{i+1:02d}.wav"
        subprocess.run(["ffmpeg", "-y", "-i", str(ap), "-ar", "48000", "-ac", "2", str(w)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
        wav_paths.append(w)

    # Generate Indonesian DJ Host Intro
    host_wav = None
    keys = load_gemini_keys()
    if keys:
        host_wav = out_dir / "dj_host_intro.wav"
        generate_dj_host_intro_wav(plan.get("dj_intro_script", ""), host_wav, keys)

    slug = plan["album_slug"]
    album_mp3 = out_dir / f"{slug}_master.mp3"
    total_dur, chapters = stitch_mastered_album(wav_paths, album_mp3, host_wav=host_wav, crossfade_sec=3.5, bitrate="224k")

    # Clean temp wavs immediately to keep disk roomy for 1-hour 1080p MP4
    for w in wav_paths:
        w.unlink(missing_ok=True)

    # Render Studio Deck PNGs (paginated 8/page for 16 tracks!) + High-CTR 1280x720 Thumbnail
    bg_paths = fetch_album_backdrops(ordered_tracks, out_dir / "backdrops")
    thumb_jpg = out_dir / f"{slug}_thumb.jpg"
    deck_pngs = render_deck_cards_and_thumbnail(
        album=plan,
        tracks=ordered_tracks,
        chapters=chapters,
        bg_paths=bg_paths,
        out_dir=out_dir / "decks",
        thumb_jpg=thumb_jpg,
        software_gl=True,
    )

    # Render Full 1-Hour 1080p MP4 (@ 12 fps for blazing fast CPU render + super smooth equalizer!)
    out_mp4 = out_dir / f"{slug}_1080p.mp4"
    render_koplo_album_video(
        deck_pngs=deck_pngs,
        chapters=chapters,
        master_audio=album_mp3,
        total_dur=total_dur,
        out_mp4=out_mp4,
        fps=args.fps,
    )

    # Build exact 00:00 YouTube Chapter description
    hashtags = plan.get("hashtags") or "#djkoplo #djkoplofullbass #djslowbass #ceksoundhoreg #fullbass1jam #studiokoplobeats"
    niche_lbl = plan.get("niche_label") or "DJ Koplo Full Bass"
    desc_lines = [
        f"🎧 {plan['yt_title']}",
        f"🔊 Disarankan pakai headset, speaker aktif, subwoofer, atau audio mobil biar sensasi {niche_lbl} 48kHz anti pecah makin terasa!",
        "100% Original racikan Studio Koplo Beats dengan 6-Tahap Studio Auto-Mastering sub-bass empuk padat.",
        "",
        "🎵 DAFTAR LAGU (TRACKLIST):",
    ]
    for i, tr in enumerate(ordered_tracks):
        st = chapters[i]["start_sec"] if i < len(chapters) else 0.0
        desc_lines.append(f"{fmt_mmss(st)} - {tr['title']}")
    desc_lines.extend([
        "",
        "💬 Tulis kota asal & spek sound/headset kamu di kolom komentar ya!",
        "🔔 Subscribe @StudioKoploBeats biar tidak ketinggalan Full Album 1 Jam DJ Koplo & Cek Sound terbaru!",
        "",
        hashtags,
    ])
    description = "\n".join(desc_lines)
    (out_dir / "youtube_description.txt").write_text(description, encoding="utf-8")

    sz_mb = out_mp4.stat().st_size / (1024 * 1024)
    print(f"\n🎉 FULL ALBUM 1080p SELESAI dalam {(time.time()-t_all)/60:.1f} menit: {out_mp4.name} ({total_dur/60:.2f} menit, {sz_mb:.1f} MB)", flush=True)

    # Render Auto-Shorts 9:16 (24s peak bass-drop live equalizer teasers to pull Shorts traffic!)
    short_items = []
    shorts_count = max(0, int(getattr(args, "shorts_count", 2)))
    if shorts_count > 0 and ordered_audio:
        print(f"\n📱 Menyiapkan {shorts_count} Auto-Shorts 9:16 dari puncak bass drop terbaik...", flush=True)
        step = max(1, len(ordered_audio) // 6)
        cand_indices = list(range(0, len(ordered_audio), step))[:6]
        scored = []
        for idx_i in cand_indices:
            try:
                drop_st, drop_rms = find_loudest_bass_drop_window(ordered_audio[idx_i], clip_sec=24.0)
                scored.append((drop_rms, idx_i, drop_st))
            except Exception as se:
                print(f"  ⚠️ Scan bass drop track {idx_i+1} dilewati: {se}", flush=True)
        scored.sort(reverse=True)
        picked = scored[:shorts_count]
        hooks = plan.get("short_hooks") or [
            ("TES BASS KOPLO!", "JEDAG JEDUG GLERRR"),
            ("PAKE HEADSET!", "BASS EMPUK ANTI PECAH"),
        ]
        s_tpls = plan.get("short_title_tpls") or [
            "TES BASS! DJ Koplo Full Bass Glerrr Anti Pecah ({track}) #Shorts #DJKoplo",
            "PAKE HEADSET! Cek Sound Full Bass Empuk ({track}) #Shorts #CekSoundHoreg",
        ]
        for k, (rms, idx_i, drop_st) in enumerate(picked):
            h1, h2 = hooks[k % len(hooks)]
            tr = ordered_tracks[idx_i]
            s_mp4 = out_dir / f"{slug}_short_{k+1:02d}.mp4"
            try:
                render_koplo_short_video(
                    track=tr,
                    album=plan,
                    audio_path=ordered_audio[idx_i],
                    start_sec=drop_st,
                    clip_sec=24.0,
                    hook_line_1=h1,
                    hook_line_2=h2,
                    bg_path=bg_paths[idx_i % len(bg_paths)],
                    out_mp4=s_mp4,
                    fps=24,
                    software_gl=True,
                )
                s_title = s_tpls[k % len(s_tpls)].format(track=tr["title"])[:98]
                short_items.append({"path": s_mp4, "title": s_title, "track": tr, "drop_sec": drop_st, "rms": rms})
            except Exception as re_err:
                print(f"  ⚠️ Gagal render Short #{k+1}: {re_err}", flush=True)

    vid_id = None
    shorts_ids = []
    if args.upload:
        from google.oauth2.credentials import Credentials
        from google.auth.transport.requests import Request
        from googleapiclient.discovery import build
        from googleapiclient.http import MediaFileUpload

        token_p = PROJECT_ROOT / "token.json"
        if not token_p.exists():
            print("  ⚠️ token.json tidak ditemukan, skip upload YouTube.", flush=True)
        else:
            creds = Credentials.from_authorized_user_file(str(token_p))
            if creds.expired and creds.refresh_token:
                creds.refresh(Request())
                token_p.write_text(creds.to_json(), encoding="utf-8")
            yt = build("youtube", "v3", credentials=creds)
            ch = yt.channels().list(part="snippet,status", mine=True).execute()["items"][0]
            long_status = ch["status"].get("longUploadsStatus", "unknown")
            print(f"  📺 Channel: {ch['snippet']['title']} | longUploadsStatus={long_status}", flush=True)

            if total_dur > 890 and long_status != "allowed":
                msg = (
                    f"🎉 FULL ALBUM 1 JAM ({total_dur/60:.1f} menit, {len(ordered_tracks)} lagu) SELESAI DIRENDER!\n\n"
                    f"🎵 {plan['yt_title']}\n"
                    f"📦 Ukuran 1080p: {sz_mb:.1f} MB (tersimpan aman di GitHub Artifact!)\n\n"
                    "⚠️ BELUM BISA AUTO-UPLOAD KE YOUTUBE karena channel 'studio koplo beats' statusnya masih 'eligible' (<15 menit).\n"
                    "👉 Aktifkan 30 detik di YouTube Studio -> Setelan -> Channel -> Kelayakan fitur -> 2. Fitur menengah (Verifikasi HP), "
                    "setelah itu semua Full Album 1 Jam langsung auto-upload otomatis!"
                )
                print(msg, flush=True)
                _notify_telegram(msg, thumb_jpg)
            else:
                tags = plan.get("tags") or [
                    "dj koplo full bass", "dj koplo 2026", "dj slow bass", "cek sound horeg",
                    "full album dj koplo 1 jam", "studio koplo beats", "musik teman kerja",
                ]
                body = {
                    "snippet": {
                        "title": plan["yt_title"][:98],
                        "description": description[:4900],
                        "tags": tags,
                        "categoryId": "10",
                        "defaultLanguage": "id",
                        "defaultAudioLanguage": "id",
                    },
                    "status": {"privacyStatus": args.privacy, "selfDeclaredMadeForKids": False},
                }
                print(f"  ⬆️ Uploading {out_mp4.name} ({sz_mb:.1f} MB) ke YouTube...", flush=True)
                media = MediaFileUpload(str(out_mp4), chunksize=16 * 1024 * 1024, resumable=True, mimetype="video/mp4")
                req = yt.videos().insert(part="snippet,status", body=body, media_body=media)
                resp = None
                chunk_retries = 0
                while resp is None:
                    try:
                        status, resp = req.next_chunk()
                        chunk_retries = 0
                        if status:
                            print(f"     Upload: {int(status.progress() * 100)}%", flush=True)
                    except Exception as up_err:
                        chunk_retries += 1
                        if chunk_retries > 6:
                            _notify_telegram(
                                f"⚠️ Upload YouTube tertunda setelah 6x retry ({str(up_err)[:180]}). "
                                f"File MP4 1 Jam ({sz_mb:.1f} MB) tersimpan aman di GitHub Artifact!",
                                thumb_jpg,
                            )
                            raise
                        wait_s = 65 if "quotaExceeded" in str(up_err) else min(60, 4 * (2 ** (chunk_retries - 1)))
                        print(f"  ⚠️ Gangguan jaringan/kuota upload (retry {chunk_retries}/6 dalam {wait_s}s): {str(up_err)[:120]}", flush=True)
                        time.sleep(wait_s)
                vid_id = resp["id"]
                print(f"  ✅ LIVE ON YOUTUBE: https://youtu.be/{vid_id}", flush=True)
                if thumb_jpg.exists():
                    try:
                        yt.thumbnails().set(videoId=vid_id, media_body=MediaFileUpload(str(thumb_jpg), mimetype="image/jpeg")).execute()
                        print("  🖼️ Custom Thumbnail terpasang!", flush=True)
                    except Exception as e:
                        print(f"  ⚠️ Thumbnail err: {e}", flush=True)

                # Upload Auto-Shorts 9:16 linking straight back to the Full 1-Hour Album!
                for k, si in enumerate(short_items):
                    try:
                        s_desc = (
                            f"🎧 FULL ALBUM 1 JAM NONSTOP (Vol. {plan['vol_num']}):\nhttps://youtu.be/{vid_id}\n\n"
                            f"🔔 Jangan lupa SUBSCRIBE Studio Koplo Beats biar nggak ketinggalan Full Album 1 Jam & Cek Sound terbaru!\n"
                            f"💬 Tes pakai headset / subwoofer / audio mobil — tulis spek audio & request lagu berikutnya di komentar!\n\n"
                            f"🔊 Track: {si['track']['title']} ({si['track'].get('bpm', 128)} BPM)\n\n"
                            f"#Shorts {hashtags}"
                        )
                        s_body = {
                            "snippet": {
                                "title": si["title"],
                                "description": s_desc[:4900],
                                "tags": ["shorts", "dj koplo", "cek sound horeg", "dj slow bass", "full bass", *tags[:6]],
                                "categoryId": "10",
                                "defaultLanguage": "id",
                                "defaultAudioLanguage": "id",
                            },
                            "status": {"privacyStatus": args.privacy, "selfDeclaredMadeForKids": False},
                        }
                        print(f"  📱 Uploading Short {k+1}/{len(short_items)}: {si['title']}...", flush=True)
                        s_media = MediaFileUpload(str(si["path"]), chunksize=8 * 1024 * 1024, resumable=True, mimetype="video/mp4")
                        s_req = yt.videos().insert(part="snippet,status", body=s_body, media_body=s_media)
                        s_resp = None
                        while s_resp is None:
                            _, s_resp = s_req.next_chunk()
                        sid = s_resp["id"]
                        shorts_ids.append(sid)
                        print(f"  ✅ SHORT {k+1} LIVE: https://youtube.com/shorts/{sid}", flush=True)
                    except Exception as s_err:
                        print(f"  ⚠️ Upload Short {k+1} dilewati (video 1 jam tetap aman): {str(s_err)[:150]}", flush=True)

                # Update album_history.json
                hist_p = PROJECT_ROOT / "album_history.json"
                history = json.loads(hist_p.read_text(encoding="utf-8")) if hist_p.exists() else []
                history.append({
                    "vol_num": plan["vol_num"],
                    "niche_key": plan.get("niche_key", "dj_koplo_full_bass"),
                    "video_id": vid_id,
                    "shorts_ids": shorts_ids,
                    "yt_title": plan["yt_title"],
                    "duration_min": round(total_dur / 60.0, 2),
                    "track_titles": [t["title"] for t in ordered_tracks],
                    "published_at": int(time.time()),
                })
                hist_p.write_text(json.dumps(history, indent=2, ensure_ascii=False), encoding="utf-8")

                shorts_txt = ""
                if shorts_ids:
                    shorts_txt = "\n\n📱 Auto-Shorts Penarik Traffic:\n" + "\n".join(
                        f"• https://youtube.com/shorts/{sid}" for sid in shorts_ids
                    )
                _notify_telegram(
                    f"🚀 FULL ALBUM 1 JAM LIVE DI STUDIO KOPLO BEATS!\n\n"
                    f"🎵 {plan['yt_title']}\n"
                    f"🎛️ Niche: {niche_lbl}\n"
                    f"⏱️ Durasi: {total_dur/60:.1f} menit ({len(ordered_tracks)} track original)\n"
                    f"🔗 https://youtu.be/{vid_id}{shorts_txt}",
                    thumb_jpg,
                )


def main():
    ap = argparse.ArgumentParser(description="Studio Koplo Beats - 1-Hour Parallel Cloud Album Factory")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_plan = sub.add_parser("plan")
    p_plan.add_argument("--plan-json", required=True)
    p_plan.add_argument("--num-tracks", type=int, default=20)
    p_plan.add_argument("--track-sec", type=int, default=185)
    p_plan.add_argument("--title", default="")
    p_plan.add_argument("--niche", default="auto", choices=["auto", "dj_koplo_full_bass", "dj_slow_bass_mobil", "cek_sound_horeg"])

    p_sh = sub.add_parser("shard")
    p_sh.add_argument("--plan-json", required=True)
    p_sh.add_argument("--shard-index", type=int, required=True)
    p_sh.add_argument("--total-shards", type=int, default=20)
    p_sh.add_argument("--acestep-root", default="/tmp/ACE-Step-1.5")
    p_sh.add_argument("--out-dir", required=True)
    p_sh.add_argument("--use-lm", action="store_true")

    p_as = sub.add_parser("assemble")
    p_as.add_argument("--plan-json", required=True)
    p_as.add_argument("--tracks-dir", required=True)
    p_as.add_argument("--out-dir", required=True)
    p_as.add_argument("--fps", type=int, default=12)
    p_as.add_argument("--shorts-count", type=int, default=2)
    p_as.add_argument("--upload", action="store_true")
    p_as.add_argument("--privacy", default="public", choices=["public", "unlisted", "private"])

    args = ap.parse_args()
    if args.cmd == "plan":
        cmd_plan(args)
    elif args.cmd == "shard":
        cmd_shard(args)
    elif args.cmd == "assemble":
        cmd_assemble(args)


if __name__ == "__main__":
    main()
