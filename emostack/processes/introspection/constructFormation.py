import math

from emostack.core.options import on
from emostack.construct.Thought import Thought
from emostack.emoThought.Strength import Strength


class constructFormation:
    """Keeps what a reflection formed as the being's own record. A thought almost the same as one
    the being already had is that thought recurring: nothing new is written and the old one is
    returned, to be restored. A construct almost the same as one of its kind is strengthened
    instead of written twice."""

    def __init__(self, hippocampus, embedder, constructs, clock, duplicate=0.90, reinforcement=0.1):
        self.hippocampus = hippocampus
        self.embedder = embedder
        self.constructs = constructs
        self.clock = clock
        self.duplicate = duplicate
        self.reinforcement = reinforcement

    def keepThought(self, beingId, step):
        """Returns (thought, isRecurrence)."""
        thought = self._new(Thought, beingId, step.thought, step)
        self._measure(thought)
        self.lastSimilar = self._similar(thought)
        same = self._same(thought)
        if same is not None:
            return same, True
        self.hippocampus.keep(thought)
        return thought, False

    def keepConstruct(self, beingId, kind, text, step):
        construct = self._new(self.constructs.classOf(kind), beingId, text, step)
        self._measure(None)
        same = self._same(construct)
        if same is not None:
            self.hippocampus.setStrength(same, min(1.0, same.intensity + self.reinforcement), self.clock.now())
            return same
        self.hippocampus.keep(construct)
        return construct

    def _new(self, cls, beingId, text, step):
        now = self.clock.now()
        construct = cls(id=cls.newId(), beingId=beingId, text=text, feeling=step.feeling,
                        conclusion=step.conclusion, valence=step.valence,
                        strength=Strength(step.intensity, now), happenedAt=now)
        construct.vector = self.embedder.embed(construct.embeddingText())
        return construct

    def _same(self, construct):
        for other in self.hippocampus.constructsOfKind(construct.kind):
            if (other.vector and len(other.vector) == len(construct.vector)
                    and self._cosine(other.vector, construct.vector) >= getattr(self, "sameFrom", self.duplicate)):
                return other
        return None

    lastNovelty = None        # relative: how unlike the last thought was to the recent ones, 0..1; None = not known

    def _measure(self, thought):
        """relative: likeness is read against what is usual for this being, not against fixed numbers. How alike
        texts come out depends on the language the being thinks in (English thoughts are about 0.72 alike to
        their nearest, Polish ones about 0.84). The usual likeness of the last thoughts to their nearest is the
        middle of the scale: a thought closer than that is the same thought coming back, a thought farther than
        that is something new. Halfway from the usual to identical is alike, 0.65 of the way is the same."""
        self.lastNovelty = None
        self.__dict__.pop("alikeFrom", None)
        self.__dict__.pop("sameFrom", None)
        if not on("relative"):
            return
        recent = sorted((o for o in self.hippocampus.constructsOfKind("thought") if o.vector), key=lambda o: o.happenedAt)[-12:]
        if len(recent) < 6:
            return
        nearest = sorted(max(self._cosine(a.vector, b.vector) for b in recent if b is not a and len(b.vector) == len(a.vector))
                         for a in recent)
        usual = nearest[len(nearest) // 2]
        room = max(0.02, 1.0 - usual)
        self.alikeFrom, self.sameFrom = usual + 0.5 * room, usual + 0.65 * room
        if thought is not None and thought.vector:
            near = max(self._cosine(thought.vector, o.vector) for o in recent if len(o.vector) == len(thought.vector))
            self.lastNovelty = max(0.0, min(1.0, (usual - near) / room))

    similarAt = 0.85          # the present: from here two thoughts count as alike (the being's thoughts are 0.72 alike in the middle)
    similarWindow = 2 * 3600  # and only the alike ones of the last hours count: habituation passes with time
    lastSimilar = (0.0, 0)

    def _similar(self, thought):
        """The present: (the highest likeness to an earlier thought, how many alike ones came lately)."""
        highest, lately, since = 0.0, 0, self.clock.now() - self.similarWindow
        for other in self.hippocampus.constructsOfKind(thought.kind):
            if not other.vector or len(other.vector) != len(thought.vector):
                continue
            likeness = self._cosine(other.vector, thought.vector)
            highest = max(highest, likeness)
            if likeness >= getattr(self, "alikeFrom", self.similarAt) and other.happenedAt >= since:
                lately += 1
        return highest, lately

    @staticmethod
    def _cosine(a, b):
        dot = sum(x * y for x, y in zip(a, b))
        normA = math.sqrt(sum(x * x for x in a))
        normB = math.sqrt(sum(y * y for y in b))
        return dot / (normA * normB) if normA and normB else 0.0
