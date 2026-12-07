from conftest import FIXTURES

from sanctions_screening import ofac


def test_loads_real_format_quirks():
    entities = {e.entity_id: e for e in ofac.load(FIXTURES / "SDN.CSV", FIXTURES / "ALT.CSV")}
    assert set(entities) == {306, 2676, 21171, 23343, 39938}
    zawahiri = entities[2676]
    assert zawahiri.sdn_type == "individual"
    assert zawahiri.programs == ["SDGT"]
    kinds = [n.kind for n in zawahiri.names]
    assert kinds[0] == "primary" and kinds.count("aka") == 3
    assert entities[306].sdn_type == "entity"  # "-0-" type means an organisation


def test_multiple_programs_are_split(entities):
    prigozhin = next(e for e in entities if e.entity_id == 21171)
    assert "RUSSIA-EO14024" in prigozhin.programs
    assert all("[" not in p and "]" not in p for p in prigozhin.programs)


def test_snapshot_size(entities):
    names = ofac.all_names(entities)
    assert len(entities) > 15_000
    assert len(names) > 30_000
    assert [n.name_id for n in names] == list(range(len(names)))
