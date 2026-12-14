"""
Transcribe audio/video files and label who said what (Person A, Person B, ...).

Usage:
    python transcribe.py FILE [FILE ...] [--speakers N] [--model small] [--no-speakers]

Writes FILE_transcript.txt next to each input file.
Everything runs locally; models download once on first use (no account or token needed).
"""
import argparse
import os
import string
import sys
import time

import numpy as np

SAMPLE_RATE = 16000


def fmt_time(seconds):
    seconds = int(seconds)
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    return f"{h:d}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


def load_audio(path):
    """Decode any audio/video file to 16 kHz mono float32 (no separate ffmpeg install needed)."""
    import av

    chunks = []
    with av.open(path) as container:
        stream = container.streams.audio[0]
        resampler = av.AudioResampler(format="s16", layout="mono", rate=SAMPLE_RATE)
        for frame in container.decode(stream):
            for f in resampler.resample(frame):
                chunks.append(f.to_ndarray().reshape(-1))
        for f in resampler.resample(None):
            chunks.append(f.to_ndarray().reshape(-1))
    return np.concatenate(chunks).astype(np.float32) / 32768.0


def transcribe(audio, model_name, language):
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
        audio, language=language, vad_filter=True, word_timestamps=True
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
        {"start": c[0]["start"], "end": c[-1]["end"], "text": "".join(w["text"] for w in c).strip()}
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


def speaker_name(n):
    letters = string.ascii_uppercase
    return "Person " + (letters[n] if n < 26 else letters[n // 26 - 1] + letters[n % 26])


def write_transcript(path, chunks, with_speakers):
    lines = []
    if with_speakers:
        # Merge consecutive chunks from the same person into one paragraph.
        turns = []
        for c in chunks:
            if turns and turns[-1]["speaker"] == c["speaker"]:
                turns[-1]["text"] += " " + c["text"]
                turns[-1]["end"] = c["end"]
            else:
                turns.append(dict(c))
        for t in turns:
            lines.append(f"[{fmt_time(t['start'])}] {speaker_name(t['speaker'])}: {t['text']}")
    else:
        for c in chunks:
            lines.append(f"[{fmt_time(c['start'])}] {c['text']}")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n\n".join(lines) + "\n")


def process(path, args):
    print(f"\n=== {os.path.basename(path)} ===")
    t0 = time.time()
    audio = load_audio(path)  # handles mp4, mkv, mov, mp3, wav, m4a...
    words = transcribe(audio, args.model, args.language)
    if not words:
        print("  No speech found.")
        return
    chunks = split_into_chunks(words)
    with_speakers = not args.no_speakers
    if with_speakers:
        n = assign_speakers(audio, chunks, args.speakers, args.threshold)
        print(f"  Found {n} speaker(s).")
    out = os.path.splitext(path)[0] + "_transcript.txt"
    write_transcript(out, chunks, with_speakers)
    print(f"  Saved: {out}  ({time.time() - t0:.0f}s)")


def main():
    p = argparse.ArgumentParser(description="Transcribe audio/video with speaker labels.")
    p.add_argument("files", nargs="+")
    p.add_argument("--speakers", type=int, default=0, help="exact number of speakers, if you know it (more accurate)")
    p.add_argument("--model", default="small", help="tiny, base, small, medium, large-v3 (bigger = slower, more accurate)")
    p.add_argument("--language", default=None, help="e.g. en; default is auto-detect")
    p.add_argument("--threshold", type=float, default=0.75, help="speaker split sensitivity; lower = more speakers")
    p.add_argument("--no-speakers", action="store_true", help="plain transcript, no speaker labels")
    args = p.parse_args()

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
