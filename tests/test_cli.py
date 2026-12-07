import json

from sanctions_screening.cli import main


def test_screen_json(capsys):
    assert main(["screen", "Ali Rezvani", "--json"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["decision"] == "HIT"


def test_screen_exit_codes():
    assert main(["screen", "John Smith", "--exit-code"]) == 0
    assert main(["screen", "Ali Rezvani", "--exit-code"]) == 2
