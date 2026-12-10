"""The web page: each example compiles, and each format converts (or the Data Contract CLI says why not)."""

import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient  # noqa: E402

from web.app import EXAMPLES, FORMATS, app  # noqa: E402

client = TestClient(app)

# Formats the Data Contract CLI cannot write for some templates.
KNOWN = {("medication_order", "sqlalchemy")}  # SQLAlchemy has no time type


@pytest.mark.parametrize("key", list(EXAMPLES))
def test_example_converts_to_every_format(key):
    data = client.get(f"/api/examples/{key}").json()
    assert data["ok"], data
    main = next(t["name"] for t in data["tables"] if t["name"] not in ("ehr", "composition"))
    for f in FORMATS:
        r = client.post("/api/export", data={"contract": data["contract"], "format": f.id, "table": main})
        assert r.status_code == (422 if (key, f.id) in KNOWN else 200), (f.id, r.text[:300])


def test_refused_template_names_the_nodes():
    with open("tests/templates/ereferral.opt", "rb") as f:
        data = client.post("/api/compile", files={"template": ("ereferral.opt", f)}).json()
    assert not data["ok"] and "section 8.1" in data["error"]


def test_entities_are_not_read():
    xml = b'<?xml version="1.0"?><!DOCTYPE t [<!ENTITY e SYSTEM "file:///etc/passwd">]><t>&e;</t>'
    r = client.post("/api/compile", files={"template": ("x.opt", xml)})
    assert r.status_code == 400 and "ENTITY" in r.json()["detail"]


def test_dqx_has_the_contract_rules():
    import yaml

    data = client.get("/api/examples/blood_pressure").json()
    r = client.post("/api/export", data={"contract": data["contract"], "format": "dqx", "table": "blood_pressure"})
    checks = yaml.safe_load(r.text)
    functions = {c["check"]["function"] for c in checks}
    assert {"is_not_null", "is_unique", "foreign_key", "is_in_list", "sql_expression"} <= functions


def test_uploads_are_kept_with_what_compiling_did(monkeypatch):
    import web.app

    kept = []
    monkeypatch.setattr(web.app, "keep", lambda xml, name, outcome, *rest, **kw: kept.append((name, outcome)))
    with open("tests/templates/blood_pressure.opt", "rb") as f:
        client.post("/api/compile", files={"template": ("bp.opt", f)})
    with open("tests/templates/ereferral.opt", "rb") as f:
        client.post("/api/compile", files={"template": ("ereferral.opt", f)})
    client.post("/api/compile", files={"template": ("x.opt", b"not xml")})
    client.get("/api/examples/news2")  # examples are not uploads
    assert kept == [("bp.opt", "compiled"), ("ereferral.opt", "refused"), ("x.opt", "error")]


def test_nothing_is_kept_without_a_bucket():
    from web import keep

    assert keep.BUCKET == "" and keep.keep(b"<t/>", "t.opt", "compiled") is None


def test_spec_redirect_keeps_the_proxy_prefix():
    # medblocks.com/openehr-on-sql/spec must land on medblocks.com/openehr-on-sql/spec/, so the
    # redirect is relative: an absolute /spec/ would drop the prefix the website's proxy adds.
    r = client.get("/spec", follow_redirects=False)
    assert r.status_code == 308 and r.headers["location"] == "spec/"


def test_page_links_to_the_spec():
    page = client.get("/").text
    assert 'href="spec/"' in page
