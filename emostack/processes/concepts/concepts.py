import math

from emostack.core.ProcessorError import ProcessorError
from emostack.core.promptTemplate import promptTemplate


class concepts:
    """Concepts form in sleep, from what the being lived through since it last slept.

    The top of a concept is the being's own word. The being is asked for it in the first person and the
    code keeps it as a candidate; it becomes a concept when it comes back on a later day: the being names
    it again, or points to enough of that day as being about it.
    The being itself points to the records of the day that are about its word, and the code keeps these
    links (many to many). The content, what the being knows about it, is asked in the first person once enough of
    the day rests on the concept, and every content is kept. A concept has no valence."""

    temperature = 0.3

    def __init__(self, processor, embedder, hippocampus, repository, being, sameWord=0.8, contentFrom=8, lines=30, batch=40,
                 carry=True, settles=3, settlesShare=0.2, patience=4, sameThing=0.6):
        self.processor = processor
        self.embedder = embedder
        self.hippocampus = hippocampus
        self.repository = repository
        self.being = being
        self.sameWord = sameWord        # two words are the same top when their vectors are this close
        self.contentFrom = contentFrom  # the content is asked once this many of the day's records rest on the concept
        self.lines = lines
        self.batch = batch              # the being points to the lines about its word this many at a time
        self.carry = carry              # the being is shown what it knew before
        self.settles = settles          # a named word becomes a concept when, on a later day, the being points to at least this many lines about it
        self.settlesShare = settlesShare  # and to at least this share of the day
        self.patience = patience        # so many of the latest named words are still waited for
        self.sameThing = sameThing      # a word that rests on this share of what a concept rests on today is another word for that concept
        self.template = promptTemplate.beside(__file__, "concepts.prompt")

    def night(self, since, until=None, now=None):
        """One night. Returns what happened: the words named, what became a concept, what was linked and written."""
        everything = [record for record in self.hippocampus.all() if not record.isGiven()]
        day = sorted((record for record in everything
                      if record.happenedAt >= since and (until is None or record.happenedAt < until)),
                     key=lambda record: record.happenedAt)
        now = now if now is not None else (day[-1].happenedAt if day else since)
        report = {"records": len(day), "named": [], "became": [], "joined": [], "linked": {}, "written": {}}
        if len(day) < 3:
            return report
        system = self.template.fill("system", BEING=self.being.name)
        for word in self._words(system, day):
            vector = self.embedder.embed(word.lower())
            known = self.repository.all(self.being.id)
            same = max(known, key=lambda concept: self._cosine(concept["vector"], vector), default=None)
            if same is not None and self._cosine(same["vector"], vector) >= self.sameWord:
                becomes = same["state"] == "candidate" and same["lastNamedAt"] < since
                if same["lastNamedAt"] < since:   # naming it twice in one night is one naming
                    self.repository.named(same, word, now, becomes)
                    if becomes:
                        report["became"].append(word)
            else:
                self.repository.add(self.being.id, word, vector, now)
            report["named"].append(word)
        waiting = [concept for concept in self.repository.all(self.being.id)
                   if concept["state"] == "candidate" and concept["lastNamedAt"] < since]
        waiting = sorted(waiting, key=lambda concept: concept["lastNamedAt"])[-self.patience:]   # an old word that never came back is let go
        held = {}   # what each concept rests on today, to tell a new word for the same thing from a new thing
        for concept in [c for c in self.repository.all(self.being.id) if c["state"] == "concept"] + waiting:
            resting = self._pointed(system, concept, day)
            ids = {record.id for record in resting}
            if concept["state"] == "candidate":
                # a word settles when the being finds it again in a later day: in enough of what it lived through
                if len(resting) < max(self.settles, self.settlesShare * len(day)):
                    continue
                same = max(held, key=lambda other: len(ids & held[other][1]), default=None)
                if same is not None and len(ids & held[same][1]) >= self.sameThing * min(len(ids), len(held[same][1])):
                    # it rests on the same of the day as a concept the being already has: another word for it
                    self.repository.absorb(held[same][0], concept)
                    report["joined"].append((concept["top"], held[same][0]["top"]))
                    continue
                self.repository.named(concept, concept["top"], now, True)
                report["became"].append(concept["top"])
            held[concept["id"]] = (concept, ids)
            for record in resting:
                self.repository.link(concept["id"], record.id, now)
            report["linked"][concept["top"]] = len(resting)
            if len(resting) >= self.contentFrom:
                content = self._content(system, concept, resting)
                if content:
                    self.repository.setContent(concept["id"], content, now, len(resting))
                    report["written"][concept["top"]] = content
        return report

    span = 240.0   # awake: a word settles when the thoughts it came in are spread over at least this many seconds

    def awake(self, record, word, now):
        """Awake: the being's own word came with a thought. The code keeps it and links the thought to it. The
        word becomes a concept when it has come in enough thoughts spread in time; nothing is read back. What
        the being knows about it is asked once enough new thoughts rest on it. Returns what happened."""
        report = {"named": [], "became": [], "written": {}}
        word = " ".join(str(word or "").split()).strip("'\"«»„”")
        if not word or len(word) > 80:
            return report
        known = self.repository.all(self.being.id)
        same = next((c for c in known if word.lower() in {form.lower() for form in c["forms"]}), None)
        if same is None:
            vector = self.embedder.embed(word.lower())
            near = max(known, key=lambda concept: self._cosine(concept["vector"], vector), default=None)
            if near is not None and self._cosine(near["vector"], vector) >= self.sameWord:
                same = near
        if same is None:
            self.repository.add(self.being.id, word, vector, now)
            same = next(c for c in self.repository.all(self.being.id) if c["top"] == word)
            report["named"].append(word)
        else:
            self.repository.seen(same, word, now)
        self.repository.link(same["id"], record.id, now)
        links = self.repository.linkTimes(same["id"])
        written = self.repository.contents(same["id"])
        came = sum(self.repository.all(self.being.id)[[c["id"] for c in self.repository.all(self.being.id)].index(same["id"])]["forms"].values())
        fresh = came - (written[-1][2] if written else 0)   # how many times the word has come since the being last said what it knows
        # the word is kept and linked from the first time; counting only says when to ask what it knows:
        # first after contentFrom times, then each time it has come as many times again as before (3, 6, 12, ...), so a word that settles is rewritten ever more rarely
        if fresh >= max(self.contentFrom, written[-1][2] if written else 0):
            if same["state"] == "candidate":
                self.repository.settle(same, now)
                report["became"].append(same["top"])
            resting = [r for r in (self.hippocampus.record(recordId) for recordId, _ in links[-self.lines:]) if r is not None]
            self.hippocampus.withEpisodes(resting, 3)
            concept = next(c for c in self.repository.all(self.being.id) if c["id"] == same["id"])
            self.withEvents = True   # awake: what happened stands beside what was felt, so that what was said can be known
            try:
                content = self._content(self.template.text("systemAwake").rstrip("\n"), concept, resting) if resting else ""
            finally:
                self.withEvents = False
            if content:
                self.repository.setContent(concept["id"], content, now, came)
                report["written"][concept["top"]] = content
        return report

    def forgotten(self):
        """Links to records that sleep folded away or forgot are dropped; the concept stays."""
        alive = {record.id for record in self.hippocampus.all()}
        for concept in self.repository.all(self.being.id):
            self.repository.dropLinksTo([recordId for recordId in self.repository.links(concept["id"]) if recordId not in alive])

    def _words(self, system, day):
        try:
            answer = self.processor.chatJson(system, self.template.fill("word", LINES=self._lines(day)), self.temperature,
                                             self.template.json("responseFormat"), purpose="conceptWord")
        except ProcessorError:
            return []
        words, seen = [], set()
        for word in answer.get("words") or []:
            word = " ".join(str(word).split())
            if word and word.lower() not in seen and len(word) <= 60:
                seen.add(word.lower())
                words.append(word)
        return words

    def _pointed(self, system, concept, records):
        """The being itself points to the lines that are about its word, a batch at a time."""
        resting = []
        for start in range(0, len(records), self.batch):
            part = records[start:start + self.batch]
            try:
                answer = self.processor.chatJson(
                    system, self.template.fill("about", LINES=self._listing(part), TOP=concept["top"]), 0.0,
                    self.template.json("responseFormat"), purpose="conceptLinks")
            except ProcessorError:
                continue
            numbers = {int(n) for n in (answer.get("lines") or []) if isinstance(n, (int, float)) or str(n).isdigit()}
            resting += [record for number, record in enumerate(part, 1) if number in numbers]
        return resting

    def _content(self, system, concept, resting):
        name = "knowsCarried" if self.carry and concept["content"] else "knows"
        if self.withEvents:
            name = name.replace("knows", "knowsAwake")
        try:
            answer = self.processor.chatJson(
                system, self.template.fill(name, LINES=self._lines(resting), TOP=concept["top"], BEFORE=concept["content"]),
                self.temperature, self.template.json("responseFormat"), purpose="conceptContent")
        except ProcessorError:
            return ""
        return " ".join(str(answer.get("what") or "").split())

    def _lines(self, records):
        step = max(1.0, len(records) / self.lines)   # a long day is read evenly from its start to its end
        return self._listing([records[int(index * step)] for index in range(min(self.lines, len(records)))])

    withEvents = False

    def _listing(self, chosen):
        if self.withEvents:
            happened = lambda record: " / ".join(" ".join(str(e.asItHappened).split()) for e in reversed(getattr(record, "episodes", None) or []))[:400]
            return "\n".join(self.template.fill("lineEvent", N=number + 1, EVENT=happened(record) or "a thought",
                                                FEELING=" ".join(record.feeling.split()), CONCLUSION=" ".join(record.conclusion.split()))
                             for number, record in enumerate(chosen))
        return "\n".join(self.template.fill("line", N=number + 1, FEELING=" ".join(record.feeling.split()),
                                            CONCLUSION=" ".join(record.conclusion.split()))
                         for number, record in enumerate(chosen))

    @staticmethod
    def _cosine(a, b):
        if not a or not b or len(a) != len(b):
            return 0.0
        dot = sum(x * y for x, y in zip(a, b))
        norm = math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b))
        return dot / norm if norm else 0.0
