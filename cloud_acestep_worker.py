"""
Studio Koplo Beats — 100% Autonomous Cloud ACE-Step 1.5 Vocal Koplo Worker
Runs on GitHub Actions FREE CPU runners (16GB RAM) OR any CUDA GPU!
  1. Crafts fresh catchy Indonesian/Javanese Koplo lyrics & style tags via Gemini Flash (with rock-solid fallback)
  2. Generates original vocal Koplo songs via `ACE-Step 1.5` (`acestep-v15-turbo` + `5Hz-LM-0.6B`, MIT License!)
  3. Applies 6-Stage Studio Koplo Auto-Mastering (`-13.5 LUFS`, De-Harsh AI, Sub-Bass Kendang, Analog Glue)
  4. Sends finished mastered MP3 straight to Telegram (`@datanusa_voice_bot`) and saves to `output_harvest/`!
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

from core.koplo_mastering_engine import master_single_ai_track
from core.lyria_koplo_engine import load_gemini_keys

KOPLO_MOODS = [
    (
        "Koplo Jawa Ambyar Galau",
        122,
        "Indonesian dangdut koplo, modern Javanese pop ambyar, charismatic emotional male vocal, "
        "punchy syncopated kendang drums, warm deep bassline, melodic acoustic guitar, catchy bamboo suling flute, studio mix",
    ),
    (
        "Pop Koplo Joget Santuy",
        126,
        "Indonesian modern dangdut koplo, upbeat catchy pop Jawa, bright expressive female vocal, "
        "punchy ketipung kendang beat, groovy bass guitar, crisp acoustic strumming, lively modern studio production",
    ),
    (
        "DJ Koplo Slow Bass Malam",
        116,
        "Indonesian DJ koplo slow bass, smooth emotional male vocal, deep warm sub-bass groove, "
        "crisp kendang percussion, modern synth pads, night roadtrip vibe, clean studio clarity",
    ),
    (
        "Koplo Akustik Hujan & Kopi",
        114,
        "Indonesian acoustic pop koplo ballad, warm soulful female vocal, acoustic guitar strumming, "
        "soft rhythmic kendang groove, sweet suling melody, cozy rainy night atmosphere",
    ),
]

FALLBACK_SONGS = [
    (
        "Rembulan Ing Jogja",
        """[verse]
Malam dingin menyapa sudut kota ini
Lampu jalan berkilau menemani sepi
Teringat janji manis yang dulu kau beri
Kini tinggal bayangan di dalam hati

[chorus]
Biarlah rindu ini mengalir perlahan
Di bawah sinar rembulan kita pernah berjalan
Walau kini langkah kita tak lagi sejalan
Namamu tetap indah dalam ingatan

[verse]
Kopi hangat di meja mulai terasa dingin
Angin malam berbisik membawa pesan rindu
Aku belajar ikhlas melepas semua ingin
Semoga bahagia selalu menyertaimu

[chorus]
Biarlah rindu ini mengalir perlahan
Di bawah sinar rembulan kita pernah berjalan
Walau kini langkah kita tak lagi sejalan
Namamu tetap indah dalam ingatan""",
    ),
    (
        "Pulang Ke Desa Tercinta",
        """[verse]
Lelah bekerja jauh di tanah rantau
Hati ini selalu rindu ingin pulang
Melihat sawah hijau dan langit biru
Semua penat di dada langsung terasa hilang

[chorus]
Ayo pulang ke kampung halaman tercinta
Berkumpul hangat bersama seluruh keluarga
Lupakan sejenak semua beban dunia
Di desa kita kembali tertawa bahagia""",
    ),
    (
        "Hujan Malam Di Malioboro",
        """[verse]
Rintik hujan jatuh membasahi jendela
Mengingatkan kisah kita yang telah lama sirna
Dulu kita berjanji saling menjaga rasa
Kini hanya doa tulus yang tersisa di dada

[chorus]
Hujan malam ini terasa begitu syahdu
Menemani hati yang diam diam merindu
Biar waktu yang menyembuhkan semua lukaku
Cukup aku simpan doa baik untukmu""",
    ),
]


def plan_song_spec(idx: int, mood_override: str = "") -> dict:
    mood_name, base_bpm, base_style = KOPLO_MOODS[idx % len(KOPLO_MOODS)]
    if mood_override:
        mood_name = mood_override
    bpm = base_bpm + random.choice([-2, 0, 2])
    keys = load_gemini_keys()

    if keys:
        from google import genai
        from google.genai import types

        prompt = (
            f"Buat 1 lagu ORIGINAL bergaya {mood_name} untuk channel YouTube 'Studio Koplo Beats'.\n"
            "Kembalikan HANYA JSON valid dengan format:\n"
            '{"title": "Judul Keren 2-4 Kata (Bahasa Indonesia/Jawa)", '
            '"style_extra": "3-5 keyword instrumen/vokal tambahan Bahasa Inggris", '
            '"lyrics": "Lirik lengkap Bahasa Indonesia (boleh campur sedikit kata Jawa ringan yang mudah dinyanyikan) '
            'dengan struktur [verse] 4 baris, [chorus] 4 baris super catchy & nempel di telinga, [verse] 4 baris, [chorus] 4 baris."}'
        )
        for model_name in ("gemini-2.5-flash", "gemini-2.5-flash-lite"):
            for k in keys[:3]:
                try:
                    c = genai.Client(api_key=k, http_options={"api_version": "v1beta", "timeout": 25000})
                    r = c.models.generate_content(
                        model=model_name,
                        contents=prompt,
                        config=types.GenerateContentConfig(response_mime_type="application/json"),
                    )
                    raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", (r.text or "").strip())
                    d = json.loads(raw)
                    if d.get("title") and d.get("lyrics"):
                        print(f"  🧠 Lirik Gemini OK ({model_name}): {d['title']}", flush=True)
                        return {
                            "title": d["title"].strip(),
                            "mood": mood_name,
                            "bpm": bpm,
                            "style": f"{base_style}, {d.get('style_extra', '')}, {bpm} bpm",
                            "lyrics": d["lyrics"].strip(),
                        }
                except Exception as e:
                    print(f"  ⚠️ Lirik retry ({model_name}): {str(e)[:80]}", flush=True)

    title, lyrics = FALLBACK_SONGS[idx % len(FALLBACK_SONGS)]
    return {"title": title, "mood": mood_name, "bpm": bpm, "style": f"{base_style}, {bpm} bpm", "lyrics": lyrics}


def send_song_telegram(mp3_path: Path, title: str, mood: str, bpm: int, dur_sec: float, stats: dict):
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if not token or not chat_id:
        print("  ℹ️ Telegram env tidak diset, skip kirim Telegram.", flush=True)
        return
    thumb = PROJECT_ROOT / "assets" / "stage_bg" / "stage_02_neon_sub_cone.jpg"
    cap = (
        f"🎵 LAGU KOPLO VOKAL ASLI — ACE-STEP 1.5 CLOUD (100% GRATIS & LEGAL MIT!)\n\n"
        f"🏷️ Judul: {title}\n"
        f"🎛️ Gaya: {mood} · {bpm} BPM · {dur_sec:.0f} detik\n"
        f"🎚️ Auto-Mastering Studio 6-Tahap: {stats.get('input_lufs', '?')} -> {stats.get('target_lufs', -13.5)} LUFS\n"
        f"⚖️ 100% Original, Bebas Content ID & Aman Monetisasi YouTube!"
    )
    with httpx.Client(timeout=120.0) as client:
        files = {"audio": (mp3_path.name, mp3_path.open("rb"), "audio/mpeg")}
        if thumb.exists():
            files["thumbnail"] = (thumb.name, thumb.open("rb"), "image/jpeg")
        try:
            r = client.post(
                f"https://api.telegram.org/bot{token}/sendAudio",
                data={
                    "chat_id": chat_id,
                    "title": f"{title} (Studio Master)",
                    "performer": "Studio Koplo Beats (ACE-Step 1.5)",
                    "duration": str(int(round(dur_sec))),
                    "caption": cap,
                },
                files=files,
            )
            print(f"  📨 Telegram sendAudio: {r.status_code} ok={r.json().get('ok')}", flush=True)
        finally:
            for fh in files.values():
                fh[1].close()


def main():
    ap = argparse.ArgumentParser(description="Studio Koplo Beats Cloud ACE-Step 1.5 Vocal Song Producer")
    ap.add_argument("--acestep-root", default="/tmp/ACE-Step-1.5")
    ap.add_argument("--count", type=int, default=1)
    ap.add_argument("--duration", type=int, default=90)
    ap.add_argument("--preset", default="koplo_vocal", choices=["koplo_vocal", "koplo_horeg", "acoustic_warm"])
    ap.add_argument("--mood", default="")
    ap.add_argument("--use-lm", action="store_true", help="Aktifkan 5Hz-LM-0.6B planner (melodi vokal makin kaya)")
    ap.add_argument("--out-dir", default="output_harvest")
    ap.add_argument("--send-telegram", action="store_true")
    args = ap.parse_args()

    import torch
    acestep_root = Path(args.acestep_root).resolve()
    sys.path.insert(0, str(acestep_root))

    from acestep.handler import AceStepHandler
    from acestep.llm_inference import LLMHandler
    from acestep.inference import GenerationParams, GenerationConfig, generate_music

    device = "cuda" if torch.cuda.is_available() else "cpu"
    print(f"🚀 Memuat ACE-Step 1.5 Turbo di device={device} (threads={torch.get_num_threads()})...", flush=True)

    t_init = time.time()
    dit_handler = AceStepHandler()
    status_msg, ok = dit_handler.initialize_service(
        project_root=str(acestep_root),
        config_path="acestep-v15-turbo",
        device=device,
    )
    print(f"  🎹 DiT init ({time.time()-t_init:.1f}s): ok={ok} | {str(status_msg)[:140]}", flush=True)
    if not ok:
        raise RuntimeError(f"DiT init gagal: {status_msg}")

    llm_handler = LLMHandler()
    thinking_enabled = False
    if args.use_lm:
        try:
            t_lm = time.time()
            lm_msg, lm_ok = llm_handler.initialize(
                checkpoint_dir=str(acestep_root / "checkpoints"),
                lm_model_path="acestep-5Hz-lm-0.6B",
                backend="pt",
                device=device,
            )
            print(f"  🧠 5Hz-LM-0.6B init ({time.time()-t_lm:.1f}s): ok={lm_ok} | {str(lm_msg)[:140]}", flush=True)
            thinking_enabled = bool(lm_ok)
        except Exception as e:
            print(f"  ⚠️ 5Hz-LM dilewati ({str(e)[:120]}), lanjut DiT-only turbo!", flush=True)

    out_dir = Path(args.out_dir).resolve()
    raw_dir = out_dir / "raw"
    master_dir = out_dir / "mastered"
    raw_dir.mkdir(parents=True, exist_ok=True)
    master_dir.mkdir(parents=True, exist_ok=True)

    catalog = []
    for i in range(args.count):
        t0 = time.time()
        spec = plan_song_spec(i, args.mood)
        slug = re.sub(r"[^a-z0-9]+", "_", spec["title"].lower()).strip("_")[:40]
        print(f"\n🎵 [{i+1}/{args.count}] Generating: '{spec['title']}' ({spec['bpm']} BPM, {args.duration}s, thinking={thinking_enabled})...", flush=True)

        params = GenerationParams(
            caption=spec["style"],
            lyrics=spec["lyrics"],
            vocal_language="id",
            bpm=int(spec["bpm"]),
            duration=float(args.duration),
            inference_steps=8,
            thinking=thinking_enabled,
            use_cot_caption=False,
        )
        cfg = GenerationConfig(
            batch_size=1,
            use_random_seed=True,
            audio_format="wav",
        )
        res = generate_music(dit_handler, llm_handler, params, cfg, save_dir=str(raw_dir))
        if not res.success or not res.audios:
            raise RuntimeError(f"ACE-Step gagal generate '{spec['title']}': {res.error}")

        raw_path = Path(res.audios[0]["path"])
        print(f"  ✅ Raw vocal audio selesai dalam {time.time()-t0:.1f}s: {raw_path.name}", flush=True)

        master_wav = master_dir / f"{i+1:02d}_{slug}_MASTER.wav"
        stats = master_single_ai_track(raw_path, master_wav, preset=args.preset)

        master_mp3 = master_dir / f"{i+1:02d}_{slug}_MASTER.mp3"
        subprocess.run(
            ["ffmpeg", "-y", "-i", str(master_wav), "-c:a", "libmp3lame", "-b:a", "256k", "-ar", "48000", "-ac", "2", str(master_mp3)],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True,
        )
        master_wav.unlink(missing_ok=True)

        catalog.append({
            "index": i + 1,
            "title": spec["title"],
            "mood": spec["mood"],
            "bpm": spec["bpm"],
            "duration_sec": round(stats["duration_sec"], 2),
            "file": master_mp3.name,
            "style": spec["style"],
            "lyrics": spec["lyrics"],
            "wall_sec": round(time.time() - t0, 1),
        })
        if args.send_telegram:
            send_song_telegram(master_mp3, spec["title"], spec["mood"], spec["bpm"], stats["duration_sec"], stats)

    (out_dir / "catalog.json").write_text(json.dumps(catalog, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\n🎉 CLOUD HARVEST SELESAI: {len(catalog)} lagu mastered siap pakai di {master_dir}!", flush=True)


if __name__ == "__main__":
    main()
