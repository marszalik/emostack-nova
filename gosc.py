"""Gość na żywo (Eliza, 22.11.2026: w strojeniu gościa gra Claude). Istota próbna na osobnym porcie, w szybkim czasie.

  python3 gosc.py start ETYKIETA [zero|imie] [dodatkowe,opcje]   uruchamia usługę próbną (czysta istota)
  python3 gosc.py wake | sleep | leave                           zdarzenie
  python3 gosc.py enter Osoba
  python3 gosc.py say "słowa" [Osoba]                            mówi i od razu pokazuje, co się działo przez SEK sekund życia
  python3 gosc.py wait SEK                                       tyle sekund życia mija (bez czekania tam, gdzie nic się nie dzieje)
  python3 gosc.py read                                           co się działo od ostatniego czytania
  python3 gosc.py stop                                           kończy, zapis trafia do noc_wyniki/ETYKIETA.jsonl

Zmienna GOSC_SEK (domyślnie 45): ile sekund życia mija po say."""
import json, os, shutil, signal, subprocess, sys, time, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
PORT, DIR, OUT = 8139, os.path.join(HERE, "data_proba"), os.path.join(HERE, "noc_wyniki")
STATE = os.path.join(DIR, "gosc.json")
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
    lines = [json.loads(l) for l in open(os.path.join(DIR, "strumien.jsonl"))]
    new, st["read"] = lines[st["read"]:], len(lines)
    json.dump(st, open(STATE, "w"))
    for e in new:
        k, t = e.get("krok"), f"[{e['t']:6.0f}]"
        if k == "MÓWI":
            print(f"{t} NOVA{'' if e.get('do') and e.get('do') != 'None' else ' (do nikogo)'}: {e.get('tekst')}")
        elif k == "słyszy":
            print(f"{t} GOŚĆ ({e.get('od')}): {e.get('co')}")
        elif k == "myśl":
            print(f"{t}    myśl: {e.get('mysl', '')[:260]}")
        elif k == "uczucie" and "walencja" in e:
            print(f"{t}    sygnał {e['walencja']:+.2f}: {str(e.get('co'))[:110]}  <- {str(e.get('cel'))[:90]}")
        elif k == "postrzega":
            print(f"{t}    poczuła: {str(e.get('uczucie'))[:140]}")
        elif k == "decyzja" and e.get("wynik"):
            top = sorted(e["wynik"].items(), key=lambda x: -x[1])[:3]
            print(f"{t}    decyzja ({e.get('po')}): {e.get('wybrana')}  [{', '.join(f'{o} {v:.2f}' for o, v in top)}]")
        elif k == "pojęcie":
            print(f"{t}    POJĘCIE {e.get('zdarzenie')}: {e.get('co')} {('| ' + e.get('tresc', '')[:240]) if e.get('tresc') else ''}")
        elif k == "konstrukt":
            print(f"{t}    zostaje: {str(e.get('co'))[:170]}")
        elif k == "intencja" and e.get("zdarzenie") in ("opened", "fulfilled"):
            print(f"{t}    intencja {e['zdarzenie']}: {str(e.get('co'))[:120]} | znak: {str(e.get('znak'))[:100]}")
        elif k == "szuka":
            print(f"{t}    szuka w pamięci: {str(e.get('co'))[:140]}")
        elif k in ("budzi się", "zasypia", "błąd", "noc"):
            print(f"{t} [{k}] {str(e.get('co', ''))[:200]}")


cmd = sys.argv[1]
if cmd == "start":
    label, birth = sys.argv[2], (sys.argv[3] if len(sys.argv) > 3 else "zero")
    extra = sys.argv[4] if len(sys.argv) > 4 else ""
    os.makedirs(DIR, exist_ok=True)
    for f in os.listdir(DIR):
        (shutil.rmtree if os.path.isdir(os.path.join(DIR, f)) else os.remove)(os.path.join(DIR, f))
    env = dict(os.environ, PRESENT_PORT=str(PORT), PRESENT_DB=os.path.join(DIR, "present.db"), PRESENT_LOG=os.path.join(DIR, "strumien.jsonl"),
               PRESENT_DECISION="1", PRESENT_LANGUAGE=os.environ.get("GOSC_JEZYK", "English"), PRESENT_FRUSTRATION="40", PRESENT_NAME="she" if birth == "zero" else "Nova", PRESENT_FAST="1",
               PRESENT_BIRTH="narodziny_zero.json" if birth == "zero" else "narodziny_imie.json", PRESENT_STILL="600", PRESENT_TEMPERAMENT="0,1.3",
               PRESENT_HABITUATION="0.4", PRESENT_OPT=BASE + ("," + extra if extra else ""), PRESENT_DUMP=os.path.join(OUT, label + "_dump.jsonl"),
               PRESENT_WEIGHTS='{"think_about_it": -1.0, "say_aloud": 1.0, "search_memory": 0.5, "search_web": 0.5, "do_not_react": -1.0}')
    if os.environ.get("GOSC_MODEL") == "haiku45":   # model przez API: klucz z pliku, losowania zamiast prawdopodobieństw
        env.update(PRESENT_KEY_FILE=os.environ.get("GOSC_KEY_FILE", "claude_key.md"), PRESENT_SAMPLE_CHOICE="5", PRESENT_BASE="https://api.anthropic.com/v1",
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
    print("działa:", label, "| narodziny:", birth, "| opcje dodatkowe:", extra or "brak")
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
    wait(float(os.environ.get("GOSC_SEK", "45")))
    read()
elif cmd == "image":   # python3 gosc.py image PLIK [sekundy]: obraz pojawia się w polu widzenia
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
    shutil.copy(os.path.join(DIR, "strumien.jsonl"), os.path.join(OUT, st["label"] + ".jsonl"))
    shutil.copy(os.path.join(DIR, "present.db"), os.path.join(OUT, st["label"] + ".db"))
    print("zapis:", os.path.join(OUT, st["label"] + ".jsonl"))
