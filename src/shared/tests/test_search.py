from src.shared.search import SearchCandidate, rank_matches


def _candidate(entity_type: str, id_: str, *fields: str) -> SearchCandidate:
    return SearchCandidate(entity_type=entity_type, id=id_, title=id_, subtitle="", fields=fields)


def test_blank_query_matches_nothing() -> None:
    candidates = [_candidate("order", "ord-1", "ord-1")]
    assert rank_matches("", candidates) == []
    assert rank_matches("   ", candidates) == []


def test_exact_match_ranks_above_substring_match() -> None:
    exact = _candidate("order", "ord-104", "ord-104")
    substring = _candidate("order", "ord-1040", "ord-1040")
    ranked = rank_matches("ord-104", [substring, exact])
    assert ranked == [exact, substring]


def test_prefix_match_ranks_above_plain_substring_match() -> None:
    prefix = _candidate("reseller", "r1", "Acme Corp")
    middle = _candidate("reseller", "r2", "The Acme Partnership")
    ranked = rank_matches("acme", [middle, prefix])
    assert ranked == [prefix, middle]


def test_matches_on_any_field_not_just_the_first() -> None:
    c = _candidate("subsidiary", "sub-1", "sub-1", "Northwind Traders")
    assert rank_matches("northwind", [c]) == [c]


def test_case_insensitive() -> None:
    c = _candidate("connection", "conn-1", "SAP US")
    assert rank_matches("sap us", [c]) == [c]


def test_small_typo_still_matches_via_fuzzy_ratio() -> None:
    c = _candidate("connection", "conn-1", "netsuite-prod")
    assert rank_matches("netsiute-prod", [c]) == [c]


def test_unrelated_query_matches_nothing() -> None:
    c = _candidate("order", "ord-1", "ord-1", "Acme Corp")
    assert rank_matches("zzz-completely-unrelated", [c]) == []


def test_empty_fields_are_skipped_without_error() -> None:
    c = _candidate("order", "ord-1", "", "ord-1")
    assert rank_matches("ord-1", [c]) == [c]


def test_respects_limit() -> None:
    candidates = [_candidate("order", f"ord-{i}", "ord-x") for i in range(5)]
    assert len(rank_matches("ord-x", candidates, limit=3)) == 3


def test_ties_keep_candidates_own_order() -> None:
    a = _candidate("order", "ord-a", "widget")
    b = _candidate("order", "ord-b", "widget")
    assert rank_matches("widget", [a, b]) == [a, b]
    assert rank_matches("widget", [b, a]) == [b, a]
