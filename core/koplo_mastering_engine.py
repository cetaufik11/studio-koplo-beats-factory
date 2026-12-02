"""
Studio Koplo Beats - 6-Stage Studio-Grade Auto-Mastering Engine for AI Music (ACE-Step 1.5 / Suno AI)
Fixes the 5 classic problems of raw AI-generated songs:
  1. Removes dead leading/trailing silence (so full albums flow nonstop!)
  2. Tames harsh/metallic AI vocal & cymbal frequencies (3.6kHz & 6.2kHz surgical dip)
  3. Cleans muddy low-mids (290Hz) & sculpts warm, rounded Koplo sub-bass + kendang punch (55Hz / 110Hz)
  4. Adds subtle analog bus glue compression + gentle stereo widening (+12% side energy)
  5. Normalizes every track to consistent YouTube broadcast loudness (-13.5 LUFS, -1.0 dBTP True Peak)
  6. Stitches full album with seamless DJ crossfades + exact 00:00 YouTube chapter timestamps!
"""

import array
import json
import math
import re
import subprocess
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

SAMPLE_RATE = 48000

# Studio mastering presets tailored per music style
MASTERING_PRESETS = {
    "koplo_vocal": {
        "label": "Koplo Jawa / Dangdut Vocal Studio",
        "target_i": -13.5,
        "target_tp": -1.0,
        "target_lra": 7.0,
        "eq_chain": (
            "highpass=f=28:poles=2,"
            "equalizer=f=55:t=q:w=1.1:g=2.6,"
            "equalizer=f=110:t=q:w=1.3:g=1.4,"
            "equalizer=f=290:t=q:w=1.2:g=-1.8,"
            "equalizer=f=2400:t=q:w=1.4:g=1.1,"
            "equalizer=f=3800:t=q:w=1.8:g=-2.2,"
            "equalizer=f=6400:t=q:w=2.0:g=-1.8,"
            "equalizer=f=11500:t=q:w=0.9:g=1.8"
        ),
        "glue": "acompressor=threshold=-16dB:ratio=2.2:attack=18:release=140:makeup=1.4,stereotools=mlev=1.0:slev=1.12",
    },
    "koplo_horeg": {
        "label": "DJ Koplo Full Bass / Sound Horeg Glerrr",
        "target_i": -12.5,
        "target_tp": -1.0,
        "target_lra": 6.0,
        "eq_chain": (
            "highpass=f=28:poles=2,"
            "equalizer=f=48:t=q:w=1.1:g=3.9,"
            "equalizer=f=86:t=q:w=1.2:g=2.1,"
            "equalizer=f=310:t=q:w=1.3:g=-2.4,"
            "equalizer=f=2600:t=q:w=1.4:g=1.0,"
            "equalizer=f=3900:t=q:w=1.8:g=-2.1,"
            "equalizer=f=6500:t=q:w=2.0:g=-1.6,"
            "equalizer=f=11500:t=q:w=1.0:g=2.0"
        ),
        "glue": "acompressor=threshold=-14dB:ratio=2.5:attack=14:release=115:makeup=1.6,stereotools=mlev=1.0:slev=1.16",
    },
    "dj_slow_bass": {
        "label": "DJ Slow Bass Empuk (Audio Mobil & Teman Kerja)",
        "target_i": -13.0,
        "target_tp": -1.0,
        "target_lra": 6.5,
        "eq_chain": (
            "highpass=f=28:poles=2,"
            "equalizer=f=52:t=q:w=1.0:g=3.3,"
            "equalizer=f=95:t=q:w=1.2:g=1.6,"
            "equalizer=f=295:t=q:w=1.2:g=-2.0,"
            "equalizer=f=3800:t=q:w=1.8:g=-2.3,"
            "equalizer=f=6600:t=q:w=2.0:g=-1.9,"
            "equalizer=f=11000:t=q:w=0.9:g=1.4"
        ),
        "glue": "acompressor=threshold=-15dB:ratio=2.2:attack=18:release=135:makeup=1.4,stereotools=mlev=1.0:slev=1.14",
    },
    "acoustic_warm": {
        "label": "Warm Acoustic / Cafe Santai",
        "target_i": -14.0,
        "target_tp": -1.0,
        "target_lra": 8.0,
        "eq_chain": (
            "highpass=f=32:poles=2,"
            "equalizer=f=65:t=q:w=1.1:g=1.6,"
            "equalizer=f=280:t=q:w=1.2:g=-1.4,"
            "equalizer=f=3700:t=q:w=1.8:g=-2.0,"
            "equalizer=f=6500:t=q:w=2.0:g=-1.6,"
            "equalizer=f=12000:t=q:w=0.9:g=1.6"
        ),
        "glue": "acompressor=threshold=-18dB:ratio=1.8:attack=22:release=160:makeup=1.2,stereotools=mlev=1.0:slev=1.10",
    },
}


def get_audio_dur(path: Path) -> float:
    out = subprocess.check_output(
        [
            "ffprobe", "-v", "error", "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1", str(path),
        ],
        text=True,
    )
    return float(out.strip())


def _measure_loudness(audio_path: Path, pre_chain: str, target_i: float, target_tp: float, target_lra: float) -> dict | None:
    """Pass 1 of EBU R128 2-pass linear studio loudnorm measurement."""
    af = f"{pre_chain},loudnorm=I={target_i}:TP={target_tp}:LRA={target_lra}:print_format=json"
    res = subprocess.run(
        ["ffmpeg", "-y", "-i", str(audio_path), "-af", af, "-f", "null", "-"],
        capture_output=True, text=True,
    )
    if res.returncode != 0:
        return None
    matches = re.findall(r"\{[^{}]*\"input_i\"[^{}]*\}", res.stderr, flags=re.S)
    if not matches:
        return None
    try:
        return json.loads(matches[-1])
    except Exception:
        return None


def master_single_ai_track(
    in_audio: Path,
    out_wav: Path,
    preset: str = "koplo_vocal",
    trim_silence: bool = True,
    two_pass_loudnorm: bool = True,
    ref_audio: Path | None = None,
) -> dict:
    """
    Applies 6-stage studio mastering to a raw AI track (ACE-Step 1.5 / Suno AI).
    - Optional Matchering reference mastering if `ref_audio` is provided and `matchering` is installed.
    - Otherwise runs surgical 6-stage FFmpeg studio chain with 2-pass EBU R128 linear loudnorm!
    Returns dict with duration_sec and measured loudness stats.
    """
    cfg = MASTERING_PRESETS.get(preset, MASTERING_PRESETS["koplo_vocal"])
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    work_in = in_audio

    # Optional Matchering Reference Mastering (if user supplies a studio reference track)
    tmp_matched = None
    if ref_audio and ref_audio.exists():
        try:
            import matchering as mg
            tmp_matched = out_wav.with_suffix(".matched.wav")
            mg.process(
                target=str(in_audio),
                reference=str(ref_audio),
                results=[mg.pcm24(str(tmp_matched))],
            )
            work_in = tmp_matched
            print(f"  🎯 Reference Mastering (Matchering) OK: {in_audio.name}", flush=True)
        except Exception as e:
            print(f"  ⚠️ Matchering dilewati ({str(e)[:70]}), lanjut Studio DSP Chain...", flush=True)

    # Trim dead leading & trailing silence cleanly (fixes Suno/ACE-Step dead-air gaps!)
    trim_filter = (
        "silenceremove=start_periods=1:start_duration=0.15:start_threshold=-46dB,"
        "areverse,"
        "silenceremove=start_periods=1:start_duration=0.20:start_threshold=-46dB,"
        "areverse"
    )
    pre_parts = []
    if trim_silence:
        pre_parts.append(trim_filter)
    pre_parts.append(cfg["eq_chain"])
    pre_parts.append(cfg["glue"])
    pre_chain = ",".join(pre_parts)

    target_i = cfg["target_i"]
    target_tp = cfg["target_tp"]
    target_lra = cfg["target_lra"]

    measured = _measure_loudness(work_in, pre_chain, target_i, target_tp, target_lra) if two_pass_loudnorm else None

    if measured and all(k in measured for k in ("input_i", "input_tp", "input_lra", "input_thresh", "target_offset")):
        ln = (
            f"loudnorm=I={target_i}:TP={target_tp}:LRA={target_lra}:"
            f"measured_I={measured['input_i']}:measured_TP={measured['input_tp']}:"
            f"measured_LRA={measured['input_lra']}:measured_thresh={measured['input_thresh']}:"
            f"offset={measured['target_offset']}:linear=true:print_format=summary"
        )
    else:
        ln = f"loudnorm=I={target_i}:TP={target_tp}:LRA={target_lra}"

    # Final safety true-peak limiter + clean micro fade-in/out so zero clicks on track boundaries
    full_af = f"{pre_chain},{ln},alimiter=limit=0.89:attack=5:release=50,aresample={SAMPLE_RATE}"

    res = subprocess.run(
        [
            "ffmpeg", "-y", "-i", str(work_in),
            "-af", full_af,
            "-ar", str(SAMPLE_RATE), "-ac", "2", "-c:a", "pcm_s16le",
            str(out_wav),
        ],
        capture_output=True, text=True,
    )
    if tmp_matched and tmp_matched.exists():
        tmp_matched.unlink(missing_ok=True)
    if res.returncode != 0:
        raise RuntimeError(f"Mastering gagal untuk {in_audio.name}:\n{res.stderr[-1200:]}")

    dur = get_audio_dur(out_wav)
    in_lufs = measured.get("input_i", "?") if measured else "?"
    print(f"  🎚️ Mastered [{preset}] {in_audio.name} -> {out_wav.name} ({dur:.1f}s | {in_lufs} -> {target_i} LUFS)", flush=True)
    return {"path": out_wav, "duration_sec": dur, "input_lufs": in_lufs, "target_lufs": target_i}


def stitch_mastered_album(
    mastered_wavs: list[Path],
    out_album_mp3: Path,
    host_wav: Path | None = None,
    crossfade_sec: float = 3.5,
    bitrate: str = "256k",
) -> tuple[float, list[dict]]:
    """
    Stitches pre-mastered tracks with smooth equal-power DJ crossfades, optional MC/DJ intro with sidechain ducking,
    and returns (total_duration_sec, exact_chapters_list).
    """
    if not mastered_wavs:
        raise ValueError("Tidak ada file audio untuk digabung menjadi album!")

    work_dir = out_album_mp3.parent
    work_dir.mkdir(parents=True, exist_ok=True)
    durs = [get_audio_dur(p) for p in mastered_wavs]

    stitched_wav = work_dir / "_album_stitched_master.wav"
    chapters = []
    cur_t = 0.0

    if len(mastered_wavs) == 1:
        fade_out = max(0.5, durs[0] - 2.0)
        subprocess.run(
            [
                "ffmpeg", "-y", "-i", str(mastered_wavs[0]),
                "-af", f"afade=t=in:st=0:d=0.6,afade=t=out:st={fade_out:.2f}:d=2.0",
                "-ar", str(SAMPLE_RATE), "-ac", "2", str(stitched_wav),
            ],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True,
        )
        chapters.append({"index": 1, "start_sec": 0.0, "duration_sec": round(durs[0], 2)})
    else:
        cmd = ["ffmpeg", "-y"]
        for p in mastered_wavs:
            cmd.extend(["-i", str(p)])
        fc_parts = []
        prev_lbl = "[0:a]"
        eff_cfs = []
        for i in range(1, len(mastered_wavs)):
            cf = min(crossfade_sec, durs[i - 1] * 0.2, durs[i] * 0.2)
            eff_cfs.append(cf)
            out_lbl = f"[m{i}]"
            fc_parts.append(f"{prev_lbl}[{i}:a]acrossfade=d={cf:.2f}:c1=qsin:c2=qsin{out_lbl}")
            prev_lbl = out_lbl

        tot_est = sum(durs) - sum(eff_cfs)
        fade_st = max(1.0, tot_est - 2.5)
        fc_parts.append(f"{prev_lbl}afade=t=in:st=0:d=0.6,afade=t=out:st={fade_st:.2f}:d=2.5[aout]")
        cmd.extend([
            "-filter_complex", ";".join(fc_parts), "-map", "[aout]",
            "-ar", str(SAMPLE_RATE), "-ac", "2", str(stitched_wav),
        ])
        res = subprocess.run(cmd, capture_output=True, text=True)
        if res.returncode != 0:
            raise RuntimeError("Stitch album crossfade gagal:\n" + res.stderr[-1200:])

        for i, d in enumerate(durs):
            chapters.append({"index": i + 1, "start_sec": round(cur_t, 2), "duration_sec": round(d, 2)})
            if i < len(eff_cfs):
                cur_t += max(1.0, d - eff_cfs[i])

    mus_dur = get_audio_dur(stitched_wav)
    if host_wav and host_wav.exists() and get_audio_dur(host_wav) > 0.5:
        fc = (
            "[1:a]highpass=f=85,equalizer=f=2800:t=q:w=1.3:g=2.2,dynaudnorm=f=150:g=11,volume=1.12,"
            f"adelay=1000|1000,apad=whole_dur={mus_dur + 2.0:.3f},asplit=2[vox][vox_sc];"
            "[0:a][vox_sc]sidechaincompress=threshold=0.025:ratio=4.8:attack=20:release=400:makeup=1.0[mus_d];"
            "[mus_d][vox]amix=inputs=2:duration=first:normalize=0,"
            "alimiter=limit=0.89:attack=5:release=50[aout]"
        )
        subprocess.run(
            [
                "ffmpeg", "-y", "-i", str(stitched_wav), "-i", str(host_wav),
                "-filter_complex", fc, "-map", "[aout]",
                "-c:a", "libmp3lame", "-b:a", bitrate, "-ar", str(SAMPLE_RATE), "-ac", "2",
                str(out_album_mp3),
            ],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True,
        )
    else:
        subprocess.run(
            [
                "ffmpeg", "-y", "-i", str(stitched_wav),
                "-c:a", "libmp3lame", "-b:a", bitrate, "-ar", str(SAMPLE_RATE), "-ac", "2",
                str(out_album_mp3),
            ],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True,
        )

    stitched_wav.unlink(missing_ok=True)
    tot_dur = get_audio_dur(out_album_mp3)
    print(f"  💿 Full Album Master selesai: {out_album_mp3.name} ({tot_dur/60:.2f} menit, {len(chapters)} track)", flush=True)
    return tot_dur, chapters


def find_loudest_bass_drop_window(audio_path: Path, clip_sec: float = 24.0) -> tuple[float, float]:
    """
    Scans sub-bass energy (<130Hz) in 1-second buckets to find the hardest bass-drop
    segment of length `clip_sec` inside a track (for high-retention YouTube Shorts!).
    Returns (best_start_sec, peak_sub_rms_score).
    """
    dur = get_audio_dur(audio_path)
    if dur <= clip_sec + 4.0:
        return 0.0, 0.0

    sr = 2000
    raw = subprocess.check_output(
        [
            "ffmpeg", "-nostdin", "-v", "error", "-i", str(audio_path),
            "-af", "lowpass=f=130", "-ac", "1", "-ar", str(sr), "-f", "s16le", "-",
        ],
    )
    samples = array.array("h")
    samples.frombytes(raw)
    if sys.byteorder != "little":
        samples.byteswap()

    n_sec = len(samples) // sr
    win = int(round(clip_sec))
    if n_sec <= win + 4:
        return max(0.0, (dur - clip_sec) * 0.35), 0.0

    sec_rms = []
    for s in range(n_sec):
        chunk = samples[s * sr:(s + 1) * sr]
        if not chunk:
            sec_rms.append(0.0)
            continue
        mean_sq = sum(x * x for x in chunk) / len(chunk)
        sec_rms.append(math.sqrt(mean_sq) / 32768.0)

    # Skip slow intros (<15s) and outro fades (last 6s), prefer high-bass sustained energy + punchy start!
    lo = min(15, max(0, n_sec - win - 6))
    hi = max(lo + 1, n_sec - win - 4)
    best_st = lo
    best_score = -1.0
    for st in range(lo, hi):
        avg_e = sum(sec_rms[st:st + win]) / win
        # Extra boost if the first 4 seconds of the Short already hit hard bass (scroll-stopper!)
        entry_e = sum(sec_rms[st:st + 4]) / 4.0
        score = avg_e * 0.65 + entry_e * 0.35
        if score > best_score:
            best_score = score
            best_st = st

    return float(best_st), round(best_score, 4)
