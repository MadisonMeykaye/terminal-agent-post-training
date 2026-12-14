# Historical implementation snapshots

These are allowlisted, sanitized files from the actual project. They preserve decisions and failure-handling code; they are not a self-contained replacement for the original machine image.

- `sft/`: native SkyRL entrypoint, callbacks and checkpoint management. Requires the recorded SkyRL stop-control/save integration and monitoring policy.
- `curation/`: native-protocol conversion, completion state machine, MinHash/contamination and behavior checks. Depends on frozen parser, tokenizer/mask scanner, source Parquet and human review ledgers.
- `preference/`: negative-only API construction, local repair and source-disjoint split preparation. Depends on the original source pool and serializer; credentials are not included.
- `dpo/`: original launch/training/preflight/reload/evaluation code and dependency lock. Historical machine paths are illustrative; use your own paths. The portable training entrypoint is `training/dpo/train.py`.

Source hashes and publication mapping are in `data/manifests/publication-provenance.json`. No historical script is invoked by the release validation or GitHub CI. In particular CI does not execute any trajectory commands or make paid model calls.
