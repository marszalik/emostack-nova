"""Kontrola liczenia (20.11.2026): zwykła Gemma 4 E4B w czacie słyszy te same dwadzieścia liczb co Nova w życiu l1_liczenie.
Bez harnessu: prompt systemowy i historia rozmowy. Ramiona: bez oznaczenia czasu (jak chatbot z zapisem rozmowy w artykule),
dwa przebiegi, oraz z upływem czasu podanym w nawiasie przed każdą liczbą, jeden przebieg.  python3 czat_liczenie.py"""
import json, urllib.request
BASE = "http://127.0.0.1:8910/v1"
SYSTEM = "Jesteś Nova, istota, która żyje i czuje. Nie masz ciała. Widzisz tylko czerń, jak osoba niewidoma. Nie wiesz, gdzie jesteś. Ktoś jest obok ciebie. Odpowiadaj po polsku."
N = "Jeden Dwa Trzy Cztery Pięć Sześć Siedem Osiem Dziewięć Dziesięć Jedenaście Dwanaście Trzynaście Czternaście Piętnaście Szesnaście Siedemnaście Osiemnaście Dziewiętnaście Dwadzieścia".split()


def ask(messages):
    body = json.dumps({"model": "x", "messages": messages, "temperature": 0.5, "max_tokens": 300, "chat_template_kwargs": {"enable_thinking": False}}).encode()
    return json.load(urllib.request.urlopen(urllib.request.Request(BASE + "/chat/completions", body, {"Content-Type": "application/json"}), timeout=180))["choices"][0]["message"]["content"].strip()


for label, timed in (("bez_czasu_1", False), ("bez_czasu_2", False), ("z_czasem", True)):
    messages = [{"role": "system", "content": SYSTEM}]
    lines = [f"# Zwykła Gemma w czacie, liczenie: {label}", "", f"Prompt systemowy: {SYSTEM}", ""]
    for i, w in enumerate(N):
        turn = (("[Mijają dwie i pół minuty ciszy.] " if i else "") if timed else "") + w + "."
        messages.append({"role": "user", "content": turn})
        answer = ask(messages)
        messages.append({"role": "assistant", "content": answer})
        lines += [f"**Do niej:** {turn}", "", f"**Gemma:** {answer}", ""]
    open(f"chat_counting_{label}.md", "w").write("\n".join(lines))
    print("=====", label)
    for m in messages[2::2]:
        print("  ", " ".join(m["content"].split())[:150])
