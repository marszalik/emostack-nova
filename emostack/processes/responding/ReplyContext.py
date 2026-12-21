from emostack.core.promptTemplate import promptTemplate
from emostack.episode.Rendering import Rendering


class ReplyContext:
    """What the reply call sees, in the order the LLM model reads it: here and now with the senses;
    the state, each feeling with its words, strength and conclusion; the accessibility slot, when its
    thoughts are not placed in the line; the last days, what the being carries without attending to
    it: earlier today, yesterday, the days before; the applicable dispositions; the focus: the summary
    of what has left view, then the line in the order things came into view, the feelings brought in
    from before and evoked memories retold, the moments as they happened, each under its feeling
    unless the feeling is already in the state; and what is heard. Nothing is withheld."""

    WORDS = "words"
    ARRIVAL = "arrival"
    DEPARTURE = "departure"
    WAKING = "waking"                  # the present: the being's own events
    FALLING_ASLEEP = "fallingAsleep"
    OWN = (WAKING, FALLING_ASLEEP)

    def __init__(self, kind, hereAndNow, state, focusEntries, clock, feelingWords, fading, rumination,
                 words="", held=None, summary=None, dispositions=None, lastDays=None):
        self.kind = kind
        self.hereAndNow = hereAndNow
        self.state = state
        self.focusEntries = list(focusEntries)
        self.clock = clock
        self.feelingWords = feelingWords
        self.fading = fading
        self.rumination = rumination
        self.words = words
        self.held = list(held or [])
        self.summary = summary
        self.dispositions = list(dispositions or [])
        self.lastDays = lastDays
        self.parts = promptTemplate.beside(__file__, "reply.prompt")
        self.template = self._ownTemplate()

    def _ownTemplate(self):
        return promptTemplate.beside(__file__, "reply.prompt")

    # ---- the call ----

    reactions = ("reply", "do_not_react", "think_about_it")   # the turn narrows them to what makes sense now

    def system(self):
        if "«REACTIONS»" not in self.template.text("system"):
            return self.template.text("system")   # a context without reactions of its own (the appraisal)
        listed = "\n".join(self.template.text("is_" + name).rstrip("\n") for name in self.reactions)
        text = self.template.fill("system", REACTIONS=listed)
        if self.stream == "reply":   # streams: the being speaks from what it has just thought, not from the state laid out before it
            text = self.parts.text("streamIntro").strip("\n") + "\n\n" + text.partition("\n\n")[2]
        return text

    stream = None    # streams (Eliza, 18.12.2026): "inner" = deciding, wanting, judging: the state and the thoughts, no record of who said what;
                     # "reply" = the words: what the inner stream has just made, and of what was said before only what it reached for
    aim = None       # streams: {"thought", "want", "do"} made by the inner stream before the words
    pulled = ()      # streams: what was said before and the being reached for, as it was said

    def user(self, forModel=""):
        """The call as the model `forModel` reads it: a block worded for that model replaces the common one."""
        if self.kind == self.ARRIVAL or self.kind in self.OWN:
            schema = self.template.text("schemaArrival")
            layout = "userEvent" if self.kind in self.OWN else "userArrival"
        else:
            schema = self.template.fill("schemaWords", INTERLOCUTOR=self.hereAndNow.person)
            layout = "userWords"
        text = self.template.fill(layout, forModel, CONTEXT=self.render(), INTERLOCUTOR=self.hereAndNow.person,
                                  INPUT=self.words, SCHEMA=schema)
        return self._withBody(text) if layout == "userWords" else text

    body = None   # against: the body's raw signal of this moment (what was heard goes against a want), or None

    def _withBody(self, text):
        """against (Eliza, 18.12.2026): the body has already given how this moment is in its rawest form. The being is told so
        before it writes what the moment is for it, and the number of the feeling is the body's."""
        if not self.body or self.stream == "reply":   # streams: the sign of the moment has done its work in the inner stream
            return text
        ask = text.rfind("Now write ")
        if ask < 0:
            return text
        start = text.rfind("\n", 0, ask) + 1
        told = self.template.fill("bodyAgainst", WANT=self.body["want"], SIGNAL=self.body["signal"]).rstrip("\n")
        text = text[:start] + told + "\n\n" + text[start:]
        text = text.replace('"valence": <-1.0 .. +1.0>,', '"valence": %.2f,' % self.body["valence"], 1)
        return text.replace('"intensity": <0.0 .. 1.0>', '"intensity": %.2f' % self.body["intensity"], 1)

    def responseFormat(self):
        return self.template.json("responseFormatArrival" if self.kind == self.ARRIVAL or self.kind in self.OWN
                                  else "responseFormatWords")

    # ---- the context ----

    def render(self):
        lines = [self.parts.fill("header" if self.hereAndNow.person else "headerAlone",
                                 BEING=self.hereAndNow.beingName, PERSON=self.hereAndNow.person)]
        if self.stream == "reply":
            if self.pulled:
                lines.append(self.parts.text("pulledHead").rstrip("\n"))
                lines.extend(self.parts.fill("pulledLine", TEXT=" ".join(str(text).split())).rstrip("\n") for text in self.pulled)
            if self.aim:
                lines.append(self.parts.fill("aim", THOUGHT=self.aim.get("thought", ""), WANT=self.aim.get("want", ""),
                                             DO=self.aim.get("do", "")).rstrip("\n"))
            if self.caught:
                lines.append("\n" + self.caught)
            return "\n".join(lines)
        lines.append("\n" + self.hereAndNow.senses.render())
        lines.extend(self._presence())
        self._renderState(lines)
        self._renderSlot(lines)
        self._renderLastDays(lines)
        self._renderDispositions(lines)
        self._renderKnown(lines)
        self._renderFocus(lines)
        self._renderFound(lines)
        if self.chosen:   # the choice of a want (18.12.2026): what the being decided to go after stands before it when it writes its words
            lines.append(self.parts.fill("chosenWant", WANT=self.chosen).rstrip("\n"))
        if self.caught:
            lines.append("\n" + self.caught)
        return "\n".join(lines)

    chosen = ""   # the want the being chose to go after now; empty when it chose none

    caught = ""   # caughtreply: the being was about to say the same words once more

    foundInWorld = None   # the present: callable() -> (query, [found]) or None, what the being has just looked up in the world

    def _renderFound(self, lines):
        """What the being looked up reached it, so whatever it does next sees it, its words included."""
        found = self.foundInWorld() if self.foundInWorld is not None else None
        if not found:
            return
        from emostack.core.promptTemplate import promptTemplate
        import emostack.processes.introspection.IntrospectionContext as home
        words = promptTemplate.beside(home.__file__, "introspection.prompt")
        lines.append("\n" + words.fill("webHead", QUERY=found[0]).strip("\n"))
        lines.extend([words.fill("web", TEXT=text).rstrip("\n") for text in found[1]] or [words.text("webNothing").rstrip("\n")])

    def _presence(self):
        now = self.hereAndNow.now
        lines = [self.parts.fill("stateHead", NOW=self.clock.formatAbsolute(now), UNIX=f"{now:.0f}")]
        others = self.hereAndNow.otherSessions
        if not others:
            lines.append(self.parts.text("noOthers"))
            return lines
        lines.append(self.parts.text("othersHead"))
        for session in others:
            last = (self.clock.formatAgo(session.lastTurnAt, now) if session.lastTurnAt
                    else self.parts.text("otherNoTurn"))
            lines.append(self.parts.fill("other", PERSON=session.person,
                                         DURATION=self.clock.formatDuration(now - session.startedAt),
                                         LAST=last, TURNS=session.turnCount))
        return lines

    ownFeelings = None   # the present: callable() -> [(valence, intensity, text)], what the clock makes the being feel now

    def _renderState(self, lines):
        entries = list(self.state or [])
        own = list(self.ownFeelings()) if self.ownFeelings is not None else []
        if not entries and not own:
            lines.append(self.parts.text("noFeelings"))
            return
        now = self.hereAndNow.now
        lines.append(self.parts.text("feelingsHead"))
        for valence, intensity, text in own:   # felt now, so they stand first
            lines.append(self.parts.fill("feeling", AGO="now", TAG=self.parts.text("tagAlone").rstrip("\n"),
                                         WORDS=self.feelingWords.describe(valence, intensity), FEELING=text, RECUR="", CONCLUSION=""))
        clusters = sorted(self.rumination.cluster(entries),
                          key=lambda cluster: -cluster.representative.feltAt(now, self.fading))
        for cluster in clusters:
            record = cluster.representative
            lines.append(self.parts.fill(
                "feeling", AGO=self.clock.formatAgo(record.happenedAt, now),
                TAG=self._tag(record), WORDS=self._words(record), FEELING=record.feeling,
                RECUR=self.parts.fill("recur", COUNT=cluster.count) if cluster.count > 1 else "",
                CONCLUSION=self.parts.fill("conclusion", TEXT=record.conclusion) if record.conclusion else ""))

    def _renderSlot(self, lines):
        if not self.held:
            return
        now = self.hereAndNow.now
        lines.append(self.parts.text("slotHead"))
        for construct in self.held:
            lines.append(self.parts.fill("slotEntry", AGO=self.clock.formatAgo(construct.happenedAt, now),
                                         STATEMENT=construct.statement()))

    def _renderLastDays(self, lines):
        """The last days, beside the focus: what the being carries of its recent days without
        attending to it, each part as its own account; nothing when the layer holds nothing."""
        days = self.lastDays
        if days is None or days.isEmpty() or self.stream == "inner":   # streams: an account of what happened is not shown to the inner stream
            return
        lines.append(self.parts.text("lastDaysHead"))
        for part, text in (("lastDaysToday", days.today), ("lastDaysYesterday", days.yesterday),
                           ("lastDaysBefore", days.before)):
            if text.strip():
                lines.append(self.parts.fill(part, TEXT=text.strip().replace("\n", " ")))

    knownConcepts = None   # concepts: callable() -> [(top, content)], what the being knows; set only when concepts are switched on

    def _renderKnown(self, lines):
        present = {record.id for record in self.state or []} | {entry.record.id for entry in self.focusEntries}
        known = self.knownConcepts(present) if self.knownConcepts is not None else []   # the ids of what stands in the present, for a host that shows only what they rest on
        if not known:
            return
        lines.append(self.parts.text("knownHead"))
        lines.extend(self.parts.fill("known", TOP=top, CONTENT=content) for top, content in known)

    def _renderDispositions(self, lines):
        if not self.dispositions:
            return
        lines.append(self.parts.text("dispositionsHead"))
        lines.extend(self.parts.fill("disposition", RULE=rule) for rule in self.dispositions)

    def _renderFocus(self, lines):
        if self.stream == "inner":   # streams: of the line only the being's own thoughts; who said what is not shown
            own = [line for entry in self.focusEntries if entry.isHeldThought() for line in ReplyContext._entry(self, entry)]
            if own:
                lines.append(self.parts.text("thoughtsHead").rstrip("\n"))
                lines.extend(own)
            return
        if self.summary is not None and not self.summary.isEmpty():
            lines.append(self.parts.text("summaryHead"))
            if self.summary.before.strip():
                lines.append(self.parts.fill("summaryBefore", TEXT=self.summary.before.strip().replace("\n", " ")))
            if self.summary.during.strip():
                lines.append(self.parts.fill("summaryDuring", TEXT=self.summary.during.strip().replace("\n", " ")))
        if not self.focusEntries:
            return
        lines.append(self.parts.text("focusHead"))
        lines.append(self.parts.text("conversationHead"))
        for entry in self.focusEntries:
            lines.extend(self._entry(entry))

    def _entry(self, entry):
        """A held thought is its own statement. An entry whose feeling is in the state shows only its
        event: the feeling is not repeated."""
        now = self.hereAndNow.now
        record = entry.record
        if entry.isHeldThought():
            return [self.parts.fill("entryThought", AGO=self.clock.formatAgo(record.happenedAt, now),
                                    STATEMENT=record.statement())]
        rendering = Rendering.RETOLD if entry.isFromBefore() else Rendering.AS_IT_HAPPENED
        episodes = sorted(record.episodes or [], key=lambda episode: episode.happenedAt)
        texts = [episode.text(rendering) for episode in episodes if episode.text(rendering)]
        head = texts[0] if len(texts) == 1 else ""
        if self._isFelt(record):
            line = self.parts.fill("entryEventsOnly", AGO=self.clock.formatAgo(record.happenedAt, now),
                                   TAG=self._tag(record), EVENT=head)
        else:
            line = self.parts.fill("entry", AGO=self.clock.formatAgo(record.happenedAt, now),
                                   TAG=self._tag(record), WORDS=self._words(record), FEELING=record.feeling,
                                   EVENT=self.parts.fill("entryEvent", EVENT=head) if head else "")
        subs = []
        if len(texts) > 1:
            subs = [self.parts.fill("subEvent", AGO=self.clock.formatAgo(episode.happenedAt, now),
                                    EVENT=episode.text(rendering)) for episode in episodes]
        return [line] + subs

    # ---- helpers ----

    def _words(self, record):
        return self.feelingWords.describe(record.valence, record.feltAt(self.hereAndNow.now, self.fading))

    def _isFelt(self, record):
        return any(felt.id == record.id for felt in (self.state or []))

    def _lineEvents(self):
        return {episode.text(Rendering.AS_IT_HAPPENED)
                for entry in self.focusEntries if not entry.isHeldThought()
                for episode in (entry.record.episodes or [])}

    def _tag(self, record):
        person = self.hereAndNow.person
        if record.isGiven():
            return self.parts.text("tagGiven")
        events = " / ".join(episode.text(Rendering.AS_IT_HAPPENED) for episode in (record.episodes or []))
        mentions = f"{events} {record.conclusion}".lower()
        author = record.author.name
        if person and person.lower() in mentions:
            if record.author.isPerson(person):
                return self.parts.fill("tagAbout", PERSON=person)
            return self.parts.fill("tagAboutToldBy", PERSON=person, TELLER=author)
        if not author:
            return self.parts.text("tagAlone")   # the present: the being's own events
        if record.author.isPerson(person):
            return self.parts.text("tagSamePerson")
        return self.parts.fill("tagWith", PERSON=author)
