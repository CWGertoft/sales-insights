"""Every supported four-card configuration must remain resolvable."""

from itertools import combinations

from app.services.kpis import KPI_REGISTRY, resolve_kpi_ids


def test_all_supported_kpi_combinations_resolve_to_four_distinct_cards() -> None:
    identifiers = [definition.kpi_id for definition in KPI_REGISTRY]
    for size in range(5):
        for selected in combinations(identifiers, size):
            resolved = resolve_kpi_ids(selected)
            assert len(resolved) == len(set(resolved)) == 4
            assert resolved[:size] == list(selected)
