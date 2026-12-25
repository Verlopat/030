# Consequence-bound technical signing review

A deterministic technical review of canonical transaction and ERC-2612 typed-data requests against independently supplied structured intent and registered fixture state. The original controlled-study platform is retained as a separate optional mode. No live wallet, deployed EVM, signature verification, or claims about human behavior.

## Requirements and execution

Python 3.12, Git, and the dependencies in requirements.txt. The verified host used Python 3.12.16; FastAPI is used rather than Flask because the runtime lacked Flask. Dependency pins are direct versions, not a fully resolved lock.

```bash
git clone https://github.com/Verlopat/030.git
cd 030
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python3 Main.py
python3 -m unittest -v
```

The default run executes the new technical evaluation (100 seeded cases per stratum, 12,500 cases and seven methods) in a new output/technicalN directory. Run `python3 Main.py --reps 10` for a smaller check. Output contains per-case decisions and latency, scenario/family summaries, state-effect comparisons, 17 adapted external regression checks, repeated scaling measurements, manifests and environment. The corpus is generated from code with a fixed seed; it is synthetic, intentionally enriched for one-factor faults, and not a population sample. The separately authored ledger-style oracle is not an independent EVM or external ground truth.

Use `python3 Main.py --legacy-study` for the older run, which validates 72 authored fixtures (54 development, of which 48 are the balanced main set, plus 18 ablation). It produces an incrementing output/testN directory with field-level semantic comparisons, a 30-batch benchmark, schedules, environment and summary. The benchmark renders B1/B2/P1 for each of the 48 main scenarios after three warmups. RSS is Linux process high-water mark, not a separately measured process tree. Hosted power and thermal conditions are not controlled. The reference corpus is independently unreviewed: zero mismatches establishes internal consistency only. All fixtures are fictional.

## Technical evaluator

- technical.py: strict envelope parsing, contract-profile context binding, snapshot state, structured intent, and digest-bound decision/effect.
- transition_oracle.py: separately implemented reference ledger, based on the standards and selected upstream test behavior.
- technical_cases.py: seeded case construction and independent mutation labels.
- external_cases.py: adapted assertions from OpenZeppelin v5.4.0 (not upstream execution).
- technical_eval.py: comparative and ablation evaluation, scaling, and raw evidence.
- test_technical.py: regression, binding, and 5,000 parser-mutation checks.

An ALLOW only means that the declared modeled request satisfies the supplied structured intent at the trusted snapshot. It is not a guarantee of transaction success or security. A permit effect is conditional on valid signing and later submission; its deadline does not expire its eventual allowance. The request SHA-256 binds canonical JSON, not the EIP-712 signature or on-chain transaction bytes. The model excludes arbitrary contracts, nonstandard tokens, proxy upgrades, network state changes, gas, signature validity and real chain execution. A fixture code ID is not a bytecode hash. Selector and ABI baselines are constructed heuristics, not measurements of commercial wallets. Read the raw decision results as controlled counts, not real-world rates.

Published run evidence includes raw CSV files compressed with gzip and stored as Base64 text (decode with `base64 -d file.csv.gz.b64 | gzip -d > file.csv`); the entire deterministic evaluation can be regenerated with the default command.

## Legacy study UI

```bash
python3 Main.py --serve
```

Open http://127.0.0.1:8000. Collection is disabled by default. Before collecting real data, secure the applicable review determination, obtain independent semantic review, finalize the consent materials, verify all question/condition fidelity, complete the separate pilot, review the planning power analysis and freeze the protocol. Collection is local only; it is not a hardened public service. The included consent text is a generic starting point, not institutionally approved consent.

To authorize local collection, set STUDY_REVIEW_APPROVED=yes and STUDY_INVITE_HASHES to comma-separated SHA-256 hashes of investigator-issued unique cryptographically random invite codes. Then execute `python3 Main.py --serve --collect`. Keep participant invitations separate from behavioral records. Do not commit the environment variables or database. E2 and E3 use randomized balanced schedule blocks; unique invitation codes prevent repeat use of one code, not duplicate participation under multiple codes. Issue one code per eligible participant. The cookie resumes the session in the same browser. Withdrawals are excluded from analysis; implement institutionally required deletion/retention procedures before collection. E4 opens on days 3–7 after session start; a separate invitation/contact process is needed.

## Power planning

Run `python3 Main.py --power` to execute 54 configurations with 2,000 simulated studies each. The simulated effects are nominal and clipped, not measured population quantities. The discrete paired sign-flip tail is exact here instead of Monte Carlo, eliminating its sampling error while evaluating the same null and Holm family. Review and freeze inputs after the pilot; these planning estimates are not participant findings.

## Analysis

```bash
python3 Main.py --analyze --db private/study.sqlite
```

The analysis refuses missing databases. It validates stimulus hashes, derives participant-level M1–M5, recall scores for E4, paired percentile bootstrap intervals (5,000 resamples), sign-flip p-values (99,999), Holm corrections, and false-rejection/time margin criteria. Data collection and analysis code are not empirical findings. Tests use disposable mock responses solely for functional verification. No participant responses are shipped. Raw decision events and confidence/comprehension answers are stored in SQLite with server timestamps.

## Conditions and limits

B1 exposes technical fields; B2 adds trigger-based caution; P1 adds consequence fields; A1 removes explicit persistence and A2 removes asset-consequence text; A3 aliases B2. ERC-20 transfer and approval, ERC-2612 fixture permits, NFT operator and individual NFT approval, and ordinary fixture messages are supported. Unknown methods fail explicitly. The scope of a permit submission deadline is not the lifetime of the resulting allowance. The maximum uint256 is effectively unlimited, not mathematically infinite. Approval behavior assumes the declared fixture ABI; fee-on-transfer, proxy behavior, arbitrary custom dApps and real chain state are out of scope.

The present release is a technical research implementation, not a completed human study. E1 author-authored checks and benchmark run locally, but the specified laptop/independent reviewer are unavailable. E2, E3, E4, pilot recruitment, pilot-informed power/protocol freeze and ethics clearance are outstanding. The current analysis includes conditional schedule-randomization sensitivity (conditional on realized eligible subset/block membership), but lacks component-specific graphical panels, calibration cluster intervals, and full attrition sensitivity; do not treat it as a frozen confirmatory analysis. Fresh installation from an external package registry was not tested. No observed security/usability effect is claimed.

## Files
- Main.py: run orchestration and technical measurements.
- semantics.py: validation, fixture ABI matching, extraction and renderers.
- corpus.py, data/corpus.json: corpus and schedules.
- study.py, study.html: local study app, event persistence and follow-up.
- analysis.py: observed-data processing and paired estimators.
- test_project.py: semantic, schedule, statistical and session integration tests.
