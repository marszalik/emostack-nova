import math

from emostack.core.ProcessorError import ProcessorError
from emostack.processes.dispositionSelection.DispositionSelectionContext import DispositionSelectionContext


class dispositionSelection:
    """Chooses the learned dispositions whose situation the present moment is an instance of: none
    is the normal answer, three the most."""

    temperature = 0.2

    def __init__(self, processor, repository, base=100, most=3):
        self.processor = processor
        self.repository = repository
        self.base = base
        self.most = most

    def hasAny(self, being):
        return self.repository.any(being.id)

    recogniseSystem = ("You are the brain of {being}. She has lived beginnings of meetings before and knows them when they come again. "
                       "Below is what is happening now. Is it a beginning of this kind: «{kind}»? Answer with one word: yes or no.")

    def recognise(self, being, kind, situation):
        """dispvec: how sure the model is that this moment is a beginning of this kind (one token, yes against no)."""
        body = {"model": self.processor.model, "temperature": 0, "max_tokens": 1, "logprobs": True, "top_logprobs": 20,
                "messages": [{"role": "system", "content": self.recogniseSystem.format(being=being.name, kind=kind)},
                             {"role": "user", "content": situation.text}]}
        body.update(self.processor.extraBody)
        try:
            top = self.processor._post("/chat/completions", body)["choices"][0]["logprobs"]["content"][0]["top_logprobs"]
        except (ProcessorError, KeyError, IndexError, TypeError):
            return 0.0
        got = {"yes": 0.0, "no": 0.0}
        for token in top:
            piece = token["token"].strip().lower()
            for word in got:
                if piece and word.startswith(piece):
                    got[word] += math.exp(token["logprob"])
        total = got["yes"] + got["no"]
        return got["yes"] / total if total else 0.0

    def select(self, being, situation, carries):
        if self.most <= 0:
            return []
        dispositions = [disposition for disposition in self.repository.strongestFirst(being.id, self.base)
                        if disposition.isActive()]
        if not dispositions:
            return []
        context = DispositionSelectionContext(being.name, dispositions, situation, carries)
        try:
            answer = self.processor.parseJson(self.processor.chat(
                context.system(), context.user(), self.temperature, context.responseFormat(),
                purpose="dispositionSelection"))
        except (ProcessorError, ValueError):
            return []
        chosen = [dispositions[index] for index in answer.get("matched", [])
                  if isinstance(index, int) and 0 <= index < len(dispositions)]
        return chosen[:self.most]
