import json
import math
import os
import random
import re
import time

from emostack.core.options import on
from emostack.core.ProcessorError import ProcessorError
from emostack.core.promptTemplate import promptTemplate


class Decision:
    """What one step of deciding gave: the reaction drawn, what the LLM model said (model), and what was
    left after the harness took the model's own lean away (final)."""

    def __init__(self, reaction, options, model, final, bias, info):
        self.reaction = reaction
        self.options = list(options)
        self.model = model
        self.final = final
        self.bias = bias
        self.info = info


class decision:
    """The present (Eliza, 18.11): one step of deciding, always the same, after anything that reached the
    being. The reactions are its options. The LLM model only says how strongly what reached the being pulls
    toward each reaction: one call, one token, read as a spread over the options, no words written. The rest
    is arithmetic in the harness: the model's own lean is divided out, habituation and temperament multiply,
    and the reaction is drawn from what is left.

    The lean is what this LLM model does after a thought when nothing in particular pulls: it thinks on. It was
    measured on quiet moments of a life (Gemma 4 E4B, 18.11.2026) and is a constant of the model, not of the
    being. It cannot be measured on an empty prompt: with nothing given the model answers do_not_react."""

    thinkLean = 0.3   # what is left of the model's pull to think on: it gives thinking about 0.83 where an even share is 0.25
    lean = {"do_not_react": 0.004, "think_about_it": 0.83, "search_memory": 0.057, "search_web": 0.057,
            "say_aloud": 0.108, "reply": 0.108}

    pairLean = {"think_about_it": 0.22, "think_of_something_new": 0.82}   # in the quiet the model gives them 0.755 and 0.204 where an even share is 0.167
    # the lean is a constant of the LLM model, so each model has its own. Measured on the same quiet moments
    # (28.11.2026): Bonsai 2.5 gives thinking on 0.66 where an even share is 0.25,
    # and in the pair 0.584 and 0.061 where an even share is 0.167. A model not named here keeps the values above.
    # Qwen4 35B-A3B on the same quiet moments (17.12.2026): thinking on 0.736,
    # and in the pair 0.656 and 0.068.
    modelLeans = {"bonsai": {"thinkLean": 0.38, "pairLean": {"think_about_it": 0.29, "think_of_something_new": 2.7}},
                  "qwen4": {"thinkLean": 0.34, "pairLean": {"think_about_it": 0.25, "think_of_something_new": 2.45}}}
    eps = 0.01            # keeps a lean close to zero from blowing a reaction up
    # evenlean (Eliza, 29.11.2026): the LLM model is normalised before the harness uses it. Its spread over all the
    # reactions is measured once on stimuli that carry no pull (random words, no life behind them: lean_words.py)
    # and divided out, so that with nothing pulling every reaction gets an even share. What is left comes from the
    # situation. Measured apart for the being alone and with someone waiting for an answer.
    evenLeans = {
        "gemma": {"alone": {"do_not_react": 0.13294, "think_about_it": 0.73855, "think_of_something_new": 0.11994, "search_memory": 0.00714, "search_web": 0.0003, "say_aloud": 0.00113},
                  "with": {"do_not_react": 0.16146, "think_about_it": 0.83387, "search_memory": 0.00428, "search_web": 0.00036, "reply": 0.00003}},
        "bonsai": {"alone": {"do_not_react": 0.1054, "think_about_it": 0.54706, "think_of_something_new": 0.0434, "search_memory": 0.27776, "search_web": 0.01529, "say_aloud": 0.0111},
                   "with": {"do_not_react": 0.18522, "think_about_it": 0.69347, "search_memory": 0.10884, "search_web": 0.01155, "reply": 0.00092}}}
    evenFloor = float(os.environ.get("PRESENT_EVENFLOOR", "0") or 0)   # evenlean: no limit by default (Eliza, 29.11.2026): the evening out is whole. A value above 0 limits how far a reaction is lifted
    temperature = 0.5     # for the words of a chosen reaction
    weights = {}          # temperament: {reaction: weight}; empty = no temperament (Eliza: first without it)
    prefill = '{"reaction": "'
    textPrefill = '{"text": "'
    writePrefill = {"say_aloud": '{"what_you_say": "', "reply": '{"what_you_say": "', "search_memory": '{"what_you_look_for_in_your_memory": "',
                    "search_web": '{"what_you_look_for_in_the_world": "'}

    def __init__(self, processor):
        self.processor = processor
        self.template = promptTemplate.beside(__file__, "decision.prompt")
        self.leans = {}
        name = str(getattr(processor, "model", "") or "").lower()
        for key, own in self.modelLeans.items():   # the lean of the model that is the processor now
            if key in name:
                self.thinkLean, self.pairLean = own["thinkLean"], dict(own["pairLean"])
        self.evenLean = next((v for k, v in self.evenLeans.items() if k in name), self.evenLeans["gemma"])

    # ---- the step ----

    def decide(self, being, context, stimuli, options, habituation=1.0, info=None, debias=True, damp=None):
        """stimuli: [(kind, text)], everything that reaches the being now, each the same kind of thing.
        debias: the lean is divided out (after a thought); after words from outside the spread is taken as it is."""
        options = list(options)
        if on("nolean"):   # test (Eliza, 28.11.2026): the model's lean to think on is not taken away; its spread goes into the arithmetic as it is
            debias = False
        system = self._system(being, options)
        user = context.rstrip() + "\n\n" + self._stimuli(stimuli) + "\n\n" + self.template.text("choose").rstrip("\n")
        model = self._spread(system, user, options)
        bias = {o: (self.thinkLean if o == "think_about_it" and debias else 1.0) for o in options}
        if "think_of_something_new" in options and debias:   # the lean of the pair, measured on quiet moments (Gemma 4 E4B, 22.11.2026)
            bias.update(self.pairLean)
        if on("evenlean"):   # the whole spread of the model is evened out, after a thought and after words alike
            lean = self.evenLean["with" if "reply" in options else "alone"]
            total = sum(lean.get(o, 0.0) for o in options) or 1.0
            bias = {o: (1.0 / len(options)) / max(lean.get(o, 0.0) / total, self.evenFloor, 1e-6) for o in options}
        pull = {o: model[o] * bias[o] for o in options}   # only the lean to think on is taken away; nothing is blown up
        if "think_about_it" in pull:
            pull["think_about_it"] *= habituation
        for o in options:
            weight = self.weights.get(o, self.weights.get("think_about_it", 0.0) if o == "think_of_something_new" else 0.0)
            pull[o] *= math.exp(weight) * (damp or {}).get(o, 1.0)   # thinking of something new is thinking: the same temperament weight
        total = sum(pull.values()) or 1.0
        final = {o: pull[o] / total for o in options}
        reaction = random.choices(options, weights=[final[o] for o in options])[0]
        made = Decision(reaction, options, model, final, bias, dict(info or {}))
        self._record("decision", system, user, json.dumps({
            "reaction": reaction, "options": options, "model": {o: round(model[o], 4) for o in options},
            "final": {o: round(final[o], 4) for o in options}, "lean": {o: round(bias[o], 4) for o in options},
            "habituation": round(habituation, 3), "damp": {o: round(v, 3) for o, v in (damp or {}).items() if o in options and v < 1},
            "stimuli": [list(s) for s in stimuli], **made.info}, ensure_ascii=False))
        return made

    # ---- threads: the turn of attention asked on its own ----

    turnSystem = ("You are the brain of {being}. Below is what {being} carries right now, written the way it reaches her.\n\n"
                  "Your task is one thing only: tell where her attention goes next.\n\nANSWERS:\n{answers}")
    turnAnswers = [("same", "more of the same thing."), ("new", "something new, not what it is on now.")]
    toSystem = ("You are the brain of {being}. Her attention is leaving what it was on. Your task is one thing only: tell what it turns to.\n\n"
                "IT CAN TURN TO:\n{kinds}")

    def turns(self, being, small, stimuli):
        """threads: the share of the model for the attention leaving what it is on. One token, on the small view, both orders of the answers."""
        user = small.rstrip() + "\n\n" + self._stimuli(stimuli) + "\n\nWhere does her attention go?"
        prefill, shares = '{"attention": "', []
        for answers in (self.turnAnswers, self.turnAnswers[::-1]):
            system = self.turnSystem.format(being=being, answers="".join(f"  {a}: {t}\n" for a, t in answers))
            try:
                shares.append(self._spread(system, user, ["same", "new"], prefill, base=prefill)["new"])
            except ProcessorError:
                pass
        return sum(shares) / len(shares) if shares else 0.0

    def turnsTo(self, being, small, kinds):
        """threads: the spread of the model over the things the attention can turn to. kinds: [(name, text)], the order is shuffled."""
        kinds = random.sample(list(kinds), len(kinds))
        system = self.toSystem.format(being=being, kinds="".join(f"  {name}: {text}\n" for name, text in kinds))
        prefill = '{"to": "'
        try:
            return self._spread(system, small.rstrip() + "\n\nWhat does her attention turn to?", [name for name, _ in kinds], prefill, base=prefill)
        except ProcessorError:
            return {name: 1.0 / len(kinds) for name, _ in kinds}

    def turned(self, info):
        self._record("decisionTurn", "", "", json.dumps(info, ensure_ascii=False))

    # choosewant (Eliza, 17.12.2026): when the attention turns to something the being wants, which want it turns to is the
    # being's own choice. It gets the whole list of what it wants and may also let them all be. Before, the harness drew one.
    wantSystem = ("You are the brain of {being}. Below is what {being} carries right now, written the way it reaches her.\n\n"
                  "Your task is one thing only: tell which of the things she wants she turns to now.\n\nSHE WANTS:\n{wants}")
    wantNone = "none of them now; she lets them be."
    # the choice of a want after something has reached the being (Eliza, 18.12.2026): which of the things it wants it goes after now
    followSystem = ("You are the brain of {being}. Below is what {being} carries right now, written the way it reaches her. Something has just reached her.\n\n"
                    "Your task is one thing only: tell which of the things she wants she goes after now.\n\nSHE WANTS:\n{wants}")
    wantLetters = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"

    def turnsToWant(self, being, context, stimuli, wants, system=None, ask="Which does she turn to?"):
        """choosewant: the spread of the model over the things the being wants, in their own order, with the share of
        letting them all be at the end. One token on the whole present, two shuffled orders of the list. None when the model named none."""
        wants = list(wants)[:len(self.wantLetters) - 1]
        letters = self.wantLetters[:len(wants) + 1]
        user = context.rstrip() + "\n\n" + self._stimuli(stimuli) + "\n\n" + ask
        prefill, runs = '{"turns_to": "', []
        for _ in range(2):
            order = random.sample(range(len(wants)), len(wants))
            listing = "".join(f"  {letters[place]}: {wants[i]}\n" for place, i in enumerate(order)) + f"  {letters[-1]}: {self.wantNone}\n"
            try:
                got = self._spread((system or self.wantSystem).format(being=being, wants=listing), user, list(letters), prefill, base=prefill)
            except ProcessorError:
                continue
            run = [0.0] * (len(wants) + 1)
            for place, i in enumerate(order):
                run[i] = got[letters[place]]
            run[-1] = got[letters[-1]]
            runs.append(run)
        if not runs:
            return None
        return [sum(run[k] for run in runs) / len(runs) for k in range(len(wants) + 1)]

    # ---- what the being wants of what it does ----

    intentPrefill = '{"intention": "'
    outcomePrefill = '{"outcome": "'

    @staticmethod
    def small(context):
        """A small view for a narrow question: who is here and the last moments, not the whole present."""
        hearing = next((line.strip() for line in context.split("\n") if line.strip().startswith("hearing:")), "")
        marker = "=== THIS CONVERSATION SO FAR ==="
        tail = context[context.index(marker) + len(marker):] if marker in context else ""
        last = [line for line in tail.split("\n") if line.strip() and not line.strip().startswith("(") and not line.startswith("===")][-4:]
        return (hearing + "\n\n" if hearing else "") + ("=== THE LAST MOMENTS ===\n" + "\n".join(last) + "\n\n" if last else "")

    def intend(self, being, small, action, what):
        """One sentence: what the being wants to come of what it does now."""
        system = self.template.fill("intendSystem", BEING=being, REACTION=self.template.text("own_" + action).rstrip("\n")).rstrip("\n")
        user = (small.rstrip() + "\n\n" if small.strip() else "") + \
            self.template.fill("what_" + action, WHAT=" ".join(str(what).split())[:400]).rstrip("\n") + "\n\n" + \
            self.template.text("intendAskSign" if on("sign") else "intendAsk").rstrip("\n")
        raw = self._content(self.processor._post("/chat/completions", self._body(system, user, self.intentPrefill, self.temperature, 200 if on("sign") else 90)))
        text = raw.replace(self.intentPrefill, "").split('"')[0].strip()
        self.sign = ""   # sign: how the being will know that what it wants has come, written with the want itself
        if on("sign"):
            whole = raw if raw.lstrip().startswith("{") else self.intentPrefill + raw
            try:
                got = json.loads(whole[:whole.rindex("}") + 1])
                text, self.sign = str(got.get("intention", text)).strip(), " ".join(str(got.get("sign", "")).split())[:300]
            except ValueError:
                pass
        self._record("decisionIntend", system, user, json.dumps({"action": action, "intention": text, "sign": self.sign}, ensure_ascii=False))
        return text

    feelPrefill = '{"feeling": "'

    def feel(self, being, around, event):
        """ownapp: the being's own feeling toward something the clock brings: (text, valence, intensity) or None."""
        system = self.template.fill("feelSystem", BEING=being).rstrip("\n")
        user = self.template.fill("feelUser", AROUND=around, EVENT=event).rstrip("\n")
        raw = self._content(self.processor._post("/chat/completions", self._body(system, user, self.feelPrefill, self.temperature, 120)))
        if not raw.startswith(self.feelPrefill):
            raw = self.feelPrefill + raw
        found = re.match(r'\{"feeling": "((?:[^"\\]|\\.)*)"\s*,\s*"valence":\s*([-+]?[0-9.]+)\s*,\s*"intensity":\s*([0-9.]+)', raw, re.S)
        if not found:
            return None
        try:
            made = (json.loads('"' + found.group(1) + '"').strip(), max(-1.0, min(1.0, float(found.group(2)))), max(0.0, min(1.0, float(found.group(3)))))
        except ValueError:
            return None
        self._record("decisionFeel", system, user, json.dumps({"event": event, "feeling": made[0], "valence": made[1], "intensity": made[2]}, ensure_ascii=False))
        return made

    def interpret(self, being, around, event, valence, intensity, signal):
        """body: the harness, as the being's body, has given the raw signal (pleasant or unpleasant, how strong).
        The being only tells what this feeling is. Returns the text or None."""
        system = self.template.fill("feelSystemBody", BEING=being).rstrip("\n")
        user = self.template.fill("feelUserBody", AROUND=around, EVENT=event, SIGNAL=signal).rstrip("\n")
        raw = self._content(self.processor._post("/chat/completions", self._body(system, user, self.feelPrefill, self.temperature, 120)))
        if not raw.startswith(self.feelPrefill):
            raw = self.feelPrefill + raw
        found = re.match(r'\{"feeling": "((?:[^"\\]|\\.)*)', raw, re.S)
        try:
            text = json.loads('"' + found.group(1) + '"').strip() if found else ""
        except ValueError:
            text = found.group(1).strip() if found else ""
        if not text:
            return None
        self._record("decisionFeel", system, user, json.dumps({"event": event, "feeling": text, "valence": round(valence, 3),
                                                              "intensity": round(intensity, 3), "body": signal}, ensure_ascii=False))
        return text

    forPrefill = '{"for": "'

    def forWhich(self, being, wants, did):
        """tries: which of the open wants the being did this for (one token): its place in the list and how sure, or None for a new one."""
        if not wants:
            return None
        system = self.template.fill("forSystem", BEING=being, WANTS="\n".join(f"  {n + 1}: {w}" for n, w in enumerate(wants))).rstrip("\n")
        user = self.template.fill("forUser", DID=did).rstrip("\n")
        try:
            spread = self._spread(system, user, [str(n + 1) for n in range(len(wants))] + ["new"], self.forPrefill, base=self.forPrefill)
        except ProcessorError:
            return None
        best = max(spread, key=spread.get)
        self._record("decisionFor", system, user, json.dumps({"for": best, "spread": {k: round(v, 3) for k, v in spread.items()}}, ensure_ascii=False))
        return None if best == "new" else (int(best) - 1, spread[best])

    def fulfilled(self, being, want, came, did="", sign="", state=None):
        """How likely it is that what reached the being is what it wanted (one token).
        sign: the judgement also gets what the being did and its own sign of the coming, and has three outcomes;
        how likely the opposite is stays in self.against.
        state: the judgement is asked whether what was wanted is there now, and gets how things are now in place of
        what came: what last reached the being from outside, what it feels now, or both."""
        self.against, self.closer = None, None
        if on("sign") and sign and state is not None and state.get("gap"):
            # gap: one layout for every want and everything that arrives; where each thing comes from is kept apart
            fill = lambda name, **values: self.template.fill(name, **values).rstrip("\n")
            world = [fill("gapCame", AGO=ago, CAME=" ".join(str(what).split())[:300]) for what, ago in state["world"]]
            done = [fill("gapDid", AGO=ago, ACTED=acted, WHAT=what) for acted, what, ago in state["did"]]
            (done if state["own"] else world).append(fill("gapNow", CAME=" ".join(str(state["now"]).split())[:500]))
            three = on("gapthree")   # gapthree: no word for "closer"; how near it is, is the probability of "fulfilled" itself
            system = fill("judgeSystemGapThree" if three else "judgeSystemGap", BEING=being)
            user = fill("judgeUserGap", WANT=want, SIGN=sign, SINCE=state["since"], FELT=state["felt"] or fill("gapUnknown"),
                        WORLD="\n".join(world or [fill("gapNothing")]), DID="\n".join(done or [fill("gapNothing")]),
                        WITH=fill("gapWith" if state["with"] else "gapAlone"), FEELS=state["feels"] or fill("gapUnknown"))
            spread = self._spread(system, user, ["fulfilled", "opposite", "neither"] if three else ["fulfilled", "closer", "unchanged", "opposite"],
                                  self.outcomePrefill, base=self.outcomePrefill)
            self._record("decisionGap", system, user, json.dumps({o: round(p, 3) for o, p in spread.items()}, ensure_ascii=False))
            self.against, self.closer = spread.get("opposite", 0.0), spread.get("closer", 0.0)
            return spread.get("fulfilled", 0.0)
        if on("sign") and sign and state is not None:
            now = []
            if "reached" in state:
                reached = state["reached"]
                now.append(self.template.fill("nowNothingReached").rstrip("\n") if not reached else
                           self.template.fill("nowReached", CAME=" ".join(str(reached[0]).split())[:500], AGO=reached[1]).rstrip("\n"))
            if state.get("feels"):
                now.append(self.template.fill("nowFeels", FEELING=" ".join(str(state["feels"][0]).split())[:200], HOW=state["feels"][1]).rstrip("\n"))
            system = self.template.fill("judgeSystemState", BEING=being).rstrip("\n")
            user = self.template.fill("judgeUserState", WANT=want, SIGN=sign, DID=did, NOW="\n".join(now)).rstrip("\n")
            spread = self._spread(system, user, ["fulfilled", "opposite", "neither"], self.outcomePrefill, base=self.outcomePrefill)
            self._record("decisionState", system, user, json.dumps({o: round(p, 3) for o, p in spread.items()}, ensure_ascii=False))
            self.against = spread.get("opposite", 0.0)
            return spread.get("fulfilled", 0.0)
        if on("sign") and sign:
            system = self.template.fill("judgeSystemSign", BEING=being).rstrip("\n")
            user = self.template.fill("judgeUserSign", DID=did, WANT=want, SIGN=sign, CAME=" ".join(str(came).split())[:500]).rstrip("\n")
            spread = self._spread(system, user, ["fulfilled", "opposite", "neither"], self.outcomePrefill, base=self.outcomePrefill)
            self.against = spread.get("opposite", 0.0)
            return spread.get("fulfilled", 0.0)
        system = self.template.fill("judgeSystem", BEING=being).rstrip("\n")
        user = self.template.fill("judgeUser", WANT=want, CAME=" ".join(str(came).split())[:500]).rstrip("\n")
        spread = self._spread(system, user, ["fulfilled", "not_fulfilled"], self.outcomePrefill, base=self.outcomePrefill)
        return spread["fulfilled"]

    wantAt = 0.6   # wants: how sure the judgement must be that something the being carries says it wants something

    def wantIn(self, being, text):
        """wants: whether something the being carries says that it wants something (one token), and if it does,
        the want and the sign of its coming in the being's own words: (want, sign, how sure) or None."""
        text = " ".join(str(text).split())[:600]
        system = self.template.fill("wantJudgeSystem", BEING=being).rstrip("\n")
        user = self.template.fill("wantJudgeUser", TEXT=text).rstrip("\n")
        try:
            p = self._spread(system, user, ["want", "nothing_wanted"], self.outcomePrefill, base=self.outcomePrefill)["want"]
        except ProcessorError:
            return None
        if p < self.wantAt:
            self._record("decisionWant", system, user, json.dumps({"p": round(p, 3), "want": ""}, ensure_ascii=False))
            return None
        want, sign = self.wantWritten(being, text, p)
        return (want, sign, p) if want else None

    def wantWritten(self, being, text, p=None):
        """wants: the being writes what it wants in something it carries and how it will know that it has come: (want, sign).
        Every want the harness holds passes here once: what the being was given to want, and what its own thought made it want."""
        text = " ".join(str(text).split())[:600]
        system = self.template.fill("wantWriteSystem", BEING=being).rstrip("\n")
        user = self.template.fill("wantWriteUser", TEXT=text).rstrip("\n")
        raw = self._content(self.processor._post("/chat/completions", self._body(system, user, self.intentPrefill, self.temperature, 200)))
        whole = raw if raw.lstrip().startswith("{") else self.intentPrefill + raw
        try:
            got = json.loads(whole[:whole.rindex("}") + 1])
            want, sign = " ".join(str(got.get("intention", "")).split())[:300], " ".join(str(got.get("sign", "")).split())[:300]
        except ValueError:
            want, sign = raw.replace(self.intentPrefill, "").split('"')[0].strip(), ""
        self._record("decisionWant", system, user, json.dumps({**({} if p is None else {"p": round(p, 3)}), "want": want, "sign": sign}, ensure_ascii=False))
        return want, sign

    def note(self, why, what=""):
        """Something the harness held back, told so that it can be seen."""
        self._record("decisionNote", "", "", json.dumps({"why": why, "what": str(what)[:300]}, ensure_ascii=False))

    def passed(self, stimuli, reaction, info=None):
        """One reaction is left open, so there is nothing to choose: the harness closes it without a call."""
        self._record("decision", "", "", json.dumps({
            "reaction": reaction, "options": [reaction], "model": {}, "final": {reaction: 1.0}, "lean": {},
            "habituation": 1.0, "stimuli": [list(s) for s in stimuli], "byHarness": True, **dict(info or {})}, ensure_ascii=False))

    def write(self, being, context, stimuli, reaction, heard=""):
        """The words of a reaction that needs them: what is said aloud, what is looked for."""
        system = self.template.fill("writeSystem", BEING=being,
                                    REACTION=self.template.text("own_" + reaction).rstrip("\n"))
        user = (context.rstrip() + "\n\n" + self._stimuli(stimuli) + "\n\n" +
                (self.template.fill("heard", WORDS=" ".join(heard.split())[:300]).rstrip("\n") + "\n\n" if heard else "") +
                self.template.text("ask_" + reaction).rstrip("\n"))
        prefill = self.writePrefill.get(reaction, self.textPrefill)   # the field name says what is being written
        body = self._body(system, user, prefill, self.temperature, 300)
        raw = self._content(self.processor._post("/chat/completions", body))
        if not raw.startswith(prefill):
            raw = prefill + raw
        found = re.match(r'\{"[a-z_]+": "((?:[^"\\]|\\.)*)', raw, re.S)
        try:
            text = json.loads('"' + found.group(1) + '"') if found else ""
        except ValueError:
            text = found.group(1) if found else ""
        text = text.strip()
        self._record("decisionWrite", system, user, json.dumps({"reaction": reaction, "text": text}, ensure_ascii=False))
        return text

    # ---- the model's part ----

    def _system(self, being, options):
        pair = "think_of_something_new" in options   # newthought: thinking on is then named as what it is, more of the same
        reactions = "\n".join(self.template.fill("is_" + o + ("_same" if pair and o == "think_about_it" else "") +
                                                  ("_streams" if o == "reply" and on("streams") else ""), BEING=being).rstrip("\n")
                              for o in options)
        return self.template.fill("system", BEING=being, REACTIONS=reactions).rstrip("\n")

    aimPrefill = '{"thought": "'

    def aim(self, being, context, stimuli, chosen=""):
        """streams (Eliza, 18.12.2026): the moment inside the being before the words: what it thinks of what reached it, what it wants
        now, what it will do, and what of the things said before it needs before it (its own words, or nothing). None when unreadable."""
        system = self.template.fill("aimSystem", BEING=being).rstrip("\n")
        ask = self.template.fill("aimAskChosen", WANT=chosen) if chosen else self.template.text("aimAsk")   # the want was already chosen: only what to do for it
        user = context.rstrip() + "\n\n" + self._stimuli(stimuli) + "\n\n" + ask.rstrip("\n")
        raw = self._content(self.processor._post("/chat/completions", self._body(system, user, self.aimPrefill, self.temperature, 500)))
        if not raw.lstrip().startswith("{"):
            raw = self.aimPrefill + raw
        try:
            data = json.loads(raw[raw.index("{"):raw.rindex("}") + 1])
        except ValueError:
            return None
        made = {key: " ".join(str(data.get(key, "") or "").split()) for key in ("thought", "want", "do", "recall")}
        if chosen:
            made["want"] = chosen
        made["_system"], made["_user"] = system, user
        return made

    def _stimuli(self, stimuli):
        lines = [self.template.text("stimuliHead").rstrip("\n")]
        lines += [self.template.fill("stimulus", KIND=kind, TEXT=" ".join(str(text).split())).rstrip("\n")
                  for kind, text in stimuli]
        return "\n".join(lines)

    def _lean(self, options):
        """The model's own lean over the options that are open now."""
        total = sum(self.lean.get(o, 0.05) for o in options) or 1.0
        return {o: self.lean.get(o, 0.05) / total for o in options}

    def _spread(self, system, user, options, prefill=None, depth=0, base=None):
        """The probability of each option, from the first token of its name."""
        prefill = prefill or self.prefill
        base = base or self.prefill
        samples = int(os.environ.get("PRESENT_SAMPLE_CHOICE", "0") or 0)
        if samples:   # a backend that gives no token probabilities: the same short choice is drawn several times and counted
            return self._sampled(system, user, options, prefill, base, samples)
        body = self._body(system, user, prefill, 0, 1)
        body.update({"logprobs": True, "top_logprobs": 20})
        data = self.processor._post("/chat/completions", body)
        try:
            top = data["choices"][0]["logprobs"]["content"][0]["top_logprobs"]
        except (KeyError, IndexError, TypeError) as error:
            raise ProcessorError(f"no token probabilities in the answer: {str(data)[:200]}") from error
        written = prefill[len(base):]
        spread = {o: 0.0 for o in options}
        shared = {}
        for token in top:
            piece = written + token["token"].strip().strip('"')
            if piece == written:
                continue
            hits = [o for o in options if o.startswith(piece)]
            p = math.exp(token["logprob"])
            if len(hits) == 1:
                spread[hits[0]] += p
            elif len(hits) > 1:
                shared[tuple(hits)] = shared.get(tuple(hits), 0.0) + p
        for hits, p in shared.items():   # names that start the same way: one more token tells them apart
            common = os.path.commonprefix(list(hits))
            try:
                inner = self._spread(system, user, list(hits), base + common, depth + 1, base) if depth < 2 and len(common) > len(written) else None
            except ProcessorError:
                continue   # the model went on to a name that is none of the open reactions: that share is not counted
            mass = sum(inner.values()) if inner else 0.0
            for o in hits:
                spread[o] += p * (inner[o] / mass if mass else 1.0 / len(hits))
        total = sum(spread.values())
        if not total:
            raise ProcessorError("the answer named none of the reactions: " + " ".join(repr(t["token"]) + f":{math.exp(t['logprob']):.2f}" for t in top[:6]))
        return {o: spread[o] / total for o in options}

    def _sampled(self, system, user, options, prefill, base, samples):
        """The spread over the options without token probabilities: the choice is drawn `samples` times at
        temperature 1 and the share of each option is counted. Coarser than a read of the first token, the same in kind."""
        written = prefill[len(base):]
        spread = {o: 0.0 for o in options}
        for _ in range(samples):
            text = self._content(self.processor._post("/chat/completions", self._body(system, user, prefill, 1.0, 16)))
            name = (written + text).split('"')[0].strip()
            hit = [o for o in options if o == name] or [o for o in options if name and o.startswith(name)]
            if len(hit) == 1:
                spread[hit[0]] += 1.0
        total = sum(spread.values())
        if not total:
            raise ProcessorError("none of the sampled choices named an open reaction")
        floor = 0.25   # a read of the first token always leaves a little mass on the others; a handful of draws would leave none and one closed option could then take it all
        return {o: (v + floor) / (total + floor * len(spread)) for o, v in spread.items()}

    def _body(self, system, user, prefill, temperature, maxTokens):
        render = type(self.processor).render
        if render is not None:
            system, user = render(system), render(user)
        body = {"model": self.processor.model,
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": user},
                             {"role": "assistant", "content": prefill}],
                "temperature": temperature, "max_tokens": maxTokens}
        body.update(self.processor.extraBody)
        return body

    @staticmethod
    def _content(data):
        try:
            return data["choices"][0]["message"]["content"] or ""
        except (KeyError, IndexError, TypeError) as error:
            raise ProcessorError(f"unexpected chat response: {str(data)[:200]}") from error

    def _record(self, purpose, system, user, answer):
        render = type(self.processor).render
        if render is not None:
            system, user = render(system), render(user)
        call = {"purpose": purpose, "system": system, "user": user, "temperature": 0, "responseFormat": None,
                "answer": answer, "at": time.time()}
        for recorder in list(self.processor.recorders):
            recorder(call)
