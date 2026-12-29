import pytest


@pytest.fixture(scope="module")
def scenarios(database):
    from scripts.run_test_cases import run_cases

    return run_cases()


@pytest.mark.parametrize("n", range(1, 9))
def test_case(scenarios, n):
    r = scenarios[n - 1]
    assert r["id"] == n and r["passed"], r
