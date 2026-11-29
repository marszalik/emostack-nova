from emostack.trigger.Trigger import Trigger


class Waking(Trigger):
    """The present: the being wakes up. It knows how long it slept; what it lives is kept."""

    def __init__(self, at, slept=0.0):
        super().__init__("", at)
        self.slept = slept

    def enter(self, handler):
        return handler.onWaking(self)
