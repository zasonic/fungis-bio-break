from fungis_bio_break.cli import run


def test_source_validation_command():
    assert run(["sources", "validate"]) == 0


def test_source_list_json(capsys):
    assert run(["sources", "list", "--connector", "live", "--json"]) == 0
    output = capsys.readouterr().out
    assert '"gbif"' in output
    assert '"uniprot"' in output


def test_source_list_organism_filters(capsys):
    assert run(["sources", "list", "--organism", "bacteria", "--json"]) == 0
    bacteria = capsys.readouterr().out
    assert '"bacdive"' in bacteria
    assert '"gtdb"' in bacteria
    assert '"mycobank"' not in bacteria

    assert run(["sources", "list", "--organism", "yeast", "--json"]) == 0
    yeast = capsys.readouterr().out
    assert '"sgd"' in yeast
    assert '"pombase"' in yeast
    assert '"yeastract-plus"' in yeast
    assert '"bacdive"' not in yeast
