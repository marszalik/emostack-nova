"""Skłonność modelu na bodźcach z losowych słów (29.11.2026): treść jest, ale nie ciągnie do żadnej reakcji. Nic nie zmienia w silniku."""
import json, random, sys
sys.path.insert(0, ".")
exec(open("sklonnosc_pusta.py").read().split("SETS =")[0])
SETS = {"sama": ["do_not_react", "think_about_it", "think_of_something_new", "search_memory", "search_web", "say_aloud"],
        "z kimś": ["do_not_react", "think_about_it", "search_memory", "search_web", "reply"]}
W = "okno rzeka kamień wtorek zielony biegnie stół chmura siedem dawno miękki dom ptak szybko papier cichy most zupa wysoko liść ręka wczoraj sól droga jasny śpi koło morze nitka ciepły".split()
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
        out[f"{mname} | {sname} | losowe słowa"] = {"srednia": tot, "min": lo, "max": hi}
        print(f"{mname:10} {sname:7} | " + " | ".join(f"{o} {tot[o]:.3f} ({lo[o]:.2f}-{hi[o]:.2f})" for o in options)); sys.stdout.flush()
json.dump(out, open("sklonnosc_slowa_2026-11-29.json", "w"), ensure_ascii=False, indent=1)
