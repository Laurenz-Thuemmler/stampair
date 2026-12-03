# Stampair

**Can these two recorded sensor streams actually meet your pairing budget?**

Stampair counts how many frames can be paired **once each**, in order, within a timestamp tolerance. It also finds the **smallest tolerance** that can reach your coverage target. Use it before tuning a live synchronizer, comparing trajectories, or accepting a new dataset into a robotics pipeline. Python 3.10+, no runtime dependencies, no ROS installation.

![Example alignment report for two synthetic sensor streams](docs/example.svg)

## Try it from the checkout

```sh
python3 -m stampair examples/left.csv examples/right.csv --tolerance-ns 3000000 --coverage 95
```

```text
5 pairs at ±3000000 ns
  left: 5/6 matched; longest unmatched run: 1 samples
  right: 5/6 matched; longest unmatched run: 1 samples
Target missed (6/6 required, basis: shorter); minimum tolerance: 13000000 ns
```

Five matches fit inside 3 ms. The sixth requires relaxing the bound to 13 ms. **That does not mean you should relax it:** if your application permits only 3 ms, the data fail the requested coverage. Inspect which frames were used rather than trusting the percentage alone.

```sh
mkdir -p out
python3 -m stampair examples/left.csv examples/right.csv --tolerance-ns 3000000 \
  --pairs out/witness.csv --svg out/timing.svg --json
```

For a real recording and reproducible numbers see [the case study](docs/case-study.md). For the reviewed alternatives, matching proof and limits see [the method](docs/method.md).

## Use your own recording

- Export **one ordered CSV per stream**. Supply a header and a column of signed integer nanoseconds on a **common clock**. The first column is used unless you specify `--left-column` or `--right-column`. A EuRoC-style `#timestamp [ns]` is a header, not a comment.
- Equal timestamps represent distinct rows. Backwards timestamps, malformed rows and floating-point seconds are rejected; the tool will not silently reorder a recording or round epoch timestamps.
- `--coverage 99.5` uses an exact percentage and rounds the required **count up**. The default denominator is the shorter stream. Use `--basis left` to require coverage of the left stream, even if it is much faster. An impossible count yields `null` for minimum tolerance in JSON.
- Add `--check` for ingestion CI: `0` means target met, `1` means target missed, `2` means bad input or output error. Without `--check`, a successfully generated report exits `0` even when the target is missed. Output files must not already exist.
- The witness CSV uses zero-based **data row indices**, not physical CSV line numbers. The residual is `right_ns - left_ns`. Matched counts are optimal; residuals and unmatched runs describe this particular witness, not every optimal pairing.
- Add `--audit-ambiguity --json` to report zero-based index pairs shared by **every** maximum-cardinality alignment (`forced_pairs`) and those in **some but not all** (`optional_pairs`). Without `--json`, the audit prints summary counts. The audit is opt-in and does not change the witness. It refuses inputs with more than 100,000 eligible candidate edges by default; see the [audit proof and limits](docs/method.md#ambiguity-audit).

Install into a virtual environment with `python -m pip install .` for the `stampair` command. To run the offline tests: `python -m unittest discover -s tests -v`.
