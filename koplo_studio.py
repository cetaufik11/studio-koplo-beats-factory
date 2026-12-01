"""
Studio Koplo Beats — Unified All-in-One CLI (ACE-Step 1.5 + Suno MCP + Colab -> Auto-Mastering -> YouTube Album)

Subcommands:
  1. `python koplo_studio.py generate --count 1`
     Generates fresh Indonesian/Javanese Koplo vocal songs via ACE-Step 1.5 XL Turbo (requires free hf_token.txt),
     runs 6-stage Koplo Auto-Mastering (-13.5 LUFS), and saves into `input_songs/`.
  2. `python koplo_studio.py master --input input_songs --preset koplo_vocal`
     Runs 6-stage Studio Auto-Mastering on ANY folder of raw tracks (from Suno MCP, ACE-Step, or Colab).
  3. `python koplo_studio.py album --input input_songs --title "Koplo Jawa Ambyar 2026 | Full Album Nonstop" [--upload]`
     Masters + DJ crossfades + renders 1080p Studio Deck + Live Bass Equalizer + Thumbnail + uploads to `studio koplo beats`!
  4. `python koplo_studio.py status`
     Checks readiness of ALL engines (YouTube OAuth, Suno MCP config, Hugging Face token, Colab notebook, Stage artworks).
"""

import argparse
import json
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(PROJECT_ROOT))

from core.acestep_hf_generator import generate_acestep_song
from core.koplo_mastering_engine import master_single_ai_track

DEFAULT_SONGS = [
    (
        "01_Rembulan_Ing_Jogja",
        122,
        "Indonesian dangdut koplo, modern Javanese pop ambyar, charismatic emotional male vocal, "
        "punchy syncopated kendang drums, deep warm rounded bassline, melodic acoustic guitar, "
        "catchy bamboo suling flute hook, modern studio production, 122 bpm",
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
        "02_Pulang_Ke_Desa_Koplo",
        126,
        "Indonesian modern dangdut koplo, upbeat feel-good Javanese pop, bright female vocal, "
        "punchy kendang percussion, groovy bass guitar, crisp acoustic strumming, danceable rhythm, 126 bpm",
        """[verse]
Lelah bekerja jauh di kota orang
Hati ini selalu rindu ingin pulang
Melihat sawah hijau dan senyum ibu tersayang
Semua penat di dada langsung terasa hilang

[chorus]
Ayo pulang ke kampung halaman tercinta
Berkumpul hangat bersama seluruh keluarga
Lupakan sejenak semua beban dunia
Di desa kita kembali tertawa bahagia""",
    ),
    (
        "03_Hujan_Malam_Ambyar",
        114,
        "Indonesian slow koplo ballad, heartfelt female vocal, warm suling flute, "
        "deep rounded slow bass, rhythmic ketipung kendang groove, emotional pop dangdut, studio mix, 114 bpm",
        """[verse]
Rintik hujan jatuh membasahi jendela
Mengingatkan kisah kita yang telah lama sirna
Dulu kita berjanji saling menjaga rasa
Kini hanya kenangan yang tersisa di dada

[chorus]
Hujan malam ini terasa begitu syahdu
Menemani hati yang diam diam merindu
Biar waktu yang menyembuhkan semua lukaku
Cukup aku simpan doa baik untukmu""",
    ),
]


def cmd_status():
    mcp_p = Path.home() / ".gemini" / "config" / "mcp_config.json"
    suno_ok = False
    if mcp_p.exists():
        try:
            suno_ok = "suno" in json.loads(mcp_p.read_text(encoding="utf-8")).get("mcpServers", {})
        except Exception:
            pass
    hf_p = PROJECT_ROOT / "hf_token.txt"
    hf_ok = hf_p.exists() and bool(hf_p.read_text(encoding="utf-8").strip())
    yt_ok = (PROJECT_ROOT / "token.json").exists()
    colab_ok = (PROJECT_ROOT / "colab" / "Studio_Koplo_Beats_ACE_Step_Colab.ipynb").exists()
    stage_cnt = len(list((PROJECT_ROOT / "assets" / "stage_bg").glob("*.jpg")))
    songs_dir = PROJECT_ROOT / "input_songs"
    songs_cnt = len([p for p in songs_dir.glob("*") if p.suffix.lower() in (".wav", ".mp3", ".flac")]) if songs_dir.exists() else 0

    print("=== STUDIO KOPLO BEATS — STATUS SEMUA ENGINE ===")
    print(f"  1. YouTube OAuth (studio koplo beats) : {'✅ SIAP' if yt_ok else '❌ BELUM'}")
    print(f"  2. Suno Official MCP (api.suno.com)   : {'✅ TERPASANG (tinggal Login di MCP Servers)' if suno_ok else '❌ BELUM'}")
    print(f"  3. ACE-Step 1.5 ZeroGPU (hf_token.txt): {'✅ SIAP' if hf_ok else '⏳ BUTUH hf_token.txt gratis'}")
    print(f"  4. Google Colab Notebook (T4 Gratis)  : {'✅ SIAP' if colab_ok else '❌ BELUM'}")
    print(f"  5. Stage Visual Artworks              : ✅ {stage_cnt} master 16:9")
    print(f"  6. Koleksi Lagu di input_songs/       : 🎵 {songs_cnt} track")


def cmd_generate(args):
    raw_dir = PROJECT_ROOT / "input_songs" / "_raw"
    out_dir = PROJECT_ROOT / "input_songs"
    raw_dir.mkdir(parents=True, exist_ok=True)
    out_dir.mkdir(parents=True, exist_ok=True)

    for idx in range(min(args.count, len(DEFAULT_SONGS))):
        name, bpm, style, lyrics = DEFAULT_SONGS[idx]
        raw_p = raw_dir / f"{name}_RAW.wav"
        master_p = out_dir / f"{name}_MASTER.wav"
        generate_acestep_song(
            style_prompt=style,
            lyrics=lyrics,
            out_audio_path=raw_p,
            bpm=bpm,
            duration_sec=args.duration,
            vocal_lang="id",
            audio_format="wav",
        )
        master_single_ai_track(raw_p, master_p, preset=args.preset)
    print(f"\n✅ Selesai! Lagu sudah di-master & masuk ke {out_dir}")


def cmd_master(args):
    in_dir = Path(args.input)
    out_dir = Path(args.output) if args.output else in_dir / "mastered"
    out_dir.mkdir(parents=True, exist_ok=True)
    ref_p = Path(args.ref) if args.ref else None
    files = sorted([p for p in in_dir.iterdir() if p.suffix.lower() in (".wav", ".mp3", ".flac", ".m4a")])
    if not files:
        raise FileNotFoundError(f"Tidak ada file audio di {in_dir}")
    for f in files:
        out_w = out_dir / f"{f.stem}_MASTER.wav"
        master_single_ai_track(f, out_w, preset=args.preset, ref_audio=ref_p)
    print(f"\n✅ Semua {len(files)} lagu selesai di-mastering ke {out_dir}")


def cmd_album(args):
    cmd = [
        sys.executable,
        str(PROJECT_ROOT / "build_album_from_folder.py"),
        "--input", args.input,
        "--title", args.title,
        "--preset", args.preset,
        "--privacy", args.privacy,
    ]
    if args.skip_mastering:
        cmd.append("--skip-mastering")
    if args.no_host:
        cmd.append("--no-host")
    if args.upload:
        cmd.append("--upload")
    subprocess.run(cmd, check=True)


def main():
    ap = argparse.ArgumentParser(description="Studio Koplo Beats Unified All-in-One Factory")
    sub = ap.add_subparsers(dest="cmd", required=True)

    sub.add_parser("status", help="Cek status semua engine (Suno MCP, ACE-Step, Colab, YouTube)")

    g = sub.add_parser("generate", help="Generate lagu Koplo bervokal via ACE-Step 1.5 + Auto-Mastering")
    g.add_argument("--count", type=int, default=1)
    g.add_argument("--duration", type=int, default=150)
    g.add_argument("--preset", default="koplo_vocal", choices=["koplo_vocal", "koplo_horeg", "acoustic_warm"])

    m = sub.add_parser("master", help="Auto-Mastering 6-Tahap semua lagu mentah dari Suno/ACE-Step/Colab")
    m.add_argument("--input", required=True)
    m.add_argument("--output", default="")
    m.add_argument("--preset", default="koplo_vocal", choices=["koplo_vocal", "koplo_horeg", "acoustic_warm"])
    m.add_argument("--ref", default="")

    a = sub.add_parser("album", help="Rakit Full Album 1080p + Equalizer + Thumbnail (+ opsional upload YT)")
    a.add_argument("--input", default=str(PROJECT_ROOT / "input_songs"))
    a.add_argument("--title", default="Koplo Jawa Ambyar 2026 | Full Album Nonstop Teman Santai & Kerja")
    a.add_argument("--preset", default="koplo_vocal", choices=["koplo_vocal", "koplo_horeg", "acoustic_warm"])
    a.add_argument("--skip-mastering", action="store_true")
    a.add_argument("--no-host", action="store_true")
    a.add_argument("--upload", action="store_true")
    a.add_argument("--privacy", default="public", choices=["public", "unlisted", "private"])

    args = ap.parse_args()
    if args.cmd == "status":
        cmd_status()
    elif args.cmd == "generate":
        cmd_generate(args)
    elif args.cmd == "master":
        cmd_master(args)
    elif args.cmd == "album":
        cmd_album(args)


if __name__ == "__main__":
    main()
