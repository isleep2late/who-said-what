"""Turn labeled speech into subtitles and burn them into a video."""
import os
import re
import shutil
import subprocess
import tempfile
import unicodedata

MAX_SECONDS = 6.0
# One color per speaker, as ASS &HBBGGRR (white, yellow, cyan, green, pink, orange, violet, red).
COLORS = ["FFFFFF", "4DE1FF", "FFE07A", "8CF08C", "D9A6FF", "5CB0FF", "FFA8B8", "8080FF"]


def video_info(path):
    """Return {"index", "width", "height", "duration"} of the video as displayed, or None if it has no video."""
    import av

    with av.open(path) as container:
        for stream in container.streams.video:
            if stream.disposition & av.stream.Disposition.attached_pic:  # album art in music files
                continue
            frame = next(container.decode(stream), None)
            if frame is None:
                return None
            w, h = frame.width, frame.height
            sar = stream.sample_aspect_ratio
            if sar:
                w = round(w * sar)
            if getattr(frame, "rotation", 0) % 180:  # phone videos are often stored sideways
                w, h = h, w
            return {"index": stream.index, "width": w, "height": h,
                    "duration": (container.duration or 0) / 1_000_000}
    return None


def _width(text):
    return sum(2 if unicodedata.east_asian_width(ch) in "WF" else 1 for ch in text)


def _join(words):
    return "".join(w["text"] for w in words).strip()


def _split(words, limit):
    """Halve until every piece fits, so no cue ends up with a single leftover word."""
    if len(words) < 2 or _width(_join(words)) <= limit and words[-1]["end"] - words[0]["start"] <= MAX_SECONDS:
        return [words]

    def cost(i):
        left, right = _width(_join(words[:i])), _width(_join(words[i:]))
        at_pause = words[i - 1]["text"].strip()[-1:] in tuple(",.?!;:")
        return abs(left - right) / (left + right) - (0.3 if at_pause else 0)

    cut = min(range(1, len(words)), key=cost)
    return _split(words[:cut], limit) + _split(words[cut:], limit)


def make_cues(chunks, labels, line_len=42):
    """Split chunks into subtitle cues of at most two lines. labels: {speaker: name}, or None for no names."""
    cues = []
    for c in chunks:
        prefix = labels[c["speaker"]] + ": " if labels else ""
        limit = max(line_len, 2 * line_len - _width(prefix) - 4)  # slack for uneven lines
        for g in _split(c["words"], limit):
            cues.append({"start": g[0]["start"], "end": g[-1]["end"], "prefix": prefix,
                         "speaker": c.get("speaker", 0), "lines": _two_lines(g, _width(prefix), line_len)})
    # Hold each cue a little so short replies are readable, but never overlap the next one.
    for i, cue in enumerate(cues):
        end = max(cue["end"] + 0.3, cue["start"] + 1.0)
        if i + 1 < len(cues):
            end = min(end, max(cues[i + 1]["start"], cue["start"] + 0.1))
        cue["end"] = end
    return cues


def _two_lines(words, prefix_width, line_len):
    text = _join(words)
    if prefix_width + _width(text) <= line_len or len(words) < 2:
        return [text]
    cut = min(range(1, len(words)),
              key=lambda i: max(prefix_width + _width(_join(words[:i])), _width(_join(words[i:]))))
    return [_join(words[:cut]), _join(words[cut:])]


def _stamp(seconds, unit, sep):
    total = round(seconds * unit)
    s, frac = divmod(total, unit)
    hours = f"{s // 3600:02d}" if unit == 1000 else f"{s // 3600}"
    return f"{hours}:{s // 60 % 60:02d}:{s % 60:02d}{sep}{frac:0{len(str(unit)) - 1}d}"


def write_srt(path, cues):
    with open(path, "w", encoding="utf-8") as f:
        for n, c in enumerate(cues, 1):
            text = c["prefix"] + "\n".join(c["lines"])
            f.write(f"{n}\n{_stamp(c['start'], 1000, ',')} --> {_stamp(c['end'], 1000, ',')}\n{text}\n\n")


def write_ass(path, cues, width, height):
    """Styled subtitles for burning in, sized to the video's shape."""
    play_h = 1080
    play_w = max(1, round(play_h * width / height))
    size = round(min(play_h * 0.055, play_w * 0.048))
    margin_v = round(play_h * (0.05 if width >= height else 0.12))  # clear of phone-app buttons on vertical video

    def clean(text):
        return re.sub(r"\s+", " ", text.replace("\\", "/").replace("{", "(").replace("}", ")"))

    with open(path, "w", encoding="utf-8") as f:
        f.write(f"""[Script Info]
ScriptType: v4.00+
PlayResX: {play_w}
PlayResY: {play_h}
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,Arial,{size},&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,0,0,0,0,100,100,0,0,1,{size / 16:.1f},{size / 40:.1f},2,{round(play_w * 0.04)},{round(play_w * 0.04)},{margin_v},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
""")
        for c in cues:
            text = r"\N".join(clean(line) for line in c["lines"])
            if c["prefix"]:
                color = COLORS[c["speaker"] % len(COLORS)]
                text = f"{{\\b1\\c&H{color}&}}{clean(c['prefix'])}{{\\r}}{text}"
            f.write(f"Dialogue: 0,{_stamp(c['start'], 100, '.')},{_stamp(c['end'], 100, '.')},Default,,0,0,0,,{text}\n")


def find_ffmpeg():
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except (ImportError, RuntimeError):
        exe = shutil.which("ffmpeg")
        if not exe:
            raise RuntimeError("ffmpeg is missing. Run: pip install imageio-ffmpeg")
        return exe


def burn(video, cues, out, info):
    """Write a copy of `video` to `out` (.mp4) with the subtitles drawn on the picture."""
    import av

    with av.open(video) as container:
        codecs = {s.codec_context.name for s in container.streams.audio}
    audio = ["-c:a", "copy"] if codecs <= {"aac", "mp3", "mp3float", "ac3"} else ["-c:a", "aac", "-b:a", "192k"]
    part = out + ".part"  # so a cancelled run never leaves a broken video behind
    with tempfile.TemporaryDirectory() as tmp:
        write_ass(os.path.join(tmp, "subs.ass"), cues, info["width"], info["height"])
        # Running inside tmp lets the filter use a bare file name; Windows paths are painful to escape there.
        cmd = [find_ffmpeg(), "-hide_banner", "-loglevel", "error", "-nostats", "-progress", "pipe:1", "-y",
               "-i", os.path.abspath(video), "-map", f"0:{info['index']}", "-map", "0:a",
               "-vf", "ass=subs.ass,scale=trunc(iw/2)*2:trunc(ih/2)*2,format=yuv420p",
               "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", *audio,
               "-movflags", "+faststart", "-f", "mp4", os.path.abspath(part)]
        try:
            with open(os.path.join(tmp, "errors.txt"), "w+", encoding="utf-8", errors="replace") as err:
                with subprocess.Popen(cmd, cwd=tmp, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=err,
                                      text=True) as proc:
                    for line in proc.stdout:
                        m = re.match(r"out_time_us=(\d+)", line)
                        if m and info["duration"]:
                            pct = min(100, int(m[1]) / 10_000 / info["duration"])
                            print(f"\r  Adding subtitles to the video... {pct:3.0f}%", end="", flush=True)
                print()
                if proc.returncode:
                    err.seek(0)
                    raise RuntimeError("ffmpeg failed: " + err.read().strip()[-500:])
            os.replace(part, out)
        finally:
            if os.path.exists(part):
                os.remove(part)
