"""CA-12 of WI-033: the explorer reads the check outputs in the form the architecture-definition driver writes them
(`check/failures.yaml` by rule, then `placed` or `written`, then `failing` and `held` by cause; ADA.R61), not only
the list form of the fixture. Before, a file in that form gave no failure on the page: the L2 G2 page showed "0 check
failures" against 165 failing and 3,505 held in the file."""
FAIL = "project/architecture/irrigation/check/failures.yaml"


def test_failures_by_rule_and_cause_are_read(fx):
    fx.dump(FAIL, {
        "rules": {
            "allocation": {"placed": {"failing": ["RQE7G8: requirement with no allocated-to"], "held": {}}},
            "derivation": {"written": {"failing": [],
                                       "held": {"gap": ["RPC4A5: derives from nothing (ISS-1)"]}}},
        },
        "information": {"same-question": 3},
    })
    _, _, d = fx.build()
    st = d["gate"]["status"]
    assert st["failures"] == 2
    assert st["fail_rule"] == {"allocation": 1, "derivation": 1}
    assert st["fail_cause"] == {"not held": 1, "gap": 1}
    assert st["fail_placed"] == 1


def test_list_form_still_read(fx):
    _, _, d = fx.build()
    assert d["gate"]["status"]["failures"] == 2
