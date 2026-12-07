"""
Studio Koplo Beats — Cover Arrangement Engine v3 (Versi C Studio DNA)
Produces a 100% original studio-grade Javanese Koplo Cover arrangement for ANY Pop Jawa / Dangdut / Acoustic song:
  1. Auto Vocal Stem Separation (`audio-separator` MDX-Net HQ3) with local venv & cache auto-detection
  2. Key-Aware Diatonic Viterbi HMM Chord & Section Analyzer (fixes out-of-key chord errors across all keys!)
  3. Authentic Versi C Studio Instrumentation (generalized to any key, BPM, and chord progression):
     - Warm Felt Studio Grand Piano (string inharmonicity + soft hammer transient)
     - Body-Resonated Dreadnought Acoustic Guitar (fingerpicking Pre-Reff -> Koplo chop Reff)
     - Lush Stereo Bowed Strings (Build swell -> Reff emotional bloom)
     - Organic Modal Circular-Membrane Javanese Kendang Koplo (Kempul Dut, Ketipung Tak/Tung, modern kick, fills — straight groove!)
     - Dual-Layer Felt Vibrating Bass (round deep sub-bass for headphones + warm cabinet mid-bass harmonics for phone speakers, kick-sidechained, zero distortion)
     - Clean Warm Hollowbody Jazz Guitar Comping (diatonic 6/9, maj7, m7, 6 voicings, neck-pickup warmth, answers vocal gaps)
     - Authentic Javanese Gamelan (100% original license-clean modal bronze Gender/Saron with 'ombak' shimmer strictly alternating bar-by-bar with Jazz Guitar in vocal gaps + velvety Gong Ageng tuned to Reff root!)
     - Cohesive Stereo Convolution Studio Room Reverb + vocal-onset clash protection
  4. Untouched original vocal pitch & timing (`original_clean` default) or `instrumental` karaoke/backing track mode
  5. 2-Pass EBU R128 Anti-Clipping Mastering (-12.8 LUFS, TP <= -1.2 dBTP) + full QA metrics JSON
"""

from __future__ import annotations

import json
import math
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

import numpy as np
from scipy import signal

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

SR = 48000
PROJECT_ROOT = Path(__file__).resolve().parent.parent

NOTE_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
NOTE_TO_PC = {
    "C": 0, "C#": 1, "Db": 1, "D": 2, "D#": 3, "Eb": 3,
    "E": 4, "F": 5, "F#": 6, "Gb": 6, "G": 7, "G#": 8,
    "Ab": 8, "A": 9, "A#": 10, "Bb": 10, "B": 11,
}

# Krumhansl-Schmuckler tonal key profiles (major & minor)
_KS_MAJOR = np.array([6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88], dtype=np.float64)
_KS_MINOR = np.array([6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17], dtype=np.float64)


def midi_to_hz(midi_note: float) -> float:
    return 440.0 * (2.0 ** ((midi_note - 69.0) / 12.0))


def _soft_sat(x: np.ndarray, drive: float = 1.25) -> np.ndarray:
    return np.tanh(x * drive) / np.tanh(drive)


def _decode_audio_stereo_f32(path: Path, start_sec: float = 0.0, dur_sec: float | None = None, sr: int = SR) -> np.ndarray:
    cmd = ["ffmpeg", "-nostdin", "-v", "error"]
    if start_sec > 0.0:
        cmd += ["-ss", f"{start_sec:.4f}"]
    if dur_sec is not None and dur_sec > 0.0:
        cmd += ["-t", f"{dur_sec:.4f}"]
    cmd += ["-i", str(path), "-ar", str(sr), "-ac", "2", "-f", "f32le", "pipe:1"]
    raw = subprocess.check_output(cmd)
    arr = np.frombuffer(raw, dtype=np.float32)
    n = (len(arr) // 2) * 2
    return arr[:n].reshape(-1, 2).copy()


def _decode_audio_mono_f32(path: Path, sr: int = 22050) -> np.ndarray:
    raw = subprocess.check_output([
        "ffmpeg", "-nostdin", "-v", "error",
        "-i", str(path), "-ar", str(sr), "-ac", "1", "-f", "f32le", "pipe:1",
    ])
    return np.frombuffer(raw, dtype=np.float32).copy()


def _save_wav_stereo_24bit(arr: np.ndarray, out_wav: Path) -> None:
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    clipped = np.clip(arr, -0.98, 0.98).astype(np.float32)
    proc = subprocess.Popen(
        [
            "ffmpeg", "-nostdin", "-y", "-v", "error",
            "-f", "f32le", "-ar", str(SR), "-ac", "2", "-i", "pipe:0",
            "-c:a", "pcm_s24le", str(out_wav),
        ],
        stdin=subprocess.PIPE,
    )
    assert proc.stdin is not None
    proc.stdin.write(clipped.tobytes())
    proc.stdin.close()
    if proc.wait() != 0:
        raise RuntimeError(f"FFmpeg gagal menyimpan WAV: {out_wav}")


def _add_stereo(buf: np.ndarray, mono_sig: np.ndarray, start_idx: int, gain: float, pan: float = 0.0) -> None:
    if start_idx >= len(buf) or gain <= 1e-5:
        return
    if start_idx < 0:
        mono_sig = mono_sig[-start_idx:]
        start_idx = 0
    end_idx = min(len(buf), start_idx + len(mono_sig))
    length = end_idx - start_idx
    if length <= 0:
        return
    ang = (pan + 1.0) * math.pi * 0.25
    seg = mono_sig[:length]
    buf[start_idx:end_idx, 0] += seg * (math.cos(ang) * gain)
    buf[start_idx:end_idx, 1] += seg * (math.sin(ang) * gain)


def _measure_lufs(audio_path: Path) -> dict[str, float]:
    res = subprocess.run(
        ["ffmpeg", "-nostdin", "-i", str(audio_path), "-af", "loudnorm=I=-14:TP=-1.2:LRA=9:print_format=json", "-f", "null", "-"],
        capture_output=True, text=True, check=False,
    )
    matches = re.findall(r"\{[^{}]*\"input_i\"[^{}]*\}", res.stderr, flags=re.S)
    if not matches:
        return {}
    d = json.loads(matches[-1])
    return {k: float(v) for k, v in d.items() if k in ("input_i", "input_tp", "input_lra", "input_thresh", "target_offset")}


def _measure_max_volume_db(audio_path: Path) -> float:
    res = subprocess.run(
        ["ffmpeg", "-nostdin", "-i", str(audio_path), "-af", "volumedetect", "-f", "null", "-"],
        capture_output=True, text=True, check=False,
    )
    m = re.search(r"max_volume:\s*([-\d.]+)\s*dB", res.stderr)
    return float(m.group(1)) if m else -99.0


def _measure_band_db(arr: np.ndarray, lo: float, hi: float) -> float:
    if len(arr) < 128:
        return -99.0
    mono = arr.mean(axis=1)
    b, a = signal.butter(3, [lo, hi], btype="bandpass", fs=SR)
    f = signal.lfilter(b, a, mono)
    return float(20.0 * math.log10(float(np.sqrt(np.mean(f ** 2))) + 1e-9))


# ---------------------------------------------------------------------------
# 1. Auto Vocal Stem Separation (MDX-Net HQ3 — Local venv OR Cloud Python)
# ---------------------------------------------------------------------------

def _find_audio_sep_python() -> str:
    """Return a Python executable that has `audio_separator` installed."""
    try:
        import audio_separator  # noqa: F401
        return sys.executable
    except Exception:
        pass
    venv_py = PROJECT_ROOT / ".venv_audio_sep" / "Scripts" / "python.exe"
    if venv_py.exists():
        return str(venv_py)
    venv_unix = PROJECT_ROOT / ".venv_audio_sep" / "bin" / "python"
    if venv_unix.exists():
        return str(venv_unix)
    return sys.executable


def ensure_vocal_stem(
    ref_audio: Path,
    out_dir: Path,
    existing_stem: Path | None = None,
    model_name: str = "UVR-MDX-NET-Inst_HQ_3.onnx",
) -> Path:
    """Ensure clean isolated vocal stem WAV exists; auto-run MDX-Net separation if missing."""
    if existing_stem and existing_stem.exists() and existing_stem.stat().st_size > 100_000:
        return existing_stem

    out_dir.mkdir(parents=True, exist_ok=True)
    slug = re.sub(r"[^a-z0-9]+", "_", ref_audio.stem.lower()).strip("_") or "track"
    cached_stem = out_dir / f"{slug}_vocals.wav"
    if cached_stem.exists() and cached_stem.stat().st_size > 100_000:
        return cached_stem

    # Also reuse cached stems from earlier local studio runs if present
    legacy_dirs = [
        PROJECT_ROOT / "output_3cover_vocal_draft" / "stems",
        PROJECT_ROOT / "output_cover_studio" / "stems",
    ]
    for ld in legacy_dirs:
        if ld.exists():
            for p in ld.rglob("*vocals*.wav"):
                if slug in re.sub(r"[^a-z0-9]+", "_", p.stem.lower()):
                    if p.stat().st_size > 100_000:
                        return p

    # Prepare model cache directory
    local_cache = PROJECT_ROOT / "output_3cover_vocal_draft" / "models_cache"
    model_dir = local_cache if local_cache.exists() else (Path.home() / ".cache" / "audio_separator_models")
    model_dir.mkdir(parents=True, exist_ok=True)

    # Convert input to clean 48kHz WAV first so audio-separator handles m4a/mp3/flac reliably
    tmp_in = out_dir / f"_{slug}_sep_in.wav"
    subprocess.run(
        ["ffmpeg", "-nostdin", "-y", "-v", "error", "-i", str(ref_audio), "-ar", str(SR), "-ac", "2", "-c:a", "pcm_s16le", str(tmp_in)],
        check=True,
    )

    py_exe = _find_audio_sep_python()
    sep_code = (
        "import sys; from pathlib import Path; "
        "from audio_separator.separator import Separator; "
        "sep = Separator(output_dir=sys.argv[2], output_format='WAV', model_file_dir=sys.argv[3], output_single_stem='Vocals'); "
        "sep.load_model(model_filename=sys.argv[4]); "
        "outs = sep.separate(sys.argv[1]); "
        "print('SEP_OUT:' + str(outs[0]) if outs else 'SEP_OUT:NONE')"
    )
    print(f"  🎤 Memisahkan stem vokal ({ref_audio.name}) dengan {model_name}...", flush=True)
    try:
        res = subprocess.run(
            [py_exe, "-c", sep_code, str(tmp_in), str(out_dir), str(model_dir), model_name],
            capture_output=True, text=True, check=False,
        )
        if res.returncode != 0:
            raise RuntimeError(f"audio-separator gagal (rc={res.returncode}):\n{(res.stderr or res.stdout)[-1000:]}")
        produced = None
        for line in (res.stdout or "").splitlines():
            if line.startswith("SEP_OUT:"):
                cand = line.split("SEP_OUT:", 1)[1].strip()
                if cand and cand != "NONE":
                    p_cand = Path(cand)
                    if not p_cand.is_absolute():
                        p_cand = out_dir / p_cand
                    if p_cand.exists():
                        produced = p_cand
        if produced is None:
            cands = sorted(out_dir.glob(f"*{slug}*Vocals*.wav"), key=lambda p: p.stat().st_mtime, reverse=True)
            if not cands:
                cands = sorted(out_dir.glob("*Vocals*.wav"), key=lambda p: p.stat().st_mtime, reverse=True)
            produced = cands[0] if cands else None
        if not produced or not produced.exists():
            raise FileNotFoundError(f"Stem vokal tidak ditemukan setelah pemisahan di {out_dir}")
        if produced.resolve() != cached_stem.resolve():
            produced.replace(cached_stem)
    finally:
        tmp_in.unlink(missing_ok=True)

    print(f"  ✅ Stem vokal siap: {cached_stem.name}", flush=True)
    return cached_stem


# ---------------------------------------------------------------------------
# 2. Key-Aware Diatonic Viterbi Chord, Bar Grid & Section Analyzer
# ---------------------------------------------------------------------------

def _compute_chroma_pure_scipy(y: np.ndarray, sr_a: int, hop_length: int = 512) -> tuple[np.ndarray, np.ndarray]:
    """Pure-SciPy STFT pitch-class chroma fallback when librosa is unavailable."""
    n_fft = 4096
    freqs, times, Zxx = signal.stft(y, fs=sr_a, nperseg=n_fft, noverlap=n_fft - hop_length, boundary=None)
    mag = np.abs(Zxx) ** 2
    chroma = np.zeros((12, mag.shape[1]), dtype=np.float64)
    valid = (freqs >= 65.0) & (freqs <= 2100.0)
    f_v = freqs[valid]
    m_v = mag[valid]
    midi_bins = np.round(69.0 + 12.0 * np.log2(f_v / 440.0)).astype(int)
    pcs = midi_bins % 12
    for pc in range(12):
        idx = (pcs == pc)
        if np.any(idx):
            chroma[pc] = m_v[idx].sum(axis=0)
    chroma = np.sqrt(chroma + 1e-10)
    norms = np.linalg.norm(chroma, axis=0, keepdims=True) + 1e-8
    return chroma / norms, times


def _estimate_bpm_pure_scipy(y: np.ndarray, sr_a: int) -> tuple[float, float]:
    """High-precision pure-SciPy onset-envelope autocorrelation BPM (sub-frame parabolic interpolation) & phase."""
    hop = 256
    _, times, Zxx = signal.stft(y, fs=sr_a, nperseg=1024, noverlap=1024 - hop, boundary=None)
    mag = np.log1p(10.0 * np.abs(Zxx))
    flux = np.maximum(0.0, np.diff(mag, axis=1, prepend=mag[:, :1])).sum(axis=0)
    flux -= np.convolve(flux, np.ones(41) / 41.0, mode="same")
    flux = np.maximum(0.0, flux)
    fps = sr_a / hop
    # Use FFT autocorrelation for speed on 5-minute songs
    n_f = len(flux)
    n_fft_ac = 1 << (2 * n_f - 1).bit_length()
    F = np.fft.rfft(flux, n=n_fft_ac)
    ac = np.fft.irfft(F * np.conj(F), n=n_fft_ac)[:n_f]
    # Comb-score candidate beat periods across 1x, 2x, 4x bar multiples (prevents 1.5x triplet errors!)
    lo_lag = max(2, int(fps * 60.0 / 150.0))
    hi_lag = min(n_f // 5, int(fps * 60.0 / 74.0))
    scores = np.zeros(hi_lag + 1, dtype=np.float64)
    for lag in range(lo_lag, hi_lag + 1):
        # Gentle prior favoring typical Pop Jawa / Koplo range (80..136 BPM)
        cand_bpm = 60.0 * fps / lag
        prior = math.exp(-0.5 * ((math.log2(cand_bpm / 112.0)) / 0.55) ** 2)
        s = ac[lag] + 0.85 * ac[2 * lag] + 0.65 * ac[4 * lag]
        scores[lag] = s * prior
    best_lag = lo_lag + int(np.argmax(scores[lo_lag : hi_lag + 1]))
    # Parabolic peak refinement on raw autocorrelation around best_lag for <0.1 BPM accuracy
    refined_lag = float(best_lag)
    if 1 <= best_lag < n_f - 1:
        y0, y1, y2 = ac[best_lag - 1], ac[best_lag], ac[best_lag + 1]
        denom = (y0 - 2.0 * y1 + y2)
        if abs(denom) > 1e-9:
            delta = max(-0.5, min(0.5, 0.5 * (y0 - y2) / denom))
            refined_lag = best_lag + delta
    bpm = float(60.0 * fps / max(1.0, refined_lag))
    # Find best beat phase by maximizing periodic onset pulse alignment across the track
    beat_frames_f = refined_lag
    n_steps = int(round(beat_frames_f))
    best_ph_f, best_ph_s = 0, -1.0
    for ph in range(max(1, n_steps)):
        idxs = np.round(np.arange(ph, min(n_f, int(ph + 80 * beat_frames_f)), beat_frames_f)).astype(int)
        idxs = idxs[idxs < n_f]
        sc = float(flux[idxs].mean()) if len(idxs) else 0.0
        if sc > best_ph_s:
            best_ph_s = sc
            best_ph_f = ph
    phase = float(times[min(best_ph_f, len(times) - 1)])
    return round(float(bpm), 2), round(float(phase), 3)


def _detect_key_ks(chroma: np.ndarray) -> tuple[int, str]:
    """Estimate global musical key (root_pc, 'maj'|'min') via Krumhansl-Schmuckler correlation."""
    avg = chroma.mean(axis=1).astype(np.float64)
    avg = avg - avg.mean()
    best_corr = -99.0
    best_key = (0, "maj")
    for root in range(12):
        for mode, prof in (("maj", _KS_MAJOR), ("min", _KS_MINOR)):
            shifted = np.roll(prof, root)
            shifted = shifted - shifted.mean()
            corr = float(np.dot(avg, shifted) / (np.linalg.norm(avg) * np.linalg.norm(shifted) + 1e-9))
            if corr > best_corr:
                best_corr = corr
                best_key = (root, mode)
    return best_key


def _diatonic_chords_for_key(key_pc: int, key_mode: str) -> set[tuple[int, str]]:
    """Return the core diatonic triads (plus harmonic-minor V for minor keys)."""
    if key_mode == "maj":
        # I, ii, iii, IV, V, vi
        rels = [(0, "maj"), (2, "min"), (4, "min"), (5, "maj"), (7, "maj"), (9, "min")]
    else:
        # i, III, iv, v, V (harmonic), VI, VII
        rels = [(0, "min"), (3, "maj"), (5, "min"), (7, "min"), (7, "maj"), (8, "maj"), (10, "maj")]
    return {((key_pc + iv) % 12, q) for iv, q in rels}


def _viterbi_diatonic_chords(
    chroma: np.ndarray,
    times: np.ndarray,
    seg_edges: list[tuple[float, float]],
    key_pc: int,
    key_mode: str,
) -> list[dict[str, Any]]:
    """
    Smooth key-aware Viterbi chord decoding over half-bar/bar segments.
    Eliminates noisy out-of-key chord hallucinations (like Bm/A#m in a B-major song!).
    """
    states: list[tuple[int, str]] = [(r, q) for r in range(12) for q in ("maj", "min")]
    n_states = len(states)
    diatonic = _diatonic_chords_for_key(key_pc, key_mode)

    # Chord chroma templates (root emphasized slightly, plus 3rd and 5th)
    templates = np.zeros((n_states, 12), dtype=np.float64)
    state_prior = np.zeros(n_states, dtype=np.float64)
    for idx, (r, q) in enumerate(states):
        ivs = (0, 4, 7) if q == "maj" else (0, 3, 7)
        weights = (1.15, 0.92, 1.00)
        for iv, w in zip(ivs, weights):
            templates[idx, (r + iv) % 12] = w
        templates[idx] /= np.linalg.norm(templates[idx])
        if (r, q) in diatonic:
            # Slight extra natural prior on tonic I, dominant V, subdominant IV, vi
            is_primary = ((r - key_pc) % 12) in (0, 5, 7, 9 if key_mode == "maj" else 3)
            state_prior[idx] = 0.24 if is_primary else 0.17
        else:
            # Strong penalty against out-of-key chords unless chroma evidence is overwhelming
            state_prior[idx] = -0.34

    n_segs = len(seg_edges)
    if n_segs == 0:
        return []

    emissions = np.zeros((n_segs, n_states), dtype=np.float64)
    for t_i, (st, en) in enumerate(seg_edges):
        mask = (times >= st) & (times < en)
        if np.any(mask):
            vec = chroma[:, mask].mean(axis=1).astype(np.float64)
        else:
            vec = np.ones(12, dtype=np.float64)
        vec /= np.linalg.norm(vec) + 1e-8
        emissions[t_i] = templates @ vec + state_prior

    # Viterbi dynamic programming with chord-change penalty (encourages clean musical phrasing)
    stay_bonus = 0.14
    dp = np.zeros((n_segs, n_states), dtype=np.float64)
    back = np.zeros((n_segs, n_states), dtype=np.int32)
    dp[0] = emissions[0]
    for t_i in range(1, n_segs):
        prev = dp[t_i - 1]
        best_any_idx = int(np.argmax(prev))
        best_any_val = prev[best_any_idx]
        for s in range(n_states):
            stay_val = prev[s] + stay_bonus
            if stay_val >= best_any_val:
                dp[t_i, s] = stay_val + emissions[t_i, s]
                back[t_i, s] = s
            else:
                dp[t_i, s] = best_any_val + emissions[t_i, s]
                back[t_i, s] = best_any_idx

    path = [0] * n_segs
    path[-1] = int(np.argmax(dp[-1]))
    for t_i in range(n_segs - 2, -1, -1):
        path[t_i] = int(back[t_i + 1, path[t_i + 1]])

    # Merge adjacent identical chords cleanly
    chords: list[dict[str, Any]] = []
    for t_i, s_idx in enumerate(path):
        st, en = seg_edges[t_i]
        r, q = states[s_idx]
        cname = f"{NOTE_NAMES[r]}{'m' if q == 'min' else ''}"
        if chords and chords[-1]["root_pc"] == r and chords[-1]["quality"] == q:
            chords[-1]["end_sec"] = round(en, 3)
        else:
            chords.append({
                "start_sec": round(st, 3),
                "end_sec": round(en, 3),
                "name": cname,
                "root_pc": r,
                "quality": q,
            })
    return chords


def analyze_cover_reference(
    audio_path: Path,
    analysis_json: Path | None = None,
    force_reanalyze: bool = False,
) -> dict[str, Any]:
    """
    Analyze any cover reference audio into:
      - Exact BPM, beat phase, 4-beat bar starts
      - Global key (`root_pc`, `mode`, `label`)
      - Key-aware Diatonic Viterbi chord map (fixing out-of-key hallucinations!)
      - Dynamic section map (`intro`, `verse`, `pre_reff`, `build`, `reff`, `outro`)
    """
    if analysis_json and analysis_json.exists() and not force_reanalyze:
        try:
            cached = json.loads(analysis_json.read_text(encoding="utf-8"))
            if cached.get("engine_version") == "v3_diatonic":
                return cached
        except Exception:
            pass

    sr_a = 22050
    y = _decode_audio_mono_f32(audio_path, sr=sr_a)
    dur = float(len(y) / sr_a)

    # Beat tracking & chroma (prefer librosa CQT if installed; fallback cleanly to pure SciPy)
    try:
        import librosa
        tempo, beat_frames = librosa.beat.beat_track(y=y, sr=sr_a, trim=False)
        bpm = float(tempo[0] if isinstance(tempo, np.ndarray) else tempo)
        beat_times = librosa.frames_to_time(beat_frames, sr=sr_a)
        # Prefer harmonic component for clean chord estimation (removes percussion/drums bleed!)
        y_harm = librosa.effects.harmonic(y, margin=2.0)
        chroma = librosa.feature.chroma_cqt(y=y_harm, sr=sr_a, hop_length=512)
        times = librosa.frames_to_time(np.arange(chroma.shape[1]), sr=sr_a, hop_length=512)
    except Exception:
        bpm, phase0 = _estimate_bpm_pure_scipy(y, sr_a)
        beat_sec_tmp = 60.0 / max(60.0, min(160.0, bpm))
        beat_times = np.arange(phase0, dur, beat_sec_tmp)
        chroma, times = _compute_chroma_pure_scipy(y, sr_a, hop_length=512)

    # Keep Koplo tempo in musical 74..152 BPM range
    while bpm < 74.0:
        bpm *= 2.0
    while bpm > 152.0:
        bpm *= 0.5

    beat_sec = 60.0 / bpm
    bar_sec = beat_sec * 4.0

    # Refine downbeat phase using low-frequency energy alignment across 4 beat phases
    if len(beat_times) >= 8:
        # Pick phase offset (0..3) that maximizes average bass energy on Beat 1
        b_lp, a_lp = signal.butter(2, 180, btype="lowpass", fs=sr_a)
        y_low = signal.lfilter(b_lp, a_lp, y) ** 2
        best_p, best_e = 0, -1.0
        for p_off in range(4):
            pts = beat_times[p_off::4]
            e_sum = 0.0
            for pt in pts[:40]:
                i0 = int(pt * sr_a)
                i1 = min(len(y_low), i0 + int(0.08 * sr_a))
                if i1 > i0:
                    e_sum += float(y_low[i0:i1].mean())
            if e_sum > best_e:
                best_e = e_sum
                best_p = p_off
        phase_sec = float(beat_times[best_p] % bar_sec)
    else:
        phase_sec = float(beat_times[0]) if len(beat_times) else 0.0

    # Build clean uniform 4-beat bar grid aligned to phase_sec
    bar_starts: list[float] = []
    t_b = float(phase_sec)
    while t_b < dur - 0.1:
        bar_starts.append(round(float(t_b), 3))
        t_b += float(bar_sec)
    if not bar_starts or bar_starts[0] > 0.3:
        bar_starts = [0.0] + bar_starts

    # Estimate global musical key & decode smooth diatonic chords on half-bar boundaries
    key_pc, key_mode = _detect_key_ks(chroma)
    key_label = f"{NOTE_NAMES[key_pc]} {'major' if key_mode == 'maj' else 'minor'}"

    seg_edges: list[tuple[float, float]] = []
    for i, bst in enumerate(bar_starts):
        ben = bar_starts[i + 1] if i + 1 < len(bar_starts) else dur
        mid = bst + 0.5 * (ben - bst)
        if (ben - bst) > 1.2:
            seg_edges.append((bst, mid))
            seg_edges.append((mid, ben))
        else:
            seg_edges.append((bst, ben))

    chords = _viterbi_diatonic_chords(chroma, times, seg_edges, key_pc, key_mode)

    # Bar-level RMS energy curve -> auto-classify Intro / Verse / Pre-Reff / Build / Reff / Outro
    bar_rms: list[float] = []
    for i, bst in enumerate(bar_starts):
        ben = bar_starts[i + 1] if i + 1 < len(bar_starts) else dur
        i0 = max(0, int(bst * sr_a))
        i1 = min(len(y), int(ben * sr_a))
        r = float(np.sqrt(np.mean(y[i0:i1] ** 2)) + 1e-9) if i1 > i0 else 1e-9
        bar_rms.append(r)

    rms_arr = np.array(bar_rms, dtype=np.float64)
    # Smooth bar RMS over 3 bars to avoid single-hit spikes
    if len(rms_arr) >= 5:
        rms_sm = np.convolve(rms_arr, np.array([0.25, 0.50, 0.25]), mode="same")
    else:
        rms_sm = rms_arr

    hi_thresh = float(np.percentile(rms_sm, 58)) if len(rms_sm) > 4 else float(rms_sm.mean())
    lo_thresh = float(np.percentile(rms_sm, 24)) if len(rms_sm) > 4 else float(rms_sm.mean() * 0.5)

    n_bars = len(bar_starts)
    bar_sections = ["pre_reff"] * n_bars
    for i in range(n_bars):
        t_cur = bar_starts[i]
        if t_cur < min(10.0, dur * 0.06) and rms_sm[i] < hi_thresh:
            bar_sections[i] = "intro"
        elif t_cur > dur - min(12.0, dur * 0.06) and rms_sm[i] < hi_thresh * 0.9:
            bar_sections[i] = "outro"
        elif rms_sm[i] >= hi_thresh:
            bar_sections[i] = "reff"
        elif rms_sm[i] <= lo_thresh:
            bar_sections[i] = "verse"
        else:
            bar_sections[i] = "pre_reff"

    # Enforce minimum 4-bar contiguous Reff blocks & insert 2-bar Build lead-in before each Reff entry!
    reff_entries: list[int] = []
    i = 0
    while i < n_bars:
        if bar_sections[i] == "reff":
            j = i
            while j < n_bars and bar_sections[j] == "reff":
                j += 1
            if (j - i) < 4 and n_bars > 12:
                for k in range(i, j):
                    bar_sections[k] = "pre_reff"
            else:
                reff_entries.append(i)
            i = j
        else:
            i += 1

    # Fallback: if a soft ballad never crossed threshold cleanly, promote second half peak to Reff
    if not reff_entries and n_bars >= 8:
        peak_i = max(2, min(n_bars - 6, int(np.argmax(rms_sm[2 : max(3, n_bars - 4)])) + 2))
        for k in range(peak_i, min(n_bars, peak_i + 12)):
            bar_sections[k] = "reff"
        reff_entries.append(peak_i)

    for re_idx in reff_entries:
        for b_off in (2, 1):
            bi = re_idx - b_off
            if bi >= 1 and bar_sections[bi] != "reff":
                bar_sections[bi] = "build"

    result = {
        "engine_version": "v3_diatonic",
        "title": audio_path.stem,
        "duration_sec": round(dur, 3),
        "bpm": round(bpm, 2),
        "beat_phase_sec": round(phase_sec, 3),
        "key": {"root_pc": key_pc, "mode": key_mode, "label": key_label},
        "bar_starts": bar_starts,
        "bar_sections": bar_sections,
        "reff_entry_bars": reff_entries,
        "reff_entry_times": [bar_starts[idx] for idx in reff_entries],
        "groove_entry_sec": bar_starts[reff_entries[0]] if reff_entries else min(16.0, dur * 0.12),
        "chords": chords,
    }
    if analysis_json:
        analysis_json.parent.mkdir(parents=True, exist_ok=True)
        analysis_json.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    return result


# ---------------------------------------------------------------------------
# 3. Studio Room Convolution Reverb & Versi C Acoustic Instruments
# ---------------------------------------------------------------------------

def _apply_studio_room_reverb(
    stereo: np.ndarray,
    decay_sec: float = 1.15,
    wet: float = 0.22,
    predelay_ms: float = 18.0,
    seed: int = 7,
) -> np.ndarray:
    rng = np.random.default_rng(seed)
    ir_len = int(decay_sec * SR)
    t = np.arange(ir_len, dtype=np.float32) / SR
    pd = int(predelay_ms * SR / 1000.0)
    env = np.exp(-t / (decay_sec * 0.28)).astype(np.float32)
    ir_l = rng.normal(0, 1, ir_len).astype(np.float32) * env
    ir_r = rng.normal(0, 1, ir_len).astype(np.float32) * env
    b_lp, a_lp = signal.butter(2, 3400, btype="lowpass", fs=SR)
    b_hp, a_hp = signal.butter(2, 160, btype="highpass", fs=SR)
    for ir in (ir_l, ir_r):
        ir[:] = signal.lfilter(b_lp, a_lp, signal.lfilter(b_hp, a_hp, ir))
        if pd > 0:
            ir[:pd] = 0.0
    norm = max(float(np.sqrt(np.sum(ir_l ** 2))), 1e-6)
    ir_l /= norm
    ir_r /= norm
    wet_l = signal.fftconvolve(stereo[:, 0], ir_l, mode="full")[: len(stereo)]
    wet_r = signal.fftconvolve(stereo[:, 1], ir_r, mode="full")[: len(stereo)]
    out = np.empty_like(stereo)
    out[:, 0] = stereo[:, 0] * (1.0 - wet * 0.35) + wet_l * wet
    out[:, 1] = stereo[:, 1] * (1.0 - wet * 0.35) + wet_r * wet
    return out


def _felt_piano_note(midi_n: int, dur_sec: float, vel: float = 0.75) -> np.ndarray:
    n = max(256, int((dur_sec + 0.35) * SR))
    t = np.arange(n, dtype=np.float32) / SR
    f0 = midi_to_hz(midi_n)
    B = 0.00022
    sig = np.zeros(n, dtype=np.float32)
    harm_amps = [1.0, 0.44, 0.22, 0.11 * vel, 0.055 * vel, 0.025 * vel]
    for k, amp in enumerate(harm_amps, start=1):
        fk = f0 * k * math.sqrt(1.0 + B * k * k)
        if fk > 6500:
            break
        tau = max(0.08, (dur_sec * 1.1) / (k ** 0.82))
        sig += amp * np.sin(2.0 * np.pi * fk * t) * np.exp(-t / tau)
    rng = np.random.default_rng(midi_n * 13)
    thump = rng.normal(0, 1, min(int(0.025 * SR), n)).astype(np.float32)
    b_th, a_th = signal.butter(2, [180, 1100], btype="bandpass", fs=SR)
    thump = signal.lfilter(b_th, a_th, thump) * np.exp(-t[: len(thump)] / 0.006) * 0.14 * vel
    sig[: len(thump)] += thump
    atk = min(int(0.007 * SR), n)
    sig[:atk] *= np.linspace(0.0, 1.0, atk, dtype=np.float32)
    rel = min(int(0.18 * SR), n)
    sig[-rel:] *= np.linspace(1.0, 0.0, rel, dtype=np.float32)
    return (sig * 0.42 * vel).astype(np.float32)


def _acoustic_guitar_note(midi_n: int, dur_sec: float, vel: float = 0.8, rng: np.random.Generator | None = None) -> np.ndarray:
    n = max(256, int(dur_sec * SR))
    f0 = midi_to_hz(midi_n)
    period = max(2, int(round(SR / max(70.0, f0))))
    if rng is None:
        rng = np.random.default_rng(midi_n * 31)
    exc = rng.uniform(-1.0, 1.0, period).astype(np.float32)
    exc -= np.mean(exc)
    exc = np.convolve(exc, [0.15, 0.35, 0.35, 0.15], mode="same").astype(np.float32)
    out = np.zeros(n, dtype=np.float32)
    out[:period] = exc
    ring = exc.copy()
    idx = period
    decay = 0.9962 if midi_n < 60 else 0.9948
    while idx < n:
        ch = min(period, n - idx)
        ring = decay * (0.48 * ring + 0.52 * np.roll(ring, 1))
        out[idx : idx + ch] = ring[:ch]
        idx += ch
    b_lp, a_lp = signal.butter(2, 4200, btype="lowpass", fs=SR)
    out = signal.lfilter(b_lp, a_lp, out)
    b_body, a_body = signal.butter(2, [110, 340], btype="bandpass", fs=SR)
    out = out + 0.38 * signal.lfilter(b_body, a_body, out)
    atk = min(int(0.005 * SR), n)
    out[:atk] *= np.linspace(0.0, 1.0, atk, dtype=np.float32)
    rel = min(int(0.08 * SR), n)
    out[-rel:] *= np.linspace(1.0, 0.0, rel, dtype=np.float32)
    return (out * 0.55 * vel).astype(np.float32)


def _warm_bowed_strings_chord(midi_notes: list[int], dur_sec: float, vel: float = 0.7) -> tuple[np.ndarray, np.ndarray]:
    n = max(256, int((dur_sec + 0.35) * SR))
    t = np.arange(n, dtype=np.float32) / SR
    sig_l = np.zeros(n, dtype=np.float32)
    sig_r = np.zeros(n, dtype=np.float32)
    vib = 0.0022 * np.sin(2.0 * np.pi * 5.1 * t)
    for idx, m in enumerate(midi_notes):
        f0 = midi_to_hz(m)
        for detune, is_l in ((-0.0032, True), (0.0034, False), (0.0012, idx % 2 == 0)):
            f_inst = f0 * (1.0 + detune + vib)
            ph = 2.0 * np.pi * np.cumsum(f_inst) / SR
            voice = 0.70 * np.sin(ph) + 0.30 * np.sin(2.0 * ph) + 0.14 * np.sin(3.0 * ph) + 0.06 * np.sin(4.0 * ph)
            if is_l:
                sig_l += voice
            else:
                sig_r += voice
    b_lp, a_lp = signal.butter(2, 2400, btype="lowpass", fs=SR)
    sig_l = signal.lfilter(b_lp, a_lp, sig_l)
    sig_r = signal.lfilter(b_lp, a_lp, sig_r)
    atk = min(int(0.28 * SR), n)
    rel = min(int(0.35 * SR), n)
    env = np.ones(n, dtype=np.float32)
    env[:atk] = np.linspace(0.0, 1.0, atk, dtype=np.float32) ** 1.4
    env[-rel:] = np.linspace(1.0, 0.0, rel, dtype=np.float32) ** 1.4
    scale = (0.14 * vel) / max(1.0, math.sqrt(len(midi_notes)))
    return (sig_l * env * scale).astype(np.float32), (sig_r * env * scale).astype(np.float32)


def _build_organic_koplo_kit(rng: np.random.Generator) -> dict[str, np.ndarray]:
    """Woody modal circular-membrane Javanese Kendang + warm acoustic studio drum kit."""
    kit: dict[str, np.ndarray] = {}

    n = int(0.30 * SR)
    t = np.arange(n, dtype=np.float32) / SR
    f = 49.0 + 76.0 * np.exp(-t / 0.024)
    ph = 2.0 * np.pi * np.cumsum(f) / SR
    kick = np.sin(ph) * np.exp(-t / 0.088)
    beater = rng.normal(0, 1, n).astype(np.float32)
    b_b, a_b = signal.butter(2, [600, 2600], btype="bandpass", fs=SR)
    beater = signal.lfilter(b_b, a_b, beater) * np.exp(-t / 0.007) * 0.28
    kit["kick"] = _soft_sat((kick + beater) * 1.05, 1.35).astype(np.float32)

    n = int(0.36 * SR)
    t = np.arange(n, dtype=np.float32) / SR
    f_d = 68.0 + 78.0 * np.exp(-t / 0.036) + 12.0 * np.exp(-t / 0.15)
    ph_d = 2.0 * np.pi * np.cumsum(f_d) / SR
    dut = (
        0.82 * np.sin(ph_d) * np.exp(-t / 0.135)
        + 0.24 * np.sin(ph_d * 1.59) * np.exp(-t / 0.062)
        + 0.10 * np.sin(ph_d * 2.14) * np.exp(-t / 0.028)
    )
    skin = rng.normal(0, 1, n).astype(np.float32)
    b_s, a_s = signal.butter(2, [160, 820], btype="bandpass", fs=SR)
    skin = signal.lfilter(b_s, a_s, skin) * np.exp(-t / 0.011) * 0.42
    b_lp, a_lp = signal.butter(2, 1600, btype="lowpass", fs=SR)
    kit["dut"] = _soft_sat(signal.lfilter(b_lp, a_lp, dut + skin) * 1.15, 1.35).astype(np.float32)

    n = int(0.13 * SR)
    t = np.arange(n, dtype=np.float32) / SR
    f_t = 310.0 + 165.0 * np.exp(-t / 0.010)
    ph_t = 2.0 * np.pi * np.cumsum(f_t) / SR
    tone = 0.58 * np.sin(ph_t) * np.exp(-t / 0.024) + 0.30 * np.sin(ph_t * 1.72) * np.exp(-t / 0.014)
    slap = rng.normal(0, 1, n).astype(np.float32)
    b_sl, a_sl = signal.butter(2, [950, 4400], btype="bandpass", fs=SR)
    slap = signal.lfilter(b_sl, a_sl, slap) * np.exp(-t / 0.015) * 0.78
    kit["tak"] = _soft_sat((tone + slap) * 1.1, 1.4).astype(np.float32)

    n = int(0.18 * SR)
    t = np.arange(n, dtype=np.float32) / SR
    f_tu = 192.0 + 78.0 * np.exp(-t / 0.016)
    ph_tu = 2.0 * np.pi * np.cumsum(f_tu) / SR
    tung = 0.78 * np.sin(ph_tu) * np.exp(-t / 0.062) + 0.24 * np.sin(ph_tu * 1.59) * np.exp(-t / 0.032)
    b_tlp, a_tlp = signal.butter(2, 2200, btype="lowpass", fs=SR)
    kit["tung"] = _soft_sat(signal.lfilter(b_tlp, a_tlp, tung) * 1.05, 1.3).astype(np.float32)

    n = int(0.19 * SR)
    t = np.arange(n, dtype=np.float32) / SR
    sn_body = np.sin(2.0 * np.pi * 185.0 * t) * np.exp(-t / 0.038) * 0.38
    sn_wire = rng.normal(0, 1, n).astype(np.float32)
    b_w, a_w = signal.butter(2, [1200, 6200], btype="bandpass", fs=SR)
    sn_wire = signal.lfilter(b_w, a_w, sn_wire) * np.exp(-t / 0.062) * 0.52
    kit["snare"] = _soft_sat(sn_body + sn_wire, 1.25).astype(np.float32)

    n = int(0.075 * SR)
    t = np.arange(n, dtype=np.float32) / SR
    sh = rng.normal(0, 1, n).astype(np.float32)
    b_sh, a_sh = signal.butter(2, [4800, 11500], btype="bandpass", fs=SR)
    kit["shaker"] = (signal.lfilter(b_sh, a_sh, sh) * (1.0 - np.exp(-t / 0.008)) * np.exp(-t / 0.022) * 0.42).astype(np.float32)

    n = int(2.2 * SR)
    t = np.arange(n, dtype=np.float32) / SR
    cr = rng.normal(0, 1, n).astype(np.float32)
    b_cr, a_cr = signal.butter(2, [2800, 11500], btype="bandpass", fs=SR)
    cr = signal.lfilter(b_cr, a_cr, cr)
    kit["crash"] = (cr * (1.0 - np.exp(-t / 0.015)) * np.exp(-t / 0.68) * 0.34).astype(np.float32)

    n_sw = int(2.0 * SR)
    t_sw = np.arange(n_sw, dtype=np.float32) / SR
    sw = rng.normal(0, 1, n_sw).astype(np.float32)
    sw = signal.lfilter(b_cr, a_cr, sw) * ((t_sw / 2.0) ** 3.2) * 0.26
    kit["swell"] = sw.astype(np.float32)
    return kit


def _felt_vibrating_bass_note(
    midi_n: int,
    dur_sec: float,
    vel: float = 0.88,
    attack_ms: float = 16.0,
    reff_vibrance: float = 0.0,
) -> np.ndarray:
    """
    Versi C Dual-Layer Felt Vibrating Bass (NO harsh distortion):
      - Layer 1 (Headphone chest vibration): round deep sub fundamental (44-82 Hz)
      - Layer 2 (Phone-speaker presence): warm P-Bass 2nd/3rd/4th harmonics through 95-390 Hz tube cabinet bandpass
    """
    n = max(256, int((dur_sec + 0.06) * SR))
    t = np.arange(n, dtype=np.float32) / SR
    f0 = midi_to_hz(midi_n)
    sub_f = f0 if f0 >= 44.0 else f0 * 2.0

    w_sub = 2.0 * np.pi * sub_f * t
    w_mid = 2.0 * np.pi * f0 * t

    sub_tau = max(0.38, dur_sec * (0.95 + 0.35 * reff_vibrance))
    sub_sig = np.sin(w_sub) * np.exp(-t / sub_tau) * (0.78 + 0.32 * reff_vibrance)

    h2_env = np.exp(-t / max(0.18, dur_sec * 0.55))
    h3_env = np.exp(-t / max(0.10, dur_sec * 0.32))
    h4_env = np.exp(-t / 0.065)
    mid_harm = (
        (0.34 + 0.24 * reff_vibrance) * np.sin(2.0 * w_mid) * h2_env
        + (0.12 + 0.14 * reff_vibrance) * np.sin(3.0 * w_mid) * h3_env
        + (0.04 + 0.05 * reff_vibrance) * np.sin(4.0 * w_mid) * h4_env
    )
    b_cab, a_cab = signal.butter(2, [95, 390], btype="bandpass", fs=SR)
    mid_harm = signal.lfilter(b_cab, a_cab, mid_harm)

    sig = sub_sig + mid_harm
    b_hp, a_hp = signal.butter(2, 32, btype="highpass", fs=SR)
    sig = signal.lfilter(b_hp, a_hp, sig)

    atk = min(max(2, int(attack_ms * SR / 1000.0)), n)
    sig[:atk] *= np.linspace(0.0, 1.0, atk, dtype=np.float32) ** 1.6
    rel = min(int(0.055 * SR), n)
    sig[-rel:] *= np.linspace(1.0, 0.0, rel, dtype=np.float32)
    return _soft_sat(sig * vel, drive=1.08).astype(np.float32)


def _jazz_hollowbody_note(midi_n: int, dur_sec: float, vel: float, rng: np.random.Generator) -> np.ndarray:
    """Versi B Warm Clean Archtop/Hollowbody Jazz Guitar (neck pickup, rolled-off tone knob ~2.15kHz)."""
    n = max(256, int((dur_sec + 0.08) * SR))
    f0 = midi_to_hz(midi_n)
    period = max(2, int(round(SR / max(75.0, f0))))

    exc = rng.uniform(-1.0, 1.0, period).astype(np.float32)
    exc -= np.mean(exc)
    smooth_k = np.array([0.08, 0.22, 0.40, 0.22, 0.08], dtype=np.float32)
    exc = np.convolve(exc, smooth_k, mode="same").astype(np.float32)
    exc = np.convolve(exc, smooth_k, mode="same").astype(np.float32)

    out = np.zeros(n, dtype=np.float32)
    out[:period] = exc
    ring = exc.copy()
    idx = period
    decay = 0.9935
    while idx < n:
        ch = min(period, n - idx)
        ring = decay * (0.45 * ring + 0.55 * np.roll(ring, 1))
        out[idx : idx + ch] = ring[:ch]
        idx += ch

    b_hp, a_hp = signal.butter(2, 195, btype="highpass", fs=SR)
    b_lp, a_lp = signal.butter(2, 2150, btype="lowpass", fs=SR)
    b_warm, a_warm = signal.butter(2, [310, 680], btype="bandpass", fs=SR)
    out = signal.lfilter(b_lp, a_lp, signal.lfilter(b_hp, a_hp, out))
    out = out + 0.32 * signal.lfilter(b_warm, a_warm, out)

    atk = min(int(0.008 * SR), n)
    hold_end = min(n, int(dur_sec * SR))
    env = np.ones(n, dtype=np.float32)
    env[:atk] = np.linspace(0.0, 1.0, atk, dtype=np.float32) ** 1.3
    mute_start = max(atk, hold_end - int(0.025 * SR))
    if mute_start < n:
        mute_len = min(int(0.065 * SR), n - mute_start)
        env[mute_start : mute_start + mute_len] = np.linspace(1.0, 0.0, mute_len, dtype=np.float32) ** 1.6
        if mute_start + mute_len < n:
            env[mute_start + mute_len :] = 0.0
    sig = _soft_sat(out * env * 1.35 * vel, drive=1.18)
    return (sig * 0.62).astype(np.float32)


def _javanese_gender_saron_note(
    midi_n: int,
    dur_sec: float = 0.65,
    vel: float = 0.65,
    rng: np.random.Generator | None = None,
) -> np.ndarray:
    """
    Versi C Authentic Javanese Bronze Gender / Saron Barung modal acoustic model (100% original, license-clean):
      - Detuned bronze pair (1.000x + 1.0028x -> Javanese 'ombak' shimmer)
      - Rectangular bronze bar flexural mode (~2.756x) + warm tube resonator octave below
    """
    n = max(256, int((dur_sec + 0.25) * SR))
    t = np.arange(n, dtype=np.float32) / SR
    f0 = midi_to_hz(midi_n)
    if rng is None:
        rng = np.random.default_rng(midi_n * 19)

    tau_1 = max(0.22, dur_sec * 0.72)
    body = (
        0.58 * np.sin(2.0 * np.pi * f0 * t)
        + 0.42 * np.sin(2.0 * np.pi * (f0 * 1.0028) * t + 0.35)
    ) * np.exp(-t / tau_1)

    f_bar2 = f0 * 2.756
    bar2 = 0.20 * np.sin(2.0 * np.pi * f_bar2 * t) * np.exp(-t / 0.085) if f_bar2 < 6000 else 0.0
    tube = 0.16 * np.sin(2.0 * np.pi * (f0 * 0.5) * t) * np.exp(-t / (tau_1 * 0.9))

    mallet_len = min(int(0.022 * SR), n)
    mallet = rng.normal(0, 1, mallet_len).astype(np.float32)
    b_m, a_m = signal.butter(2, [700, 2800], btype="bandpass", fs=SR)
    mallet = signal.lfilter(b_m, a_m, mallet) * np.exp(-t[:mallet_len] / 0.005) * 0.26

    sig = (body + bar2 + tube).astype(np.float32)
    sig[:mallet_len] += mallet
    b_bp, a_bp = signal.butter(2, [360, 5200], btype="bandpass", fs=SR)
    sig = signal.lfilter(b_bp, a_bp, sig)

    atk = min(int(0.004 * SR), n)
    sig[:atk] *= np.linspace(0.0, 1.0, atk, dtype=np.float32)
    rel = min(int(0.14 * SR), n)
    sig[-rel:] *= np.linspace(1.0, 0.0, rel, dtype=np.float32)
    return (sig * 0.42 * vel).astype(np.float32)


def _javanese_gong_ageng(root_hz: float = 61.74, dur_sec: float = 4.4) -> np.ndarray:
    """Soft velvety Javanese Gong Ageng tuned to Reff root with 2.25 Hz iconic Javanese 'ombak' bloom."""
    while root_hz < 44.0:
        root_hz *= 2.0
    while root_hz > 86.0:
        root_hz *= 0.5
    n = int(dur_sec * SR)
    t = np.arange(n, dtype=np.float32) / SR
    ombak = 0.72 + 0.28 * np.sin(2.0 * np.pi * 2.25 * t - 0.6)
    bloom = (1.0 - np.exp(-t / 0.075)) * np.exp(-t / 1.55)
    sig = (
        0.65 * np.sin(2.0 * np.pi * root_hz * t) * ombak
        + 0.42 * np.sin(2.0 * np.pi * (root_hz * 2.004) * t) * ombak * np.exp(-t / 2.0)
        + 0.24 * np.sin(2.0 * np.pi * (root_hz * 1.498) * t) * np.exp(-t / 1.4)
        + 0.16 * np.sin(2.0 * np.pi * (root_hz * 3.01) * t) * np.exp(-t / 0.9)
        + 0.09 * np.sin(2.0 * np.pi * (root_hz * 4.42) * t) * np.exp(-t / 0.55)
    ) * bloom
    b_bp, a_bp = signal.butter(2, [40, 1200], btype="bandpass", fs=SR)
    sig = signal.lfilter(b_bp, a_bp, sig)
    rel = int(0.5 * SR)
    sig[-rel:] *= np.linspace(1.0, 0.0, rel, dtype=np.float32)
    return (sig * 0.52).astype(np.float32)


# ---------------------------------------------------------------------------
# 4. Generalized Song-Agnostic Chord, Jazz & Gamelan Voicings
# ---------------------------------------------------------------------------

def _chord_voicings_universal(root_pc: int, quality: str, key_pc: int, key_mode: str) -> dict[str, Any]:
    """
    Generate smooth, close-voice-led voicings for ANY key & chord:
      - `bass_midi`: E1..D#2 (41-78 Hz, prime vibrating sub-bass zone)
      - `piano_midis`: C3..G4
      - `guitar_midis`: E3..C5
      - `jazz_midis`: clean diatonic 6/9, maj7, 6, or m7 in C3..G4 (no tritone clash!)
      - `gamelan_midis`: 3 chord-consonant pentatonic bronze notes in F4..E5 (65..76)
    """
    bass_midi = 36 + root_pc
    if bass_midi > 44:
        bass_midi -= 12

    ivs = [0, 3, 7] if quality == "min" else [0, 4, 7]
    p_base = 48 + root_pc
    if p_base > 56:
        p_base -= 12
    piano_midis = [p_base + iv for iv in ivs] + [p_base + 12]

    g_base = 52 + root_pc
    if g_base > 60:
        g_base -= 12
    guitar_midis = [g_base, g_base + 7, g_base + 12 + ivs[1], g_base + 12 + ivs[2]]

    # Light tasteful diatonic Jazz Voicing (degree-aware: I -> 6/9, IV -> maj7, V -> 6, minor -> m7)
    rel_deg = (root_pc - key_pc) % 12
    if quality == "min":
        jazz_ivs = [0, 3, 7, 10]  # m7
        j_lbl = f"{NOTE_NAMES[root_pc]}m7"
    elif key_mode == "maj" and rel_deg == 0:
        jazz_ivs = [4, 9, 14, 19]  # 6/9 shell (3, 6, 9, 5)
        j_lbl = f"{NOTE_NAMES[root_pc]}6/9"
    elif key_mode == "maj" and rel_deg == 5:
        jazz_ivs = [0, 4, 7, 11]  # IVmaj7
        j_lbl = f"{NOTE_NAMES[root_pc]}maj7"
    elif rel_deg == 7:
        jazz_ivs = [0, 4, 7, 9]   # V6 (avoids dominant b7 rub against Pop Jawa melodies!)
        j_lbl = f"{NOTE_NAMES[root_pc]}6"
    else:
        jazz_ivs = [0, 4, 7, 9]   # warm maj6
        j_lbl = f"{NOTE_NAMES[root_pc]}6"

    jazz_midis: list[int] = []
    for iv in jazz_ivs:
        m = 48 + ((root_pc + iv) % 12)
        while m < 49:
            m += 12
        while m > 66:
            m -= 12
        jazz_midis.append(m)
    jazz_midis = sorted(set(jazz_midis))

    # Gamelan Gender/Saron 3-note chord-consonant motif in bright warm bronze pocket F4..E5 (65..76)
    if quality == "min":
        gam_pcs = [(root_pc + 7) % 12, (root_pc + 10) % 12, root_pc]
    elif rel_deg == 7:
        gam_pcs = [root_pc, (root_pc + 2) % 12, (root_pc + 4) % 12]  # 1-2-3 leading smoothly into tonic!
    else:
        gam_pcs = [(root_pc + 7) % 12, (root_pc + 9) % 12, root_pc]  # 5-6-1 pelog/slendro flavor!
    gamelan_midis: list[int] = []
    for pc in gam_pcs:
        m = 60 + pc
        while m < 65:
            m += 12
        while m > 76:
            m -= 12
        gamelan_midis.append(m)
    gamelan_midis = sorted(gamelan_midis)

    return {
        "bass_midi": bass_midi,
        "piano_midis": piano_midis,
        "guitar_midis": guitar_midis,
        "jazz_label": j_lbl,
        "jazz_midis": jazz_midis,
        "gamelan_midis": gamelan_midis,
    }


def _find_chord_at(chords: list[dict[str, Any]], t_sec: float) -> dict[str, Any]:
    if not chords:
        return {"root_pc": 0, "quality": "maj", "name": "C"}
    lo, hi = 0, len(chords) - 1
    while lo <= hi:
        mid = (lo + hi) // 2
        c = chords[mid]
        if c["start_sec"] <= t_sec < c["end_sec"]:
            return c
        if t_sec < c["start_sec"]:
            hi = mid - 1
        else:
            lo = mid + 1
    return chords[min(max(0, lo), len(chords) - 1)]


def _detect_vocal_phrase_onsets(vox_clean: np.ndarray, offset_sec: float = 0.0) -> list[float]:
    """Detect vocal phrase starts from clean vocal stem RMS transitions so accompaniment never clashes."""
    mono_sq = (vox_clean.mean(axis=1) ** 2).astype(np.float32)
    hop = int(0.02 * SR)  # 20ms frames
    n_f = len(mono_sq) // hop
    if n_f < 10:
        return []
    rms = np.sqrt(mono_sq[: n_f * hop].reshape(n_f, hop).mean(axis=1) + 1e-10)
    db = 20.0 * np.log10(rms)
    # Phrase onset: transition from silence/quiet (<-26 dB) to clear vocal (>-18 dB)
    onsets: list[float] = []
    last_t = -9.0
    for i in range(4, n_f - 2):
        prev_quiet = float(np.mean(db[i - 4 : i])) < -25.0
        now_active = float(np.mean(db[i : i + 3])) > -18.5
        t_cur = offset_sec + i * 0.02
        if prev_quiet and now_active and (t_cur - last_t) >= 0.75:
            onsets.append(round(t_cur, 3))
            last_t = t_cur
    return onsets


# ---------------------------------------------------------------------------
# 5. Full Versi C Studio Arrangement Builder (Any Song, Any Style)
# ---------------------------------------------------------------------------

def build_studio_v3_arrangement(
    analysis: dict[str, Any],
    total_samples: int,
    vox_clean: np.ndarray | None = None,
    style: str = "koplo_jazz_gamelan",
    clip_start_sec: float = 0.0,
    seed: int = 2026,
) -> tuple[np.ndarray, dict[str, Any]]:
    """
    Synthesize the complete 48kHz stereo Versi C Studio Koplo arrangement for any song window.
    Styles:
      - `koplo_jazz_gamelan` (DEFAULT — Versi C signature: Koplo + Felt Vibrating Bass + Clean Jazz Guitar + Javanese Gamelan Gender/Saron & Gong Ageng)
      - `koplo_modern`       (Koplo + Felt Vibrating Bass + subtle Jazz Guitar, without gamelan)
      - `acoustic_koplo`     (Intimate Yogyakarta acoustic + light Jazz + delicate Gender/Saron + warm bass)
      - `dj_koplo_full_bass` (Punchy DJ Koplo Full Bass + Extra Vibrating Sub + Gamelan Reff accents)
    """
    rng = np.random.default_rng(seed)
    rng_jazz = np.random.default_rng(seed + 5681)
    rng_gam = np.random.default_rng(seed + 7065)

    use_jazz = style in ("koplo_jazz_gamelan", "koplo_modern", "acoustic_koplo")
    use_gamelan = style in ("koplo_jazz_gamelan", "acoustic_koplo", "dj_koplo_full_bass")
    bass_boost = 1.12 if style == "dj_koplo_full_bass" else (0.90 if style == "acoustic_koplo" else 1.02)

    dur_sec = total_samples / SR
    win_start = clip_start_sec
    win_end = clip_start_sec + dur_sec

    key_info = analysis.get("key") or {"root_pc": 0, "mode": "maj"}
    key_pc = int(key_info.get("root_pc", 0))
    key_mode = str(key_info.get("mode", "maj"))
    chords = analysis.get("chords") or []
    bar_starts: list[float] = [float(x) for x in (analysis.get("bar_starts") or [])]
    bar_sections: list[str] = list(analysis.get("bar_sections") or [])
    reff_entry_bars = set(int(x) for x in (analysis.get("reff_entry_bars") or []))

    if not bar_starts:
        bpm = float(analysis.get("bpm", 124.0))
        bar_d = (60.0 / max(60.0, bpm)) * 4.0
        bar_starts = list(np.arange(0.0, win_end + bar_d, bar_d))
        bar_sections = ["pre_reff" if t < 16.0 else "reff" for t in bar_starts]

    # Vocal 250ms RMS envelope + phrase onset map
    if vox_clean is not None and len(vox_clean) >= total_samples:
        v_mono_sq = (vox_clean[:total_samples].mean(axis=1) ** 2).astype(np.float32)
        win_250 = int(0.25 * SR)
        v_rms_250 = np.sqrt(np.convolve(v_mono_sq, np.ones(win_250, dtype=np.float32) / win_250, mode="same") + 1e-10)
        v_db_250 = 20.0 * np.log10(v_rms_250)
        vocal_onsets = _detect_vocal_phrase_onsets(vox_clean[:total_samples], offset_sec=win_start)
    else:
        v_db_250 = np.full(total_samples, -35.0, dtype=np.float32)
        vocal_onsets = []

    def is_near_onset(t_abs: float, pre: float = 0.055, post: float = 0.22) -> bool:
        for vo in vocal_onsets:
            if (vo - pre) <= t_abs <= (vo + post):
                return True
        return False

    drums_buf = np.zeros((total_samples, 2), dtype=np.float32)
    bass_buf = np.zeros((total_samples, 2), dtype=np.float32)
    piano_buf = np.zeros((total_samples, 2), dtype=np.float32)
    guitar_buf = np.zeros((total_samples, 2), dtype=np.float32)
    strings_buf = np.zeros((total_samples, 2), dtype=np.float32)
    jazz_buf = np.zeros((total_samples, 2), dtype=np.float32)
    gamelan_buf = np.zeros((total_samples, 2), dtype=np.float32)
    gong_buf = np.zeros((total_samples, 2), dtype=np.float32)

    kit = _build_organic_koplo_kit(rng)
    kick_positions: list[int] = []

    # Caches for fast full-song synthesis (3-5 minute full track renders in ~15-25s!)
    guitar_cache: dict[tuple[int, int, int], np.ndarray] = {}
    jazz_cache: dict[tuple[int, int], np.ndarray] = {}
    gam_cache: dict[tuple[int, int], np.ndarray] = {}
    bass_cache: dict[tuple[int, int, int, int], np.ndarray] = {}
    piano_cache: dict[tuple[int, int, int], np.ndarray] = {}

    def get_guitar(m: int, dur_s: float, vel: float) -> np.ndarray:
        k = (m, int(round(dur_s * 10)), int(round(vel * 10)))
        if k not in guitar_cache:
            guitar_cache[k] = _acoustic_guitar_note(m, max(0.18, k[1] / 10.0), vel=k[2] / 10.0, rng=rng)
        return guitar_cache[k]

    def get_jazz_note(m: int, dur_s: float) -> np.ndarray:
        k = (m, int(round(dur_s * 20)))
        if k not in jazz_cache:
            jazz_cache[k] = _jazz_hollowbody_note(m, max(0.14, k[1] / 20.0), vel=1.0, rng=rng_jazz)
        return jazz_cache[k]

    def get_gam_note(m: int, dur_s: float) -> np.ndarray:
        k = (m, int(round(dur_s * 10)))
        if k not in gam_cache:
            gam_cache[k] = _javanese_gender_saron_note(m, dur_sec=max(0.32, k[1] / 10.0), vel=1.0, rng=rng_gam)
        return gam_cache[k]

    def get_bass(m: int, dur_s: float, atk_ms: float, vib: float) -> np.ndarray:
        k = (m, int(round(dur_s * 8)), int(round(atk_ms / 4.0)), int(round(vib * 5)))
        if k not in bass_cache:
            bass_cache[k] = _felt_vibrating_bass_note(
                m, max(0.25, k[1] / 8.0), vel=1.0, attack_ms=max(10.0, k[2] * 4.0), reff_vibrance=k[3] / 5.0
            )
        return bass_cache[k]

    def get_piano(m: int, dur_s: float, vel: float) -> np.ndarray:
        k = (m, min(40, max(5, int(round(dur_s * 4)))), int(round(vel * 10)))
        if k not in piano_cache:
            piano_cache[k] = _felt_piano_note(m, k[1] / 4.0, vel=k[2] / 10.0)
        return piano_cache[k]

    def add_jazz_chord(voic: dict[str, Any], s_idx: int, dur_s: float, vel: float, pan: float, upstroke: bool = False) -> str:
        midis = list(reversed(voic["jazz_midis"])) if upstroke else voic["jazz_midis"]
        for j, m in enumerate(midis):
            note = get_jazz_note(m, dur_s)
            stagger = int(j * 0.009 * SR)
            _add_stereo(jazz_buf, note, s_idx + stagger, gain=0.40 * vel * (0.94 + 0.06 * j / max(1, len(midis) - 1)), pan=pan + (j - 1.5) * 0.04)
        return voic["jazz_label"]

    def section_at(t_abs: float) -> str:
        idx = int(np.searchsorted(bar_starts, t_abs, side="right")) - 1
        idx = min(max(0, idx), len(bar_sections) - 1)
        return bar_sections[idx]

    # 1. Felt Piano & Lush Reff Strings across chords inside window
    for c in chords:
        st = float(c["start_sec"])
        en = float(c["end_sec"])
        if en <= win_start or st >= win_end:
            continue
        c_dur = min(en, win_end) - max(st, win_start)
        if c_dur < 0.15:
            continue
        s_idx = int(round((st - win_start) * SR))
        voic = _chord_voicings_universal(int(c["root_pc"]), str(c["quality"]), key_pc, key_mode)
        sec = section_at(st + 0.05)
        is_reff = (sec == "reff")
        is_build = (sec == "build")

        p_vel = 0.78 if is_reff else (0.68 if is_build else 0.58)
        for j, pm in enumerate(voic["piano_midis"]):
            note = get_piano(pm, min(c_dur, 4.5), vel=p_vel)
            stagger = int(j * 0.018 * SR)
            pan = -0.35 + (j / max(1, len(voic["piano_midis"]) - 1)) * 0.70
            _add_stereo(piano_buf, note, s_idx + stagger, gain=0.44 if is_reff else 0.38, pan=pan)

        if is_build or is_reff:
            sl, sr_sig = _warm_bowed_strings_chord(voic["piano_midis"], min(c_dur, 5.0), vel=0.52 if is_build else 0.86)
            if is_build:
                sl *= np.linspace(0.28, 1.0, len(sl), dtype=np.float32)
                sr_sig *= np.linspace(0.28, 1.0, len(sr_sig), dtype=np.float32)
            start_i = max(0, s_idx)
            src_off = max(0, -s_idx)
            end_i = min(total_samples, start_i + len(sl) - src_off)
            seg_l = end_i - start_i
            if seg_l > 0:
                strings_buf[start_i:end_i, 0] += sl[src_off : src_off + seg_l]
                strings_buf[start_i:end_i, 1] += sr_sig[src_off : src_off + seg_l]

    jazz_events: list[dict[str, Any]] = []
    gamelan_events: list[dict[str, Any]] = []

    # 2. Bar-by-bar 16th-note straight Koplo groove + Vibrating Bass + Jazz/Gamelan Call-and-Response
    for bar_i, bar_t in enumerate(bar_starts):
        next_bar_t = bar_starts[bar_i + 1] if bar_i + 1 < len(bar_starts) else win_end
        if next_bar_t <= win_start or bar_t >= win_end:
            continue
        bar_dur = max(0.8, next_bar_t - bar_t)
        beat_d = bar_dur / 4.0
        step16 = bar_dur / 16.0
        sec = bar_sections[min(bar_i, len(bar_sections) - 1)]
        is_reff = (sec == "reff")
        is_build = (sec == "build")
        is_sparse = sec in ("intro", "verse", "pre_reff", "outro")

        # Reverse cymbal swell on last build bar before Reff entry
        if (bar_i + 1) in reff_entry_bars:
            sw_pos = int(round((next_bar_t - 1.95 - win_start) * SR))
            _add_stereo(drums_buf, kit["swell"], sw_pos, gain=0.56, pan=0.12)

        # Crash + Velvety Gong Ageng right on Reff downbeat!
        if bar_i in reff_entry_bars:
            c_reff = _find_chord_at(chords, bar_t + 0.05)
            reff_voic = _chord_voicings_universal(int(c_reff["root_pc"]), str(c_reff["quality"]), key_pc, key_mode)
            cr_pos = int(round((bar_t - win_start) * SR))
            _add_stereo(drums_buf, kit["crash"], cr_pos, gain=0.62, pan=-0.18)
            if use_gamelan:
                gong_hz = midi_to_hz(reff_voic["bass_midi"])
                gong_sig = _javanese_gong_ageng(root_hz=gong_hz, dur_sec=4.4)
                _add_stereo(gong_buf, gong_sig, cr_pos, gain=0.56, pan=-0.10)
                gamelan_events.append({"t": round(bar_t, 3), "inst": f"gong_ageng_{NOTE_NAMES[int(c_reff['root_pc'])]}", "section": "reff_entry"})

        # Strict alternating bar ownership in vocal gaps: Jazz (even bars) vs Gender/Saron (odd bars)!
        gamelan_turn_in_gap = use_gamelan and ((bar_i % 2 == 1) or ((bar_i + 1) in reff_entry_bars))
        is_last_build_bar = (bar_i + 1) in reff_entry_bars

        for step in range(16):
            t_abs = bar_t + step * step16
            if t_abs < win_start or t_abs >= win_end - 0.04:
                continue
            jitter = 0.0 if step == 0 else float(rng.uniform(-0.0035, 0.0035))
            s_pos = int(round((t_abs + jitter - win_start) * SR))
            if s_pos < 0 or s_pos >= total_samples:
                continue

            c_now = _find_chord_at(chords, t_abs)
            voic = _chord_voicings_universal(int(c_now["root_pc"]), str(c_now["quality"]), key_pc, key_mode)
            bass_midi = voic["bass_midi"]
            gtr_midis = voic["guitar_midis"]
            near_onset = is_near_onset(t_abs)
            prot = 0.22 if near_onset else 1.0
            # Clean vocal pickup breath pocket on last 2 beats of final build bar before Reff
            in_pickup_pocket = is_last_build_bar and step >= 8

            # A. Acoustic Guitar
            if is_sparse or is_build:
                if step in (0, 2, 4, 6, 8, 10, 12, 14) and not in_pickup_pocket:
                    g_note = gtr_midis[(step // 2) % len(gtr_midis)]
                    pl = get_guitar(g_note, beat_d * 1.7, vel=0.55 if is_sparse else 0.68)
                    pan = -0.32 if (step // 2) % 2 == 0 else 0.32
                    _add_stereo(guitar_buf, pl, s_pos, gain=0.38 * (0.75 + 0.25 * prot), pan=pan)
            else:
                if step in (0, 6, 10, 14):
                    vel_g = 0.72 if step == 0 else 0.58
                    for j, gn in enumerate(gtr_midis):
                        pl = get_guitar(gn, beat_d * (1.15 if step == 0 else 0.52), vel=vel_g)
                        stagger = int(j * 0.011 * SR)
                        pan = 0.44 if step in (6, 14) else -0.44
                        _add_stereo(guitar_buf, pl, s_pos + stagger, gain=0.30, pan=pan)

            # B. Versi C Dual-Layer Felt Vibrating Bass (locked to root & kick!)
            if is_sparse:
                c_prev = _find_chord_at(chords, max(0.0, t_abs - 0.12))
                chord_changed = (step == 0) or (step == 8 and c_now["name"] != c_prev["name"])
                if chord_changed and sec != "intro":
                    atk_ms = 34.0 if near_onset else 18.0
                    b_sig = get_bass(bass_midi, beat_d * 3.6, atk_ms, 0.18)
                    _add_stereo(bass_buf, b_sig, s_pos, gain=0.66, pan=0.0)
            elif is_build:
                if not is_last_build_bar and step == 0:
                    b_sig = get_bass(bass_midi, beat_d * 3.6, 20.0, 0.45)
                    _add_stereo(bass_buf, b_sig, s_pos, gain=0.76, pan=0.0)
                elif is_last_build_bar and step in (0, 4, 6):
                    walk_off = {0: 0, 4: 2, 6: 4}[step]
                    b_sig = get_bass(bass_midi + walk_off, beat_d * 0.85, 14.0, 0.62)
                    _add_stereo(bass_buf, b_sig, s_pos, gain=0.80, pan=0.0)
            else:
                # Reff: deep vibrating sub + phone-audible mid-bass cabinet harmonics!
                if step in (0, 6, 8):
                    atk_ms = 28.0 if near_onset else 13.0
                    dur_b = beat_d * (1.55 if step in (0, 8) else 0.72)
                    b_sig = get_bass(bass_midi, dur_b, atk_ms, 1.0)
                    _add_stereo(bass_buf, b_sig, s_pos, gain=0.94, pan=0.0)
                elif step in (11, 14) and not near_onset:
                    bn = bass_midi + (7 if step == 11 else 12)
                    b_sig = get_bass(bn, beat_d * 0.58, 14.0, 0.85)
                    _add_stereo(bass_buf, b_sig, s_pos, gain=0.72, pan=0.0)

            # C. Straight Javanese Kendang Koplo & Drums
            if is_sparse:
                if sec in ("pre_reff", "verse"):
                    if step == 0 and not near_onset:
                        _add_stereo(drums_buf, kit["dut"], s_pos, gain=0.28, pan=-0.08)
                    elif step == 12 and not near_onset:
                        _add_stereo(drums_buf, kit["tung"], s_pos, gain=0.19, pan=0.14)
                    elif step == 8 and not near_onset:
                        _add_stereo(drums_buf, kit["shaker"], s_pos, gain=0.15, pan=0.25)
            elif is_build:
                if not in_pickup_pocket:
                    if not is_last_build_bar and step in (0, 6, 8, 12, 14):
                        if step in (0, 8):
                            _add_stereo(drums_buf, kit["dut"], s_pos, gain=0.45, pan=-0.10)
                        elif step == 6:
                            _add_stereo(drums_buf, kit["tung"], s_pos, gain=0.32, pan=0.14)
                        else:
                            _add_stereo(drums_buf, kit["tak"], s_pos, gain=0.38, pan=0.18)
                    elif is_last_build_bar and step in (0, 2, 4, 5, 6, 7):
                        ramp = 0.55 + 0.06 * step
                        if step in (0, 4, 7):
                            _add_stereo(drums_buf, kit["dut"], s_pos, gain=0.62 * ramp, pan=-0.12)
                            _add_stereo(drums_buf, kit["kick"], s_pos, gain=0.42 * ramp, pan=0.0)
                        elif step in (2, 5):
                            _add_stereo(drums_buf, kit["tung"], s_pos, gain=0.48 * ramp, pan=0.14)
                        elif step == 6:
                            _add_stereo(drums_buf, kit["tak"], s_pos, gain=0.58 * ramp, pan=0.20)
            else:
                k_steps = (0, 4, 8, 12) if style == "dj_koplo_full_bass" else (0, 6, 8)
                if step in k_steps:
                    k_g = (0.78 if step in (0, 8) else 0.56) * (0.65 if near_onset else 1.0)
                    _add_stereo(drums_buf, kit["kick"], s_pos, gain=k_g, pan=0.0)
                    kick_positions.append(s_pos)
                if step in (0, 6, 8, 14):
                    d_g = (0.72 if step in (0, 8) else 0.55) * prot
                    _add_stereo(drums_buf, kit["dut"], s_pos, gain=d_g, pan=-0.12)
                if step in (4, 12):
                    _add_stereo(drums_buf, kit["tak"], s_pos, gain=0.65 * prot, pan=0.20)
                    _add_stereo(drums_buf, kit["snare"], s_pos, gain=0.36 * prot, pan=-0.06)
                elif step in (2, 10, 15) and not near_onset:
                    _add_stereo(drums_buf, kit["tak"], s_pos, gain=0.36, pan=0.22)
                if step in (3, 7, 13) and not near_onset:
                    _add_stereo(drums_buf, kit["tung"], s_pos, gain=0.33, pan=0.14)
                if bar_i % 4 == 3 and step in (13, 14, 15) and not near_onset:
                    _add_stereo(drums_buf, kit["tung" if step == 13 else "tak"], s_pos, gain=0.44, pan=0.18)
                if step % 2 == 0:
                    sh_g = (0.27 if step % 4 == 2 else 0.16) * (0.7 + 0.3 * prot)
                    _add_stereo(drums_buf, kit["shaker"], s_pos, gain=sh_g, pan=0.34)

            # D & E. Alternating Call-and-Response: Clean Jazz Guitar (+0.28 right) vs Javanese Gender/Saron (-0.30 left)
            if in_pickup_pocket or near_onset or sec == "intro":
                continue

            cur_v_db = float(v_db_250[s_pos])
            is_vocal_gap = cur_v_db < -18.5
            motif = voic["gamelan_midis"]

            if is_sparse:
                if is_vocal_gap and gamelan_turn_in_gap and step in (4, 8, 12):
                    note_m = motif[(step // 4 - 1) % len(motif)]
                    gs = get_gam_note(note_m, 0.70)
                    _add_stereo(gamelan_buf, gs, s_pos, gain=0.58 * 0.68, pan=-0.30)
                    gamelan_events.append({"t": round(t_abs, 3), "inst": "gender_saron", "midi": note_m, "section": "pre_reff_gap"})
                elif is_vocal_gap and (not gamelan_turn_in_gap) and use_jazz and step in (6, 10, 14):
                    vel_j = 0.72 if step == 6 else 0.62
                    dur_j = 0.22 if step in (6, 14) else 0.30
                    vl = add_jazz_chord(voic, s_pos, dur_j, vel_j, 0.28, upstroke=(step == 14))
                    jazz_events.append({"t": round(t_abs, 3), "section": "pre_reff_gap", "chord": vl})
                elif (not is_vocal_gap) and use_jazz and (bar_i % 2 == 1) and step == 14:
                    vl = add_jazz_chord(voic, s_pos, 0.19, 0.44, 0.28, upstroke=True)
                    jazz_events.append({"t": round(t_abs, 3), "section": "pre_reff_under", "chord": vl})

            elif is_build:
                if (not is_last_build_bar) and use_jazz and step in (2, 6, 10, 14):
                    vel_j = 0.78 if step in (6, 10) else 0.68
                    dur_j = 0.20 if step in (2, 14) else 0.28
                    vl = add_jazz_chord(voic, s_pos, dur_j, vel_j, 0.28, upstroke=(step in (2, 14)))
                    jazz_events.append({"t": round(t_abs, 3), "section": "build_jazz", "chord": vl})
                elif is_last_build_bar and use_gamelan and step in (0, 2, 4):
                    note_m = motif[(step // 2) % len(motif)]
                    gs = get_gam_note(note_m, 0.65)
                    _add_stereo(gamelan_buf, gs, s_pos, gain=0.64 * 0.76, pan=-0.28)
                    gamelan_events.append({"t": round(t_abs, 3), "inst": "gender_saron", "midi": note_m, "section": "build_leadin"})

            else:
                # Reff alternating call-and-response in vocal gaps!
                if is_vocal_gap and gamelan_turn_in_gap and step in (6, 10, 14):
                    idx_m = {6: 0, 10: 1, 14: 2}[step]
                    note_m = motif[idx_m % len(motif)]
                    gs = get_gam_note(note_m, 0.58)
                    _add_stereo(gamelan_buf, gs, s_pos, gain=0.62 * 0.74, pan=-0.30)
                    gamelan_events.append({"t": round(t_abs, 3), "inst": "gender_saron", "midi": note_m, "section": "reff_gap_answer"})
                elif is_vocal_gap and (not gamelan_turn_in_gap) and use_jazz and step in (2, 6, 9, 10, 14):
                    vel_j = 0.88 if step in (6, 10) else 0.74
                    dur_j = 0.18 if step in (2, 9) else 0.27
                    vl = add_jazz_chord(voic, s_pos, dur_j, vel_j, 0.28, upstroke=(step in (2, 14)))
                    jazz_events.append({"t": round(t_abs, 3), "section": "reff_gap_answer", "chord": vl})
                elif (not is_vocal_gap) and use_jazz and step in (6, 14):
                    vel_j = (0.64 if step == 6 else 0.58) * (0.85 if gamelan_turn_in_gap else 1.0)
                    dur_j = 0.21 if step == 6 else 0.19
                    vl = add_jazz_chord(voic, s_pos, dur_j, vel_j, 0.28, upstroke=(step == 14))
                    jazz_events.append({"t": round(t_abs, 3), "section": "reff_under", "chord": vl})
                elif (not is_vocal_gap) and gamelan_turn_in_gap and step == 12:
                    note_m = motif[0]
                    gs = get_gam_note(note_m, 0.42)
                    _add_stereo(gamelan_buf, gs, s_pos, gain=0.42 * 0.45, pan=-0.32)
                    gamelan_events.append({"t": round(t_abs, 3), "inst": "gender_accent", "midi": note_m, "section": "reff_subtle"})

    # 3. Kick-Locked Sidechain Ducking (clean chest 'getar' breathing around kick!)
    duck = np.ones(total_samples, dtype=np.float32)
    d_len = int(0.16 * SR)
    d_curve = 1.0 - 0.56 * np.exp(-np.arange(d_len, dtype=np.float32) / (0.045 * SR))
    for kp in kick_positions:
        ek = min(total_samples, kp + d_len)
        sl = ek - kp
        if sl > 0:
            duck[kp:ek] = np.minimum(duck[kp:ek], d_curve[:sl])
    bass_buf *= duck[:, None]
    gong_buf *= (0.68 + 0.32 * duck)[:, None]
    strings_buf *= (0.55 + 0.45 * duck)[:, None]
    jazz_buf *= (0.72 + 0.28 * duck)[:, None]

    # 4. Cohesive Studio Room Space
    drums_room = _apply_studio_room_reverb(drums_buf, decay_sec=0.75, wet=0.18, predelay_ms=10.0, seed=11)
    harm_bus = piano_buf * 0.80 + guitar_buf * 0.70 + strings_buf * 0.88
    harm_room = _apply_studio_room_reverb(harm_bus, decay_sec=1.35, wet=0.28, predelay_ms=22.0, seed=23)
    jazz_room = _apply_studio_room_reverb(jazz_buf, decay_sec=0.95, wet=0.20, predelay_ms=16.0, seed=41) if use_jazz else jazz_buf
    gamelan_room = _apply_studio_room_reverb(gamelan_buf, decay_sec=1.45, wet=0.30, predelay_ms=20.0, seed=53) if use_gamelan else gamelan_buf
    gong_room = _apply_studio_room_reverb(gong_buf, decay_sec=1.80, wet=0.24, predelay_ms=24.0, seed=61) if use_gamelan else gong_buf

    # 5. Vocal-Priority Pocket Ducking
    if vox_clean is not None and len(vox_clean) >= total_samples:
        v_mono = np.abs(vox_clean[:total_samples].mean(axis=1))
        win = int(0.06 * SR)
        v_env = np.convolve(v_mono, np.ones(win, dtype=np.float32) / win, mode="same")
        harm_room *= (1.0 - np.clip(v_env * 1.8, 0.0, 0.28))[:, None]
        jazz_room *= (1.0 - np.clip(v_env * 2.6, 0.0, 0.42))[:, None]
        gamelan_room *= (1.0 - np.clip(v_env * 3.0, 0.0, 0.50))[:, None]

    # 6. Dynamic Pre-Reff -> Build -> Reff Lift Contour
    dyn_backing = np.full(total_samples, 0.76, dtype=np.float32)
    for bar_i, bar_t in enumerate(bar_starts):
        next_bar_t = bar_starts[bar_i + 1] if bar_i + 1 < len(bar_starts) else win_end
        i0 = max(0, int(round((bar_t - win_start) * SR)))
        i1 = min(total_samples, int(round((next_bar_t - win_start) * SR)))
        if i1 <= i0:
            continue
        sec = bar_sections[min(bar_i, len(bar_sections) - 1)]
        if sec == "reff":
            dyn_backing[i0:i1] = 1.06
        elif sec == "build":
            dyn_backing[i0:i1] = np.linspace(0.76, 1.04, i1 - i0, dtype=np.float32)
        elif sec == "intro":
            dyn_backing[i0:i1] = 0.68
        elif sec == "outro":
            dyn_backing[i0:i1] = 0.70
    sm_k = int(0.10 * SR)
    dyn_backing = np.convolve(dyn_backing, np.ones(sm_k, dtype=np.float32) / sm_k, mode="same")

    backing = (
        drums_room * 0.88
        + bass_buf * bass_boost
        + harm_room * 0.78
        + jazz_room * (0.94 if use_jazz else 0.0)
        + gamelan_room * (0.82 if use_gamelan else 0.0)
        + gong_room * (0.72 if use_gamelan else 0.0)
    ) * dyn_backing[:, None]

    # Overlap & clash audit
    jazz_gap_times = {round(e["t"], 2) for e in jazz_events if "gap" in e["section"] or "build" in e["section"]}
    gam_gap_times = {round(e["t"], 2) for e in gamelan_events if not str(e["inst"]).startswith("gong") and ("gap" in e["section"] or "build" in e["section"])}
    onset_clashes = sum(1 for e in jazz_events if is_near_onset(e["t"])) + sum(
        1 for e in gamelan_events if not str(e["inst"]).startswith("gong") and is_near_onset(e["t"])
    )

    arr_stats = {
        "jazz_hits_total": len(jazz_events),
        "gamelan_hits_total": len(gamelan_events),
        "jazz_vs_gamelan_gap_overlaps": len(jazz_gap_times & gam_gap_times),
        "vocal_onset_clashes": onset_clashes,
        "vocal_phrase_onsets_detected": len(vocal_onsets),
    }
    return backing.astype(np.float32), arr_stats


# ---------------------------------------------------------------------------
# 6. End-to-End Cover Track Producer (Audio Master + Anti-Clipping QA)
# ---------------------------------------------------------------------------

def produce_koplo_cover_track(
    ref_audio: Path,
    out_master_wav: Path,
    work_dir: Path,
    vocal_stem_wav: Path | None = None,
    analysis_json: Path | None = None,
    style: str = "koplo_jazz_gamelan",
    vocal_mode: str = "original_clean",
    mastering_preset: str = "koplo_cover_v3",
    clip_start_sec: float = 0.0,
    clip_dur_sec: float | None = None,
    target_lufs: float = -12.83,
    out_mp3_path: Path | None = None,
    force_reanalyze: bool = False,
) -> dict[str, Any]:
    """
    End-to-end Versi C Studio Cover Producer:
      1. Auto-separates vocals (if `vocal_mode != instrumental` and stem is missing)
      2. Analyzes tempo, key, diatonic chords, and dynamic Reff/Build sections
      3. Synthesizes 100% original Versi C Koplo + Vibrating Bass + Jazz Guitar + Javanese Gamelan backing
      4. Preserves untouched original vocal pitch & timing (clean 95Hz HPF + subtle studio room glue)
      5. Runs 2-pass linear EBU R128 anti-clipping mastering (-12.83 LUFS, TP <= -1.2 dBTP) + QA report
    """
    work_dir.mkdir(parents=True, exist_ok=True)
    out_master_wav.parent.mkdir(parents=True, exist_ok=True)

    analysis_path = analysis_json or (work_dir / "analysis_v3.json")
    print(f"  🎼 Menganalisis kunci nada, grid bar & akor diatonis ({ref_audio.name})...", flush=True)
    analysis = analyze_cover_reference(ref_audio, analysis_path, force_reanalyze=force_reanalyze)
    bpm = float(analysis["bpm"])
    key_lbl = (analysis.get("key") or {}).get("label", "")
    full_dur = float(analysis["duration_sec"])
    actual_dur = min(clip_dur_sec, max(1.0, full_dur - clip_start_sec)) if (clip_dur_sec and clip_dur_sec > 0) else max(1.0, full_dur - clip_start_sec)

    vox_clean: np.ndarray | None = None
    vox_glued: np.ndarray | None = None
    used_stem: Path | None = None

    if vocal_mode != "instrumental":
        used_stem = ensure_vocal_stem(ref_audio, work_dir / "stems", existing_stem=vocal_stem_wav)
        vox_raw = _decode_audio_stereo_f32(used_stem, start_sec=clip_start_sec, dur_sec=actual_dur, sr=SR)
        total_samples = len(vox_raw)
        # Keep original pitch & timing 100% untouched! Light 95Hz HPF removes backing sub-bleed only.
        b_vhp, a_vhp = signal.butter(2, 95, btype="highpass", fs=SR)
        vox_clean = signal.lfilter(b_vhp, a_vhp, vox_raw, axis=0).astype(np.float32)
        vox_glued = _apply_studio_room_reverb(vox_clean, decay_sec=1.20, wet=0.14, predelay_ms=28.0, seed=31)
    else:
        total_samples = int(round(actual_dur * SR))

    print(
        f"  🥁 Menyusun aransemen Cover Studio v3 ({style} · {bpm:.1f} BPM · {key_lbl} · {total_samples / SR:.1f}s)...",
        flush=True,
    )
    backing, arr_stats = build_studio_v3_arrangement(
        analysis=analysis,
        total_samples=total_samples,
        vox_clean=vox_clean,
        style=style,
        clip_start_sec=clip_start_sec,
    )

    if vox_glued is not None:
        n = min(len(backing), len(vox_glued))
        mix = backing[:n] + vox_glued[:n] * 0.94
    else:
        mix = backing * 1.02

    # Clean studio micro-fades
    fi = min(int(0.35 * SR), len(mix) // 6)
    fo = min(int(0.80 * SR), len(mix) // 4)
    if fi > 1:
        mix[:fi] *= np.linspace(0.0, 1.0, fi, dtype=np.float32)[:, None]
    if fo > 1:
        mix[-fo:] *= np.linspace(1.0, 0.0, fo, dtype=np.float32)[:, None]

    raw_wav = work_dir / "_v3_raw_mix.wav"
    pre_norm_wav = work_dir / "_v3_pre_norm.wav"
    _save_wav_stereo_24bit(mix, raw_wav)

    # Versi C musical bus shaping + strict headroom limiter (anti-clipping!)
    sub_g = 2.4 if style == "dj_koplo_full_bass" else 1.8
    midb_g = 1.4 if style == "dj_koplo_full_bass" else 1.1
    tone_chain = (
        "highpass=f=30:poles=2,"
        f"equalizer=f=56:t=q:w=1.1:g={sub_g},"
        f"equalizer=f=135:t=q:w=1.3:g={midb_g},"
        "equalizer=f=290:t=q:w=1.2:g=-1.8,"
        "equalizer=f=3200:t=q:w=1.4:g=0.8,"
        "acompressor=threshold=-16dB:ratio=1.8:attack=24:release=160:makeup=1.0,"
        "alimiter=limit=0.90"
    )
    print(f"  🎚️ Mastering 2-Pass Anti-Clipping ({target_lufs:.2f} LUFS, TP <= -1.2 dBTP)...", flush=True)
    subprocess.run(
        ["ffmpeg", "-nostdin", "-y", "-v", "error", "-i", str(raw_wav), "-af", tone_chain, "-ar", str(SR), "-ac", "2", "-c:a", "pcm_s24le", str(pre_norm_wav)],
        check=True,
    )
    m_pre = _measure_lufs(pre_norm_wav)
    if m_pre:
        ln_2pass = (
            f"loudnorm=I={target_lufs:.2f}:TP=-1.2:LRA=9:"
            f"measured_I={m_pre['input_i']:.2f}:measured_TP={m_pre['input_tp']:.2f}:"
            f"measured_LRA={m_pre['input_lra']:.2f}:measured_thresh={m_pre['input_thresh']:.2f}:"
            f"offset={m_pre['target_offset']:.2f}:linear=true"
        )
    else:
        ln_2pass = f"loudnorm=I={target_lufs:.2f}:TP=-1.2:LRA=9"

    subprocess.run(
        ["ffmpeg", "-nostdin", "-y", "-v", "error", "-i", str(pre_norm_wav), "-af", ln_2pass, "-ar", str(SR), "-ac", "2", "-c:a", "pcm_s24le", str(out_master_wav)],
        check=True,
    )
    if out_mp3_path:
        out_mp3_path.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            ["ffmpeg", "-nostdin", "-y", "-v", "error", "-i", str(out_master_wav), "-c:a", "libmp3lame", "-b:a", "256k", str(out_mp3_path)],
            check=True,
        )

    for tf in (raw_wav, pre_norm_wav):
        tf.unlink(missing_ok=True)

    # Full QA verification on final master
    lufs_final = _measure_lufs(out_master_wav)
    max_vol_db = _measure_max_volume_db(out_master_wav)
    arr_final = _decode_audio_stereo_f32(out_master_wav, sr=SR)
    sub_db = _measure_band_db(arr_final, 35, 95)
    midb_db = _measure_band_db(arr_final, 95, 240)
    tp = float(lufs_final.get("input_tp", -9.0))
    clipping = (tp >= -0.1) or (max_vol_db >= -0.05)

    qa = {
        "integrated_lufs": lufs_final.get("input_i"),
        "true_peak_dbtp": tp,
        "max_volume_db": max_vol_db,
        "clipping_detected": clipping,
        "sub_bass_35_95hz_db": round(sub_db, 2),
        "mid_bass_95_240hz_db": round(midb_db, 2),
        **arr_stats,
    }
    qa_path = out_master_wav.with_name(f"{out_master_wav.stem}_qa.json")
    qa_path.write_text(json.dumps(qa, indent=2, ensure_ascii=False), encoding="utf-8")

    # Best peak Reff timestamp for 9:16 Auto-Short & relative YouTube chapter cues
    reff_times_rel = [
        round(float(t) - clip_start_sec, 2)
        for t in (analysis.get("reff_entry_times") or [])
        if clip_start_sec <= float(t) < (clip_start_sec + actual_dur - 4.0)
    ]
    reff_for_short = [t for t in reff_times_rel if t < (actual_dur - 12.0)]
    best_short_start = max(0.0, reff_for_short[0] - 2.0) if reff_for_short else max(0.0, actual_dur * 0.28)

    return {
        "title": analysis.get("title", ref_audio.stem),
        "bpm": bpm,
        "key": key_lbl,
        "style": style,
        "vocal_mode": vocal_mode,
        "vocal_stem": str(used_stem) if used_stem else None,
        "duration_sec": round(len(arr_final) / SR, 3),
        "best_short_start_sec": round(best_short_start, 2),
        "reff_entry_times": reff_times_rel,
        "qa": qa,
        "qa_json": str(qa_path),
    }
