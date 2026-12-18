import json
import os
import time
from concurrent.futures import ThreadPoolExecutor

from emostack.core.options import on

from emostack.action.ActionTarget import ActionTarget
from emostack.containers.Associations import Associations
from emostack.containers.FocusEntry import FocusEntry
from emostack.containers.HereAndNow import HereAndNow
from emostack.containers.State import State
from emostack.disposition.Situation import Situation
from emostack.emoThought.Author import Author
from emostack.emoThought.EmoThought import EmoThought
from emostack.emoThought.Strength import Strength
from emostack.episode.Episode import Episode
from emostack.episode.Rendering import Rendering
from emostack.processes.appraisal.AppraisalContext import AppraisalContext
from emostack.processes.appraisal.Affect import Affect
from emostack.processes.encoding.Moment import Moment
from emostack.processes.responding.ReplyContext import ReplyContext
from emostack.runtime.TurnOutcome import TurnOutcome
from emostack.senses.AttentionAndMemory import AttentionAndMemory
from emostack.senses.Hearing import Hearing
from emostack.senses.MemorySearch import MemorySearch
from emostack.senses.Senses import Senses
from emostack.trigger.Utterance import Utterance


class Perception:
    """The present: a trigger as it was perceived and felt, waiting for the being to answer it or not."""

    def __init__(self, utterance, dispositions, associations, searches, affect):
        self.utterance = utterance
        self.dispositions = dispositions
        self.associations = associations
        self.searches = searches
        self.affect = affect


class turn:
    replyWhenAlone = False   # the present: reply among the reactions with nobody there (for tests)
    """The fast path: one trigger, in this order. The learned dispositions that fit are selected;
    recall brings up what the words bring to mind; the state is composed from the most recent
    records and the strongest associations; the focus line shows what is in view, with what came to
    mind placed after the moment that evoked it; reply generation produces the act. A search, or one of the engine's own searches when the person is unknown or asks about
    a moment or about the being's own dreams, beliefs, decisions or wants, adds to the associations
    and the reply is generated again; a pause to think runs reflection first. Appraisal reads the
    moment first, with the state withheld, and forms the record to keep; the temperament bends it;
    the feeling it formed stands at the end of the focus line as the reaction is made, so the reply
    meets the moment already felt and still writes its own feeling of it. Encoding keeps the record
    once the turn ends; what leaves the focus is folded into its summary. With
    `appraisalBeforeReaction` off the appraisal is made after the reply instead. The last days stand beside the focus in every reply context;
    when the person leaves, the conversation is folded into today. Nothing on this path deliberates.

    One instance serves one trigger: the performer methods read the state of this trigger."""

    def __init__(self, conversation, hippocampus, slot, recall, responding, appraisal, encoding,
                 reconsolidation, summarising, selection, learning, reflection, presence, presenceKey,
                 carried, eventWords, probeWords, clock, feelingWords, fading, rumination, parameters,
                 lastDays=None):
        self.conversation = conversation
        self.being = conversation.being
        self.hippocampus = hippocampus
        self.slot = slot
        self.recall = recall
        self.responding = responding
        self.appraisal = appraisal
        self.encoding = encoding
        self.reconsolidation = reconsolidation
        self.summarising = summarising
        self.selection = selection
        self.learning = learning
        self.reflection = reflection
        self.presence = presence
        self.presenceKey = presenceKey
        self.carried = carried
        self.eventWords = eventWords
        self.probeWords = probeWords
        self.clock = clock
        self.feelingWords = feelingWords
        self.fading = fading
        self.rumination = rumination
        self.parameters = parameters
        self.lastDays = lastDays
        self.thoughts = []
        self.pending = None

    def take(self, trigger):
        return trigger.enter(self)

    # ---- an utterance ----

    def onUtterance(self, utterance):
        if self.parameters["fastTurn"]:
            return self._fastUtterance(utterance)
        conversation = self.conversation
        person = utterance.person
        self.presence.heartbeat(conversation.sessionId)
        self.slot.load(self.clock.now())
        dispositions = self._applicable(person, utterance.words)
        conversation.lastDispositions = dispositions
        recalled = self.recall.involuntary(utterance.words, person, conversation.focus.ids())
        self.associations = Associations()
        self.associations.add(recalled.records)
        recent = self.hippocampus.mostRecentlyFelt(self.parameters["recentCount"], livedOnly=True)
        others = self.presence.others(self.presenceKey, conversation.sessionId)
        self.searches = []
        memorySize = self.hippocampus.size()
        hops = self.parameters["turnActionHops"]
        unknownProbe = kindProbe = momentProbe = False
        kept = None
        affect = None
        for self.hop in range(hops + 3):
            state, focusEntries = self._compose(recent)
            now = self.clock.now()
            senses = Senses(Hearing(Hearing.WORDS, person),
                            AttentionAndMemory(len(state), len(self.associations), memorySize, self.searches))
            hereAndNow = HereAndNow(now, self.being.name, person, others, senses)
            conversation.lastHereAndNow = hereAndNow
            if self.parameters["appraisalBeforeReaction"]:
                if affect is None:
                    affect = self._appraise(utterance, None, state, focusEntries, hereAndNow)
                if affect is not None:
                    focusEntries = focusEntries + [self._appraised(person, utterance.words, affect, now)]
            context = ReplyContext(ReplyContext.WORDS, hereAndNow, state, focusEntries, self.clock,
                                   self.feelingWords, self.fading, self.rumination, words=utterance.words,
                                   held=self._slotBlock(), summary=conversation.focus.summary,
                                   dispositions=[disposition.rule for disposition in dispositions],
                                   lastDays=self._lastDays())
            reaction = self.responding.react(context)
            if reaction.failed:
                break
            kept = (reaction, state, focusEntries, hereAndNow)
            acts = reaction.action.target is not ActionTarget.WORLD
            searches = reaction.action.target is ActionTarget.MEMORY
            if not unknownProbe and not acts and not self.recall.knowsPerson(person, conversation.focus.ids()):
                unknownProbe = True
                query = self.probeWords.fill("probeUnknownPerson", PERSON=person)
                found = self.recall.deliberate(query, person, conversation.focus.ids())
                self.searches.append(MemorySearch(query, len(found)))
                self.associations.add(found)
                continue
            if recalled.asksForOwn and not kindProbe and not searches:
                kindProbe = True
                found = self.recall.ownOfKind(recalled.asksForOwn)
                self.searches.append(MemorySearch(self.probeWords.text(self._kindProbe(recalled.asksForOwn)),
                                                  len(found)))
                self.associations.add(found)
                continue
            if recalled.asksForMemory and not momentProbe and not searches:
                momentProbe = True
                found = self.recall.deliberate(utterance.words, person, conversation.focus.ids())
                events = [record for record in found if not record.isConstruct() or record.hitEpisode]
                self.searches.append(MemorySearch(self.probeWords.fill("probeMoment", WORDS=utterance.words[:70]),
                                                  len(events), len(found) - len(events)))
                self.associations.add(found)
                continue
            if not acts or self.hop >= hops + int(unknownProbe) + int(momentProbe):
                break
            self.goOn = False
            self.utterance = utterance
            self.reaction = reaction
            reaction.action.execute(self)
            if not self.goOn:
                break
        if kept is None:
            return TurnOutcome(failed=True)
        reaction, state, focusEntries, hereAndNow = kept
        if affect is None:
            affect = self._appraise(utterance, reaction, state, focusEntries, hereAndNow)
        valence, intensity = self.being.temperament.apply(affect.valence, affect.intensity)
        conversation.lastAssociations = self.associations.records()
        event = self.eventWords.said(person, utterance.words)
        if reaction.words:
            event = self.eventWords.replied(event, self.being.name, reaction.words)
        moment = Moment(person, event, reaction.retold, affect.feeling, affect.conclusion, valence, intensity,
                        self.clock.now())
        self._keep(moment)
        self._evoke()
        self._fold()
        return TurnOutcome(reaction.words, self.thoughts)

    def _fastUtterance(self, utterance):
        """The same turn with less waiting (`fastTurn`). Every call sees what it sees on the path above;
        what is known before the reply is done before it. The disposition selection and recall run side
        by side. The engine's own searches (a person it does not know, words that ask about a moment or
        about the being's own dreams, beliefs, decisions or wants) run before the first reply, not after
        a reply that is then made again; the appraisal still reads the associations as they stood
        before those searches. A search or a pause the being chooses itself is still taken. Folding
        what leaves the focus into its summary is left in `pending`, for the engine to run after the
        turn has returned."""
        conversation = self.conversation
        person = utterance.person
        self.presence.heartbeat(conversation.sessionId)
        self.slot.load(self.clock.now())
        with ThreadPoolExecutor(2) as pool:
            selecting = pool.submit(self._applicable, person, utterance.words)
            recalled = self.recall.involuntary(utterance.words, person, conversation.focus.ids())
            dispositions = selecting.result()
        conversation.lastDispositions = dispositions
        self.associations = Associations()
        self.associations.add(recalled.records)
        recent = self.hippocampus.mostRecentlyFelt(self.parameters["recentCount"], livedOnly=True)
        others = self.presence.others(self.presenceKey, conversation.sessionId)
        self.searches = []
        memorySize = self.hippocampus.size()
        hops = self.parameters["turnActionHops"]
        affect = None
        if self.parameters["appraisalBeforeReaction"]:
            state, focusEntries, hereAndNow = self._present(person, others, recent, memorySize)
            affect = self._appraise(utterance, None, state, focusEntries, hereAndNow)
        self._probe(utterance, recalled)
        kept = None
        for self.hop in range(hops + 1):
            state, focusEntries, hereAndNow = self._present(person, others, recent, memorySize)
            now = self.clock.now()
            if affect is not None:
                focusEntries = focusEntries + [self._appraised(person, utterance.words, affect, now)]
            context = ReplyContext(ReplyContext.WORDS, hereAndNow, state, focusEntries, self.clock,
                                   self.feelingWords, self.fading, self.rumination, words=utterance.words,
                                   held=self._slotBlock(), summary=conversation.focus.summary,
                                   dispositions=[disposition.rule for disposition in dispositions],
                                   lastDays=self._lastDays())
            reaction = self.responding.react(context)
            if reaction.failed:
                break
            kept = (reaction, state, focusEntries, hereAndNow)
            if reaction.action.target is ActionTarget.WORLD or self.hop >= hops:
                break
            self.goOn = False
            self.utterance = utterance
            self.reaction = reaction
            reaction.action.execute(self)
            if not self.goOn:
                break
        if kept is None:
            return TurnOutcome(failed=True)
        reaction, state, focusEntries, hereAndNow = kept
        if affect is None:
            affect = self._appraise(utterance, reaction, state, focusEntries, hereAndNow)
        valence, intensity = self.being.temperament.apply(affect.valence, affect.intensity)
        conversation.lastAssociations = self.associations.records()
        event = self.eventWords.said(person, utterance.words)
        if reaction.words:
            event = self.eventWords.replied(event, self.being.name, reaction.words)
        moment = Moment(person, event, reaction.retold, affect.feeling, affect.conclusion, valence, intensity,
                        self.clock.now())
        self._keep(moment)
        self._evoke()
        self.pending = self._fold
        return TurnOutcome(reaction.words, self.thoughts)

    # ---- the present: perceiving and answering apart (reakcja-w-introspekcji) ----

    def perceive(self, utterance, body=None):
        """A trigger is perceived and felt at once: the disposition selection, recall and the engine's own
        searches, then the appraisal, which does not see the felt state. Whether and when to answer is
        decided in a moment of thinking. Returns what the answer, if any, will start from."""
        conversation = self.conversation
        person = utterance.person
        self.presence.heartbeat(conversation.sessionId)
        self.slot.load(self.clock.now())
        steer = self._recognise(person, utterance.words) if on("dispvec") else 0.0
        with ThreadPoolExecutor(2) as pool:
            selecting = pool.submit(self._applicable, person, utterance.words)
            recalled = self.recall.involuntary(utterance.words, person, conversation.focus.ids())
            dispositions = selecting.result()
        self.associations = Associations()
        self.associations.add(recalled.records)
        recent = self.hippocampus.mostRecentlyFelt(self.parameters["recentCount"], livedOnly=True)
        others = self.presence.others(self.presenceKey, conversation.sessionId)
        self.searches = []
        state, focusEntries, hereAndNow = self._present(person, others, recent, self.hippocampus.size())
        if steer:
            self.selection.processor.setSteer(steer)
        try:
            affect = self._appraise(utterance, None, state, focusEntries, hereAndNow, body)
        finally:
            if steer:
                self.selection.processor.setSteer(0.0)
        if body and affect is not None:   # against: the sign and the strength of this moment are the body's; the words of the feeling are the being's
            affect.valence, affect.intensity = -body["intensity"], body["raw"]   # the temperament bends them where every feeling is bent
        self._probe(utterance, recalled)
        perception = Perception(utterance, dispositions, self.associations.records(), list(self.searches), affect)
        perception.steer = steer
        perception.body = body
        return perception

    def respond(self, perceptions, decided=False):
        """The reaction (reakcja-wymuszona): every trigger gets one. One call for all that was said and not
        yet reacted to, composed as a turn composes it: recall, dispositions, the appraised moments. The being
        answers, lets it pass without reacting, or takes it into its thoughts first; then nothing is kept yet
        and the perceptions wait for a moment of thinking. `decided`: a thought already chose to answer."""
        conversation = self.conversation
        person = conversation.person
        words = " ".join(p.utterance.words for p in perceptions)
        dispositions = list({d.rule: d for p in perceptions for d in p.dispositions}.values())
        conversation.lastDispositions = dispositions
        self.associations = Associations()
        for p in perceptions:
            self.associations.add(p.associations)
        self.searches = [s for p in perceptions for s in p.searches]
        recent = self.hippocampus.mostRecentlyFelt(self.parameters["recentCount"], livedOnly=True)
        others = self.presence.others(self.presenceKey, conversation.sessionId)
        state, focusEntries, hereAndNow = self._present(person, others, recent, self.hippocampus.size())
        now = self.clock.now()
        focusEntries = focusEntries + [self._appraised(person, p.utterance.words, p.affect, now)
                                       for p in perceptions if p.affect is not None]
        context = ReplyContext(ReplyContext.WORDS, hereAndNow, state, focusEntries, self.clock,
                               self.feelingWords, self.fading, self.rumination, words=words,
                               held=self._slotBlock(), summary=conversation.focus.summary,
                               dispositions=[disposition.rule for disposition in dispositions],
                               lastDays=self._lastDays())
        context.body = max((p.body for p in perceptions if getattr(p, "body", None)), key=lambda b: b["intensity"], default=None)   # against
        if decided:   # a thought already chose to answer: the reaction is only the words now
            chosen = context.responseFormat()
            props = chosen["json_schema"]["schema"]["properties"]
            props["reaction"]["enum"] = ["reply"]
            context.reactions = ("reply",)
            props["reply"]["minLength"] = 1
            context.responseFormat = lambda: chosen
        reaction = self.responding.react(context)
        if reaction.failed:
            return TurnOutcome(failed=True)
        caught = getattr(self, "saidBefore", None)
        event = caught(reaction.words) if caught and reaction.words else ""
        if event:   # caughtreply: the same words once more are not said; the being sees it and answers again, once
            context.caught = event
            again = self.responding.react(context)
            if not again.failed:
                reaction = again
        decision = reaction.decision or ("reply" if reaction.words else "do_not_react")
        if decided:
            decision = "reply" if reaction.words else "do_not_react"
        if decision == "think_about_it":
            outcome = TurnOutcome("", [])
            outcome.decision = decision
            return outcome
        conversation.lastAssociations = self.associations.records()
        self._keepHeard(perceptions, reaction if decision == "reply" else None)
        self._evoke()
        self.pending = self._fold
        outcome = TurnOutcome(reaction.words if decision == "reply" else "", self.thoughts)
        outcome.decision = decision
        return outcome

    def presentForDecision(self, perceptions):
        """The present as the step of deciding sees it after something was said: what the reaction saw,
        with the applicable dispositions in the background and the appraised moments in the focus."""
        conversation = self.conversation
        person = conversation.person
        words = " ".join(p.utterance.words for p in perceptions)
        dispositions = list({d.rule: d for p in perceptions for d in p.dispositions}.values())
        self.associations = Associations()
        for p in perceptions:
            self.associations.add(p.associations)
        self.searches = [s for p in perceptions for s in p.searches]
        recent = self.hippocampus.mostRecentlyFelt(self.parameters["recentCount"], livedOnly=True)
        others = self.presence.others(self.presenceKey, conversation.sessionId)
        state, focusEntries, hereAndNow = self._present(person, others, recent, self.hippocampus.size())
        now = self.clock.now()
        focusEntries = focusEntries + [self._appraised(person, p.utterance.words, p.affect, now)
                                       for p in perceptions if p.affect is not None]
        return ReplyContext(ReplyContext.WORDS, hereAndNow, state, focusEntries, self.clock,
                            self.feelingWords, self.fading, self.rumination, words=words,
                            held=self._slotBlock(), summary=conversation.focus.summary,
                            dispositions=[disposition.rule for disposition in dispositions],
                            lastDays=self._lastDays()).render()

    def unanswered(self, perceptions):
        """The being chose not to answer: what was said is kept as heard, with the feeling it evoked."""
        self.associations = Associations()   # a turn made anew for this has none of its own yet
        for p in perceptions:
            self.associations.add(p.associations)
        self._keepHeard(perceptions, None)
        self._evoke()
        self.pending = self._fold
        return TurnOutcome("", getattr(self, "thoughts", []))

    def _keepHeard(self, perceptions, reaction):
        person = self.conversation.person
        felt = [p for p in perceptions if p.affect is not None]
        if not felt:
            return
        strongest = max(felt, key=lambda p: p.affect.intensity)
        event = " ".join(self.eventWords.said(person, p.utterance.words) for p in perceptions)
        retold = ""
        if reaction is not None:
            retold = reaction.retold
            if reaction.words:
                event = self.eventWords.replied(event, self.being.name, reaction.words)
        valence, intensity = self.being.temperament.apply(strongest.affect.valence, strongest.affect.intensity)
        moment = Moment(person, event, retold, strongest.affect.feeling, strongest.affect.conclusion, valence,
                        intensity, self.clock.now())
        moment.words = [word for word in (getattr(p.affect, "ownWord", "") for p in felt) if word]
        self._keep(moment)

    def _present(self, person, others, recent, memorySize):
        """The state, the focus line and the here and now for the next call of this turn."""
        state, focusEntries = self._compose(recent)
        senses = Senses(Hearing(Hearing.WORDS, person),
                        AttentionAndMemory(len(state), len(self.associations), memorySize, self.searches))
        hereAndNow = HereAndNow(self.clock.now(), self.being.name, person, others, senses)
        self.conversation.lastHereAndNow = hereAndNow
        return state, focusEntries, hereAndNow

    def _probe(self, utterance, recalled):
        """The engine's own searches, side by side, added in the order the path above makes them."""
        person = utterance.person
        ids = self.conversation.focus.ids()
        probes = []
        if not self.recall.knowsPerson(person, ids):
            query = self.probeWords.fill("probeUnknownPerson", PERSON=person)
            probes.append((query, lambda: self.recall.deliberate(query, person, ids), False))
        if recalled.asksForOwn:
            probes.append((self.probeWords.text(self._kindProbe(recalled.asksForOwn)),
                           lambda: self.recall.ownOfKind(recalled.asksForOwn), False))
        if recalled.asksForMemory:
            probes.append((self.probeWords.fill("probeMoment", WORDS=utterance.words[:70]),
                           lambda: self.recall.deliberate(utterance.words, person, ids), True))
        if not probes:
            return
        with ThreadPoolExecutor(len(probes)) as pool:
            found = [pool.submit(search) for _, search, _ in probes]
            for (query, _, moment), result in zip(probes, found):
                records = result.result()
                if moment:
                    events = [record for record in records if not record.isConstruct() or record.hitEpisode]
                    self.searches.append(MemorySearch(query, len(events), len(records) - len(events)))
                else:
                    self.searches.append(MemorySearch(query, len(records)))
                self.associations.add(records)

    # ---- acts of a turn ----

    def performSpeak(self, action):
        return

    def performStaySilent(self, action):
        return

    def performSearchMemory(self, action):
        found = self.recall.deliberate(action.query, self.conversation.person, self.conversation.focus.ids())
        self.searches.append(MemorySearch(action.query, len(found)))
        self.associations.add(found)
        self.goOn = True

    def performThink(self, action):
        """The chain starts from the moment as it stood: what was said, the reply the being was about
        to give, what it made of it, and the angle it wanted to think about. With introspection off
        (an ablation) the pause is not taken: the reply the being was about to give is the answer."""
        if not self.parameters["introspection"]:
            return
        event = self.eventWords.said(self.conversation.person, self.utterance.words)
        if self.reaction.words:
            event = self.eventWords.replied(event, self.being.name, self.reaction.words)
        self.thoughts += self.reflection.run(self.conversation.focus, self.conversation.person, event,
                                             self.reaction.conclusion, action.angle)
        self.goOn = True

    # ---- an arrival ----

    def onArrival(self, arrival):
        conversation = self.conversation
        person = arrival.person
        self.presence.enter(self.presenceKey, conversation.sessionId, person)
        self.presence.heartbeat(conversation.sessionId)
        self.slot.load(self.clock.now())
        self.associations = Associations()
        self.associations.add(self.recall.aboutPerson(person, self.parameters["arrivalAssociations"]))
        recent = self.hippocampus.mostRecentlyFelt(self.parameters["recentCount"], livedOnly=True)
        others = self.presence.others(self.presenceKey, conversation.sessionId)
        reaction = None
        for hop in range(self.parameters["turnActionHops"] + 1):
            state, focusEntries = self._compose(recent)
            senses = Senses(Hearing(Hearing.ARRIVAL, person),
                            AttentionAndMemory(len(state), len(self.associations), self.hippocampus.size()))
            hereAndNow = HereAndNow(self.clock.now(), self.being.name, person, others, senses)
            conversation.lastHereAndNow = hereAndNow
            context = ReplyContext(ReplyContext.ARRIVAL, hereAndNow, state, focusEntries, self.clock,
                                   self.feelingWords, self.fading, self.rumination, held=self._slotBlock(),
                                   lastDays=self._lastDays())
            reaction = self.responding.react(context)
            if reaction.failed or reaction.action.target is not ActionTarget.MEMORY:
                break
            if hop < self.parameters["turnActionHops"]:
                self.associations.add(self.recall.plain(reaction.action.query, person))
        conversation.lastAssociations = self.associations.records()
        greeting = "" if reaction is None or reaction.failed else reaction.words
        decision = "" if reaction is None or reaction.failed else (reaction.decision or ("reply" if greeting else "do_not_react"))
        event = self.eventWords.entered(person)
        if greeting:
            event = self.eventWords.replied(event, self.being.name, greeting)
        now = self.clock.now()
        if reaction is not None and not reaction.failed:
            valence, intensity = self.being.temperament.apply(reaction.valence, reaction.intensity)
            arrivalRecord = EmoThought(EmoThought.newId(), self.being.id, Author.person(person), reaction.feeling,
                                       reaction.conclusion, valence, Strength(intensity, now), now)
            arrivalRecord.episodes = [Episode(Episode.newId(), self.being.id, arrivalRecord.id, person, event, now)]
            conversation.focus.pushMoment(arrivalRecord, now)
        self._evoke()
        self._fold()
        conversation.livingRecordId = None
        outcome = TurnOutcome(greeting)
        outcome.decision = decision   # the present: an arrival gets the same reaction as words
        return outcome

    # ---- the present: falling asleep and waking, triggers like an arrival ----

    def onWaking(self, waking):
        return self._ownEvent(Hearing.WAKING, ReplyContext.WAKING,
                              self.eventWords.woke(self.being.name, self.clock.formatDuration(waking.slept)))

    def onFallingAsleep(self, falling):
        return self._ownEvent(Hearing.FALLING_ASLEEP, ReplyContext.FALLING_ASLEEP,
                              self.eventWords.fellAsleep(self.being.name))

    def _ownEvent(self, carries, kind, event):
        """The being's own event, felt and reacted to as any trigger, and kept. Answering is among the
        reactions only when someone is there to hear it."""
        conversation = self.conversation
        self.slot.load(self.clock.now())
        recalled = self.recall.involuntary(event, "", conversation.focus.ids())
        self.associations = Associations()
        self.associations.add(recalled.records)
        self.searches = []
        recent = self.hippocampus.mostRecentlyFelt(self.parameters["recentCount"], livedOnly=True)
        others = self.presence.others(self.presenceKey, conversation.sessionId)
        state, focusEntries = self._compose(recent)
        senses = Senses(Hearing(carries, ""),
                        AttentionAndMemory(len(state), len(self.associations), self.hippocampus.size()))
        now = self.clock.now()
        hereAndNow = HereAndNow(now, self.being.name, "", others, senses)
        conversation.lastHereAndNow = hereAndNow
        context = ReplyContext(kind, hereAndNow, state, focusEntries, self.clock, self.feelingWords, self.fading,
                               self.rumination, words=event, held=self._slotBlock(), summary=conversation.focus.summary,
                               lastDays=self._lastDays())
        if not others and not self.replyWhenAlone:
            chosen = context.responseFormat()
            chosen["json_schema"]["schema"]["properties"]["reaction"]["enum"] = ["do_not_react", "think_about_it"]
            context.reactions = ("do_not_react", "think_about_it")
            context.responseFormat = lambda: chosen
        reaction = self.responding.react(context)
        if reaction.failed:
            return TurnOutcome(failed=True)
        decision = reaction.decision or ("reply" if reaction.words else "do_not_react")
        words = reaction.words if decision == "reply" and (others or self.replyWhenAlone) else ""
        if words:
            event = self.eventWords.replied(event, self.being.name, words)
        valence, intensity = self.being.temperament.apply(reaction.valence, reaction.intensity)
        self._keep(Moment("", event, "", reaction.feeling, reaction.conclusion, valence, intensity, now))
        self._evoke()
        self.pending = self._fold
        outcome = TurnOutcome(words)
        outcome.decision = decision
        return outcome

    def presentForThought(self):
        """The present as a thought sees it: what a reaction sees, with nothing heard and without the
        applicable dispositions. A thought is a reaction to what comes from inside."""
        conversation = self.conversation
        person = conversation.person
        self.associations = Associations()
        self.searches = []
        recent = self.hippocampus.mostRecentlyFelt(self.parameters["recentCount"], livedOnly=True)
        others = self.presence.others(self.presenceKey, conversation.sessionId)
        state, focusEntries = self._compose(recent)
        senses = Senses(Hearing(Hearing.QUIET if person else Hearing.QUIET_ALONE, person),
                        AttentionAndMemory(len(state), 0, self.hippocampus.size()))
        hereAndNow = HereAndNow(self.clock.now(), self.being.name, person, others, senses)
        return ReplyContext(ReplyContext.WORDS, hereAndNow, state, focusEntries, self.clock, self.feelingWords,
                            self.fading, self.rumination, held=self._slotBlock(),
                            summary=conversation.focus.summary, lastDays=self._lastDays()).render()

    # ---- a departure ----

    def onDeparture(self, departure):
        """No record and no reply. The context the being worked from, as it stands when the person
        leaves, is what disposition learning reads; first the being has its quiet. Last, the
        conversation is folded into today."""
        conversation = self.conversation
        person = departure.person
        self.slot.load(self.clock.now())
        self.associations = Associations()
        self.associations.add(self.recall.aboutPerson(person, self.parameters["arrivalAssociations"]))
        recent = self.hippocampus.mostRecentlyFelt(self.parameters["recentCount"], livedOnly=True)
        state, focusEntries = self._compose(recent)
        senses = Senses(Hearing(Hearing.DEPARTURE, person),
                        AttentionAndMemory(len(state), len(self.associations), self.hippocampus.size()))
        hereAndNow = HereAndNow(self.clock.now(), self.being.name, person,
                                self.presence.others(self.presenceKey, conversation.sessionId), senses)
        conversation.closingContext = ReplyContext(
            ReplyContext.DEPARTURE, hereAndNow, state, focusEntries, self.clock, self.feelingWords,
            self.fading, self.rumination, held=self._slotBlock(), summary=conversation.focus.summary,
            lastDays=self._lastDays()).render()
        self.presence.leave(conversation.sessionId)
        for _ in range(self.parameters["quietThoughts"]):
            self.thoughts += self.reflection.run(conversation.focus)
        self._learn(person)
        if self.lastDays is not None:
            self.lastDays.conversationEnded(conversation.focus)
        conversation.closed = True
        return TurnOutcome("", self.thoughts)

    # ---- helpers ----

    def _lastDays(self):
        """The last days as they stand, beside the focus in every reply context; None when the
        layer is switched off."""
        return None if self.lastDays is None else self.lastDays.current()

    def _recognise(self, person, words):
        """dispvec: the control vector scale for these words. A held disposition fits when it was made with this person, or when the
        model takes this moment for a beginning of its kind. Of those that fit, the one that pulls hardest gives the number."""
        if not self.selection.hasAny(self.being):
            return 0.0
        held = [d for d in self.selection.repository.strongestFirst(self.being.id, self.selection.base) if d.isActive() and " :: " in d.rule][:6]
        if not held:
            return 0.0
        moments = [entry for entry in self.conversation.focus.moments(person)
                   if any(self.eventWords.isSaid(episode.asItHappened) for episode in entry.record.episodes or [])]
        lines = [episode.text(Rendering.AS_IT_HAPPENED) for entry in moments[-2:] for episode in entry.record.episodes or []]
        situation = Situation("\n".join(lines + [self.eventWords.said(person, words)]).strip())
        best, seen = None, []
        for d in held:
            who, kind = d.rule.split(" :: ", 1)
            sure = 1.0 if who == str(person) else self.selection.recognise(self.being, kind, situation)
            seen.append({"with": who, "kind": kind, "weight": round(d.weight, 3), "fit": round(sure, 3)})
            if sure > 0.5 and (best is None or self.being.temperament.pull(d.weight) > self.being.temperament.pull(best.weight)):
                best = d
        steer = round(best.weight * float(os.environ.get("PRESENT_DISPVEC_GAIN", "0.35")), 3) if best is not None else 0.0
        call = {"purpose": "dispositionRecognition", "system": "", "user": situation.text, "temperature": 0, "responseFormat": None,
                "answer": json.dumps({"scale": steer, "held": seen}, ensure_ascii=False), "at": time.time()}
        for recorder in list(self.selection.processor.recorders):
            recorder(call)
        return steer

    def _applicable(self, person, words):
        if on("dispvec"):   # nothing is shown to the being: the disposition acts through the vector
            return []
        if not self.selection.hasAny(self.being):
            return []
        moments = [entry for entry in self.conversation.focus.moments(person)
                   if any(self.eventWords.isSaid(episode.asItHappened) for episode in entry.record.episodes or [])]
        lines = [episode.text(Rendering.AS_IT_HAPPENED) for entry in moments[-2:]
                 for episode in entry.record.episodes or []]
        situation = Situation("\n".join(lines + [self.eventWords.said(person, words)]).strip())
        return self.selection.select(self.being, situation, self.carried.text())

    def _compose(self, recent):
        """The state from the recent records and the strongest associations, and the focus line for
        this turn. A felt record the being brought from elsewhere enters the line when it enters the
        state. What came to mind in this turn, strong or weak, stands at the end of the line. The
        being's own constructs are not felt: bringing one to mind puts it in the slot."""
        now = self.clock.now()
        felt = []
        for record in self.associations.records():
            if record.isConstruct():
                self.slot.activate(record, now)
            else:
                felt.append(record)
        state, _ = State.compose(recent, felt, now, self.fading, self.parameters["stateMassBudget"])
        self.hippocampus.withEpisodes(state.entries, self.parameters["episodesPerFeeling"], reload=True)
        focus = self.conversation.focus
        associationIds = {record.id for record in felt}
        for record in state.entries:
            if record.id not in associationIds:
                focus.pushCarried(record, now)
        current = [FocusEntry(record, FocusEntry.EVOKED_FROM_BEFORE, now)
                   for record in self.hippocampus.withEpisodes(felt, self.parameters["episodesPerFeeling"])]
        held = self.slot.heldSince() if self.parameters["heldThoughtsInLine"] else []
        return state, focus.line(current, held)

    def _slotBlock(self):
        """The held thoughts as their own block, when they are not placed in the focus line."""
        return [] if self.parameters["heldThoughtsInLine"] else self.slot.held()

    def _appraise(self, utterance, reaction, state, focusEntries, hereAndNow, body=None):
        associationIds = self.associations.ids()
        remembered = [record for record in state if record.id in associationIds]
        counts = hereAndNow.senses.attentionAndMemory
        senses = Senses(hereAndNow.senses.hearing,
                        AttentionAndMemory(counts.stateCount, counts.associationCount, counts.memoryCount,
                                           counts.searches, stateWithheld=True))
        context = AppraisalContext(
            HereAndNow(hereAndNow.now, hereAndNow.beingName, hereAndNow.person, hereAndNow.otherSessions, senses),
            remembered, focusEntries, self.clock, self.feelingWords, self.fading, self.rumination,
            utterance.words, summary=self.conversation.focus.summary)
        context.body = body
        affect = self.appraisal.appraise(context)
        if affect is None and reaction is not None:
            return Affect(reaction.feeling, reaction.conclusion, reaction.valence, reaction.intensity)
        return affect

    def _appraised(self, person, words, affect, now):
        """The feeling the appraisal formed of these words, as an entry of the focus line for the
        reaction: the moment with its feeling, before the reply exists. Not kept here; the record
        is kept once the turn ends."""
        valence, intensity = self.being.temperament.apply(affect.valence, affect.intensity)
        record = EmoThought(EmoThought.newId(), self.being.id, Author.person(person), affect.feeling,
                            affect.conclusion, valence, Strength(intensity, now), now)
        record.episodes = [Episode(Episode.newId(), self.being.id, record.id, person,
                                   self.eventWords.said(person, words), now)]
        return FocusEntry(record, FocusEntry.THIS_CONVERSATION, now)

    def _evoke(self):
        """What came to mind enters the focus line after the moment that evoked it."""
        now = self.clock.now()
        for record in self.associations.records():
            if record.isConstruct():
                self.slot.activate(record, now)
                continue
            self.hippocampus.withEpisodes([record], self.parameters["episodesPerFeeling"])
            self.conversation.focus.pushEvoked(record, now)

    def _fold(self):
        """What leaves view is folded into the summary, what was brought in from before apart from the
        conversation itself. If a call fails, its entries stay in view."""
        focus = self.conversation.focus
        leaving = focus.overflow()
        brought = [entry for entry in leaving if entry.isCarried()]
        lived = [entry for entry in leaving if not entry.isCarried()]
        if brought:
            text = self.summarising.fold(self.being.name, focus.summary.before, brought, before=True)
            if text is not None:
                focus.summary.before = text
                focus.fold(brought)
        if lived:
            text = self.summarising.fold(self.being.name, focus.summary.during, lived, before=False)
            if text is not None:
                focus.summary.during = text
                focus.fold(lived)

    onMoment = None   # callable(record, word, at); set by the host

    def _keep(self, moment):
        encoded = self.encoding.encode(self.being.id, moment, self.conversation.livingRecordId,
                                       self.associations.records())
        if encoded.restores is not None:
            self.reconsolidation.restore(encoded.restores, moment.intensity)
        if encoded.isNew:
            self.conversation.livingRecordId = encoded.record.id
        if type(self).onMoment is not None:   # concepts awake: the being's words for what it has just heard
            for word in getattr(moment, "words", []):
                type(self).onMoment(encoded.record, word, moment.at)
        record = EmoThought(encoded.record.id, self.being.id, Author.person(moment.person), moment.feeling,
                            moment.conclusion, moment.valence, Strength(moment.intensity, moment.at), moment.at)
        record.episodes = [encoded.episode]
        self.conversation.focus.pushMoment(record, moment.at)

    def _learn(self, person):
        moments = [entry.record for entry in self.conversation.focus.moments(person)
                   if any(self.eventWords.isSaid(episode.asItHappened) for episode in entry.record.episodes or [])]
        if len(moments) < 2:
            return
        peak = max(moments, key=lambda record: abs(record.valence))
        self.learning.person = str(person)
        strength = peak.valence or 0.1
        if on("dispvec") and on("rawweight"):   # the feeling tied to what was heard itself, before the temperament bends it
            raw = [self.being.temperament.unbentValence(record.valence) for record in moments]
            strength = max(raw, key=abs) or 0.1
        self.learning.learn(self.being, self.conversation.closingContext, self.carried.text(), strength)

    @staticmethod
    def _kindProbe(kind):
        return "probe" + kind[0].upper() + kind[1:]
