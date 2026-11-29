from emostack.action.Action import Action
from emostack.action.ActionTarget import ActionTarget


class SearchWeb(Action):
    """The present: the being looks something up in the world; what it finds comes to the next moment
    of thinking."""
    target = ActionTarget.SELF
    reflectionNames = ("search_web",)

    def __init__(self, query=""):
        self.query = query

    def execute(self, performer):
        return performer.performSearchWeb(self)
