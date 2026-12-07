# Detecting Scientific Conflicts with Prompting: Report

**Assignment 1 (Prompting)** · Pfirsching · <https://github.com/F-J-S-P/GenAI>

## 1. Paper pairs

I asked **ChatGPT** (with its search plugins) to fill a table of disagreeing paper pairs, one per conflict type from the assignment, on _mechanisms of action of psychoactive substances_, using only openly accessible sources. From the candidates I chose the three most convincing, checked that both PDFs are open, read the relevant sections, and wrote the gold labels (`gold/pair*.json`) myself before running any model.

| Pair | Papers                                                                                      | Gold type                   | Why it is a real disagreement                                                                                                                                                                                                                                                         |
| ---- | ------------------------------------------------------------------------------------------- | --------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 1    | Wallner et al. (2003) vs Borghese & Harris (2007): ethanol and δ-GABA<sub>A</sub> receptors | `replication_failure`       | A reports enhancement from 3 mM ethanol in _Xenopus_ oocytes. B used a closely similar protocol, varied the δ cRNA ratio, and found no low-concentration sensitivity (only non-selective effects at 30–100 mM).                                                                       |
| 2    | Zanos et al. (2016) vs Yamaguchi et al. (2018): ketamine metabolite (2R,6R)-HNK             | `contradictory_results`     | A argues HNK formation is necessary for ketamine's effect. B nearly eliminates HNK formation with CYP inhibitors and the effect of (R)-ketamine remains.                                                                                                                              |
| 3    | Williams et al. (2018) vs Yoon et al. (2025): ketamine plus naltrexone                      | `definition_scope_mismatch` | A (12 completers, treatment-resistant depression, single infusion, oral naltrexone) finds the response strongly attenuated. B (58 patients, MDD + alcohol use disorder, four weekly infusions, 380 mg IM naltrexone) finds no group difference. Population, dosing and design differ. |

## 2. Method

The LLM is **GitHub Copilot CLI 1.0.122 (default model)**; the model is not exposed and temperature cannot be set, so runs are not exactly reproducible. Input is the two **abstracts** (labelled Paper A/B), identical for both strategies. Prompts are sent non-interactively from an empty directory without tool permissions, so the model cannot read the gold labels.
Output is validated by the script (exactly the keys `conflicting_claim`, `conflict_type`, `explanation`; allowed category); all six runs parsed cleanly.

**Zero-shot** (`prompts/zero_shot.txt`)

**Structured** (`prompts/structured.txt`)

Full prompts and raw responses are stored in every file in `outputs/`.

## 3. Results

| Pair | Strategy   | Predicted type              | Type | Claim | Expl. (1–5) |
| ---- | ---------- | --------------------------- | ---- | ----- | ----------- |
| 1    | zero-shot  | replication_failure         | ✅   | ✅    | 4           |
| 1    | structured | replication_failure         | ✅   | ✅    | 5           |
| 2    | zero-shot  | contradictory_results       | ✅   | ✅    | 5           |
| 2    | structured | methodological_disagreement | ❌   | ✅    | 3           |
| 3    | zero-shot  | definition_scope_mismatch   | ✅   | ✅    | 4           |
| 3    | structured | definition_scope_mismatch   | ✅   | ✅    | 4           |

Explanation scores are my manual judgement against my reference explanations. Pair 1 structured, like my gold label, says the abstracts do not establish the cause. Pair 2 zero-shot covers all three points of my reference (different ketamine form, different paradigms, CYP inhibitors raising parent-ketamine levels). Pair 3 explanations get population, regimen and design right but do not warn that "no difference" is not proof of equivalence. Zero-shot got 3/3 types and structured 2/3; every run found the right claim. With three pairs and one run each, this is no reliable ranking.

## 4. Failure cases

**Pair 2, structured: wrong type.** The model chose `methodological_disagreement` instead of `contradictory_results`. The prompt asks for method differences, and the model listed them (racemic vs (R)-ketamine, different assays, CYP inhibition) and treated them as the _cause_. The abstracts do not show that: they show opposite answers to "is HNK metabolism necessary?", and B explicitly contradicts the earlier claim. The categories overlap, and my gold explanation also notes that B's CYP inhibition is not a clean test, so the label is debatable. Still, the likely cause is the prompt steering the model towards the methods category.

**Pair 3, both strategies: details beyond the abstracts.** One output says "50 mg _oral_ naltrexone", the other "_long-acting injectable_". Neither is in the abstracts (they say "50 mg of naltrexone" and "intramuscular (IM) naltrexone (380 mg)"). The oral route matches my gold label, so the model's background knowledge was probably right, but the prompt said to use only the abstracts, and a wrong recalled detail would be hard to spot.

## 5. Can a conflict be identified from abstracts alone?

**Detecting it: mostly yes.** All six runs found the disputed claim and 5/6 the right type. In pair 1, B's abstract states the results "have not been obtained in other laboratories"; in pair 2, B concludes metabolism to HNK is "not necessary".

**Explaining it: no.** The evidence that decides _why_ the results differ is missing:

- **Pair 1:** the expression system and GABA concentration, ethanol responses at 30–300 mM, and B's check that the δ subunit was incorporated.
- **Pair 2:** A's key evidence (d2-ketamine and metabolite levels), plus B's doses, strains and tests, and the fact that CYP inhibitors raised parent (R)-ketamine exposure.
- **Pair 3:** naltrexone route and timing in A, B's response rates (93.8 %, 81.8 %, 86.7 %) and P-values, and A's very small interim sample. Telling real contradiction from scope mismatch needs these.

Assignment 2 should retrieve methods and results sections so that evidence like that in the gold labels can be found and cited rather than guessed.

## 6. AI tools used

- **ChatGPT:** proposed candidate pairs; I selected them and wrote all gold labels from the papers.
- **GitHub Copilot CLI 1.0.122:** produced all conflict predictions in `outputs/`.
- **Claude (Anthropic):** drafted this report and the README.
