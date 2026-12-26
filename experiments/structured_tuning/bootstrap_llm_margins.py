"""Bootstrap the margin of tuned Jev over the best LLM of Kastrati et al. (2026) on each conference test set.

The best LLM is the highest of the paper's zero-shot and few-shot macro-F1 scores for the language. Its score stays
fixed, because we do not have the LLMs' predictions. The 95% intervals therefore cover only the sampling of test items
for Jev. The script writes the margins and their intervals to <results-dir>/bootstrap.csv.

uv run python -m experiments.structured_tuning.bootstrap_llm_margins
"""

import argparse
import os

import numpy as np
import numpy.typing as npt
import pandas as pd
from sklearn.metrics import confusion_matrix

from experiments.zero_shot.classify_sentiment import CONFERENCE_TEST_FILES, JEV_MODELS, LABELS


def macro_f1(confusions: npt.NDArray[np.int64]) -> npt.NDArray[np.float64]:
    """Macro-F1 (%) of each confusion matrix in an array of shape (resamples, labels, labels)."""
    correct = np.diagonal(confusions, axis1=1, axis2=2)
    gold_plus_predicted = confusions.sum(axis=2) + confusions.sum(axis=1)
    scores: npt.NDArray[np.float64] = 100 * (2 * correct / gold_plus_predicted).mean(axis=1)
    return scores


def main(results_dir: str, zero_shot_scores: str, few_shot_scores: str, resamples: int, seed: int) -> None:
    zero_shot = pd.read_csv(zero_shot_scores).set_index('language').add_suffix(' ZS')
    few_shot = pd.read_csv(few_shot_scores).set_index('language').add_suffix(' FS')
    llm_scores = zero_shot.join(few_shot)
    rng = np.random.default_rng(seed)

    rows = []
    for language in CONFERENCE_TEST_FILES:
        path = os.path.join(results_dir, f'{language.lower()}_01', JEV_MODELS[0], f'{language}.csv')
        predictions = pd.read_csv(path)
        confusion = confusion_matrix(predictions['gold'], predictions['prediction'], labels=list(LABELS))

        # Drawing items with replacement is the same as drawing the confusion matrix's cell counts from a multinomial
        items = len(predictions)
        resampled = rng.multinomial(items, confusion.ravel() / items, size=resamples).reshape(-1, *confusion.shape)

        tuned_jev = macro_f1(confusion[np.newaxis])[0]
        best_llm = llm_scores.loc[language].max()
        low, high = np.percentile(macro_f1(resampled), [2.5, 97.5]) - best_llm
        rows.append(
            {
                'language': language,
                'items': items,
                'tuned_jev': tuned_jev,
                'best_llm': best_llm,
                'best_llm_name': llm_scores.loc[language].idxmax(),
                'margin': tuned_jev - best_llm,
                'low': low,
                'high': high,
            }
        )

    margins = pd.DataFrame(rows).round(2)
    out_path = os.path.join(results_dir, 'bootstrap.csv')
    margins.to_csv(out_path, index=False)
    print(margins.to_string(index=False))
    print(f'Bootstrapped {len(margins)} languages with {resamples} resamples each; wrote {out_path}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('-r', '--results-dir', default='results/structured_tuning')
    parser.add_argument('-z', '--zero-shot-scores', default='experiments/zero_shot/paper_scores.csv')
    parser.add_argument('-f', '--few-shot-scores', default='experiments/few_shot/paper_scores.csv')
    parser.add_argument('-n', '--resamples', type=int, default=100_000)
    parser.add_argument('-s', '--seed', type=int, default=1)

    args = parser.parse_args()
    main(args.results_dir, args.zero_shot_scores, args.few_shot_scores, args.resamples, args.seed)
