from emostack.action.Action import Action
from emostack.action.ActionTarget import ActionTarget


class Answer(Action):
    """The present: in a moment of thinking, the being chooses to answer those who spoke to it and are
    waiting. The answer itself is composed by the turn, with recall and dispositions."""
    target = ActionTarget.WORLD
    reflectionNames = ("reply",)

    def execute(self, performer):
        return performer.performAnswer(self)
