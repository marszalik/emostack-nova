# The stream log

The service writes everything that goes through the stream of the being to one file. The file is `stream.jsonl` next to `present.py`, or the path set in `PRESENT_LOG`. `drive.py` writes it to `data_trial/stream.jsonl`.

Each line is one JSON object:

```json
{"t": 152.3, "step": "hears", "what": "One.", "from": "Eliza"}
```

- `t` is the time in seconds since the start of the service.
- `step` is the name of the step.
- The other keys are the fields of that step. Field names are in camelCase. Values are data or plain English.

The service also keeps the last records in memory for a page (`/events`). There each record has two more keys: `id`, a number that always grows, and `state`, the state of the being at that moment (`feeling`, `face`, `valence`, `strength`).

## Steps and fields

| Step | What it records | Fields |
|---|---|---|
| `start` | The service starts | `model`, `modelName`, `database` |
| `service` | The HTTP service is up | `port` |
| `end` | The service stops | `calls`, `perMinute` |
| `birth` | A new being gets her birth records | `records` (number), `file` |
| `memory` | Records were loaded into memory from the panel | `records` (number) |
| `wants` | Wants were recognised in memory | `found` (number), `records` (number) |
| `wakes` | The being wakes | |
| `fallsAsleep` | The being falls asleep | |
| `asleep` | Words came while she was asleep, so she did not hear them | `what` |
| `nobodyHere` | Words came while nobody was with her | `what` |
| `presence` | A person comes in or leaves | `who`, `arrived` (true or false) |
| `hears` | Words that she hears | `what`, `from` |
| `says` | Words that she says | `text`, `to` |
| `caughtRepeat` | Words that repeated earlier words and were held back | `text`, `to` |
| `perceives` | A stimulus as she takes it in, with the feeling | `what`, `feeling`, `valence`, `intensity`, `waiting` |
| `feeling` | A feeling | `what`, `about`, `valence`, `intensity` |
| `decision` | The decision step: the spread of the model, the arithmetic of the harness, the reaction drawn | `after`, `reaction`, `options`, `intentions`, `model`, `final`, `lean`, `habituation`, `damp`, `closed`, `bringsNew`, `threshold`, `likeness`, `alikeLately`, `stimuli`, `byHarness` |
| `wantChoice` | The choice of the want that she turns to | `after`, `chose`, `wants`, `weights`, `spread` |
| `thread` | The question whether her attention leaves what it is on | `turned`, `share`, `chance`, `alikeLately`, `to`, `spread`, `what`, `chose`, `wants`, `wantSpread` |
| `intention` | An event in the life of an intention | `event`, `text`, `action`, `what`, `weight`, `age`, `returned`, `open`, `sign`, `kept`, `came`, `p`, `did`, `doing`, `tries` |
| `heldBack` | An act that was held back | `why`, `what` |
| `aim` | What came up in the inner stream before the words | `thought`, `want`, `do`, `recall`, `pulled` |
| `thought` | A thought | `thought`, `feeling`, `conclusion`, `own`, `bringsNew`, `construct`, `constructText`, `reaction`, `what`, `threshold`, `stopped`, `action`, `follows`, `followsText` |
| `searchesMemory` | She searches her memory | `what` |
| `asksWorld` | She asks the world | `what` |
| `pauses` | She pauses | `what` |
| `searchedWeb` | A search of the web was done | `what`, `found`, `source` |
| `face` | The face shown on a page | `what` (a face id) |
| `construct` | A cognitive construct was made | `what`, `fromThought` |
| `chainStopped` | A chain of thoughts was stopped | `why` |
| `concept` | An event in the life of a concept | `event` (`named`, `formed`, `knows`, `joined`, `linked`), `what`, `content`, `to`, `records` |
| `night` | The night after falling asleep | `joined` (number), `forgotten` (number), `seconds` |
| `folding` | Thoughts were folded into the memory of the day | `thoughts` (number), `seconds` |
| `run` | One run of the stream | `after`, `stimuli`, `reaction`, `seconds` |
| `image` | An image arrived, or was rejected | `file`, `seconds`, `how`, `rejected` |
| `coffee` | The pace of the clock was set | `cups` (number) |
| `temperament` | The temperament was set | `what` |
| `names` | Whether she is given the names of persons | `given` (true or false) |
| `language` | The language was set | `what` |
| `error` | An error | `what`, `trace` |

A step does not always carry all of its fields.

## Inside some fields

The items of `intentions` in a `decision` record have the fields `text`, `action`, `weight`, `pressure`, `sinceAct` and `reaches`.

The field `about` of a `feeling` record starts with a prefix that says where the feeling came from: `new: `, `caught: `, `fulfilled: `, `clock: ` or `against: `. A feeling written by another process has the name of that process in `about`.

The face ids are `curiosity`, `tenderness`, `fear`, `distrust`, `joy`, `amusement`, `sadness`, `calm`, `longing`, `relief`, `resentment`, `withdrawal`, `embarrassment`, `pensiveness`, `surprise`, `anger` and `tiredness`.
