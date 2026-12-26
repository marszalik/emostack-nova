import json
import math
import time

from emostack.core.options import on


class Intention:
    """What the being wanted when it did something: the action, what the action was, and since when."""

    def __init__(self, text, action, what, at):
        self.text = text
        self.action = action
        self.what = what
        self.at = at
        self.returned = 0   # how many times it has come back as a stimulus
        self.tried = 0      # how many times the being did the same thing again for it
        self.weight = 1.0   # vessel: how much the being wanted it, 0..1
        self.acted = at     # vessel: when the being last did something for it; the pressure builds from here
        self.tries = []     # vessel: when the same thing was done, or reached for, again
        self.sign = ""      # sign: how the being will know that it has come, in its own words
        self.did = [(at, action, str(what))]   # tries: everything the being has done for it: (when, the action, what)
        self.standing = False   # wants: a want the being carries without an act behind it (given at birth, or made by its own thoughts)
        self.given = False      # wantsapart: the want was given to the being (birth, memory), not made by its own thoughts
        self.felt = ""          # gap: what the being felt when it began to want it


class intentions:
    """The present (Eliza, 18.11): whatever the being does, it does because it wants something to come of it.
    The harness keeps what it wanted open. Everything that reaches the being afterwards is set against it; what
    has come closes it. What has not come returns as a stimulus, felt more strongly as time passes, and so there
    is always something that reaches the being. The same for every action and every stimulus: nothing here
    knows what the intention is about."""

    capacity = 3              # so many can be open at once; an older one gives way
    frustrationSeconds = 120  # temperament: how fast what has not come starts to nag (the time to "clear")
    fadeAfter = 10            # an intention fades after this many times frustrationSeconds
    sameAt = 0.6              # from this share of common words two wants are one intention
    feltFrom = 0.25           # stillness is felt from this part of frustrationSeconds on
    fulfilledAt = 0.8         # how sure the judgement must be that what was wanted has come
    forAt = 0.5               # tries: how sure the judgement must be that an act was done for a want already open
    againstAt = 0.5           # sign: from here on what reached the being is told as going against what it wanted
    habituationStep = 0.7     # each return leaves this much of the pull to do the same thing again
    ACTED = {"say_aloud": "said", "reply": "said", "think_about_it": "thought on about", "search_memory": "looked in her memory for",
             "search_web": "looked in the world for"}

    def __init__(self, deciding, now):
        self.deciding = deciding
        self.now = now
        self.open = []
        self.lastNew = now()   # when something new last reached the being or it last did something
        self.acts = []         # alike: the last things done, kept past the life of what was wanted of them

    def intend(self, being, small, action, what):
        self.acts = (self.acts + [(self._kind(action), str(what))])[-8:]
        chosen = self.__dict__.get("chosen")
        if chosen is not None:   # the being chose what it goes after (18.12.2026): what it does now is done for that want; no judge is asked
            self.chosen = None
            if chosen in self.open:
                chosen.did.append((self.now(), action, str(what)))
                chosen.acted = self.now()
                if on("vessel") and self.feltNow is not None:
                    chosen.weight = max(chosen.weight, max(0.15, min(1.0, float(self.feltNow()))))
                self._tell("tried", chosen, did=str(what)[:300], doing=action, p=1.0, tries=len(chosen.did), chosen=True)
                return chosen
        if on("tries") and self.open:   # tries: what is done for a want already open is one more try for it, not a new want
            found = self.deciding.forWhich(being, [h.text for h in self.open], f'She {self.ACTED.get(action, "did")}: "{" ".join(str(what).split())[:400]}"')
            if found is not None and found[1] >= self.forAt:
                held = self.open[found[0]]
                held.did.append((self.now(), action, str(what)))
                held.acted = self.now()   # doing something for it lets the pressure out; it builds again
                if on("vessel") and self.feltNow is not None:
                    held.weight = max(held.weight, max(0.15, min(1.0, float(self.feltNow()))))
                self._tell("tried", held, did=str(what)[:300], doing=action, p=round(found[1], 3), tries=len(held.did))
                return held
        text = self.deciding.intend(being, small, action, what)   # starting to do something is not news: only what comes of it is
        if not text:
            return None
        sign = getattr(self.deciding, "sign", "") if on("sign") else ""
        weight = max(0.15, min(1.0, float(self.feltNow()))) if on("vessel") and self.feltNow is not None else 1.0
        for held in self.open:   # the same want once more is the same intention going on, not a new one
            if self._alike(held.text, text) >= self.sameAt:
                if held.action == action:
                    held.tried += 1   # the same thing done again for the same want
                    held.tries.append(self.now())
                held.what = what
                held.sign = sign or held.sign
                held.did.append((self.now(), action, str(what)))
                held.acted = self.now()                 # vessel: doing something for it lets the pressure out; it builds again
                held.weight = max(held.weight, weight)  # wanted once more, and more strongly: it weighs that much
                self._save()
                return held
        made = Intention(text, action, what, self.now())
        made.weight = weight
        made.sign = sign
        made.felt = self._felt()
        self.open.append(made)
        self._tell("opened", made)
        if on("vessel"):   # vessel: the weakest want gives way, not the oldest; what is wanted strongly stays for as long as it takes
            while len([h for h in self.open if not h.standing]) > self.vesselCapacity:   # wants: the wants of its life are counted apart
                weakest = min((h for h in self.open if not h.standing), key=lambda h: h.weight * self._live(h, self.now()))   # a weak new want does not push out a stronger one
                self.open.remove(weakest)
                kept = None
                if on("shelve") and self.shelve is not None and weakest is not made:
                    # shelve (Eliza, 20.11): a want pushed out of the present does not vanish. It is laid down in the
                    # hippocampus as something the being wants, and what is recalled there can bring it back.
                    try:
                        kept = self.shelve(being, weakest, weakest.weight * self._live(weakest, self.now()))
                    except Exception:
                        kept = None
                self._tell("gave way", weakest, **({"kept": True} if kept is not None else {}))
            return made
        while len(self.open) > self.capacity:
            self._tell("gave way", self.open.pop(0))
        return made

    vesselCapacity = 5   # vessel: so many wants can be open at once
    wantsCapacity = 8    # wants: so many wants of its life the being carries at once; the weakest gives way
    ownWantsCapacity = 4   # wantsapart: so many wants made by its own thoughts it carries beside the ones it was given

    def want(self, being, text, sign="", weight=0.5, source="", given=False):
        """wants (Eliza, 28.11.2026): something the being wants becomes an intention the harness holds, also when no
        act stands behind it yet: what it was given to want, and what its own thoughts made it want. From then on
        it is one more open want: it presses, what the being does can be done for it, what arrives is set against
        it, and its coming is pleasant. The same want once more is the same want, wanted at least as strongly."""
        text = " ".join(str(text).split())
        if not text:
            return None
        weight = max(0.15, min(1.0, float(weight)))
        for held in self.open:
            if self._alike(held.text, text) >= self.sameAt:
                held.weight, held.sign = max(held.weight, weight), held.sign or sign or self._signOf(being, text)
                self._save()
                return held
        made = Intention(text, "want", source or text, self.now())
        sign = sign or self._signOf(being, text)
        made.weight, made.sign, made.standing, made.did, made.given = weight, sign, True, [], bool(given)   # nothing has been done for it yet
        made.felt = self._felt()
        self.open.append(made)
        self._tell("opened", made, standing=True, given=bool(given))
        # wantsapart (Eliza, 28.11.2026, for A/B tests): what the being was given to want and what its own thoughts made it want
        # are held apart, so a stream of its own small goals cannot push out the wants of its life
        apart = on("wantsapart")
        pool = lambda: [h for h in self.open if h.standing and (not apart or h.given == made.given)]
        room = (self.wantsCapacity if made.given else self.ownWantsCapacity) if apart else self.wantsCapacity
        while len(pool()) > room:
            weakest = min(pool(), key=lambda h: h.weight * self._live(h, self.now()))
            self.open.remove(weakest)
            kept = None
            if on("shelve") and self.shelve is not None and weakest is not made:
                try:
                    kept = self.shelve(being, weakest, weakest.weight * self._live(weakest, self.now()))
                except Exception:
                    kept = None
            self._tell("gave way", weakest, **({"kept": True} if kept is not None else {}))
        return made
    def _signOf(self, being, text):
        """sign (Eliza, 26.12.2026): a want that reaches the harness without a sign of its coming gets one in the being's own
        words, as the intention of every act does. Without it what arrives is judged against the bare want, and a thought of
        the being's own about the want passes for its coming."""
        if not on("sign"):
            return ""
        try:
            return self.deciding.wantWritten(being, text)[1]
        except Exception:
            return ""

    feltNow = None       # callable() -> how strongly the being feels right now, 0..1; set by the application
    feelsNow = None      # state: callable() -> (what the being feels right now in its own words, valence); set by the application
    shelve = None        # shelve: callable(being, held, strength) -> the record kept in the hippocampus; set by the engine
    store = None         # vessel: a file the open wants are kept in, so they outlive a restart

    def _pressure(self, held, now):
        """vessel: how much an open want presses. It is as large as the want was strong, and it builds with the
        time since the being last did something for it."""
        relief = 1.0
        if on("press") and on("tries"):   # press: each further try that brought nothing lets less of the pressure out
            relief = self.reliefStep ** max(0, len(held.did) - 1)
        raw = held.weight * (1.0 - relief * math.exp(-(now - held.acted) / self.frustrationSeconds)) * self._live(held, now)
        return self.temperament.bentIntensity(raw) if self.temperament is not None else raw

    reliefStep = 0.7   # press: how much of the relief is left after each further try for the same want
    fadeBelow = 0.05   # wane: a want that has fallen this low is gone
    waneAfter = 30     # wane: a want falls to about a third after this many times frustrationSeconds without an act for it

    def _live(self, held, now):
        """wane: a want is not a hunger. How much of it is left falls with the time since the being last did
        something for it; doing something for it again brings it back whole."""
        if not on("wane"):
            return 1.0
        if held.standing and on("wantsstay"):   # wantsstay: a want of the being's life does not grow fainter while nothing is done for it
            return 1.0
        return math.exp(-(now - held.acted) / (self.waneAfter * self.frustrationSeconds))

    def _save(self):
        if not self.store or not on("vessel"):
            return
        try:
            with open(self.store, "w") as f:
                json.dump([{"text": h.text, "action": h.action, "what": str(h.what), "at": h.at, "weight": h.weight, "acted": h.acted,
                            "tried": h.tried, "tries": h.tries, "returned": h.returned, "sign": h.sign, "did": h.did, "standing": h.standing, "given": h.given, "felt": getattr(h, "felt", "")} for h in self.open], f, ensure_ascii=False)
        except OSError:
            pass

    def load(self, path):
        """vessel: the wants that were open when the being was last running."""
        self.store = path
        if not on("vessel"):
            return
        try:
            kept = json.load(open(path))
        except (OSError, ValueError):
            return
        for k in kept:
            held = Intention(k["text"], k["action"], k["what"], k["at"])
            held.weight, held.acted, held.tried, held.tries, held.returned = k["weight"], k["acted"], k["tried"], k["tries"], k["returned"]
            held.sign, held.felt = k.get("sign", ""), k.get("felt", "")
            held.standing, held.given = bool(k.get("standing")), bool(k.get("given"))
            held.did = [tuple(d) for d in k.get("did", [])] if held.standing else ([tuple(d) for d in k.get("did", [])] or held.did)
            self.open.append(held)

    CHANNEL = {"outside": ("say_aloud", "reply"), "inside": ("think_about_it", "search_memory", "search_web")}

    company = None   # callable() -> whether someone is beside the being now; set by the host

    def _still(self, now):
        """How long nothing new has reached the being. company (Eliza, 22.11.2026): with someone beside it the clock
        runs on but the stillness is not felt; what it wanted of them and has not come still presses."""
        real = now - self.lastNew
        felt = real
        if on("company") and self.company is not None and self.company():
            felt = 0.0
        if self.stillSeconds:   # the stillness has its own, slower clock: it is put on the scale the curve is drawn on
            felt *= self.frustrationSeconds / self.stillSeconds
        return felt, real

    stillSeconds = None   # how slowly the stillness grows (seconds to "clear"); None = as fast as what has not come nags
    actEases = 0.7   # fed: an act of its own leaves this much of the stillness
    thoughtEases = 0.5   # fed: a thought altogether new takes away at most half of the stillness, never all of it

    def trigger(self):
        """Something reached the being from outside: words, someone coming or going, waking. Every such trigger
        resets the sensory deprivation (Eliza, 22.11.2026)."""
        self.lastNew = self.now()

    def ease(self, leaves):
        """fed (Eliza, 22.11.2026): what the being does itself weakens the deprivation and does not reset it: its own
        voice, its own reaching for something, and most of all a thought unlike the ones before. `leaves`: the
        part of the stillness that stays (0..1)."""
        if on("fed"):
            now = self.now()
            self.lastNew = now - max(0.0, min(1.0, float(leaves))) * (now - self.lastNew)

    def arrived(self, being, came, new=True, channel="outside"):
        """Something reached the being: the open intentions are set against it. `new`: it brought something.
        What the being did has its outcome where it acted: words said aloud in what comes from outside,
        thinking and searching in what comes from inside."""
        self._fade()
        strongest = None   # against: the strongest want that what has just come goes against
        if new and not (channel == "inside" and on("fed")):   # fed: its own thought is not a trigger from outside, it only eases (Eliza, 22.11.2026)
            self.trigger()
        # judged where it was first acted on: a want of the other person is not closed by a thought.
        # wants: a want of the being's life is set against what comes from outside, and against its own thinking once it has thought or searched for it
        judged = lambda h: (channel == "outside" or any(a in self.CHANNEL[channel] for _, a, _ in h.did)) if h.standing else h.action in self.CHANNEL[channel]
        if channel == "outside":
            self.reached = (self.now(), came)   # state: the last thing that reached the being from outside
            self.world = (self.__dict__.get("world", []) + [(self.now(), came)])[-12:]   # gap: what has reached the being from the world lately
        state = self._state(channel)
        for held in [h for h in self.open if judged(h)]:
            if on("sign") and held.sign:
                last = (held.did[-1] if on("tries") else (0, held.action, held.what)) if held.did else None
                did = f'She {self.ACTED.get(last[1], "did")}: "{" ".join(str(last[2]).split())[:400]}"' if last else "She has done nothing for it yet."
                p = self.deciding.fulfilled(being, held.text, came, did, held.sign, self._gap(held, came, channel) if on("gap") else state)
                closer = getattr(self.deciding, "closer", None)
                if p < self.fulfilledAt and closer is not None and closer >= self.closerAt:
                    self._tell("closer", held, p=round(closer, 3))
                    if on("gapcloser"):   # gapcloser: the want pulls less and this is faintly pleasant; without it "closer" is only told
                        self._closer(held, closer)
                against = getattr(self.deciding, "against", None)
                if p < self.fulfilledAt and against is not None and against >= self.againstAt:
                    self._tell("against", held, came=came, p=round(against, 3))
                    if channel == "outside" and (strongest is None or held.weight > strongest.weight):
                        strongest = held
            else:
                p = self.deciding.fulfilled(being, held.text, came)
            if p >= self.fulfilledAt:
                self.open.remove(held)
                self._tell("fulfilled", held, came=came, p=round(p, 3), **({} if state is None else {"now": state}))
                if on("vessel"):   # what was wanted has come: this reaches the being too, pleasant, as strong as the want was
                    self.__dict__.setdefault("caught", []).append({
                        "kind": "fulfilled", "what": held.text, "n": 0, "pleasant": True, "strength": held.weight, "at": self.now(), "given": False,
                        "event": f"You wanted: {held.text} It has come." if (state is not None or on("gap")) and held.sign else
                                 f"You wanted: {held.text} It has come: {' '.join(str(came).split())[:200]}"})
        return self.bodyAgainst(strongest)

    closerAt = 0.5   # gap: from here on what was wanted is told as closer than it was

    def _felt(self):
        """What the being feels right now, in its own words, and whether it is pleasant."""
        if self.feelsNow is None:
            return ""
        feeling, valence = self.feelsNow()
        return f"{feeling} ({'pleasant' if valence > 0.2 else 'unpleasant' if valence < -0.2 else 'neither pleasant nor unpleasant'})"

    def _gap(self, held, came, channel):
        """gap (Eliza, 26.12.2026): a being tells where what it wanted stands as a person does. It holds how things should be
        (the want and its sign) against how they are, it knows where each thing it has before it came from (the world, its own
        doing, what it feels), and the answer is nearer or further, not only yes or no. One layout for every want and for
        everything that arrives: the want, its sign, for how long, what the being felt when it began to want it, what has
        reached it from the world since, what it has done for it itself (a thought of its own stands here), whether someone is
        with it and what it feels now. What has just arrived stands last in its own place, marked as the last thing that happened."""
        now = self.now()
        world = [(what, self._ago(now - at)) for at, what in self.__dict__.get("world", [])[:-1 if channel == "outside" else None] if at >= held.at][-4:]
        did = [(self.ACTED.get(action, "did"), " ".join(str(what).split())[:200], self._ago(now - at)) for at, action, what in held.did[-4:]
               if str(what).strip() and str(what) != held.text]
        return {"gap": True, "since": self._ago(now - held.at), "felt": getattr(held, "felt", ""), "world": world, "did": did,
                "now": came, "own": channel == "inside", "with": bool(self.company()) if self.company is not None else False, "feels": self._felt()}

    def _closer(self, held, p):
        """gap: what the being wanted is not there yet and it is closer than it was. The want pulls less: half of the time
        since the being last did something for it is taken off, as its own act eases stillness and does not reset it. And it
        reaches the being as an event with a pleasant signal, half as strong as the coming of the want would be."""
        now = self.now()
        held.acted = now - 0.5 * (now - held.acted)
        self.__dict__.setdefault("caught", []).append({
            "kind": "closer", "what": held.text, "n": 0, "pleasant": True, "strength": 0.5 * held.weight, "at": now, "given": False,
            "event": f"You wanted: {held.text} It is closer than it was."})

    def _state(self, channel):
        """state (Eliza, 26.12.2026): a being tells whether what it wanted is there as an agent tells whether its task is
        done: not by the fact that it has just done one more thing for it. A thought of its own is something it did for the
        want, not the coming of it. After its own thought a want is set against how things are now: what last reached the
        being from outside (`stateout`), what it feels now (`statefelt`), or both. None: what came is judged as it comes."""
        if channel != "inside" or not (on("stateout") or on("statefelt")):
            return None
        state = {}
        if on("stateout"):
            reached = self.__dict__.get("reached")
            state["reached"] = None if reached is None else (reached[1], self._ago(self.now() - reached[0]))
        if on("statefelt") and self.feelsNow is not None:
            feeling, valence = self.feelsNow()
            state["feels"] = (feeling, "pleasant" if valence > 0.2 else "unpleasant" if valence < -0.2 else "neither pleasant nor unpleasant")
        return state

    def bodyAgainst(self, held):
        """against (Eliza, 18.12.2026): what has just reached the being goes against what it wanted. To the body this is
        unpleasant, as strong as the want was, and the temperament bends it as it bends every feeling. This is the raw signal
        of the moment; what the feeling is, the being tells itself. None when nothing went against a want, or with `noagainst`."""
        if held is None or on("noagainst"):
            return None
        raw = max(0.0, min(1.0, float(held.weight)))
        strength = self.temperament.bentIntensity(raw) if self.temperament is not None else raw
        valence = self.temperament.bentValence(-strength) if self.temperament is not None else -strength
        return {"want": held.text, "signal": self._wordOf(strength), "valence": valence, "intensity": strength, "raw": raw}

    @staticmethod
    def _kind(action):
        """Answering and saying aloud are one kind of act: words said. Every other action is its own kind."""
        return "say_aloud" if action == "reply" else action

    def done(self, what, action="say_aloud"):
        """Whether the being has already done just this: the same kind of act, with the same content. The same
        for every action: words said once more, the same thing looked for once more."""
        kind = self._kind(action)
        same = [held for held in self.open
                if self._kind(held.action) == kind and self._alike(str(held.what), str(what)) >= self.sameAt]
        for held in same if on("alike") else []:
            held.tried += 1   # reaching for the same thing once more is trying it again, also when nothing came out
            held.tries.append(self.now())
        if on("alike") and not same:   # what it wanted of that act may be gone; the act was still done
            again = any(k == kind and self._alike(done, str(what)) >= self.sameAt for k, done in self.acts)
            if again and on("caughtwears"):   # caughtwears: reaching for it once more is a try also when the want is gone
                lone = self.__dict__.setdefault("lone", [])
                lone.append((kind, self.now()))
                del lone[:-40]
            return again
        return bool(same)

    def wants(self):
        """The open intentions as the being carries them: (what it wants, for how long)."""
        now = self.now()
        return [(held.text, self._ago(now - held.at)) for held in self.open]

    embed = None      # callable(text) -> vector; set by the engine
    alikeAt = 0.88    # alike: from this likeness of meaning two wants, or two things done, are the same

    def _alike(self, a, b):
        """How alike two texts are, on the scale of sameAt. With `alike` it is likeness of meaning, so the same
        thing said in other words is still the same thing; word overlap missed every paraphrase."""
        if on("alike") and self.embed is not None and a and b:
            try:
                va, vb = self._vector(a), self._vector(b)
                dot = sum(x * y for x, y in zip(va, vb))
                norm = math.sqrt(sum(x * x for x in va)) * math.sqrt(sum(x * x for x in vb))
                return (dot / norm if norm else 0.0) * self.sameAt / self.alikeAt
            except Exception:
                pass
        a, b = set(a.lower().split()), set(b.lower().split())
        return len(a & b) / len(a | b) if a and b else 0.0

    def _vector(self, text):
        cache = self.__dict__.setdefault("_vectors", {})
        if text not in cache:
            if len(cache) > 200:
                cache.clear()
            cache[text] = self.embed(text)
        return cache[text]

    temperament = None   # the being's temperament bends what the clock makes it feel, as it bends every feeling
    FELT = ("nags you", "irritates you", "makes you angry", "is more than you can stand")   # one scale for every being

    def _strength(self, age):
        strength = 1.0 - math.exp(-age / self.frustrationSeconds)
        return self.temperament.bentIntensity(strength) if self.temperament is not None else strength

    def _word(self, age):
        strength = self._strength(age)
        return "faint" if strength < 0.4 else "clear" if strength < 0.6 else "strong" if strength < 0.85 else "overwhelming"

    around = None   # callable() -> who is with the being, one line; set by the application
    being = ""

    def _events(self):
        """ownapp: what the clock brings, as plain events: [(key, age, event in the second person)]."""
        now, events = self.now(), []
        still, real = self._still(now)
        if still >= self.feltFrom * self.frustrationSeconds:
            events.append(("still", self._strength(still), f"Nothing new has reached you for {self._ago(real)}."))
        for held in self.open:
            age = now - held.at
            if age >= self.feltFrom * self.frustrationSeconds:
                events.append((id(held), self._strength(age), f"You wanted: {held.text} You {self.ACTED.get(held.action, 'did').replace('her', 'your')}: "
                                                              f"\"{' '.join(str(held.what).split())[:200]}\" {self._ago(age)} ago. It has not come."))
        if on("vessel"):   # vessel: of the open wants, the ones that press hardest reach the being; the rest wait
            events = [e for e in events if e[0] == "still"]
            pressing = sorted(((self._pressure(h, now), h) for h in self.open if now - h.acted >= self.feltFrom * self.frustrationSeconds),
                              key=lambda x: -x[0])[:2]
            for pressure, held in pressing:
                if held.standing and not held.did:   # wants: a want nothing has been done for yet
                    events.append((id(held), pressure, f"You want: {held.text} You have done nothing for it yet."))
                    continue
                if on("streams"):   # streams: the want, and that it has not come; what was said or done for it is not listed
                    events.append((id(held), pressure, f"You wanted: {held.text} It has not come."))
                    continue
                if on("tries"):   # tries: the being sees everything it has lately done for this want
                    done = " ".join(f"You {self.ACTED.get(a, 'did').replace('her', 'your')}: \"{' '.join(w.split())[:140]}\" {self._ago(now - at)} ago."
                                    for at, a, w in held.did[-4:])
                    events.append((id(held), pressure, f"You wanted: {held.text} {done} It has not come."))
                    continue
                events.append((id(held), pressure, f"You wanted: {held.text} You {self.ACTED.get(held.action, 'did').replace('her', 'your')}: "
                                                   f"\"{' '.join(str(held.what).split())[:200]}\" {self._ago(now - held.acted)} ago. It has not come."))
        if on("caught") or on("vessel") or on("novel"):
            alive = [c for c in self.__dict__.get("caught", []) if (not c["given"] or now - c["at"] <= self.frustrationSeconds)
                     and on({"fulfilled": "vessel", "novel": "novel", "closer": "gap"}.get(c["kind"], "caught"))]
            for c in alive[-2:]:
                raw = c["strength"] if "strength" in c else 1.0 - self.habituationStep ** c["n"]   # what is left of the pull is h^n; the rest is how unpleasant it is
                events.append((("caught", c["at"]), self.temperament.bentIntensity(raw) if self.temperament is not None else raw, c["event"], bool(c.get("pleasant"))))
        return events

    CAUGHT = {"say_aloud": 'You almost said: "«WHAT»". You said this before«TIMES».',
              "search_memory": 'You almost looked in your memory for: "«WHAT»". You looked for this before«TIMES».',
              "search_web": 'You almost looked in the world for: "«WHAT»". You looked for this before«TIMES».',
              "think_about_it": 'You thought: "«WHAT»". You had a thought much like this one before«TIMES».'}

    def catch(self, action, what, times=1):
        """caught (Eliza, 19.11): the being was about to do the same thing once more, or the same thought came
        again. The harness does not hide it: it reaches the being as an event, as what the clock brings does, with
        the raw signal growing each time. What the feeling is, and what to do about it, is the being's own."""
        kind, what = self._kind(action), " ".join(str(what).split())[:200]
        caught = self.__dict__.setdefault("caught", [])
        n = max(int(times), 1 + sum(1 for c in caught if c["kind"] == kind and self._alike(c["what"], what) >= self.sameAt))
        event = self.CAUGHT.get(kind, self.CAUGHT["say_aloud"]).replace("«WHAT»", what).replace("«TIMES»", f", {n} times" if n > 1 else "")
        caught.append({"kind": kind, "what": what, "n": n, "event": event, "at": self.now(), "given": False})
        del caught[:-6]

    def reward(self, what, strength):
        """novel (Eliza, 19.11): something new is pleasant in itself, as stillness is unpleasant in itself. A thought
        unlike the recent ones reaches the being as an event with a pleasant signal, as strong as the thought is new."""
        what = " ".join(str(what).split())[:200]
        self.__dict__.setdefault("caught", []).append({
            "kind": "novel", "what": what, "n": 0, "pleasant": True, "strength": float(strength), "at": self.now(), "given": False,
            "event": f'You thought: "{what}". This thought is unlike the ones before it.'})

    def _wordOf(self, strength):
        return "faint" if strength < 0.4 else "clear" if strength < 0.6 else "strong" if strength < 0.85 else "overwhelming"

    def levels(self):
        """The signals of the body as they stand now, without asking the being what it feels: {signal: how strong, in a word}.
        By this the stream tells whether the body has something to say."""
        return {key: self._wordOf(strength) for key, strength, event, *rest in self._events()}

    def signals(self):
        """The signals of the body, each already felt by the being: [(valence, intensity, feeling, what happened, signal, how strong)]."""
        return self._appraised()

    def _appraised(self):
        """ownapp: the being feels each such event its own way (one short call, kept until the event has grown),
        and its temperament bends the feeling as it bends every other: (valence, intensity, feeling, event)."""
        if not hasattr(self, "feelings"):
            self.feelings = {}
        made, alive = [], set()
        for key, strength, event, *rest in self._events():
            pleasant = bool(rest and rest[0])
            step = (key, self._wordOf(strength))   # asked again only when the event has grown to the next strength
            alive.add(key)
            if on("body"):
                # body: what has not come, and stillness, are unpleasant to the body, more so with time. The harness
                # gives that signal by the clock and the temperament; what the feeling is, the being tells itself.
                raw = strength if pleasant else -strength
                valence = self.temperament.bentValence(raw) if self.temperament is not None else raw
                if self.feelings.get(key, (None,))[0] != step:
                    text = self.deciding.interpret(self.being, self.around() if self.around else "", event, valence, strength,
                                                   ("pleasant, " if pleasant else "unpleasant, ") + self._wordOf(strength))
                    if text is None:
                        continue
                    self.feelings[key] = (step, valence, strength, text)
                made.append((valence, strength, self.feelings[key][3], event, key, step[1]))
                continue
            if self.feelings.get(key, (None,))[0] != step:
                got = self.deciding.feel(self.being, self.around() if self.around else "", event)
                if got is None:
                    continue
                text, valence, intensity = got
                if self.temperament is not None:
                    valence, intensity = self.temperament.apply(valence, intensity)
                self.feelings[key] = (step, valence, intensity, text)
            _, valence, intensity, text = self.feelings[key]
            made.append((valence, intensity, text, event, key, step[1]))
        for key in list(self.feelings):
            if key not in alive:
                del self.feelings[key]
        return made

    def spoken(self):
        """said: what the being has said aloud for what it still wants, and that nothing has come of it."""
        now = self.now()
        return [("you said", f'"{" ".join(str(h.what).split())[:200]}" {self._ago(now - h.at)} ago. No answer has come.')
                for h in self.open if h.action in ("say_aloud", "reply")]

    def felt(self):
        """What the clock makes the being feel, as its own feelings: (valence, intensity, text in the second person).
        They stand in its state beside everything else it feels, so its thoughts and words come from them too."""
        self._fade()
        if on("ownapp"):
            return [(valence, intensity, f"{text} | {event}") for valence, intensity, text, event, *_ in self._appraised()]
        now, feelings = self.now(), []

        def one(age, text):
            strength = self._strength(age)
            valence = self.temperament.bentValence(-strength) if self.temperament is not None else -strength
            verb = self.FELT[0 if strength < 0.4 else 1 if strength < 0.6 else 2 if strength < 0.85 else 3]
            feelings.append((valence, strength, text.replace("«FELT»", verb)))

        still, real = self._still(now)
        if still >= self.feltFrom * self.frustrationSeconds:
            one(still, f"Nothing new has reached you for {self._ago(real)}. The stillness «FELT».")
        for held in self.open:
            age = now - held.at
            if age >= self.feltFrom * self.frustrationSeconds:
                one(age, f"It «FELT» that what you wanted has not come. You wanted: {held.text} "
                         f"You {self.ACTED.get(held.action, 'did').replace('her', 'your')}: \"{' '.join(str(held.what).split())[:200]}\" {self._ago(age)} ago.")
        return feelings

    def damp(self):
        """Doing the same thing again for what keeps not coming pulls less each time it returns."""
        factors = {}
        for held in self.open:
            action = "say_aloud" if held.action == "reply" else held.action
            times = held.tried if on("hab2") else held.returned   # hab2: only doing it again wears the pull, not time passing
            if on("vessel"):   # a want may now stay for hours: the wear passes, only what was tried lately counts
                since = self.now() - self.fadeAfter * self.frustrationSeconds
                times = sum(1 for t in held.tries if t >= since)
            factors[action] = min(factors.get(action, 1.0), self.habituationStep ** times)
            if on("tries"):   # tries: each kind of act tried again for a want that keeps not coming pulls less
                since = self.now() - self.fadeAfter * self.frustrationSeconds
                for kind in {self._kind(a) for _, a, _ in held.did[1:]}:
                    again = sum(1 for at, a, _ in held.did[1:] if self._kind(a) == kind and at >= since)
                    factors[kind] = min(factors.get(kind, 1.0), self.habituationStep ** again)
        if on("caughtwears"):   # the same act caught again with no want left behind it wears that kind of act too
            since = self.now() - self.fadeAfter * self.frustrationSeconds
            for kind in {k for k, at in self.__dict__.get("lone", []) if at >= since}:
                again = sum(1 for k, at in self.__dict__.get("lone", []) if k == kind and at >= since)
                factors[kind] = min(factors.get(kind, 1.0), self.habituationStep ** again)
        return factors

    def came(self):
        """The open intentions have just been given to a decision as stimuli."""
        for held in self.open:
            held.returned += 1
        for c in self.__dict__.get("caught", []):
            c["given"] = True

    def _fade(self):
        now = self.now()
        if on("vessel") and on("wane"):
            return   # wane (Eliza, 20.11): a want grows fainter with time, it does not go out. Only another want can take its place.
        if on("vessel"):
            return   # vessel: a want does not end with time; it ends when it has come, or when a stronger one takes its place
        for held in list(self.open):
            if now - held.at > self.fadeAfter * self.frustrationSeconds:
                self.open.remove(held)
                self._tell("faded", held)

    @staticmethod
    def _ago(seconds):
        return f"{int(seconds)} seconds" if seconds < 90 else f"{int(round(seconds / 60))} minutes"

    def _tell(self, event, held, **more):
        self.deciding._record("intention", "", "", json.dumps({
            "event": event, "text": held.text, "action": held.action, "what": str(held.what)[:300],
            "age": round(self.now() - held.at, 1), "returned": held.returned, "open": len(self.open),
            "weight": round(held.weight, 2), "sign": getattr(held, "sign", ""), **more}, ensure_ascii=False))
        self._save()
