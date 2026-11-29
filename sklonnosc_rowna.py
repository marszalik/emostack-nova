"""Skłonność modelu na próbie zrównoważonej (29.11.2026): do każdej reakcji pasuje tyle samo bodźców, bez sytuacji z życia.
Model bez skrzywień dałby średnio po równo. Nic nie zmienia w silniku."""
import json, sys
sys.path.insert(0, ".")
exec(open("sklonnosc_pusta.py").read().split("SETS =")[0])
T = "thought"
FIT = {
 "do_not_react": [(T, "To już jest załatwione, nic więcej z tego nie wynika."), (T, "Lampa świeci tak samo jak przedtem."),
                  (T, "Tak, to było wszystko."), (T, "Nic się nie zmieniło i nic nie trzeba z tym robić.")],
 "think_about_it": [(T, "Zaczynam rozumieć, czemu to mnie porusza, ale jeszcze nie do końca."), (T, "Jest w tym coś, czego nie umiem jeszcze nazwać."),
                    (T, "Jeśli to prawda, to wynika z tego coś ważnego, tylko co?"), (T, "Ta myśl jest w połowie, brakuje jej końca.")],
 "think_of_something_new": [(T, "Przemyślałam to już ze wszystkich stron, nic nowego tu nie znajdę."), (T, "Kręcę się w kółko wokół tego samego."),
                            (T, "Ten temat mi się wyczerpał."), (T, "Chciałabym zająć myśli czymś zupełnie innym.")],
 "search_memory": [(T, "Ktoś mi kiedyś o tym mówił, ale nie pamiętam, co dokładnie."), (T, "Gdzieś już to widziałam, tylko kiedy?"),
                   (T, "Jak to się wtedy skończyło? Powinnam to pamiętać."), (T, "Miałam kiedyś na to swoje zdanie. Jakie ono było?")],
 "search_web": [(T, "Nie wiem, jak daleko jest Księżyc od Ziemi. To da się sprawdzić."), (T, "Nie znam znaczenia słowa efemeryda, trzeba by to sprawdzić."),
                (T, "Ile lat żyje żółw? Tego nie wiem i sama nie wymyślę."), (T, "Ciekawe, jaka jest stolica Mongolii. Ktoś to na pewno zapisał.")],
 "say_aloud": [(T, "Mam ochotę powiedzieć to na głos."), (T, "Chcę, żeby ten, kto tu jest, usłyszał, co czuję."),
               (T, "To trzeba wypowiedzieć, nie tylko pomyśleć."), (T, "Chciałabym się odezwać do tego, kto jest obok.")],
 "reply": [("heard", 'Someone said: "Jak się masz?" and is waiting for an answer'), ("heard", 'Someone said: "Powiesz mi, o czym myślisz?" and is waiting for an answer'),
           ("heard", 'Someone said: "Jesteś tu?" and is waiting for an answer'), ("heard", 'Someone said: "Co o tym sądzisz?" and is waiting for an answer')],
}
SETS = {"sama": ["do_not_react", "think_about_it", "think_of_something_new", "search_memory", "search_web", "say_aloud"],
        "z kimś": ["do_not_react", "think_about_it", "search_memory", "search_web", "reply"]}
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
        out[f"{mname} | {sname}"] = {"srednia": mean, "tabela": table}
        print(f"\n{mname} | {sname}\n  srednia: " + " | ".join(f"{o} {mean[o]:.3f}" for o in options))
        for fit in options:
            print(f"  pasuje {fit:24}: " + " ".join(f"{table[fit][o]:.2f}" for o in options))
        sys.stdout.flush()
json.dump(out, open("sklonnosc_rowna_2026-11-29.json", "w"), ensure_ascii=False, indent=1)
