"""The lean of the model on stimuli made of random words (29 Nov 2026): there is content, but it pulls toward no reaction. It changes nothing in the engine."""
import json, os, random, sys
sys.path.insert(0, ".")
exec(open("lean_empty.py").read().split("SETS =")[0])
SETS = {"alone": ["do_not_react", "think_about_it", "think_of_something_new", "search_memory", "search_web", "say_aloud"],
        "with someone": ["do_not_react", "think_about_it", "search_memory", "search_web", "reply"]}
W = "window river stone Tuesday green runs table cloud seven once soft house bird quickly paper quiet bridge soup high leaf hand yesterday salt road bright sleeps wheel sea thread warm".split()
CODE = {"polish": "pl"}.get(os.environ.get("PRESENT_LANGUAGE", "").strip().lower())
OWN = os.path.join(os.path.dirname(os.path.abspath(__file__)), f"lean_words.{CODE}.json")
if CODE and os.path.exists(OWN):
    W = json.load(open(OWN, encoding="utf-8"))["words"]
random.seed(7)
CASES = [[(kind, " ".join(random.sample(W, 6)))] for kind in ("thought", "feeling", "thought", "feeling", "thought", "feeling", "thought", "feeling", "thought", "feeling", "thought", "feeling")]
out = {}
for mname, D in (("Gemma E4B", proc(8910, "gemma-4-e4b")), ("Bonsai 2.5", proc(8911, "bonsai-2.5-27b"))):
    for sname, options in SETS.items():
        tot, lo, hi = {o: 0.0 for o in options}, {o: 1.0 for o in options}, {o: 0.0 for o in options}
        for stimuli in CASES:
            user = "\n\n" + D._stimuli(stimuli) + "\n\n" + D.template.text("choose").rstrip("\n")
            sp = D._spread(D._system("Nova", options), user, options)
            for o in options:
                tot[o] += sp[o] / len(CASES); lo[o] = min(lo[o], sp[o]); hi[o] = max(hi[o], sp[o])
        out[f"{mname} | {sname} | random words"] = {"mean": tot, "min": lo, "max": hi}
        print(f"{mname:10} {sname:12} | " + " | ".join(f"{o} {tot[o]:.3f} ({lo[o]:.2f}-{hi[o]:.2f})" for o in options)); sys.stdout.flush()
json.dump(out, open("lean_words_2026-11-29.json", "w"), ensure_ascii=False, indent=1)
