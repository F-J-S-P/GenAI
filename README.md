# GenAI: Detecting Scientific Conflicts with Prompting (Assignment 1)

Tests how far prompting alone gets when an LLM is asked to find the disagreement between two scientific papers, given only their abstracts. There are three paper pairs and two prompting strategies, and the JSON outputs are compared against hand-written gold labels.

## Paper pairs

| Pair | Paper A | Paper B | Gold conflict type |
|---|---|---|---|
| 1 | Wallner, Hanchar & Olsen (2003), ethanol and δ-GABA<sub>A</sub> receptors | Borghese & Harris (2007) | `replication_failure` |
| 2 | Zanos et al. (2016), ketamine metabolites | Yamaguchi et al. (2018) | `contradictory_results` |
| 3 | Williams et al. (2018), ketamine plus opioid antagonism | Yoon et al. (2025) | `definition_scope_mismatch` |

Full titles, DOIs and evidence locations are in `gold/pair*.json`.

## Repository layout

```
.
├── assignments/1.md           # assignment text
├── data/
│   ├── metadata.json          # pair metadata
│   └── pair{1,2,3}_{a,b}.txt  # abstract of each paper
├── gold/pair{1,2,3}.json      # gold labels
├── prompts/
│   ├── zero_shot.txt          # strategy 1
│   └── structured.txt         # strategy 2
├── src/
│   ├── fetch_abstracts.py     # downloads the abstracts into data/
│   └── run_experiments.py     # runs both strategies on all pairs
├── outputs/                   # model outputs, one file per pair and strategy
├── report/                    # two-page report (REPORT.md)
└── requirements.txt
```

## Strategies

| Name | Description |
|---|---|
| `zero_shot` | Direct instruction. The model answers with a single JSON object. |
| `structured` | The model first extracts question, main finding and method for each paper, then compares them inside `<analysis>` tags, and finally returns the JSON inside `<answer>` tags. |

Both use the same abstracts and the same six categories: `contradictory_results`, `methodological_disagreement`, `replication_failure`, `definition_scope_mismatch`, `effect_size_disagreement`, `outdated_information`.

## Setup

```bash
git clone https://github.com/F-J-S-P/GenAI.git
cd GenAI
python -m venv .venv && source .venv/bin/activate   # Python 3.9+
pip install -r requirements.txt
```

The model is called through **GitHub Copilot CLI** (the outputs here were made with version 1.0.122):

1. Install the Copilot CLI and authenticate once (run `copilot` and log in, or export `COPILOT_GITHUB_TOKEN`). Never commit tokens.
2. Optional environment variables:
   - `LLM_MODEL=<model name>`: passed as `copilot --model`. If unset, the CLI default is used (as in the submitted runs).
   - `COPILOT_BIN=<path>`: use a copilot binary that is not on `PATH`.

## How to run

```bash
# (optional) re-download the abstracts into data/ (they are already committed)
python src/fetch_abstracts.py

# show which copilot binary, version and model will be used
python src/run_experiments.py --check

# print all prompts without calling the model
python src/run_experiments.py --dry-run

# run both strategies on all three pairs (existing outputs are skipped)
python src/run_experiments.py

# re-run selected pairs/strategies, overwriting their outputs
python src/run_experiments.py --pairs pair2 --strategies structured --force
```

Options of `run_experiments.py`: `--pairs {pair1,pair2,pair3}...`, `--strategies {zero_shot,structured}...`, `--force`, `--dry-run`, `--check`.

How a run works:

- Each prompt is built from a template in `prompts/` plus the two abstracts in `data/`, and sent with `copilot -p <prompt> -s` (non-interactive, answer only).
- The call is made from an **empty temporary directory** with no tool permissions, so the model cannot read repository files such as the gold labels.
- Failed calls are retried up to 3 times. If all fail, the script stops, and a re-run resumes because finished outputs are skipped.
- The response is validated: exactly the keys `conflicting_claim`, `conflict_type`, `explanation`, a `conflict_type` from the six allowed categories, and non-empty strings. A warning is stored if the explanation is not 2-4 sentences. The raw response is saved even if parsing fails, and the script exits with status 1.

The run writes six files to `outputs/`: `pair{1,2,3}_{zero_shot,structured}.json`, and prints a table of the predicted types.

## Output format

| Field | Meaning |
|---|---|
| `pair`, `strategy` | Pair and prompting strategy |
| `provider`, `model`, `cli_version`, `temperature` | Settings used (default Copilot CLI model; temperature is not configurable) |
| `timestamp` | UTC time of the run |
| `prompt` | Full prompt sent to the model |
| `raw_response` | Unprocessed model answer |
| `parsed` | Extracted JSON with `conflicting_claim`, `conflict_type`, `explanation` |
| `warnings`, `error` | Parsing problems, if any (`[]` and `null` in all submitted runs) |

For `structured` runs, `parsed` comes from the `<answer>` block of `raw_response`. The `<analysis>` block stays in `raw_response`.

## Reproducibility

- The Copilot CLI does not expose its model or temperature, so re-running will **not give identical text**. Types and claims should be mostly stable, but explanations will vary.
- The files in `outputs/` are the runs reported in the report (2026-12-07).
- Evaluation (type match, claim match, manual 1–5 explanation score) was done by hand against `gold/`. The results table is in the report.

## Results

| Pair | Strategy | Predicted type | Gold type | Type correct |
|---|---|---|---|---|
| 1 | zero_shot | replication_failure | replication_failure | ✅ |
| 1 | structured | replication_failure | replication_failure | ✅ |
| 2 | zero_shot | contradictory_results | contradictory_results | ✅ |
| 2 | structured | methodological_disagreement | contradictory_results | ❌ |
| 3 | zero_shot | definition_scope_mismatch | definition_scope_mismatch | ✅ |
| 3 | structured | definition_scope_mismatch | definition_scope_mismatch | ✅ |

See `report/REPORT.md` for the explanation scores, failure cases and discussion.
