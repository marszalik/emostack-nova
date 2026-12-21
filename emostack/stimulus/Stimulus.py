from emostack.core.promptTemplate import promptTemplate
from emostack.senses.Hearing import Hearing


class Stimulus:
    """Something that has reached the being. Nothing happens in the being without one: at rest it only holds what it has in
    its attention and its state, and every run of its process is started by a stimulus, from outside or from inside
    (Eliza, 19.12.2026).

    Every stimulus goes through the same process. A kind of stimulus is a subclass, and a subclass only says how it differs
    in what it carries: what it changes in the here and now, what it can bring to mind, what is set against the being's
    wants, whether someone waits for an answer, what it leaves in memory. No code asks which kind it is."""

    OUTSIDE, INSIDE = "outside", "inside"   # where it comes from: the world, or the being itself (its body, its own act)

    source = OUTSIDE
    after = "stimulus"               # the name of what started a run, for the record of the decision
    label = "stimulus"               # under what name it stands on the list of what has reached the being
    hearing = None                   # what hearing carries when it arrives; None: it changes nothing in what is heard
    layout = "userEvent"             # how the moment is put before the being when it tells what it feels
    awaits = False                   # someone waits for an answer to it
    leavesMoment = True              # felt, it is kept in memory as a moment
    brings = True                    # it brought something new: the stillness is over
    alikeLately = 0                  # how many much like it have come lately: what repeats pulls less
    person = ""                      # who it comes from

    words = promptTemplate.beside(__file__, "stimulus.prompt")

    def __init__(self, at, person=""):
        self.at = at
        self.person = person
        self.signal = None           # the body's raw signal of this moment: how pleasant or unpleasant, how strong
        self.feeling = None          # what the being itself made of it
        self.associations = []       # what it brought to mind
        self.searches = []
        self.dispositions = []
        self.steer = 0.0

    def reach(self, stream):
        """What it changes in the here and now of the being."""

    def cue(self):
        """The words by which it can bring something to mind; empty: none."""
        return ""

    def told(self, being):
        """What happened, said plainly: what is set against the being's wants and what the host is told."""
        return ""

    def felt(self):
        """What happened, as it is put before the being when it tells what it feels."""
        return ""

    def against(self, being):
        """What is set against the being's wants; empty: it is not set against them."""
        return self.told(being)

    def event(self, eventWords, being):
        """What happened, in the words it is kept in."""
        return ""

    def listed(self, being):
        """What happened, as it stands on the list of what has reached the being."""
        return self.told(being)

    def lines(self, being):
        """Its lines on the list of what has reached the being: [(label, text)]."""
        text = self.listed(being)
        if self.feeling is not None and self.feeling.feeling:
            text += f" | feeling: {self.feeling.feeling}"
        return [(self.label, text)]

    def info(self):
        """What the record of a decision notes about it."""
        return {}

    def wear(self):
        """How much less it pulls toward a reaction: {reaction: factor}."""
        return {}

    def about(self, being):
        """What thinking about it is thinking about."""
        return self.told(being)

    def done(self, stream):
        """What runs on a whole once the process has run: the end of a meeting, the night."""


__all__ = ["Stimulus", "Hearing"]
