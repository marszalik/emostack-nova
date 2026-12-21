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
from emostack.runtime.assembly import assembly


class engine:
    """The way in for an application: the store, the machinery every being shares, a being by its name, and the stream
    the being is held in. Everything that happens to a being happens in its stream."""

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

    def being(self, name, temperament=None):
        """The being of this name; created, with the configured temperament, if it does not exist."""
        found = self.beings.named(name)
        if found is not None:
            return found
        return self.beings.create(name, temperament or Temperament.fromDict(self.settings.section("temperament")),
                                  self.time.now())

    def assemblyFor(self, being):
        return assembly(being, self.repositories, self.processor, self.embedder, self.time, self.parameters)

    def stream(self, beingName, asleep=False):
        """The main thread of the being: what reaches it goes in there, and there its one process runs."""
        from emostack.runtime.stream import stream
        return stream(self, beingName, asleep)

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

    def _deciding(self):
        """The step of deciding, one for the whole engine: it keeps the model's lean."""
        if getattr(self, "deciding", None) is None:
            from emostack.processes.deciding.decision import decision
            self.deciding = decision(self.processor)
        return self.deciding

    def _intentions(self):
        """What the being wants, and the clock of its body: kept by the harness across everything that happens to it."""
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

    def close(self):
        self.database.close()
