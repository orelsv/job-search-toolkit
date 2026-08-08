# CV tailoring rules

Your CV is an HTML file you own. These rules bound what may change per vacancy.

## The minimal-tailoring rule

Per vacancy you may change **exactly two things**:

1. **The title line** — match the vacancy's job title.
2. **At most one project or skill swap** — bring forward the single most
   relevant proof, push one down.

Everything else stays. This exists because per-vacancy rewriting produced
churn without measurable benefit: every version has to be re-verified, and a
CV that changes shape each time cannot be compared across applications.

## Never change

- Facts: dates, employers, certification names and dates, language levels.
- Language levels must match what you answer in application forms. If the form
  asks about C1 and the honest answer is no, answer **no** — the mismatch
  surfaces at the first interview.
- Contact details and links.

## Length

One page. `scripts/verify.py --pages 1` enforces this; it is not a suggestion.

## After every change

```bash
uv run python scripts/verify.py --pdf out.pdf --html source.html --check-links
```

A failing check means the package does not get sent.
