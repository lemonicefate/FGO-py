# OCR and attack/card-selection reliability

- Stage counters normalize OCR glyphs I, i, l and | to 1.
- Current and total stage are read from the same frame; invalid or inconsistent values are rejected with bounded retries.
- Attack retries only while the Attack button is still visible; unmatched card colors stop after a bounded number of attempts.
- Other OCR uses are unchanged.

Run offline regression tests from the repository root with the locked environment:

```sh
uv run --no-sync python scripts/check_headless.py
node --test tests/test_headless_browser.cjs
```

The checks use fixtures, not live gameplay. Consistent but incorrect OCR values remain possible. The experimental image fallback on the independent OCR branch is not included in this MVP.

For installation or updating, use [the current cross-platform instructions](docs/web-ui-uv-install.md). The historical portable updater is retained for its original local branch only; it is not the recommended updater for this release.
