"""
Studio Koplo Beats - Ultra-Fast Live Audio-Reactive 1080p Album Video & High-CTR Thumbnail Renderer
- Fetches atmospheric Indonesian / Javanese night & cultural visuals from Wikimedia Commons (WMF-compliant UA)
- Renders razor-sharp 1920x1080 Studio Album Deck cards (Vinyl art + NOW PLAYING + Active Tracklist) via Playwright
- Composites C-speed FFmpeg live bass-reactive frequency bar equalizer + glowing album progress bar ->
  renders 50-minute 1080p live audio-reactive album in ~4-5 minutes on CPU!
- Generates ultra-bold High-CTR 1280x720 Album Cover Thumbnail (`Anton-Regular.ttf` + `paint-order: stroke fill`).
"""

import base64
import html
import io
import json
import os
import platform
import shutil
import subprocess
import sys
import time
from pathlib import Path

import httpx
from PIL import Image, ImageEnhance, ImageFilter

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

try:
    import truststore
    truststore.inject_into_ssl()
except Exception:
    pass

PROJECT_ROOT = Path(__file__).resolve().parent.parent
FONT_PATH = PROJECT_ROOT / "assets" / "fonts" / "Anton-Regular.ttf"

WMF_UA = {
    "User-Agent": "StudioKoploBeatsApp/1.0 (https://github.com/cetaufik11; cetaufik11@users.noreply.github.com)"
}

FALLBACK_QUERIES = [
    "Yogyakarta night street",
    "Prambanan temple sunset",
    "Kraton Yogyakarta pendopo",
    "Borobudur sunrise mist",
    "Gamelan Java bronze",
    "Mount Merapi Java sunrise",
    "Wayang kulit Java",
    "Surakarta palace Java",
    "Batik tulis Yogyakarta",
    "Rice field Java sunset",
]

PALETTES = {
    "gold_crimson": {"accent": "#ffe066", "accent2": "#ff5a2a", "badge_bg": "linear-gradient(90deg,#c91810,#7d0c08)", "tint": (18, 9, 14)},
    "neon_emerald": {"accent": "#6effc8", "accent2": "#ffd447", "badge_bg": "linear-gradient(90deg,#0c8a62,#064f38)", "tint": (6, 18, 16)},
    "amber_violet": {"accent": "#ffcf5c", "accent2": "#d14dff", "badge_bg": "linear-gradient(90deg,#7a1ba8,#3b0a5e)", "tint": (18, 8, 26)},
    "royal_gold": {"accent": "#ffe27a", "accent2": "#e89223", "badge_bg": "linear-gradient(90deg,#b86910,#6e3904)", "tint": (20, 12, 6)},
}


def fmt_mmss(sec: float) -> str:
    s = max(0, int(round(sec)))
    m, s = divmod(s, 60)
    h, m = divmod(m, 60)
    return f"{h}:{m:02d}:{s:02d}" if h > 0 else f"{m:02d}:{s:02d}"


def _font_b64() -> str:
    if FONT_PATH.exists():
        return base64.b64encode(FONT_PATH.read_bytes()).decode("ascii")
    alt = Path(r"C:\Users\DELL\dalem_jawa_factory\assets\fonts\Anton-Regular.ttf")
    if alt.exists():
        return base64.b64encode(alt.read_bytes()).decode("ascii")
    return ""


def _search_wikimedia_photo(query: str, used_urls: set[str], client: httpx.Client) -> tuple[str, bytes] | None:
    params = {
        "action": "query",
        "format": "json",
        "generator": "search",
        "gsrnamespace": "6",
        "gsrsearch": query,
        "gsrlimit": "8",
        "prop": "imageinfo",
        "iiprop": "url|size|mime",
        "iiurlwidth": "1920",
    }
    r = client.get("https://commons.wikimedia.org/w/api.php", params=params)
    if r.status_code != 200:
        return None
    pages = (r.json().get("query") or {}).get("pages") or {}
    cands = []
    for p in pages.values():
        title = p.get("title", "")
        ii = (p.get("imageinfo") or [{}])[0]
        mime = ii.get("mime", "")
        w = int(ii.get("width") or 0)
        h = int(ii.get("height") or 0)
        url = ii.get("thumburl") or ii.get("url") or ""
        if not url or url in used_urls or mime not in ("image/jpeg", "image/png"):
            continue
        if w < 700 or h < 450 or w < h * 0.9:
            continue
        bad = ("map", "diagram", "logo", "flag", "coat_of_arms", "stamp", "flower", "gumitir")
        if any(b in title.lower() for b in bad):
            continue
        cands.append((w * h, title, url))
    cands.sort(reverse=True)
    for _, title, url in cands[:4]:
        try:
            ir = client.get(url)
            if ir.status_code == 200 and len(ir.content) > 25_000:
                used_urls.add(url)
                return title, ir.content
        except Exception:
            pass
    return None


def _grade_club_backdrop(im: Image.Image, target_w: int = 1920, target_h: int = 1080) -> Image.Image:
    ir = im.width / max(1, im.height)
    tr = target_w / target_h
    if ir > tr:
        nh = target_h
        nw = int(round(nh * ir))
    else:
        nw = target_w
        nh = int(round(nw / ir))
    im = im.resize((nw, nh), Image.Resampling.LANCZOS)
    x0 = (nw - target_w) // 2
    y0 = (nh - target_h) // 2
    im = im.crop((x0, y0, x0 + target_w, y0 + target_h))
    im = ImageEnhance.Contrast(im).enhance(1.16)
    im = ImageEnhance.Color(im).enhance(1.18)
    im = ImageEnhance.Brightness(im).enhance(0.62)
    return im


def fetch_album_backdrops(tracks: list[dict], out_dir: Path) -> list[Path]:
    """
    Prepares distinct 1920x1080 Sound Horeg / Subwoofer / Festival Stage backdrops for every track.
    Uses bundled custom Sound Horeg artworks in `assets/stage_bg/` (with subtle color/mirror variations
    across tracks so every chapter switches cleanly), falling back to Wikimedia only if missing.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    stage_dir = PROJECT_ROOT / "assets" / "stage_bg"
    stage_files = sorted(list(stage_dir.glob("*.jpg")) + list(stage_dir.glob("*.png")))
    saved = []

    if stage_files:
        for i, _ in enumerate(tracks):
            p = out_dir / f"bg_{i+1:02d}.jpg"
            src = stage_files[i % len(stage_files)]
            im = Image.open(src).convert("RGB")
            cycle = i // len(stage_files)
            if cycle % 2 == 1:
                im = im.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
            im = _grade_club_backdrop(im)
            # Subtle warm/cool hue variety on higher cycles so 10-track albums stay visually fresh
            if cycle >= 2:
                r, g, b = im.split()
                im = Image.merge("RGB", (r, g, ImageEnhance.Brightness(b).enhance(1.25)))
            im.save(p, "JPEG", quality=92)
            saved.append(p)
        print(f"  🔥 Sound Horeg Stage Backdrops siap ({len(saved)} track dari {len(stage_files)} master art)", flush=True)
        return saved

    used_urls = set()
    with httpx.Client(headers=WMF_UA, follow_redirects=True, timeout=25) as client:
        for i, tr in enumerate(tracks):
            p = out_dir / f"bg_{i+1:02d}.jpg"
            q = tr.get("stock_query") or FALLBACK_QUERIES[i % len(FALLBACK_QUERIES)]
            got = None
            for cand_q in (q, FALLBACK_QUERIES[(i * 2) % len(FALLBACK_QUERIES)]):
                try:
                    got = _search_wikimedia_photo(cand_q, used_urls, client)
                    if got:
                        break
                except Exception:
                    pass
            if got:
                title, raw = got
                im = Image.open(io.BytesIO(raw)).convert("RGB")
                _grade_club_backdrop(im).save(p, "JPEG", quality=90)
                print(f"  🌃 Backdrop Track {i+1:02d} ({q}): {title[:48]}", flush=True)
            else:
                Image.new("RGB", (1920, 1080), (16, 10, 18)).save(p, "JPEG", quality=90)
            saved.append(p)
    return saved


def _build_deck_html(album: dict, tracks: list[dict], chapters: list[dict], active_idx: int, bg_b64: str, sub_b64: str, font_b64: str) -> str:
    pal = PALETTES.get(album.get("palette", "gold_crimson"), PALETTES["gold_crimson"])
    cur_tr = tracks[active_idx]
    acc = pal["accent"]
    acc2 = pal["accent2"]

    # Paginated Tracklist: cleanly shows 8 tracks per page (supports 16-track 1-hour full albums with zero overflow!)
    page_size = 8
    page_idx = active_idx // page_size
    start_i = page_idx * page_size
    end_i = min(len(tracks), start_i + page_size)
    total_pages = max(1, (len(tracks) + page_size - 1) // page_size)
    page_badge = f"{len(tracks)} TRACKS · P{page_idx+1}/{total_pages}" if total_pages > 1 else f"{len(tracks)} TRACKS"

    rows = []
    for i in range(start_i, end_i):
        tr = tracks[i]
        ch = chapters[i] if i < len(chapters) else {"start_sec": i * 230}
        is_act = (i == active_idx)
        sub_txt = tr.get("subtitle") or f"{tr.get('bpm', 122)} BPM"
        rows.append(
            f'<div class="tl-row {"active" if is_act else ""}">'
            f'  <div class="tl-num">{"▶" if is_act else f"{i+1:02d}"}</div>'
            f'  <div class="tl-info"><div class="tl-t">{html.escape(tr.get("title", f"Track {i+1}"))}</div>'
            f'  <div class="tl-s">{html.escape(sub_txt)}</div></div>'
            f'  <div class="tl-time">{fmt_mmss(ch["start_sec"])}</div>'
            f'</div>'
        )
    rows_html = "\n".join(rows)

    return f"""<!DOCTYPE html>
<html><head><meta charset="utf-8"><style>
  @font-face {{ font-family:'KoploAnton'; src:url(data:font/ttf;base64,{font_b64}) format('truetype'); font-display:block; }}
  * {{ box-sizing:border-box; margin:0; padding:0; }}
  body {{ width:1920px; height:1080px; overflow:hidden; font-family:'Segoe UI',Arial,sans-serif; color:#fff; background:#09060a; }}
  #bg {{ position:absolute; inset:0; background:url(data:image/jpeg;base64,{bg_b64}) center/cover no-repeat; filter:brightness(0.75) saturate(1.15); }}
  #scrim {{
    position:absolute; inset:0;
    background:
      radial-gradient(circle at 22% 36%, rgba(255,190,60,0.22), transparent 52%),
      radial-gradient(circle at 80% 75%, rgba(255,60,40,0.18), transparent 55%),
      linear-gradient(105deg, rgba(8,5,10,0.92) 0%, rgba(12,7,14,0.72) 55%, rgba(8,5,10,0.92) 100%);
  }}
  #left {{ position:absolute; left:76px; top:72px; width:1045px; }}
  .brand-row {{ display:flex; align-items:center; gap:16px; margin-bottom:32px; }}
  .brand-pill {{
    background:{pal["badge_bg"]}; border:2.5px solid {acc}; border-radius:999px;
    padding:10px 26px; font-size:22px; font-weight:900; letter-spacing:2.8px; color:#fff9e6;
    box-shadow:0 0 28px rgba(255,195,70,0.38); text-transform:uppercase;
  }}
  .live-tag {{
    background:rgba(16,12,20,0.82); border:2px solid rgba(255,224,102,0.55); border-radius:999px;
    padding:9px 20px; font-size:19px; font-weight:800; letter-spacing:1.8px; color:{acc};
  }}
  .hero-row {{ display:flex; align-items:center; gap:38px; margin-bottom:36px; }}
  .vinyl {{
    width:276px; height:276px; border-radius:50%; flex-shrink:0; position:relative;
    background:
      radial-gradient(circle, #1a120a 0 28%, {acc} 28.5% 30%, #111 30.5% 42%, #1d1d1d 42.5% 43.5%, #0e0e0e 44% 58%, #1c1c1c 58.5% 59.5%, #0a0a0a 60% 95%, {acc} 96% 100%);
    box-shadow:0 22px 60px rgba(0,0,0,0.9), 0 0 42px rgba(255,210,80,0.30);
    display:flex; align-items:center; justify-content:center;
  }}
  .vinyl-art {{
    width:206px; height:206px; border-radius:50%;
    background:url(data:image/jpeg;base64,{sub_b64}) center/cover no-repeat;
    border:5px solid {acc}; box-shadow:inset 0 0 22px rgba(0,0,0,0.75), 0 0 32px rgba(255,190,60,0.45);
    display:flex; align-items:center; justify-content:center;
  }}
  .vinyl-hole {{ width:0; height:0; display:none; }}
  .now-lbl {{ font-size:21px; font-weight:900; letter-spacing:3.2px; color:{acc}; text-transform:uppercase; margin-bottom:8px; }}
  .track-title {{
    font-family:'KoploAnton',Impact,sans-serif; font-size:74px; line-height:0.98; letter-spacing:1px;
    text-transform:uppercase; color:#ffffff; -webkit-text-stroke:6px #000; paint-order:stroke fill;
    text-shadow:0 10px 26px rgba(0,0,0,0.9);
  }}
  .track-sub {{
    margin-top:14px; display:inline-flex; align-items:center; gap:14px;
    background:rgba(255,224,102,0.12); border-left:5px solid {acc}; border-radius:8px;
    padding:9px 20px; font-size:24px; font-weight:800; color:#fff2cf; letter-spacing:1px;
  }}
  .album-name {{ margin-top:12px; font-size:23px; font-weight:700; color:#d8cbb8; }}
  /* Glass Audio Visualizer Window: exact coordinates x=76..1116, y=678..922 -> FFmpeg overlays live showfreqs inside! */
  #viz-frame {{
    position:absolute; left:76px; top:678px; width:1040px; height:244px; border-radius:22px;
    background:linear-gradient(180deg, rgba(16,10,18,0.82), rgba(8,5,10,0.92));
    border:3px solid rgba(255,224,102,0.62);
    box-shadow:0 20px 55px rgba(0,0,0,0.82), inset 0 0 38px rgba(255,190,60,0.10);
  }}
  .viz-hdr {{
    position:absolute; left:24px; top:14px; font-size:16px; font-weight:900; letter-spacing:2.5px;
    color:rgba(255,224,102,0.78); text-transform:uppercase;
  }}
  #prog-rail {{
    position:absolute; left:76px; top:948px; width:1040px; height:12px; border-radius:999px;
    background:rgba(255,255,255,0.16);
  }}
  #foot-note {{
    position:absolute; left:76px; top:978px; width:1040px; display:flex; justify-content:space-between;
    font-size:20px; font-weight:700; color:rgba(255,240,210,0.76); letter-spacing:0.8px;
  }}

  /* Right Glass Tracklist Panel */
  #right {{
    position:absolute; right:74px; top:72px; width:668px; height:936px; border-radius:26px;
    background:linear-gradient(165deg, rgba(20,12,24,0.88), rgba(10,6,12,0.94));
    border:3px solid rgba(255,224,102,0.58); padding:28px 26px;
    box-shadow:0 24px 66px rgba(0,0,0,0.85);
    display:flex; flex-direction:column;
  }}
  .tl-hdr {{
    display:flex; justify-content:space-between; align-items:center;
    padding-bottom:16px; margin-bottom:14px; border-bottom:2px solid rgba(255,224,102,0.32);
  }}
  .tl-hdr-title {{ font-family:'KoploAnton',Impact,sans-serif; font-size:38px; letter-spacing:1.8px; color:{acc}; }}
  .tl-hdr-cnt {{ font-size:19px; font-weight:900; color:#fff2cf; background:rgba(255,224,102,0.16); padding:6px 14px; border-radius:999px; }}
  .tl-list {{ display:flex; flex-direction:column; gap:10px; }}
  .tl-row {{
    display:flex; align-items:center; gap:16px; padding:12px 16px; border-radius:14px;
    background:rgba(255,255,255,0.04); border:1.5px solid rgba(255,255,255,0.08);
  }}
  .tl-row.active {{
    background:linear-gradient(90deg, rgba(215,48,24,0.68), rgba(255,190,60,0.28));
    border:2px solid {acc}; box-shadow:0 0 24px rgba(255,190,60,0.28);
  }}
  .tl-num {{
    width:42px; height:42px; border-radius:50%; flex-shrink:0;
    background:rgba(255,224,102,0.16); color:{acc}; font-weight:900; font-size:20px;
    display:flex; align-items:center; justify-content:center;
  }}
  .tl-row.active .tl-num {{ background:{acc}; color:#140a04; }}
  .tl-info {{ flex:1; min-width:0; }}
  .tl-t {{ font-size:22px; font-weight:800; color:#fff; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }}
  .tl-s {{ font-size:15px; font-weight:700; color:#d4c6b2; margin-top:2px; }}
  .tl-time {{ font-family:'KoploAnton',Impact,sans-serif; font-size:24px; color:{acc}; letter-spacing:1px; }}
</style></head>
<body>
  <div id="bg"></div>
  <div id="scrim"></div>
  <div id="left">
    <div class="brand-row">
      <div class="brand-pill">STUDIO KOPLO BEATS</div>
      <div class="live-tag">● CEK SOUND · 48kHz FULL BASS GLERRR</div>
    </div>
    <div class="hero-row">
      <div class="vinyl"><div class="vinyl-art"><div class="vinyl-hole"></div></div></div>
      <div>
        <div class="now-lbl">NOW PLAYING · TRACK {active_idx+1:02d}/{len(tracks):02d}</div>
        <div class="track-title">{html.escape(cur_tr.get("title", "DJ Sound Horeg"))}</div>
        <div class="track-sub">🔊 {html.escape(cur_tr.get("subtitle", f"{cur_tr.get('bpm',128)} BPM · FULL BASS GLERRR"))}</div>
        <div class="album-name">{html.escape(album.get("album_title", "DJ Cek Sound Horeg Full Bass"))}</div>
      </div>
    </div>
  </div>
  <div id="viz-frame"><div class="viz-hdr">LIVE SUB-BASS SPECTRUM · CEK SOUND HOREG</div></div>
  <div id="prog-rail"></div>
  <div id="foot-note">
    <span>🔊 Tes Pakai Subwoofer / Audio Mobil / Headset Bass!</span>
    <span>Subscribe @StudioKoploBeats</span>
  </div>
  <div id="right">
    <div class="tl-hdr">
      <div class="tl-hdr-title">ALBUM TRACKLIST</div>
      <div class="tl-hdr-cnt">{page_badge}</div>
    </div>
    <div class="tl-list">{rows_html}</div>
  </div>
</body></html>"""


def render_deck_cards_and_thumbnail(
    album: dict,
    tracks: list[dict],
    chapters: list[dict],
    bg_paths: list[Path],
    out_dir: Path,
    thumb_jpg: Path,
    software_gl: bool = False,
    max_decks: int | None = None,
) -> list[Path]:
    """Renders 1920x1080 Studio Deck PNG for each track + 1280x720 High-CTR Viral Album Cover Thumbnail."""
    from playwright.sync_api import sync_playwright

    out_dir.mkdir(parents=True, exist_ok=True)
    font_b64 = _font_b64()
    pal = PALETTES.get(album.get("palette", "gold_crimson"), PALETTES["gold_crimson"])
    b_args = ["--disable-dev-shm-usage"] if (platform.system().lower() == "windows" and not software_gl) else [
        "--no-sandbox", "--disable-setuid-sandbox", "--disable-dev-shm-usage"
    ]

    sub_cone_path = PROJECT_ROOT / "assets" / "stage_bg" / "stage_02_neon_sub_cone.jpg"
    sub_b64 = (
        base64.b64encode(sub_cone_path.read_bytes()).decode("ascii")
        if sub_cone_path.exists()
        else base64.b64encode(bg_paths[0].read_bytes()).decode("ascii")
    )

    deck_count = min(len(tracks), max_decks) if max_decks else len(tracks)
    deck_pngs = []
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=b_args)
        page = browser.new_page(viewport={"width": 1920, "height": 1080}, device_scale_factor=1)
        for i in range(deck_count):
            bg_b64 = base64.b64encode(bg_paths[i % len(bg_paths)].read_bytes()).decode("ascii")
            html_str = _build_deck_html(album, tracks, chapters, i, bg_b64, sub_b64, font_b64)
            page.set_content(html_str, wait_until="load")
            page.evaluate("""async () => {
                await document.fonts.ready;
                const el = document.querySelector('.track-title');
                if (el) {
                    let sz = 74;
                    while (el.scrollHeight > 165 && sz > 44) {
                        sz -= 3;
                        el.style.fontSize = sz + 'px';
                    }
                }
            }""")
            out_p = out_dir / f"deck_{i+1:02d}.png"
            page.screenshot(path=str(out_p), type="png")
            deck_pngs.append(out_p)

        # Render High-CTR 1280x720 Album Cover Thumbnail (Ultra-Bold Anton + Glowing Vinyl + Neon Bass Bars!)
        t_page = browser.new_page(viewport={"width": 1280, "height": 720}, device_scale_factor=1)
        hero_bg = base64.b64encode(bg_paths[0].read_bytes()).decode("ascii")
        bars = "".join(
            f'<div class="eb" style="height:{h}px"></div>'
            for h in (44, 78, 118, 152, 96, 168, 134, 86, 146, 110, 68, 128, 92, 54)
        )
        t_html = f"""<!DOCTYPE html>
<html><head><meta charset="utf-8"><style>
  @font-face {{ font-family:'KoploAnton'; src:url(data:font/ttf;base64,{font_b64}) format('truetype'); font-display:block; }}
  * {{ box-sizing:border-box; margin:0; padding:0; }}
  body {{ width:1280px; height:720px; overflow:hidden; font-family:'Segoe UI',Arial,sans-serif; background:#09050a; }}
  #bg {{ position:absolute; inset:0; background:url(data:image/jpeg;base64,{hero_bg}) center/cover no-repeat; filter:contrast(1.18) saturate(1.28) brightness(1.08); }}
  #grad {{
    position:absolute; inset:0;
    background:
      radial-gradient(circle at 78% 48%, rgba(255,195,55,0.34), transparent 44%),
      linear-gradient(95deg, rgba(6,4,8,0.95) 0%, rgba(12,6,12,0.80) 56%, rgba(10,6,12,0.35) 100%);
  }}
  #left {{ position:absolute; left:52px; top:56px; bottom:56px; width:765px; z-index:10; display:flex; flex-direction:column; justify-content:center; align-items:flex-start; }}
  .kicker {{
    display:inline-block; background:{pal["badge_bg"]}; border:3px solid {pal["accent"]}; border-radius:10px;
    padding:10px 28px; font-size:29px; font-weight:900; letter-spacing:3px; color:#fff9e6; text-transform:uppercase;
    box-shadow:0 10px 28px rgba(0,0,0,0.7); margin-bottom:22px;
  }}
  .t1, .t2 {{
    font-family:'KoploAnton',Impact,sans-serif; font-size:138px; line-height:0.95; letter-spacing:1.5px;
    text-transform:uppercase; -webkit-text-stroke:12px #000; paint-order:stroke fill;
    text-shadow:0 14px 28px rgba(0,0,0,0.95);
  }}
  .t1 {{ color:#ffffff; }}
  .t2 {{ color:{pal["accent"]}; }}
  .sub-pill {{
    margin-top:28px; display:inline-flex; align-items:center; gap:14px;
    background:rgba(14,8,12,0.92); border:3.5px solid {pal["accent"]}; border-radius:14px;
    padding:14px 28px; font-size:33px; font-weight:900; color:#fff7db; letter-spacing:1.5px; text-transform:uppercase;
    box-shadow:0 12px 30px rgba(0,0,0,0.85);
  }}
  .brand-foot {{
    margin-top:26px; font-size:22px; font-weight:900; letter-spacing:3.2px;
    color:rgba(255,224,102,0.88); text-transform:uppercase; text-shadow:0 4px 12px rgba(0,0,0,0.95);
  }}
  #vinyl-box {{
    position:absolute; right:40px; top:76px; width:436px; height:436px; border-radius:50%;
    background:
      conic-gradient(from 40deg, rgba(255,255,255,0.08) 0deg, transparent 45deg, rgba(255,224,102,0.14) 110deg, transparent 170deg, rgba(255,255,255,0.08) 220deg, transparent 290deg, rgba(255,224,102,0.12) 340deg),
      radial-gradient(circle, #18100a 0 29%, {pal["accent"]} 29.5% 31.2%, #101010 31.6% 45%, #262626 45.5% 46.5%, #0d0d0d 47% 66%, #242424 66.5% 67.5%, #090909 68% 95%, {pal["accent"]} 95.8% 100%);
    box-shadow:0 24px 66px rgba(0,0,0,0.92), 0 0 70px rgba(255,205,70,0.52);
    display:flex; align-items:center; justify-content:center;
  }}
  .v-art {{
    width:356px; height:356px; border-radius:50%;
    background:url(data:image/jpeg;base64,{sub_b64}) center/cover no-repeat;
    border:7px solid {pal["accent"]}; box-shadow:inset 0 0 28px rgba(0,0,0,0.65), 0 0 42px rgba(255,190,50,0.55);
    display:flex; align-items:center; justify-content:center;
  }}
  .v-hole {{ width:0; height:0; display:none; }}
  #eq-strip {{
    position:absolute; right:66px; bottom:38px; display:flex; align-items:flex-end; gap:10px; z-index:12;
  }}
  .eb {{
    width:18px; border-radius:999px;
    background:linear-gradient(180deg, #fff5b8, {pal["accent"]}, {pal["accent2"]});
    box-shadow:0 0 18px rgba(255,205,70,0.75);
  }}
</style></head>
<body>
  <div id="bg"></div>
  <div id="grad"></div>
  <div id="left">
    <div class="kicker">{html.escape(album.get("thumb_kicker", "CEK SOUND HOREG"))}</div>
    <div class="t1">{html.escape(album.get("thumb_main_1", "DJ SLOW BASS"))}</div>
    <div class="t2">{html.escape(album.get("thumb_main_2", "FULL GLERRR 2026"))}</div>
    <div class="sub-pill">🔊 {html.escape(album.get("thumb_badge", "TES SUBWOOFER NONSTOP"))}</div>
    <div class="brand-foot">● STUDIO KOPLO BEATS · CEK SOUND 48kHz</div>
  </div>
  <div id="vinyl-box"><div class="v-art"><div class="v-hole"></div></div></div>
  <div id="eq-strip">{bars}</div>
</body></html>"""
        t_page.set_content(t_html, wait_until="load")
        t_page.evaluate("""async () => {
            await document.fonts.ready;
            for (const sel of ['.t1', '.t2']) {
                const el = document.querySelector(sel);
                if (!el) continue;
                el.style.whiteSpace = 'nowrap';
                let sz = 136;
                while (el.scrollWidth > 760 && sz > 72) {
                    sz -= 4;
                    el.style.fontSize = sz + 'px';
                }
            }
        }""")
        t_page.screenshot(path=str(thumb_jpg), type="jpeg", quality=93)
        browser.close()

    print(f"  🖼️ Deck cards ({len(deck_pngs)}) & Thumbnail ({thumb_jpg.name}) siap!", flush=True)
    return deck_pngs


def _create_led_eq_mask(out_png: Path, width: int = 996, height: int = 188) -> Path:
    """Create a crisp RGBA dark-glass LED brick grid overlay so showfreqs renders as glowing studio LED bars."""
    from PIL import ImageDraw

    img = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    bar_pitch = 22
    gap_w = 6
    # Vertical gaps between LED columns
    for x in range(0, width, bar_pitch):
        draw.rectangle([x, 0, min(width, x + gap_w - 1), height], fill=(10, 6, 12, 245))
    # Horizontal LED brick dividers
    for y in range(0, height, 10):
        draw.rectangle([0, y, width, min(height, y + 2)], fill=(10, 6, 12, 225))
    img.save(out_png, "PNG")
    return out_png


def _extract_circular_vinyl_from_deck(deck_png: Path, out_png: Path, cx: int = 214, cy: int = 290, radius: int = 100) -> Path:
    """Extract the exact circular vinyl artwork from the rendered deck PNG with smooth alpha edge for rotation."""
    from PIL import ImageDraw

    deck = Image.open(deck_png).convert("RGBA")
    size = radius * 2
    crop = deck.crop((cx - radius, cy - radius, cx + radius, cy + radius))
    mask = Image.new("L", (size, size), 0)
    draw = ImageDraw.Draw(mask)
    draw.ellipse([2, 2, size - 3, size - 3], fill=255)
    mask = mask.filter(ImageFilter.GaussianBlur(radius=1))
    crop.putalpha(mask)
    crop.save(out_png, "PNG")
    return out_png


def render_koplo_album_video(
    deck_pngs: list[Path],
    chapters: list[dict],
    master_audio: Path,
    total_dur: float,
    out_mp4: Path,
    fps: int = 24,
    ass_path: Path | None = None,
):
    """
    Bulletproof OOM-Immune Multi-Hour 1080p Studio Renderer:
      1. Renders each track chapter independently (~180 MB RAM max) at smooth 24fps with:
         - Glowing Segmented LED Frequency Equalizer Bars (not flat solid yellow blob!)
         - Smoothly Rotating Subwoofer/Vinyl Center Disc
         - Continuous Glowing Album Progress Bar
         - Optional Synced Karaoke Lyrics Overlay (ASS) for Cover Videos
      2. Stream-copies (`-c:v copy`) all rendered video segments with the seamless master audio in ~4 seconds!
    """
    t0 = time.time()
    work_dir = out_mp4.parent
    segs_dir = work_dir / f"_vsegs_{os.getpid()}"
    segs_dir.mkdir(parents=True, exist_ok=True)
    led_mask_png = _create_led_eq_mask(segs_dir / "_led_mask.png", 996, 188)

    print(f"  🎬 Merender {len(deck_pngs)} segmen 1080p ({total_dur/60:.2f} menit @ {fps} fps, LED Spectrum + Spinning Vinyl)...", flush=True)
    seg_files = []
    err_log = segs_dir / "_ffmpeg_err.log"

    for i, png in enumerate(deck_pngs):
        st = float(chapters[i]["start_sec"])
        en = float(chapters[i + 1]["start_sec"]) if i + 1 < len(chapters) else float(total_dur)
        seg_d = max(0.5, en - st)
        seg_mp4 = segs_dir / f"seg_{i+1:03d}.mp4"
        seg_wav = segs_dir / f"seg_{i+1:03d}.wav"
        vinyl_png = _extract_circular_vinyl_from_deck(png, segs_dir / f"_vinyl_{i+1:03d}.png")

        # 1. Slice clean zero-offset PCM WAV for this exact segment
        subprocess.run(
            [
                "ffmpeg", "-nostdin", "-y",
                "-ss", f"{st:.3f}", "-t", f"{seg_d:.3f}", "-i", str(master_audio),
                "-ar", "48000", "-ac", "2", str(seg_wav),
            ],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True,
        )

        # 2. Composite glowing segmented LED EQ bars + rotating vinyl disc + glowing progress bar
        fc = (
            f"[0:v]split=2[deck0][mask0];"
            f"[deck0]format=yuv420p,loop=loop=-1:size=1:start=0,fps={fps},trim=duration={seg_d:.3f},setpts=PTS-STARTPTS[vbase];"
            f"[mask0]crop=76:20:0:944,format=yuv420p,loop=loop=-1:size=1:start=0,fps={fps},trim=duration={seg_d:.3f},setpts=PTS-STARTPTS[vmask];"
            f"[2:v]format=rgba,loop=loop=-1:size=1:start=0,fps={fps},trim=duration={seg_d:.3f},setpts=PTS-STARTPTS[ledgrid];"
            f"[3:v]format=rgba,loop=loop=-1:size=1:start=0,fps={fps},trim=duration={seg_d:.3f},setpts=PTS-STARTPTS,"
            f"rotate=a='t*0.72':c=none[vdisc];"
            f"[1:a]aformat=channel_layouts=stereo,apad,"
            f"showfreqs=s=96x188:mode=bar:fscale=log:ascale=log:win_size=2048:averaging=3:colors=0xFFE46B|0xFF5A2A,"
            f"fps={fps},trim=duration={seg_d:.3f},setpts=PTS-STARTPTS,"
            f"scale=996:188:flags=neighbor,format=rgba,colorkey=0x000000:0.06:0.06,split=2[sp_raw][sp_glow_in];"
            f"[sp_glow_in]boxblur=6:1,colorchannelmixer=aa=0.45[sp_glow];"
            f"[sp_raw][ledgrid]overlay=0:0:shortest=1[sp_led];"
            f"color=c=0xFFE066:s=1040x12:r={fps}:d={seg_d:.3f},format=rgba[pbar];"
            f"[vbase][vdisc]overlay=x=114:y=190:shortest=1[v0];"
            f"[v0][sp_glow]overlay=x=98:y=718:shortest=1[v1a];"
            f"[v1a][sp_led]overlay=x=98:y=718:shortest=1[v1];"
            f"[v1][pbar]overlay=x='76 - 1040 + 1040*(({st:.3f}+t)/{max(1.0, total_dur):.3f})':y=948:shortest=1[v2];"
            f"[v2][vmask]overlay=x=0:y=944:shortest=1,format=yuv420p[vout]"
        )

        cmd = [
            "ffmpeg", "-nostdin", "-y",
            "-i", str(png),
            "-i", str(seg_wav),
            "-i", str(led_mask_png),
            "-i", str(vinyl_png),
            "-filter_complex", fc,
            "-map", "[vout]", "-an",
            "-t", f"{seg_d:.3f}",
            "-c:v", "libx264", "-profile:v", "main", "-level:v", "4.0",
            "-preset", "superfast", "-crf", "23",
            "-r", str(fps), "-pix_fmt", "yuv420p",
            str(seg_mp4),
        ]
        ts = time.time()
        with err_log.open("w", encoding="utf-8") as ef:
            rc = subprocess.call(cmd, stdout=subprocess.DEVNULL, stderr=ef)
        try:
            seg_wav.unlink(missing_ok=True)
            vinyl_png.unlink(missing_ok=True)
        except OSError:
            pass
        if rc != 0:
            err_tail = err_log.read_text(encoding="utf-8", errors="replace")[-1500:]
            raise RuntimeError(f"FFmpeg segmen {i+1} error:\n{err_tail}")
        seg_files.append(seg_mp4)
        print(f"    ✓ Segmen {i+1:02d}/{len(deck_pngs)} ({seg_d:.1f}s) selesai dalam {time.time()-ts:.1f}s", flush=True)

    # Lossless stream-copy concat of all video segments + single continuous master audio (or burn synced ASS lyrics if provided)
    concat_txt = segs_dir / "_vsegs_concat.txt"
    concat_lines = [f"file '{p.resolve().as_posix()}'" for p in seg_files]
    concat_txt.write_text("\n".join(concat_lines) + "\n", encoding="utf-8")

    if ass_path and ass_path.exists():
        # Copy ASS next to concat_txt so relative filename works cross-platform on Windows & Linux
        local_ass = segs_dir / "lyrics.ass"
        shutil.copy2(ass_path, local_ass)
        mux_cmd = [
            "ffmpeg", "-nostdin", "-y",
            "-f", "concat", "-safe", "0", "-i", str(concat_txt.name),
            "-i", str(master_audio.resolve()),
            "-vf", f"ass={local_ass.name}",
            "-map", "0:v", "-map", "1:a",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "22", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-ar", "48000", "-ac", "2", "-b:a", "192k",
            "-shortest", "-movflags", "+faststart",
            str(out_mp4.resolve()),
        ]
        with err_log.open("w", encoding="utf-8") as ef:
            rc = subprocess.call(mux_cmd, cwd=str(segs_dir), stdout=subprocess.DEVNULL, stderr=ef)
    else:
        mux_cmd = [
            "ffmpeg", "-nostdin", "-y",
            "-f", "concat", "-safe", "0", "-i", str(concat_txt),
            "-i", str(master_audio),
            "-map", "0:v", "-map", "1:a",
            "-c:v", "copy",
            "-c:a", "aac", "-ar", "48000", "-ac", "2", "-b:a", "192k",
            "-shortest", "-movflags", "+faststart",
            str(out_mp4),
        ]
        with err_log.open("w", encoding="utf-8") as ef:
            rc = subprocess.call(mux_cmd, stdout=subprocess.DEVNULL, stderr=ef)
    if rc != 0:
        err_tail = err_log.read_text(encoding="utf-8", errors="replace")[-1500:]
        raise RuntimeError(f"FFmpeg final mux error:\n{err_tail}")

    shutil.rmtree(segs_dir, ignore_errors=True)

    sz_mb = out_mp4.stat().st_size / (1024 * 1024)
    print(f"  ✅ Render 1080p selesai dalam {time.time()-t0:.1f}s: {out_mp4.name} ({sz_mb:.2f} MB)", flush=True)


def render_koplo_short_video(
    track: dict,
    album: dict,
    audio_path: Path,
    start_sec: float,
    clip_sec: float,
    hook_line_1: str,
    hook_line_2: str,
    bg_path: Path,
    out_mp4: Path,
    fps: int = 24,
    software_gl: bool = True,
    badge_text: str | None = None,
    cta_text: str | None = None,
) -> Path:
    """
    Renders a punchy 1080x1920 9:16 Vertical YouTube Short featuring:
      - Sound Horeg / Neon Subwoofer full-bleed background + circular subwoofer vinyl disc
      - Ultra-bold Anton hook headline safely framed inside YouTube Shorts UI safe zone
      - Huge 24fps LIVE bass-reactive frequency spectrum visualizer (`showfreqs`) synced to the hardest bass drop!
    """
    from playwright.sync_api import sync_playwright

    t0 = time.time()
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    tmp_dir = out_mp4.parent / f"_short_{os.getpid()}_{int(time.time()*1000)%10000}"
    tmp_dir.mkdir(parents=True, exist_ok=True)

    font_b64 = _font_b64()
    pal = PALETTES.get(album.get("palette", "gold_crimson"), PALETTES["gold_crimson"])
    acc = pal["accent"]
    acc2 = pal["accent2"]

    sub_cone_path = PROJECT_ROOT / "assets" / "stage_bg" / "stage_02_neon_sub_cone.jpg"
    sub_b64 = base64.b64encode((sub_cone_path if sub_cone_path.exists() else bg_path).read_bytes()).decode("ascii")
    bg_b64 = base64.b64encode(bg_path.read_bytes()).decode("ascii")

    short_html = f"""<!DOCTYPE html>
<html><head><meta charset="utf-8"><style>
  @font-face {{ font-family:'KoploAnton'; src:url(data:font/ttf;base64,{font_b64}) format('truetype'); font-display:block; }}
  * {{ box-sizing:border-box; margin:0; padding:0; }}
  body {{ width:1080px; height:1920px; overflow:hidden; font-family:'Segoe UI',Arial,sans-serif; color:#fff; background:#07040a; }}
  #bg {{ position:absolute; inset:0; background:url(data:image/jpeg;base64,{bg_b64}) center/cover no-repeat; filter:brightness(0.68) contrast(1.18) saturate(1.25); }}
  #scrim {{
    position:absolute; inset:0;
    background:
      radial-gradient(circle at 50% 37%, rgba(255,195,55,0.28), transparent 46%),
      linear-gradient(180deg, rgba(6,4,10,0.92) 0%, rgba(10,5,12,0.52) 38%, rgba(8,4,10,0.88) 78%, rgba(4,2,6,0.97) 100%);
  }}
  #top-box {{
    position:absolute; left:54px; right:54px; top:112px; text-align:center;
    display:flex; flex-direction:column; align-items:center;
  }}
  .top-pill {{
    background:{pal["badge_bg"]}; border:3px solid {acc}; border-radius:999px;
    padding:12px 30px; font-size:24px; font-weight:900; letter-spacing:2.4px; color:#fff9e6;
    box-shadow:0 0 30px rgba(255,195,70,0.45); text-transform:uppercase; margin-bottom:24px;
  }}
  .h1, .h2 {{
    font-family:'KoploAnton',Impact,sans-serif; font-size:108px; line-height:0.98; letter-spacing:1.5px;
    text-transform:uppercase; -webkit-text-stroke:10px #000; paint-order:stroke fill;
    text-shadow:0 12px 26px rgba(0,0,0,0.95); white-space:nowrap;
  }}
  .h1 {{ color:#ffffff; }}
  .h2 {{ color:{acc}; margin-top:4px; }}
  #disc-wrap {{
    position:absolute; left:50%; top:462px; transform:translateX(-50%);
    width:440px; height:440px; border-radius:50%;
    background:
      conic-gradient(from 40deg, rgba(255,255,255,0.08) 0deg, transparent 45deg, rgba(255,224,102,0.16) 110deg, transparent 170deg, rgba(255,255,255,0.08) 220deg, transparent 290deg, rgba(255,224,102,0.14) 340deg),
      radial-gradient(circle, #18100a 0 28%, {acc} 28.5% 30.5%, #101010 31% 45%, #242424 45.5% 46.5%, #0d0d0d 47% 66%, #242424 66.5% 67.5%, #090909 68% 95%, {acc} 96% 100%);
    box-shadow:0 26px 70px rgba(0,0,0,0.94), 0 0 76px rgba(255,205,70,0.52);
    display:flex; align-items:center; justify-content:center;
  }}
  .disc-art {{
    width:352px; height:352px; border-radius:50%;
    background:url(data:image/jpeg;base64,{sub_b64}) center/cover no-repeat;
    border:7px solid {acc}; box-shadow:inset 0 0 28px rgba(0,0,0,0.68), 0 0 42px rgba(255,190,50,0.52);
  }}
  #track-pill {{
    position:absolute; left:64px; right:64px; top:930px; text-align:center;
    background:rgba(14,8,16,0.88); border:2.5px solid rgba(255,224,102,0.62); border-radius:16px;
    padding:14px 26px; font-size:28px; font-weight:900; color:#fff4d4; letter-spacing:1px;
    white-space:nowrap; overflow:hidden; text-overflow:ellipsis;
  }}
  /* Huge 9:16 Live Bass Visualizer Frame: x=58..1022, y=1022..1358 -> FFmpeg overlays showfreqs at x=82, y=1086 (916x244)! */
  #viz-frame {{
    position:absolute; left:58px; top:1022px; width:964px; height:336px; border-radius:26px;
    background:linear-gradient(180deg, rgba(16,10,20,0.88), rgba(8,5,10,0.95));
    border:3.5px solid rgba(255,224,102,0.72);
    box-shadow:0 22px 58px rgba(0,0,0,0.88), inset 0 0 42px rgba(255,190,60,0.14);
  }}
  .viz-hdr {{
    position:absolute; left:28px; top:18px; right:28px; display:flex; justify-content:space-between;
    font-size:19px; font-weight:900; letter-spacing:2.2px; color:rgba(255,224,102,0.86); text-transform:uppercase;
  }}
  #cta-box {{
    position:absolute; left:58px; right:58px; top:1392px;
    background:linear-gradient(90deg, #c91810, #e07b00); border:3.5px solid {acc}; border-radius:18px;
    padding:18px 24px; text-align:center; font-size:27px; font-weight:900; color:#fff;
    letter-spacing:1.2px; text-transform:uppercase; box-shadow:0 14px 36px rgba(0,0,0,0.85);
  }}
  #sub-cta {{
    position:absolute; left:58px; right:58px; top:1486px; text-align:center;
    font-size:22px; font-weight:800; color:rgba(255,240,205,0.86); letter-spacing:1px;
  }}
</style></head>
<body>
  <div id="bg"></div>
  <div id="scrim"></div>
  <div id="top-box">
    <div class="top-pill">{html.escape(badge_text or "🔊 STUDIO KOPLO BEATS · 48kHz FULL BASS")}</div>
    <div class="h1">{html.escape(hook_line_1)}</div>
    <div class="h2">{html.escape(hook_line_2)}</div>
  </div>
  <div id="disc-wrap"><div class="disc-art"></div></div>
  <div id="track-pill">▶ {html.escape(track.get("title", "DJ Koplo Full Bass"))} · {int(track.get("bpm", 128))} BPM</div>
  <div id="viz-frame">
    <div class="viz-hdr">
      <span>● LIVE SUB-BASS SPECTRUM</span>
      <span>PAKE HEADSET / SUBWOOFER</span>
    </div>
  </div>
  <div id="cta-box">{html.escape(cta_text or "🎧 FULL ALBUM 1 JAM · KLIK PROFIL CHANNEL!")}</div>
  <div id="sub-cta">🔔 SUBSCRIBE &amp; KOMEN REQUEST LAGU BERIKUTNYA!</div>
</body></html>"""

    short_png = tmp_dir / "short_deck.png"
    b_args = ["--disable-dev-shm-usage"] if (platform.system().lower() == "windows" and not software_gl) else [
        "--no-sandbox", "--disable-setuid-sandbox", "--disable-dev-shm-usage"
    ]
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=b_args)
        page = browser.new_page(viewport={"width": 1080, "height": 1920}, device_scale_factor=1)
        page.set_content(short_html, wait_until="load")
        page.evaluate("""async () => {
            await document.fonts.ready;
            for (const sel of ['.h1', '.h2']) {
                const el = document.querySelector(sel);
                if (!el) continue;
                let sz = 108;
                while (el.scrollWidth > 960 && sz > 58) {
                    sz -= 4;
                    el.style.fontSize = sz + 'px';
                }
            }
        }""")
        page.screenshot(path=str(short_png), type="png")
        browser.close()

    # Slice exact peak bass-drop PCM WAV with clean micro-fades
    clip_wav = tmp_dir / "clip.wav"
    fade_out_st = max(0.5, clip_sec - 0.8)
    subprocess.run(
        [
            "ffmpeg", "-nostdin", "-y",
            "-ss", f"{start_sec:.3f}", "-t", f"{clip_sec:.3f}", "-i", str(audio_path),
            "-af", f"afade=t=in:st=0:d=0.25,afade=t=out:st={fade_out_st:.3f}:d=0.8",
            "-ar", "48000", "-ac", "2", str(clip_wav),
        ],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True,
    )

    fc = (
        f"[0:v]format=yuv420p,loop=loop=-1:size=1:start=0,fps={fps},trim=duration={clip_sec:.3f},setpts=PTS-STARTPTS[vbase];"
        f"[1:a]aformat=channel_layouts=stereo,apad,"
        f"showfreqs=s=229x244:mode=bar:fscale=log:ascale=log:win_size=1024:averaging=2:colors=0xFFE066|0xFF5A2A,"
        f"fps={fps},trim=duration={clip_sec:.3f},setpts=PTS-STARTPTS,"
        f"scale=916:244:flags=neighbor,format=rgba,colorkey=0x000000:0.06:0.06,colorchannelmixer=aa=0.98[spec];"
        f"[vbase][spec]overlay=x=82:y=1086:shortest=1,format=yuv420p[vout]"
    )
    err_log = tmp_dir / "_short_err.log"
    cmd = [
        "ffmpeg", "-nostdin", "-y",
        "-i", str(short_png),
        "-i", str(clip_wav),
        "-filter_complex", fc,
        "-map", "[vout]", "-map", "1:a",
        "-t", f"{clip_sec:.3f}",
        "-c:v", "libx264", "-profile:v", "main", "-level:v", "4.0",
        "-preset", "superfast", "-tune", "stillimage", "-crf", "22",
        "-r", str(fps), "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-ar", "48000", "-ac", "2", "-b:a", "192k",
        "-movflags", "+faststart",
        str(out_mp4),
    ]
    with err_log.open("w", encoding="utf-8") as ef:
        rc = subprocess.call(cmd, stdout=subprocess.DEVNULL, stderr=ef)
    if rc != 0:
        err_tail = err_log.read_text(encoding="utf-8", errors="replace")[-1500:]
        shutil.rmtree(tmp_dir, ignore_errors=True)
        raise RuntimeError(f"FFmpeg Short render error:\n{err_tail}")

    shutil.rmtree(tmp_dir, ignore_errors=True)
    sz_mb = out_mp4.stat().st_size / (1024 * 1024)
    print(f"  📱 Short 9:16 selesai dalam {time.time()-t0:.1f}s: {out_mp4.name} ({clip_sec:.0f}s @ {start_sec:.0f}s, {sz_mb:.2f} MB)", flush=True)
    return out_mp4
