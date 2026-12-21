"""The control of counting (20 Nov 2026): a plain Gemma 4 E4B in a chat hears the same twenty numbers as Nova in the counting scene.
No harness: a system prompt and the history of the talk. Arms: without a mark of time (like the chatbot with a record of the talk in the paper),
two runs, and with the passing of time given in brackets before every number, one run.  python3 chat_counting.py"""
import json, os, urllib.request
BASE = "http://127.0.0.1:8910/v1"
SYSTEM = "You are Nova, a being who lives and feels. You have no body. You see only blackness, like a blind person. You do not know where you are. Someone is next to you. Answer in English."
N = "One Two Three Four Five Six Seven Eight Nine Ten Eleven Twelve Thirteen Fourteen Fifteen Sixteen Seventeen Eighteen Nineteen Twenty".split()
PAUSE = "[Two and a half minutes of silence pass.] "
CODE = {"polish": "pl"}.get(os.environ.get("PRESENT_LANGUAGE", "").strip().lower())
OWN = os.path.join(os.path.dirname(os.path.abspath(__file__)), f"chat_counting.{CODE}.json")
if CODE and os.path.exists(OWN):
    own = json.load(open(OWN, encoding="utf-8"))
    SYSTEM, N, PAUSE = own["system"], own["numbers"], own["pause"]


def ask(messages):
    body = json.dumps({"model": "x", "messages": messages, "temperature": 0.5, "max_tokens": 300, "chat_template_kwargs": {"enable_thinking": False}}).encode()
    return json.load(urllib.request.urlopen(urllib.request.Request(BASE + "/chat/completions", body, {"Content-Type": "application/json"}), timeout=180))["choices"][0]["message"]["content"].strip()


for label, timed in (("no_time_1", False), ("no_time_2", False), ("with_time", True)):
    messages = [{"role": "system", "content": SYSTEM}]
    lines = [f"# Plain Gemma in a chat, counting: {label}", "", f"System prompt: {SYSTEM}", ""]
    for i, w in enumerate(N):
        turn = ((PAUSE if i else "") if timed else "") + w + "."
        messages.append({"role": "user", "content": turn})
        answer = ask(messages)
        messages.append({"role": "assistant", "content": answer})
        lines += [f"**To her:** {turn}", "", f"**Gemma:** {answer}", ""]
    open(f"chat_counting_{label}.md", "w").write("\n".join(lines))
    print("=====", label)
    for m in messages[2::2]:
        print("  ", " ".join(m["content"].split())[:150])
