# plaincard

Turn risk scores into plain-language outreach cards for frontline staff.

A score explains a model to an analyst. It explains nothing to a community health worker, or to the person that worker is about to call. `plaincard` takes a scored file and writes a short card for each person above a chosen level: what the number means as a simple frequency, the likely barrier in everyday words, the support to offer, and a short call script with a teach-back question.

It also checks the wording itself, so that no script labels a participant or is written above a sixth-grade reading level.

Python 3.9 or later. No other dependencies.

## Use

```
plaincard cards examples/scored.csv --id client_id --limit 20 --worker Ana --program "the Family Health clinic" -o cards.md
```

One card:

```
## C01471

What the number means: About 9 in 10 people with a similar record miss the next visit.

This is a reason to reach out, not a judgment about the person. It can be wrong.

Likely barrier and what to offer:
- Earlier visits were missed. Ask what got in the way last time and plan around it together.
- Getting to the visit may be hard. Ask if a ride, a bus pass, or a phone or video visit would help.

Call script:
1. Hello, this is Ana from the Family Health clinic. I am calling to see how you are doing and if we can help with your next visit.
2. Just so I know I was clear, can you tell me when and where your next visit is?
3. Thank you. You can call us at any time if something changes.
```

The input needs an identifier column, a risk column between 0 and 1, and optional reason columns (default `reason_1,reason_2`, as written by `dropoutwatch`). The example file is synthetic.

## Editing the wording

```
plaincard messages > messages.json      # print the built-in wording
plaincard check messages.json           # check an edited copy
plaincard cards scored.csv --id client_id --messages messages.json
```

The wording file holds the frequency sentence, the call script, and a list of barriers. Each barrier has keywords to match against the reason text, a plain label, and an offer. A program can change any of it or translate it.

`check` reports:

- script lines or offers that contain a label that should not be said to a participant ("high risk", "flagged", "noncompliant" and others in the `never_say` list);
- English wording above the reading grade set by `--max-grade` (default 6, Flesch-Kincaid estimate).

## Design choices

- Risk is stated as a frequency ("about 3 in 10"), not as a score or a percentage.
- The first two lines of each card are for staff only and say so.
- Cards are sorted from highest risk down; `--min-risk` and `--limit` set how many are written.
- When no reason matches a known barrier, the card says so and suggests an open question.

## Limits

- The built-in wording is a starting point. It has not been tested with community health workers or participants, and it should be before use.
- The reading grade is a formula for English text. It is not a substitute for testing with readers, and it does not apply to other languages.
- Barrier matching uses keywords in the reason text; it does not know why a person missed a visit.
- It has been tested on synthetic data only.

## Tests

```
python -m unittest -v
```

## License

MIT. See `LICENSE`.
