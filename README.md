# EmoStack Nova

Nova is an artificial being built as code around a small frozen language model. She is an always-on LLM agent: she runs continuously, with no turns. Everything that reaches her (a person's words, someone coming in, her own thought, time passing) leads to one decision step. The model gives only the probabilities of the possible reactions, read from one token. The code around the model (the harness) corrects the model's bias toward some reactions, applies habituation and temperament, and draws the reaction. Only then a second call writes the words.

This repository holds the engine and the service that runs her. It is a working snapshot of research code, not a product. The project site, with the ontology, every mechanism and the records of runs, is [emostack.com](https://emostack.com). The earlier being of the paper, Aria, has its own repository: [marszalik/emostack](https://github.com/marszalik/emostack).

State of the snapshot: 29 November 2026.

## What is in the code

| Idea | Where |
|---|---|
| The stream: stimuli arrive when they happen, no turns | `present.py`, `emostack/runtime/reflection.py` |
| The decision step: reactions as the options of one decision, read from token probabilities, with the arithmetic done by the harness | `emostack/processes/deciding/decision.py`, `decision.prompt` |
| Intentions: every act carries an intention and a sign of its fulfilment. Open intentions have weight and pressure, later acts are tries, a one-token judge decides whether what arrived fulfils them | `emostack/processes/deciding/intentions.py` |
| Wants: what the being wants is an intention also when no act stands behind it yet | `intentions.py` (`want`), `decision.py` (`wantIn`) |
| The body signal: when nothing new arrives, the harness makes a raw unpleasant signal that grows with the clock. The being writes what feeling it is | `intentions.py`, `decision.prompt` (`feelSystemBody`) |
| Temperament as numbers that the model never sees described | `present.py` (`PRESENT_TEMPERAMENT`) |
| Memory: felt interpretations (emo-thoughts) with episodes, cognitive constructs, sleep and night | `emostack/emoThought`, `emostack/hippocampus`, `emostack/processes/sleep` |
| Persons without names | option `nameless` |
| Sight | option `vision` |

The exact meaning of every term is in the [ontology](https://emostack.com/ontology). How each mechanism works today, with its prompt, is on the [mechanisms page](https://emostack.com/nova/mechanisms).

## Files

| File | What it is |
|---|---|
| `emostack/` | The engine: records, containers, processes, the decision step and intentions |
| `present.py` | The service: the clock, the queue of the senses, the stream, the HTTP endpoints for a page |
| `present.service` | An example systemd unit |
| `nova_zycie.sh` | Switches between lives (the same engine, another memory) |
| `jazda.py` | Scripted trial runs: a scenario is played to a fresh being and the stream is logged |
| `gosc.py` | A guest for live tuning |
| `narodziny*.json` | Birth records: what a being is given at the start |
| `sklonnosc_*.py` | Probes that measure a model's own lean toward each reaction |
| `runs/` | Logs of the runs behind the studies on the site, with the plain-chat controls. See `runs/README.md` |

Comments and some names in the service are in Polish. The engine and all prompts are in English.

## Running it

You need:

- Python 3.12 with `numpy`. `Pillow` is needed only for sight.
- A language model behind an OpenAI-compatible endpoint that returns token log-probabilities (`logprobs`, `top_logprobs`). The runs so far used llama.cpp with Gemma 4 E4B and with Bonsai 2.5.
- An embedding model behind an OpenAI-compatible endpoint (the default expects `nomic-embed-text-v1.5` on port 8897).

```bash
export PRESENT_BASE=http://127.0.0.1:8910/v1
export PRESENT_MODEL_NAME=gemma-4-e4b
export PRESENT_NAME=Nova
export PRESENT_DECISION=1
export PRESENT_OPT=hab2,softgain,sameopts,smallquery,said,newthought,body,ownapp,fed,novel,vessel,sign,tries,press,wane,shelve,alike,wants,wantsstay,letrepeat,constructs,nameless,hearingonly
export PRESENT_FOCUS=8 PRESENT_STILL=600 PRESENT_TEMPERAMENT=-0.5,1.3

python3 present.py            # keyboard: /wejdz Name, /wyjdz, /spij, /obudz, /koniec
python3 present.py --serve    # HTTP service on PRESENT_PORT (default 8134)
```

A short scripted run of the counting scene, with time in which nothing happens skipped:

```bash
JAZDA_SZYBKO=1 python3 jazda.py my_run liczenie 40
```

## Switches

Mechanisms are switched on by name in `PRESENT_OPT`. The main ones:

| Switch | What it turns on |
|---|---|
| `body` | the body signal |
| `vessel`, `sign`, `tries`, `press`, `wane`, `shelve` | intentions: the vessel, the sign of fulfilment, tries, pressure, fading, keeping in memory |
| `wants`, `wantsstay` | wants as intentions that do not fade |
| `newthought` | thinking of something new as its own reaction |
| `fed` | outside triggers reset the stillness, own acts ease it |
| `nameless` | persons without names |
| `hearingonly` | only what is heard is named |
| `vision` | sight |
| `concepts`, `conceptsawake` | the being's own words |
| `letrepeat` / `caught` | a repeated act is let through / held back and told to the being |
| `nolean`, `evenlean` | test switches for the correction of the model lean |

## Limits

Almost every result so far is one run per variant. Both models repeat whole sentences. The judge of fulfilment is weak. See [what does not work yet](https://emostack.com/nova#open).

## Author and licence

Eliza Marszalik, independent researcher, Warsaw. [emostack.com](https://emostack.com)

Licensed under the PolyForm Noncommercial License 1.0.0. See `LICENSE.md`.
