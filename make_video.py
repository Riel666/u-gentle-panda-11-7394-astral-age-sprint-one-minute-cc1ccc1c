#!/usr/bin/env python3
"""Make the Astral Age pilot video (60 s, vertical 1080x1920).

Assembles the eight original scenes in assets/ (scene-01.webp ..
scene-08.webp, generated for this entry with a generative image model)
into one vertical video: slow Ken Burns zooms, crossfades, an opening
title and a closing card, plus an original ambient soundtrack
synthesised from sine pads and bell chimes (no borrowed music).

Run:  python3 make_video.py
Writes: video.mp4 (H.264 + AAC, 30-90 s, vertical), audio.wav
Requires ffmpeg on PATH. Only the standard library + numpy are used.
"""
import math
import os
import subprocess
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ASSETS = os.path.join(HERE, "assets")
SCENES = [os.path.join(ASSETS, f"scene-{i:02d}.webp") for i in range(1, 9)]
SCENE_LEN = 8.0      # seconds per scene
FADE = 0.8           # crossfade seconds
FPS = 30
W, H = 1080, 1920
TOTAL = (len(SCENES) - 1) * (SCENE_LEN - FADE) + SCENE_LEN - FADE  # 57.6 s
TITLE_FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf"


def synth_audio(path: str, duration: float) -> None:
    """Original ambient soundtrack: slow chord pads + bell chimes."""
    sr = 44100
    n = int(sr * duration)
    t = np.arange(n, dtype=np.float64) / sr
    out = np.zeros(n, dtype=np.float64)
    # Four dreamy chords, one per ~quarter of the video (Hz).
    chords = [
        [110.00, 164.81, 220.00, 246.94],   # Am9
        [87.31, 130.81, 174.61, 220.00],    # Fmaj7
        [130.81, 164.81, 196.00, 246.94],   # Cmaj7
        [98.00, 146.83, 196.00, 246.94],    # G6
    ]
    span = duration / len(chords)
    for ci, freqs in enumerate(chords):
        start = ci * span
        # 3 s crossfade in/out around each chord's span.
        env = np.clip((t - start) / 3.0, 0, 1) * np.clip(
            (start + span - t) / 3.0, 0, 1)
        for f in freqs:
            out += 0.05 * env * np.sin(2 * math.pi * f * t)
            out += 0.025 * env * np.sin(2 * math.pi * 2 * f * t)
            out += 0.012 * env * np.sin(2 * math.pi * 3 * f * t)
    # Bell chimes on an A pentatonic, one every ~3 s.
    scale = [440.00, 523.25, 587.33, 659.25, 783.99, 880.00, 1046.50]
    for k, onset in enumerate(np.arange(2.0, duration - 2.0, 3.1)):
        f = scale[k % len(scale)]
        decay = np.exp(-(t - onset) / 1.4) * (t >= onset)
        out += 0.10 * decay * np.sin(2 * math.pi * f * t)
        out += 0.04 * decay * np.sin(2 * math.pi * 2.76 * f * t)
    # Barely-there shimmer so the track never sits silent.
    out += 0.008 * np.sin(2 * math.pi * 0.07 * t) * np.random.default_rng(7).normal(0, 1, n)
    peak = np.max(np.abs(out))
    out = (out / peak * 0.5).astype(np.float32)
    stereo = np.stack([out, out], axis=1)
    import wave
    with wave.open(path, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes((stereo * 32767).astype(np.int16).tobytes())
    print(f"wrote {path} ({duration:.1f}s)")


def build_video() -> str:
    """Assemble the scenes with ffmpeg: zoompan + xfade + titles."""
    for s in SCENES:
        assert os.path.exists(s), f"missing scene: {s}"
    inputs = []
    for s in SCENES:
        # One still frame per scene: zoompan's d=240 then makes exactly
        # 240 frames (8 s at 30 fps). (-loop would feed the still again
        # and again, each copy re-expanding to 240 frames.)
        inputs += ["-i", s]
    # One zoompan per scene, alternating zoom-in / zoom-out.
    filters = []
    for i in range(len(SCENES)):
        frames = int(SCENE_LEN * FPS)
        if i % 2 == 0:
            z = f"1+0.10*on/{frames - 1}"
        else:
            z = f"1.10-0.10*on/{frames - 1}"
        filters.append(
            f"[{i}:v]scale=1188:2112,zoompan=z='{z}':x='iw/2-(iw/zoom/2)'"
            f":y='ih/2-(ih/zoom/2)':d={frames}:s={W}x{H}:fps={FPS}[v{i}]")
    # Chain the crossfades; scene i starts at i*(SCENE_LEN-FADE).
    cur = "v0"
    for i in range(1, len(SCENES)):
        offset = i * (SCENE_LEN - FADE) - FADE
        filters.append(
            f"[{cur}][v{i}]xfade=transition=fade:duration={FADE}"
            f":offset={offset:.2f}[x{i}]")
        cur = f"x{i}"
    # Opening title (scene 1) and closing card (scene 8).
    end_start = (len(SCENES) - 1) * (SCENE_LEN - FADE)
    filters.append(
        f"[{cur}]drawtext=fontfile={TITLE_FONT}:text='ASTRAL AGE'"
        f":fontsize=96:fontcolor=white:borderw=2:bordercolor=black@0.6"
        f":box=1:boxcolor=black@0.35:boxborderw=24"
        f":x=(w-text_w)/2:y=h*0.42:enable='between(t,1,6.5)'[t1]")
    filters.append(
        f"[t1]drawtext=fontfile={TITLE_FONT}:text='ASTRAL AGE'"
        f":fontsize=96:fontcolor=white:borderw=2:bordercolor=black@0.6"
        f":box=1:boxcolor=black@0.35:boxborderw=24"
        f":x=(w-text_w)/2:y=h*0.42:enable='between(t,{end_start + 1:.1f},{TOTAL - 0.6:.1f})'"
        f",drawtext=fontfile={TITLE_FONT}:text='the stars remember'"
        f":fontsize=44:fontcolor=white:borderw=1:bordercolor=black@0.6"
        f":x=(w-text_w)/2:y=h*0.42+130:enable='between(t,{end_start + 1:.1f},{TOTAL - 0.6:.1f})'[vout]")
    cmd = ["ffmpeg", "-v", "error", "-y", *inputs,
           "-filter_complex", ";".join(filters),
           "-map", "[vout]", "-an",
           "-c:v", "libx264", "-crf", "24", "-preset", "veryfast",
           "-pix_fmt", "yuv420p", "-r", str(FPS),
           os.path.join(HERE, "video-noaudio.mp4")]
    print("rendering video track ...")
    subprocess.run(cmd, check=True)
    audio = os.path.join(HERE, "audio.wav")
    synth_audio(audio, TOTAL)
    cmd = ["ffmpeg", "-v", "error", "-y",
           "-i", os.path.join(HERE, "video-noaudio.mp4"),
           "-i", audio,
           "-c:v", "copy", "-c:a", "aac", "-b:a", "128k",
           "-t", str(TOTAL),
           "-shortest", os.path.join(HERE, "video.mp4")]
    subprocess.run(cmd, check=True)
    os.remove(os.path.join(HERE, "video-noaudio.mp4"))
    out = os.path.join(HERE, "video.mp4")
    print(f"wrote {out}")
    return out


if __name__ == "__main__":
    build_video()
    sys.exit(0)
