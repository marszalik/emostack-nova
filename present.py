"""The present: a stream that runs on its own, on a clone of the EmoStack engine (emostack/).

The cognitive loop and the memory belong to the engine. A reaction is a turn of the engine (appraisal of the moment,
the answer, introspection from the reaction when the being stops to think). Independent introspection is the engine's
reflection. Long memory is the engine's hippocampus, slot, dispositions and last days. The service owns only the clock,
the queue of the senses, one stream of steps, introspections that start by themselves in the silence, falling asleep
and waking by a trigger, and a view for the page of the being.

Run:      python3 present.py            (keyboard)
          python3 present.py --serve    (HTTP service for the page of the being, port PRESENT_PORT, 8134 by default)
Commands: /enter Name   /leave   /sleep   /wake   /quit
Every other line is the words of the guest who is inside.
"""
import json, os, re, sqlite3, sys, threading, time, traceback, urllib.parse, urllib.request
import base64, io
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler

_realtime = time


class _Time:
    """The clock of the service. Usually it is just time. With PRESENT_FAST=1 (fast tests, Eliza 22 Nov 2026) waiting in
    which nothing happens is skipped: the stream thread does not sleep, it only moves the clock, and everything that
    records time (records, intentions, silence, the log) sees it as if it had passed. It skips only up to the limit set
    by /advance, so that the clock does not run away when nobody is leading a test. Calls of the model take as long as
    they take."""
    fast = os.environ.get("PRESENT_FAST") == "1"
    skipped = 0.0
    until = 0.0

    def time(self):
        return _realtime.time() + self.skipped

    def sleep(self, seconds):
        if self.fast and threading.current_thread().name == "stream" and self.time() + seconds <= self.until:
            self.skipped += seconds
            try:
                MIND.time.advance(seconds)
                with P.lock:
                    P.state["strength"] = round(P.state["strength"] * 0.9955 ** seconds, 4)   # what the clock would have done in this time
            except NameError:
                pass
            _realtime.sleep(0.0005)
        else:
            _realtime.sleep(seconds)


time = _Time()

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from emostack.core.config import config as engineConfig      # noqa: E402  (the clone of the engine from this directory)
from emostack.runtime.engine import engine                   # noqa: E402

NAME = os.environ.get("PRESENT_NAME", "Nova")
PORT = int(os.environ.get("PRESENT_PORT", "8134"))
LOG = os.environ.get("PRESENT_LOG", os.path.join(HERE, "stream.jsonl"))
DB = os.environ.get("PRESENT_DB", os.path.join(HERE, "data", "present.db"))
BASE = os.environ.get("PRESENT_BASE", "http://127.0.0.1:8910/v1")
MODEL_NAME = os.environ.get("PRESENT_MODEL_NAME", "gemma-4-e4b")
FACES = ("curiosity tenderness fear distrust joy amusement sadness calm longing relief resentment withdrawal "
         "embarrassment pensiveness surprise anger tiredness").split()



MIN_PAUSE, MAX_PAUSE = 10, 300   # limits of the clock: not more often than every 10 s, not less often than every 5 minutes


def pause():
    """The break after a chain of introspection. The pace comes from the being, not from the clock (Eliza, 15 Nov): the
    state sets the rhythm (a strong feeling brings thoughts often, calm brings them rarely, and the strength fades by
    itself with time), and attention can quiet things down earlier (when introspection sees nothing that stands out,
    the break gets longer)."""
    with P.lock:
        strength, act, cups = P.state["strength"], P.lastAct, P.coffee
    seconds = MIN_PAUSE + (1.0 - max(0.0, min(1.0, strength))) * 110
    if act in ("none", "end"):
        seconds *= 2
    seconds /= 1 + cups                  # coffee (Eliza, 15 Nov): every cup makes the breaks shorter
    return max(MIN_PAUSE / (1 + cups), min(MAX_PAUSE, seconds))


PROFILE = {"baseUrl": BASE, "apiKey": "none", "model": MODEL_NAME, "jsonMode": "jsonSchema", "maxTokens": 2048,
           "timeoutSeconds": 180, "extraBody": {"chat_template_kwargs": {"enable_thinking": False}}}
if os.environ.get("PRESENT_KEY_FILE"):   # a model through an API (tests of other models, Eliza 22 Nov 2026): the key is read from a file and printed nowhere
    _found = re.search(r"sk-[A-Za-z0-9_\-]{20,}", open(os.environ["PRESENT_KEY_FILE"]).read())
    PROFILE = dict(PROFILE, apiKey=_found.group(0) if _found else "none", extraBody={}, timeoutSeconds=240)
os.makedirs(os.path.dirname(DB), exist_ok=True)
MIND = engine(engineConfig({
    "databasePath": DB, "processor": PROFILE,
    "embedder": {"baseUrl": "http://127.0.0.1:8897/v1", "apiKey": "none", "model": "nomic-embed-text-v1.5"},
    "parameters": {"focusSize": int(os.environ.get("PRESENT_FOCUS", "4")),   # how many entries attention holds (Eliza, 22 Nov 2026: wider)
                   "recentCount": int(os.environ.get("PRESENT_FOCUS", "4")) + 1}}))

from emostack.stimulus.outside import Words, Arrival, Departure, Sight, Waking, FallingAsleep   # noqa: E402
STREAM = MIND.stream(NAME, asleep="--serve" in sys.argv)   # the main thread of the being. The service starts asleep: only a stimulus wakes it


from emostack.core.promptTemplate import promptTemplate   # noqa: E402
LANG_FILE = os.path.join(os.path.dirname(DB), "language.txt")


def setLanguage(language=None):
    """The language in which the being writes everything (Eliza, 19 Nov): one variable for every prompt. Empty means off,
    and then every prompt has its own rule as before. Set from the panel (a file), by default from PRESENT_LANGUAGE."""
    if language is None:
        try:
            language = open(LANG_FILE).read().strip()
        except OSError:
            language = os.environ.get("PRESENT_LANGUAGE", "")
    else:
        with open(LANG_FILE, "w") as f:
            f.write(language + "\n")
    promptTemplate.language = re.sub(r"[^A-Za-z ]", "", language)[:30].strip()
    return promptTemplate.language


setLanguage()


def languageCode():
    """The code of the language this life is set to: "pl" for Polish, empty for English or when nothing is set."""
    return {"polish": "pl"}.get(promptTemplate.language.strip().lower(), "")


def languageFile(path):
    """The version of a file for the set language when it exists next to it (X.pl.json for X.json), otherwise the file itself."""
    root, extension = os.path.splitext(path)
    chosen = f"{root}.{languageCode()}{extension}"
    return chosen if languageCode() and os.path.isfile(chosen) else path


from emostack.processes.recall.ruminationClusters import ruminationClusters, stopWordsOf   # noqa: E402
ruminationClusters.stopWords = stopWordsOf(languageCode())


PHRASES = {"guest": "Guest", "thought": "I thought: "}   # words the service puts in by itself: the name of a guest who gave none, the start of a thought folded into "today"
_phrases = languageFile(os.path.join(HERE, "phrases.json"))
if os.path.isfile(_phrases):
    PHRASES.update(json.load(open(_phrases, encoding="utf-8")))


class Present:
    """What the page sees of the present. The containers of the moment themselves (focus, state, slot) are kept by the engine."""

    def __init__(self):
        self.lock = threading.RLock()
        self.who = None                 # who spoke or came in last (for thoughts with a person beside)
        self.people = {}                # who is beside the being now (names for the panel)
        self.lastOutside = time.time()
        self.lastStep = time.time()
        self.asleep = "--serve" in sys.argv   # the service starts asleep: only a trigger wakes it
        self.running = True
        self.state = {"feeling": "calm", "face": "calm", "valence": 0.0, "strength": 0.0}
        self.lastAct = ""               # the action of the last step of introspection
        self.coffee = 0                 # cups of coffee (0 to 5): they make thinking faster, she does not know about them
        self.unfolded = []              # thoughts of the stream that are not in "today" yet

    def tick(self):
        """The clock, every second: the strength of the feeling fades (half in about 2.5 minutes)."""
        with self.lock:
            self.state["strength"] = round(self.state["strength"] * 0.9955, 4)

    def silence(self):
        return time.time() - self.lastOutside


P = Present()
T0 = time.time()
CALLS = []
EVENTS = []


# nameless (Eliza, 20 Nov 2026): the being is not given the name of a person. Recognition is done by the harness, like hearing:
# the same person always has the same sign, and memory is pinned to it. The model never sees the sign: everything that goes
# to it passes through a render that turns the sign into "someone beside you". The name is content: the being knows it if she has heard it.
from emostack.core.options import on as _on                  # noqa: E402
from emostack.core.processor import processor as _processor   # noqa: E402
SIGNS_FILE = os.path.join(os.path.dirname(DB), "persons.json")
try:
    SIGNS = json.load(open(SIGNS_FILE))
except (OSError, ValueError):
    SIGNS = {}
NEAR = []   # signs of the persons who are beside her now, in the order they appeared
NAMES_FILE = os.path.join(os.path.dirname(DB), "names.txt")


def setNames(given=None):
    """Whether the being is given the name of a person (Eliza, 20 Nov): a switch from the panel. True means the name as before,
    False means no names. Saved in a file, by default from the option nameless."""
    global NAMELESS
    if given is None:
        try:
            NAMELESS = open(NAMES_FILE).read().strip() != "1"
        except OSError:
            NAMELESS = _on("nameless")
    else:
        NAMELESS = not given
        with open(NAMES_FILE, "w") as f:
            f.write("1\n" if given else "0\n")
    return not NAMELESS


setNames()


def sign(who):
    if not NAMELESS:
        return who
    if who not in SIGNS:
        SIGNS[who] = f"@p{len(SIGNS) + 1}@"
        try:
            json.dump(SIGNS, open(SIGNS_FILE, "w"), ensure_ascii=False)
        except OSError:
            pass
    return SIGNS[who]


def renderSigns(text):
    if not isinstance(text, str) or "@p" not in text:
        return text
    one = lambda m: (("someone beside you" if NEAR.index(m.group(0)) == 0 else "someone else beside you")
                     if m.group(0) in NEAR else "someone who is not here now")
    text = re.sub(r"@p\d+@", one, text)
    for old, new in (("Talking with: 'someone beside you'", "Someone is beside you"),
                     ("someone beside you entered the conversation", "someone is beside you now"),
                     ("someone beside you has just entered and has not spoken", "someone is beside you now and has not spoken"),
                     ("someone beside you came in.", "someone is beside you now."),
                     ("someone beside you is here with you", "someone is beside you"),
                     ("someone who is not here now left the conversation", "the one who was beside you is gone"),
                     ("someone who is not here now has just left", "the one who was beside you is gone"),
                     ("the voice of someone beside you, the person talking to you", "a voice beside you")):
        text = text.replace(old, new)
    return re.sub(r"(?m)^(\W*)someone ", lambda m: m.group(1) + "Someone ", text)


_processor.render = renderSigns   # changes nothing in a text that has no sign of a person


def _vessel():
    """Open intentions at the moment of a decision: weight, pressure, and which two reach the being now (for the panel of the stream log)."""
    try:
        i = MIND._intentions()
        now = i.now()
        rows = sorted(((i._pressure(h, now), h) for h in i.open), key=lambda x: -x[0])
        reach = [h for _, h in rows if now - h.acted >= i.feltFrom * i.frustrationSeconds][:2]
        return [{"text": renderSigns(h.text)[:200], "action": h.action, "weight": round(h.weight, 2), "pressure": round(p, 2),
                 "sinceAct": round(now - h.acted), "reaches": h in reach} for p, h in rows]
    except Exception:
        return []


def log(kind, **data):
    rec = {"t": round(time.time() - T0, 1), "step": kind, **data}
    with open(LOG, "a") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    with P.lock:
        EVENTS.append(dict(rec, id=(EVENTS[-1]["id"] if EVENTS else 0) + 1, state=dict(P.state)))   # the number always grows: after the list is trimmed it does not go back to 501, because the panel takes a number that goes back for a restart and replays everything
        if len(EVENTS) > 600:
            del EVENTS[:-500]
    shownKey = next((key for key in ("text", "thought", "why", "what") if data.get(key)), None)
    extra = {k: v for k, v in data.items() if k != shownKey}
    print(f"[{rec['t']:7.1f}] {kind:<14} {data.get(shownKey, '')}  {json.dumps(extra, ensure_ascii=False) if extra else ''}", flush=True)


def recorder(call):
    """Every call of the model by the engine: from the answer we take what went through the stream."""
    CALLS.append(time.time())
    if os.environ.get("PRESENT_DUMP"):   # the full prompts of every call to a file, for diagnosis
        with open(os.environ["PRESENT_DUMP"], "a") as f:
            f.write(json.dumps({k: call.get(k) for k in ("purpose", "system", "user", "answer", "at")}, ensure_ascii=False) + "\n")
    purpose, answer = call.get("purpose", ""), call.get("answer", "") or ""
    try:
        data = json.loads(answer) if answer.strip().startswith("{") else {}
    except ValueError:
        return
    if not isinstance(data, dict):
        return
    emo = data.get("emothought")
    if isinstance(emo, dict) and emo.get("emo_summary"):
        with P.lock:
            P.state.update({"feeling": str(emo["emo_summary"])[:80],
                            "valence": float(emo.get("valence") or 0.0)})
        if purpose != "introspection":   # the feeling of a thought goes together with the thought
            log("feeling", what=str(emo["emo_summary"]), about=purpose)
    if purpose == "decision" and data.get("reaction"):   # the decision step: the spread of the model, the math, the reaction drawn
        P.lastAct = "end" if data["reaction"] == "do_not_react" else data["reaction"]
        log("decision", after=data.get("after", ""), reaction=data["reaction"], options=data.get("options", []),
            intentions=_vessel(),
            model=data.get("model", {}), final=data.get("final", {}), lean=data.get("lean", {}),
            habituation=data.get("habituation", 1.0), damp=data.get("damp", {}), closed=data.get("closed", ""), bringsNew=data.get("bringsNew"),
            threshold=data.get("threshold"), likeness=data.get("likeness"), alikeLately=data.get("alikeLately"),
            stimuli=[f"{k}: {str(t)[:300]}" for k, t in data.get("stimuli", [])], byHarness=bool(data.get("byHarness")))
        return
    if purpose == "intention":
        log("intention", event=data.get("event", ""), text=str(data.get("text", "")), action=data.get("action", ""),
            what=str(data.get("what", ""))[:200], weight=data.get("weight"), age=data.get("age"), returned=data.get("returned"), open=data.get("open"), sign=data.get("sign", ""), **({"kept": True} if data.get("kept") else {}),
            **({"came": str(data["came"])[:200], "p": data.get("p")} if data.get("came") else {}),
            **({"did": str(data["did"])[:300], "doing": data.get("doing"), "p": data.get("p"), "tries": data.get("tries")} if data.get("did") else {}))
        return
    if purpose == "decisionTurn":   # threads: a separate question about a change of thread
        log("thread", turned=bool(data.get("turned")), share=data.get("share"), chance=data.get("chance"), alikeLately=data.get("alikeLately"),
            **({"to": data.get("to"), "spread": data.get("spread"), "what": str(data.get("what", ""))[:200]} if data.get("turned") else {}),
            **({"chose": data.get("chose"), "wants": data.get("wants"), "wantSpread": data.get("wantSpread")} if data.get("chose") is not None else {}))   # choosewant: her own choice from the list of wants
        return
    if purpose == "decisionNote":
        log("heldBack", why=str(data.get("why", "")), what=str(data.get("what", "")))
        return
    if purpose == "decisionFeel":
        log("feeling", what=str(data.get("feeling", "")), about=("new: " if "is unlike the ones before it" in str(data.get("event", "")) else "caught: " if str(data.get("event", "")).startswith(("You almost", "You thought")) else "fulfilled: " if " It has come: " in str(data.get("event", "")) else "clock: ") + str(data.get("event", ""))[:160], valence=data.get("valence"), intensity=data.get("intensity"))
        return
    if purpose == "decisionFollow":   # her choice: which of the things she wants she goes after now (18 Dec 2026)
        log("wantChoice", after=data.get("after", ""), chose=str(data.get("chose", "")), wants=data.get("wants", []),
            weights=data.get("weights", []), spread=data.get("spread", []))
        return
    if purpose == "aim":   # streams: what came up in the inner stream before the words were said
        log("aim", thought=str(data.get("thought", "")), want=str(data.get("want", "")), do=str(data.get("do", "")),
            recall=str(data.get("recall", "")), pulled=data.get("pulled", []))
        return
    if purpose == "decisionIntend":
        return
    if purpose == "decisionWrite":
        if str(data.get("reaction", "")).startswith("search") and data.get("text"):
            log("searchesMemory" if data["reaction"] == "search_memory" else "asksWorld", what=str(data["text"])[:200])
        return
    if purpose == "introspection" and data.get("thought") and "reaction" not in data and "create" in data:   # a thought of her own
        emo = emo if isinstance(emo, dict) else {}
        create = data.get("create") if isinstance(data.get("create"), dict) else {}
        kind = str(create.get("type") or "")
        with P.lock:
            P.unfolded.append(str(data["thought"]))
        log("thought", thought=str(data["thought"]), feeling=str(emo.get("emo_summary") or ""),
            conclusion=str(emo.get("conclusion") or ""), own=True, bringsNew=data.get("brings_new"),
            construct=kind if kind.startswith("create_") and kind != "create_nothing" else "",
            constructText=str(create.get("text") or "")[:400])
        return
    if purpose == "introspection" and data.get("thought") and "reaction" in data:   # a thought as a reaction
        emo = emo if isinstance(emo, dict) else {}
        reaction = str(data.get("reaction") or "")
        P.lastAct = "end" if reaction == "do_not_react" else reaction
        with P.lock:
            P.unfolded.append(str(data["thought"]))
        gain = data.get("brings_new")
        stopped = reaction == "think_about_it" and isinstance(gain, (int, float)) and gain < STREAM.minGain
        log("thought", thought=str(data["thought"]), feeling=str(emo.get("emo_summary") or ""),
            conclusion=str(emo.get("conclusion") or ""), reaction=reaction, what=str(data.get("text") or "")[:600],
            **({"bringsNew": gain, "threshold": STREAM.minGain, "stopped": stopped} if gain is not None else {}))
        return
    if purpose == "introspection" and data.get("thought"):
        nxt = data.get("next") if isinstance(data.get("next"), dict) else (
            data.get("action") if isinstance(data.get("action"), dict) else {})
        follows = data.get("follows") if isinstance(data.get("follows"), dict) else {}
        with P.lock:
            P.state.update({"feeling": str(data.get("emo_summary") or P.state["feeling"])[:80],
                            "valence": float(data.get("valence") or 0.0)})
        P.lastAct = str(nxt.get("type") or "end")
        with P.lock:
            P.unfolded.append(str(data["thought"]))
        log("thought", thought=str(data["thought"]), conclusion=str(data.get("conclusion") or ""),
            action=str(nxt.get("type") or "end"), what=str(nxt.get("text") or "")[:120],
            follows=str(follows.get("type") or "none"), followsText=str(follows.get("text") or "")[:400])
    if purpose == "reply" and isinstance(data.get("action"), dict):
        a = data["action"]
        if a.get("type") in ("search", "think") and a.get("text"):
            log("searchesMemory" if a["type"] == "search" else "pauses", what=str(a["text"])[:160])


MIND.processor.addRecorder(recorder)
if os.environ.get("PRESENT_FRUSTRATION"):   # a number of the temperament: after how many seconds
    MIND._intentions().frustrationSeconds = float(os.environ["PRESENT_FRUSTRATION"])   # a want that is not met becomes clear
if os.environ.get("PRESENT_STILL"):   # the silence has its own, slower clock (Eliza, 22 Nov 2026: deprivation comes when triggers do not come)
    MIND._intentions().stillSeconds = float(os.environ["PRESENT_STILL"])
MIND._intentions().company = lambda: bool(P.people)   # company (Eliza, 22 Nov 2026): when someone is beside her, the silence alone does not hurt


TEMP_FILE = os.path.join(os.path.dirname(DB), "temperament.json")   # the temperament of this life: set with sliders, it comes before the environment
TEMP_RANGE = {"valenceBias": (-3.0, 3.0), "intensityAmplification": (0.2, 3.0), "frustrationSeconds": (5.0, 600.0),
              "stillSeconds": (30.0, 3600.0), "habituationStep": (0.05, 1.0)}


def tempValues():
    """The temperament as numbers: how she feels (shift, reactivity), how fast an unmet want and the silence start to hurt, how fast the same thing gets boring."""
    t = MIND.being(NAME).temperament
    i = MIND._intentions()
    return {"valenceBias": round(t.valenceBias, 3), "intensityAmplification": round(t.intensityAmplification, 3),
            "frustrationSeconds": round(i.frustrationSeconds, 1) if i else None, "stillSeconds": round(i.stillSeconds, 1) if i and i.stillSeconds else None,
            "habituationStep": round(i.habituationStep, 3) if i else None}


def setTemperament(values, save=True):
    """A change while the service runs. The numbers enter the harness from the next step, nothing is described to the model."""
    ok = {}
    for k, (lo, hi) in TEMP_RANGE.items():
        if values.get(k) is not None:
            ok[k] = max(lo, min(hi, float(values[k])))
    if "valenceBias" in ok or "intensityAmplification" in ok:
        now = MIND.being(NAME).temperament
        MIND.database.write("UPDATE beings SET valenceBias = ?, intensityAmplification = ? WHERE name = ?",
                            (ok.get("valenceBias", now.valenceBias), ok.get("intensityAmplification", now.intensityAmplification), NAME))
    i = MIND._intentions()
    i.temperament = MIND.being(NAME).temperament
    if "frustrationSeconds" in ok:
        i.frustrationSeconds = ok["frustrationSeconds"]
    if "stillSeconds" in ok:
        i.stillSeconds = ok["stillSeconds"]
    if "habituationStep" in ok:
        i.habituationStep = ok["habituationStep"]
        STREAM.habituationStep = ok["habituationStep"]
    if save:
        with open(TEMP_FILE, "w") as f:
            json.dump(tempValues(), f)
    return tempValues()


def temperament():
    """The temperament as numbers in the harness (Eliza, 18 Nov), never as a description of character for the model. From the environment:
    PRESENT_TEMPERAMENT="valence,reactivity"    how the being feels: the shift of every feeling and its strength (engine)
    PRESENT_HABITUATION=0.4                     how much of the pull to the same action is left after each return
    PRESENT_WEIGHTS={"say_aloud": 1.0, ...}     the lean towards reactions in the decision step (exponent)"""
    from emostack.being.Temperament import Temperament
    if os.environ.get("PRESENT_TEMPERAMENT"):
        bias, amplification = (float(x) for x in os.environ["PRESENT_TEMPERAMENT"].split(","))
        # the being is read anew from the store each time it is asked for, so the numbers must be kept there.
        # Set on the object alone they were lost (found 19 Nov 2026: the temperament had never bent a feeling)
        MIND.database.write("UPDATE beings SET valenceBias = ?, intensityAmplification = ? WHERE name = ?", (bias, amplification, NAME))
    from emostack.processes.responding.ReplyContext import ReplyContext
    MIND._intentions().temperament = MIND.being(NAME).temperament
    MIND._intentions().being = NAME
    MIND._intentions().feltNow = lambda: P.state["strength"]   # the vessel: a want weighs as much as the being felt when it arose
    MIND._intentions().feelsNow = lambda: (P.state["feeling"], float(P.state["valence"] or 0.0))   # state: what a want about its own state is set against
    MIND._intentions().load(os.path.join(os.path.dirname(DB), "intentions.json"))
    wantsFromMemory()
    MIND._intentions().around = lambda: ((f"{', '.join(sign(p) for p in P.people)} is here with you, and nobody is speaking." if P.people else "Nobody is here with you.") +
                                         (f'\nThe words last said to you: "{STREAM.heardLast}"' if STREAM.heardLast else ""))
    ReplyContext.foundInWorld = staticmethod(lambda: STREAM.foundLately())   # what she has just found in the world she also sees while writing the words
    ReplyContext.ownFeelings = staticmethod(lambda: MIND._intentions().felt())   # feelings from the clock in the state of the being
    if os.environ.get("PRESENT_HABITUATION"):
        MIND._intentions().habituationStep = float(os.environ["PRESENT_HABITUATION"])
        STREAM.habituationStep = float(os.environ["PRESENT_HABITUATION"])
    if os.environ.get("PRESENT_WEIGHTS"):
        MIND._deciding().weights = json.loads(os.environ["PRESENT_WEIGHTS"])
    if os.path.exists(TEMP_FILE):   # the sliders of this life come before the environment
        try:
            setTemperament(json.load(open(TEMP_FILE)), save=False)
        except Exception as error:
            log("error", what="temperament.json: " + repr(error)[:120])

SEARX = os.environ.get("PRESENT_SEARX", "http://127.0.0.1:8888/search")   # Eliza's SearXNG, localhost only


def people():
    """Names of the persons who have been with the being: cut out of the queries so that they do not go out to search engines."""
    try:
        names = {row[0] for row in sqlite3.connect(DB).execute("SELECT DISTINCT person FROM episodes") if row[0]}
    except sqlite3.Error:
        names = set()
    return names | set(P.people)


def webSearch(query):
    """Searching the web (Eliza, 15 Nov): the being decides herself that she wants to check something in the world."""
    q = query
    for name in people():
        stem = name[:-1] if len(name) > 3 and name[-1].lower() in "aeiouy" else name
        q = re.sub(r"\b" + re.escape(stem) + r"\w*", "", q, flags=re.IGNORECASE)
    q = " ".join(q.split())[:200]
    if not q:
        return []
    url = SEARX + "?" + urllib.parse.urlencode({"q": q, "format": "json"})
    found, source = [], "search engine"
    for attempt in range(2):   # the only working source of the search engine refuses at times. A second try usually goes through
        try:
            data = json.load(urllib.request.urlopen(url, timeout=20))
        except Exception:
            data = {}
        found = [f"{b.get('infobox', '')} — {(b.get('content') or '')[:500]}" for b in data.get("infoboxes", [])[:1] if b.get("content")]
        found += [f"{r.get('title', '')} — {(r.get('content') or '')[:300]}" for r in data.get("results", [])[:3]]
        if found:
            break
        time.sleep(2)
    if not found:
        found, source = wikipedia(q), "wikipedia"
    log("searchedWeb", what=q, found=len(found), source=source)
    return found


def wikipedia(q):
    """The second source, when the search engine returns nothing: the openings of Wikipedia entries (no key), in the set language first, then in English."""
    for lang in dict.fromkeys((languageCode() or "en", "en")):
        try:
            url = f"https://{lang}.wikipedia.org/w/api.php?" + urllib.parse.urlencode({
                "action": "query", "generator": "search", "gsrsearch": q, "gsrlimit": 2, "prop": "extracts",
                "exintro": 1, "explaintext": 1, "exchars": 500, "format": "json"})
            req = urllib.request.Request(url, headers={"User-Agent": "search-client/1.0"})
            pages = json.load(urllib.request.urlopen(req, timeout=15)).get("query", {}).get("pages", {}).values()
            found = [f"{p['title']} — {p.get('extract', '')}" for p in sorted(pages, key=lambda p: p.get("index", 0)) if p.get("extract")]
            if found:
                return found
        except Exception:
            continue
    return []


STREAM.webSearch = webSearch


def chat(prompt):
    body = json.dumps({"model": MODEL_NAME, "messages": [{"role": "user", "content": prompt}], "max_tokens": 20,
                       "temperature": 0.2, "chat_template_kwargs": {"enable_thinking": False}}).encode()
    req = urllib.request.Request(BASE + "/chat/completions", body, {"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(req, timeout=60))["choices"][0]["message"]["content"]


def face():
    """The face from the feeling that the engine recorded last (the model picks one of the faces)."""
    if os.environ.get("PRESENT_KEY_FILE"):
        return   # the face is for the panel of the being. In trial lives on a model through an API we do not work it out
    being = MIND.being(NAME)
    found = MIND.assemblyFor(being).hippocampus.mostRecentlyFelt(1)
    if not found:
        return
    r = found[0]
    prompt = (f"A being feels this right now.\nFeeling: {r.feeling}\nConclusion: {r.conclusion}\n"
              f"Valence (-1 to 1): {r.valence:.2f}. Intensity (0 to 1): {r.intensity:.2f}.\n\n"
              f"Which facial expression shows it best? Choose one id: {', '.join(FACES)}.\nAnswer with the id only.")
    chosen = "calm"
    try:
        answer = chat(prompt).strip().lower()
        chosen = next((f for f in sorted(FACES, key=len, reverse=True) if f in answer), chosen)
    except Exception as error:
        log("error", what="face: " + repr(error)[:120])
    with P.lock:
        P.state.update({"face": chosen, "strength": round(float(r.intensity), 2), "valence": round(float(r.valence), 2)})
    log("face", what=chosen)


# ---------- steps of the stream ----------

def named(text):
    """The sign of a person back to the name, for the stream log and the panel. The being does not see the name."""
    if not isinstance(text, str) or "@p" not in text:
        return text
    back = {mark: who for who, mark in SIGNS.items()}
    return re.sub(r"@p\d+@", lambda m: back.get(m.group(0), m.group(0)), text)


def said(text, to):
    """The words of the being go out. Whether they may be said and what she wanted from them is settled by the stream."""
    log("says", text=text, to=named(to) or P.who)


def told(kind, **data):
    """The stream tells the service what has just happened: a record for the stream log, and with a feeling also the state for the panel."""
    if kind == "perceives" and data.get("feeling"):
        with P.lock:
            P.state.update({"feeling": str(data["feeling"])[:80], "valence": data.get("valence", 0.0), "strength": data.get("intensity", 0.0)})
    log(kind, **{key: named(value) for key, value in data.items()})


def beside(person, there):
    """Someone is beside the being from now on, or no longer: the sign for the render of prompts and the name for the panel."""
    who = named(person)
    with P.lock:
        if there and person not in NEAR:
            NEAR.append(person)
        if not there and person in NEAR:
            NEAR.remove(person)
        if there:
            P.people[who] = True
        else:
            P.people.pop(who, None)


def nightNow():
    try:
        night()
    except Exception as error:
        log("error", what="night: " + repr(error)[:300])


STREAM.say, STREAM.tell, STREAM.rest, STREAM.onNear, STREAM.night = said, told, pause, beside, nightNow


NIGHT_FILE = os.path.join(os.path.dirname(DB), "last_night.txt")
ASLEEP_FILE = os.path.join(os.path.dirname(DB), "asleep.txt")


def slept():
    """How long she slept: from the record of falling asleep, and when there is none, from the last night."""
    since = time.time()
    for path in (ASLEEP_FILE, NIGHT_FILE):
        try:
            since = float(open(path).read().strip())
            break
        except (OSError, ValueError):
            continue
    return max(0.0, time.time() - since)


def conceptStep(being, mind):
    from emostack.containers.conceptRepository import conceptRepository
    from emostack.processes.concepts.concepts import concepts
    return concepts(MIND.processor, MIND.embedder, mind.hippocampus, conceptRepository(MIND.database), being, contentFrom=4)


AWAKE_WORD = "own_word" if _on("conceptsawake") else "about" if _on("conceptsabout") else None


def wordCame(record, step, now):
    """Concepts while awake (Eliza, 22 Nov 2026): her own word comes in a thought, the harness holds it and links it with the record. Sleep only tidies up."""
    word = getattr(step, "ownWord", "")
    if not word:
        return
    try:
        being = MIND.being(NAME)
        step = conceptStep(being, MIND.assemblyFor(being))
        step.contentFrom = 3
        done = step.awake(record, word, now)
        for top in done["named"]:
            log("concept", event="named", what=top)
        for top in done["became"]:
            log("concept", event="formed", what=top)
        for top, content in done["written"].items():
            log("concept", event="knows", what=top, content=content)
    except Exception as error:
        log("error", what="concepts while awake: " + repr(error)[:300])


def knownNow(present=None):
    """Concepts while awake, the simplest version (the skateboard): everything she knows stands in the present. No choosing by links."""
    try:
        from emostack.containers.conceptRepository import conceptRepository
        repository = conceptRepository(MIND.database)
        known = [c for c in repository.all(MIND.being(NAME).id) if c["state"] == "concept" and c["content"]]
        if _on("conceptslinked") and present is not None:   # a concept comes back together with the records it stands on (proposed by Claude, 22 Nov 2026)
            known = [c for c in known if present & set(repository.links(c["id"]))]
        return [(c["top"], c["content"]) for c in known]
    except Exception:
        return []


if _on("concepts"):
    from emostack.processes.responding.ReplyContext import ReplyContext as _ReplyContext
    _ReplyContext.knownConcepts = staticmethod(knownNow)
if _on("concepts") and AWAKE_WORD:
    from emostack.processes.introspection.IntrospectionContext import IntrospectionContext as _IntrospectionContext
    _IntrospectionContext.wordField = AWAKE_WORD
    type(STREAM).onThought = staticmethod(wordCame)
    from emostack.processes.appraisal.AppraisalContext import AppraisalContext as _AppraisalContext
    _AppraisalContext.wordField = True
    type(STREAM).onMoment = staticmethod(lambda record, word, at: wordCame(record, type("w", (), {"ownWord": word})(), at))


# ---------- the sight stimulus (option vision, Eliza 22 Nov 2026) ----------
IMAGES = os.path.join(os.path.dirname(DB), "images")
SIGHT = {"until": 0.0, "url": "", "file": "", "kind": "sight"}
IMAGE_PX = int(os.environ.get("PRESENT_IMAGE_PX", "384"))   # the longer side of the image in pixels
SIGHT_SECONDS = float(os.environ.get("PRESENT_SIGHT_SECONDS", "120"))   # for this long the image is in her field of view


def depriv():
    """The level of deprivation that drives the signal of silence: felt (after the resets from stimuli and the easing by her own acts), real, and the threshold from which it starts to hurt."""
    try:
        i = MIND._intentions()
        felt, real = i._still(i.now())
        return {"felt": round(felt, 1), "real": round(real, 1), "from": round(i.feltFrom * i.frustrationSeconds, 1)}
    except Exception:
        return None


def sightActive():
    return time.time() < SIGHT["until"]


def sightKind():
    """What is in the field of view: "sight" (what she has in front of her) or "shown" (what someone showed her). Empty when there is nothing."""
    return SIGHT["kind"] if sightActive() else ""


def takeImage(dataUrl, store=True, kind="sight"):
    """An image from the panel (a photo from a file or from the camera): made smaller, saved next to the database and put in the field of view."""
    from PIL import Image, ImageOps
    Image.MAX_IMAGE_PIXELS = 4_000_000   # nothing large is decoded
    raw = base64.b64decode(dataUrl.split(",", 1)[1])
    image = ImageOps.exif_transpose(Image.open(io.BytesIO(raw))).convert("RGB")
    image.thumbnail((IMAGE_PX, IMAGE_PX))   # a small image (Eliza, 22 Nov 2026): not the full resolution
    buffer = io.BytesIO()
    image.save(buffer, "JPEG", quality=82)
    data = buffer.getvalue()
    name = f"{int(time.time() * 1000)}.jpg"
    if store:   # a scene with no change (continuous camera) only refreshes the sight: it is not saved and it is not a stimulus
        os.makedirs(IMAGES, exist_ok=True)
        with open(os.path.join(IMAGES, name), "wb") as f:
            f.write(data)
        for gone in sorted(os.listdir(IMAGES))[:-150]:   # the continuous camera gives a photo every minute: only the last 150 stay
            try:
                os.remove(os.path.join(IMAGES, gone))
            except OSError:
                pass
    SIGHT.update(until=time.time() + SIGHT_SECONDS, url="data:image/jpeg;base64," + base64.b64encode(data).decode(), file=name if store else SIGHT["file"], kind=kind)
    return name


if _on("vision"):
    from emostack.core.openAiCompatibleProcessor import openAiCompatibleProcessor as _oac
    from emostack.senses.Senses import Senses as _Senses
    _oac.attach = staticmethod(lambda: [SIGHT["url"]] if sightActive() else [])
    _Senses.sightNow = staticmethod(sightKind)


def conceptsNow():
    """Concepts for the panel: top, content, history of the content, number of linked records. Read only."""
    from emostack.containers.conceptRepository import conceptRepository
    repository, being = conceptRepository(MIND.database), MIND.being(NAME)
    return [{"top": c["top"], "state": c["state"], "forms": c["forms"], "nights": c["nights"], "content": c["content"],
             "records": len(repository.links(c["id"])), "history": [{"content": text, "records": rests} for _, text, rests in repository.contents(c["id"])]}
            for c in repository.all(being.id)]


def night():
    """The night of the engine after falling asleep (Eliza, 15 Nov): consolidation of what was recorded since the last night,
    forgetting of records that are too weak, the shift of days (today becomes yesterday). Thoughts of the stream that
    meant nothing vanish in sleep. Strong ones and constructs stay."""
    t = time.time()
    try:
        since = float(open(NIGHT_FILE).read().strip())
    except (OSError, ValueError):
        since = 0.0
    being = MIND.being(NAME)
    mind = MIND.assemblyFor(being)
    step = conceptStep(being, mind) if _on("concepts") else None
    if step is not None and not AWAKE_WORD:   # concepts (Eliza, 21 Nov 2026): they form in sleep, from what she has been through since the last sleep, before the day is folded
        try:
            done = step.night(since)
            for word in done["named"]:
                log("concept", event="named", what=word)
            for word in done["became"]:
                log("concept", event="formed", what=word)
            for word, into in done.get("joined", []):
                log("concept", event="joined", what=word, to=into)
            for top, count in done["linked"].items():
                log("concept", event="linked" if top not in done["written"] else "knows", what=top, records=count, content=done["written"].get(top, ""))
        except Exception as error:
            log("error", what="concepts: " + repr(error)[:300])
    absorbed = mind.sleep().consolidate(being, since)
    forgotten = len(mind.sleep().forget())
    if step is not None:
        step.forgotten()
    mind.lastDays().night()
    with open(NIGHT_FILE, "w") as f:
        f.write(str(t))
    log("night", joined=absorbed, forgotten=forgotten, seconds=round(time.time() - t, 1))


FOLD_AT = 2 * MIND.parameters["focusSize"]   # this many thoughts fit in attention before it starts to lose them


def foldStream():
    """Folding from attention (Eliza, 15 Nov): thoughts from the silence do not belong to any conversation, so they are not
    folded into "today" when the guest leaves. When they fill attention, they are folded into "today" in the last days, the
    same way the engine folds the end of a conversation. It happens by itself, from the capacity of attention, not from the clock."""
    with P.lock:
        if len(P.unfolded) < FOLD_AT:
            return
        events, P.unfolded = [PHRASES["thought"] + t for t in P.unfolded], []
    days = MIND.assemblyFor(MIND.being(NAME)).lastDays()
    if days is None or not days.enabled:
        return
    t = time.time()
    current = days.current()
    text = days._chat(days.context.systemToday(), days.context.userToday(current.today, events))
    if text:
        current.today = text
        days.repository.save(days.being.id, current)
    log("folding", thoughts=len(events), seconds=round(time.time() - t, 1))


def stream():
    """The thread of the being. At rest nothing happens: the being only holds what she has. A run starts only when something
    has reached her, from outside or from inside (Eliza, 19 Dec 2026)."""
    failed = 0
    while P.running:
        try:
            ran = STREAM.turn()
            failed = 0
        except Exception as error:
            failed += 1
            log("error", what=repr(error)[:300], trace=traceback.format_exc()[-1500:])
            time.sleep(min(60, 2 * failed))   # when the model does not answer, the next tries come more and more rarely
            continue
        if not ran:
            time.sleep(0.2)
            continue
        if not STREAM.echo:   # the chain of her own acts has ended: the face, and folding the thoughts into "today"
            face()
            if not STREAM.inbox:
                foldStream()
        P.lastStep = time.time()


def clock():
    while P.running:
        time.sleep(1)
        P.tick()


def senses(lines):
    for line in lines:
        if not sense(line):
            break
    P.running = False


def sense(line, speech=False, person=None):
    """The senses: words and events arrive at any moment and wait until the being takes them. Each one is a stimulus of the same class.
    False means the end. speech=True: these are the words of a guest, even when they start with a slash."""
    line = line.strip()
    if not line:
        return True
    now = MIND.time.now()
    with P.lock:
        if not speech and line.startswith("/enter"):
            P.who = line[6:].strip() or PHRASES["guest"]
            STREAM.sense(Arrival(now, sign(P.who)))
            log("presence", who=P.who, arrived=True)   # the stimulus is seen in the stream log at once, like words
            P.lastOutside = time.time()
        elif not speech and line == "/leave":
            who = person or P.who
            if who:
                STREAM.sense(Departure(now, sign(who)))
                log("presence", who=who, arrived=False)
                if P.who == who:
                    P.who = next((p for p in P.people if p != who), None)
                P.lastOutside = time.time()
        elif not speech and line == "/sleep":
            if not P.asleep:
                P.asleep = True
                with open(ASLEEP_FILE, "w") as f:
                    f.write(str(time.time()))
                STREAM.sense(FallingAsleep(now))
                log("fallsAsleep")
        elif not speech and line == "/wake":
            if P.asleep:
                P.asleep = False
                STREAM.sense(Waking(now, slept()))
                log("wakes")
        elif not speech and line == "/quit":
            return False
        elif P.asleep:
            log("asleep", what=line)
        elif person or P.who:
            P.who = person or P.who
            STREAM.sense(Words(now, sign(P.who), line))
            P.lastOutside = time.time()
            log("hears", what=line, **{"from": P.who})
        else:
            log("nobodyHere", what=line)
    return True


class H(BaseHTTPRequestHandler):
    """The service for the page of the being. GET /events?after=N, GET /state. POST /enter {person}, /hear {words}, /leave,
    /sleep, /wake. The page asks /events every moment: thoughts, speech and state come by themselves, not as an answer."""
    def log_message(self, *a):
        pass

    def send(self, code, obj):
        body = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def status(self):
        with P.lock:
            return {"who": P.who, "people": list(P.people), "coffee": P.coffee, "language": promptTemplate.language, "nameless": NAMELESS, "asleep": P.asleep, "state": dict(P.state), "silence": int(P.silence()),
                    "last": EVENTS[-1]["id"] if EVENTS else 0, "t": round(time.time() - T0, 1), "dep": depriv()}

    def do_GET(self):
        path, _, query = self.path.partition("?")
        if path == "/events":
            m = re.search(r"after=(\d+)", query)
            after = int(m.group(1)) if m else 0
            with P.lock:
                events = [e for e in EVENTS if e["id"] > after]
            return self.send(200, dict(self.status(), events=events))
        if path == "/state":
            return self.send(200, dict(self.status(), vnow=time.time(), fast=time.fast))
        if path == "/temperament":
            return self.send(200, dict(tempValues(), ranges=TEMP_RANGE))
        if path == "/concepts":
            return self.send(200, {"concepts": conceptsNow()})
        if path == "/picture":
            name = re.sub(r"[^0-9.jpg]", "", urllib.parse.parse_qs(query).get("name", [""])[0])
            try:
                with open(os.path.join(IMAGES, name), "rb") as f:
                    return self.send(200, {"data": "data:image/jpeg;base64," + base64.b64encode(f.read()).decode()})
            except OSError:
                return self.send(404, {"error": "no such image"})
        self.send(404, {"error": "not found"})

    def do_POST(self):
        n = int(self.headers.get("Content-Length", "0") or 0)
        if self.path == "/image" and n > 400_000:   # large photos are not accepted (Eliza, 22 Nov 2026): the browser sends the image already made smaller, a few dozen KB
            return self.send(413, {"error": "too large"})
        try:
            data = json.loads(self.rfile.read(min(n, 400_000 if self.path == "/image" else 8000)) or b"{}")
        except ValueError:
            return self.send(400, {"error": "json"})
        if self.path == "/coffee":
            with P.lock:
                P.coffee = max(0, min(5, int(data.get("cups") or 0)))
                STREAM.restUntil = min(STREAM.restUntil, MIND.time.now() + pause())   # the signal from the body comes back sooner
            log("coffee", cups=P.coffee)
            return self.send(200, self.status())
        if self.path == "/temperament":
            vals = setTemperament(data)
            log("temperament", what=", ".join(f"{k} {v}" for k, v in vals.items() if v is not None))
            return self.send(200, dict(vals, ranges=TEMP_RANGE))
        if self.path == "/names":
            log("names", given=setNames(bool(data.get("given"))))
            return self.send(200, self.status())
        if self.path == "/language":
            log("language", what=setLanguage(str(data.get("language") or "")) or "(off: every prompt follows its own rule)")
            return self.send(200, self.status())
        if self.path == "/image":   # the sight stimulus (Eliza, 22 Nov 2026): the image appears in the field of view for a few minutes
            if not _on("vision"):
                log("image", rejected="the image did not arrive: the option vision is off (the model on the card has no vision module)")
                return self.send(404, {"error": "vision off"})
            if P.asleep:
                log("image", rejected="the image did not arrive: the being is asleep")
                return self.send(409, {"error": "asleep"})
            same = bool(data.get("same"))   # a scene with no change: the sight goes on, but this is not a new stimulus
            person = re.sub(r"\s+", " ", str(data.get("person") or "")).strip()[:40]   # who is showing: the panel knows the speaker even when the service does not know about this person yet
            how = "shown" if data.get("kind") == "shown" and (P.people or person) else "sight"   # shown in a conversation or seen by itself
            try:
                name = takeImage(str(data.get("image") or ""), store=not same, kind=how)
            except Exception as error:
                return self.send(400, {"error": "image: " + repr(error)[:120]})
            if not same:
                if how == "shown" and person and person not in P.people:
                    sense("/enter " + person, person=person)   # the one who shows is beside her: first the arrival, then the showing
                log("image", file=name, seconds=SIGHT_SECONDS, how=how)
                STREAM.sense(Sight(MIND.time.now(), sign(person or P.who) if how == "shown" else "", how == "shown"))
            return self.send(200, self.status())
        if self.path == "/advance":   # fast tests: this many seconds of the life can pass now without waiting
            time.until = time.time() + float(data.get("seconds", 0))
            return self.send(200, {"until": time.until, "now": time.time(), "fast": time.fast})
        if self.path == "/hear":
            words = re.sub(r"\s+", " ", str(data.get("words") or "")).strip()[:1000]
            if not words:
                return self.send(400, {"error": "empty"})
            sense(words, speech=True, person=str(data.get("person") or "").strip()[:40] or None)
            return self.send(200, self.status())
        line = {"/enter": "/enter " + re.sub(r"\s+", " ", str(data.get("person") or "")).strip()[:40],
                "/leave": "/leave", "/sleep": "/sleep", "/wake": "/wake"}.get(self.path)
        if line is None:
            return self.send(404, {"error": "not found"})
        sense(line, person=str(data.get("person") or "").strip()[:40] or None)
        self.send(200, self.status())


def birth():
    """A new being gets the records from the birth file: birth.json, or its version for the set language."""
    if MIND.beings.named(NAME) is not None:
        return
    path = languageFile(os.path.join(HERE, os.environ.get("PRESENT_BIRTH", "birth.json")))
    seeds = json.load(open(path, encoding="utf-8"))["seeds"]
    for seed in seeds:
        MIND.remember(NAME, seed["event"], seed["feeling"], seed["conclusion"], seed["valence"], seed["intensity"],
                      seed.get("ageHours", 0))
    log("birth", records=len(seeds), file=os.path.basename(path))


def loadMemories():
    """Memory added in the panel (Eliza, 28 Nov 2026): records from the queue of this life come in the same way as the birth
    records, that is, as given to the being, not folded in sleep and not forgotten. The loaded queue stays next to it as a trace."""
    queue = os.path.join(os.path.dirname(DB), "memory_queue.jsonl")
    if not os.path.isfile(queue):
        return
    import datetime
    taken = os.path.join(os.path.dirname(DB), "memory_loaded_" + datetime.datetime.now().strftime("%Y%m%d_%H%M%S") + ".jsonl")
    os.replace(queue, taken)   # take the queue first: if something breaks the loading, the same records will not come in a second time
    done = 0
    for line in open(taken, encoding="utf-8"):
        try:
            m = json.loads(line)
            MIND.remember(NAME, m["event"], m.get("feeling", ""), m.get("conclusion") or m["event"], float(m.get("valence", 0.0)),
                          float(m.get("intensity", 0.5)), float(m.get("ageHours", 0.0)))
            done += 1
        except Exception as error:
            log("error", what="memory from the queue: " + repr(error)[:120])
    log("memory", records=done)


def wantsFromMemory():
    """wants (Eliza, 28 Nov 2026): what the being was given to want (birth records and memory loaded in the panel) becomes an open
    want held by the harness. Each given record is looked at once: one token settles whether there is a want in it."""
    if not _on("wants"):
        return
    import sqlite3
    seenPath = os.path.join(os.path.dirname(DB), "wants_reviewed.json")
    try:
        seen = set(json.load(open(seenPath)))
    except (OSError, ValueError):
        seen = set()
    try:
        rows = sqlite3.connect(DB).execute("select id, conclusion, intensity from records where origin = 'given' order by happenedAt").fetchall()
    except Exception as error:
        return log("error", what="wants from memory: " + repr(error)[:120])
    fresh, found = [r for r in rows if r[0] not in seen], 0
    for rid, text, intensity in fresh:
        seen.add(rid)
        try:
            got = MIND._deciding().wantIn(NAME, text)
            if got:
                MIND._intentions().want(NAME, got[0], got[1], weight=float(intensity or 0.5), source=text, given=True)
                found += 1
        except Exception as error:
            log("error", what="want from a record: " + repr(error)[:120])
    if fresh:
        json.dump(sorted(seen), open(seenPath, "w"))
        log("wants", found=found, records=len(fresh))


if __name__ == "__main__":
    birth()
    loadMemories()
    temperament()
    log("start", model=BASE, modelName=MODEL_NAME, database=DB)
    threading.Thread(target=clock, daemon=True).start()
    worker = threading.Thread(target=stream, daemon=True, name="stream")
    worker.start()
    if "--serve" in sys.argv:
        log("service", port=PORT)
        ThreadingHTTPServer(("127.0.0.1", PORT), H).serve_forever()
    senses(sys.stdin)
    worker.join(timeout=120)
    minutes = (time.time() - T0) / 60
    log("end", calls=len(CALLS), perMinute=round(len(CALLS) / max(minutes, 0.01), 1))
    MIND.close()
