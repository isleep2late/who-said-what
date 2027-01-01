"""Run with: python -m unittest discover app   (skipped unless the program's packages are installed)"""
import contextlib
import io
import os
import subprocess
import tempfile
import unittest

import subtitles

try:
    import av  # noqa: F401
    import imageio_ffmpeg  # noqa: F401
    READY = True
except ImportError:
    READY = False

CUES = [{"start": 0.0, "end": 0.9, "prefix": "Ryan: ", "speaker": 0, "lines": ["Hi."],
         "words": [[{"text": " Hi.", "start": 0.2, "end": 0.8}]]}]
INFO = {"width": 1280, "height": 720, "duration": 1.0}


@unittest.skipUnless(READY, "needs av and imageio-ffmpeg")
class Undo(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name

    def make(self, name):
        path = os.path.join(self.dir, name)
        subprocess.run([subtitles.find_ffmpeg(), "-v", "error", "-f", "lavfi", "-i", "color=s=160x120:d=1:r=10",
                        "-f", "lavfi", "-i", "anullsrc=d=1", "-shortest",
                        *(["-vn"] if name.endswith("mp3") else []), path],
                       check=True, stdin=subprocess.DEVNULL, timeout=60)
        return path

    def add(self, path, kind):
        with contextlib.redirect_stdout(io.StringIO()):
            return subtitles.add_subtitles(path, CUES, subtitles.video_info(path) or INFO, kind)

    def read(self, path):
        with open(path, "rb") as f:
            return f.read()

    def files(self):
        return sorted(os.listdir(self.dir))

    def test_patch_and_undo_restores_the_exact_original(self):
        for name in ("Ryan's é video.mp4", "clip.mkv"):
            for drop in ("patched", "backup"):
                path = self.make(name)
                before = self.read(path)
                out, backup = self.add(path, "patch")
                self.assertEqual(self.read(backup), before)
                self.assertNotEqual(self.read(out), before)
                self.assertEqual(subtitles.remove_subtitles(out if drop == "patched" else backup), path)
                self.assertEqual(self.files(), [name])
                self.assertEqual(self.read(path), before)
                os.remove(path)

    def test_copy_and_undo(self):
        path = self.make("clip.mp4")
        before = self.read(path)
        for drop_original in (False, True):
            out, _ = self.add(path, "copy")
            self.assertEqual(self.files(), ["clip.mp4", "clip_subtitled.mp4"])
            subtitles.remove_subtitles(path if drop_original else out)
            self.assertEqual(self.files(), ["clip.mp4"])
        self.assertEqual(self.read(path), before)

    def test_lyric_video_and_undo(self):
        path = self.make("song.mp3")
        out, _ = self.add(path, "lyrics")
        info = subtitles.video_info(out)
        self.assertEqual((info["width"], info["height"]), (1280, 720))
        self.assertAlmostEqual(info["duration"], 1.0, delta=0.15)
        subtitles.remove_subtitles(out)
        self.assertEqual(self.files(), ["song.mp3"])

    def test_never_deletes_the_only_version(self):
        path = self.make("clip.mp4")
        out, backup = self.add(path, "patch")
        os.remove(backup)
        with self.assertRaises(ValueError):
            subtitles.remove_subtitles(out)
        self.assertEqual(self.files(), ["clip.mp4"])

    def test_other_videos_are_left_alone(self):
        path = self.make("clip.mp4")
        self.make("clip_subtitled.mp4")
        with self.assertRaises(ValueError):
            subtitles.remove_subtitles(path)
        self.assertEqual(self.files(), ["clip.mp4", "clip_subtitled.mp4"])

    def test_refuses_to_subtitle_twice_or_overwrite(self):
        path = self.make("clip.mkv")
        other = self.make("clip.mp4")
        with self.assertRaises(ValueError):
            self.add(path, "patch")  # would overwrite the unrelated clip.mp4
        os.remove(other)
        out, _ = self.add(path, "patch")
        with self.assertRaises(ValueError):
            self.add(out, "patch")


if __name__ == "__main__":
    unittest.main()
