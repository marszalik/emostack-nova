import re

from emostack.core.options import on

from emostack.core.ProcessorError import ProcessorError
from emostack.processes.dispositionLearning.DispositionClassificationContext import DispositionClassificationContext
from emostack.processes.dispositionLearning.DispositionLearningContext import DispositionLearningContext


class dispositionLearning:
    """When a conversation closes: what did it teach the being about surviving such a meeting
    better? Usually nothing. A rule gets a signed strength from the strongest feeling of the
    conversation, negative when the lesson came from what hurt, and is placed against the rules the
    being holds: the same rule in other words is counted again and the stronger of the two keeps the
    text; a contradicting rule weakens the old one and is added; a rule about something else is
    added."""

    extractTemperature = 0.2
    classifyTemperature = 0.1
    smallest = 0.1

    def __init__(self, processor, repository, clock, base=100):
        self.processor = processor
        self.repository = repository
        self.clock = clock
        self.base = base

    def learn(self, being, session, carries, strength):
        """Returns the rule the being holds after this conversation, or None."""
        if on("dispvec"):   # the lesson is not a rule: it is how the meeting began, kept with who it was with
            kind = self._kind(being, session)
            rule = f"{self.person} :: {kind}" if kind else None
        else:
            rule = self._extract(being, session, carries)
        if not rule:
            return None
        weight = max(-1.0, min(1.0, float(strength)))
        if abs(weight) < self.smallest:
            weight = self.smallest if weight >= 0 else -self.smallest
        now = self.clock.now()
        held = self.repository.strongestFirst(being.id, self.base)
        same, contradicted = self._place(rule, held)
        if same is not None:
            if being.temperament.pull(weight) > being.temperament.pull(same.weight):
                self.repository.rewrite(same, rule, weight, same.count + 1, now)
                return rule
            self.repository.recount(same, same.count + 1, now)
            return same.rule
        if contradicted is not None and not on("dispvec"):
            self.repository.weaken(contradicted, abs(weight), now)
        self.repository.add(being.id, rule, weight, now)
        return rule

    person = ""
    kindSystem = ("You are the brain of {being}. Below is a meeting that has just ended, as she lived it. Name in a few words how this meeting "
                  "began: what the other did at its start, before anything else came of it. She will know such a beginning when it comes again.\n\n"
                  "Answer in the language of the meeting. Return JSON only: {{\"kind\": \"<a few words>\"}}")

    def _kind(self, being, session):
        if not (session or "").strip():
            return None
        try:
            answer = self._json(self.processor.chat(self.kindSystem.format(being=being.name), session, self.extractTemperature,
                                                    None, purpose="dispositionKind"))
        except (ProcessorError, ValueError):
            return None
        kind = answer.get("kind")
        return " ".join(kind.split())[:120] if isinstance(kind, str) and kind.strip() else None

    def _extract(self, being, session, carries):
        if not (session or "").strip():
            return None
        context = DispositionLearningContext(being.name, session, carries,
                                             self.processor.modelFor("dispositionLearning"))
        try:
            answer = self._json(self.processor.chat(context.system(), context.user(), self.extractTemperature,
                                                    context.responseFormat(), purpose="dispositionLearning"))
        except (ProcessorError, ValueError):
            return None
        rule = answer.get("learned")
        return rule.strip() if isinstance(rule, str) and rule.strip() else None

    def _place(self, rule, held):
        if not held:
            return None, None
        context = DispositionClassificationContext(rule, held)
        try:
            answer = self._json(self.processor.chat(context.system(), context.user(), self.classifyTemperature,
                                                    context.responseFormat(), purpose="dispositionClassification"))
            same = int(answer.get("same", -1))
            contradicted = int(answer.get("contradicts", -1))
        except (ProcessorError, ValueError, TypeError):
            return None, None
        pick = lambda index: held[index] if 0 <= index < len(held) else None
        return pick(same), pick(contradicted)

    def _json(self, answer):
        try:
            return self.processor.parseJson(answer)
        except ValueError:
            found = re.search(r"\{.*\}", answer or "", re.S)
            return self.processor.parseJson(found.group(0)) if found else {}
