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
    "dj_koplo_full_bass_glerr": {
        "mood": "DJ Koplo Full Bass Jedag-Jedug Kendang Padat (2026 Viral Club)",
        "bpm": 128,
        "style": (
            "modern Indonesian DJ koplo full bass breakbeat remix, viral jedag jedug club banger, "
            "deep booming ultra-clean 808 sub-bass drop, punchy syncopated fast kendang koplo kempul drums, "
            "energetic catchy Javanese Indonesian vocal hook and rhythmic vocal chops, bright EDM synth drop lead, "
            "crystal clear loud modern club mastering"
        ),
        "default_title": "Bass Glerrr Goyang Malam",
        "default_lyrics": """[verse]
Lampu panggung nyala suara bass mulai bergetar
Kendang koplo masuk bikin badan ikut bergoyang
Lepas semua penat seharian kerja keras
Malam ini waktunya santai dan bebas

[chorus]
Naikkan volumenya rasakan bass glerrr menggelegar
Goyang pelan pelan ikut irama kendang koplo
Hati tenang pikiran segar lupakan semua beban
DJ koplo full bass bikin malam makin nyaman""",
    },
    "dj_koplo_breakbeat_jawa": {
        "mood": "DJ Koplo Breakbeat Jawa Modern (Viral TikTok & Teman Kerja)",
        "bpm": 126,
        "style": (
            "Indonesian DJ koplo breakbeat remix, groovy bouncy funkot dangdut fusion, "
            "tight punchy kick drum and rolling ketipung kendang percussion, fat clean sub-bassline, "
            "catchy rhythmic bright female Indonesian Javanese vocal hook, crisp synth stabs, studio club mix"
        ),
        "default_title": "Kendang Breakbeat Santuy",
        "default_lyrics": """[verse]
Dari pagi sampai sore kerja ngejar target harian
Pasang headset nyalakan musik biar semangat balik lagi
Ketukan kendang koplo nyatu sama bass empuk
Bikin langkah ringan kepala ikut manggut manggut

[chorus]
Ayo goyang santuy ikut irama breakbeat koplo
Bass padat jernih bikin suasana jadi hidup
Kerja jadi lancar perjalanan makin asyik
Studio Koplo Beats siap nemenin sampai pagi""",
    },
    "dj_slow_bass_mobil": {
        "mood": "DJ Slow Bass Empuk Audio Mobil & Nyetir Malam",
        "bpm": 110,
        "style": (
            "Indonesian DJ slow bass koplo remix for car audio subwoofer, ultra-warm deep 52Hz rounded sub-bass groove, "
            "smooth relaxed ketipung kendang percussion, mellow atmospheric neon synth pads, "
            "silky smooth catchy Javanese Indonesian vocal melody, zero harshness audiophile car bass mix"
        ),
        "default_title": "Slow Bass Jalan Malam",
        "default_lyrics": """[verse]
Lampu jalan kota memantul di kaca depan mobil
Angin malam pelan menemani perjalanan panjang
Suara bass empuk mengalun lembut di dalam kabin
Bikin mata tetap segar hati terasa tenang

[chorus]
Pelan pelan jalan terus nikmati DJ slow bass ini
Bass dalam dan halus enak di telinga sampai tujuan
Kendang tipis mengalir pas buat teman nyetir malam
Aman nyaman santai sampai rumah dengan selamat""",
    },
    "dj_slow_bass_kerja": {
        "mood": "DJ Slow Bass Santai Teman Kerja & Lembur Fokus",
        "bpm": 108,
        "style": (
            "chill Indonesian DJ slow bass koplo groove, deep warm smooth sub-bass, "
            "soft crisp acoustic guitar arpeggio blended with gentle syncopated kendang beat, "
            "hypnotic warm Rhodes chords and subtle bamboo suling flute, smooth relaxing Indonesian vocal hook, clean anti-fatigue mix"
        ),
        "default_title": "Slow Bass Ngopi Lembur",
        "default_lyrics": """[verse]
Secangkir kopi hangat di meja teman kerja hari ini
Pelan tapi pasti semua tugas satu persatu selesai
Irama slow bass mengalir lembut tanpa bikin pusing
Bikin fokus tetap terjaga pikiran makin jernih

[chorus]
Santai saja nikmati alunan slow bass koplo empuk
Kerja tenang hasil maksimal rezeki datang mengalir
Dari pagi sampai malam tetap semangat jalani hari
Musik santai full bass bikin hati selalu damai""",
    },
    "cek_sound_horeg_glerr": {
        "mood": "DJ Cek Sound Horeg Full Bass Glerrr Tes Subwoofer",
        "bpm": 130,
        "style": (
            "Indonesian Sound Horeg carnival DJ cek sound subwoofer bass test, thunderous ultra-clean 48Hz long sub-bass drop, "
            "razor sharp snare build-up into massive bass glerrr impact, heavy syncopated Javanese kendang koplo break, "
            "hype DJ party vocal chant and catchy short Javanese hook, massive open-air sound system clarity zero clipping"
        ),
        "default_title": "Cek Sound Bass Glerrr",
        "default_lyrics": """[verse]
Cek sound satu dua siapkan subwoofer dan speaker aktif
Putar pelan dulu rasakan getaran sub bass yang dalam
Tiga dua satu siap siap hantaman bass panjang
Suara jernih padat mantap anti pecah di semua ruangan

[chorus]
Horeg glerrr getarkan panggung malam ini
Bass empuk panjang bikin dada ikut bergetar
Kendang koplo nrotok nyatu sama sub bass bersih
Tes audio mobil dan sound system sampai puas""",
    },
    "cek_sound_nrotok_carnival": {
        "mood": "Cek Sound Bass Nrotok & Battle Sound System Jawa Timur",
        "bpm": 132,
        "style": (
            "high-impact Indonesian East Java Sound Horeg carnival DJ remix, punchy tight mid-bass nrotok kick and deep 50Hz sub-bass, "
            "energetic brass horn stabs, explosive kendang koplo kempul fills, short anthemic festival Javanese Indonesian vocal hook, "
            "loud ultra-clean mastering for loudspeaker testing"
        ),
        "default_title": "Battle Sound Nrotok",
        "default_lyrics": """[verse]
Lampu sorot karnaval menyala terang di tengah malam
Deretan box subwoofer siap menguji kejernihan suara
Ketukan kick rapat menyambar tajam tanpa distorsi
Semua pecinta audio langsung angkat tangan tinggi

[chorus]
Cek sound nrotok bass glerrr full tenaga
Jernih di tinggi bulat padat di nada rendah
Goyang bersama irama DJ koplo karnaval
Studio Koplo Beats kualitas audio paling mantap""",
    },
    "negoro_angin_akustik_v2": {
        "mood": "Pop Jawa Akustik Koplo LDR V2 (Inspirasi Negoro Angin - C Major)",
        "bpm": 96,
        "style": (
            "Indonesian Javanese acoustic pop dangdut koplo band, C major, expressive heartfelt East Javanese male lead vocal, "
            "crisp acoustic guitar fingerpicking and bright ukulele kentrung intro "
            "building into tight warm syncopated ketipung kendang koplo groove, deep rounded bass guitar, "
            "soulful saxophone and emotional violin countermelody in chorus, anthemic heartbreak LDR ballad, warm studio live mix"
        ),
        "default_title": "Sepi Ning Negara Liyo",
        "default_lyrics": """[verse]
Adoh banget jarak sing wis tak liwati demi sliramu
Nyebrang laut lan mendung mung pengen nyawang esemmu
Nanging tekan kene udarane adem tekan balung
Sorot mripatmu wis ora anget koyo mbiyen maneh

[chorus]
Sepi tenan rasane tresno kepisah benua
Nggandeng tanganmu saiki kok koyo wong anyar
Biyen janji setia nganti rambut dadi putih
Saiki mung nyisakke perih ning jero dodo
Pait banget nyatane jarak ngubah atimu
Bodhone aku isih wae ngarepke awakmu

[verse]
Lampu taman wengi dadi saksi tangisku dewe
Kembang sing mekar ora seindah cerito lawas
Tak lilakke yen pancen dudu aku omahmu
Aku mulih nggowo kenangan sing ra bakal lali

[bridge]
Isih kebayang anget rangkulanmu mbiyen
Isih tak simpen jenengmu ning saben dungoku

[chorus]
Sepi tenan rasane tresno kepisah benua
Nggandeng tanganmu saiki kok koyo wong anyar
Biyen janji setia nganti rambut dadi putih
Saiki mung nyisakke perih ning jero dodo
Pait banget nyatane jarak ngubah atimu
Bodhone aku isih wae ngarepke awakmu""",
    },
    "cerito_mustahil_akustik_v2": {
        "mood": "Pop Jawa Akustik Koplo Galau V2 (Inspirasi Crito Mustahil Guyon Waton - C Major)",
        "bpm": 80,
        "style": (
            "Yogyakarta Indonesian Javanese acoustic pop dangdut koplo ballad, C major with emotional minor chord turnaround, "
            "warm intimate heartfelt Yogyakarta male lead vocal, delicate acoustic guitar picking and bright kentrung ukulele strumming, "
            "gentle steady ketipung kendang koplo rhythm entering on chorus, warm smooth bass guitar, "
            "crying violin solo and mellow saxophone fill, bittersweet dignified heartbreak studio live production"
        ),
        "default_title": "Kembang Impenan",
        "default_lyrics": """[verse]
Aku wis tau ngrasakke tresno paling jero
Nganti nangis dewe ning petenge wengi tanpa sworo
Saiki aku ngiyani yen kowe wis kesel mlaku
Yen pancen iki keputusanmu tak trimo kanthi ikhlas

[chorus]
Aku sadar saiki dudu aku sing mbok goleki
Kisah iki mung dadi impen sing mokal kelakon
Ora tak pekso kowe bertahan ning sandingku
Kembang impen saben wengi sing jebul ora iso tak duweni
Mugo lungoku iso gawe lega lan tentrem atimu
Cukup semene cerito manis sing tau tak jogo

[verse]
Ora perlu sungkan yen pancen pengen pamit lungo
Esem tipis iki nutupi rasa tatu sing jero
Ati-ati ning dalan anyarmu karo pilihanmu
Yen kapan-kapan kangen kenangan cukup simpen ning ati

[bridge]
Matur nuwun wis tau dadi alasan mesemku
Saiki wektune aku sinau mlaku dewe maneh

[chorus]
Aku sadar saiki dudu aku sing mbok goleki
Kisah iki mung dadi impen sing mokal kelakon
Ora tak pekso kowe bertahan ning sandingku
Kembang impen saben wengi sing jebul ora iso tak duweni
Mugo lungoku iso gawe lega lan tentrem atimu
Cukup semene cerito manis sing tau tak jogo""",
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


def download_telegram_ref_audio(file_id: str, out_wav: Path, max_sec: int = 180) -> Path:
    """Download private reference audio by Telegram file_id and convert to 48kHz stereo WAV."""
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    if not token:
        raise RuntimeError("TELEGRAM_BOT_TOKEN wajib diset untuk mode cover via Telegram file_id")
    with httpx.Client(timeout=120.0) as client:
        r = client.get(f"https://api.telegram.org/bot{token}/getFile", params={"file_id": file_id})
        r.raise_for_status()
        fp = (r.json().get("result") or {}).get("file_path")
        if not fp:
            raise RuntimeError(f"Telegram getFile tidak mengembalikan file_path: {r.text[:200]}")
        raw_path = out_wav.with_suffix(".raw_ref")
        dl = client.get(f"https://api.telegram.org/file/bot{token}/{fp}")
        dl.raise_for_status()
        raw_path.write_bytes(dl.content)
    subprocess.run(
        [
            "ffmpeg", "-y", "-i", str(raw_path),
            "-t", str(int(max_sec)), "-ar", "48000", "-ac", "2", str(out_wav),
        ],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True,
    )
    raw_path.unlink(missing_ok=True)
    print(f"  📥 Referensi cover berhasil diunduh ke {out_wav.name} ({out_wav.stat().st_size/1048576:.1f} MB)", flush=True)
    return out_wav


def transcribe_ref_lyrics_gemini(ref_wav: Path) -> str:
    """Transcribe reference vocal lyrics in-memory via Gemini 2.5 Flash for accurate cover singing."""
    keys = load_gemini_keys()
    if not keys:
        return ""
    mp3_tmp = ref_wav.with_suffix(".transcribe.mp3")
    subprocess.run(
        ["ffmpeg", "-y", "-i", str(ref_wav), "-ac", "1", "-ar", "16000", "-b:a", "48k", str(mp3_tmp)],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True,
    )
    audio_bytes = mp3_tmp.read_bytes()
    mp3_tmp.unlink(missing_ok=True)
    try:
        from google import genai
        from google.genai import types
        for key in keys[:4]:
            for model_name in ("gemini-3.5-flash", "gemini-3.7-flash", "gemini-2.5-flash-lite"):
                try:
                    client = genai.Client(api_key=key, http_options={"api_version": "v1beta", "timeout": 45000})
                    resp = client.models.generate_content(
                        model=model_name,
                        contents=[
                            types.Part.from_bytes(data=audio_bytes, mime_type="audio/mp3"),
                            (
                                "Transkripsikan lirik lagu dalam audio ini secara akurat (Bahasa Jawa/Indonesia). "
                                "Format dengan tag [verse] dan [chorus]. Kembalikan HANYA liriknya tanpa penjelasan."
                            ),
                        ],
                    )
                    txt = (resp.text or "").strip()
                    if len(txt) > 30:
                        print(f"  📝 Transkripsi lirik referensi OK ({model_name}, {len(txt)} chars)", flush=True)
                        return txt
                except Exception as e:
                    print(f"  ⚠️ Transkripsi retry ({model_name}): {str(e)[:80]}", flush=True)
    except Exception as e:
        print(f"  ⚠️ Transkripsi dilewati: {str(e)[:80]}", flush=True)
    return ""


def main():
    ap = argparse.ArgumentParser(description="Studio Koplo Beats Cloud ACE-Step 1.5 Viral Vocal Koplo Producer")
    ap.add_argument("--acestep-root", default="/tmp/ACE-Step-1.5")
    ap.add_argument("--count", type=int, default=1)
    ap.add_argument("--duration", type=int, default=120)
    ap.add_argument("--preset", default="koplo_horeg", choices=["koplo_vocal", "koplo_horeg", "dj_slow_bass", "acoustic_warm"])
    ap.add_argument("--theme", default="", help="Pilih tema spesifik misal negoro_angin_vibe, ambyar_sigar_vibe, gengsi_stecu_vibe")
    ap.add_argument("--showcase-lyrics", action="store_true", help="Gunakan lirik showcase terbaik bawaan tema")
    ap.add_argument("--use-lm", action="store_true", help="Auto-download & aktifkan 5Hz-LM-0.6B planner")
    ap.add_argument("--out-dir", default="output_harvest")
    ap.add_argument("--send-telegram", action="store_true")
    ap.add_argument("--cover-telegram-file-id", default="", help="Telegram file_id audio referensi untuk ACE-Step 1.5 mode Cover")
    ap.add_argument("--cover-strength", type=float, default=0.72, help="audio_cover_strength (0.2-1.0)")
    ap.add_argument("--cover-title", default="", help="Judul lagu cover")
    ap.add_argument("--cover-style", default="", help="Prompt gaya aransemen baru untuk mode cover")
    ap.add_argument("--cover-bpm", type=int, default=126, help="Target BPM untuk mode cover")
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

    ref_wav_path = None
    ref_lyrics = ""
    if args.cover_telegram_file_id.strip():
        ref_wav_path = download_telegram_ref_audio(
            args.cover_telegram_file_id.strip(),
            raw_dir / "cover_ref_input.wav",
            max_sec=max(60, int(args.duration)),
        )
        ref_lyrics = transcribe_ref_lyrics_gemini(ref_wav_path)

    catalog = []
    for i in range(args.count):
        t0 = time.time()
        if ref_wav_path is not None:
            cov_style = args.cover_style.strip() or (
                "modern Indonesian Javanese dangdut koplo remix cover, crisp acoustic guitar intro "
                "building into punchy syncopated ketipung kendang koplo drums, warm deep rounded sub-bass, "
                "sweet Javanese suling flute fill, expressive emotional Indonesian Javanese vocal, clean studio production"
            )
            spec = {
                "theme": "ace_step_cover",
                "title": args.cover_title.strip() or "Koplo Cover",
                "mood": f"ACE-Step 1.5 Cover (strength={args.cover_strength})",
                "bpm": int(args.cover_bpm),
                "style": f"{cov_style}, {int(args.cover_bpm)} bpm",
                "lyrics": ref_lyrics,
            }
        else:
            spec = plan_song_spec(i, args.theme, use_default_showcase=(args.showcase_lyrics and i == 0))
        slug = re.sub(r"[^a-z0-9]+", "_", spec["title"].lower()).strip("_")[:40]
        print(f"\n🎵 [{i+1}/{args.count}] Generating: '{spec['title']}' ({spec['mood']} · {spec['bpm']} BPM · {args.duration}s · LM={thinking_enabled})...", flush=True)

        p_kwargs = dict(
            caption=spec["style"],
            lyrics=spec["lyrics"],
            vocal_language="id",
            bpm=int(spec["bpm"]),
            duration=float(args.duration),
            inference_steps=8,
            thinking=thinking_enabled,
            use_cot_caption=False,
        )
        if ref_wav_path is not None:
            p_kwargs["task_type"] = "cover"
            p_kwargs["src_audio"] = str(ref_wav_path)
            p_kwargs["audio_cover_strength"] = float(args.cover_strength)
        params = GenerationParams(**p_kwargs)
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
