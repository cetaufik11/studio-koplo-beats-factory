"""
Studio Koplo Beats — Original Koplo / DJ Koplo Cover Arrangement Engine
Produces a 100% original studio-grade Javanese Koplo arrangement synced to any reference song's
exact beat grid, tempo, key, energy curve, and chord progression:
  - Physical-modeled Karplus-Strong Acoustic Guitar (fingerpicking intro/verse + Koplo upstroke chop on chorus)
  - Authentic Javanese Kendang Koplo (Kempul Dut/Bung + Ketipung Tak/Plak/Tung + 4-bar fill rolls)
  - Punchy Modern Kick + Crisp Hi-Hat/Shaker + Sidechain-Ducked Rounded Bass & Sub-Bass
  - Warm Stereo Electric Piano / Pad leaving a clean center pocket for the lead vocal
  - Studio Vocal Processing Chain (de-bleed HPF, presence EQ, vocal compression, stereo slap delay + hall reverb)
    with optional vocal timbre styles (`original_clean`, `ai_female_bright`, `ai_male_deep`, `instrumental`)
  - 6-Stage Studio Koplo Auto-Mastering (-13.5 LUFS)
"""

from __future__ import annotations

import json
import math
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
NOTE_TO_PC = {
    "C": 0, "C#": 1, "Db": 1, "D": 2, "D#": 3, "Eb": 3,
    "E": 4, "F": 5, "F#": 6, "Gb": 6, "G": 7, "G#": 8,
    "Ab": 8, "A": 9, "A#": 10, "Bb": 10, "B": 11,
}


def midi_to_hz(midi_note: float) -> float:
    return 440.0 * (2.0 ** ((midi_note - 69.0) / 12.0))


def _load_wav_stereo_f32(path: Path) -> np.ndarray:
    """Decode any audio file to 48kHz stereo float32 numpy array via FFmpeg."""
    raw = subprocess.check_output(
        [
            "ffmpeg", "-nostdin", "-v", "error",
            "-i", str(path),
            "-ar", str(SR), "-ac", "2", "-f", "f32le", "pipe:1",
        ]
    )
    arr = np.frombuffer(raw, dtype=np.float32)
    n = (len(arr) // 2) * 2
    return arr[:n].reshape(-1, 2).copy()


def _save_wav_stereo_f32(arr: np.ndarray, out_wav: Path) -> None:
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
    rc = proc.wait()
    if rc != 0:
        raise RuntimeError(f"FFmpeg gagal menyimpan WAV: {out_wav}")


def _soft_clip(x: np.ndarray, drive: float = 1.4) -> np.ndarray:
    return np.tanh(x * drive) / np.tanh(drive)


def _add_mono_to_stereo(buf: np.ndarray, sound: np.ndarray, start_idx: int, gain: float, pan: float = 0.0) -> None:
    """Pan in [-1.0 (left), +1.0 (right)] using equal-power panning."""
    if start_idx >= len(buf) or gain <= 0.0:
        return
    if start_idx < 0:
        sound = sound[-start_idx:]
        start_idx = 0
    end_idx = min(len(buf), start_idx + len(sound))
    length = end_idx - start_idx
    if length <= 0:
        return
    angle = (pan + 1.0) * math.pi * 0.25
    gl = math.cos(angle) * gain
    gr = math.sin(angle) * gain
    seg = sound[:length]
    buf[start_idx:end_idx, 0] += seg * gl
    buf[start_idx:end_idx, 1] += seg * gr


# ---------------------------------------------------------------------------
# Authentic Javanese Kendang Koplo & Modern Drum Synthesis
# ---------------------------------------------------------------------------

def _build_drum_kit(rng: np.random.Generator) -> dict[str, np.ndarray]:
    kit: dict[str, np.ndarray] = {}

    # 1. Sub-Punch Kick (tight modern Koplo kick: 155Hz -> 48Hz)
    n = int(0.32 * SR)
    t = np.arange(n, dtype=np.float32) / SR
    f_env = 47.0 + 115.0 * np.exp(-t / 0.026)
    phase = 2.0 * np.pi * np.cumsum(f_env) / SR
    body = np.sin(phase) * np.exp(-t / 0.095)
    click = np.sin(2.0 * np.pi * 2400.0 * t) * np.exp(-t / 0.004) * 0.35
    kit["kick"] = _soft_clip((body + click) * 1.15, 1.6).astype(np.float32)

    # 2. Kendang Kempul "DUT / DUNG" (deep warm pitched membrane drop 175Hz -> 72Hz)
    n = int(0.38 * SR)
    t = np.arange(n, dtype=np.float32) / SR
    f_env = 70.0 + 108.0 * np.exp(-t / 0.032) + 18.0 * np.exp(-t / 0.14)
    phase = 2.0 * np.pi * np.cumsum(f_env) / SR
    dut = (
        0.78 * np.sin(phase) * np.exp(-t / 0.13)
        + 0.28 * np.sin(phase * 1.52) * np.exp(-t / 0.07)
        + 0.14 * np.sin(phase * 2.15) * np.exp(-t / 0.035)
    )
    palm = rng.normal(0, 1, n).astype(np.float32)
    b_lp, a_lp = signal.butter(2, [180, 950], btype="bandpass", fs=SR)
    palm = signal.lfilter(b_lp, a_lp, palm) * np.exp(-t / 0.012) * 0.45
    kit["dut"] = _soft_clip((dut + palm) * 1.15, 1.5).astype(np.float32)

    # 3. Kendang Ketipung "TAK / PLAK" (crisp snappy slap membrane)
    n = int(0.14 * SR)
    t = np.arange(n, dtype=np.float32) / SR
    f_tak = 340.0 + 210.0 * np.exp(-t / 0.012)
    ph_tak = 2.0 * np.pi * np.cumsum(f_tak) / SR
    tone = (
        0.65 * np.sin(ph_tak) * np.exp(-t / 0.028)
        + 0.42 * np.sin(ph_tak * 1.88) * np.exp(-t / 0.018)
    )
    slap = rng.normal(0, 1, n).astype(np.float32)
    b_sl, a_sl = signal.butter(2, [1400, 6200], btype="bandpass", fs=SR)
    slap = signal.lfilter(b_sl, a_sl, slap) * np.exp(-t / 0.016) * 0.95
    kit["tak"] = _soft_clip((tone + slap) * 1.25, 1.7).astype(np.float32)

    # 4. Kendang Ketipung "TUNG" (mid warm resonant tap)
    n = int(0.20 * SR)
    t = np.arange(n, dtype=np.float32) / SR
    f_tung = 205.0 + 95.0 * np.exp(-t / 0.018)
    ph_tung = 2.0 * np.pi * np.cumsum(f_tung) / SR
    tung = (
        0.75 * np.sin(ph_tung) * np.exp(-t / 0.068)
        + 0.30 * np.sin(ph_tung * 1.62) * np.exp(-t / 0.036)
    )
    kit["tung"] = _soft_clip(tung * 1.1, 1.4).astype(np.float32)

    # 5. Tight Snare/Rim Layer (reinforces Koplo groove on beats 2 & 4)
    n = int(0.18 * SR)
    t = np.arange(n, dtype=np.float32) / SR
    sn_tone = np.sin(2.0 * np.pi * 195.0 * t) * np.exp(-t / 0.04) * 0.45
    sn_noise = rng.normal(0, 1, n).astype(np.float32)
    b_sn, a_sn = signal.butter(2, [1100, 7800], btype="bandpass", fs=SR)
    sn_noise = signal.lfilter(b_sn, a_sn, sn_noise) * np.exp(-t / 0.055) * 0.75
    kit["snare"] = _soft_clip(sn_tone + sn_noise, 1.4).astype(np.float32)

    # 6. Crisp Closed Hi-Hat & Shaker
    n = int(0.065 * SR)
    t = np.arange(n, dtype=np.float32) / SR
    hh = rng.normal(0, 1, n).astype(np.float32)
    b_hh, a_hh = signal.butter(2, [6200, 14500], btype="bandpass", fs=SR)
    kit["hat"] = (signal.lfilter(b_hh, a_hh, hh) * np.exp(-t / 0.018) * 0.55).astype(np.float32)

    # 7. Soft Crash / Swell Cymbal for Chorus Entry
    n = int(1.6 * SR)
    t = np.arange(n, dtype=np.float32) / SR
    cr = rng.normal(0, 1, n).astype(np.float32)
    b_cr, a_cr = signal.butter(2, [3400, 13000], btype="bandpass", fs=SR)
    kit["crash"] = (signal.lfilter(b_cr, a_cr, cr) * np.exp(-t / 0.48) * 0.42).astype(np.float32)

    return kit


# ---------------------------------------------------------------------------
# Realistic Plucked Acoustic Guitar (Karplus-Strong), Electric Bass & Warm Pad
# ---------------------------------------------------------------------------

def _karplus_strong_pluck(freq_hz: float, dur_sec: float, brightness: float = 0.996, rng: np.random.Generator | None = None) -> np.ndarray:
    """Physical-modeled plucked acoustic guitar string using damped Karplus-Strong waveguide."""
    n_samples = max(256, int(dur_sec * SR))
    period = max(2, int(round(SR / max(55.0, freq_hz))))
    if rng is None:
        rng = np.random.default_rng(42)
    # Warm pick excitation (band-limited burst)
    exc = rng.uniform(-1.0, 1.0, period).astype(np.float32)
    exc = exc - np.mean(exc)
    # Smooth initial excitation slightly for nylon/steel acoustic warmth
    exc = np.convolve(exc, [0.25, 0.5, 0.25], mode="same").astype(np.float32)

    out = np.zeros(n_samples, dtype=np.float32)
    out[:period] = exc
    # Fast vectorized block recurrence over delay line
    ring = exc.copy()
    idx = period
    decay = float(brightness)
    while idx < n_samples:
        chunk = min(period, n_samples - idx)
        shifted = np.roll(ring, 1)
        ring = 0.5 * decay * (ring + shifted)
        out[idx : idx + chunk] = ring[:chunk]
        idx += chunk

    # Gentle attack & tail fade
    atk = min(int(0.004 * SR), n_samples)
    if atk > 1:
        out[:atk] *= np.linspace(0.0, 1.0, atk, dtype=np.float32)
    rel = min(int(0.05 * SR), n_samples)
    if rel > 1:
        out[-rel:] *= np.linspace(1.0, 0.0, rel, dtype=np.float32)
    return out


def _plucked_koplo_bass(freq_hz: float, dur_sec: float, punch: float = 1.0) -> np.ndarray:
    """Warm, deep, rounded electric Koplo bass guitar + clean sub-bass fundamental."""
    n = max(128, int(dur_sec * SR))
    t = np.arange(n, dtype=np.float32) / SR
    # Fundamental + warm 2nd/3rd harmonics with plucked harmonic decay
    w = 2.0 * np.pi * freq_hz * t
    env_main = np.exp(-t / max(0.18, dur_sec * 0.72))
    env_harm = np.exp(-t / 0.09)
    sig = (
        0.82 * np.sin(w) * env_main
        + 0.34 * np.sin(2.0 * w) * (0.45 * env_main + 0.55 * env_harm)
        + 0.16 * np.sin(3.0 * w) * env_harm * punch
    )
    atk = min(int(0.006 * SR), n)
    if atk > 1:
        sig[:atk] *= np.linspace(0.0, 1.0, atk, dtype=np.float32)
    rel = min(int(0.025 * SR), n)
    if rel > 1:
        sig[-rel:] *= np.linspace(1.0, 0.0, rel, dtype=np.float32)
    return _soft_clip(sig * 1.1, 1.25).astype(np.float32)


def _warm_rhodes_chord(midi_notes: list[int], dur_sec: float) -> np.ndarray:
    """Soft, warm stereo electric piano / pad chord leaving clean center pocket for vocals."""
    n = max(256, int(dur_sec * SR))
    t = np.arange(n, dtype=np.float32) / SR
    sig = np.zeros(n, dtype=np.float32)
    for m in midi_notes:
        f = midi_to_hz(m)
        env = np.exp(-t / max(0.55, dur_sec * 0.85))
        tine = np.exp(-t / 0.12)
        sig += (0.68 * np.sin(2.0 * np.pi * f * t) * env + 0.18 * np.sin(4.0 * np.pi * f * t) * tine)
    sig /= max(1.0, math.sqrt(len(midi_notes)))
    atk = min(int(0.025 * SR), n)
    if atk > 1:
        sig[:atk] *= np.linspace(0.0, 1.0, atk, dtype=np.float32)
    rel = min(int(0.08 * SR), n)
    if rel > 1:
        sig[-rel:] *= np.linspace(1.0, 0.0, rel, dtype=np.float32)
    return sig.astype(np.float32)


def _chord_voicing_midi(root_pc: int, quality: str) -> tuple[int, list[int]]:
    """Return (bass_midi, chord_midis) in warm mid register (C3..G4)."""
    # Bass between E1 (28) and Eb2 (39) — optimal deep warm Koplo sub-bass range (41-78 Hz)
    bass_midi = 36 + root_pc
    if bass_midi > 45:
        bass_midi -= 12
    intervals = [0, 3, 7] if quality == "min" else [0, 4, 7]
    base_chord = 52 + root_pc
    if base_chord > 62:
        base_chord -= 12
    chord_midis = [base_chord + iv for iv in intervals]
    return bass_midi, chord_midis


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


def _analyze_audio_if_needed(audio_path: Path, analysis_json: Path | None) -> dict[str, Any]:
    """Load pre-computed musical analysis JSON or analyze tempo/chords directly via librosa."""
    if analysis_json and analysis_json.exists():
        return json.loads(analysis_json.read_text(encoding="utf-8"))

    import librosa

    y, sr_a = librosa.load(str(audio_path), sr=22050, mono=True)
    dur = float(len(y) / sr_a)
    tempo, beat_frames = librosa.beat.beat_track(y=y, sr=sr_a)
    bpm = float(tempo[0] if isinstance(tempo, np.ndarray) else tempo)
    if bpm < 70:
        bpm *= 2.0
    elif bpm > 155:
        bpm *= 0.5
    beat_times = librosa.frames_to_time(beat_frames, sr=sr_a)
    phase = float(beat_times[0]) if len(beat_times) else 0.0

    # Simple 2-beat chroma chord template matching
    chroma = librosa.feature.chroma_cqt(y=y, sr=sr_a, hop_length=512)
    times = librosa.frames_to_time(np.arange(chroma.shape[1]), sr=sr_a, hop_length=512)
    step_sec = (60.0 / bpm) * 2.0
    chords: list[dict[str, Any]] = []
    names = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
    cur = 0.0
    while cur < dur:
        nxt = min(dur, cur + step_sec)
        mask = (times >= cur) & (times < nxt)
        vec = chroma[:, mask].mean(axis=1) if np.any(mask) else np.ones(12)
        best_score = -1.0
        best_root, best_qual = 0, "maj"
        for root in range(12):
            for qual, ivs in (("maj", (0, 4, 7)), ("min", (0, 3, 7))):
                tmpl = np.zeros(12)
                for iv in ivs:
                    tmpl[(root + iv) % 12] = 1.0
                score = float(np.dot(vec, tmpl) / (np.linalg.norm(vec) * np.linalg.norm(tmpl) + 1e-8))
                if score > best_score:
                    best_score = score
                    best_root, best_qual = root, qual
        chords.append({
            "start_sec": round(cur, 3),
            "end_sec": round(nxt, 3),
            "name": f"{names[best_root]}{'m' if best_qual == 'min' else ''}",
            "root_pc": best_root,
            "quality": best_qual,
        })
        cur = nxt

    return {
        "title": audio_path.stem,
        "duration_sec": dur,
        "bpm": round(bpm, 2),
        "beat_phase_sec": round(phase, 3),
        "groove_entry_sec": min(16.0, dur * 0.08),
        "chords": chords,
    }


def build_original_koplo_backing(
    analysis: dict[str, Any],
    total_samples: int,
    vocal_env_per_sec: np.ndarray | None = None,
    style: str = "koplo_modern",
    seed: int = 42,
) -> np.ndarray:
    """
    Synthesize a full, rich, 100% original 48kHz stereo Javanese Koplo backing arrangement:
      - `koplo_modern` (acoustic guitar intro -> punchy Javanese kendang + bass + upstroke guitar on chorus)
      - `dj_koplo_full_bass` (driving DJ Koplo full-bass + rapid ketipung + sub-bass drop)
      - `acoustic_koplo` (warm Yogyakarta acoustic guitar + Rhodes + gentle ketipung)
    """
    rng = np.random.default_rng(seed)
    bpm = float(analysis.get("bpm", 124.75))
    beat_sec = 60.0 / max(60.0, min(165.0, bpm))
    step16_sec = beat_sec / 4.0
    phase_sec = float(analysis.get("beat_phase_sec", 0.0))
    groove_entry = float(analysis.get("groove_entry_sec", 12.0))
    chords = analysis.get("chords") or []
    dur_sec = total_samples / SR

    drums_buf = np.zeros((total_samples, 2), dtype=np.float32)
    bass_buf = np.zeros((total_samples, 2), dtype=np.float32)
    guitar_buf = np.zeros((total_samples, 2), dtype=np.float32)
    pad_buf = np.zeros((total_samples, 2), dtype=np.float32)
    kick_hits: list[int] = []

    kit = _build_drum_kit(rng)
    pluck_cache: dict[tuple[int, int], np.ndarray] = {}

    def get_pluck(midi_n: int, dur_ms: int) -> np.ndarray:
        key = (midi_n, dur_ms)
        if key not in pluck_cache:
            pluck_cache[key] = _karplus_strong_pluck(
                midi_to_hz(midi_n), dur_ms / 1000.0, brightness=0.9955, rng=rng
            )
        return pluck_cache[key]

    # Estimate dynamic energy per beat (intro/soft verse vs full Koplo chorus)
    # Use vocal energy curve so chorus/loud vocal sections trigger full driving Koplo!
    high_energy_thresh = 0.0
    if vocal_env_per_sec is not None and len(vocal_env_per_sec) > 4:
        nonzero = vocal_env_per_sec[vocal_env_per_sec > 0.015]
        if len(nonzero) > 0:
            high_energy_thresh = float(np.percentile(nonzero, 45))

    # 1. Lay down warm Rhodes pad on chord changes
    last_chord_key = None
    chord_start_t = 0.0
    merged_chords: list[dict[str, Any]] = []
    for c in chords:
        ck = (int(c.get("root_pc", 0)), str(c.get("quality", "maj")))
        if merged_chords and ck == last_chord_key and (c["end_sec"] - merged_chords[-1]["start_sec"]) < 5.0:
            merged_chords[-1]["end_sec"] = c["end_sec"]
        else:
            merged_chords.append({
                "start_sec": float(c["start_sec"]),
                "end_sec": float(c["end_sec"]),
                "root_pc": ck[0],
                "quality": ck[1],
            })
            last_chord_key = ck

    for mc in merged_chords:
        c_dur = max(0.35, mc["end_sec"] - mc["start_sec"])
        _, chord_midis = _chord_voicing_midi(mc["root_pc"], mc["quality"])
        pad_sig = _warm_rhodes_chord(chord_midis, c_dur + 0.15)
        st_i = int(mc["start_sec"] * SR)
        # Wide stereo warmth
        _add_mono_to_stereo(pad_buf, pad_sig, st_i, gain=0.16, pan=-0.38)
        _add_mono_to_stereo(pad_buf, pad_sig, st_i + int(0.014 * SR), gain=0.14, pan=0.38)

    # 2. Step through 16th-note grid across entire song
    step_idx = 0
    was_full = False
    while True:
        t_sec = phase_sec + step_idx * step16_sec
        if t_sec >= dur_sec - 0.05:
            break
        s_pos = int(round(t_sec * SR))
        step_in_bar = step_idx % 16
        bar_idx = step_idx // 16
        is_fill_bar = (bar_idx % 4 == 3)

        chord = _find_chord_at(chords, t_sec)
        bass_midi, chord_midis = _chord_voicing_midi(
            int(chord.get("root_pc", 0)), str(chord.get("quality", "maj"))
        )

        # Determine arrangement section intensity
        v_level = 0.0
        if vocal_env_per_sec is not None and int(t_sec) < len(vocal_env_per_sec):
            v_level = float(vocal_env_per_sec[int(t_sec)])

        if style == "dj_koplo_full_bass":
            is_full_koplo = t_sec >= max(4.0, groove_entry * 0.6)
        elif style == "acoustic_koplo":
            is_full_koplo = (t_sec >= max(12.0, groove_entry)) and (v_level >= high_energy_thresh * 0.9)
        else:  # koplo_modern
            is_full_koplo = t_sec >= max(8.0, groove_entry)

        is_chorus_peak = is_full_koplo and (v_level >= high_energy_thresh or style == "dj_koplo_full_bass")

        if is_full_koplo and not was_full:
            _add_mono_to_stereo(drums_buf, kit["crash"], s_pos, gain=0.45, pan=0.15)
            was_full = True

        # --- ACOUSTIC GUITAR ---
        if not is_full_koplo:
            # Fingerpicking arpeggio pattern on intro / quiet verse
            if step_in_bar in (0, 2, 4, 6, 8, 10, 12, 14):
                pick_idx = (step_in_bar // 2) % len(chord_midis)
                note = chord_midis[pick_idx] + (12 if step_in_bar in (6, 14) else 0)
                pl = get_pluck(note, 850)
                _add_mono_to_stereo(guitar_buf, pl, s_pos, gain=0.22, pan=-0.28 if pick_idx % 2 == 0 else 0.28)
        else:
            # Classic Koplo / Dangdut off-beat guitar chop ("cing-cak") on steps 2, 6, 10, 14
            if step_in_bar in (2, 6, 10, 14):
                for j, note in enumerate(chord_midis):
                    pl = get_pluck(note + 12, 240)
                    strum_off = int(j * 0.008 * SR)
                    _add_mono_to_stereo(guitar_buf, pl, s_pos + strum_off, gain=0.14, pan=0.42 if step_in_bar in (2, 10) else -0.42)
            elif step_in_bar in (0, 8):
                # Subtle low root guitar pluck anchoring the chord
                pl = get_pluck(chord_midis[0], 420)
                _add_mono_to_stereo(guitar_buf, pl, s_pos, gain=0.13, pan=-0.25)

        # --- KOPLO BASS & SUB-BASS ---
        if not is_full_koplo:
            if step_in_bar in (0, 8):
                b_sig = _plucked_koplo_bass(midi_to_hz(bass_midi), beat_sec * 1.9, punch=0.7)
                _add_mono_to_stereo(bass_buf, b_sig, s_pos, gain=0.42, pan=0.0)
        else:
            # Classic syncopated Koplo bassline: root on 0, 6, 8, fifth/octave bounce on 10, 14
            if step_in_bar in (0, 6, 8):
                b_sig = _plucked_koplo_bass(midi_to_hz(bass_midi), beat_sec * 0.85, punch=1.15)
                _add_mono_to_stereo(bass_buf, b_sig, s_pos, gain=0.68 if is_chorus_peak else 0.56, pan=0.0)
            elif step_in_bar in (3, 11, 14):
                bounce_note = bass_midi + (7 if step_in_bar == 11 else 12)
                b_sig = _plucked_koplo_bass(midi_to_hz(bounce_note), beat_sec * 0.45, punch=0.95)
                _add_mono_to_stereo(bass_buf, b_sig, s_pos, gain=0.46 if is_chorus_peak else 0.36, pan=0.0)

        # --- JAVANESE KENDANG KOPLO + MODERN DRUMS ---
        if not is_full_koplo:
            # Gentle acoustic ketipung pulse on intro/verse
            if step_in_bar == 0:
                _add_mono_to_stereo(drums_buf, kit["dut"], s_pos, gain=0.32, pan=-0.08)
            elif step_in_bar in (6, 12):
                _add_mono_to_stereo(drums_buf, kit["tak"], s_pos, gain=0.22, pan=0.16)
            elif step_in_bar == 10:
                _add_mono_to_stereo(drums_buf, kit["tung"], s_pos, gain=0.20, pan=0.10)
        else:
            # Full Authentic Koplo Groove!
            # Kick on 0, 4, 8, 12 (four-on-the-floor DJ Koplo anchor) or 0, 6, 8, 12
            if step_in_bar in (0, 4, 8, 12):
                k_gain = 0.72 if is_chorus_peak else 0.56
                _add_mono_to_stereo(drums_buf, kit["kick"], s_pos, gain=k_gain, pan=0.0)
                kick_hits.append(s_pos)

            # Kendang Kempul "DUT" (deep Javanese bounce on 0, 6, 8, 11, 14)
            if step_in_bar in (0, 6, 8):
                _add_mono_to_stereo(drums_buf, kit["dut"], s_pos, gain=0.68 if is_chorus_peak else 0.55, pan=-0.12)
            elif step_in_bar in (11, 14):
                _add_mono_to_stereo(drums_buf, kit["dut"], s_pos, gain=0.52 if is_chorus_peak else 0.40, pan=-0.10)

            # Kendang Ketipung "TAK" (crisp syncopated slap on 2, 4, 10, 12, 15)
            if step_in_bar in (4, 12):
                _add_mono_to_stereo(drums_buf, kit["tak"], s_pos, gain=0.64, pan=0.20)
                if is_chorus_peak:
                    _add_mono_to_stereo(drums_buf, kit["snare"], s_pos, gain=0.38, pan=-0.06)
            elif step_in_bar in (2, 10, 15):
                _add_mono_to_stereo(drums_buf, kit["tak"], s_pos, gain=0.46, pan=0.22)

            # Ketipung "TUNG" ghost notes (3, 7, 9, 13)
            if step_in_bar in (3, 9, 13):
                _add_mono_to_stereo(drums_buf, kit["tung"], s_pos, gain=0.38, pan=0.14)

            # Expressive 4-bar Javanese Koplo kendang fill roll on steps 12..15!
            if is_fill_bar and step_in_bar in (12, 13, 14, 15):
                _add_mono_to_stereo(drums_buf, kit["tak"], s_pos, gain=0.52, pan=0.24)
                _add_mono_to_stereo(drums_buf, kit["dut"], s_pos + int(step16_sec * 0.5 * SR), gain=0.48, pan=-0.16)

            # Crisp 8th / 16th hi-hat groove
            if step_in_bar % 2 == 0:
                h_gain = 0.26 if step_in_bar % 4 == 2 else 0.16
                _add_mono_to_stereo(drums_buf, kit["hat"], s_pos, gain=h_gain, pan=0.32)

        step_idx += 1

    # 3. Clean Sidechain Ducking on Bass & Pad triggered by Kick hits (makes Koplo groove breathe & pump!)
    duck_env = np.ones(total_samples, dtype=np.float32)
    duck_len = int(0.16 * SR)
    duck_curve = 1.0 - 0.58 * np.exp(-np.arange(duck_len, dtype=np.float32) / (0.045 * SR))
    for k_pos in kick_hits:
        end_k = min(total_samples, k_pos + duck_len)
        seg_l = end_k - k_pos
        if seg_l > 0:
            duck_env[k_pos:end_k] = np.minimum(duck_env[k_pos:end_k], duck_curve[:seg_l])

    bass_buf *= duck_env[:, None]
    pad_buf *= (0.45 + 0.55 * duck_env)[:, None]

    # 4. Polish individual buses (remove mud from guitar/pad, glue drum bus)
    b_g_hp, a_g_hp = signal.butter(2, 180, btype="highpass", fs=SR)
    guitar_buf = signal.lfilter(b_g_hp, a_g_hp, guitar_buf, axis=0).astype(np.float32)

    b_p_bp, a_p_bp = signal.butter(2, [220, 4200], btype="bandpass", fs=SR)
    pad_buf = signal.lfilter(b_p_bp, a_p_bp, pad_buf, axis=0).astype(np.float32)

    b_b_lp, a_b_lp = signal.butter(2, 420, btype="lowpass", fs=SR)
    bass_buf = signal.lfilter(b_b_lp, a_b_lp, bass_buf, axis=0).astype(np.float32)

    backing = drums_buf * 0.88 + bass_buf * 0.92 + guitar_buf * 0.80 + pad_buf * 0.62
    return _soft_clip(backing, 1.18).astype(np.float32)


def process_vocal_stem_ffmpeg(
    vocal_wav: Path,
    out_wav: Path,
    vocal_mode: str = "original_clean",
    bpm: float = 124.75,
) -> Path:
    """
    Studio vocal polish so the isolated vocal blends organically into the new Koplo arrangement:
      - De-bleed highpass (115Hz) + warm presence EQ + vocal compression + tempo-synced subtle echo/plate
      - Optional `ai_female_bright` or `ai_male_deep` vocal character modes
    """
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    delay_ms = int(round((60000.0 / max(70.0, bpm)) * 0.5))  # 8th-note subtle slap echo

    pitch_filter = ""
    if vocal_mode == "ai_female_bright":
        # Gentle harmonic/formant brighten + slight pitch lift (kept musical & non-chipmunk)
        pitch_filter = "asetrate=48000*1.122,aresample=48000,atempo=0.8913,"
    elif vocal_mode == "ai_male_deep":
        pitch_filter = "asetrate=48000*0.917,aresample=48000,atempo=1.0905,"

    af = (
        f"{pitch_filter}"
        "highpass=f=115:poles=2,"
        "equalizer=f=260:t=q:w=1.2:g=-2.2,"
        "equalizer=f=1800:t=q:w=1.4:g=1.4,"
        "equalizer=f=3400:t=q:w=1.4:g=2.4,"
        "equalizer=f=6800:t=q:w=2.0:g=-1.6,"
        "equalizer=f=11000:t=q:w=1.0:g=1.6,"
        "acompressor=threshold=-17dB:ratio=2.8:attack=10:release=110:makeup=1.6,"
        f"aecho=0.88:0.72:{delay_ms}:0.12,"
        "loudnorm=I=-15.5:TP=-1.5:LRA=8"
    )
    subprocess.run(
        [
            "ffmpeg", "-nostdin", "-y", "-v", "error",
            "-i", str(vocal_wav),
            "-af", af,
            "-ar", str(SR), "-ac", "2", "-c:a", "pcm_s24le",
            str(out_wav),
        ],
        check=True,
    )
    return out_wav


def produce_koplo_cover_track(
    ref_audio: Path,
    out_master_wav: Path,
    work_dir: Path,
    vocal_stem_wav: Path | None = None,
    analysis_json: Path | None = None,
    style: str = "koplo_modern",
    vocal_mode: str = "original_clean",
    mastering_preset: str = "koplo_vocal",
    clip_start_sec: float = 0.0,
    clip_dur_sec: float | None = None,
) -> dict[str, Any]:
    """End-to-end producer: builds original Koplo arrangement, glues polished vocal, and runs 6-stage mastering."""
    from core.koplo_mastering_engine import master_single_ai_track

    work_dir.mkdir(parents=True, exist_ok=True)
    analysis = _analyze_audio_if_needed(ref_audio, analysis_json)
    bpm = float(analysis.get("bpm", 124.75))

    if vocal_mode != "instrumental":
        if not vocal_stem_wav or not vocal_stem_wav.exists():
            raise FileNotFoundError(
                f"Vocal stem belum tersedia untuk {ref_audio.name}. Pisahkan stem dulu dengan MDX-Net."
            )
        polished_vocal_wav = work_dir / "vocal_polished.wav"
        process_vocal_stem_ffmpeg(vocal_stem_wav, polished_vocal_wav, vocal_mode=vocal_mode, bpm=bpm)
        vocal_arr = _load_wav_stereo_f32(polished_vocal_wav)
        total_samples = len(vocal_arr)
        # Compute 1-second RMS vocal energy curve to guide verse/chorus arrangement dynamics
        n_secs = max(1, total_samples // SR)
        mono_v = vocal_arr[: n_secs * SR].mean(axis=1).reshape(n_secs, SR)
        vocal_env = np.sqrt(np.mean(mono_v ** 2, axis=1)).astype(np.float32)
    else:
        dur = float(analysis.get("duration_sec", 240.0))
        total_samples = int(round(dur * SR))
        vocal_arr = None
        vocal_env = None

    print(
        f"  🥁 Menyusun aransemen Koplo ORIGINAL ({style} · {bpm:.1f} BPM · {total_samples/SR:.1f}s)...",
        flush=True,
    )
    backing = build_original_koplo_backing(
        analysis=analysis,
        total_samples=total_samples,
        vocal_env_per_sec=vocal_env,
        style=style,
    )

    if vocal_arr is not None:
        # Dynamic backing pocket ducking (~1.8 dB gentle dip when vocal sings loudly so lyrics stay crystal clear)
        n = min(len(backing), len(vocal_arr))
        backing = backing[:n]
        vocal_arr = vocal_arr[:n]
        # Smooth RMS envelope of vocal at ~20Hz
        win = int(0.05 * SR)
        v_mono = np.abs(vocal_arr.mean(axis=1))
        kernel = np.ones(win, dtype=np.float32) / win
        v_smooth = np.convolve(v_mono, kernel, mode="same")
        pocket = 1.0 - np.clip(v_smooth * 1.4, 0.0, 0.24)
        mixed = backing * pocket[:, None] * 0.78 + vocal_arr * 0.88
    else:
        mixed = backing * 0.92

    # Optional slice for fast preview testing
    if clip_dur_sec is not None and clip_dur_sec > 0:
        s0 = max(0, int(round(clip_start_sec * SR)))
        s1 = min(len(mixed), s0 + int(round(clip_dur_sec * SR)))
        mixed = mixed[s0:s1]
        # Smooth 0.4s fade in/out on preview slice
        fade_n = min(int(0.4 * SR), len(mixed) // 4)
        if fade_n > 1:
            mixed[:fade_n] *= np.linspace(0.0, 1.0, fade_n, dtype=np.float32)[:, None]
            mixed[-fade_n:] *= np.linspace(1.0, 0.0, fade_n, dtype=np.float32)[:, None]

    raw_mix_wav = work_dir / "raw_cover_mix.wav"
    _save_wav_stereo_f32(mixed, raw_mix_wav)

    print(f"  🎚️ 6-Stage Studio Koplo Mastering ({mastering_preset})...", flush=True)
    stats = master_single_ai_track(
        raw_mix_wav,
        out_master_wav,
        preset=mastering_preset,
        trim_silence=(clip_dur_sec is None),
    )
    return {
        "title": analysis.get("title", ref_audio.stem),
        "bpm": bpm,
        "key": (analysis.get("key") or {}).get("label", ""),
        "style": style,
        "vocal_mode": vocal_mode,
        "duration_sec": stats["duration_sec"],
        "stats": stats,
    }
