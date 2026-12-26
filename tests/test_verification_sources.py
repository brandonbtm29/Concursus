"""Every verification case says where its answer comes from, and every listed work is used."""
import re

from concursus import verification as V
from concursus.verification import references as R

V.load()


def test_every_case_has_a_source():
    assert set(R.ABOUT) == set(V.CASES), sorted(set(R.ABOUT) ^ set(V.CASES))
    for name, c in V.CASES.items():
        assert c.kind in R.KINDS, name
        assert c.sources, name
        assert len(c.reference) > 15, name


def test_every_work_is_used_and_can_be_found():
    used = {k for name in V.CASES for k in R.keys(name)}
    assert used == set(R.SOURCES), sorted(used ^ set(R.SOURCES))
    for key, text in R.SOURCES.items():
        assert re.search(r"\b(1[89]|20)\d\d\b|https://", text) or key == "fluent", key        # a year or an address
        assert text.isascii(), key


def test_no_work_is_listed_twice():
    dois = [d for t in R.SOURCES.values() for d in re.findall(r"doi:(\S+)", t)]
    assert len(dois) == len({d.lower() for d in dois})
