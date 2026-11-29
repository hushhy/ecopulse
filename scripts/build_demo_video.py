"""
Build a crisp, <=10 MB HD MP4 demo video of the real live EcoPulse web app
narrated with a natural Nigerian English neural voice (en-NG-AbeoNeural).
"""

from __future__ import annotations

import asyncio
import shutil
import subprocess
from pathlib import Path

import edge_tts
import imageio_ffmpeg
from PIL import Image, ImageDraw, ImageFont
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
DOCS_DIR = ROOT / "docs"
ASSETS_DIR = ROOT / "assets"
DB_PATH = ROOT / "backend" / "data" / "runtime.db"
TMP_DIR = Path("/tmp/ecopulse_demo_build")
OUT_MP4 = DOCS_DIR / "EcoPulse_Team_RDM_Demo.mp4"

VOICE = "en-NG-AbeoNeural"
FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()
CHROME_BIN = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"

SCENES: list[tuple[str, str]] = [
    (
        "01_intro",
        "Hello, we are Team R D M, and this is EcoPulse: verified green equipment loans for everyday market sellers and households.",
    ),
    (
        "02_overview",
        "Here is our clean, single-page lender workspace, synced automatically every five seconds with our live Telegram bot. Let us review Amina Okafor, a tomato seller at Mile 12 Market in Lagos.",
    ),
    (
        "03_kpis_and_ml",
        "Her live interest rate is twenty percent after verified mobile payments and recycler pickups. Clicking Loan Readiness or Waste-Saving Fit opens our two XGBoost models, trained on over four thousand four hundred real loans across eighty-one countries, explained in simple everyday English.",
    ),
    (
        "04_upgrade",
        "EcoPulse matches her to a three hundred and twenty dollar Solar Cold Box. Monthly savings of ninety-eight dollars easily cover the thirty-eight dollar loan payment while saving over seven hundred and sixty kilograms of food every year.",
    ),
    (
        "05_fake_claim",
        "To stop greenwashing, manual self-claims never unlock cheaper loans. Watch what happens when a seller sends a fake zero-waste claim. EcoPulse blocks it immediately with zero percent discount and lowers her score.",
    ),
    (
        "06_duplicate_receipt",
        "Our receipt check hashes every photo locally with zero external API keys. The first Sun King receipt is verified cleanly, but trying to resend the same receipt photo is caught and flagged immediately.",
    ),
    (
        "07_approve_payout",
        "When the lender clicks Approve and Pay Supplier, EcoPulse pays the clean equipment vendor directly so cash cannot be diverted, and notifies Amina right away on Telegram.",
    ),
    (
        "08_outro",
        "Every ten thousand dollars lent saves seventeen point eight tonnes of waste and sixty-six point two tonnes of emissions each year, with one hundred percent of fake claims blocked. Thank you from Team R D M.",
    ),
]


def load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = (
        [
            "/System/Library/Fonts/SFNS.ttf",
            "/System/Library/Fonts/HelveticaNeue.ttc",
            "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
        ]
        if bold
        else [
            "/System/Library/Fonts/SFNS.ttf",
            "/System/Library/Fonts/HelveticaNeue.ttc",
            "/System/Library/Fonts/Supplemental/Arial.ttf",
        ]
    )
    for fp in candidates:
        if Path(fp).exists():
            try:
                return ImageFont.truetype(fp, size)
            except Exception:
                pass
    return ImageFont.load_default()


def render_title_card(out_path: Path, is_outro: bool = False) -> None:
    w, h = 1280, 720
    img = Image.new("RGB", (w, h), "#141417")
    draw = ImageDraw.Draw(img)

    logo = Image.open(ASSETS_DIR / "ecopulse_logo.png").convert("RGBA").resize((76, 76), Image.Resampling.LANCZOS)
    img.paste(logo, (88, 72), logo)

    f_brand = load_font(30, bold=True)
    f_eyebrow = load_font(18, bold=True)
    f_h1 = load_font(54, bold=True)
    f_sub = load_font(25, bold=False)
    f_team = load_font(22, bold=False)
    f_stat = load_font(44, bold=True)
    f_stat_lbl = load_font(17, bold=False)

    draw.text((182, 92), "EcoPulse", fill="#FAFAFA", font=f_brand)
    draw.text((88, 188), "10ALYTICS GLOBAL HACKATHON 2026  |  FINANCE TRACK  |  UN SDG 12", fill="#34D399", font=f_eyebrow)

    if not is_outro:
        draw.text((88, 232), "Verified green equipment loans", fill="#FAFAFA", font=f_h1)
        draw.text((88, 298), "for everyday sellers and households.", fill="#FAFAFA", font=f_h1)
        draw.text((88, 386), "Live Telegram Bot (@rdm_ecopulse_bot)  +  2 ML Models  +  4-Layer Anti-Fraud", fill="#A1A1AA", font=f_sub)
        draw.line([(88, 560), (1192, 560)], fill="#27272A", width=2)
        draw.text((88, 586), "TEAM RDM", fill="#34D399", font=f_eyebrow)
        draw.text((88, 616), "Yusuf Moshood (Team Lead)  ·  Teslim Shittu  ·  Hanif Ibrahim", fill="#FAFAFA", font=f_team)
    else:
        draw.text((88, 224), "Quantified UN SDG 12 Impact", fill="#FAFAFA", font=f_h1)
        # 4 clean stat boxes
        stats = [
            ("17.8 t", "Waste saved / $10k lent"),
            ("66.2 t", "CO2e saved / $10k lent"),
            ("100%", "Fake green claims blocked"),
            ("4.0 mo", "Average equipment payback"),
        ]
        bx = 88
        for num, lbl in stats:
            draw.rounded_rectangle([(bx, 326), (bx + 258, 468)], radius=18, fill="#1F1F23", outline="#2E2E34", width=2)
            draw.text((bx + 24, 352), num, fill="#34D399", font=f_stat)
            draw.text((bx + 24, 418), lbl, fill="#D4D4D8", font=f_stat_lbl)
            bx += 282

        draw.line([(88, 540), (1192, 540)], fill="#27272A", width=2)
        draw.text((88, 568), "TEAM RDM  ·  ECOPULSE", fill="#34D399", font=f_eyebrow)
        draw.text((88, 598), "Yusuf Moshood (Team Lead)  ·  Teslim Shittu  ·  Hanif Ibrahim", fill="#FAFAFA", font=f_team)
        draw.text((920, 598), "t.me/rdm_ecopulse_bot", fill="#34D399", font=f_team)

    img.save(out_path, "PNG")


async def generate_narration() -> dict[str, tuple[Path, float]]:
    audio_dir = TMP_DIR / "audio"
    audio_dir.mkdir(parents=True, exist_ok=True)
    results: dict[str, tuple[Path, float]] = {}

    for key, text in SCENES:
        mp3_path = audio_dir / f"{key}.mp3"
        comm = edge_tts.Communicate(text, VOICE, rate="+4%")
        await comm.save(str(mp3_path))

        # Measure duration cleanly via ffmpeg stderr parse
        proc = subprocess.run([FFMPEG, "-i", str(mp3_path)], capture_output=True, text=True)
        dur = 6.0
        for line in proc.stderr.splitlines():
            if "Duration:" in line:
                t_part = line.split("Duration:")[1].split(",")[0].strip()
                hh, mm, ss = t_part.split(":")
                dur = int(hh) * 3600 + int(mm) * 60 + float(ss)
                break
        results[key] = (mp3_path, dur)
        print(f"[TTS] {key}: {dur:.2f}s ({VOICE})")
    return results


def make_still_clip(img_path: Path, audio_path: Path, dur: float, out_mp4: Path) -> None:
    cmd = [
        FFMPEG, "-y",
        "-loop", "1", "-i", str(img_path),
        "-i", str(audio_path),
        "-t", f"{dur + 0.45:.2f}",
        "-vf", "scale=1280:720:force_original_aspect_ratio=decrease,pad=1280:720:(ow-iw)/2:(oh-ih)/2:color=141417,fps=24",
        "-c:v", "libx264", "-preset", "medium", "-crf", "24", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "96k", "-ar", "44100", "-ac", "1",
        str(out_mp4),
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def make_video_clip_with_audio(raw_webm: Path, audio_path: Path, dur: float, out_mp4: Path) -> None:
    target = dur + 0.45
    # Pad last frame gracefully if raw clip is slightly shorter than narration
    cmd = [
        FFMPEG, "-y",
        "-i", str(raw_webm),
        "-i", str(audio_path),
        "-t", f"{target:.2f}",
        "-vf", f"scale=1280:720:force_original_aspect_ratio=decrease,pad=1280:720:(ow-iw)/2:(oh-ih)/2:color=F7F7F5,tpad=stop_mode=clone:stop_duration=4,fps=24",
        "-c:v", "libx264", "-preset", "medium", "-crf", "25", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "96k", "-ar", "44100", "-ac", "1",
        "-map", "0:v:0", "-map", "1:a:0",
        str(out_mp4),
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def record_live_segments(durations: dict[str, tuple[Path, float]]) -> dict[str, Path]:
    """Drive the real live EcoPulse web app in Chrome and record one clean video per scene."""
    raw_dir = TMP_DIR / "raw_video"
    raw_dir.mkdir(parents=True, exist_ok=True)
    recorded: dict[str, Path] = {}

    def record_scene(name: str, actions) -> None:
        scene_dir = raw_dir / name
        scene_dir.mkdir(parents=True, exist_ok=True)
        with sync_playwright() as p:
            browser = p.chromium.launch(executable_path=CHROME_BIN, headless=True)
            context = browser.new_context(
                viewport={"width": 1280, "height": 720},
                record_video_dir=str(scene_dir),
                record_video_size={"width": 1280, "height": 720},
            )
            page = context.new_page()
            page.goto("http://127.0.0.1:8000/", wait_until="networkidle")
            page.wait_for_timeout(400)
            amina_btn = page.locator("aside button", has_text="Amina Okafor")
            if amina_btn.count() > 0:
                amina_btn.first.click()
                page.wait_for_timeout(350)
            actions(page)
            vid_path = Path(page.video.path())
            context.close()
            browser.close()
        recorded[name] = vid_path
        print(f"[REC] {name} -> {vid_path.name}")

    # Scene 2: Overview (Amina Okafor)
    def s2(page):
        d = durations["02_overview"][1]
        page.wait_for_timeout(int(max(2.0, d * 0.45) * 1000))
        page.locator("aside button", has_text="Grace Wanjiku").click()
        page.wait_for_timeout(1600)
        page.locator("aside button", has_text="Amina Okafor").click()
        page.wait_for_timeout(int(max(2.0, d * 0.40) * 1000))

    # Scene 3: Interest Rate -> Loan Readiness -> Waste-Saving Fit
    def s3(page):
        d = durations["03_kpis_and_ml"][1]
        step_ms = int((d / 3.0) * 1000)
        page.get_by_role("button", name="Interest Rate").click()
        page.wait_for_timeout(step_ms)
        page.get_by_role("button", name="Loan Readiness").click()
        page.wait_for_timeout(step_ms)
        page.get_by_role("button", name="Waste-Saving Fit").click()
        page.wait_for_timeout(step_ms + 300)

    # Scene 4: Recommended Upgrade
    def s4(page):
        d = durations["04_upgrade"][1]
        page.wait_for_timeout(700)
        page.get_by_role("button", name="Recommended Upgrade").click()
        page.wait_for_timeout(int(d * 1000))

    # Scene 5: Fake Self-Claim Blocked
    def s5(page):
        d = durations["05_fake_claim"][1]
        page.wait_for_timeout(900)
        page.get_by_role("button", name="Quick Test").click()
        page.wait_for_timeout(1100)
        page.get_by_role("button", name="Simulate fake self-claim (Blocked)").click()
        page.wait_for_timeout(int(max(3.5, d - 1.8) * 1000))

    # Scene 6: Duplicate Receipt Photo Catch (2x click)
    def s6(page):
        d = durations["06_duplicate_receipt"][1]
        page.wait_for_timeout(800)
        page.get_by_role("button", name="Quick Test").click()
        page.wait_for_timeout(800)
        page.get_by_role("button", name="Test duplicate receipt photo (click 2×)").click()
        page.wait_for_timeout(2400)
        page.get_by_role("button", name="Quick Test").click()
        page.wait_for_timeout(800)
        page.get_by_role("button", name="Test duplicate receipt photo (click 2×)").click()
        page.wait_for_timeout(int(max(3.5, d - 4.4) * 1000))

    # Scene 7: Approve & Pay Supplier
    def s7(page):
        d = durations["07_approve_payout"][1]
        page.wait_for_timeout(1200)
        page.get_by_role("button", name="Approve & Pay Supplier").click()
        page.wait_for_timeout(int(max(3.5, d - 1.0) * 1000))

    record_scene("02_overview", s2)
    record_scene("03_kpis_and_ml", s3)
    record_scene("04_upgrade", s4)
    record_scene("05_fake_claim", s5)
    record_scene("06_duplicate_receipt", s6)
    record_scene("07_approve_payout", s7)

    return recorded


def main() -> None:
    if TMP_DIR.exists():
        shutil.rmtree(TMP_DIR)
    TMP_DIR.mkdir(parents=True, exist_ok=True)
    DOCS_DIR.mkdir(parents=True, exist_ok=True)

    # Backup live SQLite DB so demo clicks never leave test mutations behind
    db_backup = TMP_DIR / "runtime_backup.db"
    if DB_PATH.exists():
        shutil.copy2(DB_PATH, db_backup)

    try:
        print("=== 1. Generating Nigerian English narration (en-NG-AbeoNeural) ===")
        audio_map = asyncio.run(generate_narration())

        print("=== 2. Rendering intro & outro title cards ===")
        intro_png = TMP_DIR / "intro.png"
        outro_png = TMP_DIR / "outro.png"
        render_title_card(intro_png, is_outro=False)
        render_title_card(outro_png, is_outro=True)

        print("=== 3. Recording real live interactive Chrome sessions ===")
        raw_videos = record_live_segments(audio_map)

        print("=== 4. Muxing audio + video clips ===")
        clips_dir = TMP_DIR / "clips"
        clips_dir.mkdir(parents=True, exist_ok=True)
        clip_list: list[Path] = []

        for key, _ in SCENES:
            audio_path, dur = audio_map[key]
            clip_mp4 = clips_dir / f"{key}.mp4"
            if key == "01_intro":
                make_still_clip(intro_png, audio_path, dur, clip_mp4)
            elif key == "08_outro":
                make_still_clip(outro_png, audio_path, dur, clip_mp4)
            else:
                make_video_clip_with_audio(raw_videos[key], audio_path, dur, clip_mp4)
            clip_list.append(clip_mp4)

        print("=== 5. Concatenating final <=10 MB HD MP4 ===")
        concat_file = TMP_DIR / "concat.txt"
        concat_file.write_text("\n".join(f"file '{c}'" for c in clip_list) + "\n")
        subprocess.run(
            [
                FFMPEG, "-y",
                "-f", "concat", "-safe", "0", "-i", str(concat_file),
                "-c:v", "libx264", "-preset", "slow", "-crf", "26", "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-b:a", "96k", "-movflags", "+faststart",
                str(OUT_MP4),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        size_mb = OUT_MP4.stat().st_size / (1024 * 1024)
        print(f"[OK] Demo video ready: {OUT_MP4} ({size_mb:.2f} MB)")
    finally:
        if db_backup.exists():
            shutil.copy2(db_backup, DB_PATH)
            print("[OK] Restored live runtime.db cleanly")


if __name__ == "__main__":
    main()
