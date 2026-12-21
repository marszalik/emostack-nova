#!/usr/bin/env python3
"""Behaviour checks of the stream (Eliza, 19 Dec 2026): not "does it work as before" but "does the whole behave like
a being". They read the stream log of one scene and answer questions about the spirit of the design: does every run
start from a stimulus, does a decision follow every kind of stimulus, is a stimulus felt, do wants take part in every
run, does an act leave a trace, does the body start the process by itself, does the being do different things.

    python3 checks.py stream_scene.jsonl [...]          a table for each scene
    python3 checks.py --json file.json stream_*.jsonl   the same into a file
    python3 checks.py --short stream_*.jsonl            one line per scene
    python3 checks.py --read stream_scene.jsonl         everything she said and thought, to read
"""
import json, os, sys

OUTSIDE = {"heard": "words", "arrival": "arrival", "departure": "departure", "sight": "image", "waking": "waking", "fallingAsleep": "falling asleep"}
INSIDE = {"clock": "body", "thought": "own thought"}
ACTS = {"do_not_react": "nothing", "think_about_it": "thought", "search_memory": "memory", "search_web": "world", "say_aloud": "says by herself", "reply": "replies"}
kind = lambda k: OUTSIDE.get(k) or INSIDE.get(k) or k


def runs(events):
    """The log cut into runs: each ends with a `run` record. What is left after the last one is a run cut by the end of the scene."""
    made, now = [], []
    for e in events:
        now.append(e)
        if e["step"] == "run":
            made.append(now)
            now = []
    return made, now


def check(events):
    made, tail = runs(events)
    rows = []
    add = lambda name, ok, detail: rows.append({"check": name, "result": ok, "detail": detail})
    ends = [r[-1] for r in made]
    errors = [e for e in events if e["step"] == "error"]
    add("No errors in the stream", not errors, f"{len(errors)} errors" + (": " + str(errors[0].get("what", ""))[:120] if errors else ""))

    without = [e for e in ends if not e.get("stimuli")]
    add("Every run starts from a stimulus", bool(ends) and not without, f"{len(ends)} runs, {len(without)} without a stimulus")
    starts = {}
    for e in ends:
        starts[e.get("after", "?")] = starts.get(e.get("after", "?"), 0) + 1
    add("Where the stimuli came from", None, ", ".join(f"{kind(k)} {v}" for k, v in sorted(starts.items(), key=lambda x: -x[1])))

    decided = {}
    for r in made:
        d = [e for e in r if e["step"] == "decision" or (e["step"] == "thread" and e.get("turned"))]
        decided.setdefault(r[-1].get("after", "?"), []).append(bool(d))
    missing = [kind(k) for k, v in decided.items() if not all(v)]
    add("A decision follows every kind of stimulus", bool(decided) and not missing, ", ".join(f"{kind(k)} {sum(v)}/{len(v)}" for k, v in decided.items()))

    felt = {}
    for r in made:
        if r[-1].get("after") in OUTSIDE:
            felt.setdefault(r[-1]["after"], []).append(any(e["step"] == "perceives" and e.get("feeling") for e in r))
    unfelt = [OUTSIDE[k] for k, v in felt.items() if not all(v)]
    add("Every stimulus from outside is felt", bool(felt) and not unfelt, ", ".join(f"{OUTSIDE[k]} {sum(v)}/{len(v)}" for k, v in felt.items()))

    chose = [e for e in events if e["step"] == "wantChoice"]
    after = {}
    for e in chose:
        after[e.get("after", "?")] = after.get(e.get("after", "?"), 0) + 1
    went = sum(1 for e in chose if e.get("chose"))
    add("A want is chosen after different stimuli", len(after) >= 2 if chose else None,
        (", ".join(f"{kind(k)} {v}" for k, v in after.items()) + f". She went after a want {went} times and let them be {len(chose) - went} times") if chose else "nothing to choose from (no wants)")

    acts = traced = 0
    for r in made:
        if any(e["step"] in ("says", "thought") for e in r):
            acts += 1
            traced += any(e["step"] == "intention" and e.get("event") in ("opened", "tried") for e in r)
    add("An act leaves a trace (an intention or one more try)", acts > 0 and traced >= 0.6 * acts if acts else None, f"{traced} of {acts} runs with an act")

    body = [r for r in made if r[-1].get("after") == "clock"]
    bodyActs = sum(1 for r in body if r[-1].get("reaction") != "do_not_react")
    add("The body starts the process by itself", bool(body), f"{len(body)} runs from the body, she did something in {bodyActs}")

    longest = now = 0
    for e in ends:
        now = now + 1 if e.get("after") == "thought" else 0
        longest = max(longest, now)
    returned = sum(1 for r in made if r[-1].get("after") == "thought" or
                   any(e["step"] == "decision" and any(str(b).startswith("thought:") for b in e.get("stimuli", [])) for e in r))
    thoughts = sum(1 for e in events if e["step"] == "thought")
    chance = sum(1 for r in made[:-1] for e in r if e["step"] == "thought")   # a thought of the last run had nowhere to return to
    add("Her own thought returns as a stimulus, and the chain ends", (returned > 0 and longest <= 6) if chance else None,
        f"{thoughts} thoughts, a thought was among the stimuli in {returned} runs, the longest chain {longest}")

    took = {}
    for e in ends:
        took[e.get("reaction", "?")] = took.get(e.get("reaction", "?"), 0) + 1
    add("She does different things", len([k for k in took if k != "?"]) >= 3, ", ".join(f"{ACTS.get(k, k)} {v}" for k, v in sorted(took.items(), key=lambda x: -x[1])))
    sure = [max(e.get("final", {}).values() or [0]) for e in events if e["step"] == "decision" and e.get("final")]
    add("Decisions in which the strongest option had less than 0.9", None,
        f"{sum(1 for s in sure if s < 0.9)} of {len(sure)} decisions" if sure else "no decisions")

    against = [e for e in events if e["step"] == "feeling" and str(e.get("about", "")).startswith("against")]
    add("The “against” signal of the body", None, f"{len(against)} times")
    came = [e for e in events if e["step"] == "intention" and e.get("event") == "fulfilled"]
    add("A want has come", None, f"{len(came)} times")

    said = [e for e in events if e["step"] == "says"]
    held = [e for e in events if e["step"] == "caughtRepeat"]
    heard = [e for e in events if e["step"] == "hears"]
    add("She speaks", None, f"{len(said)} utterances for {len(heard)} heard, {len(held)} repeats held back")
    gaps = [b["t"] - a["t"] for a, b in zip(ends, ends[1:])]
    add("The longest gap between runs", None, f"{max(gaps):.0f} s" if gaps else "too few runs")
    return rows


def load(path):
    return [json.loads(line) for line in open(path, encoding="utf-8") if line.strip()]


def show(path):
    events = load(path)
    rows = check(events)
    print(f"\n=== {os.path.basename(path)} ({len(events)} records)")
    for row in rows:
        mark = {True: "YES ", False: "NO  ", None: "    "}[row["result"]]
        print(f"  {mark} {row['check']}: {row['detail']}")
    return {"scene": os.path.basename(path).replace("stream_", "").replace(".jsonl", ""), "records": len(events), "results": rows}


def read(path):
    for e in load(path):
        k, t = e["step"], f"[{e['t']:7.1f}]"
        if k == "hears":
            print(f"{t} HEARS      {e.get('what', '')}")
        elif k == "presence":
            print(f"{t} PRESENCE   {e.get('who', '')} {'arrives' if e.get('arrived') else 'leaves'}")
        elif k in ("wakes", "fallsAsleep"):
            print(f"{t} {k.upper()}")
        elif k == "says":
            print(f"{t} SAYS       {e.get('text', '')}")
        elif k == "thought":
            print(f"{t}   thought  {e.get('thought', '')[:300]}")
        elif k == "run":
            print(f"{t}     run after: {e.get('after')}, reaction: {e.get('reaction')}")
        elif k == "wantChoice":
            print(f"{t}     want: {e.get('chose') or '(none now)'}"[:200])
        elif k == "feeling" and str(e.get("about", "")).startswith(("against", "clock", "fulfilled", "new")):
            print(f"{t}     body: {e.get('what', '')[:120]} [{str(e.get('about', ''))[:60]}]")
        elif k in ("error", "caughtRepeat"):
            print(f"{t} {k.upper()} {str(e.get('what') or e.get('text') or '')[:300]}")


if __name__ == "__main__":
    args = sys.argv[1:]
    if args and args[0] == "--read":
        for path in args[1:]:
            read(path)
        sys.exit(0)
    if args and args[0] == "--short":
        for path in args[1:]:
            events = load(path)
            rows = check(events)
            judged = [row for row in rows if row["result"] is not None]
            failed = [row["check"] for row in judged if not row["result"]]
            errors = [e for e in events if e["step"] == "error"]
            kinds = next((row["detail"] for row in rows if row["check"] == "Where the stimuli came from"), "")
            print(f"{os.path.basename(path)}: records {len(events)}, checks {len(judged) - len(failed)}/{len(judged)}" +
                  (", NO: " + " | ".join(failed) if failed else "") + f", errors {len(errors)}" +
                  (": " + str(errors[0].get("what", ""))[:160] if errors else "") + f", stimuli: {kinds}")
        sys.exit(0)
    out = None
    if args and args[0] == "--json":
        out, args = args[1], args[2:]
    results = [show(path) for path in args]
    if out:
        json.dump(results, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
