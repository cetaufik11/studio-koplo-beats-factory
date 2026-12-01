"""
Studio Koplo Beats - Direct ACE-Step 1.5 XL Turbo Vocal Song Generator
Calls the official public Hugging Face Gradio Space (`ACE-Step/Ace-Step-v1.5`, Apache 2.0)
over standard Gradio HTTP+SSE API using pure `httpx` (works on any CPU laptop & GitHub Actions!).
"""

import json
import os
import sys
import time
from pathlib import Path
import httpx

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

try:
    import truststore
    truststore.inject_into_ssl()
except Exception:
    pass

ACESTEP_HOST = "https://ace-music-ace-step-v1-5.hf.space"


def _extract_audio_urls(obj) -> list[str]:
    """Recursively extracts Gradio file URLs from a Gradio SSE complete payload."""
    urls = []
    if isinstance(obj, dict):
        u = obj.get("url")
        p = obj.get("path")
        if isinstance(u, str) and (u.startswith("http") or u.startswith("/")):
            if any(ext in u.lower() for ext in (".wav", ".mp3", ".flac", ".ogg", ".m4a")):
                urls.append(u if u.startswith("http") else f"{ACESTEP_HOST}{u}")
        elif isinstance(p, str) and any(ext in p.lower() for ext in (".wav", ".mp3", ".flac")):
            urls.append(f"{ACESTEP_HOST}/gradio_api/file={p}")
        for v in obj.values():
            urls.extend(_extract_audio_urls(v))
    elif isinstance(obj, list):
        for it in obj:
            urls.extend(_extract_audio_urls(it))
    return list(dict.fromkeys(urls))


def generate_acestep_song(
    style_prompt: str,
    lyrics: str,
    out_audio_path: Path,
    bpm: int = 122,
    duration_sec: int = 120,
    vocal_lang: str = "id",
    audio_format: str = "wav",
    hf_token: str | None = None,
) -> Path:
    """
    Generates a full vocal Koplo song on official `ACE-Step/Ace-Step-v1.5` (XL Turbo + 1.7B LM)
    and downloads the generated audio file to `out_audio_path`.
    """
    out_audio_path.parent.mkdir(parents=True, exist_ok=True)
    headers = {}
    tok = hf_token or os.environ.get("HF_TOKEN", "").strip()
    if not tok:
        for cand in (
            Path(__file__).resolve().parent.parent / "hf_token.txt",
            Path.home() / ".cache" / "huggingface" / "token",
        ):
            if cand.exists():
                t = cand.read_text(encoding="utf-8").strip()
                if t:
                    tok = t
                    break
    if tok:
        headers["Authorization"] = f"Bearer {tok}"

    t0 = time.time()
    with httpx.Client(headers=headers, timeout=httpx.Timeout(300.0, connect=30.0), follow_redirects=True) as client:
        info_r = client.get(f"{ACESTEP_HOST}/gradio_api/info")
        info_r.raise_for_status()
        info = info_r.json()

        ep = info["named_endpoints"]["/generation_wrapper"]
        params_meta = ep["parameters"]
        data = []
        for p in params_meta:
            d = p.get("parameter_default")
            pt = (p.get("type") or {}).get("type", "")
            comp = (p.get("component") or "").lower()
            if d is None and (pt == "string" or comp in ("textbox", "code", "dropdown")):
                d = ""
            data.append(d)

        # Validate vocal_lang choice if dropdown enum is declared
        lang_enum = (params_meta[9].get("type") or {}).get("enum") or []
        chosen_lang = vocal_lang if (not lang_enum or vocal_lang in lang_enum) else "unknown"

        # Validate audio_format choice
        fmt_enum = (params_meta[30].get("type") or {}).get("enum") or []
        chosen_fmt = audio_format if (not fmt_enum or audio_format in fmt_enum) else data[30]

        # Set core song parameters cleanly
        data[0] = "acestep-v15-xl-turbo"
        data[1] = "custom"
        data[4] = style_prompt
        data[5] = lyrics
        data[6] = int(bpm)
        data[9] = chosen_lang
        data[10] = 8          # XL Turbo optimal 8 steps
        data[12] = True       # Random Seed
        data[15] = int(duration_sec)
        data[16] = 1          # batch_size = 1 (fast & saves ZeroGPU quota)
        data[30] = chosen_fmt
        data[32] = True       # Thinking (5Hz LM planner for musical structure!)

        print(f"  🎹 Mengirim request ke ACE-Step 1.5 XL Turbo ({duration_sec}s, {bpm} BPM, lang={chosen_lang}, fmt={chosen_fmt})...", flush=True)
        call_r = client.post(f"{ACESTEP_HOST}/gradio_api/call/generation_wrapper", json={"data": data})
        if call_r.status_code != 200:
            raise RuntimeError(f"ACE-Step call error {call_r.status_code}: {call_r.text[:400]}")
        event_id = call_r.json().get("event_id")
        if not event_id:
            raise RuntimeError(f"Event ID tidak ditemukan: {call_r.text[:300]}")
        print(f"  ⏳ Antrean ZeroGPU A10G dimulai (event_id={event_id[:12]}...)...", flush=True)

        # Stream SSE events until `complete` or `error`
        cur_event = None
        final_payload = None
        err_msg = None
        with client.stream("GET", f"{ACESTEP_HOST}/gradio_api/call/generation_wrapper/{event_id}") as stream:
            for line in stream.iter_lines():
                if not line:
                    continue
                if line.startswith("event:"):
                    cur_event = line.split(":", 1)[1].strip()
                elif line.startswith("data:"):
                    raw_d = line.split(":", 1)[1].strip()
                    if cur_event == "complete":
                        final_payload = json.loads(raw_d)
                        break
                    elif cur_event == "error":
                        err_msg = raw_d
                        break
                    elif cur_event == "heartbeat":
                        pass

        if err_msg:
            raise RuntimeError(f"ACE-Step ZeroGPU error: {err_msg[:500]}")
        if final_payload is None:
            raise RuntimeError("ACE-Step stream selesai tanpa payload audio!")

        audio_urls = _extract_audio_urls(final_payload)
        if not audio_urls:
            raise RuntimeError(f"URL audio tidak ditemukan di output ACE-Step: {str(final_payload)[:500]}")

        audio_url = audio_urls[0]
        print(f"  ⬇️ Mengunduh audio asli ({audio_url.split('/')[-1][:50]})...", flush=True)
        dl = client.get(audio_url)
        dl.raise_for_status()
        out_audio_path.write_bytes(dl.content)

    sz_mb = out_audio_path.stat().st_size / (1024 * 1024)
    print(f"  ✅ Lagu ACE-Step 1.5 selesai dalam {time.time()-t0:.1f}s: {out_audio_path.name} ({sz_mb:.2f} MB)", flush=True)
    return out_audio_path
