# Who Said What

Drag and drop a video or audio file to get a transcript with each line labeled by speaker, or a copy of the video with subtitles. Speakers are named from the conversation when possible.

```
[00:00] Person A: Hi Ryan, did you finish the report for the meeting tomorrow?

[00:03] Ryan: Almost, I still need to add the sales numbers from last quarter.
```

Everything runs locally. It uses [faster-whisper](https://github.com/SYSTRAN/faster-whisper) for speech-to-text and [SpeechBrain](https://speechbrain.github.io/) voice fingerprints to tell speakers apart. No account or API key is needed.

## Use it

**Windows:** Keep all the files in this folder together, then drag one or more files onto `Transcribe.bat`. You need [Python 3](https://www.python.org/downloads/); tick "Add python.exe to PATH" when you install it.

**Linux / macOS:**
```bash
./transcribe.sh meeting.mp4 interview.mp3
```

The first run sets up a local environment and downloads about 1 GB of models.

If you drop a video, it asks what you want:

1. **Transcript**: `NAME_transcript.txt`
2. **Video with subtitles**: `NAME_subtitled.mp4`, a copy with the subtitles drawn on the picture so they show everywhere, plus `NAME_subtitles.srt` for editors and sites like YouTube
3. **Both**

Your original file is never changed. Audio files go straight to a transcript.

## How speakers get names

It listens for clues in what people say:

| Someone says | Conclusion |
|---|---|
| "Hi Ryan, what's up?" | Whoever answers is Ryan |
| "My name is Ryan" / "Ryan here" | The person talking is Ryan |
| "What do you think, Ryan?" | Whoever answers is Ryan |
| "Thanks, Ryan." | The person who just spoke is Ryan |

- No clear clue: Person A, Person B, ... Person Z, Person AA, Person AB, ...
- Several Ryans: Ryan Smith and Ryan Jones if they give last names, otherwise Ryan A, Ryan B, ... Ryan Z, Ryan AA, ...

The window shows which sentence each name came from, so you can check its guesses.

## Options

Edit the top of `Transcribe.bat`, or pass these flags to `transcribe.sh` / `transcribe.py`:

| Option | Default | What it does |
|---|---|---|
| `--mode` | `ask` | `transcript`, `subtitles`, `both`, or `ask` to choose when you give it a video. |
| `--speakers N` | auto | Exact number of speakers. Setting it noticeably improves accuracy. |
| `--model` | `small` | `tiny`, `base`, `small`, `medium`, `large-v3`. Bigger models are slower but more accurate. |
| `--language` | auto | Language code, e.g. `en`. |
| `--threshold` | `0.75` | How readily it splits voices into separate speakers. Lower values find more speakers. |
| `--no-names` | off | Always use Person A, Person B, ... instead of guessing names. |
| `--no-speakers` | off | Plain transcript with no speaker labels. |

## Limitations

- Names are educated guesses. If someone else answers "Hi Ryan", they may be labeled Ryan. Name clues are only recognized in English.
- If one person's voice is mistaken for two, they can show up as Ryan A and Ryan B. Setting `--speakers` helps.
- People talking over each other, very similar voices, or heavy background noise can mix up the labels.

## Development

Run the tests with `python -m unittest`. They need no extra packages.

## License

MIT. See [LICENSE](LICENSE).
