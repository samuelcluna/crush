"""T4: parser da saída de `crushtool --test --show-mappings`."""

import pytest

from crushrepro import mappings


def test_parse_mapping_line():
    assert mappings.parse_mappings("CRUSH rule 0 x 7 [3,5,1]\n") == {7: (3, 5, 1)}


def test_parse_several_lines_and_short_sets():
    out = "CRUSH rule 0 x 0 [3,5,1]\nCRUSH rule 0 x 1 [2]\nCRUSH rule 0 x 2 []\n"
    assert mappings.parse_mappings(out) == {0: (3, 5, 1), 1: (2,), 2: ()}


def test_parse_rejects_missing_x():
    out = "CRUSH rule 0 x 0 [1,2,3]\nCRUSH rule 0 x 1 [1,2,3]\nCRUSH rule 0 x 3 [1,2,3]\n"
    with pytest.raises(ValueError, match="x"):
        mappings.parse_mappings(out)


def test_parse_rejects_duplicate_x():
    out = "CRUSH rule 0 x 0 [1,2,3]\nCRUSH rule 0 x 0 [1,2,3]\n"
    with pytest.raises(ValueError):
        mappings.parse_mappings(out)


@pytest.mark.parametrize(
    "line",
    [
        "rule 0 (replicated_rule) num_rep 3 result size == 3:\t10/10",
        "CRUSH rule 0 x 7 [3,5,1",
        "CRUSH rule 0 x sete [3,5,1]",
    ],
)
def test_parse_rejects_malformed_line(line):
    with pytest.raises(ValueError):
        mappings.parse_mappings("CRUSH rule 0 x 0 [1]\n" + line + "\n")
