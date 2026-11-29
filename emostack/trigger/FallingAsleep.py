from emostack.trigger.Trigger import Trigger


class FallingAsleep(Trigger):
    """The present: the being falls asleep. What it lives is kept, and the night comes after."""

    def __init__(self, at):
        super().__init__("", at)

    def enter(self, handler):
        return handler.onFallingAsleep(self)
