"""Run with: python -m unittest"""
import unittest

from speaker_names import infer_names, label_speakers, letters


def labels(*lines):
    """lines: (speaker, text). Returns {speaker: label}."""
    chunks = [{"speaker": s, "text": t, "start": i * 3.0, "end": i * 3.0 + 2.5} for i, (s, t) in enumerate(lines)]
    return label_speakers(list(dict.fromkeys(s for s, _ in lines)), infer_names(chunks))


class Letters(unittest.TestCase):
    def test_never_runs_out_or_repeats(self):
        self.assertEqual([letters(n) for n in (0, 25, 26, 701, 702, 999)], ["A", "Z", "AA", "ZZ", "AAA", "ALL"])
        self.assertEqual(len({letters(n) for n in range(20000)}), 20000)


class Names(unittest.TestCase):
    def test_person_who_answers_a_greeting(self):
        for hi in ("Hi Ryan, what's up?", "Hey, Ryan. What's up?", "Oh, hello Ryan!", "Good morning, Ryan."):
            self.assertEqual(labels((0, hi), (1, "Not much.")), {0: "Person A", 1: "Ryan"}, hi)

    def test_pause_inside_greeting(self):
        self.assertEqual(labels((0, "Hi"), (0, "Ryan, what's up?"), (1, "Not much."))[1], "Ryan")

    def test_uncommon_name(self):
        self.assertEqual(labels((0, "Hi Xiomara, how are you?"), (1, "Good."))[1], "Xiomara")

    def test_no_names(self):
        self.assertEqual(labels((0, "Hi there."), (1, "Hey, what's up?")), {0: "Person A", 1: "Person B"})

    def test_self_introduction(self):
        for s in ("My name is Ryan.", "Hi, I'm Ryan.", "Hello, this is Ryan.", "Ryan here.", "Hi, I'm Ryan Smith."):
            self.assertEqual(labels((0, s), (1, "Okay.")), {0: "Ryan", 1: "Person A"}, s)

    def test_asked_for_name(self):
        self.assertEqual(labels((0, "What's your name?"), (1, "Ryan."))[1], "Ryan")

    def test_question_to_someone(self):
        self.assertEqual(labels((0, "Ryan, what do you think?"), (1, "I like it."))[1], "Ryan")
        self.assertEqual(labels((0, "What do you think, Ryan?"), (1, "I like it."))[1], "Ryan")

    def test_thanks_names_the_previous_speaker(self):
        self.assertEqual(labels((0, "That is my report."), (1, "Thank you, Ryan. Next item."), (2, "Sure.")),
                         {0: "Ryan", 1: "Person A", 2: "Person B"})

    def test_title(self):
        self.assertEqual(labels((0, "Hello Dr. Jones, come in."), (1, "Thanks."))[1], "Dr. Jones")

    def test_both_named(self):
        self.assertEqual(labels((0, "Hi Ryan, what's up?"), (1, "Hey Amy, not much."), (0, "Cool.")),
                         {0: "Amy", 1: "Ryan"})

    def test_words_that_are_not_names(self):
        for s in ("Hi everyone.", "Hey Siri.", "I'm Canadian.", "Yesterday, we went home.", "Thank God.",
                  "I met Ryan yesterday.", "Hi Ryan's mom.", "Ryan, Amy, and Bob went out.", "We flew to Dallas, Texas.",
                  "Good morning. Today we start.", "I'm OK."):
            self.assertEqual(labels((0, s), (1, "I see.")), {0: "Person A", 1: "Person B"}, s)

    def test_ambiguous_greeting_is_left_generic(self):
        self.assertEqual(labels((0, "Hi Ryan, hi Amy."), (1, "Hello."))[1], "Person B")

    def test_stray_interruption_does_not_make_a_second_ryan(self):
        got = labels((0, "Hi Ryan."), (1, "Hi."), (0, "Ryan, is it done?"), (1, "Yes."), (0, "Hey Ryan."), (1, "Yes?"),
                     (0, "Hi Ryan."), (2, "Sorry to interrupt."))
        self.assertEqual(got, {0: "Person A", 1: "Ryan", 2: "Person B"})


class SameName(unittest.TestCase):
    def test_two_ryans(self):
        got = labels((0, "Hi Ryan."), (1, "Hello."), (0, "And hi Ryan, you too."), (2, "Hello."))
        self.assertEqual(got, {0: "Person A", 1: "Ryan A", 2: "Ryan B"})

    def test_last_names_tell_them_apart(self):
        got = labels((0, "My name is Ryan Smith."), (1, "My name is Ryan Jones."), (2, "My name is Ryan."))
        self.assertEqual(got, {0: "Ryan Smith", 1: "Ryan Jones", 2: "Ryan A"})

    def test_a_thousand_ryans(self):
        got = labels(*((n, "My name is Ryan.") for n in range(1000)))
        self.assertEqual(len(set(got.values())), 1000)
        self.assertEqual((got[0], got[26], got[999]), ("Ryan A", "Ryan AA", "Ryan ALL"))


if __name__ == "__main__":
    unittest.main()
