# Contributing

Thank you for helping. A few rules keep this library useful for everyone.

1. Every change ships with tests. Run `pytest` and `ruff check src tests` before you open a pull request.
2. Never commit real trading-partner data. Fixtures use made-up names, part numbers and control numbers.
3. New transaction sets are plugins. Add them under `src/x12kit/sets/` with a round-trip test, or publish them in your own package with an entry point.
4. Keep the core free of dependencies. Optional features go behind an extra, like `[as2]`.
5. Write plain error messages that say what is wrong and how to fix it.
