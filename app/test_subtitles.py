"""Run with: python -m unittest"""
import unittest

from subtitles import _stamp, _sung, make_cues


def chunk(text, speaker=0, start=0.0, step=0.3):
    words = [{"text": " " + w, "start": start + i * step, "end": start + (i + 1) * step}
             for i, w in enumerate(text.split())]
    return {"speaker": speaker, "start": start, "end": words[-1]["end"], "text": text, "words": words}


class Cues(unittest.TestCase):
    def test_long_sentence_is_split_evenly_without_losing_words(self):
        text = "We are planning to open it to a small group of customers in about a month"
        cues = make_cues([chunk(text)], {0: "Ryan B"})
        self.assertEqual(" ".join(line for c in cues for line in c["lines"]), text)
        self.assertEqual(len(cues), 2)
        for c in cues:
            self.assertGreater(len(" ".join(c["lines"]).split()), 4)
            self.assertLessEqual(len(c["lines"]), 2)

    def test_cues_never_overlap(self):
        cues = make_cues([chunk("Hi Ryan."), chunk("Yes?", 1, 0.6), chunk("What's up?", 0, 0.9)], {0: "A", 1: "B"})
        for a, b in zip(cues, cues[1:]):
            self.assertLessEqual(a["end"], b["start"])

    def test_words_light_up_at_the_right_time(self):
        line = [{"text": " Hey", "start": 1.0, "end": 1.5}, {"text": " you", "start": 2.0, "end": 2.25}]
        self.assertEqual(_sung({"start": 0.5, "words": [line]}), r"{\k50}{\kf50}Hey{\k50}{\kf25} you")

    def test_no_labels(self):
        self.assertEqual(make_cues([chunk("Hi.")], None)[0]["prefix"], "")

    def test_timestamps_carry_over(self):
        self.assertEqual(_stamp(59.9996, 1000, ","), "00:01:00,000")
        self.assertEqual(_stamp(3661.5, 100, "."), "1:01:01.50")


if __name__ == "__main__":
    unittest.main()
