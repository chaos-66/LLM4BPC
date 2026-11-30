import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import gdpr33_relation_review as review


@pytest.fixture
def cases():
    rules = [{"rule_id": sid, "text": "A reads and writes"} for sid in ("r1", "r2")]
    reference = {rule["rule_id"]: {"clauses": [{
        "actors": [{"text": "A", "start": 0, "end": 1}],
        "actions": [{"text": "reads", "start": 2, "end": 7}, {"text": "writes", "start": 12, "end": 18}],
    }]} for rule in rules}
    return rules, reference


def test_choices_follow_endpoint_types_and_allow_both_order_directions():
    assert review.choices_for({"A1": None, "X1": None, "X2": None}) == [
        ["A1 > X1", "A1 > X2"], ["X1 > X2", "X2 > X1"],
    ]
    assert review.choices_for({"X1": None}) == [[], []]


def test_review_can_resume_a_partial_sheet_and_feed_the_scorer(tmp_path, cases):
    path = tmp_path / "review.md"
    sheet = review.ReviewSheet(path, *cases)
    sheet.save(0, ["A1 > X2", "-"])
    resumed = review.ReviewSheet(path, *cases)
    assert resumed.rows == [["A1 > X2", "-"], ["待标注", "待标注"]]
    resumed.save(1, ["-", "X2 > X1"])
    relations = review.scoring.parse_review(path.read_text(encoding="utf-8"), *cases)
    assert relations == {"r1": {("actor_action", ("actor", 0, 1), ("action", 12, 18))},
                         "r2": {("action_order", ("action", 12, 18), ("action", 2, 7))}}


def test_review_preserves_existing_manual_answers_and_rejects_overwrite(tmp_path, cases):
    path = tmp_path / "review.md"
    packet = review.scoring.render_review(*cases).replace("主体 → 动作 = 待标注", "主体 → 动作 = A1→X1，A1→X2", 1)
    path.write_text(packet, encoding="utf-8-sig", newline="\r\n")
    sheet = review.ReviewSheet(path, *cases)
    assert sheet.rows[0] == ["A1 > X1, A1 > X2", "待标注"]
    external_edit = packet.replace("先发生 → 后发生 = 待标注", "先发生 → 后发生 = -", 1).encode()
    path.write_bytes(external_edit)
    with pytest.raises(ValueError, match="已在其他窗口改动"):
        sheet.save(0, ["A1 > X1", "-"])
    assert path.read_bytes() == external_edit
