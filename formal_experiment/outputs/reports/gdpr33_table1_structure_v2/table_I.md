# TABLE I. Semantic extraction results on the GDPR dataset

| Semantic concept | Metric | Sun et al. | LLM-SE |
|---|---|---:|---:|
| Modality | Precision | 0.8824 | 0.9091 |
| Modality | Recall | 0.8333 | 0.8333 |
| Modality | F1 | 0.8571 | 0.8696 |
| Actor | Precision | 0.7667 | 0.9412 |
| Actor | Recall | 0.6486 | 0.8649 |
| Actor | F1 | 0.7027 | 0.9014 |
| Action | Precision | 0.7805 | 0.9545 |
| Action | Recall | 0.7561 | 0.9512 |
| Action | F1 | 0.7681 | 0.9529 |
| Condition | Precision | 0.5400 | 0.9231 |
| Condition | Recall | 0.9032 | 0.8710 |
| Condition | F1 | 0.6759 | 0.8963 |
| Constraint | Precision | 0.3971 | 0.5745 |
| Constraint | Recall | 0.9032 | 0.8387 |
| Constraint | F1 | 0.5516 | 0.6819 |
| Exception | Precision | 0.7143 | 0.7143 |
| Exception | Recall | 0.8333 | 0.8333 |
| Exception | F1 | 0.7692 | 0.7692 |
| Position | Precision | 0.2806 | 0.6392 |
| Position | Recall | 0.3767 | 0.6918 |
| Position | F1 | 0.3216 | 0.6645 |
| Relation | Precision | 0.8462 | 0.9000 |
| Relation | Recall | 0.5116 | 0.7209 |
| Relation | F1 | 0.6377 | 0.8006 |
| Overall F1 (six concepts) | F1 | 0.7033 | 0.8553 |

Position uses pooled, one-to-one exact character-span matches within each requirement and field across Actor, Action, Condition, Constraint and Exception. The reviewed modality labels have no evidence offsets. Relation pools directed actor–action links and action-order links. Within the same requirement, a predicted and reference edge match when they have the same type and direction and both corresponding source spans overlap. Precision and recall count each predicted and reference edge respectively if it has any match. Overall F1 pools the original six concepts.
