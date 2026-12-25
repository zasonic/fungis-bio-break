from fungis_bio_break.cli import run


def test_source_validation_command():
    assert run(["sources", "validate"]) == 0


def test_source_list_json(capsys):
    assert run(["sources", "list", "--connector", "live", "--json"]) == 0
    output = capsys.readouterr().out
    assert '"gbif"' in output
    assert '"uniprot"' in output
