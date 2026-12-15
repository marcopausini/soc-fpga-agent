"""CA-13 of WI-033: the bound of the doubts answered one by one counts doubts (ADA.R109: "the doubts of highest rank,
up to the configured number"; EXP §4.3, measured by the "Count of the doubts in full form"), a cluster counting its
members. Before, the page counted its entries, a cluster one entry (L2 G2: 15 against the driver's 20). The fixture
holds one cluster of three doubts (D-8, D-22, D-27) whose lead is answered one by one."""


def test_the_doubts_answered_one_by_one_count_the_members_of_a_cluster(fx):
    _, rep, d = fx.build()
    g = d["gate"]
    size = {c["lead"]: len(c["members"]) for c in g["clusters"]}
    full_entries = [e for e in g["entries"] if e["form"] == "full"]
    want = sum(size.get(e["n"], 1) for e in full_entries)
    assert size == {"D-8": 3} and len(full_entries) == 20 and want == 22
    assert g["full"] == want and g["consent"] == len(g["doubts"]) - want
    assert rep["full_form"] == want and rep["consent_list"] == len(g["doubts"]) - want
    assert sum(gr["full"] for gr in g["groups"]) == want
    assert sum(gr["consent"] for gr in g["groups"]) == len(g["doubts"]) - want
    assert f"the first {want} doubts are answered one by one" in g["asked"]
