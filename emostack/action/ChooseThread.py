from emostack.action.Action import Action
from emostack.action.ActionTarget import ActionTarget


class ChooseThread(Action):
    """The present: the being turns its mind to another thread it has at hand; the next moment of
    thinking starts from it."""
    target = ActionTarget.SELF
    reflectionNames = ("choose_thread",)

    def __init__(self, choice=""):
        self.choice = choice

    def execute(self, performer):
        return performer.performChooseThread(self)
