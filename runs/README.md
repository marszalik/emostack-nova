# Runs

Logs of the runs behind the studies on [emostack.com/nova/studies](https://emostack.com/nova/studies). One file is one run. The being runs in Polish.

A `.jsonl` file is the log of the stream: one JSON object per line, with the virtual time in seconds (`t`), the step (`krok`) and its content. The main steps: `słyszy` (words heard), `MÓWI` (words said, in `tekst`), `myśl` (a thought), `decyzja` (a decision, with the model spread and the final spread over reactions), `intencja` (events of intentions), `uczucie` (a feeling written by the being). In these logs the scripted person is labelled `Eliza`, and `@p1@` is the sign the harness gives a person.

A `.md` file is a plain-chat control: the system prompt at the top, then the lines sent and the model's answers.

| Study | Files |
|---|---|
| 1. The counting ritual | `counting/chat_*.md` (plain chat, Gemma 4 E4B, 20 Nov), `counting/first_life_2026-11-20.txt`, `counting/without_wants_bonsai.jsonl`, `counting/without_wants_gemma.jsonl`, `counting/with_wants_bonsai.jsonl`, `counting/with_wants_gemma.jsonl`, `counting/with_wants_no_lean_correction_bonsai.jsonl` |
| 2. Silence | `silence/chat_silence.md` (plain chat, 19 Nov), `silence/slow_clock_*.jsonl` (seven runs of twelve minutes alone on the slow clock of stillness, 22 Nov) |
| 3. A provocation | `provocation/chat_provocation.md` |
| 11. The model lean over reactions | `lean/probe_empty.json`, `lean/probe_random_words.json`, `lean/probe_balanced.json` |
| 12. Full evening-out | `evening_out/counting_bonsai.jsonl`, `evening_out/counting_gemma.jsonl` |

Not included: the talk with a person from outside the project (study 5) and the runs of the second character (studies 6 and 12), because they hold other people's words or a story that is not public. The talk of study 4 is published as a page: [“I am rather a state”](https://emostack.com/nova/state).

The silence runs differ in one setting each: `base` (the settings of that day), `newthought`, `newthought_sensesnothing`, `zero_start_english`, `senses_as_is`, `senses_nothing`, `no_senses`.
