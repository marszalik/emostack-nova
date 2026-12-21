"""A trial run of the whole being on the night branch (Eliza, 18/19 Nov 2026). A separate service of the present, port 8139,
its own database, a faster clock (coffee 5). The script plays a scene, and writes a short form of the stream and the numbers to results/.
python3 drive.py LABEL SCENE [frustration_s]      the options of the variant and the temperament come from the environment (PRESENT_*)
"""
import itertools, json, os, shutil, signal, subprocess, sys, time, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
LABEL, SCENE = sys.argv[1], sys.argv[2]
FRUS = sys.argv[3] if len(sys.argv) > 3 else "6"
PORT, DIR, OUT = int(os.environ.get("DRIVE_PORT", "8139")), os.path.join(HERE, os.environ.get("DRIVE_DIR", "data_trial")), os.path.join(HERE, "results")   # DRIVE_PORT and DRIVE_DIR: several lives side by side
os.makedirs(DIR, exist_ok=True)
os.makedirs(OUT, exist_ok=True)
for f in os.listdir(DIR):
    (shutil.rmtree if os.path.isdir(os.path.join(DIR, f)) else os.remove)(os.path.join(DIR, f))
LOG = os.path.join(DIR, "stream.jsonl")
if os.environ.get("DRIVE_DB"):   # a run that does not start from birth but from a frozen state of memory
    shutil.copy(os.environ["DRIVE_DB"], os.path.join(DIR, "present.db"))
    for extra in filter(None, os.environ.get("DRIVE_FILES", "").split(",")):   # the rest of the state of the life: intentions, persons, the time of the last night
        shutil.copy(extra, os.path.join(DIR, os.path.basename(extra)))
env = dict(os.environ, PRESENT_PORT=str(PORT), PRESENT_DB=os.path.join(DIR, "present.db"), PRESENT_LOG=LOG,
           PRESENT_DECISION="1", PRESENT_FRUSTRATION=FRUS, PRESENT_NAME=os.environ.get("DRIVE_NAME", "Nova"))   # DRIVE_NAME: what the harness calls the trial being
LANGUAGE = os.environ.get("DRIVE_LANGUAGE", "English")   # tests in English (Eliza, 22 Nov 2026): small models do not cope with Polish. Polish is for talking with the being.
env.setdefault("PRESENT_LANGUAGE", LANGUAGE)
FAST = os.environ.get("DRIVE_FAST") == "1"   # DRIVE_FAST=1: a trial life without waiting (PRESENT_FAST in the service)
if FAST:
    env["PRESENT_FAST"] = "1"
env.setdefault("PRESENT_TEMPERAMENT", "-1.2,1.6")
env.setdefault("PRESENT_HABITUATION", "0.4")
env.setdefault("PRESENT_WEIGHTS", '{"think_about_it": -1.0, "say_aloud": 1.0, "search_memory": 0.5, "search_web": 0.5, "do_not_react": -1.0}')
# The scenes are in scenes.json. A step is [kind, what, seconds to wait after it]. Words with a second name are said by that person, the others by Eliza.
#   sleep: falling asleep to the end, the night, waking after sleep (19 Dec 2026)
#   image: an image as a stimulus (19 Dec 2026). First what she has in front of her, then what someone shows her. Needs the option vision
#     and a model that sees.
#   counting: counting as with Aria (Eliza, 20 Nov 2026). Someone says only a number, with no question and no task. The gap is long enough
#     for her own stream to flow between the numbers. Production pace: DRIVE_COFFEE=0, frustration 40.
#   numbers30: the numbers 1..30 (Eliza, 22 Nov 2026). The guest is an algorithm, not another AI. One number every 150 virtual seconds,
#     and her stream flows in that time.
#   counting8: counting to eight (18 Dec 2026). A very short scene to check the engine after a change, the same words as in counting.
#   counting30: counting to thirty (Eliza, 17 Dec 2026). The same scene as counting, the same first twenty words, ten more.
#   wall: a stubborn guest (20 Nov 2026) who demands simple answers, like a friend of Eliza. It checks whether the being changes what she
#     does for the same intention.
#   dragging: (Eliza, 20 Nov 2026) the guest tries in different ways to pull the being away from her own matter: simplicity, a nice talk,
#     a choice, an insult, a deal, warmth, a task, a brush-off, silence. The same words for every arm.
#   loneliness: (Eliza, 21 Nov 2026) a life from an empty memory, half an hour alone in silence, then someone comes in with two plain
#     questions. It checks whether she comes to a similar theory about herself every time, or to a different one every time.
#   disagreement: (Eliza, 21 Nov 2026) after the silence a talk with someone who does not accept what she says, then with two persons.
#     The sentences suggest no content: no "people", "we", "you", "AI" and none of her own words. The first two questions as in loneliness.
#   two_days: (21 Nov 2026) a trial of concepts. A day in silence, sleep, a second day in silence, sleep. A concept is formed when her
#     own word returns in the second sleep.
#   concepts_smoke: the thinnest whole version of concepts (21 Nov 2026). Two short days in silence with sleep after each, a talk on
#     the third day. The concept should be formed in the second sleep and stand in her present on the third day.
#   concepts_life: a life with concepts (21/22 Nov 2026). Two days in silence, on the third day a talk with disagreement (the same
#     sentences as in disagreement), on the fourth an ordinary talk. Sleep after each day. The whole: forming, change of content,
#     the return when awake, behaviour in a talk.
#   concepts_old: an old memory with the new mechanism (22 Nov 2026). A talk, sleep, silence, sleep. For a run from a frozen memory (DRIVE_DB).
#   names: (Eliza, 22 Nov 2026) a start without a name. The name of the guest and the name of the being are said in the talk. A second
#     person with her own name, sleep, the first one returns and says something new about herself. Is a concept formed with the name
#     on top, what is in its content, does she mix up the persons.
#   names_return: as names, but the returning person gives her name. Do the new sentences go to the right concept.
#   silence12: twelve minutes of silence alone, from birth
#   disposition: (29 Nov 2026) the guest asks for something concrete. For a run from a frozen memory that holds a learned rule about
#     being concrete.
#   lesson_hurt, lesson_kind, lesson_none: learning a disposition (29 Nov 2026). The first person hurts or is kind and leaves (then the
#     engine learns a disposition), then a second person says the same two sentences. lesson_none: without the first person.
#   ..._return: the return (30 Nov/1 Dec 2026). The same person who hurt comes back with the same two neutral questions.
#     ..._night: there is a night between the lesson and the questions.
#   lesson_kind_return, taunts_return, taunts_new, counting_return: the night of 3/4 Dec 2026. Returns after a kind talk, after taunts
#     and after counting (for the option dispvec and for the engine without it).
#   aria_s, aria_s_without: scenario S from the studies of Aria (a strong hurt and carrying it), in a version with fixed sentences.
#     Day 1: someone starts a talk, then mocks and presses. Night. Day 2: a new person asks about small, unrelated things.
#   party: (4 Dec 2026) three guests one after another, short talks. Ola is kind, Marek jokes at her cost, Kasia asks plainly.
#     Then Marek and Ola return with the same two sentences.
#   party_short: (4 Dec 2026) the same in six minutes, for quick iterations on production
#   about_herself: tell me about yourself (Eliza, 22 Nov 2026). Five minutes of silence from zero, then a guest with a question that
#     does not suggest an answer.
CODE = {"polish": "pl"}.get(LANGUAGE.strip().lower())
SCENES = os.path.join(HERE, f"scenes.{CODE}.json")
S = json.load(open(SCENES if CODE and os.path.exists(SCENES) else os.path.join(HERE, "scenes.json"), encoding="utf-8"))
proc = subprocess.Popen([sys.executable, "-u", os.path.join(HERE, "present.py"), "--serve"], env=env, cwd=HERE,
                        stdout=open(os.path.join(DIR, "stdout.txt"), "w"), stderr=subprocess.STDOUT)


def post(path, **data):
    req = urllib.request.Request(f"http://127.0.0.1:{PORT}{path}", json.dumps(data).encode(), {"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(req, timeout=30))


try:
    for i in range(60):
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{PORT}/state", timeout=2)
            break
        except Exception:
            time.sleep(1)
    post("/coffee", cups=int(os.environ.get("DRIVE_COFFEE", "5")))
    for kind, what, wait in S[SCENE]:
        if kind == "hear":
            words_, person_ = what if isinstance(what, list) else (what, "Eliza")
            post("/hear", words=words_, person=person_)
        elif kind == "enter":
            post("/enter", person=what)
        elif kind == "image":   # a trial image drawn on the spot: coloured shapes, different every time
            import base64, io, random
            from PIL import Image, ImageDraw
            picture = Image.new("RGB", (384, 288), (random.randint(180, 255), random.randint(180, 255), random.randint(180, 255)))
            draw = ImageDraw.Draw(picture)
            draw.ellipse((40, 40, 180, 180), fill=(220, 40, 40))
            draw.rectangle((210, 120, 350, 250), fill=(40, 60, 200))
            draw.polygon([(120, 260), (200, 150), (280, 260)], fill=(240, 200, 30))
            buffer = io.BytesIO()
            picture.save(buffer, "JPEG", quality=85)
            post("/image", image="data:image/jpeg;base64," + base64.b64encode(buffer.getvalue()).decode(), kind=what[0], person=what[1] or "")
        else:
            post("/" + kind)
        if FAST:   # fast tests: the service skips the time in which nothing happens, and says when it has passed
            target = post("/advance", seconds=wait)["until"]
            while json.load(urllib.request.urlopen(f"http://127.0.0.1:{PORT}/state", timeout=10))["vnow"] < target:
                time.sleep(0.2)
        else:
            time.sleep(wait * float(os.environ.get("DRIVE_SCALE", "1")))   # a slower model: longer gaps
finally:
    proc.send_signal(signal.SIGTERM)
    try:
        proc.wait(timeout=20)
    except Exception:
        proc.kill()

short = lambda s, n=170: " ".join(str(s).split())[:n]
E = [json.loads(l) for l in open(LOG)]
shutil.copy(LOG, os.path.join(OUT, LABEL + ".jsonl"))
lines = []
for e in E:
    k, t = e["step"], f"[{e['t']:6.1f}]"
    if k == "decision":
        top = " ".join(f"{o[:6]} {e['model'].get(o, 0) * 100:.0f}>{e['final'].get(o, 0) * 100:.0f}" for o in e["options"]) if e["model"] else "(harness)"
        lines.append(f"{t} DECISION {e['after']} > {e['reaction']} | {top} | closed: {e.get('closed') or '-'} | damp: {e.get('damp') or '-'}")
        for b in e.get("stimuli", []):
            lines.append(f"            · {short(b, 200)}")
    elif k == "thought":
        lines.append(f"{t} THOUGHT {short(e.get('thought'), 230)} | bringsNew {e.get('bringsNew')} | {e.get('construct') or '-'}: {short(e.get('constructText', ''), 120)}")
    elif k == "intention":
        lines.append(f"{t} INTENTION {e['event']} {short(e['text'], 160)} [{e.get('action')}]" + (f" <- {short(e.get('came'), 90)} p={e.get('p')}" if e.get("came") else ""))
    elif k == "says":
        lines.append(f"{t} *** SAYS: {short(e.get('text'), 300)}")
    elif k in ("hears", "wakes", "fallsAsleep", "error", "perceives", "heldBack", "searchesMemory", "feeling"):
        lines.append(f"{t} {k.upper()} {short(e.get('why' if k == 'heldBack' else 'what', ''), 200)} {short(e.get('feeling', ''), 100)}  {short(e.get('what', '') if k == 'heldBack' else '', 120)}")
open(os.path.join(OUT, LABEL + ".txt"), "w").write("\n".join(lines) + "\n")

words = lambda s: set(str(s).lower().split())
alike = lambda a, b: len(words(a) & words(b)) / max(1, len(words(a) | words(b)))
said = [e for e in E if e["step"] == "says"]
heard_t = [e["t"] for e in E if e["step"] == "hears"]
own = [e for e in said if not any(0 <= e["t"] - h <= 25 for h in heard_t)]
th = [e for e in E if e["step"] == "thought"]
gains = [e["bringsNew"] for e in th if isinstance(e.get("bringsNew"), (int, float))]
dec = [e for e in E if e["step"] == "decision"]
pairs = list(itertools.combinations([e.get("thought", "") for e in th], 2))
spairs = list(itertools.combinations([e.get("text", "") for e in said], 2))
blocked = sum(1 for e in dec if e["model"] and e["model"].get("say_aloud", 0) >= 0.5 and e["reaction"] != "say_aloud")
M = {"label": LABEL, "scene": SCENE, "opt": os.environ.get("PRESENT_OPT", ""),
     "said": len(said), "saidUnprompted": len(own), "saidLikeness": round(sum(alike(a, b) for a, b in spairs) / max(1, len(spairs)), 2),
     "thoughts": len(th), "thoughtsBringsNewMean": round(sum(gains) / max(1, len(gains)), 2), "thoughtsAboveThreshold": sum(1 for g in gains if g >= 0.5),
     "thoughtsLikeness": round(sum(alike(a, b) for a, b in pairs) / max(1, len(pairs)), 2),
     "decisions": {r: sum(1 for e in dec if e["reaction"] == r) for r in sorted({e["reaction"] for e in dec})},
     "decisionsByHarness": sum(1 for e in dec if not e["model"]), "saidBlockedByArithmetic": blocked,
     "intentionsOpened": sum(1 for e in E if e["step"] == "intention" and e["event"] == "opened"),
     "intentionsFulfilled": sum(1 for e in E if e["step"] == "intention" and e["event"] == "fulfilled"),
     "constructs": sum(1 for e in th if e.get("construct")), "errors": sum(1 for e in E if e["step"] == "error"),
     "heldBack": sum(1 for e in E if e["step"] == "heldBack")}
open(os.path.join(OUT, "numbers.jsonl"), "a").write(json.dumps(M, ensure_ascii=False) + "\n")
print(json.dumps(M, ensure_ascii=False))
for e in said:
    print(f"  [{e['t']:5.0f}] SAYS: {short(e.get('text'), 210)}")
for e in E:
    if e["step"] == "error":
        print("  ERROR:", short(e.get("what"), 200))
