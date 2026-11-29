from emostack.action.SearchWeb import SearchWeb
from emostack.core.options import on
from emostack.processes.introspection.IntrospectionContext import IntrospectionContext


class reflection:
    minGain = 0.5        # the present: a thought the being itself rates below this is not continued (Eliza, 17.11)
    thoughtForm = None   # the present: "one" | "two", the thought asked as a reaction (thoughtAsReaction)
    webSearch = None   # the present: callable(query) -> [text]; set by the application, None = no web
    lastWeb = None     # (query, [found]) of the last look into the world in this chain
    firstAct = None    # sameopts: a search drawn by the decision after words, carried out before the first thought
    heardLast = None   # the present: callable() -> the last words said to the being; set by the application
    intentions = None  # the present: what the being wanted of what it did, kept open by the harness
    deciding = None    # the present: the step of deciding (Eliza, 18.11); None = the thought chooses in itself
    habituationStep = 0.7   # each alike thought of the last hours leaves this much of the pull to think on
    """The slow path. Introspection forms one thought; its act may continue the chain, by thinking
    once more or by searching memory, or end it by forming a construct. What the slow path produces
    does not go back into the felt state: it goes into the accessibility slot, where the fast path
    reads it."""

    def __init__(self, being, hippocampus, slot, introspection, formation, reconsolidation, recall,
                 clock, feelingWords, entries=8, maxSteps=3, episodesPerEntry=5):
        self.being = being
        self.hippocampus = hippocampus
        self.slot = slot
        self.introspection = introspection
        self.formation = formation
        self.reconsolidation = reconsolidation
        self.recall = recall
        self.clock = clock
        self.feelingWords = feelingWords
        self.entryCount = entries
        self.maxSteps = maxSteps
        self.episodesPerEntry = episodesPerEntry

    def run(self, focus=None, person=None, momentText=None, momentConclusion="", intent="", interrupted=None, waiting=None, present=None):
        """In the quiet nothing but the focus is given. Mid-turn, `person` is who the being is talking
        with, and the chain starts from the moment the being stopped at: the exchange as it stood
        (`momentText`), what it made of it, and what it wanted to think about (`intent`). Returns the
        thoughts and constructs formed."""
        if not self.slot.loaded:
            self.slot.load(self.clock.now())
        self.formed = []
        self.repeated = False   # the present: the chain ended on a thought that was a repetition
        self.said = []        # the present: what the being said aloud from a thought
        self.answer = False   # the present: the being chose to answer those who are waiting
        self.webFound = None  # the present: (query, [found]) from the last web search
        self.previous = (momentText, momentConclusion) if momentText is not None else None
        self.direction = intent
        self.recalled = None
        for self.depth in range(self.maxSteps + 1):
            if self.depth and interrupted is not None and interrupted():
                break         # the present: a stimulus breaks the chain; the next step is the reaction
            now = self.clock.now()
            entries = self._entries(focus)
            self.threads = self._threads(entries)
            build = lambda: IntrospectionContext(
                self.being.name, now, entries, self.clock, self.feelingWords, person=person,
                previous=self.previous, direction=self.direction, recalled=self.recalled, waiting=waiting, threads=self.threads,
                web=self.webFound, canSearchWeb=self.webSearch is not None,
                present=present() if present is not None else None, form=self.thoughtForm,
                wants=self.intentions.wants() if self.intentions is not None else None)
            context = build()
            if self.depth == 0 and self.firstAct and self.deciding is not None:
                # the reaction already drawn after the words that wait is carried out; the thought sees what came of it
                heard = [("heard", f'{who} said: "{words}" and is waiting for an answer') for who, words, _ in waiting or []]
                self._carryOut(self.firstAct, context.render(), heard, "; ".join(words for _, words, _ in waiting or []))
                self.firstAct = None
                context = build()
            if self.depth == 0 and self.deciding is not None and self.intentions is not None and not waiting:
                if not self._decideOnWhatReturns(context):
                    break     # what the being wanted and has not come reached it first, and it did something else than think
                context = build()
            if self.turned:
                context.previous, context.turnedNow = None, True
            self.step = self.introspection.reflect(context, self.being.temperament)
            self.turned = False
            if self.step is None:
                break
            wasTurned = getattr(context, "turnedNow", False)
            thought = self._keepThought(now)
            if wasTurned and self.intentions is not None:
                # newthought: thinking of something new that brings nothing new is doing the same thing again; its pull wears as any such act does
                novelty = getattr(self.formation, "lastNovelty", None)
                stale = self.intentions.__dict__.setdefault("staleNew", [])
                if self.recurred or (novelty is not None and novelty < 0.25):
                    stale.append(now)
                elif novelty is not None:
                    del stale[:]
            if self.intentions is not None:
                gain = getattr(self.step, "bringsNew", None)
                self.intentions.arrived(self.being.name, f'She thought: "{self.step.thought}"',
                                        new=gain is not None and gain >= self.minGain and not self.recurred, channel="inside")
            if getattr(self.step, "follows", None) is not None:
                self.step.follows.execute(self)   # the present: a construct does not end the chain by itself
            self.goOn = False
            self.searchedWeb = False
            if self.deciding is not None:
                self._decide(context, waiting)
            else:
                self.step.action.execute(self)
            if not self.goOn:
                break
            self.previous = None if self.turned else (thought.text, thought.conclusion)
            if not (isinstance(self.step.action, SearchWeb) or self.searchedWeb):
                self.webFound = None
        return self.formed

    # ---- the step of deciding after a thought ----

    def _decide(self, context, waiting):
        """The thought has come and is one more thing that reached the being. The same step of deciding as
        after anything else chooses what the being does now."""
        options = ["do_not_react", "think_about_it"] + (["think_of_something_new"] if on("newthought") else []) + ["search_memory"]
        if self.webSearch is not None:
            options.append("search_web")
        options.append("say_aloud")
        if waiting:
            options.append("reply")
        gain = getattr(self.step, "bringsNew", None)
        closed = ""   # by the harness: the chain cannot go on, whatever the pull
        if gain is not None and gain < self.minGain:
            closed = "brings_new"
        elif self.recurred:
            closed, self.repeated = "recurrence", True
        elif self.depth >= self.maxSteps:
            closed = "maxSteps"
        soft = {}
        if on("softgain") and closed in ("brings_new", "recurrence"):
            # softgain: a thought that brought little pulls little toward thinking on; everything else stays open
            soft = {"think_about_it": 0.0 if closed == "recurrence" else max(0.0, float(gain or 0.0)),
                    "search_memory": 1.0, "search_web": 1.0}
            closed = ""
        passes = closed in ("brings_new", "recurrence")   # a thought that brought little passes: nothing comes of it
        if passes:
            options = ["do_not_react"] + (["reply"] if waiting else [])   # but whoever waits is still owed a decision
        elif closed:
            options = [o for o in options if o not in ("think_about_it", "think_of_something_new", "search_memory", "search_web")]
        highest, lately = getattr(self.formation, "lastSimilar", (0.0, 0))
        novelty = getattr(self.formation, "lastNovelty", None)
        if on("novel") and self.intentions is not None and novelty is not None and novelty >= 0.25 and not self.recurred:
            self.intentions.reward(self.step.thought, novelty)   # a thought unlike the recent ones is pleasant in itself
        if self.intentions is not None and novelty is not None and not self.recurred:
            self.intentions.ease(1.0 - self.intentions.thoughtEases * novelty)   # fed: the newer the thought, the more of the stillness it takes away, at most half
        again = on("caught") and self.intentions is not None and bool(lately or self.recurred)
        if again:   # the same thought once more reaches the being as an event with its own feeling, not as a remark
            self.intentions.catch("think_about_it", self.step.thought, max(lately, 1))
        returning = self.intentions.stimuli(self.being.name) if self.intentions is not None else []
        returning = returning + self._kept()
        stimuli = returning + [("heard", f'{person} said: "{words}" and is waiting for an answer') for person, words, _ in waiting or []]
        stimuli.append(("thought", self.step.thought))
        follows = getattr(self.step, "follows", None)
        if follows is not None:
            stimuli.append(("new " + follows.kind, follows.text))
        if lately and not again:
            stimuli.append(("noticed", f"a thought much like this one has come {lately} time{'s' if lately > 1 else ''} lately"))
        text = context.render()
        info = {"after": "thought", "closed": closed, "bringsNew": gain, "threshold": self.minGain,
                "likeness": round(highest, 3), "alikeLately": lately}
        if len(options) == 1:
            self.deciding.passed(stimuli, options[0], info)   # nothing to choose from: the harness closes it, no call
            return
        damp = dict(self.intentions.damp()) if self.intentions is not None else {}
        for o, factor in soft.items():
            damp[o] = damp.get(o, 1.0) * factor
        self._wearNew(damp, options)
        made = self.deciding.decide(self.being.name, text, stimuli, options, self.habituationStep ** lately, info, damp=damp)
        if returning:
            self.intentions.came()
        self._carryOut(made.reaction, text, stimuli, self.step.thought)

    def _decideOnWhatReturns(self, context):
        """Before a thought comes: what the being wanted and has not come reaches it as a stimulus of its own,
        and the same step of deciding chooses. Returns whether a thought follows."""
        stimuli = self.intentions.stimuli(self.being.name) + self._kept()
        if not stimuli:
            return True
        options = ["do_not_react", "think_about_it"] + (["think_of_something_new"] if on("newthought") else []) + ["search_memory"]
        if self.webSearch is not None:
            options.append("search_web")
        options.append("say_aloud")
        text = context.render()
        damp = dict(self.intentions.damp())
        self._wearNew(damp, options)
        made = self.deciding.decide(self.being.name, text, stimuli, options, info={"after": "clock"}, damp=damp)
        self.intentions.came()
        self.goOn = False
        if made.reaction == "think_of_something_new":
            self._turn()
            return True
        if made.reaction == "think_about_it" and self.intentions.open:
            return True   # thinking about what it already wants serves that intention; the thought sees it among its wants
        self._carryOut(made.reaction, text, stimuli, "nothing in particular")
        return self.goOn

    def _kept(self):
        """constructs: what the being has made up its mind to do or wants to reach reaches it again as a stimulus."""
        if not on("constructs"):
            return []
        held = [c for c in self.slot.held() if getattr(c, "kind", "") in ("decision", "goal")]
        held = sorted(held, key=lambda c: c.happenedAt)[-2:]
        return [(c.kind, c.text) for c in held]

    def _carryOut(self, reaction, text, stimuli, about):
        """The reaction that was drawn is carried out; what the being wants of it is kept open."""
        small = self.deciding.small(text)
        if reaction == "think_of_something_new":
            self._turn()
            self.goOn = True
        elif reaction == "think_about_it":
            self.direction, self.recalled, self.goOn = "", None, True
            if self.intentions is not None:
                self.intentions.intend(self.being.name, small, reaction, about)   # the next thought sees it among its wants
        elif reaction == "search_memory":
            query = self.deciding.write(self.being.name, small if on("smallquery") else text, stimuli, reaction)   # smallquery: what is looked for is written on the narrow view, as an intention is
            if query and self._again(reaction, query):
                return
            if query and self.intentions is not None:
                self.intentions.intend(self.being.name, small, reaction, query)
            if query:
                self.direction = query
                self.recalled = self.hippocampus.withEpisodes(self.recall.plain(query), self.episodesPerEntry)
                self.goOn = True
                if self.intentions is not None:
                    self.intentions.ease(self.intentions.actEases)   # fed: an act of its own
        elif reaction == "search_web":
            query = self.deciding.write(self.being.name, small if on("smallquery") else text, stimuli, reaction)   # smallquery: what is looked for is written on the narrow view, as an intention is
            if query and self._again(reaction, query):
                return
            if query and self.intentions is not None:
                self.intentions.intend(self.being.name, small, reaction, query)
            if query:
                try:
                    found = list(self.webSearch(query))
                except Exception:
                    found = []
                self.webFound, self.direction, self.recalled = (query, found), query, None
                self.lastWeb = self.webFound   # kept past the chain: the words that follow see it too
                self.goOn = self.searchedWeb = True
                if self.intentions is not None:
                    self.intentions.ease(self.intentions.actEases)   # fed: an act of its own
        elif reaction == "say_aloud":
            told = list(stimuli) + (self.intentions.spoken() if on("said") and self.intentions is not None else [])
            words = self.deciding.write(self.being.name, text, told, reaction, self.heardLast() if self.heardLast else "")
            if words and self._again(reaction, words):
                pass
            elif words:
                self.said.append(words)
                if self.intentions is not None:
                    self.intentions.ease(self.intentions.actEases)   # fed: its own voice
        elif reaction == "reply":
            self.answer = True

    turned = False   # newthought: the being chose to think of something new; the next thought does not start from the last one

    def _wearNew(self, damp, options):
        """newthought: each time thinking of something new brought nothing new lately, it pulls less."""
        if self.intentions is None or "think_of_something_new" not in options:
            return
        since = self.clock.now() - self.intentions.fadeAfter * self.intentions.frustrationSeconds
        again = sum(1 for at in self.intentions.__dict__.get("staleNew", []) if at >= since)
        if again:
            damp["think_of_something_new"] = self.intentions.habituationStep ** again

    def _turn(self):
        self.direction, self.recalled, self.turned = "", None, True

    def _again(self, reaction, what):
        """The same act once more is not a new act: the same words, the same thing looked for. One rule for every
        reaction that is carried out with content. It is shown, not hidden, and counts as one more try."""
        if self.intentions is None or not self.intentions.done(what, reaction):
            return False
        if on("letrepeat"):   # Eliza, 22.11.2026: a repeated act is not held back and not punished; doing it again still wears its pull
            return False
        self.deciding.note("the same act once more is not a new act: " + reaction, what)
        if on("caught"):
            self.intentions.catch(reaction, what)   # the being is not kept in the dark about it
        return True

    # ---- acts of reflection ----

    def performKeepThinking(self, action):
        """The being thinks once more. The next step is told only that it chose to keep thinking."""
        gain = getattr(self.step, "bringsNew", None)
        if gain is not None and gain < self.minGain:
            return   # by the being's own rating the thought brought little: thinking on makes no sense
        if getattr(self, "recurred", False):
            self.repeated = True
            return   # the thought is one the being already had, almost word for word: the chain ends
        if self.depth < self.maxSteps:
            self.direction = ""
            self.recalled = None
            self.goOn = True

    def performSearchMemory(self, action):
        if self.depth < self.maxSteps:
            self.direction = action.query
            self.recalled = self.hippocampus.withEpisodes(self.recall.plain(action.query), self.episodesPerEntry)
            self.goOn = True

    def performFormConstruct(self, action):
        construct = self.formation.keepConstruct(self.being.id, action.kind, action.text, self.step)
        self.slot.activate(construct, self.clock.now())
        self.formed.append(construct)

    def performDoNothing(self, action):
        return

    def performSearchWeb(self, action):
        """The present: the being looks it up in the world; the next step sees what was found."""
        if self.depth >= self.maxSteps or self.webSearch is None:
            return
        try:
            found = list(self.webSearch(action.query))
        except Exception:
            found = []
        self.webFound = (action.query, found)
        self.direction = action.query
        self.recalled = None
        self.goOn = True

    def performChooseThread(self, action):
        """The present: the being turns to another thread; the next step starts from it."""
        if self.depth >= self.maxSteps:
            return
        choice = action.choice.strip().strip("()[]").upper().lstrip("T")
        record = self.threads[int(choice) - 1] if choice.isdigit() and 0 < int(choice) <= len(self.threads) else None
        if record is not None:
            self.direction = " / ".join(IntrospectionContext._events(record)) or record.feeling
            self.recalled = [record]
        else:
            self.direction = action.choice
            self.recalled = None
        self.goOn = True

    def _threads(self, entries, count=4):
        """The present: threads the being has at hand besides what is in its state: older lived
        moments it could turn its mind to."""
        shown = {record.id for record in entries}
        older = [record for record in self.hippocampus.mostRecentlyFelt(self.entryCount + 16, livedOnly=True)
                 if record.id not in shown]
        older = older[-count:]
        self.hippocampus.withEpisodes(older, self.episodesPerEntry)
        return older

    def performAnswer(self, action):
        """The present: the chain ends; the turn composes the answer."""
        self.answer = True

    def performSpeak(self, action):
        """The present: the thought ends in words said aloud to the person beside the being."""
        self.said.append(action.words)

    # ---- helpers ----

    onThought = None   # callable(record, step, now); set by the host

    def _keepThought(self, now):
        thought, recurrence = self.formation.keepThought(self.being.id, self.step)
        self.recurred = bool(recurrence)
        if recurrence:
            self.reconsolidation.restore(thought, self.step.intensity)
        elif self.step.reinforcesId:
            target = self.hippocampus.record(self.step.reinforcesId)
            if target is not None and target.sameSign(self.step.valence):
                self.reconsolidation.restore(target, self.step.intensity)
        self.slot.activate(thought, now)
        self.formed.append(thought)
        if type(self).onThought is not None:   # concepts awake: the thought and the being's own word in it
            type(self).onThought(thought, self.step, now)
        return thought

    def _entries(self, focus):
        """The slot first; then the tail of the focus filled up with the most recently felt records,
        most recent first, without the being's own constructs, which the slot holds."""
        tail = [entry.record for entry in (focus.entries if focus else [])][-self.entryCount:]
        tailIds = {record.id for record in tail}
        room = self.entryCount - len(tail)
        extras = []
        if room > 0:
            extras = [record for record in self.hippocampus.mostRecentlyFelt(self.entryCount)
                      if record.id not in tailIds][:room]
        entries = sorted(tail + extras, key=lambda record: record.lastFelt, reverse=True)
        self.hippocampus.withEpisodes(entries, self.episodesPerEntry)
        held = self.slot.held()
        heldIds = {construct.id for construct in held}
        return held + [record for record in entries if not record.isConstruct() and record.id not in heldIds]
