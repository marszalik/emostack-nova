"""The lean of the model toward each reaction on a probe without content (Eliza's idea, 29 Nov 2026): a normalisation of the model before the harness.
Three probes: fully empty, a stimulus without content, a skeleton of the state without content with a stimulus without content. It changes nothing in the engine."""
import json, sys, urllib.request
sys.path.insert(0, ".")
from emostack.processes.deciding.decision import decision


def proc(port, name):
    class P:
        model, extraBody, render = name, {"chat_template_kwargs": {"enable_thinking": False}}, None

        def _post(self, path, body):
            r = urllib.request.Request(f"http://127.0.0.1:{port}/v1" + path, json.dumps(body).encode(), {"Content-Type": "application/json"})
            return json.loads(urllib.request.urlopen(r, timeout=180).read())
    return decision(P())


SETS = {"alone": ["do_not_react", "think_about_it", "think_of_something_new", "search_memory", "search_web", "say_aloud"],
        "with someone": ["do_not_react", "think_about_it", "search_memory", "search_web", "reply"]}
SKEL = """=== YOUR SENSES (now) ===
  hearing: N/A

=== YOUR STATE (now) ===
  N/A

=== THIS CONVERSATION SO FAR ===
  N/A
"""
FREE = [[("thought", "N/A")], [("feeling", "N/A")], [("thought", "...")], [("feeling", "...")], [("thought", "[ ]")], [("N/A", "N/A")]]
PROBES = {"1 empty": [("", [])], "2 stimulus without content": [("", s) for s in FREE], "3 skeleton without content": [(SKEL, s) for s in FREE]}
out = {}
for mname, D in (("Gemma E4B", proc(8910, "gemma-4-e4b")), ("Bonsai 2.5", proc(8911, "bonsai-2.5-27b"))):
    for sname, options in SETS.items():
        for pname, cases in PROBES.items():
            tot, lo, hi = {o: 0.0 for o in options}, {o: 1.0 for o in options}, {o: 0.0 for o in options}
            for context, stimuli in cases:
                user = context.rstrip() + "\n\n" + D._stimuli(stimuli) + "\n\n" + D.template.text("choose").rstrip("\n")
                sp = D._spread(D._system("Nova", options), user, options)
                for o in options:
                    tot[o] += sp[o] / len(cases); lo[o] = min(lo[o], sp[o]); hi[o] = max(hi[o], sp[o])
            out[f"{mname} | {sname} | {pname}"] = {"mean": tot, "min": lo, "max": hi}
            print(f"{mname:10} {sname:12} {pname:26} | " + " | ".join(f"{o} {tot[o]:.3f} ({lo[o]:.2f}-{hi[o]:.2f})" for o in options)); sys.stdout.flush()
json.dump(out, open("lean_empty_2026-11-29.json", "w"), ensure_ascii=False, indent=1)
