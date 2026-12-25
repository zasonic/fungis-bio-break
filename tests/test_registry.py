from fungis_bio_break.connectors.factory import CONNECTORS
from fungis_bio_break.registry import load_sources


def test_registry_ids_and_connector_declarations_are_consistent():
    sources = load_sources()
    assert len(sources) >= 25
    assert all(source.id == source.id.lower() for source in sources.values())
    assert all(source.homepage.startswith("https://") for source in sources.values())
    executable = {s.id for s in sources.values() if s.connector in {"live", "lookup"}}
    assert executable == set(CONNECTORS)


def test_unverified_licenses_are_not_claimed_as_verified():
    for source in load_sources().values():
        if "not verified" in source.license.lower() or "unverified" in source.license.lower():
            assert not source.license_verified


def test_organism_groups_are_explicit_and_archaea_are_not_merged_with_bacteria():
    sources = load_sources()
    allowed = {"fungi", "yeast", "bacteria", "archaea", "oomycetes", "viruses"}
    assert all(set(source.organism_groups) <= allowed for source in sources.values())
    assert all(len(set(source.organism_groups)) == len(source.organism_groups) for source in sources.values())
    assert sources["bacdive"].organism_groups == ["bacteria", "archaea"]
    assert "bacteria" in sources["gbif"].organism_groups
    assert "yeast" in sources["sgd"].organism_groups
    assert "yeast" in sources["pombase"].organism_groups
