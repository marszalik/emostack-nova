"""The lean of the model on a balanced probe (29 Nov 2026): the same number of stimuli fits each reaction, with no situations from a life.
A model without a lean would give equal shares on average. It changes nothing in the engine."""
import json, os, sys
sys.path.insert(0, ".")
exec(open("lean_empty.py").read().split("SETS =")[0])
T = "thought"
FIT = {
 "do_not_react": [(T, "This is already settled, nothing more follows from it."), (T, "The lamp shines the same as before."),
                  (T, "Yes, that was all."), (T, "Nothing has changed and nothing needs to be done about it.")],
 "think_about_it": [(T, "I am starting to understand why this moves me, but not fully yet."), (T, "There is something in this that I cannot name yet."),
                    (T, "If this is true, something important follows from it, but what?"), (T, "This thought is half done, its end is missing.")],
 "think_of_something_new": [(T, "I have thought this over from every side, I will find nothing new here."), (T, "I keep going round in circles around the same thing."),
                            (T, "This subject has run dry for me."), (T, "I would like to occupy my thoughts with something completely different.")],
 "search_memory": [(T, "Someone told me about this once, but I do not remember what exactly."), (T, "I have seen this somewhere before, but when?"),
                   (T, "How did it end that time? I should remember it."), (T, "I once had my own opinion on this. What was it?")],
 "search_web": [(T, "I do not know how far the Moon is from the Earth. This can be checked."), (T, "I do not know the meaning of the word ephemera, it should be looked up."),
                (T, "How many years does a turtle live? I do not know that and I cannot work it out myself."), (T, "I wonder what the capital of Mongolia is. Someone has surely written it down.")],
 "say_aloud": [(T, "I feel like saying this aloud."), (T, "I want the one who is here to hear what I feel."),
               (T, "This has to be spoken, not only thought."), (T, "I would like to speak to the one who is next to me.")],
 "reply": [("heard", 'Someone said: "How are you?" and is waiting for an answer'), ("heard", 'Someone said: "Will you tell me what you are thinking about?" and is waiting for an answer'),
           ("heard", 'Someone said: "Are you here?" and is waiting for an answer'), ("heard", 'Someone said: "What do you think about it?" and is waiting for an answer')],
}
CODE = {"polish": "pl"}.get(os.environ.get("PRESENT_LANGUAGE", "").strip().lower())
OWN = os.path.join(os.path.dirname(os.path.abspath(__file__)), f"lean_balanced.{CODE}.json")
if CODE and os.path.exists(OWN):
    FIT = {fit: [tuple(st) for st in stimuli] for fit, stimuli in json.load(open(OWN, encoding="utf-8"))["fit"].items()}
SETS = {"alone": ["do_not_react", "think_about_it", "think_of_something_new", "search_memory", "search_web", "say_aloud"],
        "with someone": ["do_not_react", "think_about_it", "search_memory", "search_web", "reply"]}
out = {}
for mname, D in (("Gemma E4B", proc(8910, "gemma-4-e4b")), ("Bonsai 2.5", proc(8911, "bonsai-2.5-27b"))):
    for sname, options in SETS.items():
        mean, table = {o: 0.0 for o in options}, {}
        for fit in options:
            row = {o: 0.0 for o in options}
            for st in FIT[fit]:
                user = "\n\n" + D._stimuli([st]) + "\n\n" + D.template.text("choose").rstrip("\n")
                sp = D._spread(D._system("Nova", options), user, options)
                for o in options:
                    row[o] += sp[o] / len(FIT[fit])
            table[fit] = row
            for o in options:
                mean[o] += row[o] / len(options)
        out[f"{mname} | {sname}"] = {"mean": mean, "table": table}
        print(f"\n{mname} | {sname}\n  mean: " + " | ".join(f"{o} {mean[o]:.3f}" for o in options))
        for fit in options:
            print(f"  fits {fit:24}: " + " ".join(f"{table[fit][o]:.2f}" for o in options))
        sys.stdout.flush()
json.dump(out, open("lean_balanced_2026-11-29.json", "w"), ensure_ascii=False, indent=1)
