from emostack.core.options import on
import os
import threading

from emostack.being.Temperament import Temperament
from emostack.emoThought.Author import Author
from emostack.emoThought.EmoThought import EmoThought
from emostack.emoThought.Origin import Origin
from emostack.emoThought.Strength import Strength
from emostack.episode.Episode import Episode
from emostack.being.beingRepository import beingRepository
from emostack.containers.accessibilitySlotRepository import accessibilitySlotRepository
from emostack.containers.lastDaysRepository import lastDaysRepository
from emostack.core.database import database
from emostack.core.localEmbedder import localEmbedder
from emostack.core.openAiCompatibleProcessor import openAiCompatibleProcessor
from emostack.core.timeSource import timeSource
from emostack.disposition.dispositionRepository import dispositionRepository
from emostack.hippocampus.hippocampusRepository import hippocampusRepository
from emostack.runtime.Conversation import Conversation
from emostack.runtime.assembly import assembly
from emostack.runtime.clock import clock
from emostack.runtime.presence import presence
from emostack.trigger.Arrival import Arrival
from emostack.trigger.Departure import Departure
from emostack.trigger.Utterance import Utterance
from emostack.trigger.Waking import Waking
from emostack.trigger.FallingAsleep import FallingAsleep


class engine:
    """The way in for an application: open a conversation with a being, let a person speak, let
    them leave, and let time pass."""

    def __init__(self, settings, processor=None, embedder=None, time=None):
        self.settings = settings
        self.parameters = settings.section("parameters")
        self.processor = processor or openAiCompatibleProcessor(settings.section("processor"))
        self.embedder = embedder or localEmbedder(settings.section("embedder"))
        self.time = time or timeSource()
        self.database = database(settings.databasePath)
        self.beings = beingRepository(self.database)
        self.repositories = {
            "hippocampus": hippocampusRepository(self.database),
            "dispositions": dispositionRepository(self.database),
            "slot": accessibilitySlotRepository(self.database),
            "lastDays": lastDaysRepository(self.database),
        }
        self.presence = presence(self.time, self.parameters["presenceStaleSeconds"])
        self.clock = clock(self.beings, self.assemblyFor, self.time, self.parameters)
        self.settling = {}

    def being(self, name, temperament=None):
        """The being of this name; created, with the configured temperament, if it does not exist."""
        found = self.beings.named(name)
        if found is not None:
            return found
        return self.beings.create(name, temperament or Temperament.fromDict(self.settings.section("temperament")),
                                  self.time.now())

    def assemblyFor(self, being):
        return assembly(being, self.repositories, self.processor, self.embedder, self.time, self.presence,
                        (self.database.path, being.id), self.parameters)

    def open(self, beingName, person):
        """A person arrives. Returns the conversation and what the being said, if it greeted."""
        being = self.being(beingName)
        self._activity(being)
        conversation = Conversation(being, person, self.time.now(), self.parameters["focusSize"],
                                    self.parameters["focusCap"])
        outcome = self.assemblyFor(being).turnFor(conversation).take(Arrival(person, self.time.now()))
        return conversation, outcome

    def hear(self, conversation, words):
        self._settle(conversation)
        self._activity(conversation.being)
        turn = self.assemblyFor(conversation.being).turnFor(conversation)
        outcome = turn.take(Utterance(conversation.person, words, self.time.now()))
        if turn.pending is not None:
            worker = threading.Thread(target=turn.pending, daemon=True)
            self.settling[conversation.sessionId] = worker
            worker.start()
        return outcome

    def leave(self, conversation):
        self._settle(conversation)
        self._activity(conversation.being)
        return self.assemblyFor(conversation.being).turnFor(conversation).take(
            Departure(conversation.person, self.time.now()))

    def wakeUp(self, beingName, slept=0.0):
        """The present: the being wakes up after `slept` seconds; a trigger like an arrival."""
        return self._own(beingName, Waking(self.time.now(), slept))

    def fallAsleep(self, beingName):
        """The present: the being falls asleep; a trigger like a departure, before the night."""
        return self._own(beingName, FallingAsleep(self.time.now()))

    def _own(self, beingName, trigger):
        being = self.being(beingName)
        self._settleAll()
        self._activity(being)
        conversation = Conversation(being, "", self.time.now(), self.parameters["focusSize"],
                                    self.parameters["focusCap"])
        turn = self.assemblyFor(being).turnFor(conversation)
        outcome = turn.take(trigger)
        if turn.pending is not None:
            turn.pending()
        return outcome

    def remember(self, beingName, event, feeling, conclusion, valence, intensity, ageHours=0.0):
        """A record given at birth: lived as far as the being can tell, but never folded away in
        sleep and never forgotten. Returns the record."""
        being = self.being(beingName)
        at = self.time.now() - float(ageHours) * 3600.0
        record = EmoThought(EmoThought.newId(), being.id, Author.itself(), feeling, conclusion, valence,
                            Strength(intensity, at), at, Origin.GIVEN)
        record.vector = self.embedder.embed(record.embeddingText()) if record.embeddingText() else []
        hippocampus = self.assemblyFor(being).hippocampus
        hippocampus.keep(record)
        episode = Episode(Episode.newId(), being.id, record.id, "", event, at, "", self.embedder.embed(event))
        hippocampus.keepEpisode(episode)
        hippocampus.setOriginEpisode(record, episode)
        return record

    def night(self, beingName, consolidate=False, forget=True):
        """Sleep now, whatever the clock says: fold the awake period if asked, forget what is too
        weak for its age unless asked not to, and turn the last days: today becomes yesterday.
        Returns the number of records forgotten."""
        being = self.being(beingName)
        mind = self.assemblyFor(being)
        sleep = mind.sleep()
        if consolidate:
            sleep.consolidate(being, being.wokeAt or 0.0)
        forgotten = len(sleep.forget()) if forget else 0
        mind.lastDays().night()
        return forgotten

    def perceive(self, conversation, words, body=None):
        """The present: someone says something; the being perceives and feels it, and answers later or not.
        It does not wait for the fold of the last answer: perceiving reads, the fold writes the summary."""
        self._activity(conversation.being)
        return self.assemblyFor(conversation.being).turnFor(conversation).perceive(
            Utterance(conversation.person, words, self.time.now()), body)

    def respond(self, conversation, perceptions, decided=False):
        """The present: the being reacts to what it perceived (reply, do_not_react, think_about_it)."""
        self._settle(conversation)
        self._activity(conversation.being)
        turn = self.assemblyFor(conversation.being).turnFor(conversation)
        steer = max((getattr(p, "steer", 0.0) for p in perceptions), key=abs, default=0.0)   # dispvec
        if steer:
            self.processor.setSteer(steer)
        turn.saidBefore = self._caughtReply if "caughtreply" in os.environ.get("PRESENT_OPT", "").split(",") and self.parameters.get("decisionStep") else None
        try:
            outcome = turn.respond(perceptions, decided)
        finally:
            if steer:
                self.processor.setSteer(0.0)
        self._pending(conversation, turn)
        return outcome

    def unanswered(self, conversation, perceptions):
        self._settle(conversation)
        turn = self.assemblyFor(conversation.being).turnFor(conversation)
        outcome = turn.unanswered(perceptions)
        self._pending(conversation, turn)
        return outcome

    def _pending(self, conversation, turn):
        if turn.pending is not None:
            worker = threading.Thread(target=turn.pending, daemon=True)
            self.settling[conversation.sessionId] = worker
            worker.start()

    def think(self, conversation, interrupted=None, waiting=None):
        """The being stops to think now, in the middle of a conversation, with nobody asking.
        Returns the thoughts and constructs formed. The present: the person beside is known, so a
        thought may end in speech (in self.lastSaid); `interrupted` breaks the chain."""
        self._settle(conversation)
        self._activity(conversation.being)
        reflection = self.assemblyFor(conversation.being).reflection()
        reflection.thoughtForm = self.parameters.get("thoughtAsReaction")
        self._withDeciding(reflection)
        reflection.firstAct, self.firstAct = (getattr(self, "firstAct", None) if waiting else None), None
        formed = reflection.run(conversation.focus, conversation.person, interrupted=interrupted, waiting=waiting,
                                present=self._presentFor(conversation))
        self.lastSaid = list(reflection.said)
        self._found(reflection)
        self.lastAnswer = reflection.answer
        self.lastRepeated = reflection.repeated
        return formed

    foundFor = 300   # seconds: so long what was looked up in the world stays before the being

    def _found(self, reflection):
        if getattr(reflection, "lastWeb", None) and (reflection.lastWeb[1] or self.foundLately() is None):
            self.lastFound = (*reflection.lastWeb, self.time.now())   # a look that brought nothing does not wipe what was found

    def foundLately(self):
        """The present: (query, [found]) from the last look into the world, while it is fresh."""
        found = getattr(self, "lastFound", None)
        return found[:2] if found and self.time.now() - found[2] <= self.foundFor else None

    def _deciding(self):
        """The present: the step of deciding (decisionStep), one for the whole engine: it keeps the model's lean."""
        if getattr(self, "deciding", None) is None:
            from emostack.processes.deciding.decision import decision
            self.deciding = decision(self.processor)
        return self.deciding

    def _caughtReply(self, words):
        """caughtreply (Eliza, 4.12.2026): an answer is words said, as saying aloud is. The same words once more are held back and reach
        the being as an event; it writes its answer again knowing it."""
        held = self._intentions()
        if not held.done(words, "reply"):
            return ""
        held.catch("reply", words)
        return held.caught[-1]["event"]

    def _intentions(self):
        """The present: what the being wanted of what it did, kept open across turns and thoughts."""
        if getattr(self, "intentions", None) is None:
            from emostack.processes.deciding.intentions import intentions
            self.intentions = intentions(self._deciding(), self.time.now)
            self.intentions.embed = self.embedder.embed
            self.intentions.shelve = self._shelve
        return self.intentions

    def _shelve(self, beingName, held, strength):
        """shelve: a want that left the present is kept in the hippocampus as a goal ("I want"), as strong as it still
        was. A goal almost the same as one already kept strengthens that one."""
        from types import SimpleNamespace
        from emostack.construct.constructFactory import constructFactory
        from emostack.processes.introspection.constructFormation import constructFormation
        being = self.being(beingName)
        formation = constructFormation(self.assemblyFor(being).hippocampus, self.embedder, constructFactory(), self.time,
                                       self.parameters["constructDuplicate"], self.parameters["constructReinforcement"])
        step = SimpleNamespace(feeling="", conclusion="", valence=0.0, intensity=max(0.05, min(1.0, float(strength))))
        return formation.keepConstruct(being.id, "goal", held.text, step)

    def _withDeciding(self, reflection):
        if self.parameters.get("decisionStep"):
            reflection.deciding = self._deciding()
            reflection.thoughtForm = "thought"
            reflection.intentions = self._intentions()

    def intend(self, beingName, action, what, small=""):
        """The present: the being did something outside a thought (it spoke); what it wants of it is kept open."""
        if self.parameters.get("decisionStep"):
            return self._intentions().intend(beingName, small, action, what)

    def arrived(self, beingName, came):
        """The present: something reached the being from outside; the open intentions are set against it.
        Returns the body's raw signal of this moment when what came goes against a want (against), else None."""
        if self.parameters.get("decisionStep"):
            return self._intentions().arrived(beingName, came)

    def decide(self, conversation, perceptions):
        """The present: the step of deciding after what was said to the being and appraised. The reactions that
        make sense then: answer, let it pass, take it into the thoughts."""
        self._settle(conversation)
        self._activity(conversation.being)
        turn = self.assemblyFor(conversation.being).turnFor(conversation)
        returning = self._intentions().stimuli(conversation.being.name)
        stimuli = returning + [("heard", f'{conversation.person} said: "{p.utterance.words}" and is waiting for an answer' +
                                         (f" | feeling: {p.affect.feeling}" if p.affect is not None else "")) for p in perceptions]
        options = ["do_not_react", "think_about_it", "reply"]
        if on("sameopts"):   # sameopts: one step of deciding, the same reactions after words as after a thought
            from emostack.runtime.reflection import reflection
            options = ["do_not_react", "think_about_it", "search_memory"] + \
                (["search_web"] if reflection.webSearch is not None else []) + ["reply"]
        steer = max((getattr(p, "steer", 0.0) for p in perceptions), key=abs, default=0.0)   # dispvec
        if steer:
            self.processor.setSteer(steer)
        try:
            made = self._deciding().decide(conversation.being.name, turn.presentForDecision(perceptions), stimuli,
                                           options, info={"after": "heard", "steer": steer}, debias=False)
        finally:
            if steer:
                self.processor.setSteer(0.0)
        self.firstAct = made.reaction if made.reaction in ("search_memory", "search_web") else None
        if returning:
            self._intentions().came()
        return made

    def _presentFor(self, conversation):
        """The present: with thoughtSeesPresent a thought sees the moment as a reaction sees it."""
        if not self.parameters.get("thoughtSeesPresent"):
            return None
        return self.assemblyFor(conversation.being).turnFor(conversation).presentForThought

    def thinkAlone(self, beingName, interrupted=None):
        """The present: the being thinks in the quiet, alone, over its slot and last records."""
        being = self.being(beingName)
        reflection = self.assemblyFor(being).reflection()
        alone = Conversation(being, "", self.time.now(), self.parameters["focusSize"], self.parameters["focusCap"])
        reflection.thoughtForm = self.parameters.get("thoughtAsReaction")
        self._withDeciding(reflection)
        formed = reflection.run(None, interrupted=interrupted, present=self._presentFor(alone))
        self.lastSaid = list(reflection.said)
        self._found(reflection)
        self.lastRepeated = reflection.repeated
        self.lastAnswer = False
        return formed

    def deleteBeing(self, beingId):
        """The being and everything it has lived."""
        self.repositories["hippocampus"].deleteBeing(beingId)
        self.repositories["dispositions"].deleteBeing(beingId)
        self.repositories["slot"].replace(beingId, [])
        self.repositories["lastDays"].delete(beingId)
        self.beings.delete(beingId)

    def copyBeing(self, sourcePath, sourceBeingId, name):
        """A copy of a being that has lived, from another store, with all its records, episodes,
        dispositions, slot and last days; the source is untouched. Returns the new being."""
        connection = self.database.connection
        with self.database.lock:
            connection.execute("ATTACH DATABASE ? AS source", (sourcePath,))
            try:
                row = connection.execute("SELECT * FROM source.beings WHERE id = ?", (sourceBeingId,)).fetchone()
                if row is None:
                    raise ValueError("no such being in the source")
                cursor = connection.execute(
                    "INSERT INTO beings (name, createdAt, valenceBias, intensityAmplification, avoidanceWeight) "
                    "VALUES (?, ?, ?, ?, ?)", (name, self.time.now(), row["valenceBias"], row["intensityAmplification"],
                                               row["avoidanceWeight"]))
                newId = cursor.lastrowid
                suffix = f"-c{newId}"
                connection.execute(
                    "INSERT INTO records SELECT id || ?, ?, type, authorKind, authorName, origin, feeling, conclusion, "
                    "text, valence, intensity, happenedAt, lastFelt, vector, CASE WHEN originEpisodeId = '' THEN '' "
                    "ELSE originEpisodeId || ? END FROM source.records WHERE beingId = ?",
                    (suffix, newId, suffix, sourceBeingId))
                connection.execute(
                    "INSERT INTO episodes SELECT id || ?, ?, recordId || ?, person, asItHappened, retold, happenedAt, "
                    "vector FROM source.episodes WHERE beingId = ?", (suffix, newId, suffix, sourceBeingId))
                connection.execute(
                    "INSERT INTO dispositions (beingId, rule, weight, count, updatedAt) SELECT ?, rule, weight, count, "
                    "updatedAt FROM source.dispositions WHERE beingId = ?", (newId, sourceBeingId))
                connection.execute(
                    "INSERT INTO slot SELECT ?, recordId || ?, activatedAt FROM source.slot WHERE beingId = ?",
                    (newId, suffix, sourceBeingId))
                if connection.execute("SELECT name FROM source.sqlite_master WHERE name = 'lastDays'").fetchone():
                    connection.execute(
                        "INSERT INTO lastDays (beingId, today, yesterday, before) SELECT ?, today, yesterday, before "
                        "FROM source.lastDays WHERE beingId = ?", (newId, sourceBeingId))
                connection.commit()
            finally:
                connection.execute("DETACH DATABASE source")
        return self.beings.get(newId)

    def tick(self):
        self._settleAll()
        self.clock.tick()

    def close(self):
        self._settleAll()
        self.database.close()

    def _settle(self, conversation):
        """Waits for what the last turn of this conversation left to finish (fastTurn)."""
        worker = self.settling.pop(conversation.sessionId, None)
        if worker is not None:
            worker.join()

    def _settleAll(self):
        for sessionId in list(self.settling):
            worker = self.settling.pop(sessionId, None)
            if worker is not None:
                worker.join()

    def _activity(self, being):
        being.wake(self.time.now())
        self.beings.saveWakefulness(being)
