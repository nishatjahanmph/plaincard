"""plaincard - turn risk scores into plain-language outreach cards for frontline staff.

A score explains a model to an analyst. It explains nothing to a community
health worker or to the person that worker is about to call. plaincard takes a
scored CSV file and writes, for each person above a chosen level, a short card:

  - what the number means, as a simple frequency ("about 3 in 10 people ...")
  - the likely barrier, in everyday words, and the support to offer
  - a short script for the call, and a teach-back question

It also checks the wording itself: reading grade, and labels that should never
be said to a participant.

    plaincard cards scored.csv --id client_id --score risk -o cards.md
    plaincard check messages.json

Standard library only. The wording lives in a JSON file so that a program can
edit it and add other languages.
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys

__version__ = "0.1.0"

DEFAULT_MESSAGES = {
    "language": "en",
    "event": "miss the next visit",
    "frequency": "About {n} in 10 people with a similar record {event}.",
    "frequency_low": "Fewer than 1 in 10 people with a similar record {event}.",
    "staff_note": "This is a reason to reach out, not a judgment about the person. It can be wrong.",
    "opening": "Hello, this is {worker} from {program}. I am calling to see how you are doing and if we can help with your next visit.",
    "teach_back": "Just so I know I was clear, can you tell me when and where your next visit is?",
    "closing": "Thank you. You can call us at any time if something changes.",
    "barriers": [
        {"match": ["ride", "transport", "distance", "miles"],
         "label": "Getting to the visit may be hard.",
         "offer": "Ask if a ride, a bus pass, or a phone or video visit would help."},
        {"match": ["insur", "coverage", "medicaid"],
         "label": "Health coverage may have ended or changed.",
         "offer": "Offer help with the forms. Offer a visit with the benefits worker."},
        {"match": ["phone", "contact", "missing"],
         "label": "We may not have a working way to reach this person.",
         "offer": "Confirm the best phone number, a second contact, and the best time to call."},
        {"match": ["work", "schedule", "hours", "shift"],
         "label": "Visit times may clash with work or family duties.",
         "offer": "Offer an early, late, or weekend time."},
        {"match": ["language", "interpreter"],
         "label": "The person may need the visit in another language.",
         "offer": "Ask which language is best. Book someone who speaks it."},
        {"match": ["prior", "missed", "no_show", "previous"],
         "label": "Earlier visits were missed.",
         "offer": "Ask what got in the way last time and plan around it together."},
    ],
    "fallback": {"label": "No single reason stands out.", "offer": "Ask an open question: what would make the next visit easier?"},
    "never_say": ["high risk", "high-risk", "at risk", "flagged", "noncompliant", "non-compliant",
                  "failed", "no-show", "score", "algorithm", "model"],
}

PARTICIPANT_FACING = ("opening", "teach_back", "closing")


# ------------------------------------------------------------------ wording checks
def _syllables(word):
    word = re.sub(r"[^a-z]", "", word.lower())
    if not word:
        return 0
    groups = re.findall(r"[aeiouy]+", word)
    n = len(groups)
    if word.endswith("e") and not word.endswith(("le", "ee")) and n > 1:
        n -= 1
    return max(1, n)


def reading_grade(text):
    """Flesch-Kincaid grade level (English). An estimate, not a test with readers."""
    clean = re.sub(r"\{[^}]*\}", "name", text)
    sentences = [s for s in re.split(r"[.!?]+", clean) if s.strip()]
    words = re.findall(r"[A-Za-z']+", clean)
    if not sentences or not words:
        return 0.0
    syl = sum(_syllables(w) for w in words)
    return round(0.39 * len(words) / len(sentences) + 11.8 * syl / len(words) - 15.59, 1)


def check_messages(msgs, max_grade=6.0):
    """Return a list of wording problems."""
    problems = []
    never = [w.lower() for w in msgs.get("never_say", [])]
    spoken = [(k, msgs.get(k, "")) for k in PARTICIPANT_FACING]
    spoken += [(f"barrier offer '{b.get('label', '')}'", b.get("offer", "")) for b in msgs.get("barriers", [])]
    spoken.append(("fallback offer", msgs.get("fallback", {}).get("offer", "")))
    for key, text in spoken:
        if not text:
            problems.append(f"{key}: empty")
            continue
        low = text.lower()
        for w in never:
            if re.search(r"(?<![a-z])" + re.escape(w) + r"(?![a-z])", low):
                problems.append(f"{key}: contains '{w}', which should not be said to a participant")
        if msgs.get("language", "en") == "en":
            g = reading_grade(text)
            if g > max_grade:
                problems.append(f"{key}: reading grade {g} is above {max_grade}")
    for key in ("frequency", "frequency_low"):
        if "{event}" not in msgs.get(key, ""):
            problems.append(f"{key}: must contain {{event}}")
    if "{n}" not in msgs.get("frequency", ""):
        problems.append("frequency: must contain {n}")
    return problems


# ------------------------------------------------------------------ cards
def frequency_statement(risk, msgs):
    n = int(round(risk * 10))
    if n < 1:
        return msgs["frequency_low"].format(event=msgs["event"])
    return msgs["frequency"].format(n=min(n, 9) if risk < 0.95 else 10, event=msgs["event"])


def match_barriers(reasons, msgs):
    found = []
    for reason in reasons:
        low = (reason or "").lower()
        if not low:
            continue
        for b in msgs["barriers"]:
            if any(k in low for k in b["match"]) and b not in found:
                found.append(b)
                break
    return found or [msgs["fallback"]]


def make_card(person_id, risk, reasons, msgs, worker="[your name]", program="[program]"):
    return {
        "id": person_id,
        "what_it_means": frequency_statement(risk, msgs),
        "staff_note": msgs["staff_note"],
        "barriers": [{"label": b["label"], "offer": b["offer"]} for b in match_barriers(reasons, msgs)],
        "script": [msgs["opening"].format(worker=worker, program=program), msgs["teach_back"], msgs["closing"]],
    }


def build_cards(rows, id_col, score_col, reason_cols, msgs, min_risk=0.3, limit=None, **kw):
    picked = []
    for line, r in enumerate(rows, start=2):
        try:
            risk = float(r[score_col])
        except (KeyError, ValueError) as exc:
            raise ValueError(f"line {line}: '{score_col}' must be a number between 0 and 1") from exc
        if not 0.0 <= risk <= 1.0:
            raise ValueError(f"line {line}: '{score_col}' must be between 0 and 1")
        if risk >= min_risk:
            picked.append((risk, r))
    picked.sort(key=lambda t: -t[0])
    if limit:
        picked = picked[:limit]
    return [make_card(r.get(id_col, ""), risk, [r.get(c, "") for c in reason_cols], msgs, **kw) for risk, r in picked]


def cards_markdown(cards):
    out = ["# Outreach cards", "",
           "For program staff only. Do not read the first two lines of a card to the participant.", ""]
    for c in cards:
        out += [f"## {c['id']}", "", f"**What the number means:** {c['what_it_means']}", "", f"*{c['staff_note']}*", "",
                "**Likely barrier and what to offer:**"]
        out += [f"- {b['label']} {b['offer']}" for b in c["barriers"]]
        out += ["", "**Call script:**"] + [f"{i}. {s}" for i, s in enumerate(c["script"], 1)] + [""]
    return "\n".join(out)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="plaincard", description=__doc__.splitlines()[0])
    ap.add_argument("--version", action="version", version=__version__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("cards", help="write outreach cards from a scored CSV file")
    p.add_argument("data"); p.add_argument("--id", required=True); p.add_argument("--score", default="risk")
    p.add_argument("--reasons", default="reason_1,reason_2", help="comma-separated reason columns")
    p.add_argument("--min-risk", type=float, default=0.3); p.add_argument("--limit", type=int)
    p.add_argument("--messages", help="JSON wording file (default: built-in English)")
    p.add_argument("--worker", default="[your name]"); p.add_argument("--program", default="[program]")
    p.add_argument("--format", choices=("markdown", "json"), default="markdown"); p.add_argument("-o", "--out")
    p = sub.add_parser("check", help="check the wording file for reading level and labels")
    p.add_argument("messages", nargs="?"); p.add_argument("--max-grade", type=float, default=6.0)
    p = sub.add_parser("messages", help="print the built-in wording as JSON, to edit")
    a = ap.parse_args(argv)

    def load(path):
        if not path:
            return DEFAULT_MESSAGES
        with open(path, encoding="utf-8") as f:
            return {**DEFAULT_MESSAGES, **json.load(f)}

    if a.cmd == "messages":
        print(json.dumps(DEFAULT_MESSAGES, indent=2, ensure_ascii=False))
        return 0
    if a.cmd == "check":
        problems = check_messages(load(a.messages), a.max_grade)
        print("\n".join(problems) if problems else "Wording passes the checks.")
        return 1 if problems else 0
    try:
        with open(a.data, newline="", encoding="utf-8-sig") as f:
            rows = list(csv.DictReader(f))
        cards = build_cards(rows, a.id, a.score, [c for c in a.reasons.split(",") if c], load(a.messages),
                            a.min_risk, a.limit, worker=a.worker, program=a.program)
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    text = json.dumps(cards, indent=2, ensure_ascii=False) if a.format == "json" else cards_markdown(cards)
    if a.out:
        with open(a.out, "w", encoding="utf-8") as f:
            f.write(text + "\n")
        print(f"{len(cards)} cards -> {a.out}")
    else:
        print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
