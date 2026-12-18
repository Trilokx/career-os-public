"""The documented demo (`examples/demo.py`) keeps working: one fictional vacancy from radar to the application board."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import psycopg
import pytest

from tests.careeros.conftest import ADMIN


def test_example_demo_runs_one_fictional_vacancy_through_the_whole_flow(monkeypatch, capsys):
    monkeypatch.setenv('COS_ADMIN_DATABASE_URL', ADMIN)
    spec = importlib.util.spec_from_file_location('example_demo', Path(__file__).parents[2] / 'examples/demo.py')
    demo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(demo)
    try:
        assert demo.main() == 0
        out = json.loads(capsys.readouterr().out)
    finally:
        with psycopg.connect(ADMIN, autocommit=True) as conn:
            conn.execute(f'drop database if exists {demo.DEMO_DB} with (force)')
    assert out['fictional_data'] and out['simulated_ai']
    assert out['radar'] == {'raw': 2, 'unique': 1, 'duplicates': 1, 'selected': 1, 'jobs': 1, 'created': 1}
    assert out['board_after_radar'] == {'nieuw': 1} and out['board_after_letter'] == {'voorbereiden': 1}
    assert out['board_in_process'] == {'gesprek': 1}
    assert out['fit']['verdict'] == 'apply' and out['letter']['signed_by'] == 'Noor Bakker'
    assert out['timeline'][-1] == 'submitted → in_process'
