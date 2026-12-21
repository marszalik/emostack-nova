from emostack.core.promptTemplate import promptTemplate
from emostack.episode.Rendering import Rendering
from emostack.processes.responding.ReplyContext import ReplyContext


class AppraisalContext(ReplyContext):
    """What the appraisal sees: the same here and now and trigger, what came to mind for this moment
    shown as memory, and the focus as events only, its summary and its line without the held
    thoughts. The state, the accessibility slot and the applicable dispositions are withheld, so that a bad mood colours the
    reply but not the memory."""

    def __init__(self, hereAndNow, remembered, focusEntries, clock, feelingWords, fading, rumination,
                 words, summary=None):
        super().__init__(ReplyContext.WORDS, hereAndNow, None, focusEntries, clock, feelingWords, fading,
                         rumination, words=words, summary=summary)
        self.remembered = list(remembered)

    def _ownTemplate(self):
        return promptTemplate.beside(__file__, "appraisal.prompt")

    def user(self):
        schema = self.template.text("schemaWords")
        if self.wordField:   # concepts awake: the being's word for what or who this moment is about, beside its feeling
            tail = '    "intensity": <0.0 .. 1.0>\n  }'
            assert tail in schema
            schema = schema.replace(tail, '    "intensity": <0.0 .. 1.0>,\n' + self.template.text("ownWord").rstrip("\n") + "\n  }")
        return self._withBody(self.template.fill(self.layout, CONTEXT=self.render(), INTERLOCUTOR=self.hereAndNow.person,
                                                 INPUT=self.words, SCHEMA=schema))

    layout = "userWords"   # how the moment is put before the being: words someone said, or something that happened
    wordField = False   # concepts awake: True adds own_word to what the appraisal returns

    def responseFormat(self):
        shape = self.template.json("responseFormatWords")
        if self.wordField:
            felt = shape["json_schema"]["schema"]["properties"]["emothought"]
            felt["properties"]["about"] = {"type": "string"}
            felt["required"] = list(felt["required"]) + ["about"]
        return shape

    def _renderState(self, lines):
        if self.stream == "inner":   # streams: the moment is judged from the state and the thoughts, not from the record of what was said
            return ReplyContext._renderState(self, lines)
        lines.append(self.template.text("withheld"))
        if not self.remembered:
            return
        now = self.hereAndNow.now
        inLine = self._lineEvents()
        lines.append(self.template.text("rememberedHead"))
        for record in self.remembered:
            lines.append(self.template.fill("remembered", AGO=self.clock.formatAgo(record.happenedAt, now),
                                            TAG=self._tag(record),
                                            HEAD=(record.conclusion or record.feeling or "").strip()))
            for episode in record.episodes or []:
                if episode.text(Rendering.AS_IT_HAPPENED) in inLine:
                    continue
                lines.append(self.template.fill("rememberedEvent",
                                                AGO=self.clock.formatAgo(episode.happenedAt, now),
                                                EVENT=episode.text(Rendering.RETOLD)))

    def _renderSlot(self, lines):
        if self.stream == "inner":
            return ReplyContext._renderSlot(self, lines)
        return

    def _renderDispositions(self, lines):
        return

    def _entry(self, entry):
        if entry.isHeldThought():
            return []
        now = self.hereAndNow.now
        record = entry.record
        rendering = Rendering.RETOLD if entry.isFromBefore() else Rendering.AS_IT_HAPPENED
        episodes = sorted(record.episodes or [], key=lambda episode: episode.happenedAt)
        texts = [episode.text(rendering) for episode in episodes if episode.text(rendering)]
        head = texts[0] if len(texts) == 1 else ""
        line = self.parts.fill("entryEventsOnly", AGO=self.clock.formatAgo(record.happenedAt, now),
                               TAG=self._tag(record), EVENT=head)
        subs = []
        if len(texts) > 1:
            subs = [self.parts.fill("subEvent", AGO=self.clock.formatAgo(episode.happenedAt, now),
                                    EVENT=episode.text(rendering)) for episode in episodes]
        return [line] + subs
