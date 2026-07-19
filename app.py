import sys
import os
import time
import shutil
import argparse
import subprocess
import tempfile

import cv2
import numpy as np


def is_url(path):
    return path.startswith("http://") or path.startswith("https://")


def download_video(url, dest_dir):
    """Download a video (e.g. YouTube link) using yt-dlp, return local path."""
    try:
        subprocess.run(["yt-dlp", "--version"], capture_output=True, check=True)
    except (subprocess.CalledProcessError, FileNotFoundError):
        print("Error: yt-dlp is not installed. Install it with: pip install yt-dlp")
        sys.exit(1)

    out_template = os.path.join(dest_dir, "downloaded.%(ext)s")
    print(f"Downloading {url} ...")
    result = subprocess.run(
        [
            "yt-dlp",
            "-f", "bestvideo[height<=480][vcodec^=avc1]+bestaudio/best[height<=480][vcodec^=avc1]/best[height<=480]",
            "--merge-output-format", "mp4",
            "-o", out_template,
            url,
        ],
    )
    if result.returncode != 0:
        print("Error: yt-dlp failed to download the video.")
        sys.exit(1)

    for f in os.listdir(dest_dir):
        if f.startswith("downloaded."):
            return os.path.join(dest_dir, f)

    print("Error: downloaded file not found.")
    sys.exit(1)


def get_terminal_size(default_width=100):
    """Get terminal size, falling back to a default if unavailable."""
    size = shutil.get_terminal_size(fallback=(default_width, 40))
    return size.columns, size.lines


MATRIX_RAMP = " .:-=+*#%@"


def floyd_steinberg_dither(gray):
    """
    Apply Floyd-Steinberg dithering to a grayscale image (float32, 0-255),
    producing a pure black/white (0 or 255) result that preserves perceived
    detail via error diffusion instead of a flat threshold.
    """
    img = gray.astype(np.float32).copy()
    h, w = img.shape

    for y in range(h):
        for x in range(w):
            old_val = img[y, x]
            new_val = 255.0 if old_val >= 128 else 0.0
            img[y, x] = new_val
            error = old_val - new_val

            if x + 1 < w:
                img[y, x + 1] += error * 7 / 16
            if y + 1 < h:
                if x - 1 >= 0:
                    img[y + 1, x - 1] += error * 3 / 16
                img[y + 1, x] += error * 5 / 16
                if x + 1 < w:
                    img[y + 1, x + 1] += error * 1 / 16

    return img.astype(np.uint8)


PRESET_COLORS = {
    "green": (0, 255, 0),
    "white": (255, 255, 255),
    "amber": (255, 176, 0),
}


def parse_color(color_str):
    """
    Accepts a preset name ('green', 'white', 'amber'), a hex code
    ('#00ffcc' or '00ffcc'), or a comma-separated RGB triple ('0,255,200').
    Returns an (r, g, b) tuple.
    """
    color_str = color_str.strip()

    if color_str.lower() in PRESET_COLORS:
        return PRESET_COLORS[color_str.lower()]

    if color_str.startswith("#"):
        color_str = color_str[1:]

    if "," in color_str:
        parts = [int(p.strip()) for p in color_str.split(",")]
        if len(parts) == 3 and all(0 <= p <= 255 for p in parts):
            return tuple(parts)
        raise ValueError(f"Invalid RGB value: {color_str}")

    if len(color_str) == 6:
        try:
            r = int(color_str[0:2], 16)
            g = int(color_str[2:4], 16)
            b = int(color_str[4:6], 16)
            return (r, g, b)
        except ValueError:
            pass

    raise ValueError(
        f"Unrecognized color: '{color_str}'. "
        f"Use a preset ({', '.join(PRESET_COLORS)}), a hex code (e.g. '#00ffcc'), "
        f"or an RGB triple (e.g. '0,255,200')."
    )


def frame_to_braille(frame, out_width, dither=True, color=(255, 255, 255)):
    """
    Render using Unicode braille characters. Each character cell packs a
    2x4 grid of dots, giving much smaller/finer 'pixels' than block
    characters -- ideal for a crisp pure black/white look.
    """
    color_code = f"\x1b[38;2;{color[0]};{color[1]};{color[2]}m"

    h, w = frame.shape[:2]
    aspect = h / w
    px_width = out_width * 2
    px_height = int(px_width * aspect * 0.5)
    px_height = ((px_height + 3) // 4) * 4  # round up to a multiple of 4
    px_height = max(px_height, 4)

    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    small = cv2.resize(gray, (px_width, px_height), interpolation=cv2.INTER_AREA)

    if dither:
        small = floyd_steinberg_dither(small)
    else:
        small = np.where(small >= 128, 255, 0).astype(np.uint8)

    dots = small >= 128  

    lines = []
    for cy in range(0, px_height, 4):
        row_chars = []
        for cx in range(0, px_width, 2):
            val = 0
            if dots[cy, cx]:
                val |= 0x01
            if dots[cy + 1, cx]:
                val |= 0x02
            if dots[cy + 2, cx]:
                val |= 0x04
            if dots[cy, cx + 1]:
                val |= 0x08
            if dots[cy + 1, cx + 1]:
                val |= 0x10
            if dots[cy + 2, cx + 1]:
                val |= 0x20
            if dots[cy + 3, cx]:
                val |= 0x40
            if dots[cy + 3, cx + 1]:
                val |= 0x80
            row_chars.append(chr(0x2800 + val))
        lines.append("".join(row_chars))

    return color_code + "\n".join(lines) + "\x1b[0m"


def frame_to_bw_hd(frame, out_width, dither=True):
    """
    Pure black-and-white (no gray) high-resolution rendering using the
    half-block pixel trick. Dithering (on by default) makes gradients
    look far better than a flat threshold would.
    """
    h, w = frame.shape[:2]
    aspect = h / w
    out_height = int(out_width * aspect * 0.5)
    out_height -= out_height % 2
    out_height = max(out_height, 2)

    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    small = cv2.resize(gray, (out_width, out_height), interpolation=cv2.INTER_AREA)

    if dither:
        small = floyd_steinberg_dither(small)
    else:
        small = np.where(small >= 128, 255, 0).astype(np.uint8)

    lines = []
    for y in range(0, out_height, 2):
        row_chars = []
        top_row = small[y]
        bottom_row = small[y + 1]
        for x in range(out_width):
            t = top_row[x]
            b = bottom_row[x]
            row_chars.append(
                f"\x1b[38;2;{t};{t};{t}m\x1b[48;2;{b};{b};{b}m▀"
            )
        row_chars.append("\x1b[0m")
        lines.append("".join(row_chars))

    return "\n".join(lines)


def frame_to_grayscale_hd(frame, out_width):
    """
    High-resolution monochrome rendering using the same half-block pixel
    trick as color mode, but with grayscale intensity instead of RGB.
    Gives smooth per-pixel brightness instead of coarse ASCII character shapes.
    """
    h, w = frame.shape[:2]
    aspect = h / w
    out_height = int(out_width * aspect * 0.5)
    out_height -= out_height % 2
    out_height = max(out_height, 2)

    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    small = cv2.resize(gray, (out_width, out_height), interpolation=cv2.INTER_AREA)

    lines = []
    for y in range(0, out_height, 2):
        row_chars = []
        top_row = small[y]
        bottom_row = small[y + 1]
        for x in range(out_width):
            t = top_row[x]
            b = bottom_row[x]
            row_chars.append(
                f"\x1b[38;2;{t};{t};{t}m\x1b[48;2;{b};{b};{b}m▀"
            )
        row_chars.append("\x1b[0m")
        lines.append("".join(row_chars))

    return "\n".join(lines)


def frame_to_matrix(frame, out_width, color=(0, 255, 0)):
    """
    Convert a BGR frame into monochrome ASCII text, like an old
    dot-matrix / LED display. Brightness maps to character density.
    """
    color_code = f"\x1b[38;2;{color[0]};{color[1]};{color[2]}m"

    h, w = frame.shape[:2]
    aspect = h / w
    # Character cells are roughly twice as tall as wide, so compress rows
    out_height = int(out_width * aspect * 0.5)
    out_height = max(out_height, 2)

    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    small = cv2.resize(gray, (out_width, out_height), interpolation=cv2.INTER_AREA)

    ramp_len = len(MATRIX_RAMP) - 1
    indices = (small.astype(np.float32) / 255.0 * ramp_len).astype(np.uint8)

    lines = []
    for row in indices:
        lines.append("".join(MATRIX_RAMP[i] for i in row))

    return color_code + "\n".join(lines) + "\x1b[0m"


def frame_to_ansi(frame, out_width):
    """
    Convert a BGR frame (numpy array) into a string of ANSI-colored
    half-block characters ('▀'), which lets us pack 2 vertical pixels
    (foreground + background color) into a single terminal row of text.
    """
    h, w = frame.shape[:2]

    # Compute target height, accounting for the 2x vertical compression
    # of using half-block characters, and typical terminal char aspect ratio.
    aspect = h / w
    out_height = int(out_width * aspect * 0.5)
    out_height -= out_height % 2  # ensure even number of rows to pair up
    out_height = max(out_height, 2)

    small = cv2.resize(frame, (out_width, out_height), interpolation=cv2.INTER_AREA)
    small = cv2.cvtColor(small, cv2.COLOR_BGR2RGB)

    lines = []
    for y in range(0, out_height, 2):
        row_chars = []
        top_row = small[y]
        bottom_row = small[y + 1]
        for x in range(out_width):
            tr, tg, tb = top_row[x]
            br, bg, bb = bottom_row[x]
            # Foreground = top pixel, Background = bottom pixel, char = ▀
            row_chars.append(
                f"\x1b[38;2;{tr};{tg};{tb}m\x1b[48;2;{br};{bg};{bb}m▀"
            )
        row_chars.append("\x1b[0m")  # reset at end of row
        lines.append("".join(row_chars))

    return "\n".join(lines)


def start_audio(path):
    """Launch ffplay in the background to play just the audio track."""
    try:
        subprocess.run(["ffplay", "-version"], capture_output=True, check=True)
    except (subprocess.CalledProcessError, FileNotFoundError):
        print("Note: ffplay not found (part of ffmpeg) — playing without audio.")
        return None

    return subprocess.Popen(
        ["ffplay", "-nodisp", "-autoexit", "-loglevel", "quiet", "-vn", path],
        stdin=subprocess.DEVNULL,
    )


def play_video(path, width=None, mode="color", color=(0, 255, 0), audio=True, dither=True):
    if not os.path.exists(path):
        print(f"Error: file not found: {path}")
        sys.exit(1)

    cap = cv2.VideoCapture(path)
    if not cap.isOpened():
        print(f"Error: could not open video: {path}")
        sys.exit(1)

    fps = cap.get(cv2.CAP_PROP_FPS) or 24
    frame_delay = 1.0 / fps

    term_width, _ = get_terminal_size()
    out_width = width or (term_width - 1)

    # Hide cursor, clear screen
    print("\x1b[?25l\x1b[2J", end="")

    audio_proc = start_audio(path) if audio else None

    try:
        while True:
            start = time.time()
            ret, frame = cap.read()
            if not ret:
                break

            if mode == "mono":
                ansi_frame = frame_to_matrix(frame, out_width, color=color)
            elif mode == "gray":
                ansi_frame = frame_to_grayscale_hd(frame, out_width)
            elif mode == "bw":
                ansi_frame = frame_to_bw_hd(frame, out_width, dither=dither)
            elif mode == "braille":
                ansi_frame = frame_to_braille(frame, out_width, dither=dither, color=color)
            else:
                ansi_frame = frame_to_ansi(frame, out_width)

            # Move cursor to top-left instead of clearing (reduces flicker)
            print("\x1b[H" + ansi_frame, end="", flush=True)

            elapsed = time.time() - start
            sleep_time = frame_delay - elapsed
            if sleep_time > 0:
                time.sleep(sleep_time)
    except KeyboardInterrupt:
        pass
    finally:
        cap.release()
        if audio_proc is not None and audio_proc.poll() is None:
            audio_proc.terminate()
        # Restore cursor, reset colors
        print("\x1b[0m\x1b[?25h")


def main():
    parser = argparse.ArgumentParser(description="Play a video in the terminal.")
    parser.add_argument("video", help="Path to a video file OR a URL (e.g. YouTube link)")
    parser.add_argument(
        "--width", type=int, default=None,
        help="Output width in characters (default: terminal width)"
    )
    parser.add_argument(
        "--mode", choices=["color", "mono", "gray", "bw", "braille"], default="color",
        help="'color'=RGB, 'gray'=grayscale, 'bw'=dithered black/white blocks, 'braille'=finest pixels, 'mono'=ASCII"
    )
    parser.add_argument(
        "--color", type=str, default="green",
        help="Text color for --mode mono/braille. Preset ('green','white','amber'), "
             "hex code ('#00ffcc'), or RGB triple ('0,255,200'). Default: green"
    )
    parser.add_argument(
        "--no-audio", action="store_true",
        help="Disable audio playback (video only)"
    )
    parser.add_argument(
        "--no-dither", action="store_true",
        help="For --mode bw: use a flat threshold instead of dithering (faster, blockier)"
    )
    args = parser.parse_args()
    audio = not args.no_audio
    dither = not args.no_dither

    try:
        color_rgb = parse_color(args.color)
    except ValueError as e:
        print(f"Error: {e}")
        sys.exit(1)

    if is_url(args.video):
        with tempfile.TemporaryDirectory() as tmpdir:
            local_path = download_video(args.video, tmpdir)
            play_video(local_path, width=args.width, mode=args.mode, color=color_rgb, audio=audio, dither=dither)
    else:
        play_video(args.video, width=args.width, mode=args.mode, color=color_rgb, audio=audio, dither=dither)


if __name__ == "__main__":
    main()
