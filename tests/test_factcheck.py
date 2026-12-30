import sys; sys.path.insert(0, ".")
from earnings.factcheck import parse, check, check_labels

SRC = {"abs": {2313411000.0, 0.44}, "pct": {96.0, 93.0, 47.2}, "pts": {3.0}}

def test_parse_units():
    p = parse("Revenue $2.31B, up 96%, margin 47%, EPS $0.44 in 2026, 3 pts")
    assert [x["kind"] for x in p] == ["abs", "pct", "pct", "abs", "pts"]
    assert p[0]["scale"] == 1e9

def test_true_numbers_pass_and_invented_ones_fail():
    good = check("Revenue $2.31B, up 96% year over year; margin 47%; growth up 3 pts", SRC)
    assert good["rate"] == 1.0
    bad = check("Revenue $2.71B, up 69% year over year; growth up 5 pts", SRC)
    assert bad["verified"] == 0 and set(bad["unverified"]) == {"$2.71B", "69%", "5 pts"}

def test_label_must_match_the_right_field():
    q = {"revenue": 2313411000, "operating_margin": 0.472, "eps_diluted": 0.44}
    ok = check_labels({"key_numbers": [{"label": "Revenue", "value": "$2.31B"}, {"label": "GAAP operating margin", "value": "47%"}]}, q)
    assert all(x["verified"] for x in ok)
    # 96% appears in the sources, but it is not the operating margin: the label check catches the swap
    swapped = check_labels({"key_numbers": [{"label": "GAAP operating margin", "value": "96%"}]}, q)
    assert not swapped[0]["verified"]
