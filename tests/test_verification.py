"""Every verification case must stay inside its tolerance. Slow cases run with `pytest --slow`."""
import pytest

from concursus import verification as V

V.load()


@pytest.mark.parametrize("name", list(V.CASES))
def test_case(name, request):
    if V.CASES[name].slow and not request.config.getoption("--slow"):
        pytest.skip("slow case: run with --slow")
    c = V.run_case(name)
    assert not c.error, c.error
    assert c.checks, "the case made no comparison"
    bad = [f"{k.label}: got {k.got:.8g}, reference {k.ref:.8g}, error {k.error:.1e} > {k.tol:g}"
           for k in c.checks if not k.ok]
    assert not bad, "; ".join(bad)
