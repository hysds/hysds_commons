"""Unit tests for type conversion of hysds-io values in hysds_commons.job_utils."""
import importlib
import sys
import unittest.mock as umock

import pytest


@pytest.fixture
def ju(monkeypatch):
    """job_utils imported with hysds.orchestrator / es_util stubbed."""
    monkeypatch.setitem(sys.modules, "hysds.orchestrator", umock.MagicMock())
    monkeypatch.setitem(sys.modules, "hysds.es_util", umock.MagicMock())
    monkeypatch.delitem(sys.modules, "hysds_commons.job_utils", raising=False)
    yield importlib.import_module("hysds_commons.job_utils")
    sys.modules.pop("hysds_commons.job_utils", None)


@pytest.mark.parametrize("optional", [False, True])
@pytest.mark.parametrize("param_type,val", [
    ("boolean", True),
    ("boolean", False),
    ("number", 2000),
    ("number", 0),
    ("number", 1.5),
    ("region", {"type": "Polygon", "coordinates": []}),
    ("text", 5),
])
def test_json_values_are_kept(ju, param_type, val, optional):
    result = ju.run_type_conversion({"type": param_type, "optional": optional}, val)
    assert result == val
    assert type(result) is type(val)


@pytest.mark.parametrize("wire,val,expected", [
    ({"type": "boolean"}, "TRUE", True),
    ({"type": "boolean"}, "false", False),
    ({"type": "number"}, "2000", 2000.0),
    ({"type": "region"}, '{"a": 1}', {"a": 1}),
    ({"type": "text"}, "abc", "abc"),
    ({}, "abc", "abc"),
    ({"type": "number", "optional": True}, "  ", ""),
    ({"type": "boolean", "optional": True}, "", ""),
])
def test_text_values_are_converted(ju, wire, val, expected):
    result = ju.run_type_conversion(wire, val)
    assert result == expected
    assert type(result) is type(expected)


def test_resolve_hysds_job_applies_json_defaults(ju, monkeypatch):
    hysdsio_params = {
        "flag": {"name": "flag", "type": "boolean", "default": False},
        "count": {"name": "count", "type": "number", "default": 2000},
        "limit": {"name": "limit", "type": "number", "default": 5, "optional": True},
    }
    spec_params = [{"name": name, "destination": "positional"} for name in hysdsio_params]

    def get_by_id(index, id, **kw):
        if index == "job_specs":
            return {"_source": {"container": "c1", "command": "/bin/run", "params": spec_params}}
        return {"_source": {"id": "c1", "url": "http://x/c1.tar.gz"}}

    monkeypatch.setattr(ju, "mozart_es", umock.MagicMock())
    ju.mozart_es.get_by_id.side_effect = get_by_id
    monkeypatch.setattr(ju, "get_hysds_io_params", lambda jt: (hysdsio_params, {"limit"}))

    job = ju.resolve_hysds_job(job_type="job-x:v1", queue="q", params={})

    assert job["payload"]["_command"] == "/bin/run 'false' '2000' '5'"
    assert job["payload"]["flag"] is False


def test_get_params_for_submission_accepts_json_values(ju):
    wiring = {"params": [
        {"name": "sent", "from": "submitter", "type": "boolean"},
        {"name": "defaulted", "from": "submitter", "type": "boolean", "default": False},
        {"name": "optional_count", "from": "submitter", "type": "number", "optional": True},
    ]}

    params = ju.get_params_for_submission(wiring, {"sent": True, "optional_count": 3})

    assert params["sent"] is True
    assert params["defaulted"] is False
    assert params["optional_count"] == 3
