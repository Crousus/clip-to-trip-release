# Evaluation

The analysis behind the evaluation chapter. These scripts read the corpus and the
TripAdvisor comparison, compute every reported number, and draw every figure. The
chapter loads its numbers from one file, `eval_stats.json`, so the text and the data
cannot drift apart.

Scripts whose names start with an underscore are internal steps of the
TripAdvisor match-audit. The others are the headline analyses.

## Main analyses

- `eval_stats.py` reads the corpus and the TripAdvisor comparison and writes
  `eval_stats.json`. This is the single source for the numbers in the chapter.
- `eval_figures.py` draws the chapter figures from the same `eval_stats.json`.
- `verified_rate_strict.py` recomputes the strict-verified gate across all six
  datasets with a deterministic rule, so the verification rate is reproducible from
  the cached `confidence` value.
- `locality_geo.py` computes the geographic spread of the country-corpus places
  across major cities.
- `match_validation_sample.py` and `match_validation_sampler.py` draw the stratified
  pair samples used to validate the CTT-to-TripAdvisor matching.

## TripAdvisor match-audit

The distinctiveness results depend on judging which CTT places match a TripAdvisor
entry. The underscore scripts run that audit, roughly in this order:

1. `_build_agent_match_verdicts.py` assigns a verdict (correct, partial, wrong, or
   unsure) to every accepted CTT-to-TripAdvisor pair across the full population.
2. `_apply_agent_match_verdicts.py` applies those verdicts to the match rows.
3. `_better_ta_match_candidates.py` and `_consolidate_better_ta_reviews.py` find and
   fold in better TripAdvisor candidates for the wrong or partial pairs, and
   `_apply_better_ta_corrections.py` writes the corrections.
4. `_apply_maps_based_verdict_corrections.py` fixes pairs that the assigned Maps
   place already resolves.
5. `_augment_assigned_maps_places.py` and `_augment_full_agent_maps_places.py` add
   the assigned Maps place fields to the verdict sets.
6. `_human_match_validation.py` holds the human-labelled subset used to calibrate the
   agent; `_match_review.py` and `_full_match_review.py` are the review helpers.
7. `_refresh_verdict_metadata.py` re-derives metadata for the final verdict file.

## Cached results

The result JSON files are included so the numbers reproduce without re-running the
whole audit. `eval_stats.json` is the canonical output. The larger files
(`ta_match_agent_verdicts_full.json`, `ta_ctt_sanitized_matches_*.json`, and the
review inputs) are the cached match-audit state. They reference public video IDs and
place identifiers, not media.

## Dependencies and reproduction

The scripts read from the same MongoDB the pipeline writes to, and from the
TripAdvisor reference the `pipeline/tripadvisor_comparison/` code produces. To
regenerate the chapter inputs, run `eval_stats.py` and then `eval_figures.py`. The
match-audit only needs re-running if the underlying matches change.
