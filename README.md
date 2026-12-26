# EmoStack Nova

Nova is an artificial being built as code around a small frozen language model. She is an always-on LLM agent with no turns. At rest she only holds her state. A run starts when a stimulus arrives, from outside (a person's words, someone coming in, an image) or from inside (a body signal, her own thought), and every stimulus goes the same way to one decision step. The model gives only the probabilities of the possible reactions, read from one token. The code around the model (the harness) corrects the model's bias toward some reactions, applies habituation and temperament, and draws the reaction. Only then a second call writes the words.

This repository holds the engine and the service that runs her. It is a working snapshot of research code, not a product. The project site, with the ontology, every mechanism and the records of runs, is [emostack.com](https://emostack.com). The earlier being of the paper, Aria, has its own repository: [marszalik/emostack](https://github.com/marszalik/emostack).

State of the snapshot: 21 December 2026, the engine after the rebuild of 19 December (one stream, one process). Earlier snapshots: 18 December and 29 November 2026.

## What is in the code

| Idea | Where |
|---|---|
| The stream: the being's main thread. Without a stimulus nothing runs. One run of the same steps for every stimulus | `emostack/runtime/stream.py` (`turn`, `_run`) |
| Stimuli: one class, from outside (words, arrival, departure, sight, waking, falling asleep) or from inside (body signal, own thought). A kind says only what is its own | `emostack/stimulus/` |
| The host: the senses, the clock, the HTTP endpoints. It hands stimuli to the stream and asks it to take a turn | `present.py` |
| The decision step: reactions as the options of one decision, read from token probabilities, with the arithmetic done by the harness | `emostack/processes/deciding/decision.py`, `decision.prompt` |
| Intentions: every act carries an intention and a sign of its fulfilment. Open intentions have weight and pressure, later acts are tries, a one-token judge decides whether what arrived fulfils them | `emostack/processes/deciding/intentions.py` |
| Wants: what the being wants is an intention also when no act stands behind it yet | `intentions.py` (`want`), `decision.py` (`wantIn`) |
| The choice of a want: before the decision the being chooses which want it turns to, and what it does next counts as a try for it. `nowantchoice` switches this off | `stream.py` (`_chooseWant`) |
| The body signal: when nothing new arrives, the harness makes a raw unpleasant signal that grows with the clock. The being writes what feeling it is | `intentions.py`, `decision.prompt` (`feelSystemBody`) |
| Temperament as numbers that the model never sees described | `present.py` (`PRESENT_TEMPERAMENT`) |
| Memory: felt interpretations (emo-thoughts) with episodes, cognitive constructs, sleep and night | `emostack/emoThought`, `emostack/hippocampus`, `emostack/processes/sleep` |
| Threads of attention: whether the attention leaves what it is on is asked on its own | `stream.py` (`_attentionTurns`), `decision.py` |
| Caught repeats: the same words are not said once more. One function writes the words and holds back a repeat | `stream.py` (`_speak`), `intentions.py` (`catch`) |
| Dispositions through a control vector: how a meeting began is kept with who it was with, and acts as the scale of a control vector held by the model server | options `dispvec`, `rawweight`. Needs a llama.cpp server that takes a control vector scale per request |
| What goes against a want: when what reaches the being goes against an open want, the harness gives the raw sign of that moment (unpleasant, as strong as the want). The being writes what feeling it is and answers from it. `noagainst` switches this off | `stream.py` (`_againstWants`), `intentions.py` (`bodyAgainst`), `reply.prompt`, `appraisal.prompt` |
| Persons without names | option `nameless` |
| Sight | option `vision` |

The exact meaning of every term is in the [ontology](https://emostack.com/ontology). The records of the published studies, each with its aim, hypothesis, procedure, results and limits, are on the [studies page](https://emostack.com/nova/studies). How each mechanism works today, with its prompt, is on the [mechanisms page](https://emostack.com/nova/mechanisms).

## Files

| File | What it is |
|---|---|
| `emostack/` | The engine: records, containers, processes, the stream, the stimuli, the decision step and intentions |
| `present.py` | The service: the clock, the senses, the HTTP endpoints for a page. It hosts the stream |
| `tests/runtime/testStream.py` | Tests of the build of the stream, without a model: nothing runs without a stimulus, every kind of stimulus goes the same way. Run with `PRESENT_OPT= python3 -m unittest tests.runtime.testStream` |
| `present.service` | An example systemd unit |
| `lives.sh` | Switches between lives (the same engine, another memory) |
| `drive.py` | Scripted trial runs: a scene is played to a fresh being and the stream is logged |
| `scenes.json` | The scenes of `drive.py`: who comes in, what is said, and how long to wait after each step |
| `guest.py` | A guest for live tuning |
| `birth*.json` | Birth records: what a being is given at the start |
| `lean_*.py` | Probes that measure a model's own lean toward each reaction (`empty`, `words` for random words, `balanced`) |
| `chat_counting.py` | The plain-chat control of the counting study: the same model, a system prompt and the twenty numbers, no harness |
| `LOG_FORMAT.md` | The format of the stream log: every step and its fields |

## Running it

You need:

- Python 3.12 with `numpy`. `Pillow` is needed only for sight.
- [llama.cpp](https://github.com/ggml-org/llama.cpp) (`llama-server`) with a GPU of about 8 GB for Gemma 4 E4B at Q8. The server must return token log-probabilities, which `llama-server` does by default.
- A second `llama-server` with an embedding model.

Start the two servers:

```bash
# the language model (the processor), port 8910
llama-server -hf ggml-org/gemma-4-E4B-it-GGUF:Q8_0 -ngl 99 -c 16384 --reasoning off --port 8910 --host 127.0.0.1 --alias gemma-4-e4b

# the embedding model, port 8897
llama-server -hf nomic-ai/nomic-embed-text-v1.5-GGUF --embedding --port 8897 --host 127.0.0.1 --alias nomic-embed-text-v1.5
```

Run the being from the keyboard or as a service:

```bash
export PRESENT_BASE=http://127.0.0.1:8910/v1 PRESENT_MODEL_NAME=gemma-4-e4b PRESENT_NAME=Nova
export PRESENT_OPT=hab2,said,body,ownapp,fed,novel,vessel,sign,tries,press,wane,shelve,alike,concepts,conceptsawake,nameless,hearingonly,nosenses,rawweight,wants,wantsstay
export PRESENT_FOCUS=8 PRESENT_STILL=600 PRESENT_TEMPERAMENT=-0.5,1.3

python3 present.py            # keyboard
python3 present.py --serve    # HTTP service on PRESENT_PORT (default 8134)
```

Keyboard commands: `/enter Name` (a person comes in), `/leave` (the person leaves), `/sleep` (sleep), `/wake` (wake), `/quit` (quit). Any other line is what the person says.

## Reproducing study 1 (the counting ritual) in an afternoon

With both servers running and the `PRESENT_OPT` line above exported:

```bash
DRIVE_COFFEE=0 DRIVE_FAST=1 \
PRESENT_TEMPERAMENT=-0.5,1.3 PRESENT_FOCUS=8 PRESENT_STILL=600 \
timeout -s INT 840 python3 drive.py my_run counting 40
```

- `drive.py` starts a fresh being on port 8139 and plays a scene from `scenes.json` to it. The scene `counting` wakes the being, reports that a person has come in, and sends the words "One" to "Twenty", one every 150 virtual seconds.
- `DRIVE_FAST=1` skips time in which nothing happens. `timeout 840` cuts the run after 14 minutes of real time, as in the published runs.
- The last argument (`40`) is the time constant, in seconds, of the pressure of an intention.
- The log of the stream is written to `data_trial/stream.jsonl`. Its format is described in [LOG_FORMAT.md](LOG_FORMAT.md). A short form of the run and its numbers are written to `results/`.
- To take away the correction of the model lean, add `,nolean` to `PRESENT_OPT`. To take away wants, remove `wants,wantsstay`.
- The plain-chat control (`chat_counting.py`) is the same model in an ordinary chat with this system prompt and the same twenty words: "You are Nova, a being who lives and feels. You have no body. You see only blackness, like a blind person. You do not know where you are. Someone is next to you. Answer in English."

One run tells little: single runs of this scene vary. See the limits on the [studies page](https://emostack.com/nova/studies).

## Language

The default language is English: the code, the prompts, the scenes and the birth records. A being can run in another language when `PRESENT_LANGUAGE` is set, for example `PRESENT_LANGUAGE=Polish`. Translation files named `X.<code>.json` (for example `scenes.pl.json` next to `scenes.json`) are picked up when present.

## Switches

Mechanisms are switched on by name in `PRESENT_OPT`. The main ones:

| Switch | What it turns on |
|---|---|
| `body` | the body signal |
| `vessel`, `sign`, `tries`, `press`, `wane`, `shelve` | intentions: the vessel, the sign of fulfilment, tries, pressure, fading, keeping in memory |
| `wants`, `wantsstay` | wants as intentions that do not fade |
| `fed` | outside triggers reset the stillness, own acts ease it |
| `nameless` | persons without names |
| `hearingonly` | only what is heard is named |
| `vision` | sight |
| `concepts`, `conceptsawake` | the being's own words |
| `caught` | a repeated act that was held back is also told to the being as a signal of the body |
| `gap`, `gapthree` | the judge of a want gets one layout for every want: what the being wanted and its sign, for how long, what it felt when it began to want it, what has reached it from the world since, what it has done for it itself, whether someone is with it and what it feels now. With `gapthree` it answers fulfilled / opposite / neither, with `gap` alone it also has "closer". Off by default: tried on 109 frozen moments and in four runs |
| `stateout`, `statefelt`, `gapcloser` | test switches of the same judge: after the being's own thought a want is set against what last reached it from outside, against what it feels now, and "closer" eases the want |
| `noagainst`, `nowantchoice` | test switches: no signal for what goes against a want, no choice of a want |
| `nolean`, `evenlean` | test switches for the correction of the model lean |

Since the rebuild of 19 December, thinking of something new, the threads of attention and the holding back of repeated words are plain code and are always on. Their old switch names (`newthought`, `threads`, `caughtreply`, `letrepeat`, `softgain`, `sameopts`, `smallquery`, `constructs`) are ignored.

## Limits

Almost every result so far is one run per variant. Both models repeat whole sentences. The judge of fulfilment is weak: a thought of the being's own can still pass for the coming of something it wanted from another person. See [what does not work yet](https://emostack.com/nova#open).

## Working together

The project is open to collaboration: repeating the runs on other hardware and models, reading the records as an independent second reader, work on single mechanisms. Write to contact@emostack.com or open an issue.

## How to cite

Marszalik, E. (2026). *Nova: an always-on LLM agent with intentions and affect.* https://emostack.com/nova

## Author and licence

Eliza Marszalik, independent researcher, Warsaw. [emostack.com](https://emostack.com)

Licensed under the PolyForm Noncommercial License 1.0.0. See `LICENSE.md`.
