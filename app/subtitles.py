"""Turn labeled speech into subtitles, draw them on a video, and undo that again."""
import json
import os
import re
import shutil
import subprocess
import tempfile
import unicodedata

MAX_SECONDS = 6.0
TAG = "who-said-what "  # marks videos this program made, so undo never touches anything else
SUFFIX = {"copy": "_subtitled.mp4", "lyrics": "_lyrics.mp4"}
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
                         "speaker": c.get("speaker", 0), "words": (words := _two_lines(g, _width(prefix), line_len)),
                         "lines": [_join(line) for line in words]})
    # Hold each cue a little so short replies are readable, but never overlap the next one.
    for i, cue in enumerate(cues):
        end = max(cue["end"] + 0.3, cue["start"] + 1.0)
        if i + 1 < len(cues):
            end = min(end, max(cues[i + 1]["start"], cue["start"] + 0.1))
        cue["end"] = end
    return cues


def _two_lines(words, prefix_width, line_len):
    """Return the words of each line."""
    if prefix_width + _width(_join(words)) <= line_len or len(words) < 2:
        return [words]
    cut = min(range(1, len(words)),
              key=lambda i: max(prefix_width + _width(_join(words[:i])), _width(_join(words[i:]))))
    return [words[:cut], words[cut:]]


def _sung(cue):
    """Text that fills with color word by word, in time with the singing."""
    at, out = cue["start"], []
    for line in cue["words"]:
        text = ""
        for n, w in enumerate(line):
            wait = max(0, round((w["start"] - at) * 100))
            length = max(1, round((w["end"] - max(w["start"], at)) * 100))
            text += (f"{{\\k{wait}}}" if wait else "") + f"{{\\kf{length}}}" + _clean(w["text"] if n else w["text"].lstrip())
            at += (wait + length) / 100
        out.append(text)
    return r"\N".join(out)


def _clean(text):
    return re.sub(r"\s+", " ", text.replace("\\", "/").replace("{", "(").replace("}", ")"))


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


def write_ass(path, cues, width, height, lyrics=False):
    """Styled subtitles for burning in, sized to the video's shape. lyrics: large words that light up as they are sung."""
    play_h = 1080
    play_w = max(1, round(play_h * width / height))
    size = round(min(play_h * 0.055, play_w * 0.048))
    margin_v = round(play_h * (0.05 if width >= height else 0.12))  # clear of phone-app buttons on vertical video

    align = 2  # bottom center
    sung, unsung = "FFFFFF", "FFFFFF"
    if lyrics:
        size, align = round(play_h * 0.085), 5  # big, middle of the screen
        sung, unsung = COLORS[1], "B0B0B0"

    with open(path, "w", encoding="utf-8") as f:
        f.write(f"""[Script Info]
ScriptType: v4.00+
PlayResX: {play_w}
PlayResY: {play_h}
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,Arial,{size},&H00{sung},&H00{unsung},&H00000000,&H80000000,0,0,0,0,100,100,0,0,1,{size / 16:.1f},{size / 40:.1f},{align},{round(play_w * 0.04)},{round(play_w * 0.04)},{margin_v},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
""")
        for c in cues:
            text = _sung(c) if lyrics else r"\N".join(_clean(line) for line in c["lines"])
            if c["prefix"]:
                color = COLORS[c["speaker"] % len(COLORS)]
                text = f"{{\\b1\\c&H{color}&}}{_clean(c['prefix'])}{{\\r}}{text}"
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


def _burn(video, cues, out, info, tag):
    """Write a copy of `video` to `out` (.mp4) with the subtitles drawn on the picture."""
    import av

    with av.open(video) as container:
        codecs = {s.codec_context.name for s in container.streams.audio}
    audio = ["-c:a", "copy"] if codecs <= {"aac", "mp3", "mp3float", "ac3"} else [
        # Some formats don't say how their channels are laid out, which the encoder refuses; the filter settles it.
        "-c:a", "aac", "-b:a", "192k", "-af", "aformat=channel_layouts=mono|stereo|5.1|7.1"]
    with tempfile.TemporaryDirectory() as tmp:
        lyrics = tag["kind"] == "lyrics"
        write_ass(os.path.join(tmp, "subs.ass"), cues, info["width"], info["height"], lyrics)
        source = ["-i", os.path.abspath(video)]
        if lyrics:  # no picture to draw on, so make a plain dark one as long as the song
            picture = f"color=c=0x14141F:s={info['width']}x{info['height']}:r=30:d={info['duration']:.3f}"
            source += ["-f", "lavfi", "-i", picture, "-map", "1:v", "-map", "0:a:0"]
        else:
            source += ["-map", f"0:{info['index']}", "-map", "0:a"]
        # Running inside tmp lets the filter use a bare file name; Windows paths are painful to escape there.
        cmd = [find_ffmpeg(), "-hide_banner", "-loglevel", "error", "-nostats", "-progress", "pipe:1", "-y",
               *source,
               "-vf", "ass=subs.ass,scale=trunc(iw/2)*2:trunc(ih/2)*2,format=yuv420p",
               "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", *audio,
               "-metadata", "comment=" + TAG + json.dumps(tag), "-movflags", "+faststart", "-f", "mp4", os.path.abspath(out)]
        with open(os.path.join(tmp, "errors.txt"), "w+", encoding="utf-8", errors="replace") as err:
            with subprocess.Popen(cmd, cwd=tmp, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=err,
                                  text=True) as proc:
                for line in proc.stdout:
                    m = re.match(r"out_time_us=(\d+)", line)
                    if m and info["duration"]:
                        pct = min(100, int(m[1]) / 10_000 / info["duration"])
                        print(f"\r  Making the video... {pct:3.0f}%", end="", flush=True)
            print()
            if proc.returncode:
                err.seek(0)
                raise RuntimeError("ffmpeg failed: " + err.read().strip()[-500:])


def read_tag(path):
    """Return the note this program left in a video it made, or None for any other file."""
    import av

    try:
        with av.open(path) as container:
            comment = container.metadata.get("comment", "")
        tag = json.loads(comment[len(TAG):]) if comment.startswith(TAG) else None
        # Only ever act on plain file names next to the video, whatever the note says.
        if tag and tag["kind"] in ("copy", "patch", "lyrics"):
            return {k: os.path.basename(v) for k, v in tag.items()}
    except (av.FFmpegError, ValueError, KeyError, TypeError, AttributeError):
        pass
    return None


def plan_output(video, kind):
    """Return (output path, backup path or None), raising before any slow work if it can't be done safely."""
    if read_tag(video):
        raise ValueError("this video already has subtitles from this program. "
                         "Drop it on 'Remove subtitles' first, or use the original")
    stem, ext = os.path.splitext(video)
    if kind != "patch":
        return stem + SUFFIX[kind], None
    out, backup = stem + ".mp4", stem + "_original" + ext
    if os.path.exists(backup):
        raise ValueError(f"{os.path.basename(backup)} already exists, and replacing it could lose your original")
    if os.path.exists(out) and not os.path.samefile(out, video):
        raise ValueError(f"{os.path.basename(out)} already exists and is a different video")
    return out, backup


def add_subtitles(video, cues, info, kind):
    """Returns (new video, backup or None).

    kind: "copy" makes a second, subtitled video; "patch" replaces the video and keeps the original as a backup;
    "lyrics" makes a video for an audio file.
    """
    out, backup = plan_output(video, kind)
    tag = {"kind": kind, "original": os.path.basename(video)}
    if backup:
        tag["backup"] = os.path.basename(backup)
    part = out + ".part"  # so a cancelled run never leaves a broken video behind
    try:
        _burn(video, cues, part, info, tag)
        if backup:
            os.rename(video, backup)
            try:
                os.replace(part, out)
            except OSError:
                os.rename(backup, video)
                raise
        else:
            os.replace(part, out)
    finally:
        if os.path.exists(part):
            os.remove(part)
    return out, backup


def remove_subtitles(path):
    """Undo add_subtitles. Accepts the subtitled video, or the original it was made from. Returns the original."""
    if not os.path.isfile(path):
        raise ValueError("file not found")
    tag = read_tag(path)
    if not tag:  # maybe this is the original or the backup: look for the subtitled one
        stem = os.path.splitext(path)[0]
        for other in (*(stem + end for end in SUFFIX.values()), stem.removesuffix("_original") + ".mp4"):
            other_tag = read_tag(other) if os.path.isfile(other) else None
            if other_tag and os.path.basename(path) == other_tag.get("backup", other_tag["original"]):
                path, tag = other, other_tag
                break
        else:
            raise ValueError("no subtitles added by this program were found here, so nothing was changed")
    folder = os.path.dirname(path)
    original = os.path.join(folder, tag["original"])
    if tag["kind"] in SUFFIX:
        if not os.path.isfile(original):
            raise ValueError(f"the original ({tag['original']}) is not in this folder, so {os.path.basename(path)} was kept")
        os.remove(path)
        return original
    backup = os.path.join(folder, tag["backup"])
    if not os.path.isfile(backup):
        raise ValueError(f"the original ({tag['backup']}) is not in this folder, so nothing was changed")
    if os.path.exists(original) and not os.path.samefile(original, path):
        raise ValueError(f"{tag['original']} already exists and is a different video, so nothing was changed")
    os.replace(backup, original)  # overwrites the patched video when it has the same name
    if os.path.exists(path) and not os.path.samefile(path, original):
        os.remove(path)
    return original
