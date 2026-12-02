"""
Studio Koplo Beats — 100% Autonomous Cloud ACE-Step 1.5 Viral Koplo Jawa Worker
Runs on GitHub Actions FREE CPU runners (16GB RAM) OR any CUDA GPU!
  1. Crafts 100% original viral-style Indonesian/Javanese Pop Koplo lyrics & hooks (inspired by top trending
     Indonesian Koplo vibes: LDR Lintas Benua ala Negoro Angin, Ambyar Galau, Gengsi Tapi Sayang, Joget TikTok, Perantauan)
  2. Auto-downloads & runs `acestep-v15-turbo` + `acestep-5Hz-lm-0.6B` melody planner (MIT License, 100% commercial-safe!)
  3. Applies 6-Stage Studio Koplo Auto-Mastering (-13.5 LUFS, De-Harsh AI, Sub-Bass Kendang, Analog Glue)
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

VIRAL_KOPLO_THEMES = {
    "negoro_angin_vibe": {
        "mood": "Pop Jawa Koplo LDR Viral (Gaya Negoro Angin)",
        "bpm": 126,
        "style": (
            "modern Indonesian Javanese pop koplo, viral campursari dangdut koplo, "
            "expressive emotional female vocal, catchy anthemic chorus, crisp acoustic guitar intro "
            "building into punchy syncopated kendang koplo drums, warm deep rounded bass guitar, "
            "sweet Javanese suling flute and brass fill, clean radio hit studio production"
        ),
        "default_title": "Kepisah Samudro",
        "default_lyrics": """[verse]
Wis ribuan kilo jarak tak tempuh demi sliramu
Mabur adoh nyebrang samudro ning negoro liyo
Atiku bungah ngarep ketemu karo awakmu
Nanging nyatane esemmu wis dudu kanggo aku

[chorus]
Kepisah samudro ning tanah rantau sing adoh
Nggayuh tresnamu saiki rasane wis ra mungkin
Biyen kowe janji bakal setia nganti tuwo
Saiki malah berubah dadi wong liyo ning mataku
Pait tenan rasane tresno jarak adoh iki
Bodohnya atiku isih wae sayang awakmu

[verse]
Lampu kutho adem ngancani tangisku wengi iki
Kembang ing taman ora seindah janji sing mbok ucapke
Aku mulih nggowo tatu jero ning njero dodo
Mugo kowe bahagia karo pilihan anyarmu

[chorus]
Kepisah samudro ning tanah rantau sing adoh
Nggayuh tresnamu saiki rasane wis ra mungkin
Biyen kowe janji bakal setia nganti tuwo
Saiki malah berubah dadi wong liyo ning mataku
Pait tenan rasane tresno jarak adoh iki
Bodohnya atiku isih wae sayang awakmu""",
    },
    "ambyar_sigar_vibe": {
        "mood": "Koplo Jawa Ambyar Patah Hati (Gaya Sigar / Nemen)",
        "bpm": 122,
        "style": (
            "Indonesian Javanese dangdut koplo ambyar, charismatic emotional male vocal, "
            "melancholic acoustic guitar and warm piano opening into energetic syncopated kendang drums, "
            "deep punchy bassline, soaring suling flute hook, modern studio production"
        ),
        "default_title": "Salahku Dewe",
        "default_lyrics": """[verse]
Wis tak perjuangke rino lan wengi tanpa sambat
Apa wae sing mbok jaluk mesthi tak turuti
Nanging atimu malah melirik liyane
Ninggalake aku dewekan kebak rasa perih

[chorus]
Salahku dewe terlalu percaya janjimu
Salahku dewe masrahke kabeh tresnaku
Saiki ati remuk sigar dadi loro
Kowe lungo nggandeng tangan wong liyo""",
    },
    "gengsi_stecu_vibe": {
        "mood": "Pop Koplo Gen-Z Viral (Gaya Gengsi Tapi Sayang)",
        "bpm": 128,
        "style": (
            "modern Indonesian pop dangdut koplo, upbeat catchy TikTok viral rhythm, "
            "playful bright female vocal, bouncy ketipung kendang percussion, groovy slap bass, "
            "catchy synth riff, super clean modern radio mix"
        ),
        "default_title": "Cuek Tapi Kangen",
        "default_lyrics": """[verse]
Pura pura cuek tiap kali ketemu kamu
Bales chat singkat padahal hati deg degan
Gengsi mau bilang kalau aku kangen berat
Tiap malam lihat fotomu sambil senyum sendiri

[chorus]
Gaya doang cuek padahal hatinya sayang
Bilang nggak peduli tapi selalu kepikiran
Ayo dong peka jangan cuma diam diam saja
Goyang pelan saja biar rasa ini jadi nyata""",
    },
    "joget_viral_vibe": {
        "mood": "DJ Koplo Joget Santuy Viral (Gaya Tabola Bale / Rungkad)",
        "bpm": 130,
        "style": (
            "high energy Indonesian dangdut koplo remix, viral danceable pop koplo, "
            "powerful energetic vocal, punchy fast kendang koplo groove, booming clean sub-bass, "
            "festive brass horn stabs and suling hook, modern club radio mix"
        ),
        "default_title": "Goyang Lali Masalah",
        "default_lyrics": """[verse]
Kerja keras dari pagi sampai ketemu malam
Kepala pusing mikirin cicilan dan tagihan
Mending kita kumpul bareng teman teman lama
Lupakan sejenak semua beban di dalam dada

[chorus]
Ayo goyang santai lupakan semua masalah
Ikuti kendang koplo biar hati jadi cerah
Hidup cuma sekali jangan dibawa susah
Senyum yang lebar besok pasti datang berkah""",
    },
    "perantauan_vibe": {
        "mood": "Koplo Rindu Kampung & Perantauan (Gaya Kalih Welasku)",
        "bpm": 116,
        "style": (
            "heartfelt Indonesian Javanese folk pop koplo, warm soulful male vocal, "
            "acoustic guitar strumming, deep smooth slow bass, rhythmic kendang koplo, "
            "nostalgic bamboo suling flute solo, crisp studio mix"
        ),
        "default_title": "Dalan Mulih",
        "default_lyrics": """[verse]
Lampu jalan malam menemani langkah anak rantau
Keringat jatuh demi senyum ibu di kampung halaman
Kadang hati lelah ingin segera pulang
Melihat sawah hijau dan hangatnya pelukan keluarga

[chorus]
Gusti paringono kuat ati lan langkahku
Mugo rezeki lancar dalan mulih dadi padang
Doa ibu selalu menjaga di setiap malam
Tak bawa pulang kabar bahagia untuk keluarga""",
    },
    "cerito_mustahil_vibe": {
        "mood": "Pop Akustik Jawa Koplo Ballad (Gaya Guyon Waton - Sadar Diri & Ikhlas)",
        "bpm": 82,
        "style": (
            "Indonesian Javanese acoustic pop dangdut koplo band, Yogyakarta warm heartfelt male lead vocal, "
            "bittersweet breakup ballad, crisp acoustic guitar and bright ukulele kentrung strumming, "
            "gentle syncopated ketipung kendang koplo groove, warm rounded bass guitar, "
            "emotional crying violin solo in chorus, warm live studio production"
        ),
        "default_title": "Ikhlas Ngalah",
        "default_lyrics": """[verse]
Aku ngerti sorot mripatmu wis ora podo
Langkahmu abot saben mlaku bareng karo aku
Pernah tak rasakke jerune tresno sing tulus
Nanging saiki mung nyisakke perih ning njero dodo

[chorus]
Aku sadar diri dudu pilihan utamamu maneh
Mekso bertahan mung gawe cerito sing mokal kelakon
Tak pilih ngalah mundur alon soko uripmu
Mugo kepergianku iso gawe tentrem atimu
Senajan abot rasane ngeculke tanganmu
Kenangan manis iki tak simpen dewe selawase

[verse]
Ora perlu kowe golek alesan kanggo pamit
Esemku iki nutupi tangis sing tak tahan dewe
Matur nuwun wis tau dadi bagean uripku
Saiki mlakuo nggolek bungah sing mbok karepke

[chorus]
Aku sadar diri dudu pilihan utamamu maneh
Mekso bertahan mung gawe cerito sing mokal kelakon
Tak pilih ngalah mundur alon soko uripmu
Mugo kepergianku iso gawe tentrem atimu
Senajan abot rasane ngeculke tanganmu
Kenangan manis iki tak simpen dewe selawase""",
    },
}

THEME_ORDER = list(VIRAL_KOPLO_THEMES.keys())


def plan_song_spec(idx: int, theme_key: str = "", use_default_showcase: bool = False) -> dict:
    chosen_key = theme_key if theme_key in VIRAL_KOPLO_THEMES else THEME_ORDER[idx % len(THEME_ORDER)]
    cfg = VIRAL_KOPLO_THEMES[chosen_key]
    bpm = cfg["bpm"] if use_default_showcase else cfg["bpm"] + random.choice([-2, 0, 2])

    if use_default_showcase:
        return {
            "theme": chosen_key,
            "title": cfg["default_title"],
            "mood": cfg["mood"],
            "bpm": bpm,
            "style": f"{cfg['style']}, {bpm} bpm",
            "lyrics": cfg["default_lyrics"].strip(),
        }

    keys = load_gemini_keys()
    if keys:
        from google import genai
        from google.genai import types

        prompt = (
            f"Buat 1 lagu 100% ORIGINAL bergaya {cfg['mood']} untuk channel YouTube 'Studio Koplo Beats'.\n"
            "PENTING: Jangan menyalin lirik lagu berhak cipta manapun — buat lirik dan judul 100% BARU yang super relate, "
            "emosional, catchy seperti lagu Koplo Jawa viral TikTok (campuran Bahasa Indonesia & Jawa ringan yang gampang dilafalkan).\n"
            "Kembalikan HANYA JSON valid:\n"
            '{"title": "Judul Keren 2-4 Kata (Jawa/Indo)", '
            '"style_extra": "3-5 keyword instrumen/vokal tambahan Bahasa Inggris", '
            '"lyrics": "Lirik lengkap format [verse] 4 baris, [chorus] 4-6 baris super catchy & nempel di telinga, [verse] 4 baris, [chorus] 4-6 baris."}'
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
                        print(f"  🧠 Lirik Viral Gemini OK ({model_name}): {d['title']}", flush=True)
                        return {
                            "theme": chosen_key,
                            "title": d["title"].strip(),
                            "mood": cfg["mood"],
                            "bpm": bpm,
                            "style": f"{cfg['style']}, {d.get('style_extra', '')}, {bpm} bpm",
                            "lyrics": d["lyrics"].strip(),
                        }
                except Exception as e:
                    print(f"  ⚠️ Lirik retry ({model_name}): {str(e)[:80]}", flush=True)

    return {
        "theme": chosen_key,
        "title": cfg["default_title"],
        "mood": cfg["mood"],
        "bpm": bpm,
        "style": f"{cfg['style']}, {bpm} bpm",
        "lyrics": cfg["default_lyrics"].strip(),
    }


def send_song_telegram(mp3_path: Path, spec: dict, dur_sec: float, stats: dict, lm_used: bool):
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if not token or not chat_id:
        print("  ℹ️ Telegram env tidak diset, skip kirim Telegram.", flush=True)
        return
    thumb = PROJECT_ROOT / "assets" / "stage_bg" / "stage_02_neon_sub_cone.jpg"
    lm_badge = "5Hz-LM-0.6B AKTIF (Melodi & Vokal Upgraded!)" if lm_used else "DiT Turbo"
    cap = (
        f"🔥 LAGU KOPLO JAWA VIRAL-STYLE — ACE-STEP 1.5 ({lm_badge})\n\n"
        f"🎵 Judul: {spec['title']}\n"
        f"🎛️ Vibe: {spec['mood']} · {spec['bpm']} BPM · {dur_sec:.0f} detik\n"
        f"🎚️ Auto-Mastering Studio 6-Tahap: {stats.get('input_lufs', '?')} -> {stats.get('target_lufs', -13.5)} LUFS\n"
        f"⚖️ 100% Lirik & Melodi Original (MIT License — Bebas Content ID & Aman Monetisasi YouTube!)"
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
                    "title": f"{spec['title']} (Koplo Studio Master)",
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
    ap = argparse.ArgumentParser(description="Studio Koplo Beats Cloud ACE-Step 1.5 Viral Vocal Koplo Producer")
    ap.add_argument("--acestep-root", default="/tmp/ACE-Step-1.5")
    ap.add_argument("--count", type=int, default=1)
    ap.add_argument("--duration", type=int, default=120)
    ap.add_argument("--preset", default="koplo_vocal", choices=["koplo_vocal", "koplo_horeg", "acoustic_warm"])
    ap.add_argument("--theme", default="", help="Pilih tema spesifik misal negoro_angin_vibe, ambyar_sigar_vibe, gengsi_stecu_vibe")
    ap.add_argument("--showcase-lyrics", action="store_true", help="Gunakan lirik showcase terbaik bawaan tema")
    ap.add_argument("--use-lm", action="store_true", help="Auto-download & aktifkan 5Hz-LM-0.6B planner")
    ap.add_argument("--out-dir", default="output_harvest")
    ap.add_argument("--send-telegram", action="store_true")
    args = ap.parse_args()

    import torch
    acestep_root = Path(args.acestep_root).resolve()
    sys.path.insert(0, str(acestep_root))

    from acestep.handler import AceStepHandler
    from acestep.llm_inference import LLMHandler
    from acestep.inference import GenerationParams, GenerationConfig, generate_music
    from acestep.model_downloader import ensure_lm_model
    import acestep.core.generation.handler.generate_music_execute as gme
    gme._DEFAULT_GENERATION_TIMEOUT = 2400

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
            ckpt_dir = acestep_root / "checkpoints"
            dl_ok, dl_msg = ensure_lm_model("acestep-5Hz-lm-0.6B", checkpoints_dir=ckpt_dir)
            print(f"  📦 ensure_lm_model ({time.time()-t_lm:.1f}s): ok={dl_ok} | {str(dl_msg)[:120]}", flush=True)
            if dl_ok:
                lm_msg, lm_ok = llm_handler.initialize(
                    checkpoint_dir=str(ckpt_dir),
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
        spec = plan_song_spec(i, args.theme, use_default_showcase=(args.showcase_lyrics and i == 0))
        slug = re.sub(r"[^a-z0-9]+", "_", spec["title"].lower()).strip("_")[:40]
        print(f"\n🎵 [{i+1}/{args.count}] Generating: '{spec['title']}' ({spec['mood']} · {spec['bpm']} BPM · {args.duration}s · LM={thinking_enabled})...", flush=True)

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
            "theme": spec["theme"],
            "title": spec["title"],
            "mood": spec["mood"],
            "bpm": spec["bpm"],
            "duration_sec": round(stats["duration_sec"], 2),
            "file": master_mp3.name,
            "style": spec["style"],
            "lyrics": spec["lyrics"],
            "lm_used": thinking_enabled,
            "wall_sec": round(time.time() - t0, 1),
        })
        if args.send_telegram:
            send_song_telegram(master_mp3, spec, stats["duration_sec"], stats, thinking_enabled)

    (out_dir / "catalog.json").write_text(json.dumps(catalog, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\n🎉 CLOUD HARVEST SELESAI: {len(catalog)} lagu mastered siap pakai di {master_dir}!", flush=True)


if __name__ == "__main__":
    main()
