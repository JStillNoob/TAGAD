# TAGAD model training and evaluation scores

Compiled November 20, 2026 from the saved evaluation files and the [model training summary](TAGAD_Model_Training_Summary.md). Results are shown as percentages rounded to two decimal places. Support is the number of labeled examples evaluated for a class.

| Component | Evaluation | Accuracy | Macro F1 | Other recorded scores |
| --- | --- | ---: | ---: | --- |
| YOLOv11n head detector V2 | SCUT-HEAD Parts A + B, 1,000 test images | — | — | Precision 91.05%, recall 87.32%, mAP@50 91.98%, mAP@50–95 45.91% |
| Rich state SVM, 25 features | Student Concentration, 5-fold near-duplicate-grouped CV | **95.50%** | **95.12%** | Per-class F1 below |
| Temporal attention SVM, 10 features | DIPSER, 5-fold subject-grouped CV | **77.55%** | **66.04%** | Weighted F1 78.03% |
| Final five-state TAGAD pipeline | Labeled classroom test | Pending | Pending | See the [classroom validation checklist](ENGAGEMENT_ACCURACY_IMPROVEMENT_CHECKLIST.md) |

Accuracy measures the share of correct predictions. Precision measures how many predictions of a label were correct. Recall measures how many actual examples of that label were found. F1 is the harmonic mean of precision and recall. Macro F1 gives each class equal weight. Weighted F1 weights each class by its support. For detection, mAP@50 uses an intersection-over-union threshold of 0.50, while mAP@50–95 averages AP across thresholds from 0.50 through 0.95.

## YOLOv11n head detection

The merged SCUT-HEAD dataset contained 4,405 images, with 2,543 for training, 862 for validation, and 1,000 for testing. The V2 configuration used a maximum of 50 epochs, 640-pixel input, batch size 16, and early-stopping patience 10. The test scores are in the summary table. The available summary does not record detector accuracy, detector F1, per-epoch loss, or numerical V1 results. MediaPipe Face Landmarker was used pretrained. [Training summary, sections 3–4](TAGAD_Model_Training_Summary.md#3-yolov11-head-detector-training)

## DAiSEE five-state SVM baseline

| Evaluation split | Clean samples | Mean valid feature extraction | Accuracy | Macro F1 |
| --- | ---: | ---: | ---: | ---: |
| Training | 5,199 | 99.95% | — | — |
| Validation | 1,345 | 99.84% | 24.39% | 21.09% |
| Test | 1,746 | 99.70% | — | — |

The five-geometry-feature baseline used custom TAGAD labels with ambiguous samples excluded. It was rejected. The source records feature extraction coverage on all splits and classification scores only for validation. [Training summary, section 5](TAGAD_Model_Training_Summary.md#5-daisee-experiment)

## Student Concentration five-source-state SVM

The 2,120-image source yielded 1,624 usable rows. Five-fold `StratifiedGroupKFold` used pHash groups at Hamming distance ≤1, with zero group overlap in the saved folds. Reliable person IDs were unavailable. Different groups can therefore still contain the same person. The scripts selected hyperparameters using the same fold scheme used for reporting, so the scores describe internal cross-validation.

| Feature set | Features | Grid-search macro F1 | Pooled accuracy | Pooled macro F1 |
| --- | --- | --- | --- | --- |
| Geometry 5 features | 5 | 89.39% | 89.53% | 89.41% |
| Rich 25 features | 25 | 95.09% | 95.50% | 95.12% |

| Fold | Test rows | Test groups | Geometry accuracy | Geometry macro F1 | Rich accuracy | Rich macro F1 |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 325 | 76 | 98.15% | 98.19% | 99.08% | 99.12% |
| 2 | 325 | 81 | 87.08% | 87.50% | 96.92% | 96.56% |
| 3 | 325 | 82 | 86.77% | 85.33% | 92.62% | 91.46% |
| 4 | 324 | 81 | 87.96% | 88.59% | 94.14% | 94.26% |
| 5 | 325 | 84 | 87.69% | 87.35% | 94.77% | 94.05% |

| Source label | Support | pHash groups | Rich SVM F1 |
| --- | ---: | ---: | ---: |
| Engaged | 347 | 101 | 98.29% |
| Confused | 369 | 76 | 96.39% |
| Bored | 331 | 73 | 90.51% |
| LookingAway | 359 | 109 | 98.90% |
| Drowsy | 218 | 45 | 91.50% |

The available threshold-1 records contain pooled accuracy and macro F1, fold scores, and the selected model’s per-class F1. They do not contain its per-class precision and recall, weighted F1, or confusion matrix. Attentive and Disengaged are final pipeline outputs, with no direct rows in this five-source-state report. [Training summary, sections 7–12](TAGAD_Model_Training_Summary.md#7-student-concentration--engagement-image-dataset)

## Earlier Student Concentration four-state runs

The original image-level random split used 1,136 training images, 244 validation images, and 244 test images. It reported 92.38% training CV macro F1, 93.44% validation accuracy, 93.16% validation macro F1, 94.67% test accuracy, and 94.53% test macro F1. The audit found 12 exact duplicate pairs and 30,668 near-duplicate pairs crossing splits. The near-duplicate pairs involved 1,599 of 1,624 images (98.46%). The random-split scores are historical leakage evidence.

The earlier four-fold grouped follow-up reported 38.09% grid-search macro F1, 42.12% pooled accuracy, and 42.11% pooled macro F1 on 1,624 examples. It used a different grouping and four output classes, with LookingAway and Drowsy combined as Disengaged.

### Original random-split test (leakage found)

| Class or average | Precision | Recall | F1 | Support |
| --- | --- | --- | --- | --- |
| Engaged | 94.23% | 94.23% | 94.23% | 52 |
| Confused | 93.10% | 96.43% | 94.74% | 56 |
| Bored | 97.83% | 90.00% | 93.75% | 50 |
| Disengaged | 94.32% | 96.51% | 95.40% | 86 |
| macro avg | 94.87% | 94.29% | 94.53% | 244 |
| weighted avg | 94.74% | 94.67% | 94.66% | 244 |

| Actual ↓ / predicted → | Engaged | Confused | Bored | Disengaged |
| --- | --- | --- | --- | --- |
| Engaged | 49 | 2 | 0 | 1 |
| Confused | 2 | 54 | 0 | 0 |
| Bored | 1 | 0 | 45 | 4 |
| Disengaged | 0 | 2 | 1 | 83 |

### Earlier four-fold grouped evaluation

| Class or average | Precision | Recall | F1 | Support |
| --- | --- | --- | --- | --- |
| Engaged | 51.08% | 47.84% | 49.40% | 347 |
| Confused | 58.66% | 56.91% | 57.77% | 369 |
| Bored | 29.63% | 72.51% | 42.07% | 331 |
| Disengaged | 51.91% | 11.79% | 19.21% | 577 |
| macro avg | 47.82% | 47.26% | 42.11% | 1624 |
| weighted avg | 48.72% | 42.12% | 39.08% | 1624 |

| Actual ↓ / predicted → | Engaged | Confused | Bored | Disengaged |
| --- | --- | --- | --- | --- |
| Engaged | 166 | 78 | 101 | 2 |
| Confused | 136 | 210 | 6 | 17 |
| Bored | 17 | 30 | 240 | 44 |
| Disengaged | 6 | 40 | 463 | 68 |

| Fold | Test rows | Test groups | Accuracy | Macro F1 |
| --- | --- | --- | --- | --- |
| 1 | 440 | 11 | 15.45% | 10.58% |
| 2 | 464 | 8 | 52.16% | 38.90% |
| 3 | 441 | 7 | 56.46% | 50.05% |
| 4 | 279 | 4 | 44.80% | 52.85% |

## DIPSER attention and boredom SVMs

The diagnostics used five subject-grouped folds over 20 participants. Accuracy and macro F1 are pooled across out-of-fold window predictions. Grid-search macro F1 is the tuning score from the same fold scheme. The 10-feature attention model was selected for its higher pooled macro F1. Both boredom runs were diagnostics.

| Task | Windows | Subjects | Grid-search macro F1 | Pooled accuracy | Pooled macro F1 |
| --- | --- | --- | --- | --- | --- |
| Attention 5-feature | 579 | 20 | 58.50% | 78.41% | 64.81% |
| Boredom 5-feature | 537 | 20 | 54.20% | 56.61% | 56.17% |
| Attention 10-feature | 579 | 20 | 60.73% | 77.55% | 66.04% |
| Boredom 10-feature | 537 | 20 | 53.92% | 56.05% | 55.59% |

### Attention 5-feature

| Class or average | Precision | Recall | F1 | Support |
| --- | --- | --- | --- | --- |
| HigherAttention | 85.86% | 87.53% | 86.69% | 465 |
| LowerAttention | 44.76% | 41.23% | 42.92% | 114 |
| macro avg | 65.31% | 64.38% | 64.81% | 579 |
| weighted avg | 77.77% | 78.41% | 78.07% | 579 |

| Actual ↓ / predicted → | HigherAttention | LowerAttention |
| --- | --- | --- |
| HigherAttention | 407 | 58 |
| LowerAttention | 67 | 47 |

### Attention 10-feature

| Class or average | Precision | Recall | F1 | Support |
| --- | --- | --- | --- | --- |
| HigherAttention | 87.14% | 84.52% | 85.81% | 465 |
| LowerAttention | 43.75% | 49.12% | 46.28% | 114 |
| macro avg | 65.44% | 66.82% | 66.04% | 579 |
| weighted avg | 78.60% | 77.55% | 78.03% | 579 |

| Actual ↓ / predicted → | HigherAttention | LowerAttention |
| --- | --- | --- |
| HigherAttention | 393 | 72 |
| LowerAttention | 58 | 56 |

### Boredom 5-feature

| Class or average | Precision | Recall | F1 | Support |
| --- | --- | --- | --- | --- |
| Bored | 52.97% | 50.61% | 51.76% | 247 |
| NotBored | 59.47% | 61.72% | 60.58% | 290 |
| macro avg | 56.22% | 56.17% | 56.17% | 537 |
| weighted avg | 56.48% | 56.61% | 56.52% | 537 |

| Actual ↓ / predicted → | Bored | NotBored |
| --- | --- | --- |
| Bored | 125 | 122 |
| NotBored | 111 | 179 |

### Boredom 10-feature

| Class or average | Precision | Recall | F1 | Support |
| --- | --- | --- | --- | --- |
| Bored | 52.34% | 49.80% | 51.04% | 247 |
| NotBored | 58.94% | 61.38% | 60.14% | 290 |
| macro avg | 55.64% | 55.59% | 55.59% | 537 |
| weighted avg | 55.90% | 56.05% | 55.95% | 537 |

| Actual ↓ / predicted → | Bored | NotBored |
| --- | --- | --- |
| Bored | 123 | 124 |
| NotBored | 112 | 178 |

### Scores by fold

| Task | Fold | Test windows | Accuracy | Macro F1 |
| --- | --- | --- | --- | --- |
| attention 5-feature | 1 | 120 | 75.00% | 53.10% |
| attention 5-feature | 2 | 120 | 80.83% | 64.79% |
| attention 5-feature | 3 | 119 | 86.55% | 62.93% |
| attention 5-feature | 4 | 115 | 66.96% | 66.38% |
| attention 5-feature | 5 | 105 | 82.86% | 45.31% |
| attention 10-feature | 1 | 120 | 82.50% | 49.51% |
| attention 10-feature | 2 | 120 | 71.67% | 57.05% |
| attention 10-feature | 3 | 119 | 83.19% | 68.68% |
| attention 10-feature | 4 | 115 | 73.91% | 73.33% |
| attention 10-feature | 5 | 105 | 76.19% | 55.06% |
| boredom 5-feature | 1 | 110 | 70.91% | 70.82% |
| boredom 5-feature | 2 | 108 | 52.78% | 52.28% |
| boredom 5-feature | 3 | 100 | 50.00% | 47.46% |
| boredom 5-feature | 4 | 110 | 45.45% | 37.14% |
| boredom 5-feature | 5 | 109 | 63.30% | 63.27% |
| boredom 10-feature | 1 | 110 | 73.64% | 73.58% |
| boredom 10-feature | 2 | 108 | 52.78% | 52.68% |
| boredom 10-feature | 3 | 100 | 51.00% | 48.26% |
| boredom 10-feature | 4 | 110 | 45.45% | 38.91% |
| boredom 10-feature | 5 | 109 | 56.88% | 56.16% |

## Classroom validation

The recorded classroom clips measured classification coverage. The wide clip produced 1,586 usable classifications from 17,996 head detections (8.81%). The improved 1080p clip produced 1,118 from 1,511 (73.99%). Coverage shows how often the pipeline produced a label. Paired human-reviewed classroom labels are needed to measure end-to-end accuracy, per-state precision, recall, F1, and the confusion matrix. [Classroom video tests](TAGAD_Model_Training_Summary.md#15-classroom-video-testing) · [Classroom ground-truth protocol](CLASSROOM_GROUND_TRUTH_PROTOCOL.md)

## Evaluation files

Local source files are stored outside this repository under `D:/TAGAD`. The tables use aggregate counts and omit participant identifiers.

- Student Concentration threshold-1 results in `StudentConcentration/processed/rich_svm_results_threshold1/` under `threshold1_comparison.csv` and the two `*_folds.csv` files.
- Earlier four-state results in `StudentConcentration/processed/svm_results/tagad_state_svm_results.txt` and `StudentConcentration/processed/strict_grouped_eval/` under `strict_grouped_evaluation.txt` and `strict_grouped_fold_results.csv`. The duplicate counts come from `StudentConcentration/processed/leakage_audit/leakage_audit_summary.txt`.
- DIPSER results in `DIPSER/processed/diagnostics/` under `dipser_diagnostic_comparison.csv`, `*_summary.txt`, and `*_folds.csv`.
