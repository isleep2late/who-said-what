"""
Transcribe audio/video files, label who said what, and optionally add subtitles to videos.

Usage:
    python transcribe.py FILE [FILE ...] [--mode transcript|subtitles|patch|both|lyrics|srt|remove] [--speakers N] [--model small]

Transcript mode writes FILE_transcript.txt next to each input file.
Subtitles mode writes FILE_subtitled.mp4, a copy with the subtitles drawn on the picture.
Patch mode puts them on FILE itself and keeps the original as FILE_original; remove mode undoes either.
Lyrics mode turns a song into FILE_lyrics.mp4, where the words light up as they are sung.
Speakers are named from the conversation when possible ("Hi Ryan"), otherwise Person A, Person B, ...
Everything runs locally; models download once on first use (no account or token needed).
"""
import argparse
import os
import sys
import time

import numpy as np

import subtitles
from speaker_names import infer_names, label_speakers

SAMPLE_RATE = 16000
VIDEO_MODES = {"subtitles": "copy", "both": "copy", "patch": "patch", "lyrics": "lyrics"}


def fmt_time(seconds):
    seconds = int(seconds)
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    return f"{h:d}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


def load_audio(path):
    """Decode any audio/video file to 16 kHz mono float32 (no separate ffmpeg install needed)."""
    import av

    if not os.path.isfile(path):
        raise ValueError("file not found")
    try:
        av.open(path).close()
    except av.FFmpegError:
        raise ValueError("can't read this file. It may be damaged, copy-protected, or not audio or video") from None

    chunks = []
    with av.open(path) as container:
        if not container.streams.audio:
            raise ValueError("this file has no audio track")
        stream = container.streams.audio[0]
        resampler = av.AudioResampler(format="s16", layout="mono", rate=SAMPLE_RATE)
        for frame in container.decode(stream):
            if not chunks and frame.time is not None:
                # Audio can start later than the video; pad so timestamps match the picture.
                delay = frame.time - (container.start_time or 0) / 1_000_000
                chunks.append(np.zeros(max(0, round(delay * SAMPLE_RATE)), dtype=np.int16))
            for f in resampler.resample(frame):
                chunks.append(f.to_ndarray().reshape(-1))
        for f in resampler.resample(None):
            chunks.append(f.to_ndarray().reshape(-1))
    return np.concatenate(chunks).astype(np.float32) / 32768.0


def transcribe(audio, model_name, language, singing=False):
    from faster_whisper import WhisperModel

    try:
        import torch
        device = "cuda" if torch.cuda.is_available() else "cpu"
    except ImportError:
        device = "cpu"
    compute = "float16" if device == "cuda" else "int8"
    print(f"  Loading Whisper '{model_name}' on {device}...")
    model = WhisperModel(model_name, device=device, compute_type=compute)

    segments, info = model.transcribe(
        audio, language=language, word_timestamps=True,
        # The silence filter mistakes singing over music for noise, so songs go without it. The other two settings
        # stop the made-up or repeated lines that instrumental parts would otherwise cause.
        vad_filter=not singing, condition_on_previous_text=not singing,
        hallucination_silence_threshold=2.0 if singing else None,
    )
    print(f"  Language: {info.language}  |  Length: {fmt_time(info.duration)}")

    words = []
    for seg in segments:
        print(f"\r  Transcribing... {fmt_time(seg.end)} / {fmt_time(info.duration)}", end="", flush=True)
        for w in seg.words or []:
            words.append({"start": w.start, "end": w.end, "text": w.word})
    print()
    return words


def split_into_chunks(words, max_gap=0.6, max_len=8.0):
    """Group words into short chunks at pauses / sentence ends, so each chunk
    is very likely one speaker. Speaker changes almost always happen at pauses."""
    chunks, cur = [], []
    for w in words:
        if cur:
            gap = w["start"] - cur[-1]["end"]
            length = w["end"] - cur[0]["start"]
            sentence_end = cur[-1]["text"].strip()[-1:] in ".?!"
            if gap > max_gap or length > max_len or (sentence_end and gap > 0.2):
                chunks.append(cur)
                cur = []
        cur.append(w)
    if cur:
        chunks.append(cur)
    return [
        {"start": c[0]["start"], "end": c[-1]["end"], "text": "".join(w["text"] for w in c).strip(), "words": c}
        for c in chunks
    ]


def assign_speakers(audio, chunks, num_speakers, threshold):
    from speechbrain.inference.speaker import EncoderClassifier
    from speechbrain.utils.fetching import LocalStrategy
    import torch

    print("  Identifying speakers...")
    cache = os.path.join(os.path.expanduser("~"), ".cache", "transcriber", "ecapa")
    encoder = EncoderClassifier.from_hparams(
        source="speechbrain/spkrec-ecapa-voxceleb",
        savedir=cache,
        run_opts={"device": "cpu"},
        local_strategy=LocalStrategy.COPY,  # avoids Windows symlink-permission errors
    )

    min_len = 1.0  # seconds; shorter clips give unreliable voice fingerprints
    embeds, idx = [], []
    for i, c in enumerate(chunks):
        start, end = c["start"], c["end"]
        if end - start < min_len:  # pad short chunks with surrounding audio
            mid = (start + end) / 2
            start, end = mid - min_len / 2, mid + min_len / 2
        a = audio[max(0, int(start * SAMPLE_RATE)): int(end * SAMPLE_RATE)]
        if len(a) < SAMPLE_RATE * 0.3:
            continue
        with torch.no_grad():
            e = encoder.encode_batch(torch.from_numpy(a).unsqueeze(0)).squeeze().numpy()
        embeds.append(e / np.linalg.norm(e))
        idx.append(i)

    if len(embeds) < 2:
        for c in chunks:
            c["speaker"] = 0
        return 1

    from sklearn.cluster import AgglomerativeClustering

    X = np.stack(embeds)
    if num_speakers:
        cl = AgglomerativeClustering(n_clusters=min(num_speakers, len(X)), metric="cosine", linkage="average")
    else:
        cl = AgglomerativeClustering(n_clusters=None, distance_threshold=threshold, metric="cosine", linkage="average")
    labels = cl.fit_predict(X)

    # Fold tiny clusters (stray coughs, noise) into the nearest real speaker.
    if not num_speakers:
        counts = np.bincount(labels)
        big = [k for k in range(len(counts)) if counts[k] >= max(2, 0.03 * len(labels))]
        if big:
            centroids = {k: X[labels == k].mean(0) for k in big}
            for j, lab in enumerate(labels):
                if lab not in centroids:
                    labels[j] = max(centroids, key=lambda k: X[j] @ centroids[k])

    lab_of = dict(zip(idx, labels))
    prev = labels[0]
    for i, c in enumerate(chunks):  # chunks with no embedding inherit the previous speaker
        prev = lab_of.get(i, prev)
        c["speaker"] = prev

    # Rename so the first person to talk is A, the next new voice is B, etc.
    order = {}
    for c in chunks:
        order.setdefault(c["speaker"], len(order))
    for c in chunks:
        c["speaker"] = order[c["speaker"]]
    return len(order)


def write_transcript(path, chunks, labels):
    lines = []
    if labels:
        # Merge consecutive chunks from the same person into one paragraph.
        turns = []
        for c in chunks:
            if turns and turns[-1]["speaker"] == c["speaker"]:
                turns[-1]["text"] += " " + c["text"]
                turns[-1]["end"] = c["end"]
            else:
                turns.append(dict(c))
        for t in turns:
            lines.append(f"[{fmt_time(t['start'])}] {labels[t['speaker']]}: {t['text']}")
    else:
        for c in chunks:
            lines.append(f"[{fmt_time(c['start'])}] {c['text']}")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n\n".join(lines) + "\n")


def name_speakers(chunks, use_names):
    """Return {speaker: label} and show which clue each name came from, so a wrong guess is easy to spot."""
    names = infer_names(chunks) if use_names else {}
    labels = label_speakers(list(dict.fromkeys(c["speaker"] for c in chunks)), names)
    for sp, label in labels.items():
        if sp in names:
            print(f"    {label}  <- [{fmt_time(names[sp]['time'])}] \"{names[sp]['quote']}\"")
        else:
            print(f"    {label}")
    return labels


def process(path, args):
    mode = args.mode
    print(f"\n=== {os.path.basename(path)} ===")
    t0 = time.time()
    video = None
    if mode == "remove":
        print(f"  Subtitles removed. Your video: {subtitles.remove_subtitles(path)}")
        return
    if mode in VIDEO_MODES:
        video = video_or_none(path)
        if not video and mode != "lyrics":
            mode = args.audio_mode
            if mode is None:
                mode = "transcript" if args.mode == "both" else "lyrics"
        elif video and mode == "lyrics":
            mode = "subtitles"
        if mode in VIDEO_MODES:
            subtitles.plan_output(path, VIDEO_MODES[mode])  # find problems before the slow part
    audio = load_audio(path)
    if mode == "lyrics":
        video = {"width": 1280, "height": 720, "duration": len(audio) / SAMPLE_RATE}
    words = transcribe(audio, args.model, args.language, singing=mode == "lyrics")
    if not words:
        print("  No speech found.")
        return
    chunks = split_into_chunks(words)
    labels = None
    if not args.no_speakers:
        n = assign_speakers(audio, chunks, args.speakers, args.threshold)
        print(f"  Found {n} speaker(s):")
        labels = name_speakers(chunks, not args.no_names)
    base = os.path.splitext(path)[0]
    if mode in ("transcript", "both"):
        write_transcript(base + "_transcript.txt", chunks, labels)
        print(f"  Saved: {base}_transcript.txt")
    if mode == "srt" or mode in VIDEO_MODES:
        # Vertical videos have room for fewer characters per line.
        vertical = video and video["width"] < video["height"]
        cues = subtitles.make_cues(chunks, labels, 30 if vertical or mode == "lyrics" else 42)
    if mode == "srt":
        subtitles.write_srt(base + "_subtitles.srt", cues)
        print(f"  Saved: {base}_subtitles.srt")
    if mode in VIDEO_MODES:
        out, backup = subtitles.add_subtitles(path, cues, video, VIDEO_MODES[mode])
        print(f"  Saved: {out}")
        if backup:
            print(f"  Your original is kept as {backup}")
            print("  To undo, drop the video on 'Remove subtitles'.")
    print(f"  Finished in {time.time() - t0:.0f}s")


def video_or_none(path):
    """Details of the picture, or None for audio files. Also None for unreadable files; load_audio reports those."""
    try:
        return subtitles.video_info(path)
    except Exception:
        return None


def choose(question, options):
    """options: [(value, description)]. Enter picks the first."""
    print(f"\n{question}")
    for n, (_, text) in enumerate(options, 1):
        print(f"  {n}. {text}")
    while True:
        try:
            answer = input(f"Type a number from 1 to {len(options)}, then press Enter [1]: ").strip() or "1"
        except EOFError:
            answer = "1"
        if answer.isdecimal() and 1 <= int(answer) <= len(options):
            return options[int(answer) - 1][0]


def ask(args):
    """Replace an ask... mode with the user's choices. With nobody there to answer, use the defaults."""
    menu = args.mode
    args.mode = "subtitles" if menu == "ask-subtitles" else "transcript"
    if not sys.stdin.isatty():
        return
    videos = [f for f in args.files if video_or_none(f)]
    songs = len(videos) < len(args.files)
    if menu == "ask-subtitles":
        if videos:
            args.mode = choose("Where should the subtitles go?", [
                ("subtitles", "On a second copy of the video"),
                ("patch", "On this video (the original is kept so you can undo it)")])
        if songs:
            args.audio_mode = choose("For a song or other audio file, what should it make?", [
                ("lyrics", "A video of it, with the words lighting up as they're sung or spoken"),
                ("srt", "A separate subtitle file (.srt)")])
    elif menu == "ask":
        options = [("transcript", "Transcript (text file)")]
        if videos:
            options += [("subtitles", "Add subtitles to a second copy of the video"),
                        ("patch", "Add subtitles to this video (can be undone)"),
                        ("both", "Transcript and a second copy with subtitles")]
        if songs:
            options += [("lyrics", "Video of a song, with the words lighting up as they're sung")]
        options += [("srt", "Separate subtitle file (.srt)"), ("remove", "Remove subtitles this program added")]
        args.mode = choose("What would you like to do?", options)
    if args.mode == "remove":
        return
    styles = [("names", "Names figured out from the conversation (Person A, B... if unknown)"),
              ("letters", "Always Person A, Person B, ..."),
              ("none", "Don't show who is talking")]
    if args.mode == "lyrics" or not videos and args.audio_mode == "lyrics":
        styles.insert(0, styles.pop())  # lyrics rarely need names
    names = choose("How should it show who is talking?", styles)
    args.no_names, args.no_speakers = names == "letters", names == "none"
    if menu == "ask" and not args.no_speakers:
        while True:
            try:
                answer = input("\nHow many people are talking? Press Enter if you're not sure: ").strip() or "0"
            except EOFError:
                answer = "0"
            if answer.isdecimal():
                args.speakers = int(answer)
                return


def main():
    p = argparse.ArgumentParser(description="Transcribe audio/video with speaker labels.")
    p.add_argument("files", nargs="+")
    p.add_argument("--mode", default="ask",
                   choices=["ask", "ask-transcript", "ask-subtitles", "transcript", "subtitles", "patch", "both", "lyrics",
                            "srt", "remove"],
                   help="what to do; the ask modes let you pick from a menu")
    p.add_argument("--speakers", type=int, default=0, help="exact number of speakers, if you know it (more accurate)")
    p.add_argument("--model", default="small", help="tiny, base, small, medium, large-v3 (bigger = slower, more accurate)")
    p.add_argument("--language", default=None, help="e.g. en; default is auto-detect")
    p.add_argument("--threshold", type=float, default=0.75, help="speaker split sensitivity; lower = more speakers")
    p.add_argument("--no-speakers", action="store_true", help="plain transcript, no speaker labels")
    p.add_argument("--no-names", action="store_true", help="always use Person A, Person B, ... instead of guessing names")
    args = p.parse_args()
    args.audio_mode = None  # what to make from audio files when a video mode was picked
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(errors="replace")  # some consoles can't print every character people say

    if args.mode.startswith("ask"):
        ask(args)

    failed = 0
    for f in args.files:
        try:
            process(f, args)
        except Exception as e:
            failed += 1
            print(f"  ERROR on {f}: {e}")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
