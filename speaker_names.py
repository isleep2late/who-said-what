"""
Work out speakers' names from what people say to each other.

"Hi Ryan, what's up?"  -> whoever answers is probably Ryan (and the asker is not)
"My name is Ryan Smith" -> this speaker is Ryan Smith
"Thanks, Ryan."        -> the person who just finished is probably Ryan

Each clue adds points to a (speaker, name) pair. A speaker only gets a name when the
clues clearly favor one; otherwise they stay "Person A", "Person B", and so on.
The phrases are English. No downloads and no dependencies.
"""
import re
from collections import defaultdict

MIN_SCORE = 2.0   # points needed before a name is used
REPLY_GAP = 15.0  # seconds; a later reply is a weaker clue

COMMON_NAMES = set("""
aaron abby abigail adam adrian aidan aisha alan albert alejandro alex alexander alexandra alexis alfred ali alice
alicia alison allen allison alyssa amanda amber amelia amir amy ana andre andrea andrew andy angela angie anita ann
anna anne annie anthony antonio aria ariana arjun arthur ashley aubrey audrey austin ava avery barbara beatrice becky
ben benjamin bernard beth betty beverly bill billy blake bob bobby brad bradley brandon brenda brian brianna brittany
brooke bruce bryan caleb cameron carl carla carlos carmen carol caroline carrie catherine cathy chad charles charlie
charlotte chelsea cheryl chloe chris christian christina christine christopher cindy claire clara cody cole colin
connor corey courtney craig crystal curtis cynthia daisy dale dan dana daniel danielle danny darren dave david dean
deborah debra denise dennis derek diana diane diego dominic don donald donna doris dorothy doug douglas dylan earl
eddie edward eileen elaine eleanor elena eli elijah elizabeth ella ellen emily emma eric erica erik erin ethan eugene
eva evan evelyn faith fatima felix fiona frances frank fred gabriel gabriella gary gavin george gerald gina gloria
grace greg gregory hannah harold harper harry hassan heather hector helen henry holly howard hugo hunter ian ibrahim
irene isaac isabel isabella ivan jack jackie jackson jacob jacqueline jade jake james jamie jane janet janice jared
jasmine jason javier jay jean jeff jeffrey jen jenna jennifer jenny jeremy jerry jesse jessica jill jim jimmy joan
joanna joe joel john johnny jon jonathan jordan jorge jose joseph josh joshua joyce juan judith judy julia julian julie
justin karen kate katherine kathleen kathryn kathy katie kayla keith kelly ken kenneth kevin kim kimberly kristen
kumar kyle larry laura lauren laurie leah lee leo leon leonard leslie levi liam lily linda lisa logan lori louis louise
lucas lucy luis luke lydia madison marcus margaret maria marie marilyn mario marissa martha martin marvin mary mason
matt matthew max maya megan melanie melissa mia michael michelle miguel mike mila miranda mitchell mohamed mohammed
molly monica morgan muhammad nancy naomi natalie natasha nathan neil nicholas nick nicole nina noah nora norman oliver
olivia omar oscar owen paige pam pamela patricia patrick paul paula pedro peggy penny peter phil philip phillip phoebe
priya rachel ralph randy raymond rebecca regina renee ricardo richard rick ricky rita rob robert roberto robin roger
ron ronald rosa rose ross roy ruby russell ruth ryan sabrina sally sam samantha samuel sandra sara sarah savannah scott
sean sebastian sergio seth shane shannon sharon shaun shawn sheila shirley simon sofia sonia sophia sophie stacy stan
stanley stella stephanie stephen steve steven stuart sue susan suzanne sydney sylvia tamara tammy tanya tara taylor ted
teresa terry thelma theo theodore theresa thomas tiffany tim timothy tina todd tom tommy tony tracy travis trevor tyler
valerie vanessa veronica vicky victor victoria vincent virginia vivian walter wanda warren wayne wendy wesley will
william willie xavier yolanda yusuf yvonne zach zachary zoe
""".split())

# Words that show up capitalized where a name would be, but are not names.
NOT_NAMES = set("""
i i'm i'll i've i'd the a an and or but so if it it's he she we you they this that these those there here what when
where why how who which yes no yeah yep nope okay ok oh uh um well now then not just like really very sure right good
great fine sorry please thanks thank hi hey hello bye goodbye welcome congratulations congrats my your his her our
their its to for from with at in on of by as is are was were be been do does did can could would should will let let's
all both everyone everybody anyone anybody someone somebody nobody one two three guys folks people team class ladies
gentlemen gentleman friend friends buddy bud man dude bro brother sister sis girl girls boy boys kid kids baby babe
honey sweetie sweetheart dear darling love mate pal boss chief captain officer coach sir ma'am madam miss mister doctor
doc professor teacher mom mommy mum mummy dad daddy mama papa grandma grandpa granny son daughter uncle aunt auntie
cousin god lord jesus christ goodness world siri google cortana again back much very lot lots
monday tuesday wednesday thursday friday saturday sunday january february march april may june july august september
october november december today tomorrow yesterday tonight morning afternoon evening night christmas easter thanksgiving
halloween american british english irish scottish welsh canadian australian mexican spanish french german italian
portuguese dutch swedish norwegian danish finnish russian ukrainian polish greek turkish chinese japanese korean
vietnamese thai indian pakistani african asian european latino latina hispanic brazilian arab iranian iraqi israeli
egyptian nigerian filipino catholic christian muslim jewish buddhist hindu mormon protestant atheist republican democrat
america england britain ireland scotland canada australia mexico spain france germany italy russia china japan india
africa europe asia london paris york texas california florida chicago boston
""".split()) - {"christian"}

TITLES = {"dr": "Dr.", "doctor": "Dr.", "mr": "Mr.", "mister": "Mr.", "mrs": "Mrs.", "ms": "Ms.", "miss": "Miss",
          "professor": "Professor", "prof": "Professor"}

# One capitalized word: Ryan, O'Brien, Jean-Luc, José. The lookahead rejects "Ryan's".
_CAP = r"[^\W\d_a-z][^\W\d_]*(?:['’\-][^\W\d_]{2,})*(?!['’\-]?\w)(?!['’]s\b)"
_TITLE = r"(?:(?:Dr|Mr|Mrs|Ms|Prof)\.?|Doctor|Mister|Miss|Professor)"
NAME = rf"(?P<name>(?:{_TITLE}\s+)?{_CAP}(?:\s+{_CAP})?)"
_END = r"(?=\s*(?:[,.?!;:…]|$))"


def _rx(pattern):
    return re.compile(pattern.replace("NAME", NAME).replace("END", _END))


# The speaker names themselves.
SELF = [
    (_rx(r"\b(?i:my name is|my name's|my name’s|you can call me|call me|(?:they|people|everyone) calls? me),?\s+NAME"), 5),
    (_rx(r"\b(?i:hi|hey|hello|good morning|good afternoon|good evening)\b[^.?!]{0,25}?[,.!]?\s*"
         r"(?i:this is|it is|it's|it’s)\s+NAME"), 5),
    (_rx(r"\b(?i:this is)\s+NAME\s+(?i:speaking|calling|here|from|with|reporting)\b"), 5),
    (_rx(r"^NAME\s+(?i:here|speaking)\b"), 4),
    (_rx(r"\b(?i:i'm|i’m|i am)\s+NAME"), 4),
]
# The speaker is talking to, or introducing, someone who is likely to speak next.
NEXT = [
    (_rx(r"\b(?i:hi|hey|hello|hiya|good morning|good afternoon|good evening|morning|welcome back|welcome|"
         r"nice to meet you|good to see you|great to see you|how are you|how's it going|what's up|"
         r"over to you|go ahead|congratulations|congrats|excuse me|sorry)(?:\s+(?i:there|again))?,?\s+NAME"), 3),
    (_rx(r"\b(?i:is this|is that|are you|you must be|you're|you’re)\s+NAME(?=\s*[?.!,])"), 3),
    (_rx(r"\b(?i:joined (?:today )?by|(?:my|our) (?:next |first )?guest(?: today| tonight)?(?: is|,)|"
         r"please welcome|introduce(?: you to)?|this is my (?:\w+ ){0,2}\w+,?)\s+NAME"), 2.5),
]
# Closing remarks are usually aimed at whoever just spoke.
PREV = [
    _rx(r"\b(?i:thanks|thank you|thanks so much|thank you so much|thank you very much|bye|goodbye|good night|"
        r"see you|see you later|take care|good point|good question|great question)(?:\s+(?i:again))?,?\s+NAME"),
]
START = _rx(r"^(?:(?i:so|and|but|okay|ok|well|now|yeah|yes|no|oh|look|listen|alright|all right),?\s+)?NAME,\s+(?P<after>\S+)")
TAIL = _rx(r"(?P<before>\S+),\s+NAME\s*[.?!…]+$")
ASKED_NAME = re.compile(r"\b(?i:your name|who are you|who is this|who's this|who am i speaking)\b")
JUST_NAME = _rx(r"^(?:(?i:it's|it’s|it is|i'm|i’m|uh|um|oh),?\s+)*NAME[.!,]?$")


def letters(n):
    """0 -> A, 25 -> Z, 26 -> AA, 701 -> ZZ, 702 -> AAA ... like spreadsheet columns, so it never runs out."""
    out = ""
    n += 1
    while n:
        n, r = divmod(n - 1, 26)
        out = chr(65 + r) + out
    return out


def _parse(raw, lowercase_words):
    """'Ryan Smith' -> ('Ryan', 'Smith'); 'Dr. Jones' -> ('Dr. Jones', None); None if it is not a name."""
    parts = raw.split()
    title = TITLES.get(parts[0].rstrip(".").lower()) if len(parts) > 1 else None
    if title:
        parts = parts[1:]

    def ok(word):
        w = word.lower().replace("’", "'")
        if w in NOT_NAMES or len(w) < 2:
            return False
        # "Hey Listen" / "listen": a word also used in lowercase is an ordinary word, unless it's a known name (Will).
        return w in COMMON_NAMES or w not in lowercase_words

    if not ok(parts[0]):
        return None
    last = parts[1] if len(parts) > 1 and ok(parts[1]) else None
    first = parts[0].title() if parts[0].isupper() and len(parts[0]) > 3 else parts[0]
    if title:
        return f"{title} {last or first}", None
    return first, last


def _turns(chunks):
    turns = []
    for c in chunks:
        if turns and turns[-1]["speaker"] == c["speaker"]:
            turns[-1]["chunks"].append(c)
            turns[-1]["end"] = c["end"]
        else:
            turns.append({"speaker": c["speaker"], "start": c["start"], "end": c["end"], "chunks": [c]})
    for t in turns:
        # Rejoin chunks before splitting sentences: a pause can fall between "Hi" and "Ryan".
        text, starts = "", []
        for c in t["chunks"]:
            starts.append((len(text), c))
            text += c["text"] + " "
        t["sentences"] = []
        for m in re.finditer(r"(?:\b(?:Dr|Mr|Mrs|Ms|Prof)\.|[^.?!…])+[.?!…]*", text):
            s = m.group().strip()
            if s:
                at = m.start() + len(m.group()) - len(m.group().lstrip())
                chunk = [c for pos, c in starts if pos <= at][-1]
                t["sentences"].append({"text": s, "time": chunk["start"], "end": chunk["end"]})
    return turns


def _addresses(sentence, parse):
    """Names this sentence speaks to: [(name, last, points for next speaker, points for previous speaker)]."""
    found = {}

    def add(raw, nxt, prev):
        p = parse(raw)
        if p and p[0] not in found:
            found[p[0]] = (p[0], p[1], nxt, prev)

    for rx, points in NEXT:
        for m in rx.finditer(sentence):
            add(m["name"], points, 0)
    for rx in PREV:
        for m in rx.finditer(sentence):
            add(m["name"], 1, 2)
    m = START.search(sentence)
    # Any word is capitalized at the start of a sentence ("Yesterday, we..."), so only trust known names there,
    # and skip lists ("Ryan, Amy and I went").
    if m and m["name"].split()[0].lower() in COMMON_NAMES and m["after"].lower() != "and" and (
            m["after"].startswith(("I ", "I'")) or m["after"] == "I" or not m["after"][:1].isupper()):
        add(m["name"], 2, 0)
    m = TAIL.search(sentence)
    if m and not m["before"][:1].isupper() or m and m["before"] in ("Yes", "No", "Okay", "Yeah", "Right", "Sure", "Well"):
        if m["name"].split()[0].lower() in COMMON_NAMES:
            add(m["name"], *((2, 0) if sentence.rstrip().endswith("?") else (1, 1.5)))
    return list(found.values())


def infer_names(chunks):
    """Return {speaker: {"first", "last", "time", "quote"}} for speakers whose name is clear from the conversation."""
    lowercase_words = {w for c in chunks for w in re.findall(r"[^\W\d_]+", c["text"]) if w.islower()}
    turns = _turns(chunks)
    score = defaultdict(lambda: defaultdict(float))   # speaker -> name -> points
    last_names = defaultdict(lambda: defaultdict(float))
    evidence = {}                                     # (speaker, name) -> strongest clue
    said_own_name = set()

    def parse(raw):
        return _parse(raw, lowercase_words)

    def give(speaker, name, last, points, sentence):
        score[speaker][name] += points
        if last:
            last_names[speaker, name][last] += points
        if points > evidence.get((speaker, name), (0,))[0]:
            evidence[speaker, name] = (points, sentence["time"], sentence["text"])

    for i, turn in enumerate(turns):
        me = turn["speaker"]
        before = turns[i - 1] if i else None
        after = turns[i + 1] if i + 1 < len(turns) else None

        # "What's your name?" "Ryan."
        if before and ASKED_NAME.search(before["sentences"][-1]["text"] if before["sentences"] else ""):
            s = turn["sentences"][0] if turn["sentences"] else None
            m = s and JUST_NAME.search(s["text"])
            p = m and parse(m["name"])
            if p:
                give(me, p[0], p[1], 5, s)
                said_own_name.add((me, p[0]))

        addressed = []
        for s in turn["sentences"]:
            own = set()
            for rx, points in SELF:
                for m in rx.finditer(s["text"]):
                    p = parse(m["name"])
                    if p and p[0] not in own:
                        own.add(p[0])
                        known = p[0].lower() in COMMON_NAMES or points == 5 or p[0].startswith(tuple(TITLES.values()))
                        give(me, p[0], p[1], points if known else 2, s)
                        said_own_name.add((me, p[0]))
            names = [a for a in _addresses(s["text"], parse) if a[0] not in own]
            if names:
                addressed.append((s, names))

        for k, (s, names) in enumerate(addressed):
            share = 1 / len(names)  # "Hi Ryan, hi Amy": can't tell which of them answers
            latest = k == len(addressed) - 1
            for name, last, nxt, prev in names:
                score[me][name] -= 3  # people rarely address themselves
                if after and nxt:
                    near = after["start"] - s["end"] <= REPLY_GAP
                    give(after["speaker"], name, last, nxt * share * (1 if latest and near else 0.5), s)
                if before and prev and s["time"] - before["end"] <= REPLY_GAP:
                    give(before["speaker"], name, last, prev * share, s)

    # Best name per speaker, if it clearly beats their second best.
    best = {}
    for speaker, names in score.items():
        ranked = sorted(names.items(), key=lambda kv: -kv[1])
        if ranked[0][1] >= MIN_SCORE and (len(ranked) == 1 or ranked[0][1] >= 1.25 * max(ranked[1][1], 0.01)):
            best[speaker] = ranked[0]
    # Two people can share a name, but one stray interruption shouldn't create a second Ryan.
    top = defaultdict(float)
    for name, points in best.values():
        top[name] = max(top[name], points)
    result = {}
    for speaker, (name, points) in best.items():
        if (speaker, name) in said_own_name or points >= 0.5 * top[name]:
            lasts = last_names.get((speaker, name))
            _, when, quote = evidence[speaker, name]
            result[speaker] = {"first": name, "last": max(lasts, key=lasts.get) if lasts else None,
                               "time": when, "quote": quote}
    return result


def label_speakers(speakers, names):
    """Turn speakers (in order of first appearance) into unique display labels.

    One Ryan -> "Ryan". Several -> last names where known, otherwise Ryan A, Ryan B, ...
    No name -> Person A, Person B, ...
    """
    def number(group, base, out):
        for n, sp in enumerate(group):
            out[sp] = f"{base} {letters(n)}"

    out, by_first = {}, defaultdict(list)
    for sp in speakers:
        by_first[names[sp]["first"] if sp in names else None].append(sp)
    for first, group in by_first.items():
        if first is None:
            number(group, "Person", out)
        elif len(group) == 1:
            out[group[0]] = first
        else:
            by_last = defaultdict(list)
            for sp in group:
                by_last[names[sp]["last"]].append(sp)
            for last, same in by_last.items():
                if last and len(same) == 1:
                    out[same[0]] = f"{first} {last}"
                else:
                    number(same, f"{first} {last}" if last else first, out)
    return out
