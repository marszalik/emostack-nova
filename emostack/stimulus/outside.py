from emostack.core.options import on
from emostack.senses.Hearing import Hearing
from emostack.stimulus.Stimulus import Stimulus


class Words(Stimulus):
    """Someone says something to the being."""

    after, label, hearing, layout, awaits = "heard", "heard", Hearing.WORDS, "userWords", True

    def __init__(self, at, person, said):
        super().__init__(at, person)
        self.said = said

    def reach(self, stream):
        stream.near(self.person, spoke=True)
        stream.heardLast = self.said

    def cue(self):
        return self.said

    def told(self, being):
        return self.words.fill("toldWords", PERSON=self.person, WORDS=self.said).rstrip("\n")

    def listed(self, being):
        return self.told(being) + ("" if on("streams") else self.words.text("toldWaits").rstrip("\n"))

    def felt(self):
        return self.said

    def event(self, eventWords, being):
        return eventWords.said(self.person, self.said)


class Arrival(Stimulus):
    """Someone comes in."""

    after, label, hearing = "arrival", "arrived", Hearing.ARRIVAL

    def reach(self, stream):
        stream.near(self.person)
        stream.attention.livingRecordId = None

    def told(self, being):
        return self.words.fill("toldArrival", PERSON=self.person).rstrip("\n")

    def felt(self):
        return self.words.fill("feltArrival", PERSON=self.person).rstrip("\n")

    def event(self, eventWords, being):
        return eventWords.entered(self.person)


class Departure(Stimulus):
    """Someone leaves. With it a meeting ends, and what runs on a whole meeting runs after it."""

    after, label, hearing = "departure", "left", Hearing.DEPARTURE

    def reach(self, stream):
        stream.near(self.person, False)
        self.alone = not stream.beside

    def told(self, being):
        return self.words.fill("toldDeparture", PERSON=self.person).rstrip("\n") + (self.words.text("nobodyNow").rstrip("\n") if self.alone else "")

    def felt(self):
        return self.told("")

    def event(self, eventWords, being):
        return eventWords.left(self.person)

    def done(self, stream):
        stream.meetingEnded(self.person)


class Sight(Stimulus):
    """Something comes into view: what is in front of the being, or what someone shows it."""

    after, label = "sight", "sight"

    def __init__(self, at, person="", shown=False):
        super().__init__(at, person if shown else "")
        self.shown = shown

    def reach(self, stream):
        if self.shown:
            stream.near(self.person)

    def told(self, being):
        return self.words.fill("toldShown" if self.shown else "toldSight", PERSON=self.person, BEING=being).rstrip("\n")

    def felt(self):
        return self.words.fill("feltShown" if self.shown else "feltSight", PERSON=self.person).rstrip("\n")

    def event(self, eventWords, being):
        return eventWords.shown(self.person, being) if self.shown else eventWords.saw(being)


class Waking(Stimulus):
    """The being wakes up."""

    after, label, hearing = "waking", "woke", Hearing.WAKING

    def __init__(self, at, slept=0.0):
        super().__init__(at)
        self.slept = slept

    def reach(self, stream):
        stream.asleep = False
        self.duration = stream.time.formatDuration(self.slept)

    def done(self, stream):
        stream.asleep = False
        stream.body.lastNew = stream.time.now()   # the waking itself took time: the stillness counts from its end

    def told(self, being):
        return self.words.fill("toldWaking", BEING=being, DURATION=self.duration).rstrip("\n")

    def felt(self):
        return self.words.fill("feltWaking", DURATION=self.duration).rstrip("\n")

    def cue(self):
        return self.felt()

    def event(self, eventWords, being):
        return eventWords.woke(being, self.duration)


class FallingAsleep(Stimulus):
    """The being falls asleep. The night comes after it."""

    after, label, hearing = "fallingAsleep", "falling asleep", Hearing.FALLING_ASLEEP

    def told(self, being):
        return self.words.fill("toldFallingAsleep", BEING=being).rstrip("\n")

    def felt(self):
        return self.words.text("feltFallingAsleep").rstrip("\n")

    def cue(self):
        return self.felt()

    def event(self, eventWords, being):
        return eventWords.fellAsleep(being)

    def done(self, stream):
        stream.fellAsleep()
