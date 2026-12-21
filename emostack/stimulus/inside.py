from emostack.processes.appraisal.Affect import Affect
from emostack.stimulus.Stimulus import Stimulus


class BodySignal(Stimulus):
    """What the body of the being tells it: nothing new has come for long, something it wants presses, something it wanted
    has come, a thought was new. The body gives what happened and the raw signal, how pleasant or unpleasant and how
    strong; what feeling this is, the being has already told itself when the signal arose."""

    source, after, leavesMoment, brings = Stimulus.INSIDE, "clock", False, False

    def __init__(self, at, key, level, valence, intensity, feeling, happened):
        super().__init__(at)
        self.key, self.level, self.happened = key, level, happened
        self.signal = {"valence": valence, "intensity": intensity}
        self.feeling = Affect(feeling, "", valence, intensity)
        self.label = "feeling, " + level + (", unpleasant" if valence < -0.2 else ", pleasant" if valence > 0.2 else "")

    def told(self, being):
        happened = self.happened.replace("You ", being + " ").replace("you ", "her ").replace("your ", "her ")
        return f"{self.feeling.feeling} ({happened})"

    def lines(self, being):
        return [(self.label, self.told(being))]

    def against(self, being):
        return ""

    def about(self, being):
        return self.happened


class OwnThought(Stimulus):
    """A thought of the being's own has come. What its own act brought reaches it as everything else does."""

    source, after, label, leavesMoment = Stimulus.INSIDE, "thought", "thought", False

    def __init__(self, at, step, record, recurred, alikeLately, minGain, follows=None, likeness=0.0):
        super().__init__(at)
        self.step, self.record, self.recurred, self.alikeLately, self.follows = step, record, recurred, alikeLately, follows
        self.minGain, self.likeness = minGain, likeness
        self.gain = getattr(step, "bringsNew", None)
        self.little = self.gain is not None and self.gain < minGain   # by the being's own rating the thought brought little
        self.brings = self.gain is not None and not self.little and not recurred
        self.feeling = Affect(step.feeling, step.conclusion, step.valence, step.intensity)

    def told(self, being):
        return self.step.thought

    def lines(self, being):
        lines = [(self.label, self.step.thought)]
        if self.follows is not None:
            lines.append(("new " + self.follows.kind, self.follows.text))
        if self.alikeLately:
            lines.append(("noticed", self.words.fill("thoughtAlike", COUNT=self.alikeLately, S="s" if self.alikeLately > 1 else "").rstrip("\n")))
        return lines

    def against(self, being):
        return self.words.fill("thoughtAgainst", THOUGHT=self.step.thought).rstrip("\n")

    def info(self):
        return {"bringsNew": self.gain, "threshold": self.minGain, "likeness": round(self.likeness, 3)}

    def wear(self):
        """A thought that brought little pulls little toward thinking on; one that only came again pulls not at all."""
        if self.recurred:
            return {"think_about_it": 0.0}
        if self.little:
            return {"think_about_it": max(0.0, float(self.gain or 0.0))}
        return {}
