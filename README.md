# Who Said What

Drag and drop a video or audio file to get a transcript with each line labeled by speaker (Person A, Person B, ...).

```
[00:00] Person A: Hey, did you finish the report for the meeting tomorrow?

[00:03] Person B: Almost, I still need to add the sales numbers from last quarter.
```

Everything runs locally. It uses [faster-whisper](https://github.com/SYSTRAN/faster-whisper) for speech-to-text and [SpeechBrain](https://speechbrain.github.io/) voice fingerprints to tell speakers apart. No account or API key is needed.

## Use it

**Windows:** Keep `Transcribe.bat` and `transcribe.py` in the same folder, then drag one or more files onto `Transcribe.bat`. You need [Python 3](https://www.python.org/downloads/); tick "Add python.exe to PATH" when you install it.

**Linux / macOS:**
```bash
./transcribe.sh meeting.mp4 interview.mp3
```

The first run sets up a local environment and downloads about 1 GB of models. Each transcript is saved next to its input file as `NAME_transcript.txt`.

## Options

Edit the top of `Transcribe.bat`, or pass these flags to `transcribe.sh` / `transcribe.py`:

| Option | Default | What it does |
|---|---|---|
| `--speakers N` | auto | Exact number of speakers. Setting it noticeably improves accuracy. |
| `--model` | `small` | `tiny`, `base`, `small`, `medium`, `large-v3`. Bigger models are slower but more accurate. |
| `--language` | auto | Language code, e.g. `en`. |
| `--threshold` | `0.75` | How readily it splits voices into separate speakers. Lower values find more speakers. |
| `--no-speakers` | off | Plain transcript with no speaker labels. |

## Limitations

- Labels are generic: Person A is whoever speaks first. It does not know anyone's name.
- People talking over each other, very similar voices, or heavy background noise can mix up the labels.

## License

MIT. See [LICENSE](LICENSE).
