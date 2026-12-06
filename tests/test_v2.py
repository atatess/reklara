from collections import Counter
from pathlib import Path
import base64

import numpy as np
import pytest

from uyum.cache import cached_scores
from uyum.dataset import balanced_sample, grouped_dev_split, load_team_ads


def test_transitive_groups_and_quota():
    rows = [dict(case_id=i, group=g) for i, g in [(1, "a"), (2, "a"), (2, "b"), (3, "b"), (4, "c")]]
    fit, dev = grouped_dev_split(rows, 2)
    for k in ("case_id", "group"):
        assert {r[k] for r in fit}.isdisjoint(r[k] for r in dev)
    rows = [dict(id=i, rule="a", label=int(i > 0)) for i in range(8)]
    sample = balanced_sample(rows, 100)
    assert Counter(r["label"] for r in sample) == {0: 2, 1: 2}
    assert max(Counter(r["id"] for r in sample).values()) == 2


def test_cache_tracks_order_content_image_and_settings(tmp_path):
    image = tmp_path / "image"
    image.write_bytes(b"one")
    rows = [{"id": "a", "text": "caption", "image": image}, {"id": "b", "text": "second"}]
    calls = []
    def read(rows, revision):
        def compute():
            calls.append(1)
            return np.ones(2), {}
        return cached_scores(tmp_path, "scores", rows, revision, lambda r: r["text"], compute)
    read(rows, 1)
    read(rows, 1)
    read(rows[::-1], 1)
    rows[0]["text"] = "edit"
    read(rows, 1)
    image.write_bytes(b"two")
    read(rows, 1)
    read(rows, 2)
    assert len(calls) == 5


def test_creative_split_checked_before_expansion(tmp_path):
    csv = tmp_path / "ads.csv"
    csv.write_text("id,advertiser,campaign,split,label_sunum\na,brand,c1,dev,1\nb,brand,c2,test,\n")
    with pytest.raises(ValueError, match="advertiser"):
        load_team_ads(csv)


def test_cross_platform_brand_cannot_span_splits(tmp_path):
    csv = tmp_path / "ads.csv"
    csv.write_text("id,advertiser,brand_group,split\na,Media Agency,Acme,dev\nb,Acme AS,acme,train\n")
    with pytest.raises(ValueError, match="brand_group"):
        load_team_ads(csv)


def test_endpoint_evidence_and_temp_cleanup(monkeypatch):
    from fastapi.testclient import TestClient
    from uyum import serve
    cfg = {"platt": [1, 0], "thresholds": {"t_publish": .1, "t_fix": .9}}
    checker = serve.Checker(None, None, {"rules": {r: cfg for r in ("sunum", "ispat")}})
    client = TestClient(serve.make_app(checker, "secret"))
    req = lambda body: client.post("/check", json=body, headers={"x-uyum-key": "secret"})
    assert req({"rules": ["invalid"]}).status_code == 400
    assert req({"image_b64": "!!!!"}).status_code == 400
    assert req({"rules": ["ispat"]}).json()["rules"][0]["review_reason"]
    paths = []
    def score(model, proc, examples, **kwargs):
        paths.append(Path(examples[0]["image"]))
        assert paths[-1].is_file()
        return [-5.]
    monkeypatch.setattr(serve.M, "score", score)
    raw = (Path(__file__).resolve().parents[1] / "data/ads/images/example_001.png").read_bytes()
    response = req({"rules": ["sunum"], "image_b64": base64.b64encode(raw).decode()})
    assert response.json()["decision"] == "publish"
    assert not paths[0].exists()
