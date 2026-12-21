import json
import math
import os
import random
import threading

from emostack.construct.constructFactory import constructFactory
from emostack.containers.Associations import Associations
from emostack.containers.FocusEntry import FocusEntry
from emostack.containers.HereAndNow import HereAndNow
from emostack.containers.State import State
from emostack.core.options import on
from emostack.disposition.Situation import Situation
from emostack.disposition.carriedLines import carriedLines
from emostack.emoThought.Author import Author
from emostack.emoThought.EmoThought import EmoThought
from emostack.emoThought.Strength import Strength
from emostack.episode.Episode import Episode
from emostack.episode.Rendering import Rendering
from emostack.episode.eventWords import eventWords
from emostack.processes.appraisal.AppraisalContext import AppraisalContext
from emostack.processes.appraisal.appraisal import appraisal
from emostack.processes.dispositionLearning.dispositionLearning import dispositionLearning
from emostack.processes.dispositionSelection.dispositionSelection import dispositionSelection
from emostack.processes.encoding.Moment import Moment
from emostack.processes.encoding.encoding import encoding
from emostack.processes.introspection.IntrospectionContext import IntrospectionContext
from emostack.processes.introspection.constructFormation import constructFormation
from emostack.processes.introspection.introspection import introspection
from emostack.processes.responding.ReplyContext import ReplyContext
from emostack.processes.summarising.summarising import summarising
from emostack.runtime.ActiveSession import ActiveSession
from emostack.runtime.Conversation import Conversation
from emostack.senses.AttentionAndMemory import AttentionAndMemory
from emostack.senses.Hearing import Hearing
from emostack.senses.MemorySearch import MemorySearch
from emostack.senses.Senses import Senses
from emostack.stimulus.Stimulus import Stimulus
from emostack.stimulus.inside import BodySignal, OwnThought


class Run:
    """What one run of the process works with: the being as it is read now, its memory and the processes, and what came to
    mind in this run."""

    def __init__(self, stream):
        engine, parameters = stream.engine, stream.parameters
        self.being = engine.being(stream.name)
        mind = engine.assemblyFor(self.being)
        self.hippocampus, self.slot, self.words, self.fading, self.rumination = mind.hippocampus, mind.slot, mind.words, mind.fadingLaw, mind.rumination
        self.reconsolidation = mind.reconsolidation
        self.recall = mind.recall()
        self.days = mind.lastDays()
        self.appraisal = appraisal(engine.processor)
        self.encoding = encoding(mind.hippocampus, engine.embedder)
        self.summarising = summarising(engine.processor, parameters["summaryThreadCap"])
        held = engine.repositories["dispositions"]
        self.selection = dispositionSelection(engine.processor, held, parameters["dispositionsBase"], parameters["dispositionsMax"])
        self.learning = dispositionLearning(engine.processor, held, engine.time, parameters["dispositionsBase"])
        self.introspection = introspection(engine.processor, mind.actions)
        self.formation = constructFormation(mind.hippocampus, engine.embedder, constructFactory(), engine.time,
                                            parameters["constructDuplicate"], parameters["constructReinforcement"])
        self.carried = carriedLines(mind.hippocampus)
        self.eventWords = eventWords()
        self.probeWords = Senses.words()
        self.slot.load(engine.time.now())
        self.recent = self.hippocampus.mostRecentlyFelt(parameters["recentCount"], livedOnly=True)
        self.associations = Associations()
        self.searches = []
        self.dispositions = []
        self.person = ""
        self.turned = None     # what the attention turned to in this run: (in words, what came back with it)


class stream:
    """The main thread of a being (Eliza, 19.12.2026). The being is held in it as a whole: its here and now, what it feels,
    its one attention, the thoughts it holds, what it wants.

    At rest nothing runs: the being only holds what it has. A stimulus starts one run of the process, from outside (the
    world) or from inside (its body, or what its own last act brought), and the process is always the same one, whatever
    the stimulus is:

        it reaches the being      the here and now changes
        against what it wants     has what it wanted come, or does this go against it: the body gives the raw signal
        to mind                   what it brings to mind
        feeling                   what the being makes of it
        the choice of a want      which of the things it wants it goes after now
        the decision              what it does now; the reactions are the options of one decision
        the act                   a thought, words, reaching into memory or the world, or nothing
        the trace                 what it wanted of the act is kept open; what was lived is kept in memory

    Then the process stops until the next stimulus. What is special to a kind of stimulus is in its class."""

    minGain = 0.5            # a thought the being itself rates below this brought little
    habituationStep = 0.7    # each alike thought of the last hours leaves this much of the pull to think on
    foundFor = 300           # seconds: so long what was looked up in the world stays before the being
    turnGain = float(os.environ.get("PRESENT_TURN", "0.5"))
    RANK = {"faint": 0, "clear": 1, "strong": 2, "overwhelming": 3}
    INNER = ("think_about_it", "search_memory", "search_web")   # acts of its own, inside: each ends in a thought
    TURN_KINDS = {"world": "something out in the world she is curious about.", "story": "a story of her own that she makes up."}

    webSearch = None   # callable(query) -> [text]; None: the being cannot look into the world
    onThought = None   # callable(record, step, now): the host is told of each thought
    onMoment = None    # callable(record, word, at): the host is told of the being's own word for a moment

    def __init__(self, engine, name, asleep=False):
        self.engine, self.name = engine, name
        self.time, self.parameters = engine.time, engine.parameters
        self.lock = threading.RLock()
        self.inbox = []          # what the senses brought and the being has not taken yet
        self.echo = []           # what its own last act brought
        self.waiting = []        # what reached it and still waits for an answer
        self.beside = {}         # who is beside it: person -> since when, and when they last spoke
        self.who = ""            # the one who last spoke or came in and is still here
        self.heardLast = ""
        self.asleep = asleep
        self.attention = None    # its one attention: the line of what it is aware of, and what has left view
        self.restUntil = 0.0     # the rhythm of the body: a signal that stays reaches the being again after a rest
        self.given = {}          # how strong each signal of the body was when it last reached the being
        self.chain = 0           # acts of its own in a row
        self.previous = None     # the last thought of the chain: (text, conclusion)
        self.justTurned = False
        self.found = None        # (query, [found], when): what it last looked up in the world
        self.decided = False
        self.say = lambda words, to: None        # the host lets the words out
        self.tell = lambda kind, **data: None    # the host is told what has just happened
        self.rest = lambda: 60.0                 # the host gives the length of a rest, in seconds
        self.night = lambda: None                # the host runs the night
        self.onNear = lambda person, there: None

    # ---- what reaches the being ----

    def sense(self, stimulus):
        """The senses bring a stimulus from the world. It waits until the being takes it."""
        with self.lock:
            self.inbox.append(stimulus)

    def turn(self):
        """Has anything reached the being? If nothing has, nothing runs. Returns whether the process ran."""
        with self.lock:
            world, self.inbox = self.inbox, []
        if self.asleep and not world:
            return False
        arrived, self.echo = world + self.echo, []
        if not arrived and not self._bodyDue():
            return False
        try:
            return self._run(arrived)
        except Exception:
            # what came from outside is not lost when a run breaks: it waits to be taken again, twice at most
            again = [] if self.decided else [s for s in arrived if s.source == Stimulus.OUTSIDE and getattr(s, "retried", 0) < 2]
            for s in again:
                s.retried = getattr(s, "retried", 0) + 1
            self.waiting = [s for s in self.waiting if s not in again]
            with self.lock:
                self.inbox = again + self.inbox
            raise

    def _bodyDue(self):
        """The body starts a run when one of its signals is new or has grown stronger, and when a signal that stays has rested."""
        levels = self.body.levels()
        self.given = {key: level for key, level in self.given.items() if key in levels}
        grown = any(key not in self.given or self.RANK[level] > self.RANK[self.given[key]] for key, level in levels.items())
        return bool(levels) and (grown or self.time.now() >= self.restUntil)

    def _bodySignals(self):
        now = self.time.now()
        return [BodySignal(now, key, level, valence, intensity, feeling, happened)
                for valence, intensity, feeling, happened, key, level in self.body.signals()]

    # ---- the process ----

    def _run(self, arrived):
        """One run of the process, the same for whatever started it."""
        started = self.time.now()
        self.decided = False   # until the being has decided, a run that breaks has not reacted to anything
        run = Run(self)
        name = run.being.name
        if self.attention is None:
            self.attention = self._freshAttention(run.being)
        for s in arrived:
            s.reach(self)
        if any(s.source == Stimulus.OUTSIDE for s in arrived):
            self.chain, self.previous = 0, None   # what comes from outside breaks the chain of its own acts
        run.person = self._person(arrived)
        steer = 0.0
        try:
            for s in arrived:
                s.signal = s.signal or self._againstWants(name, s)
            for s in arrived:
                self._toMind(run, s)
            steer = max((s.steer for s in arrived), key=abs, default=0.0)
            if steer:
                self.engine.processor.setSteer(steer)
            felt = []
            for s in arrived:
                self._feel(run, s, self.waiting + felt)
                felt.append(s)
            body = self._bodySignals()   # after the judgement: what has just come of a want is felt in the same run
            starters = arrived or body
            if not starters:
                self.restUntil = self.time.now() + float(self.rest())
                return False
            self.waiting += [s for s in arrived if s.awaits]
            stimuli = self.waiting + [s for s in arrived if not s.awaits] + body
            lines = [line for s in stimuli for line in s.lines(name)]
            hearing = next((s.hearing for s in reversed(arrived) if s.hearing), None)
            context = self._present(run, [s for s in stimuli if s.leavesMoment], hearing)[0]
            text = context.render()
            chosen = self._chooseWant(name, text, lines, starters[0].after)
            if chosen is not None:
                lines.append(("chosen", Stimulus.words.fill("chosen", BEING=name, WANT=chosen.text).rstrip("\n")))
            fromOutside = any(s.source == Stimulus.OUTSIDE for s in arrived)
            if not fromOutside and not self.waiting and self._attentionTurns(run, name, text, lines, starters, chosen):
                reaction = "think_about_it"
            else:
                reaction = self._decide(name, text, lines, starters, debias=not fromOutside)
            self.decided = True
            if body:
                self.body.came()
                self.given.update({s.key: s.level for s in body})
            said = self.ACTS[reaction](self, run, reaction, context, text, lines, starters, chosen)
            self._close(run, arrived, reaction, said)
        finally:
            if steer:
                self.engine.processor.setSteer(0.0)
        for s in arrived:
            s.done(self)
        self.restUntil = self.time.now() + float(self.rest())
        self.tell("run", after=starters[0].after, stimuli=len(starters), reaction=reaction, seconds=round(self.time.now() - started, 2))
        return True

    def _againstWants(self, name, s):
        """What has reached the being is set against what it wants. When it goes against a want, the body gives the raw
        signal of this moment; when a want has come of it, the body gives that too, as a signal of its own."""
        came = s.against(name)
        if not came:
            return None
        try:
            return self.body.arrived(name, came, new=s.brings, channel=s.source)
        except Exception as error:
            self.tell("error", what="against wants: " + repr(error)[:160])
            return None

    def _toMind(self, run, s):
        """What the stimulus brings to mind: by its words when it has words, by its person when it only has a person; and
        what the being has learned about moments of this kind with this person."""
        ids = self.attention.focus.ids()
        cue = s.cue()
        if s.person:
            if on("dispvec"):
                s.steer = self._recognise(run, s)
            else:
                s.dispositions = self._applicable(run, s)
                run.dispositions = list({d.rule: d for d in run.dispositions + s.dispositions}.values())
        if cue:
            recalled = run.recall.involuntary(cue, s.person, ids)
            s.associations = list(recalled.records)
            run.associations.add(recalled.records)
            if s.person:
                self._probe(run, s, cue, recalled)
        elif s.person:
            s.associations = list(run.recall.aboutPerson(s.person, self.parameters["arrivalAssociations"]))
            run.associations.add(s.associations)

    def _feel(self, run, s, shown):
        """What the being makes of the stimulus. A signal of the body arrives already felt; everything else is felt here, and
        when the body has given the raw signal of the moment, the number is the body's and the words are the being's."""
        if s.feeling is None:
            context, state, entries, here = self._present(run, [x for x in shown if x.leavesMoment], s.hearing, s.person or run.person)
            ids = run.associations.ids()
            counts = here.senses.attentionAndMemory
            senses = Senses(here.senses.hearing, AttentionAndMemory(counts.stateCount, counts.associationCount, counts.memoryCount,
                                                                    counts.searches, stateWithheld=True))
            moment = AppraisalContext(HereAndNow(here.now, here.beingName, here.person, here.otherSessions, senses),
                                      [record for record in state if record.id in ids], entries, self.time, run.words, run.fading,
                                      run.rumination, s.felt(), summary=self.attention.focus.summary)
            moment.layout, moment.body = s.layout, s.signal
            if on("streams"):   # streams: the inner stream judges the moment: the state and the thoughts are shown, the record of what was said is not
                moment.hereAndNow, moment.state, moment.held, moment.stream = here, state, list(self._slotBlock(run) or []), "inner"
            s.feeling = run.appraisal.appraise(moment)
            if s.feeling is not None and s.signal:
                s.feeling.valence, s.feeling.intensity = -s.signal["intensity"], s.signal["raw"]   # the temperament bends them where every feeling is bent
                self.tell("feeling", what=s.feeling.feeling, about="against: You wanted: " + str(s.signal["want"])[:160],
                          valence=round(float(s.signal["valence"]), 3), intensity=round(float(s.signal["intensity"]), 2))
        if s.feeling is not None and s.leavesMoment:
            self.tell("perceives", what=s.told(run.being.name), feeling=s.feeling.feeling, valence=round(float(s.feeling.valence), 2),
                      intensity=round(float(s.feeling.intensity), 2), waiting=len(self.waiting) + int(s.awaits))

    def _chooseWant(self, name, text, lines, after):
        """Which of the things it wants the being goes after now is its own choice, made as every decision is: the model's
        spread over the whole list, with letting them all be, and the harness draws. What it then does is done for that want."""
        self.body.chosen = None
        wants = list(self.body.open)
        if on("nowantchoice") or not wants:
            return None
        try:
            shares = self.deciding.turnsToWant(name, text, lines, [h.text for h in wants], system=self.deciding.followSystem,
                                               ask="Which does she go after?")
        except Exception:
            shares = None
        if not shares or sum(max(share, 0.0) for share in shares) <= 0:
            return None
        pick = random.choices(range(len(shares)), weights=[max(share, 0.0) for share in shares])[0]
        chosen = wants[pick] if pick < len(wants) else None
        self.deciding._record("decisionFollow", "", "", json.dumps({
            "after": after, "wants": [h.text for h in wants], "weights": [round(h.weight, 2) for h in wants],
            "spread": [round(share, 4) for share in shares], "chose": chosen.text if chosen is not None else ""}, ensure_ascii=False))
        self.body.chosen = chosen
        return chosen

    def _decide(self, name, text, lines, starters, debias):
        """The one step of deciding. The options are what the being can do now. The model only gives its spread over them; the
        rest is arithmetic of the harness, the same after everything: the model's lean, what repeating has worn, the temperament."""
        options = ["do_not_react", "think_about_it", "search_memory"] + (["search_web"] if self.webSearch is not None else []) + ["say_aloud"]
        if self.waiting:
            options.append("reply")
        info = {"after": starters[0].after, "closed": ""}
        if self.chain > self.parameters["reflectionMaxSteps"]:   # so many acts of its own in a row: the next one is not one more
            options = [o for o in options if o not in self.INNER]
            info["closed"] = "maxSteps"
        damp = dict(self.body.damp())
        for s in starters:
            info.update(s.info())
            for reaction, factor in s.wear().items():
                damp[reaction] = damp.get(reaction, 1.0) * factor
        for option in options:   # answering is words said, as saying aloud is: what has worn one has worn the other
            kind = self.body._kind(option)
            if kind != option and kind in damp:
                damp[option] = min(damp.get(option, 1.0), damp[kind])
        lately = max((s.alikeLately for s in starters), default=0)
        made = self.deciding.decide(name, text, lines, options, self.habituationStep ** lately, dict(info, alikeLately=lately),
                                    debias=debias, damp=damp)
        return made.reaction

    def _close(self, run, arrived, reaction, said):
        """What has been reacted to is kept: one moment of what happened, under the strongest feeling it brought, with the
        being's own words when it spoke. What still waits for an answer stays open until the being answers, lets it pass,
        or the one who waited is gone."""
        closing = [s for s in arrived if not s.awaits and s.leavesMoment]
        if reaction not in self.INNER:
            closing, self.waiting = self.waiting + closing, []
        else:
            gone = [s for s in self.waiting if s.person not in self.beside]
            closing, self.waiting = gone + closing, [s for s in self.waiting if s.person in self.beside]
        felt = sorted((s for s in closing if s.feeling is not None), key=lambda s: s.at)
        if felt:
            name = run.being.name
            strongest = max(felt, key=lambda s: s.feeling.intensity)
            event = " ".join(s.event(run.eventWords, name) for s in felt)
            if said:
                event = run.eventWords.replied(event, name, said)
            valence, intensity = run.being.temperament.apply(strongest.feeling.valence, strongest.feeling.intensity)
            moment = Moment(strongest.person, event, "", strongest.feeling.feeling, strongest.feeling.conclusion, valence, intensity, self.time.now())
            moment.words = [word for word in (getattr(s.feeling, "ownWord", "") for s in felt) if word]
            self._keep(run, moment)
        self._evoke(run)
        self._fold(run)

    # ---- the acts ----

    def _nothing(self, run, reaction, context, text, lines, starters, chosen):
        self.chain = 0
        return ""

    def _speak(self, run, reaction, context, text, lines, starters, chosen):
        """The being says something aloud: an answer to the one who waits, or words of its own. The same words once more are
        not said: the being sees that it was about to say them again and writes once more; if they are the same again,
        nothing is said."""
        name = run.being.name
        self.chain = 0
        context.chosen = chosen.text if chosen is not None else ""
        told = lines + self.body.spoken()
        words = self._written(run, name, reaction, context, told)
        if words and self.body.done(words, "reply"):
            self.body.catch("reply", words)
            context.caught = self.body.caught[-1]["event"]
            again = self._written(run, name, reaction, context, told)
            if not again or self.body.done(again, "reply"):
                self.tell("caughtRepeat", text=again or words, to=run.person)
                return ""
            words = again
        if not words:
            return ""
        self.say(words, run.person)
        around = (f"hearing: {', '.join(self.beside)} is here with you" if self.beside else "hearing: nobody is here with you") + \
                 (f'\nThe words last said to you: "{self.heardLast}"' if self.beside and self.heardLast else "")
        try:
            self.body.intend(name, around, reaction, words)   # every act carries what the being wanted of it
        except Exception as error:
            self.tell("error", what="intention: " + repr(error)[:160])
        self.body.ease(self.body.actEases)   # its own voice eases the stillness
        return words

    def _written(self, run, name, reaction, context, told):
        text = context.render()
        if on("streams"):   # streams (Eliza, 18.12.2026): before the words, what the being thinks of it, wants and will do; the words are written from that
            made = self.deciding.aim(name, text, told, context.chosen)
            if made:
                system, user = made.pop("_system"), made.pop("_user")
                made["pulled"] = self._reach(run, made.get("recall", ""))
                self.deciding._record("aim", system, user, json.dumps(made, ensure_ascii=False))
                context.stream, context.aim, context.pulled = "reply", made, list(made["pulled"])
                text, told = context.render(), []
        return self.deciding.write(name, text, told, reaction, self.heardLast if self.beside else "")

    def _thinkOn(self, run, reaction, context, text, lines, starters, chosen):
        name = run.being.name
        if run.turned is None:   # a thought on what the attention has just turned to is not thinking on
            self.body.intend(name, self.deciding.small(text), reaction, starters[0].about(name))
        self._think(run)
        return ""

    def _reachMemory(self, run, reaction, context, text, lines, starters, chosen):
        query = self._query(run, reaction, text, lines)
        if query:
            recalled = run.hippocampus.withEpisodes(run.recall.plain(query), self.parameters["episodesPerFeeling"])
            self._think(run, recalled=recalled, direction=query)
        return ""

    def _reachWorld(self, run, reaction, context, text, lines, starters, chosen):
        query = self._query(run, reaction, text, lines)
        if query:
            try:
                found = list(self.webSearch(query))
            except Exception:
                found = []
            if found or self.foundLately() is None:   # a look that brought nothing does not wipe what was found
                self.found = (query, found, self.time.now())
            self._think(run, web=(query, found), direction=query)
        return ""

    def _query(self, run, reaction, text, lines):
        """What the being looks for, in its own words, written on the narrow view as what it wants of an act is."""
        name, small = run.being.name, self.deciding.small(text)
        query = self.deciding.write(name, small, lines, reaction)
        if not query:
            self.chain = 0
            return ""
        self.body.done(query, reaction)   # looking for the same thing once more wears its pull; it is not held back
        self.body.intend(name, small, reaction, query)
        self.body.ease(self.body.actEases)
        return query

    ACTS = {"do_not_react": _nothing, "say_aloud": _speak, "reply": _speak, "think_about_it": _thinkOn,
            "search_memory": _reachMemory, "search_web": _reachWorld}

    def _think(self, run, recalled=None, web=None, direction=""):
        """One thought. It is kept, and it reaches the being as everything else does: the next run starts from it."""
        now, name, being = self.time.now(), run.being.name, run.being
        turnedTo = None
        if run.turned is not None:
            turnedTo, recalled = run.turned
        present = self._present(run, [])[0].render()
        waiting = [(s.person, s.felt(), s.feeling.feeling if s.feeling is not None else "") for s in self.waiting]
        context = IntrospectionContext(name, now, [], self.time, run.words, person=run.person or None,
                                       previous=self.previous if self.chain and turnedTo is None else None, direction=direction,
                                       recalled=recalled, waiting=waiting, web=web, canSearchWeb=self.webSearch is not None,
                                       present=present, form="thought", wants=self.body.wants())
        if turnedTo is not None:
            context.turnedNow, context.turnedTo = True, turnedTo
        step = run.introspection.reflect(context, being.temperament)
        if step is None:
            self.chain = 0
            return
        thought, recurred = run.formation.keepThought(being.id, step)
        if recurred:
            run.reconsolidation.restore(thought, step.intensity)
        elif step.reinforcesId:
            target = run.hippocampus.record(step.reinforcesId)
            if target is not None and target.sameSign(step.valence):
                run.reconsolidation.restore(target, step.intensity)
        run.slot.activate(thought, now)
        if type(self).onThought is not None:
            type(self).onThought(thought, step, now)
        follows = getattr(step, "follows", None)
        if follows is not None:   # what the thought made the being believe, decide, want or dream of
            construct = run.formation.keepConstruct(being.id, follows.kind, follows.text, step)
            run.slot.activate(construct, now)
            self.tell("construct", what=construct.statement(), fromThought=True)
            if follows.kind == "goal":   # a goal of its own is a want the being carries from now on
                self.body.want(name, follows.text, weight=self.body.feltNow() if self.body.feltNow is not None else 0.5)
        highest, lately = getattr(run.formation, "lastSimilar", (0.0, 0))
        novelty = getattr(run.formation, "lastNovelty", None)
        if novelty is not None and not recurred:
            if novelty >= 0.25:
                self.body.reward(step.thought, novelty)   # a thought unlike the recent ones is pleasant in itself
            self.body.ease(1.0 - self.body.thoughtEases * novelty)   # the newer the thought, the more of the stillness it takes away
        if recurred:
            self.tell("chainStopped", why="this thought repeated an earlier one (likeness of at least 0.90)")
        self.chain += 1
        self.justTurned = turnedTo is not None
        self.previous = (thought.text, thought.conclusion)
        self.echo.append(OwnThought(now, step, thought, recurred, max(lately, 1 if recurred else 0), self.minGain, follows, highest))

    def _attentionTurns(self, run, name, text, lines, starters, chosen):
        """Whether the attention leaves what it is on is asked on its own (one token on the small view), and the harness does
        the arithmetic: thoughts alike lately hold the attention less. When it turns, what it turns to is a concrete thing the
        being has: something it lived that is not on its mind, something it wants, or a kind of thing with no content yet."""
        if self.justTurned or self.chain > self.parameters["reflectionMaxSteps"]:
            self.justTurned = False   # a thought on a new thread gets its own decision before the attention may turn again
            return False
        lately = max((s.alikeLately for s in starters), default=0)
        small = self.deciding.small(text)
        share = self.deciding.turns(name, small, lines)
        leave, stay = share * self.turnGain, (1.0 - share) * (self.habituationStep ** lately)
        chance = leave / (leave + stay) if leave + stay else 0.0
        info = {"share": round(share, 3), "alikeLately": lately, "chance": round(chance, 3), "turned": random.random() < chance}
        if not info["turned"]:
            self.deciding.turned(info)
            return False
        recent = {record.id for record in run.hippocampus.mostRecentlyFelt(8)}
        lived = [record for record in run.hippocampus.all() if record.id not in recent and (record.conclusion or record.feeling)]
        wants = [want for want, _ in self.body.wants()]
        kinds, things = dict(self.TURN_KINDS), {}
        if lived:
            things["memory"] = self._farthest(run, lived)
            kinds["memory"] = "something she lived earlier that is not on her mind now."
        if wants:
            things["want"] = chosen.text if chosen is not None else random.choice(wants)   # the want it has just chosen, when it chose one
            kinds["want"] = "something she would like to come about."
        spread = self.deciding.turnsTo(name, small, list(kinds.items()))
        used = self.body.__dict__.setdefault("turnedLately", [])
        pull = {kind: spread[kind] * self.habituationStep ** used[-4:].count(kind) for kind in kinds}   # a kind taken lately pulls less
        if used and len(pull) > 1:
            pull[used[-1]] = 0.0   # the attention does not turn twice in a row to the same kind of thing
        kind = random.choices(list(pull), weights=[pull[k] or 1e-6 for k in pull])[0]
        used.append(kind)
        recalled = None
        if kind == "memory":
            recalled = run.hippocampus.withEpisodes([things["memory"]], self.parameters["episodesPerFeeling"])
            to = "something you lived earlier, shown below under what came back to you."
        elif kind == "want":
            to = "something you would like to come about: " + things["want"]
        else:
            to = kinds[kind].replace("she is", "you are").replace("her own that she makes", "your own that you make")
        run.turned = (to, recalled)
        self.body.ease(self.body.actEases)   # an act of its own
        self.deciding.turned(dict(info, to=kind, spread={k: round(v, 3) for k, v in spread.items()},
                                  what=str(getattr(things.get(kind), "conclusion", things.get(kind, "")) or "")[:200]))
        return True

    def _farthest(self, run, lived):
        """What comes back when the attention turns is drawn by how far it lies from what is on the mind now: the farther, the likelier."""
        thoughts = sorted((o for o in run.hippocampus.constructsOfKind("thought") if o.vector), key=lambda o: o.happenedAt)
        now = thoughts[-1].vector if thoughts else None
        able = [r for r in lived if now and r.vector and len(r.vector) == len(now)]
        if not able:
            return random.choice(lived)
        far = [max(1e-6, 1.0 - run.formation._cosine(now, r.vector)) for r in able]
        nearest = min(far)
        return random.choices(able, weights=[f - 0.9 * nearest for f in far])[0]

    # ---- the here and now ----

    def near(self, person, there=True, spoke=False):
        """Someone is beside the being from now on, or no longer."""
        if not person:
            return
        now = self.time.now()
        if there:
            if person not in self.beside:
                self.beside[person] = ActiveSession(self.name, person, person, now)
                self.onNear(person, True)
            if spoke:
                self.beside[person].lastTurnAt = now
                self.beside[person].turnCount += 1
            self.who = person
        elif person in self.beside:
            del self.beside[person]
            self.onNear(person, False)
            if self.who == person:
                self.who = next(iter(self.beside), "")

    def meetingEnded(self, person):
        """What runs on a whole meeting, once the one who was here is gone: what the being learns about moments of this kind
        with this person, and, when nobody is left beside it, the meeting is folded into today and leaves its attention."""
        run = Run(self)
        run.person = person
        run.associations.add(run.recall.aboutPerson(person, self.parameters["arrivalAssociations"]))
        closing = self._present(run, [], Hearing.DEPARTURE, person)[0].render()
        focus = self.attention.focus
        moments = [entry.record for entry in focus.moments(person)
                   if any(run.eventWords.isSaid(episode.asItHappened) for episode in entry.record.episodes or [])]
        if len(moments) >= 2:
            peak = max(moments, key=lambda record: abs(record.valence))
            run.learning.person = str(person)
            strength = peak.valence or 0.1
            if on("dispvec") and on("rawweight"):   # the feeling tied to what was heard itself, before the temperament bends it
                strength = max((run.being.temperament.unbentValence(record.valence) for record in moments), key=abs) or 0.1
            run.learning.learn(run.being, closing, run.carried.text(), strength)
        if not self.beside:
            run.days.conversationEnded(focus)
            self.attention = self._freshAttention(run.being)

    def fellAsleep(self):
        self.asleep, self.echo, self.waiting, self.chain, self.previous = True, [], [], 0, None
        self.night()

    def foundLately(self):
        """(query, [found]) from the last look into the world, while it is fresh."""
        return self.found[:2] if self.found and self.time.now() - self.found[2] <= self.foundFor else None

    @property
    def body(self):
        """The body of the being as the harness keeps it: what it wants, and the clock by which stillness and what has not come are felt."""
        return self.engine._intentions()

    @property
    def deciding(self):
        return self.engine._deciding()

    def _freshAttention(self, being):
        return Conversation(being, "", self.time.now(), self.parameters["focusSize"], self.parameters["focusCap"])

    def _person(self, arrived):
        """Who the being is with in this run: the one the stimulus comes from, else the one who last spoke or came in."""
        return next((s.person for s in reversed(arrived) if s.person), self.who if self.who in self.beside else next(iter(self.beside), ""))

    # ---- the present as the being has it ----

    def _present(self, run, shown, hearing=None, person=None):
        """The present of the being for one call: what it feels, the line of its attention with what has just reached it and
        is not kept yet, and the here and now. Every call of a run reads the present through here."""
        now = self.time.now()
        person = run.person if person is None else person
        state, entries = self._compose(run)
        senses = Senses(Hearing(hearing or (Hearing.QUIET if person else Hearing.QUIET_ALONE), person),
                        AttentionAndMemory(len(state), len(run.associations), run.hippocampus.size(), run.searches))
        here = HereAndNow(now, run.being.name, person, [session for other, session in self.beside.items() if other != person], senses)
        entries = entries + [self._entry(run, s, now) for s in shown if s.feeling is not None]
        context = ReplyContext(ReplyContext.WORDS, here, state, entries, self.time, run.words, run.fading, run.rumination,
                               held=self._slotBlock(run), summary=self.attention.focus.summary,
                               dispositions=[disposition.rule for disposition in run.dispositions], lastDays=run.days.current())
        context.stream = "inner" if on("streams") else None
        return context, state, entries, here

    def _entry(self, run, s, now):
        """What has reached the being and is not kept yet, as an entry of the line of its attention: what happened, under the
        feeling it brought."""
        valence, intensity = run.being.temperament.apply(s.feeling.valence, s.feeling.intensity)
        record = EmoThought(EmoThought.newId(), run.being.id, Author.person(s.person), s.feeling.feeling, s.feeling.conclusion,
                            valence, Strength(intensity, now), now)
        record.episodes = [Episode(Episode.newId(), run.being.id, record.id, s.person, s.event(run.eventWords, run.being.name), now)]
        return FocusEntry(record, FocusEntry.THIS_CONVERSATION, now)

    def _compose(self, run):
        """The state from the recent records and the strongest associations, and the line of attention. A felt record the
        being brought from elsewhere enters the line when it enters the state. What came to mind in this run stands at the
        end of the line. The being's own constructs are not felt: bringing one to mind puts it among the thoughts it holds."""
        now, parameters = self.time.now(), self.parameters
        felt = []
        for record in run.associations.records():
            if record.isConstruct():
                run.slot.activate(record, now)
            else:
                felt.append(record)
        state, _ = State.compose(run.recent, felt, now, run.fading, parameters["stateMassBudget"])
        run.hippocampus.withEpisodes(state.entries, parameters["episodesPerFeeling"], reload=True)
        focus = self.attention.focus
        came = {record.id for record in felt}
        for record in state.entries:
            if record.id not in came:
                focus.pushCarried(record, now)
        current = [FocusEntry(record, FocusEntry.EVOKED_FROM_BEFORE, now)
                   for record in run.hippocampus.withEpisodes(felt, parameters["episodesPerFeeling"])]
        held = run.slot.heldSince() if parameters["heldThoughtsInLine"] else []
        return state, focus.line(current, held)

    def _slotBlock(self, run):
        """The held thoughts as their own block, when they are not placed in the line."""
        return [] if self.parameters["heldThoughtsInLine"] else run.slot.held()

    def _probe(self, run, s, cue, recalled):
        """The harness's own reaching into memory for what the words ask about: a person the being does not know, a moment,
        its own dreams, beliefs, decisions or wants."""
        person, ids = s.person, self.attention.focus.ids()
        probes = []
        if not run.recall.knowsPerson(person, ids):
            query = run.probeWords.fill("probeUnknownPerson", PERSON=person)
            probes.append((query, lambda: run.recall.deliberate(query, person, ids), False))
        if recalled.asksForOwn:
            kind = recalled.asksForOwn
            probes.append((run.probeWords.text("probe" + kind[0].upper() + kind[1:]), lambda: run.recall.ownOfKind(kind), False))
        if recalled.asksForMemory:
            probes.append((run.probeWords.fill("probeMoment", WORDS=cue[:70]), lambda: run.recall.deliberate(cue, person, ids), True))
        for query, search, moment in probes:
            records = search()
            events = [record for record in records if not record.isConstruct() or record.hitEpisode] if moment else records
            search = MemorySearch(query, len(events), len(records) - len(events)) if moment else MemorySearch(query, len(records))
            run.searches.append(search)
            s.searches.append(search)
            s.associations += list(records)
            run.associations.add(records)

    def _situation(self, run, s):
        """The last words said with this person, and what has just happened: what a learned disposition is set against."""
        moments = [entry for entry in self.attention.focus.moments(s.person)
                   if any(run.eventWords.isSaid(episode.asItHappened) for episode in entry.record.episodes or [])]
        lines = [episode.text(Rendering.AS_IT_HAPPENED) for entry in moments[-2:] for episode in entry.record.episodes or []]
        return Situation("\n".join(lines + [s.event(run.eventWords, run.being.name)]).strip())

    def _applicable(self, run, s):
        if not run.selection.hasAny(run.being):
            return []
        return run.selection.select(run.being, self._situation(run, s), run.carried.text())

    def _recognise(self, run, s):
        """dispvec: how strongly what the being has learned pulls now, as a number for the processor. A held disposition fits
        when it was made with this person, or when the model takes this moment for a beginning of its kind. Of those that
        fit, the one that pulls hardest gives the number. Nothing of it is shown to the being."""
        being, selection = run.being, run.selection
        if not selection.hasAny(being):
            return 0.0
        held = [d for d in selection.repository.strongestFirst(being.id, selection.base) if d.isActive() and " :: " in d.rule][:6]
        if not held:
            return 0.0
        situation = self._situation(run, s)
        best, seen = None, []
        for d in held:
            who, kind = d.rule.split(" :: ", 1)
            sure = 1.0 if who == str(s.person) else selection.recognise(being, kind, situation)
            seen.append({"with": who, "kind": kind, "weight": round(d.weight, 3), "fit": round(sure, 3)})
            if sure > 0.5 and (best is None or being.temperament.pull(d.weight) > being.temperament.pull(best.weight)):
                best = d
        steer = round(best.weight * float(os.environ.get("PRESENT_DISPVEC_GAIN", "0.35")), 3) if best is not None else 0.0
        call = {"purpose": "dispositionRecognition", "system": "", "user": situation.text, "temperature": 0, "responseFormat": None,
                "answer": json.dumps({"scale": steer, "held": seen}, ensure_ascii=False), "at": self.time.now()}
        for recorder in list(selection.processor.recorders):
            recorder(call)
        return steer

    def _reach(self, run, cue):
        """streams: of what was said in this meeting, the one thing nearest in meaning to what the being reached for, as it was said."""
        if not str(cue).strip():
            return []
        said = [episode.text(Rendering.AS_IT_HAPPENED) for entry in self.attention.focus.moments(run.person)
                for episode in (entry.record.episodes or [])]
        said = [text for text in said if text]
        if not said:
            return []
        try:
            embed = self.engine.embedder.embed
            q = embed(cue)

            def likeness(text):
                v = embed(text)
                return sum(a * b for a, b in zip(q, v)) / ((math.sqrt(sum(a * a for a in q)) * math.sqrt(sum(b * b for b in v))) or 1.0)
            return [max(said, key=likeness)]
        except Exception:
            return []

    # ---- the trace in memory ----

    def _keep(self, run, moment):
        encoded = run.encoding.encode(run.being.id, moment, self.attention.livingRecordId, run.associations.records())
        if encoded.restores is not None:
            run.reconsolidation.restore(encoded.restores, moment.intensity)
        if encoded.isNew:
            self.attention.livingRecordId = encoded.record.id
        if type(self).onMoment is not None:
            for word in getattr(moment, "words", []):
                type(self).onMoment(encoded.record, word, moment.at)
        record = EmoThought(encoded.record.id, run.being.id, Author.person(moment.person), moment.feeling, moment.conclusion,
                            moment.valence, Strength(moment.intensity, moment.at), moment.at)
        record.episodes = [encoded.episode]
        self.attention.focus.pushMoment(record, moment.at)

    def _evoke(self, run):
        """What came to mind enters the line of attention after the moment that evoked it."""
        now = self.time.now()
        for record in run.associations.records():
            if record.isConstruct():
                run.slot.activate(record, now)
                continue
            run.hippocampus.withEpisodes([record], self.parameters["episodesPerFeeling"])
            self.attention.focus.pushEvoked(record, now)

    def _fold(self, run):
        """What leaves view is folded into the summary, what was brought in from before apart from what was lived here. If a
        call fails, its entries stay in view."""
        focus = self.attention.focus
        leaving = focus.overflow()
        for entries, before in (([entry for entry in leaving if entry.isCarried()], True), ([entry for entry in leaving if not entry.isCarried()], False)):
            if not entries:
                continue
            text = run.summarising.fold(run.being.name, focus.summary.before if before else focus.summary.during, entries, before=before)
            if text is not None:
                if before:
                    focus.summary.before = text
                else:
                    focus.summary.during = text
                focus.fold(entries)
