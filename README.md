# Terminal-Video-Player-Unicode-
Play local video files or YouTube/URL links directly in your terminal, with audio, in several rendering styles — from full color to fine-grained black-and-white dot matrix.


# Terminal Video Player

Play local video files or YouTube/URL links directly in your terminal, with audio, in several rendering styles — from full color to fine-grained black-and-white dot matrix.

## Requirements

```bash
pip install opencv-python numpy yt-dlp
sudo apt install ffmpeg   # provides ffplay for audio, and handles video decoding
```

A terminal with 24-bit ("true color") support is recommended. Most modern terminals qualify (Kitty, iTerm2, Windows Terminal, GNOME Terminal, etc).

## Basic Usage

```bash
# Local file
python terminal_video_player.py video.mp4

# YouTube link (downloaded automatically via yt-dlp, capped at 480p)
python terminal_video_player.py "https://youtu.be/VIDEO_ID"
```

Press `Ctrl+C` to stop playback early.

## All Options

| Flag | Options | Default | Description |
|---|---|---|---|
| `video` | file path or URL | *(required)* | Local video file, or a YouTube/URL link |
| `--width` | integer | terminal width | Output width in characters. Lower = faster, higher = more detail |
| `--mode` | `color`, `gray`, `bw`, `braille`, `mono` | `color` | Rendering style, see below |
| `--color` | preset, hex code, or RGB triple | `green` | Text color, used by `mono` and `braille` modes (see below) |
| `--no-audio` | flag | off | Disable audio playback |
| `--no-dither` | flag | off | For `bw` and `braille` modes: use a flat brightness threshold instead of dithering (faster, blockier) |

## Rendering Modes

| Mode | Pixel size | Color | Notes |
|---|---|---|---|
| `color` | block (large) | full RGB | Two vertical pixels per character cell via half-block trick. Sharpest full-color option. |
| `gray` | block (large) | grayscale | Same resolution as `color`, brightness only, no hue. |
| `bw` | block (large) | pure black/white | Every pixel is forced to black or white. Dithered by default for detail. |
| `braille` | dot (small) | pure black/white, custom color | Uses Unicode braille characters — each character cell packs a 2x4 grid of dots, giving ~8x finer detail than block modes. Best option for a crisp, small-pixel look. |
| `mono` | ASCII character | single custom color | Classic ASCII-art look using a brightness ramp (`" .:-=+*#%@"`). Coarsest mode, but a distinct retro feel. |

## Custom Colors

The `--color` flag accepts any of the following (used by `mono` and `braille` modes):

- **Presets:** `green`, `white`, `amber`
- **Hex codes:** `"#00ffff"` or `00ffff`
- **RGB triples:** `"255,120,0"`

Colors are rendered using a direct 24-bit ANSI escape code, so they display correctly regardless of your terminal's own default color scheme (e.g. a terminal with a green color theme will still show true white or any custom hex/RGB color you choose).

```bash
python terminal_video_player.py video.mp4 --mode braille --color white
python terminal_video_player.py video.mp4 --mode braille --color "#00ffff"
python terminal_video_player.py video.mp4 --mode mono --color "255,120,0"
```

## Dithering

`bw` and `braille` modes support **Floyd–Steinberg dithering**, which scatters each pixel's brightness rounding error onto neighboring pixels. This lets pure black-and-white output simulate mid-tone gradients through fine dot patterns, rather than looking flat and blotchy.

- Dithering is **on by default** for `bw` and `braille`.
- Dithering is more CPU-intensive than a flat threshold, since each pixel must be processed in sequence. If playback stutters or falls behind the audio, use `--no-dither` or reduce `--width`.

## Recommended Combos

```bash
# Fine white dots, no dithering (faster)
python terminal_video_player.py "https://youtu.be/VIDEO_ID" --mode braille --no-dither --color white

# Same, but with dithering for smoother gradients (slower)
python terminal_video_player.py "https://youtu.be/VIDEO_ID" --mode braille --color white

# Full color, high detail
python terminal_video_player.py video.mp4 --mode color --width 120

# Classic green "matrix" ASCII look
python terminal_video_player.py video.mp4 --mode mono --color green --width 80

# Play without downloading audio
python terminal_video_player.py video.mp4 --mode braille --no-audio
```

## Troubleshooting

**AV1 decode errors** — The video download step filters yt-dlp to prefer H.264 (`avc1`) streams, since AV1 support varies across ffmpeg builds. If you still hit this on a specific video, check available formats with:
```bash
yt-dlp -F "https://youtu.be/VIDEO_ID"
```

**No audio** — Confirm ffmpeg is installed (`ffplay -version`). If ffplay isn't found, the script prints a note and continues silently without audio.

**Choppy playback / audio drifts out of sync** — This is almost always the frame-rendering step falling behind the video's actual frame rate, not the audio. Reduce `--width`, or use `--no-dither` if on `bw`/`braille` mode.

**Invalid color error** — If `--color` isn't recognized, the script will print the accepted formats (preset name, hex code, or RGB triple) and exit. Double check for typos or missing quotes around hex codes.

**yt-dlp extraction errors** — YouTube periodically changes things on their end. Update with:
```bash
pip install -U yt-dlp
```
