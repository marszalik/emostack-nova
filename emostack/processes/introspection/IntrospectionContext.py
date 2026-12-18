from emostack.core.promptTemplate import promptTemplate
from emostack.episode.Rendering import Rendering


class IntrospectionContext:
    """What introspection sees: here and now; the accessibility slot first, then the last records
    from the focus and the hippocampus with their episodes, without fading; what its own search
    brought; mid-turn, the moment the being stopped at; in a chain, the previous thought. The applicable
    dispositions, the conversation summary and the felt strength are withheld."""

    gapSeconds = 6 * 3600

    def __init__(self, beingName, now, entries, clock, feelingWords, person=None, previous=None, direction="",
                 recalled=None, waiting=None, threads=None, web=None, canSearchWeb=False, present=None, form=None, wants=None):
        """previous: (text, conclusion) of the thought or the moment the chain continues from."""
        self.beingName = beingName
        self.wants = list(wants or [])   # the present: what the being wants and has not come yet (text, for how long)
        self.now = now
        self.entries = list(entries)
        self.clock = clock
        self.feelingWords = feelingWords
        self.person = person
        self.previous = previous
        self.direction = direction
        self.recalled = list(recalled or [])
        self.web = web                         # the present: (query, [found]) from the web
        self.canSearchWeb = canSearchWeb
        self.threads = list(threads or [])   # the present: other threads the being could turn to
        self.waiting = list(waiting or [])   # the present: (person, words, feeling) spoken and not answered
        self.form = form if present is not None else None   # "one" | "two": the thought is asked as a reaction
        self.gain = bool(self.form)   # the being rates how much the thought brought; the chain rests on it
        self.why = bool(self.form) and self.form.endswith("-why")   # a test: the being names why it chose its reaction
        if self.why:
            self.form = self.form[:-len("-why")]
        self.present = present               # the present: the moment as a reaction sees it, already rendered
        if present is not None:
            self.entries = []                # nothing is indexed there, so nothing can be reinforced by index
        self.template = promptTemplate.beside(__file__, "introspection.prompt")

    # ---- the thought asked as a reaction (thoughtAsReaction) ----

    thinkOn = True    # chains of thoughts are allowed again (Eliza, 17.11, evening); False cuts think_about_it among the reactions to a thought
    CONSTRUCTS = ["create_belief", "create_decision", "create_goal", "create_dream"]
    HINTS = {"think_about_it": "what you think on about", "search_memory": "what you look for in your memory",
             "search_web": "what you look for in the world", "say_aloud": "what you say"}
    OLD = {"do_not_react": "end", "think_about_it": "keep_thinking", "search_memory": "search_more",
           "search_web": "search_web", "say_aloud": "say", "reply": "reply"}

    turnedNow = False   # newthought: set for the one thought that follows the choice to think of something new
    turnedTo = ""      # threads: what the attention turned to, named for that one thought
    wordField = None   # concepts awake: "own_word" or "about" adds that field to the thought; None = no field

    def options(self):
        """The reactions that make sense now; the harness decides, not the wording."""
        # a thought does not call the next thought (Eliza, 17.11): thinking goes on with the next trigger
        options = ["do_not_react"] + (["think_about_it"] if self.thinkOn else []) + ["search_memory"]
        if self.canSearchWeb:
            options.append("search_web")
        options.append("say_aloud")   # also alone: the being may speak into the empty room (Eliza, 17.11)
        if self.waiting:
            options.append("reply")
        return options + (self.CONSTRUCTS if self.form == "one" else [])

    def _thoughtUser(self):
        if self.form == "thought":   # the thought alone; what to do is decided in the step of deciding
            last = ""
            if self.previous is not None:
                text, conclusion = self.previous
                last = self.template.fill("thoughtLast", THOUGHT=text[:300], CONCLUSION=(conclusion or "")[:300]).rstrip("\n") + "\n"
            if last:
                last += "\n"
            if self.turnedNow:   # newthought: the being chose to think of something new
                last = self.template.text("thoughtTurned").rstrip("\n") + "\n\n"
                if self.turnedTo:   # threads: the harness names what the attention turned to
                    last = "Your attention has left what it was on and turned to " + self.turnedTo + "\n\n"
            wants = ""
            if self.wants and not self.turnedNow:   # part of the present, like everything else the thought comes from
                wants = "\n" + self.template.text("wantsHead").rstrip("\n") + "\n" + "\n".join(
                    self.template.fill("want", TEXT=text, AGO=ago).rstrip("\n") for text, ago in self.wants) + "\n"
            schema = self.template.text("thoughtOnlySchema").rstrip("\n")
            if self.wordField:   # concepts awake: the being's own word for what the thought is about, beside its feeling
                part = self.template.text("thoughtOwnWord" if self.wordField == "own_word" else "thoughtAbout").rstrip("\n")
                tail = '    "intensity": <0.0 .. 1.0>\n  },'
                assert tail in schema
                schema = schema.replace(tail, '    "intensity": <0.0 .. 1.0>,\n' + part + "\n  },")
            return self.template.fill("thoughtOnlyUser", CONTEXT=self.render() + wants, LAST=last, SCHEMA=schema)
        options = self.options()
        texts = [f"{o}: {self.HINTS[o]}" for o in options if o in self.HINTS]
        if self.form == "one":
            texts.append(", ".join(self.CONSTRUCTS) + ": the belief, decision, goal or dream itself")
        empty = " and ".join(o for o in options if o in ("do_not_react", "reply"))
        schema = self.template.fill("thoughtSchema", OPTIONS="|".join(options), TEXTS="; ".join(texts), EMPTY=empty,
                                    CREATE=(self.template.text("thoughtCreate").rstrip("\n") + "\n" if self.form == "two" else "") +
                                           (self.template.text("thoughtGain").rstrip("\n") + "\n" if self.gain else ""))
        if self.why:
            schema = schema.rstrip().rstrip("}").rstrip() + ",\n" + self.template.text("thoughtWhy").rstrip("\n") + "\n}"
        last = ""
        if self.previous is not None:
            text, conclusion = self.previous
            last = self.template.fill("thoughtLast", THOUGHT=text[:300], CONCLUSION=(conclusion or "")[:300]).rstrip("\n") + "\n"
            if self.direction:
                last += self.template.fill("thoughtDirection", INTENT=self.direction).rstrip("\n") + "\n"
            last += "\n"
        return self.template.fill("thoughtUser", CONTEXT=self.render(), LAST=last, SCHEMA=schema)

    def _thoughtFormat(self):
        choice = lambda enum: {"type": "object", "properties": {"type": {"type": "string", "enum": enum},
                                                               "text": {"type": "string"}},
                               "required": ["type", "text"], "additionalProperties": False}
        number, string = {"type": "number"}, {"type": "string"}
        properties = {"thought": string,
                      "emothought": {"type": "object", "properties": {"emo_summary": string, "conclusion": string,
                                                                     "valence": number, "intensity": number},
                                     "required": ["emo_summary", "conclusion", "valence", "intensity"],
                                     "additionalProperties": False}}
        if self.wordField and self.form == "thought":
            properties["emothought"]["properties"][self.wordField] = string
            properties["emothought"]["required"].append(self.wordField)
        if self.form in ("two", "thought"):
            properties["create"] = choice(["create_nothing"] + self.CONSTRUCTS)
        if self.gain:
            properties["brings_new"] = number
        if self.form != "thought":
            properties["reaction"] = {"type": "string", "enum": self.options()}
            properties["text"] = string
        if self.why:
            properties["why_this_reaction"] = string
        return {"type": "json_schema", "json_schema": {"name": "emostack_thought", "schema": {
            "type": "object", "properties": properties, "required": list(properties), "additionalProperties": False}}}

    def normalize(self, answer):
        """The answer in the shape the reflection reads (next / follows / action)."""
        if not self.form:
            return answer
        emo = answer.get("emothought") or {}
        flat = {"thought": answer.get("thought"), "emo_summary": emo.get("emo_summary"),
                "conclusion": emo.get("conclusion"), "valence": emo.get("valence"), "intensity": emo.get("intensity"),
                "reinforces": -1, "brings_new": answer.get("brings_new")}
        if self.wordField:
            flat["own_word"] = emo.get(self.wordField)
        reaction, text = str(answer.get("reaction") or ""), answer.get("text") or ""
        if reaction in self.CONSTRUCTS:
            flat["action"] = {"type": reaction[len("create_"):], "text": text}
            return flat
        flat["next"] = {"type": self.OLD.get(reaction, "end"), "text": text}
        create = answer.get("create") or {}
        kind = str(create.get("type") or "")
        flat["follows"] = {"type": kind[len("create_"):] if kind in self.CONSTRUCTS else "none",
                           "text": create.get("text") or ""}
        return flat

    def system(self):
        if self.form == "thought":
            return self.template.fill("thoughtOnlySystem", CONSTRUCTS="\n".join(
                self.template.text("is_" + option).rstrip("\n") for option in self.CONSTRUCTS))
        if self.form:
            reactions = "\n".join(self.template.text("is_" + option).rstrip("\n") for option in self.options())
            return self.template.fill("thoughtSystem", REACTIONS=reactions)
        text = self.template.text("system")
        if self.person:   # the present: with someone beside, a thought may end in speech
            text += self.template.fill("systemSay", PERSON=self.person)
        if self.waiting:
            text += self.template.text("systemReply")
        if self.threads:
            text += self.template.text("systemThreads")
        if self.canSearchWeb:
            text += self.template.text("systemWeb")
        return text

    def user(self):
        if self.form:
            return self._thoughtUser()
        return self.template.fill("user", CONTEXT=self.render(), REFLECT_HEAD=self._head(),
                                  SCHEMA=self.template.text("schema"))

    def responseFormat(self):
        if self.form:
            return self._thoughtFormat()
        return self.template.json("responseFormat")

    def render(self):
        words = self.template
        if self.present is not None:
            threads = [] if self.form else self._threadLines()
            if self.turnedNow:   # newthought: attention turns away, so what it was on is not in view for this one thought
                return "\n".join([self._awayFrom(self.present)] + (self._recalled() if self.turnedTo else []) + self._webLines() + self._waiting())
            return "\n".join([self.present] + self._recalled() + threads + self._webLines() + self._waiting())
        lines = [words.fill("headConversation", BEING=self.beingName, PERSON=self.person) if self.person
                 else words.fill("headAlone", BEING=self.beingName),
                 words.fill("now", NOW=self.clock.formatAbsolute(self.now))]
        if not self.entries:
            lines.append(words.text("empty"))
            lines.extend(self._recalled())
            lines.extend(self._waiting())
            return "\n".join(lines)
        lines.append(words.text("stateHead"))
        since = self.now - self.entries[0].lastFelt
        if since > self.gapSeconds:
            lines.append(words.fill("gap", DURATION=self.clock.formatDuration(since)))
        lines.append(words.text("indexNote"))
        for index, record in enumerate(self.entries):
            events = self._events(record)
            lines.append(words.fill(
                "entry", INDEX=index, AGO=self.clock.formatAgo(record.happenedAt, self.now), WHO=self._who(record),
                WORDS=self.feelingWords.describe(record.valence, record.intensity), FEELING=record.feeling,
                EVENT=words.fill("entryEvent", EVENT=events[0]) if len(events) == 1 else "",
                CONCLUSION=record.conclusion))
            if len(events) > 1:
                lines.extend(words.fill("subEvent", EVENT=event) for event in events)
        lines.extend(self._recalled())
        lines.extend(self._threadLines())
        lines.extend(self._webLines())
        lines.extend(self._waiting())
        return "\n".join(lines)

    AWAY_SECTIONS = ("=== THE LAST DAYS", "=== WHAT YOU KNOW")
    AWAY_LINES = ("YOUR OWN earlier thought", "You wanted:", "You thought:", "| on your own]")

    def _awayFrom(self, present):
        """The present without the thread the attention was on: the being's own trail of thoughts, what it wanted of
        them, and what it carries about them. What others said and what it was given at birth stay."""
        kept, skipping = [], False
        for line in present.split("\n"):
            if line.startswith("=== "):
                skipping = line.startswith(self.AWAY_SECTIONS)
            if skipping or any(mark in line for mark in self.AWAY_LINES):
                continue
            kept.append(line)
        return "\n".join(kept)

    def _webLines(self):
        if not self.web:
            return []
        query, found = self.web
        lines = [self.template.fill("webHead", QUERY=query)]
        lines += [self.template.fill("web", TEXT=text) for text in found] or [self.template.text("webNothing")]
        return lines

    def _threadLines(self):
        if not self.threads:
            return []
        return [self.template.text("threadsHead")] + [
            self.template.fill("thread", N=n, AGO=self.clock.formatAgo(record.happenedAt, self.now),
                               WHO=self._who(record), FEELING=record.feeling,
                               EVENTS=" / ".join(self._events(record))[:240])
            for n, record in enumerate(self.threads, 1)]

    def _waiting(self):
        if not self.waiting:
            return []
        return [self.template.text("waitingHead")] + [
            self.template.fill("waiting", PERSON=person, WORDS=words, FEELING=feeling or "-")
            for person, words, feeling in self.waiting]

    def _recalled(self):
        if not self.recalled:
            return []
        lines = [self.template.text("recalledHead")]
        for record in self.recalled:
            lines.append(self.template.fill(
                "recalled", AGO=self.clock.formatAgo(record.happenedAt, self.now), WHO=self._who(record),
                WORDS=self.feelingWords.describe(record.valence, record.intensity), FEELING=record.feeling,
                EVENTS=" / ".join(self._events(record))))
        return lines

    def _head(self):
        if self.previous is not None:
            text, conclusion = self.previous
            direction = (self.template.fill("direction", INTENT=self.direction) if self.direction
                         else self.template.text("noDirection"))
            return self.template.fill("continuation", THOUGHT=text[:300], CONCLUSION=(conclusion or "")[:300],
                                      DIRECTION=direction)
        return self.template.text("reflectWaiting" if self.waiting else "reflect")

    def _who(self, record):
        if record.isConstruct():
            return self.template.text("whoSelf")
        if record.isGiven():
            return self.template.text("whoGiven")
        if not record.author.name:
            return self.template.text("whoAlone")   # the present: the being's own events
        return self.template.fill("whoPerson", PERSON=record.author.name)

    @staticmethod
    def _events(record):
        if record.isConstruct():
            return [record.statement()]
        episodes = sorted(record.episodes or [], key=lambda episode: episode.happenedAt)
        return [text for text in (episode.text(Rendering.RETOLD) for episode in episodes) if text]
