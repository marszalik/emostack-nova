from emostack.core.ProcessorError import ProcessorError
from emostack.processes.responding.Reaction import Reaction
from emostack.action.Speak import Speak
from emostack.action.StaySilent import StaySilent
from emostack.action.Think import Think


class responding:
    """Reply generation: one call over the reply context. It returns the moment as felt, the words,
    the retelling of the exchange and the act."""

    temperature = 0.4
    retries = 2

    def __init__(self, processor, actions):
        self.processor = processor
        self.actions = actions

    def react(self, context):
        try:
            answer = self.processor.chatJson(context.system(), context.user(self.processor.modelFor("reply")),
                                             self.temperature,
                                             context.responseFormat(), purpose="reply", retries=self.retries)
            felt = answer["emothought"]
            words = str(answer.get("reply", "") or "").strip()
            decision = str(answer.get("reaction", "") or "").strip()   # the present: the forced reaction
            if decision:
                if decision != "reply":
                    words = ""
                action = Think("") if decision == "think_about_it" else (Speak(words) if words else StaySilent())
            else:
                if not bool(answer.get("respond", True)):
                    words = ""
                action = self.actions.fromReply(answer, words)
            reaction = Reaction(
                feeling=str(felt["emo_summary"]).strip(),
                conclusion=str(felt["conclusion"]).strip(),
                valence=float(felt["valence"]),
                intensity=float(felt["intensity"]),
                retold=str(answer.get("told", "") or "").strip(),
                words=words,
                action=action)
            reaction.decision = decision
            return reaction
        except (ProcessorError, KeyError, TypeError, ValueError):
            return Reaction.failure()
