"""Run from dist/studio with FFmpeg (libass, libx264) and Noto Sans installed."""

import csv
import subprocess
import wave
import math
import textwrap
from pathlib import Path

FPS = 24
tempo = 1.095
rows = list(csv.reader(open("../../media/story.tsv"), delimiter="\t"))
# Camera offsets in the 1920 px render of each application state.
views = [
    (0, 0),
    (230, 545),
    (288, 406),
    (268, 433),
    (245, 434),
    (245, 434),
    (570, 880),
    (210, 360),
    (300, 445),
    (248, 378),
    (519, 785),
    (348, 813),
    (1210, 1550),
    (615, 890),
    (500, 1015),
    (245, 370),
    (521, 850),
    (282, 380),
    (275, 388),
    (236, 336),
    (1200, 1318),
    (706, 808),
    (1396, 1580),
    (0, 0),
    (0, 0),
]
head = """[Script Info]
ScriptType: v4.00+
PlayResX: 1920
PlayResY: 1080
WrapStyle: 2
ScaledBorderAndShadow: yes
[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: t,Noto Sans,48,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,0,0,7,0,0,0,1
[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""


def tc(t):
    m, s = divmod(round(t * 100), 6000)
    return f"0:{m:02}:{s // 100:02}.{s % 100:02}"


def srt(t):
    m, s = divmod(round(t * 1000), 60000)
    return f"00:{m:02}:{s // 1000:02},{s % 1000:03}"


def run(*a):
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", *a], check=True)


def lines(t, n):
    return r"\N".join(
        textwrap.wrap(t, n, break_long_words=False, break_on_hyphens=False)
    )


def split(t):
    return min(
        [(t[:i], t[i + 1 :]) for i, c in enumerate(t) if c == " "],
        key=lambda p: abs(len(p[0]) - len(p[1])) - (16 if p[0][-1] in ".,?!" else 0),
    )


elapsed = 0
subs = []
aud = []
vid = []
for i, (stem, title, hook, narration) in enumerate(rows):
    wav = f"voice{i:02}.wav"
    with wave.open(wav) as audio:
        spoken = audio.getnframes() / audio.getframerate() / tempo
    frames = math.ceil((spoken + (0.9 if i in (0, 24) else 0.55)) * FPS)
    duration = frames / FPS
    print(i, stem, round(elapsed, 2), round(duration, 2), flush=True)
    cues = []

    def label(
        t, x, y, size, color="FFFFFF", bold=0, start=0, end=duration, anchor=7, fade=0
    ):
        tags = rf"{{\an{anchor}\pos({x},{y})\fs{size}\b{bold}\c&H{color}&\fad({fade},{fade})}}"
        cues.append(f"Dialogue: 0,{tc(start)},{tc(end)},t,,0,0,0,,{tags}{t}\n")

    label("ПРАКТИКА   /   SPACE 2026", 56, 60, 35, "A5F9D9", 1)
    label(
        f"{i + 1:02}   /   {len(rows) - 1}"
        if i != 24
        else "Онлайн Гимназия №1   /   Кейс",
        56,
        815,
        32,
        "D6E4DC",
    )
    label(
        lines(title, 16), 52, 225, 78 if len(title) < 14 else 65, "A5F9D9", 1, fade=165
    )
    label(
        lines(hook, 24 if i == 24 else 21),
        55,
        400 if i == 24 else 447,
        46 if i == 24 else 54,
        "FFFFFF",
        1,
        fade=165,
    )
    label(
        "Учебный пример. Ожидание сокращено."
        if i != 24
        else "Синтез речи — Piper, голос Denis",
        56,
        868,
        30,
        "D6E4DC",
    )
    a, b = split(narration)
    half = 0.20 + spoken * len(a) / (len(a) + len(b))
    for txt, start, end in [(a, 0, half), (b, half, duration)]:
        label(lines(txt, 62), 960, 998, 48, start=start, end=end, anchor=5)
        subs.append(
            f"{len(subs) + 1}\n{srt(elapsed + start)} --> {srt(elapsed + end)}\n{txt}\n\n"
        )
    Path("titles.ass").write_text(head + "".join(cues))
    y0, y1 = views[i]
    if stem == "cover":
        vf = "scale=1360:-1,crop=1230:920:65:10"
    else:
        vf = f"format=yuv444p,crop=1040:778:748:'{y0}+({y1 - y0})*(1-cos(PI*clip((t/{duration}-.18)/.62,0,1)))/2',scale=1230:920:flags=lanczos"
    vf += ",pad=1920:1080:690:0:color=0x17392f,ass=titles.ass,format=yuv420p"
    if i == 0:
        vf += ",fade=t=in:d=0.35"
    if i == len(rows) - 1:
        vf += f",fade=t=out:st={duration - 0.48}:d=0.47"
    run(
        "-i",
        stem + ".png",
        "-vf",
        f"loop=loop=-1:size=1:start=0,setpts=N/({FPS}*TB),fps={FPS}," + vf,
        "-frames:v",
        str(frames),
        "-c:v",
        "libx264",
        "-threads",
        "5",
        "-preset",
        "veryfast",
        "-crf",
        "16",
        f"cut{i:02}.mp4",
    )
    run(
        "-i",
        wav,
        "-af",
        f"atempo={tempo},aresample=48000,adelay=200,apad,atrim=end_sample={frames * 2000}",
        f"line{i:02}.wav",
    )
    aud.append(f"file 'line{i:02}.wav'\n")
    vid.append(f"file 'cut{i:02}.mp4'\n")
    elapsed += duration
assert elapsed < 180
Path("../Praktika.srt").write_text("".join(subs).rstrip() + "\n")
Path("voices.txt").write_text("".join(aud))
Path("cuts.txt").write_text("".join(vid))
run(
    "-f",
    "concat",
    "-safe",
    "0",
    "-i",
    "cuts.txt",
    "-f",
    "concat",
    "-safe",
    "0",
    "-i",
    "voices.txt",
    "-c:v",
    "copy",
    "-af",
    "loudnorm=I=-16:LRA=9:TP=-1.5",
    "-ar",
    "48000",
    "-c:a",
    "aac",
    "-b:a",
    "160k",
    "-movflags",
    "+faststart",
    "../Praktika.mp4",
)
print(elapsed)
