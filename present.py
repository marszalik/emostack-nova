"""The present: strumień, który żyje sam, na klonie silnika EmoStack (emostack/, PRESENT_ZMIANY.md).

Pętla poznawcza i pamięć są silnika: reakcja to tura silnika (ocena chwili, odpowiedź, introspekcja z reakcji,
gdy istota zatrzyma się, żeby pomyśleć), introspekcja niezależna to refleksja silnika, pamięć długa to hipokamp,
slot, dyspozycje i ostatnie dni silnika. Własne są tylko: zegar, kolejka zmysłów, jeden strumień kroków,
introspekcje, które ruszają same w ciszy, usypianie i budzenie triggerem, podgląd dla strony owcy.

Uruchom:  python3 present.py            (klawiatura)
          python3 present.py --serve    (usługa HTTP dla strony owcy, port PRESENT_PORT, domyślnie 8134)
Polecenia: /wejdz Imię   /wyjdz   /spij   /obudz   /koniec
Każdy inny wiersz to słowa gościa, który jest w środku.
"""
import json, os, re, sqlite3, sys, threading, time, urllib.parse, urllib.request
import base64, io
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler

_realtime = time


class _Time:
    """Zegar usługi. Zwykle to po prostu czas. Z PRESENT_FAST=1 (szybkie testy, Eliza 22.11.2026) czekanie, w którym
    nic się nie dzieje, jest przeskakiwane: wątek strumienia nie śpi, tylko przesuwa zegar, a wszystko, co zapisuje czas
    (zapisy, intencje, cisza, log), widzi go tak, jakby minął. Przeskakuje tylko do granicy, którą wyznacza /advance,
    żeby zegar nie uciekł, gdy nikt nie prowadzi testu. Wywołania modelu trwają tyle, ile trwają."""
    fast = os.environ.get("PRESENT_FAST") == "1"
    skipped = 0.0
    until = 0.0

    def time(self):
        return _realtime.time() + self.skipped

    def sleep(self, seconds):
        if self.fast and threading.current_thread().name == "strumien" and self.time() + seconds <= self.until:
            self.skipped += seconds
            try:
                MIND.time.advance(seconds)
                with P.lock:
                    P.state["siła"] = round(P.state["siła"] * 0.9955 ** seconds, 4)   # to, co zegar zrobiłby przez ten czas
            except NameError:
                pass
            _realtime.sleep(0.0005)
        else:
            _realtime.sleep(seconds)


time = _Time()

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from emostack.core.config import config as engineConfig      # noqa: E402  (klon silnika z tego katalogu)
from emostack.runtime.engine import engine                   # noqa: E402

NAME = os.environ.get("PRESENT_NAME", "Nova")
PORT = int(os.environ.get("PRESENT_PORT", "8134"))
LOG = os.environ.get("PRESENT_LOG", os.path.join(HERE, "strumien.jsonl"))
DB = os.environ.get("PRESENT_DB", os.path.join(HERE, "data", "present.db"))
BASE = os.environ.get("PRESENT_BASE", "http://127.0.0.1:8910/v1")
MODEL_NAME = os.environ.get("PRESENT_MODEL_NAME", "gemma-4-e4b")
FACES = ("ciekawosc czulosc lek nieufnosc radosc rozbawienie smutek spokoj tesknota ulga uraza wycofanie "
         "zaklopotanie zamyslenie zaskoczenie zlosc zmeczenie").split()

FIRST_THOUGHT = 10       # po ilu sekundach ciszy rusza pierwsza introspekcja


MIN_PAUSE, MAX_PAUSE = 10, 300   # granice zegara: nie częściej niż co 10 s, nie rzadziej niż co 5 minut


def pause():
    """Przerwa po łańcuchu introspekcji. Tempo wynika z istoty, nie z zegara (Eliza, 15.11): stan wyznacza
    rytm (silne uczucie przynosi myśli często, spokój rzadko, a siła sama słabnie z czasem), uwaga może
    wyciszyć wcześniej (gdy introspekcja nie widzi nic, co się wyróżnia, przerwa się wydłuża)."""
    with P.lock:
        strength, act, cups = P.state["siła"], P.lastAct, P.coffee
    seconds = MIN_PAUSE + (1.0 - max(0.0, min(1.0, strength))) * 110
    if act in ("none", "end"):
        seconds *= 2
    seconds /= 1 + cups                  # kawa (Eliza, 15.11): każdy kubek skraca przerwy
    return max(MIN_PAUSE / (1 + cups), min(MAX_PAUSE, seconds))


PROFILE = {"baseUrl": BASE, "apiKey": "none", "model": MODEL_NAME, "jsonMode": "jsonSchema", "maxTokens": 2048,
           "timeoutSeconds": 180, "extraBody": {"chat_template_kwargs": {"enable_thinking": False}}}
if os.environ.get("PRESENT_KEY_FILE"):   # model przez API (testy innych modeli, Eliza 22.11.2026): klucz czytany z pliku, nigdzie nie wypisywany
    _found = re.search(r"sk-[A-Za-z0-9_\-]{20,}", open(os.environ["PRESENT_KEY_FILE"]).read())
    PROFILE = dict(PROFILE, apiKey=_found.group(0) if _found else "none", extraBody={}, timeoutSeconds=240)
os.makedirs(os.path.dirname(DB), exist_ok=True)
MIND = engine(engineConfig({
    "databasePath": DB, "processor": PROFILE,
    "embedder": {"baseUrl": "http://127.0.0.1:8897/v1", "apiKey": "none", "model": "nomic-embed-text-v1.5"},
    # myśl jako reakcja (Eliza, 17.11): widzi teraźniejszość jak reakcja, JSON z jedną listą reakcji.
    # PRESENT_THOUGHT=stare wraca do dawnej introspekcji (follows/next).
    # PRESENT_DECISION=1 (Eliza, 18.11): jeden krok decyzji po każdym bodźcu i po każdej myśli; myśl nie wybiera sama.
    "parameters": {"fastTurn": True, "quietThoughts": 0, "focusSize": int(os.environ.get("PRESENT_FOCUS", "4")),   # ile wpisów mieści uwaga (Eliza, 22.11.2026: szerzej)
                   "recentCount": int(os.environ.get("PRESENT_FOCUS", "4")) + 1, "decisionStep": os.environ.get("PRESENT_DECISION", "") == "1",
                   **({} if os.environ.get("PRESENT_THOUGHT", "one") == "stare" else
                      {"thoughtSeesPresent": True, "thoughtAsReaction": os.environ.get("PRESENT_THOUGHT", "one")})}}))


from emostack.core.promptTemplate import promptTemplate   # noqa: E402
LANG_FILE = os.path.join(os.path.dirname(DB), "jezyk.txt")


def setLanguage(language=None):
    """Język, w którym owca pisze wszystko (Eliza, 19.11): jedna zmienna dla każdego promptu. Pusty = wyłączone,
    wtedy każdy prompt ma własną regułę jak dotąd. Ustawiany z panelu (plik), domyślnie z PRESENT_LANGUAGE."""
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


class Present:
    """To, co strona widzi z the present. Same pojemniki chwili (focus, stan, slot) trzyma silnik."""

    def __init__(self):
        self.lock = threading.RLock()
        self.who = None                 # kto ostatnio mówił albo wszedł (dla myśli z osobą obok)
        self.people = {}                # osoba -> rozmowa w silniku; kilka osób naraz, jak w silniku
        self.perceived = {}             # osoba -> postrzeżone i odczute bodźce, jeszcze bez odpowiedzi
        self.waiting = []
        self.lastOutside = time.time()
        self.lastStep = time.time()
        self.quietUntil = 0.0
        self.asleep = "--serve" in sys.argv   # usługa startuje uśpiona: budzi tylko trigger
        self.running = True
        self.state = {"uczucie": "spokój", "mina": "spokoj", "walencja": 0.0, "siła": 0.0}
        self.lastAct = ""               # akcja ostatniego kroku introspekcji
        self.coffee = 0                 # kubki kawy (0–5): przyspieszają myślenie, Nova o nich nie wie
        self.nightDone = True           # noc po uśpieniu już była (start: nic do porządkowania)
        self.unfolded = []              # myśli strumienia, które jeszcze nie są w „dziś”

    def tick(self):
        """Zegar co sekundę: siła uczucia słabnie (połowa w około 2,5 minuty)."""
        with self.lock:
            self.state["siła"] = round(self.state["siła"] * 0.9955, 4)

    def silence(self):
        return time.time() - self.lastOutside


P = Present()
P.heardLast = ""
T0 = time.time()
CALLS = []
EVENTS = []


# nameless (Eliza, 20.11.2026): owca nie dostaje imienia osoby. Rozpoznanie robi harness, jak słuch: ta sama osoba ma
# zawsze ten sam znak, a pamięć jest do niego przypięta. Model znaku nie widzi nigdy: wszystko, co do niego idzie,
# przechodzi przez render, który zamienia znak na "someone beside you". Imię jest treścią: owca je zna, jeśli je usłyszała.
from emostack.core.options import on as _on                  # noqa: E402
from emostack.core.processor import processor as _processor   # noqa: E402
SIGNS_FILE = os.path.join(os.path.dirname(DB), "osoby.json")
try:
    SIGNS = json.load(open(SIGNS_FILE))
except (OSError, ValueError):
    SIGNS = {}
NEAR = []   # znaki osób, które są teraz obok, w kolejności pojawienia się
NAMES_FILE = os.path.join(os.path.dirname(DB), "imiona.txt")


def setNames(given=None):
    """Czy owca dostaje imię osoby (Eliza, 20.11): przełącznik z panelu. True = imię jak dawniej, False = bez imion.
    Zapisany w pliku, domyślnie z opcji nameless."""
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


def near(who, there=True):
    s = sign(who)
    if there and s not in NEAR:
        NEAR.append(s)
    if not there and s in NEAR:
        NEAR.remove(s)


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


_processor.render = renderSigns   # nic nie zmienia w tekście, w którym nie ma znaku osoby


def _vessel():
    """Otwarte intencje w chwili decyzji: waga, ciśnienie i to, które dwie teraz do owcy docierają (do panelu przebiegu)."""
    try:
        i = MIND._intentions()
        now = i.now()
        rows = sorted(((i._pressure(h, now), h) for h in i.open), key=lambda x: -x[0])
        reach = [h for _, h in rows if now - h.acted >= i.feltFrom * i.frustrationSeconds][:2]
        return [{"co": renderSigns(h.text)[:200], "dzialanie": h.action, "waga": round(h.weight, 2), "cisnienie": round(p, 2),
                 "od_czynu": round(now - h.acted), "dociera": h in reach} for p, h in rows]
    except Exception:
        return []


def log(kind, **data):
    rec = {"t": round(time.time() - T0, 1), "krok": kind, **data}
    with open(LOG, "a") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    with P.lock:
        EVENTS.append(dict(rec, id=(EVENTS[-1]["id"] if EVENTS else 0) + 1, stan=dict(P.state)))   # numer rośnie zawsze: po przycięciu listy nie wraca do 501, bo panel bierze cofnięcie numeru za restart i odtwarza wszystko
        if len(EVENTS) > 600:
            del EVENTS[:-500]
    shown = data.get("tekst") or data.get("mysl") or data.get("co") or ""
    extra = {k: v for k, v in data.items() if k not in ("tekst", "mysl", "co")}
    print(f"[{rec['t']:7.1f}] {kind:<14} {shown}  {json.dumps(extra, ensure_ascii=False) if extra else ''}", flush=True)


def recorder(call):
    """Każde wywołanie modelu przez silnik: z odpowiedzi wyciągamy to, co przeszło przez strumień."""
    CALLS.append(time.time())
    if os.environ.get("PRESENT_DUMP"):   # pełne prompty każdego wywołania do pliku, do diagnozy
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
            P.state.update({"uczucie": str(emo["emo_summary"])[:80],
                            "walencja": float(emo.get("valence") or 0.0)})
        if purpose != "introspection":   # uczucie myśli idzie razem z myślą
            log("uczucie", co=str(emo["emo_summary"]), cel=purpose)
    if purpose == "decision" and data.get("reaction"):   # krok decyzji: rozkład modelu, matematyka, wylosowana reakcja
        P.lastAct = "end" if data["reaction"] == "do_not_react" else data["reaction"]
        log("decyzja", po=data.get("after", ""), wybrana=data["reaction"], opcje=data.get("options", []),
            intencje=_vessel(),
            model=data.get("model", {}), wynik=data.get("final", {}), skrzywienie=data.get("lean", {}),
            habituacja=data.get("habituation", 1.0), oslabione=data.get("damp", {}), zamkniete=data.get("closed", ""), wniosla=data.get("bringsNew"),
            prog=data.get("threshold"), podobienstwo=data.get("likeness"), podobnych=data.get("alikeLately"),
            bodzce=[f"{k}: {str(t)[:300]}" for k, t in data.get("stimuli", [])], bez_modelu=bool(data.get("byHarness")))
        return
    if purpose == "intention":
        log("intencja", zdarzenie=data.get("event", ""), co=str(data.get("text", "")), dzialanie=data.get("action", ""),
            czym=str(data.get("what", ""))[:200], waga=data.get("weight"), wiek=data.get("age"), wracala=data.get("returned"), otwartych=data.get("open"), znak=data.get("sign", ""), **({"odlozona": True} if data.get("kept") else {}),
            **({"dotarlo": str(data["came"])[:200], "p": data.get("p")} if data.get("came") else {}),
            **({"proba": str(data["did"])[:300], "przy": data.get("doing"), "p": data.get("p"), "prob": data.get("tries")} if data.get("did") else {}))
        return
    if purpose == "decisionTurn":   # threads: osobne pytanie o zmianę wątku
        log("wątek", zmiana=bool(data.get("turned")), udzial=data.get("share"), szansa=data.get("chance"), podobnych=data.get("alikeLately"),
            **({"ku": data.get("to"), "rozklad": data.get("spread"), "co": str(data.get("what", ""))[:200]} if data.get("turned") else {}),
            **({"wybor": data.get("chose"), "pragnien": data.get("wants"), "rozklad_pragnien": data.get("wantSpread")} if data.get("chose") is not None else {}))   # choosewant: jej własny wybór z listy pragnień
        return
    if purpose == "decisionNote":
        log("wstrzymane", co=str(data.get("why", "")), czym=str(data.get("what", "")))
        return
    if purpose == "decisionFeel":
        log("uczucie", co=str(data.get("feeling", "")), cel=("nowe: " if "is unlike the ones before it" in str(data.get("event", "")) else "złapała się: " if str(data.get("event", "")).startswith(("You almost", "You thought")) else "spełnione: " if " It has come: " in str(data.get("event", "")) else "zegar: ") + str(data.get("event", ""))[:160], walencja=data.get("valence"), sila=data.get("intensity"))
        return
    if purpose == "decisionIntend":
        return
    if purpose == "decisionWrite":
        if str(data.get("reaction", "")).startswith("search") and data.get("text"):
            log("szuka" if data["reaction"] == "search_memory" else "pyta świat", co=str(data["text"])[:200])
        return
    if purpose == "introspection" and data.get("thought") and "reaction" not in data and "create" in data:   # sama myśl
        emo = emo if isinstance(emo, dict) else {}
        create = data.get("create") if isinstance(data.get("create"), dict) else {}
        kind = str(create.get("type") or "")
        with P.lock:
            P.unfolded.append(str(data["thought"]))
        log("myśl", mysl=str(data["thought"]), uczucie=str(emo.get("emo_summary") or ""),
            wniosek=str(emo.get("conclusion") or ""), sama=True, wniosla=data.get("brings_new"),
            konstrukt=kind if kind.startswith("create_") and kind != "create_nothing" else "",
            konstrukt_tekst=str(create.get("text") or "")[:400])
        return
    if purpose == "introspection" and data.get("thought") and "reaction" in data:   # myśl jako reakcja
        emo = emo if isinstance(emo, dict) else {}
        reaction = str(data.get("reaction") or "")
        P.lastAct = "end" if reaction == "do_not_react" else reaction
        with P.lock:
            P.unfolded.append(str(data["thought"]))
        gain = data.get("brings_new")
        stopped = reaction == "think_about_it" and isinstance(gain, (int, float)) and gain < _reflection.minGain
        log("myśl", mysl=str(data["thought"]), uczucie=str(emo.get("emo_summary") or ""),
            wniosek=str(emo.get("conclusion") or ""), reakcja=reaction, czym=str(data.get("text") or "")[:600],
            **({"wniosla": gain, "prog": _reflection.minGain, "zatrzymana": stopped} if gain is not None else {}))
        return
    if purpose == "introspection" and data.get("thought"):
        nxt = data.get("next") if isinstance(data.get("next"), dict) else (
            data.get("action") if isinstance(data.get("action"), dict) else {})
        follows = data.get("follows") if isinstance(data.get("follows"), dict) else {}
        with P.lock:
            P.state.update({"uczucie": str(data.get("emo_summary") or P.state["uczucie"])[:80],
                            "walencja": float(data.get("valence") or 0.0)})
        P.lastAct = str(nxt.get("type") or "end")
        with P.lock:
            P.unfolded.append(str(data["thought"]))
        log("myśl", mysl=str(data["thought"]), wniosek=str(data.get("conclusion") or ""),
            akcja=str(nxt.get("type") or "end"), czym=str(nxt.get("text") or "")[:120],
            wynika=str(follows.get("type") or "none"), wynika_tekst=str(follows.get("text") or "")[:400])
    if purpose == "reply" and isinstance(data.get("action"), dict):
        a = data["action"]
        if a.get("type") in ("search", "think") and a.get("text"):
            log("szuka" if a["type"] == "search" else "zatrzymuje się", co=str(a["text"])[:160])


MIND.processor.addRecorder(recorder)
if MIND.parameters.get("decisionStep") and os.environ.get("PRESENT_FRUSTRATION"):   # liczba temperamentu: po ilu sekundach
    MIND._intentions().frustrationSeconds = float(os.environ["PRESENT_FRUSTRATION"])   # niespełnienie robi się wyraźne
if MIND.parameters.get("decisionStep") and os.environ.get("PRESENT_STILL"):   # cisza ma własny, wolniejszy zegar (Eliza, 22.11.2026: deprywacja wtedy, gdy triggery nie przychodzą)
    MIND._intentions().stillSeconds = float(os.environ["PRESENT_STILL"])
if MIND.parameters.get("decisionStep"):
    MIND._intentions().company = lambda: bool(P.people)   # company (Eliza, 22.11.2026): gdy ktoś jest obok, sama cisza nie boli


TEMP_FILE = os.path.join(os.path.dirname(DB), "temperament.json")   # temperament tego życia: ustawiony suwakami, ma pierwszeństwo przed środowiskiem
TEMP_RANGE = {"valenceBias": (-3.0, 3.0), "intensityAmplification": (0.2, 3.0), "frustrationSeconds": (5.0, 600.0),
              "stillSeconds": (30.0, 3600.0), "habituationStep": (0.05, 1.0)}


def tempValues():
    """Temperament jako liczby: jak odczuwa (przesunięcie, reaktywność), jak szybko niespełnienie i cisza zaczynają boleć, jak szybko nudzi się to samo."""
    t = MIND.being(NAME).temperament
    i = MIND._intentions() if MIND.parameters.get("decisionStep") else None
    return {"valenceBias": round(t.valenceBias, 3), "intensityAmplification": round(t.intensityAmplification, 3),
            "frustrationSeconds": round(i.frustrationSeconds, 1) if i else None, "stillSeconds": round(i.stillSeconds, 1) if i and i.stillSeconds else None,
            "habituationStep": round(i.habituationStep, 3) if i else None}


def setTemperament(values, save=True):
    """Zmiana na żywo. Liczby wchodzą w harness od następnego kroku, nic nie jest opisywane modelowi."""
    ok = {}
    for k, (lo, hi) in TEMP_RANGE.items():
        if values.get(k) is not None:
            ok[k] = max(lo, min(hi, float(values[k])))
    if "valenceBias" in ok or "intensityAmplification" in ok:
        now = MIND.being(NAME).temperament
        MIND.database.write("UPDATE beings SET valenceBias = ?, intensityAmplification = ? WHERE name = ?",
                            (ok.get("valenceBias", now.valenceBias), ok.get("intensityAmplification", now.intensityAmplification), NAME))
    if MIND.parameters.get("decisionStep"):
        i = MIND._intentions()
        i.temperament = MIND.being(NAME).temperament
        if "frustrationSeconds" in ok:
            i.frustrationSeconds = ok["frustrationSeconds"]
        if "stillSeconds" in ok:
            i.stillSeconds = ok["stillSeconds"]
        if "habituationStep" in ok:
            i.habituationStep = ok["habituationStep"]
            _reflection.habituationStep = ok["habituationStep"]
    if save:
        with open(TEMP_FILE, "w") as f:
            json.dump(tempValues(), f)
    return tempValues()


def temperament():
    """Temperament jako liczby w harnessie (Eliza, 18.11), nigdy jako opis charakteru dla modelu. Ze środowiska:
    PRESENT_TEMPERAMENT="walencja,reaktywność"  jak istota czuje: przesunięcie każdego uczucia i jego siła (silnik)
    PRESENT_HABITUATION=0.4                     ile zostaje z ciągu do tego samego działania po każdym powrocie
    PRESENT_WEIGHTS={"say_aloud": 1.0, ...}     przechył ku reakcjom w kroku decyzji (wykładnik)"""
    from emostack.being.Temperament import Temperament
    if os.environ.get("PRESENT_TEMPERAMENT"):
        bias, amplification = (float(x) for x in os.environ["PRESENT_TEMPERAMENT"].split(","))
        # the being is read anew from the store each time it is asked for, so the numbers must be kept there;
        # set on the object alone they were lost (found 19.11.2026: the temperament had never bent a feeling)
        MIND.database.write("UPDATE beings SET valenceBias = ?, intensityAmplification = ? WHERE name = ?", (bias, amplification, NAME))
    if MIND.parameters.get("decisionStep"):
        from emostack.processes.responding.ReplyContext import ReplyContext
        MIND._intentions().temperament = MIND.being(NAME).temperament
        MIND._intentions().being = NAME
        MIND._intentions().feltNow = lambda: P.state["siła"]   # naczynie: chcenie waży tyle, ile owca czuła, gdy powstało
        MIND._intentions().load(os.path.join(os.path.dirname(DB), "intencje.json"))
        wantsFromMemory()
        MIND._intentions().around = lambda: ((f"{', '.join(P.people)} is here with you, and nobody is speaking." if P.people else "Nobody is here with you.") +
                                             (f'\nThe words last said to you: "{P.heardLast}"' if P.heardLast else ""))
        ReplyContext.foundInWorld = staticmethod(lambda: MIND.foundLately())   # to, co właśnie znalazła w świecie, widzi też pisząc słowa
        ReplyContext.ownFeelings = staticmethod(lambda: MIND._intentions().felt())   # uczucia z zegara w stanie owcy
        if os.environ.get("PRESENT_HABITUATION"):
            MIND._intentions().habituationStep = float(os.environ["PRESENT_HABITUATION"])
            _reflection.habituationStep = float(os.environ["PRESENT_HABITUATION"])
        if os.environ.get("PRESENT_WEIGHTS"):
            MIND._deciding().weights = json.loads(os.environ["PRESENT_WEIGHTS"])
    if os.path.exists(TEMP_FILE):   # suwaki tego życia mają pierwszeństwo przed środowiskiem
        try:
            setTemperament(json.load(open(TEMP_FILE)), save=False)
        except Exception as error:
            log("błąd", co="temperament.json: " + repr(error)[:120])

SEARX = os.environ.get("PRESENT_SEARX", "http://127.0.0.1:8888/search")   # SearXNG Elizy (susel), tylko localhost


def people():
    """Imiona osób, które u Novy były: wycinane z zapytań, żeby nie wychodziły do wyszukiwarek."""
    try:
        names = {row[0] for row in sqlite3.connect(DB).execute("SELECT DISTINCT person FROM episodes") if row[0]}
    except sqlite3.Error:
        names = set()
    return names | set(P.people)


def webSearch(query):
    """Szukanie w internecie (Eliza, 15.11): Nova sama decyduje, że chce coś sprawdzić w świecie."""
    q = query
    for name in people():
        stem = name[:-1] if len(name) > 3 and name[-1].lower() in "aeiouy" else name
        q = re.sub(r"\b" + re.escape(stem) + r"\w*", "", q, flags=re.IGNORECASE)
    q = " ".join(q.split())[:200]
    if not q:
        return []
    url = SEARX + "?" + urllib.parse.urlencode({"q": q, "format": "json"})
    found, source = [], "wyszukiwarka"
    for attempt in range(2):   # jedyne działające źródło wyszukiwarki czasem odmawia; druga próba zwykle przechodzi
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
    log("szuka w internecie", co=q, znalazla=len(found), skad=source)
    return found


def wikipedia(q):
    """Drugie źródło, gdy wyszukiwarka nic nie zwróci: wstępy haseł Wikipedii (bez klucza), po polsku, potem po angielsku."""
    for lang in ("pl", "en"):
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


from emostack.runtime.reflection import reflection as _reflection   # noqa: E402
_reflection.webSearch = staticmethod(webSearch)
_reflection.heardLast = staticmethod(lambda: P.heardLast if P.people else "")   # język, w którym się do niej mówi


def chat(prompt):
    body = json.dumps({"model": MODEL_NAME, "messages": [{"role": "user", "content": prompt}], "max_tokens": 20,
                       "temperature": 0.2, "chat_template_kwargs": {"enable_thinking": False}}).encode()
    req = urllib.request.Request(BASE + "/chat/completions", body, {"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(req, timeout=60))["choices"][0]["message"]["content"]


def face():
    """Mina z uczucia, które silnik ostatnio zapisał (jak w owcy: model wybiera jedną z twarzy)."""
    if os.environ.get("PRESENT_KEY_FILE"):
        return   # mina jest dla panelu owcy; w życiach próbnych na modelu przez API jej nie liczymy
    being = MIND.being(NAME)
    found = MIND.assemblyFor(being).hippocampus.mostRecentlyFelt(1)
    if not found:
        return
    r = found[0]
    prompt = (f"A being feels this right now.\nFeeling: {r.feeling}\nConclusion: {r.conclusion}\n"
              f"Valence (-1 to 1): {r.valence:.2f}. Intensity (0 to 1): {r.intensity:.2f}.\n\n"
              f"Which facial expression shows it best? Choose one id: {', '.join(FACES)}.\nAnswer with the id only.")
    mina = "spokoj"
    try:
        answer = chat(prompt).strip().lower()
        mina = next((f for f in sorted(FACES, key=len, reverse=True) if f in answer), mina)
    except Exception as error:
        log("błąd", co="mina: " + repr(error)[:120])
    with P.lock:
        P.state.update({"mina": mina, "siła": round(float(r.intensity), 2), "walencja": round(float(r.valence), 2)})
    log("mina", co=mina)


# ---------- kroki strumienia ----------

def say(text, to=None):
    if _on("caughtreply") and MIND.parameters.get("decisionStep") and MIND._intentions().done(text, "reply"):
        MIND._intentions().catch("reply", text)   # caughtreply (Eliza, 4.12.2026): te same słowa jeszcze raz nie padają, wracają do niej jako zdarzenie
        log("złapana powtórka", tekst=text, do=to or P.who)
        return
    log("MÓWI", tekst=text, do=to or P.who)
    try:   # każde działanie niesie intencję (Eliza, 18.11): czego chciała, mówiąc to
        around = (f"hearing: {', '.join(sign(p) for p in P.people)} is here with you" if P.people else "hearing: nobody is here with you") + \
                 (f'\nThe words last said to you: "{P.heardLast}"' if P.people and P.heardLast else "")
        MIND.intend(NAME, "say_aloud", text, around)
    except Exception as error:
        log("błąd", co="intencja: " + repr(error)[:160])


def reaction(ev):
    """Tura silnika: ocena chwili, odpowiedź, a gdy istota zechce, introspekcja z reakcji."""
    t = time.time()
    who = ev["who"]
    if ev["kind"] == "wejscie":
        if who in P.people:
            MIND.leave(P.people.pop(who))
        near(who)
        P.people[who], out = MIND.open(NAME, sign(who))
        what = f"Wchodzi {who}."
        try:   # wejście to bodziec z zewnątrz jak słowa: zeruje bezruch i jest zestawiane z otwartymi chceniami
            MIND.arrived(NAME, f"{sign(who)} came in.")
        except Exception as error:
            log("błąd", co="intencja: " + repr(error)[:160])
    elif ev["kind"] == "mowa":
        if who not in P.people:
            near(who)
            P.people[who], _ = MIND.open(NAME, sign(who))
        out = MIND.hear(P.people[who], ev["text"])
        what = f"{who}: {ev['text']}"
    else:
        conversation = P.people.pop(who, None)
        left = P.perceived.pop(who, [])
        if conversation is not None and left:
            MIND.unanswered(conversation, left)
        near(who, False)
        out = MIND.leave(conversation) if conversation is not None else None
        what = f"{who} wychodzi."
        try:   # wyjście to trigger z zewnątrz jak wejście (Eliza, 22.11.2026): zeruje deprywację, jest zestawione z chceniami i owca się o nim dowiaduje
            MIND.arrived(NAME, f"{sign(who)} left.")
            MIND._intentions().notice(f"{sign(who)} has just left. Nobody is here with you now.")
            P.lastOutside, P.quietUntil = time.time() - FIRST_THOUGHT, 0.0   # myśl rusza od razu, jak po wejściu
        except Exception as error:
            log("błąd", co="wyjście: " + repr(error)[:160])
    decision = getattr(out, "decision", "") if out is not None else ""
    log("reakcja", co=what, czas=round(time.time() - t, 2), blad=bool(out and out.failed),
        **({"decyzja": REACTIONS.get(decision, decision)} if decision else {}))
    if out is not None:
        if out.words:
            say(out.words, who)
        for c in out.thoughts:
            if c.isConstruct() and not c.statement().startswith("I thought"):
                log("konstrukt", co=c.statement())
                if _on("wants") and getattr(c, "kind", "") == "goal":   # wants: cel, który powstał, staje się pragnieniem trzymanym przez harness
                    MIND._intentions().want(NAME, c.text, weight=P.state["siła"])
    face()
    P.quietUntil = 0.0
    if decision == "think_about_it":   # myśl rusza od razu i może się odezwać (say)
        P.lastOutside = time.time() - FIRST_THOUGHT


def perceive(ev):
    """Postrzeżenie: bodziec od razu przechodzi ocenę chwili, przypominanie i dyspozycje. Nova go czuje;
    zaraz potem przychodzi reakcja (react), a jeśli Nova weźmie go do myśli, decyduje w myślach."""
    t, who = time.time(), ev["who"]
    if who not in P.people:
        near(who)
        P.people[who], _ = MIND.open(NAME, sign(who))
    body = None
    try:   # to, co dotarło, jest zestawiane z otwartymi intencjami. Gdy idzie wbrew pragnieniu, ciało daje znak tej chwili (Eliza, 18.12.2026)
        body = MIND.arrived(NAME, f'{sign(who)} said: "{ev["text"]}"')
    except Exception as error:
        log("błąd", co="intencja: " + repr(error)[:160])
    perception = MIND.perceive(P.people[who], ev["text"], body=body)
    if body and perception.affect is not None:
        log("uczucie", co=str(perception.affect.feeling), cel="wbrew: You wanted: " + str(body["want"])[:160],
            walencja=round(float(body["valence"]), 3), sila=round(float(body["intensity"]), 2))
    with P.lock:
        P.perceived.setdefault(who, []).append(perception)
        if perception.affect is not None:
            P.state.update({"uczucie": str(perception.affect.feeling)[:80],
                            "walencja": round(float(perception.affect.valence), 2),
                            "siła": round(float(perception.affect.intensity), 2)})
    P.heardLast = ev["text"]
    log("postrzega", co=f"{who}: {ev['text']}", uczucie=perception.affect.feeling if perception.affect else "",
        czeka=len(P.perceived[who]), czas=round(time.time() - t, 2))


REACTIONS = {"reply": "odpowiada", "do_not_react": "nie reaguje", "think_about_it": "pomyśli o tym"}


def react(who):
    """Reakcja wymuszona (Eliza, 16.11): każdy bodziec dostaje reakcję, także brak reakcji, ale jako decyzję.
    Nova odpowiada, nie reaguje albo bierze to do myśli; wtedy bodźce czekają na chwilę myślenia."""
    t = time.time()
    perceptions = P.perceived.get(who) or []
    conversation = P.people.get(who)
    if not perceptions or conversation is None:
        return
    if MIND.parameters.get("decisionStep"):   # krok decyzji zamiast wywołania reakcji; słowa pisze osobne wywołanie
        try:
            made = MIND.decide(conversation, perceptions).reaction
        except Exception as error:
            log("błąd", co="decyzja nie wyszła, bodźce czekają na myśli: " + repr(error)[:160])
            return
        if made == "reply":
            P.perceived.pop(who, None)
            out = MIND.respond(conversation, perceptions, decided=True)
            if out.failed:
                log("błąd", co="odpowiedź nie wyszła")
            elif out.words:
                say(out.words, who)
        elif made == "do_not_react":
            P.perceived.pop(who, None)
            MIND.unanswered(conversation, perceptions)
        face()
        P.quietUntil = 0.0 if P.perceived else time.time() + pause()
        return
    out = MIND.respond(conversation, perceptions)
    if out.failed:
        log("błąd", co="reakcja nie wyszła, bodźce czekają na myśli")
        return
    if out.decision != "think_about_it":
        P.perceived.pop(who, None)
    log("reakcja", co=f"{who}: {len(perceptions)} wypowiedzi", decyzja=REACTIONS.get(out.decision, out.decision),
        czas=round(time.time() - t, 2))
    if out.words:
        say(out.words, who)
    face()
    P.quietUntil = 0.0 if P.perceived else time.time() + pause()


def thought():
    """Łańcuch introspekcji silnika. Rusza sam w ciszy albo od razu, gdy czekają bodźce: wtedy introspekcja
    widzi je razem z uczuciem, które wywołały, i sama decyduje, czy odpowiedzieć (reakcja jako opcja
    introspekcji, Eliza 15.11). Nowy bodziec przerywa łańcuch, a czekające się kumulują."""
    t = time.time()
    stop = lambda: bool(P.waiting) or P.asleep or not P.running
    waitingFor = next((w for w, ps in P.perceived.items() if ps and w in P.people), None)
    waiting = None
    if waitingFor is not None:
        conversation = P.people[waitingFor]
        waiting = [(sign(waitingFor), p.utterance.words, p.affect.feeling if p.affect else "")
                   for p in P.perceived[waitingFor]]
    else:
        conversation = P.people.get(P.who) if P.who in P.people else next(iter(P.people.values()), None)
    if conversation is not None:
        formed = MIND.think(conversation, interrupted=stop, waiting=waiting)
    else:
        formed = MIND.thinkAlone(NAME, interrupted=stop)
    for c in formed:
        if c.isConstruct() and not c.statement().startswith("I thought"):   # myśli są już w strumieniu
            log("konstrukt", co=c.statement(), z_mysli=True)   # diagram pokazuje je już pod myślą
            if _on("wants") and getattr(c, "kind", "") == "goal":   # wants: cel z własnej myśli staje się pragnieniem trzymanym przez harness
                MIND._intentions().want(NAME, c.text, weight=P.state["siła"])
    if getattr(MIND, "lastRepeated", False):
        log("ciąg zatrzymany", co="ta myśl była powtórką wcześniejszej (podobieństwo co najmniej 0,90)")
    for words in getattr(MIND, "lastSaid", []):   # także w samotności: w pustkę też można mówić
        say(words, conversation.person if conversation is not None else "")
    if waiting:
        perceptions = P.perceived.pop(waitingFor)
        if getattr(MIND, "lastAnswer", False):
            out = MIND.respond(conversation, perceptions, decided=True)
            log("odpowiada", co=f"na {len(perceptions)} wypowiedzi", blad=out.failed)
            if out.words:
                say(out.words, waitingFor)
        elif stop():
            P.perceived[waitingFor] = perceptions + P.perceived.get(waitingFor, [])   # czekają dalej
        else:
            MIND.unanswered(conversation, perceptions)
            log("nie odpowiada", co=f"{len(perceptions)} wypowiedzi zostaje bez odpowiedzi")
    log("introspekcja", czas=round(time.time() - t, 2), przerwana=stop())
    face()
    if not P.waiting:
        foldStream()
    P.quietUntil = 0.0 if P.perceived else time.time() + pause()


NIGHT_FILE = os.path.join(os.path.dirname(DB), "ostatnia_noc.txt")
ASLEEP_FILE = os.path.join(os.path.dirname(DB), "zasnela.txt")


def ownEvent(kind):
    """Zaśnięcie i obudzenie jako triggery (Eliza, 16.11, jak w jej pierwszym kodzie „You just woke up”):
    Nova je przeżywa i reaguje, jak na wejście czy wyjście; zapis zostaje w pamięci."""
    t = time.time()
    if kind == "budzenie":
        since = t
        for path in (ASLEEP_FILE, NIGHT_FILE):   # bez zapisu zaśnięcia: od ostatniej nocy
            try:
                since = float(open(path).read().strip())
                break
            except (OSError, ValueError):
                continue
        if MIND.parameters.get("decisionStep"):   # obudzenie jest triggerem, a każdy trigger osłabia deprywację (Eliza, 22.11.2026); przed wakeUp, inaczej pierwsze uczucie liczy ciszę od startu usługi
            MIND._intentions().trigger()
        out = MIND.wakeUp(NAME, max(0.0, t - since))
        what = f"{NAME} się budzi"
        if MIND.parameters.get("decisionStep"):
            MIND._intentions().lastNew = MIND.time.now()   # samo budzenie trwało: cisza liczy się od jego końca
    else:
        with open(ASLEEP_FILE, "w") as f:
            f.write(str(t))
        out = MIND.fallAsleep(NAME)
        what = f"{NAME} zasypia"
    decision = getattr(out, "decision", "")
    log("reakcja", co=what, czas=round(time.time() - t, 2), blad=bool(out.failed),
        **({"decyzja": REACTIONS.get(decision, decision)} if decision else {}))
    if out.words:
        say(out.words, P.who)
    face()
    return decision


def conceptStep(being, mind):
    from emostack.containers.conceptRepository import conceptRepository
    from emostack.processes.concepts.concepts import concepts
    return concepts(MIND.processor, MIND.embedder, mind.hippocampus, conceptRepository(MIND.database), being, contentFrom=4)


AWAKE_WORD = "own_word" if _on("conceptsawake") else "about" if _on("conceptsabout") else None


def wordCame(record, step, now):
    """Pojęcia na jawie (Eliza, 22.11.2026): własne słowo pada w myśli, harness je trzyma i wiąże z zapisem. Sen tylko sprząta."""
    word = getattr(step, "ownWord", "")
    if not word:
        return
    try:
        being = MIND.being(NAME)
        step = conceptStep(being, MIND.assemblyFor(being))
        step.contentFrom = 3
        done = step.awake(record, word, now)
        for top in done["named"]:
            log("pojęcie", zdarzenie="nazwała", co=top)
        for top in done["became"]:
            log("pojęcie", zdarzenie="powstało", co=top)
        for top, content in done["written"].items():
            log("pojęcie", zdarzenie="wie", co=top, tresc=content)
    except Exception as error:
        log("błąd", co="pojęcia na jawie: " + repr(error)[:300])


def knownNow(present=None):
    """Pojęcia na jawie, wersja najprostsza (deskorolka): wszystko, co wie, stoi w teraźniejszości. Bez doboru po powiązaniach."""
    try:
        from emostack.containers.conceptRepository import conceptRepository
        repository = conceptRepository(MIND.database)
        known = [c for c in repository.all(MIND.being(NAME).id) if c["state"] == "concept" and c["content"]]
        if _on("conceptslinked") and present is not None:   # pojęcie wraca razem z zapisami, na których stoi (propozycja Claude, 22.11.2026)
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
    _reflection.onThought = staticmethod(wordCame)
    from emostack.processes.appraisal.AppraisalContext import AppraisalContext as _AppraisalContext
    from emostack.runtime.turn import turn as _turn
    _AppraisalContext.wordField = True
    _turn.onMoment = staticmethod(lambda record, word, at: wordCame(record, type("w", (), {"ownWord": word})(), at))


# ---------- bodziec wzrokowy (opcja vision, Eliza 22.11.2026) ----------
IMAGES = os.path.join(os.path.dirname(DB), "obrazy")
SIGHT = {"until": 0.0, "url": "", "file": "", "kind": "sight"}
IMAGE_PX = int(os.environ.get("PRESENT_IMAGE_PX", "384"))   # dłuższy bok obrazu w pikselach
SIGHT_SECONDS = float(os.environ.get("PRESENT_SIGHT_SECONDS", "120"))   # tyle czasu obraz jest w jej polu widzenia


def depriv():
    """Poziom deprywacji, który napędza sygnał ciszy: czuty (po resetach od bodźców i osłabieniu własnymi czynami), prawdziwy i próg, od którego zaczyna boleć."""
    try:
        i = MIND._intentions()
        felt, real = i._still(i.now())
        return {"felt": round(felt, 1), "real": round(real, 1), "from": round(i.feltFrom * i.frustrationSeconds, 1)}
    except Exception:
        return None


def sightActive():
    return time.time() < SIGHT["until"]


def sightKind():
    """Co jest w polu widzenia: "sight" (to, co ma przed sobą) albo "shown" (to, co ktoś jej pokazał); pusty, gdy nic."""
    return SIGHT["kind"] if sightActive() else ""


def takeImage(dataUrl, store=True, kind="sight"):
    """Obraz z panelu (zdjęcie z pliku albo z aparatu): zmniejszony, zapisany obok bazy i wstawiony w pole widzenia."""
    from PIL import Image, ImageOps
    Image.MAX_IMAGE_PIXELS = 4_000_000   # nic dużego nie jest dekodowane
    raw = base64.b64decode(dataUrl.split(",", 1)[1])
    image = ImageOps.exif_transpose(Image.open(io.BytesIO(raw))).convert("RGB")
    image.thumbnail((IMAGE_PX, IMAGE_PX))   # mały obraz (Eliza, 22.11.2026): nie pełna rozdzielczość
    buffer = io.BytesIO()
    image.save(buffer, "JPEG", quality=82)
    data = buffer.getvalue()
    name = f"{int(time.time() * 1000)}.jpg"
    if store:   # scena bez zmian (ciągły aparat) odświeża tylko wzrok: nie jest zapisywana i nie jest bodźcem
        os.makedirs(IMAGES, exist_ok=True)
        with open(os.path.join(IMAGES, name), "wb") as f:
            f.write(data)
        for gone in sorted(os.listdir(IMAGES))[:-150]:   # ciągły aparat daje zdjęcie co minutę: zostaje tylko ostatnie 150
            try:
                os.remove(os.path.join(IMAGES, gone))
            except OSError:
                pass
    SIGHT.update(until=time.time() + SIGHT_SECONDS, url="data:image/jpeg;base64," + base64.b64encode(data).decode(), file=name if store else SIGHT["file"], kind=kind)
    return name


def seen(ev):
    """Wzrok: coś pojawiło się w polu widzenia. To bodziec z zewnątrz jak słowa (zeruje deprywację, zestawia się z chceniami), owca dowiaduje się o nim
    w najbliższej decyzji, a myśl rusza od razu i widzi obraz."""
    log("obraz", plik=ev["file"], sekund=SIGHT_SECONDS, jak=ev.get("how", "sight"))
    try:
        if ev.get("how") == "shown":   # pokazane jej w rozmowie: wiadomo, kto i że to jest pokazywanie (Eliza, 22.11.2026)
            MIND.arrived(NAME, f"{sign(ev['who'])} showed her something.")
            MIND._intentions().notice(f"{sign(ev['who'])} shows you this.", kind="shown")
        else:
            MIND.arrived(NAME, "She sees what is in front of her.")
            MIND._intentions().notice("You see what is in front of you.", kind="sight")
    except Exception as error:
        log("błąd", co="obraz: " + repr(error)[:160])
    P.lastOutside, P.quietUntil = time.time() - FIRST_THOUGHT, 0.0


if _on("vision"):
    from emostack.core.openAiCompatibleProcessor import openAiCompatibleProcessor as _oac
    from emostack.senses.Senses import Senses as _Senses
    _oac.attach = staticmethod(lambda: [SIGHT["url"]] if sightActive() else [])
    _Senses.sightNow = staticmethod(sightKind)


def conceptsNow():
    """Pojęcia do panelu: szczyt, treść, historia treści, liczba powiązanych zapisów. Tylko odczyt."""
    from emostack.containers.conceptRepository import conceptRepository
    repository, being = conceptRepository(MIND.database), MIND.being(NAME)
    return [{"szczyt": c["top"], "stan": c["state"], "formy": c["forms"], "nocy": c["nights"], "tresc": c["content"],
             "zapisy": len(repository.links(c["id"])), "historia": [{"tresc": text, "zapisy": rests} for _, text, rests in repository.contents(c["id"])]}
            for c in repository.all(being.id)]


def night():
    """Noc silnika po uśpieniu (Eliza, 15.11): konsolidacja tego, co zapisało się od ostatniej nocy, zapominanie
    zbyt słabych zapisów, przesunięcie dni (dziś staje się wczoraj). Myśli strumienia, które nic nie znaczyły,
    znikają we śnie; silne i konstrukty zostają."""
    t = time.time()
    try:
        since = float(open(NIGHT_FILE).read().strip())
    except (OSError, ValueError):
        since = 0.0
    being = MIND.being(NAME)
    mind = MIND.assemblyFor(being)
    step = conceptStep(being, mind) if _on("concepts") else None
    if step is not None and not AWAKE_WORD:   # pojęcia (Eliza, 21.11.2026): powstają we śnie, z tego, co przeżyła od ostatniego snu, przed składaniem dnia
        try:
            done = step.night(since)
            for word in done["named"]:
                log("pojęcie", zdarzenie="nazwała", co=word)
            for word in done["became"]:
                log("pojęcie", zdarzenie="powstało", co=word)
            for word, into in done.get("joined", []):
                log("pojęcie", zdarzenie="dołączyła", co=word, do=into)
            for top, count in done["linked"].items():
                log("pojęcie", zdarzenie="powiązała" if top not in done["written"] else "wie", co=top, zapisy=count, tresc=done["written"].get(top, ""))
        except Exception as error:
            log("błąd", co="pojęcia: " + repr(error)[:300])
    absorbed = mind.sleep().consolidate(being, since)
    forgotten = len(mind.sleep().forget())
    if step is not None:
        step.forgotten()
    mind.lastDays().night()
    with open(NIGHT_FILE, "w") as f:
        f.write(str(t))
    log("noc", co=f"połączone {absorbed}, zapomniane {forgotten}", czas=round(time.time() - t, 1))


FOLD_AT = 2 * MIND.parameters["focusSize"]   # tyle myśli mieści uwaga, zanim zacznie je gubić


def foldStream():
    """Składanie z uwagi (Eliza, 15.11): myśli z ciszy nie należą do żadnej rozmowy, więc nie składają się do
    „dziś” po wyjściu gościa. Gdy zapełnią uwagę, składają się do „dziś” w ostatnich dniach, tak jak silnik
    składa koniec rozmowy. Samoistnie, z pojemności uwagi, nie z zegara."""
    with P.lock:
        if len(P.unfolded) < FOLD_AT:
            return
        events, P.unfolded = ["Myślałam: " + t for t in P.unfolded], []
    days = MIND.assemblyFor(MIND.being(NAME)).lastDays()
    if days is None or not days.enabled:
        return
    t = time.time()
    current = days.current()
    text = days._chat(days.context.systemToday(), days.context.userToday(current.today, events))
    if text:
        current.today = text
        days.repository.save(days.being.id, current)
    log("składanie", co=f"{len(events)} myśli do „dziś”", czas=round(time.time() - t, 1))


def stream():
    """Jeden strumień: w danej chwili jeden krok. Bodziec czeka do końca kroku, potem idzie reakcja."""
    while P.running:
        if P.asleep:
            if not P.nightDone:
                P.nightDone = True
                try:
                    if ownEvent("zasypianie") == "think_about_it":
                        thought()   # jedna myśl przed snem: łańcuch kończy się po pierwszym kroku, bo już śpi
                except Exception as error:
                    log("błąd", co="zasypianie: " + repr(error)[:300])
                try:
                    night()
                except Exception as error:
                    log("błąd", co="noc: " + repr(error)[:300])
            time.sleep(0.2)
            continue
        with P.lock:
            ev = P.waiting.pop(0) if P.waiting else None
        try:
            if ev and ev["kind"] == "budzenie":
                if ownEvent("budzenie") == "think_about_it":
                    P.lastOutside, P.quietUntil = time.time() - FIRST_THOUGHT, 0.0
            elif ev and ev["kind"] == "obraz":
                seen(ev)
            elif ev and ev["kind"] == "mowa":
                perceive(ev)
                with P.lock:   # kilka wypowiedzi naraz: najpierw wszystkie postrzega, potem jedna reakcja
                    more = any(w["kind"] == "mowa" and w["who"] == ev["who"] for w in P.waiting)
                if not more:
                    react(ev["who"])
            elif ev:
                reaction(ev)
            elif any(P.perceived.values()):
                thought()
            elif time.time() >= max(P.lastOutside + FIRST_THOUGHT, P.quietUntil):
                thought()
            else:
                time.sleep(0.2)
                continue
        except Exception as error:
            log("błąd", co=repr(error)[:300])
            time.sleep(2)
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
    """Zmysły: słowa i zdarzenia dochodzą w każdej chwili i czekają. False = koniec.
    speech=True: to są słowa gościa, nawet gdy zaczynają się od ukośnika."""
    line = line.strip()
    if not line:
        return True
    with P.lock:
        if not speech and line.startswith("/wejdz"):
            P.who = line[6:].strip() or "Gość"
            P.waiting.append({"kind": "wejscie", "who": P.who})
            log("obecność", co=f"Wchodzi {P.who}.")   # bodziec widoczny w przebiegu od razu, jak słowa
            P.lastOutside = time.time()
        elif not speech and line == "/wyjdz":
            who = person or P.who
            if who:
                P.waiting.append({"kind": "wyjscie", "who": who})
                log("obecność", co=f"{who} wychodzi.")
                if P.who == who:
                    P.who = next((p for p in P.people if p != who), None)
                P.lastOutside = time.time()
        elif not speech and line == "/spij":
            if not P.asleep:
                P.asleep, P.nightDone = True, False
                log("zasypia")
        elif not speech and line == "/obudz":
            if P.asleep:
                P.asleep = False
                P.waiting.insert(0, {"kind": "budzenie", "who": None})   # obudzenie to trigger, pierwszy w kolejce
                log("budzi się")
            P.quietUntil = time.time() + 2
        elif not speech and line == "/koniec":
            return False
        elif P.asleep:
            log("śpi, nie słyszy", co=line)
        elif person or P.who:
            P.who = person or P.who
            P.waiting.append({"kind": "mowa", "who": P.who, "text": line})
            P.lastOutside = time.time()
            log("słyszy", co=line, od=P.who)
        else:
            log("nikogo nie ma", co=line)
    return True


class H(BaseHTTPRequestHandler):
    """Usługa dla strony owcy. GET /events?after=N, GET /state; POST /enter {person}, /hear {words}, /leave,
    /sleep, /wake. Strona pyta /events co chwilę: myśli, mowa i stan przychodzą same, nie jako odpowiedź."""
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
            return {"who": P.who, "people": list(P.people), "coffee": P.coffee, "language": promptTemplate.language, "nameless": NAMELESS, "asleep": P.asleep, "stan": dict(P.state), "cisza": int(P.silence()),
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
        if path == "/obraz":
            name = re.sub(r"[^0-9.jpg]", "", urllib.parse.parse_qs(query).get("name", [""])[0])
            try:
                with open(os.path.join(IMAGES, name), "rb") as f:
                    return self.send(200, {"data": "data:image/jpeg;base64," + base64.b64encode(f.read()).decode()})
            except OSError:
                return self.send(404, {"error": "no such image"})
        self.send(404, {"error": "not found"})

    def do_POST(self):
        n = int(self.headers.get("Content-Length", "0") or 0)
        if self.path == "/image" and n > 400_000:   # duże zdjęcia nie są przyjmowane (Eliza, 22.11.2026): przeglądarka wysyła obraz już zmniejszony, kilkadziesiąt KB
            return self.send(413, {"error": "too large"})
        try:
            data = json.loads(self.rfile.read(min(n, 400_000 if self.path == "/image" else 8000)) or b"{}")
        except ValueError:
            return self.send(400, {"error": "json"})
        if self.path == "/coffee":
            with P.lock:
                P.coffee = max(0, min(5, int(data.get("cups") or 0)))
                if P.quietUntil > time.time():
                    P.quietUntil = time.time() + pause()
            log("kawa", co=f"{P.coffee} kubki")
            return self.send(200, self.status())
        if self.path == "/temperament":
            vals = setTemperament(data)
            log("temperament", co=", ".join(f"{k} {v}" for k, v in vals.items() if v is not None))
            return self.send(200, dict(vals, ranges=TEMP_RANGE))
        if self.path == "/names":
            log("imiona", co="owca dostaje imię osoby" if setNames(bool(data.get("given"))) else "bez imion: owca wie tylko, że ktoś jest obok")
            return self.send(200, self.status())
        if self.path == "/language":
            log("język", co=setLanguage(str(data.get("language") or "")) or "(wyłączony: każdy prompt po swojemu)")
            return self.send(200, self.status())
        if self.path == "/image":   # bodziec wzrokowy (Eliza, 22.11.2026): obraz pojawia się w polu widzenia na kilka minut
            if not _on("vision"):
                log("obraz", odrzucony="obraz nie dotarł: opcja vision jest wyłączona (model na karcie nie ma modułu widzenia)")
                return self.send(404, {"error": "vision off"})
            if P.asleep:
                log("obraz", odrzucony="obraz nie dotarł: owca śpi")
                return self.send(409, {"error": "asleep"})
            same = bool(data.get("same"))   # scena bez zmian: wzrok trwa, ale to nie jest nowy bodziec
            person = re.sub(r"\s+", " ", str(data.get("person") or "")).strip()[:40]   # kto pokazuje: panel zna rozmówcę, nawet gdy usługa jeszcze o nim nie wie
            how = "shown" if data.get("kind") == "shown" and (P.people or person) else "sight"   # pokazane w rozmowie czy widziane samo
            try:
                name = takeImage(str(data.get("image") or ""), store=not same, kind=how)
            except Exception as error:
                return self.send(400, {"error": "image: " + repr(error)[:120]})
            if not same:
                if how == "shown" and person and person not in P.people:
                    sense("/wejdz " + person, person=person)   # ten, kto pokazuje, jest obok: najpierw wejście, potem pokazanie
                with P.lock:
                    P.waiting.append({"kind": "obraz", "who": (person or P.who) if how == "shown" else None, "file": name, "how": how})
            return self.send(200, self.status())
        if self.path == "/advance":   # szybkie testy: tyle sekund życia może teraz minąć bez czekania
            time.until = time.time() + float(data.get("seconds", 0))
            return self.send(200, {"until": time.until, "now": time.time(), "fast": time.fast})
        if self.path == "/hear":
            words = re.sub(r"\s+", " ", str(data.get("words") or "")).strip()[:1000]
            if not words:
                return self.send(400, {"error": "empty"})
            sense(words, speech=True, person=str(data.get("person") or "").strip()[:40] or None)
            return self.send(200, self.status())
        line = {"/enter": "/wejdz " + re.sub(r"\s+", " ", str(data.get("person") or "")).strip()[:40],
                "/leave": "/wyjdz", "/sleep": "/spij", "/wake": "/obudz"}.get(self.path)
        if line is None:
            return self.send(404, {"error": "not found"})
        sense(line, person=str(data.get("person") or "").strip()[:40] or None)
        self.send(200, self.status())


def birth():
    """Nowa istota dostaje zapisy z narodziny.json (te same co owca: imię, rodzaj żeński, polski)."""
    if MIND.beings.named(NAME) is not None:
        return
    seeds = json.load(open(os.path.join(HERE, os.environ.get("PRESENT_BIRTH", "narodziny.json")), encoding="utf-8"))["seeds"]
    for seed in seeds:
        MIND.remember(NAME, seed["event"], seed["feeling"], seed["conclusion"], seed["valence"], seed["intensity"],
                      seed.get("ageHours", 0))
    log("narodziny", co=f"{len(seeds)} zapisy z {os.environ.get('PRESENT_BIRTH', 'narodziny.json')}")


def loadMemories():
    """Pamięć dodana w panelu (Eliza, 28.11.2026): zapisy z kolejki tego życia wchodzą tą samą drogą co zapisy narodzin,
    czyli jako dane istocie, nieskładane we śnie i niezapominane. Wczytana kolejka zostaje obok jako ślad."""
    queue = os.path.join(os.path.dirname(DB), "pamiec_kolejka.jsonl")
    if not os.path.isfile(queue):
        return
    import datetime
    taken = os.path.join(os.path.dirname(DB), "pamiec_wczytane_" + datetime.datetime.now().strftime("%Y%m%d_%H%M%S") + ".jsonl")
    os.replace(queue, taken)   # najpierw zabrać kolejkę: gdyby coś przerwało wczytywanie, te same zapisy nie wejdą drugi raz
    done = 0
    for line in open(taken, encoding="utf-8"):
        try:
            m = json.loads(line)
            MIND.remember(NAME, m["event"], m.get("feeling", ""), m.get("conclusion") or m["event"], float(m.get("valence", 0.0)),
                          float(m.get("intensity", 0.5)), float(m.get("ageHours", 0.0)))
            done += 1
        except Exception as error:
            log("błąd", co="pamięć z kolejki: " + repr(error)[:120])
    log("pamięć", co=f"{done} zapisów wczytanych z panelu")


def wantsFromMemory():
    """wants (Eliza, 28.11.2026): to, czego istocie dano chcieć (zapisy narodzin i pamięć wczytana w panelu), staje się otwartym
    pragnieniem trzymanym przez harness. Każdy dany zapis jest przejrzany raz: jeden token rozstrzyga, czy jest w nim pragnienie."""
    if not _on("wants"):
        return
    import sqlite3
    seenPath = os.path.join(os.path.dirname(DB), "pragnienia_przejrzane.json")
    try:
        seen = set(json.load(open(seenPath)))
    except (OSError, ValueError):
        seen = set()
    try:
        rows = sqlite3.connect(DB).execute("select id, conclusion, intensity from records where origin = 'given' order by happenedAt").fetchall()
    except Exception as error:
        return log("błąd", co="pragnienia z pamięci: " + repr(error)[:120])
    fresh, found = [r for r in rows if r[0] not in seen], 0
    for rid, text, intensity in fresh:
        seen.add(rid)
        try:
            got = MIND._deciding().wantIn(NAME, text)
            if got:
                MIND._intentions().want(NAME, got[0], got[1], weight=float(intensity or 0.5), source=text, given=True)
                found += 1
        except Exception as error:
            log("błąd", co="pragnienie z zapisu: " + repr(error)[:120])
    if fresh:
        json.dump(sorted(seen), open(seenPath, "w"))
        log("pragnienia", co=f"{found} pragnień rozpoznanych w {len(fresh)} danych zapisach")


if __name__ == "__main__":
    birth()
    loadMemories()
    temperament()
    log("start", model=BASE, nazwa=MODEL_NAME, baza=DB)
    threading.Thread(target=clock, daemon=True).start()
    worker = threading.Thread(target=stream, daemon=True, name="strumien")
    worker.start()
    if "--serve" in sys.argv:
        log("usługa", port=PORT)
        ThreadingHTTPServer(("127.0.0.1", PORT), H).serve_forever()
    senses(sys.stdin)
    worker.join(timeout=120)
    minutes = (time.time() - T0) / 60
    log("koniec", wywolania=len(CALLS), na_minute=round(len(CALLS) / max(minutes, 0.01), 1))
    MIND.close()
