import numpy as np
import pytest

from app.config import DEFAULT_PARAMS as P
from app.services import risk_engine
from experiments import common
from app.config import V1_PARAMS
from simulator.degradation import (
    EnvCalculator,
    SimConfig,
    chronic_score,
    features,
    observed_severity,
    simulate,
)
from simulator.degradation import as_of as sim_as_of
from simulator.degradation import readings as sim_readings

SMALL = SimConfig(n_components=12, n_days=420)


@pytest.fixture(scope="module")
def run():
    return simulate(SMALL, seed=3)


def test_simulation_is_reproducible(run):
    again = simulate(SMALL, seed=3)
    assert np.array_equal(run.h, again.h)
    assert run.inspections == again.inspections
    assert not np.array_equal(run.h, simulate(SMALL, seed=4).h)


def test_true_damage_is_monotonic_and_bounded(run):
    assert (np.diff(run.h, axis=1) >= 0).all()
    assert run.h.min() >= 0 and run.h.max() <= 100
    assert run.humidity.min() >= 5 and run.humidity.max() <= 100


def test_fail_day_matches_threshold(run):
    for i, day in enumerate(run.fail_day):
        if day == -1:
            assert run.h[i].max() < SMALL.failure_level
        else:
            assert run.h[i, day] >= SMALL.failure_level
            assert day == 0 or run.h[i, day - 1] < SMALL.failure_level


def test_observed_severity_is_quantised():
    assert [observed_severity(h, 0) for h in (0, 9, 10.1, 50, 100)] == [0, 0, 1, 2, 5]
    assert observed_severity(100, 50) == 5 and observed_severity(0, -50) == 0


def test_features_use_only_alive_components_and_match_engine(run):
    frame = features(run)
    assert not frame.empty
    for row in frame.itertuples():
        fail = run.fail_day[row.component]
        assert fail == -1 or fail > row.day
        assert row.fails_soon == (row.ttf <= SMALL.label_horizon)
    sample = frame.iloc[0]
    expected, _ = risk_engine.chronic_risk(sample.D, sample.E, sample["T"])
    assert chronic_score(frame, P.w_damage, P.w_env, P.w_time).iloc[0] == pytest.approx(expected)


@pytest.mark.parametrize("params", [P, V1_PARAMS])
def test_vectorised_environment_matches_engine(run, params):
    calc = EnvCalculator(run, params)
    for day in (0, 120, 300):
        fast = calc.scores(day)
        for component in (0, 5, 11):
            slow = risk_engine.environmental_score(
                sim_readings(run, component, day, params.env_window_days), sim_as_of(day), params
            )
            assert fast[component] == pytest.approx(slow.value, abs=1e-9)


def test_control_scenario_keeps_average_rate():
    base = np.mean([simulate(SimConfig(n_components=40), s).h[:, -1].mean() for s in range(3)])
    control = SimConfig(n_components=40, env_sensitivity=0, maintenance_sensitivity=0)
    other = np.mean([simulate(control, s).h[:, -1].mean() for s in range(3)])
    assert other == pytest.approx(base, rel=0.15)


def test_metric_helpers():
    assert common.auc([1, 2, 3, 4], [False, False, True, True]) == 1.0
    assert common.auc([4, 3, 2, 1], [False, False, True, True]) == 0.0
    assert common.auc([1, 1, 1, 1], [False, True, False, True]) == 0.5
    assert np.isnan(common.auc([1, 2], [True, True]))
    assert common.spearman([1, 2, 3], [10, 20, 30]) == pytest.approx(1.0)
    rng = np.random.default_rng(0)
    assert set(common.top_k([5, 1, 9, 7], 2, rng)) == {2, 3}
    mean, low, high = common.paired_ci([2, 3, 4, 5, 6], [1, 2, 3, 4, 5])
    assert mean == pytest.approx(1.0) and low == pytest.approx(1.0) and high == pytest.approx(1.0)
