"""A live guest (Eliza, 22 Nov 2026: in tuning, the guest is played by Claude). A trial being on its own port, in fast time.

  python3 guest.py start LABEL [zero|name] [extra,options]   starts the trial service (a clean being)
  python3 guest.py wake | sleep | leave                      an event
  python3 guest.py enter Person
  python3 guest.py say "words" [Person]                      says the words and shows at once what happened during SECONDS seconds of the life
  python3 guest.py wait SECONDS                              that many seconds of the life pass (no waiting where nothing happens)
  python3 guest.py read                                      what happened since the last reading
  python3 guest.py stop                                      ends, the record goes to results/LABEL.jsonl

The variable GUEST_SECONDS (default 45): how many seconds of the life pass after say."""
import json, os, shutil, signal, subprocess, sys, time, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
PORT, DIR, OUT = 8139, os.path.join(HERE, "data_trial"), os.path.join(HERE, "results")
STATE = os.path.join(DIR, "guest.json")
BASE = "hab2,softgain,constructs,said,ownapp,alike,smallquery,sameopts,body,vessel,nameless,sign,tries,wane,press,shelve,concepts,conceptsawake,fed,novel,letrepeat,newthought"


def post(path, **data):
    r = urllib.request.Request(f"http://127.0.0.1:{PORT}{path}", json.dumps(data).encode(), {"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(r, timeout=30))


def state():
    return json.load(urllib.request.urlopen(f"http://127.0.0.1:{PORT}/state", timeout=10))


def wait(seconds):
    target = post("/advance", seconds=seconds)["until"]
    while state()["vnow"] < target:
        time.sleep(0.2)


def read():
    st = json.load(open(STATE))
    lines = [json.loads(l) for l in open(os.path.join(DIR, "stream.jsonl"))]
    new, st["read"] = lines[st["read"]:], len(lines)
    json.dump(st, open(STATE, "w"))
    for e in new:
        k, t = e.get("step"), f"[{e['t']:6.0f}]"
        if k == "says":
            print(f"{t} NOVA{'' if e.get('to') and e.get('to') != 'None' else ' (to nobody)'}: {e.get('text')}")
        elif k == "hears":
            print(f"{t} GUEST ({e.get('from')}): {e.get('what')}")
        elif k == "thought":
            print(f"{t}    thought: {e.get('thought', '')[:260]}")
        elif k == "feeling" and "valence" in e:
            print(f"{t}    signal {e['valence']:+.2f}: {str(e.get('what'))[:110]}  <- {str(e.get('about'))[:90]}")
        elif k == "perceives":
            print(f"{t}    felt: {str(e.get('feeling'))[:140]}")
        elif k == "decision" and e.get("final"):
            top = sorted(e["final"].items(), key=lambda x: -x[1])[:3]
            print(f"{t}    decision ({e.get('after')}): {e.get('reaction')}  [{', '.join(f'{o} {v:.2f}' for o, v in top)}]")
        elif k == "concept":
            print(f"{t}    CONCEPT {e.get('event')}: {e.get('what')} {('| ' + e.get('content', '')[:240]) if e.get('content') else ''}")
        elif k == "construct":
            print(f"{t}    remains: {str(e.get('what'))[:170]}")
        elif k == "intention" and e.get("event") in ("opened", "fulfilled"):
            print(f"{t}    intention {e['event']}: {str(e.get('text'))[:120]} | sign: {str(e.get('sign'))[:100]}")
        elif k == "searchesMemory":
            print(f"{t}    searches memory: {str(e.get('what'))[:140]}")
        elif k == "night":
            print(f"{t} [{k}] joined {e.get('joined')}, forgotten {e.get('forgotten')}")
        elif k in ("wakes", "fallsAsleep", "error"):
            print(f"{t} [{k}] {str(e.get('what', ''))[:200]}")


cmd = sys.argv[1]
if cmd == "start":
    label, birth = sys.argv[2], (sys.argv[3] if len(sys.argv) > 3 else "zero")
    extra = sys.argv[4] if len(sys.argv) > 4 else ""
    os.makedirs(DIR, exist_ok=True)
    for f in os.listdir(DIR):
        (shutil.rmtree if os.path.isdir(os.path.join(DIR, f)) else os.remove)(os.path.join(DIR, f))
    env = dict(os.environ, PRESENT_PORT=str(PORT), PRESENT_DB=os.path.join(DIR, "present.db"), PRESENT_LOG=os.path.join(DIR, "stream.jsonl"),
               PRESENT_DECISION="1", PRESENT_LANGUAGE=os.environ.get("GUEST_LANGUAGE", "English"), PRESENT_FRUSTRATION="40", PRESENT_NAME="she" if birth == "zero" else "Nova", PRESENT_FAST="1",
               PRESENT_BIRTH="birth_zero.json" if birth == "zero" else "birth_name.json", PRESENT_STILL="600", PRESENT_TEMPERAMENT="0,1.3",
               PRESENT_HABITUATION="0.4", PRESENT_OPT=BASE + ("," + extra if extra else ""), PRESENT_DUMP=os.path.join(OUT, label + "_dump.jsonl"),
               PRESENT_WEIGHTS='{"think_about_it": -1.0, "say_aloud": 1.0, "search_memory": 0.5, "search_web": 0.5, "do_not_react": -1.0}')
    if os.environ.get("GUEST_MODEL") == "haiku45":   # a model through an API: the key from a file, draws instead of probabilities
        env.update(PRESENT_KEY_FILE=os.environ.get("GUEST_KEY_FILE", "claude_key.md"), PRESENT_SAMPLE_CHOICE="5", PRESENT_BASE="https://api.anthropic.com/v1",
                   PRESENT_MODEL_NAME="claude-haiku-4-5")
    if os.path.exists(env["PRESENT_DUMP"]):
        os.remove(env["PRESENT_DUMP"])
    proc = subprocess.Popen([sys.executable, "-u", os.path.join(HERE, "present.py"), "--serve"], env=env, cwd=HERE,
                            stdout=open(os.path.join(OUT, label + "_stdout.txt"), "w"), stderr=subprocess.STDOUT, start_new_session=True)
    json.dump({"label": label, "pid": proc.pid, "read": 0}, open(STATE, "w"))
    for _ in range(60):
        try:
            state()
            break
        except Exception:
            time.sleep(1)
    post("/coffee", cups=0)
    print("running:", label, "| birth:", birth, "| extra options:", extra or "none")
elif cmd in ("wake", "sleep", "leave"):
    post("/" + cmd)
    wait(float(sys.argv[2]) if len(sys.argv) > 2 else 20)
    read()
elif cmd == "enter":
    post("/enter", person=sys.argv[2])
    wait(float(sys.argv[3]) if len(sys.argv) > 3 else 20)
    read()
elif cmd == "say":
    post("/hear", words=sys.argv[2], person=sys.argv[3] if len(sys.argv) > 3 else "Eliza")
    wait(float(os.environ.get("GUEST_SECONDS", "45")))
    read()
elif cmd == "image":   # python3 guest.py image FILE [seconds]: an image appears in the field of view
    import base64
    raw = open(sys.argv[2], "rb").read()
    post("/image", image="data:image/jpeg;base64," + base64.b64encode(raw).decode())
    wait(float(sys.argv[3]) if len(sys.argv) > 3 else 60)
    read()
elif cmd == "wait":
    wait(float(sys.argv[2]))
    read()
elif cmd == "read":
    read()
elif cmd == "stop":
    st = json.load(open(STATE))
    try:
        os.kill(st["pid"], signal.SIGTERM)
    except ProcessLookupError:
        pass
    time.sleep(2)
    shutil.copy(os.path.join(DIR, "stream.jsonl"), os.path.join(OUT, st["label"] + ".jsonl"))
    shutil.copy(os.path.join(DIR, "present.db"), os.path.join(OUT, st["label"] + ".db"))
    print("record:", os.path.join(OUT, st["label"] + ".jsonl"))
