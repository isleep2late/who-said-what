# Who Said What

Drag and drop a video or audio file to get a transcript with each line labeled by speaker, or a copy of the video with subtitles. Speakers are named from the conversation when possible.

```
[00:00] Person A: Hi Ryan, did you finish the report for the meeting tomorrow?

[00:03] Ryan: Almost, I still need to add the sales numbers from last quarter.
```

Everything runs locally. It uses [faster-whisper](https://github.com/SYSTRAN/faster-whisper) for speech-to-text and [SpeechBrain](https://speechbrain.github.io/) voice fingerprints to tell speakers apart. No account or API key is needed.

## Use it

**Windows:** Download `who-said-what.zip` from the [latest release](https://github.com/isleep2late/who-said-what/releases/latest) and unzip it. Then drag one or more files onto one of these:

| File | What it does |
|---|---|
| `Transcript.bat` | Text file of who said what, with names |
| `Transcript with options.bat` | Same, but you choose names, Person A / Person B, or no names |
| `Add subtitles.bat` | Subtitles on a second copy of a video, or on the video itself, with or without names. For a song, makes a video with the words lighting up as they are sung |
| `Remove subtitles.bat` | Undoes `Add subtitles.bat` |
| `Everything.bat` | Everything above, plus `.srt` subtitle files, from one menu |

They take nearly any audio or video format: mp4, m4v, mov, mkv, avi, wmv, webm, flv, mpg, 3gp, mp3, m4a, wav, flac, ogg, opus, wma, aiff and more. Copy-protected files, such as some old iTunes purchases, will not open.

Keep the `app` folder next to them. You need [Python 3](https://www.python.org/downloads/); tick "Add python.exe to PATH" when you install it.

**Linux / macOS:**
```bash
./transcribe.sh meeting.mp4 interview.mp3
```

The first run sets up a local environment and downloads about 1 GB of models. Results are saved next to the original file.

## Adding and removing subtitles

Subtitles are drawn on the picture, so they show up everywhere. They can't be erased from a picture afterwards, so the original is always kept:

- **Second copy:** makes `NAME_subtitled.mp4` and leaves your video alone. Removing deletes that copy.
- **This video:** the subtitled version takes the video's place as `NAME.mp4`, and the original is renamed `NAME_original`. Removing puts the original back exactly as it was.

Keep the files in the same folder. If the original is missing, `Remove subtitles.bat` changes nothing.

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

On Windows, set `SPEAKERS` and `MODEL` at the top of `app\run.cmd`. Otherwise pass these flags to `transcribe.sh` / `app/transcribe.py`:

| Option | Default | What it does |
|---|---|---|
| `--mode` | `ask` | `ask` shows a menu. Or: `transcript`, `subtitles` (second copy), `patch` (this video), `both` (transcript and second copy), `lyrics` (video of a song), `srt`, `remove`. |
| `--speakers N` | auto | Exact number of speakers. Setting it noticeably improves accuracy. |
| `--model` | `small` | `tiny`, `base`, `small`, `medium`, `large-v3`. Bigger models are slower but more accurate. |
| `--language` | auto | Language code, e.g. `en`. |
| `--threshold` | `0.75` | How readily it splits voices into separate speakers. Lower values find more speakers. |
| `--no-names` | off | Always use Person A, Person B, ... instead of guessing names. |
| `--no-speakers` | off | Plain transcript with no speaker labels. |

## Limitations

- Names are educated guesses. If someone else answers "Hi Ryan", they may be labeled Ryan. Name clues are only recognized in English.
- If one person's voice is mistaken for two, they can show up as Ryan A and Ryan B. Setting `--speakers` helps.
- Lyrics are less accurate than speech, because music makes the words harder to hear. A bigger `--model` helps.
- People talking over each other, very similar voices, or heavy background noise can mix up the labels.

## Development

Run the tests with `python -m unittest discover app`. The undo tests are skipped unless the program's packages are installed.

Pushing a tag such as `v1.0.0` publishes a release, using the text in `RELEASE_NOTES.md`.

## License

MIT. See [LICENSE](LICENSE).
