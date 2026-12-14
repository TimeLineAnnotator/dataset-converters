"""The fixtures through TiLiA: counts in the saved files equal the source rows that lie in the video."""
import json
import zipfile

import pytest

FIXTURES = ["SALAMI_2", "SALAMI_51", "SALAMI_275", "SALAMI_412", "SALAMI_869"]


@pytest.fixture(scope="module")
def converted(salami, sources, tilia, tmp_path_factory):
    out = tmp_path_factory.mktemp("salami-out")
    summary = salami.convert(FIXTURES, out, sources=sources)
    return out, summary


def timelines(path):
    data = json.loads(path.read_text(encoding="utf-8"))
    return {t.get("name"): t for t in data["timelines"].values() if t.get("name")}, data


def test_counts_equal_source_rows(converted, built):
    out, summary = converted
    assert list(summary) == FIXTURES
    for item in FIXTURES:
        assert list(summary[item]) == [*built[item].source_rows, "lint"]
        for layer, v in summary[item].items():
            if layer == "lint":
                assert v["errors"] == 0, (item, v)
                continue
            assert v["source_rows"] == built[item].source_rows[layer]
            assert v["components"] + v["outside_video"] == v["source_rows"], (item, layer)
    assert summary["SALAMI_51"]["Structure (ann1)/sections"]["outside_video"] == 2


def test_timelines_and_kinds(converted):
    out, _ = converted
    tl, _ = timelines(out / "tla" / "SALAMI_275.tla")
    assert {n: t["kind"].lower() for n, t in tl.items()} == {
        "Structure (ann1)": "hierarchy", "Structure (ann2)": "hierarchy", "Structure (ann2b)": "hierarchy"}


def test_the_file_plays_the_video(converted):
    out, _ = converted
    _, data = timelines(out / "tla" / "SALAMI_2.tla")
    assert data["media_path"] == "https://www.youtube.com/watch?v=DKzFw_i6Ffg"
    md = data["media_metadata"]
    assert md["media length"] == 265.0 and md["licence"] == "CC0 1.0" and md["salami id"] == "2"
    _, data = timelines(out / "tla" / "SALAMI_51.tla")
    assert data["media_metadata"]["media length"] == 234.0


def test_labels_and_comments_in_the_saved_file(converted):
    out, _ = converted
    tl, _ = timelines(out / "tla" / "SALAMI_2.tla")
    units = sorted(tl["Structure (ann1)"]["components"].values(), key=lambda c: (-c["level"], c["start"]))
    assert [(c["level"], c["label"]) for c in units[:2]] == [(2, "Silence"), (2, "A – Intro")]
    b = next(c for c in units if c["level"] == 1 and c["start"] == 0.564)
    assert (b["label"], b["end"], b["comments"]) == ("b", 5.291, "Lead: piano (starts)")


def test_roles_in_the_saved_file(converted):
    out, _ = converted
    tl, _ = timelines(out / "tla" / "SALAMI_275.tla")
    assert {n: t["metadata"]["role"] for n, t in tl.items() if "metadata" in t} == {"Structure (ann1)": "form"}


def test_package(salami, converted, tmp_path):
    out, _ = converted
    pkg = salami.package(out, tmp_path)
    assert pkg.name == "salami-v2.0-tilia.zip"
    z = zipfile.ZipFile(pkg)
    names = z.namelist()
    assert sorted(n.split("/")[-1] for n in names if n.endswith(".tla")) == sorted(f"{i}.tla" for i in FIXTURES)
    assert "publicdomain/zero/1.0" in z.read("salami-v2.0-tilia/LICENSE").decode()
    assert "Smith, J. B. L." in z.read("salami-v2.0-tilia/NOTICE.md").decode()
    for n in names:
        if n.endswith(".tla"):
            d = json.loads(z.read(n))
            # the file path is the converter's; the video's address is what the file is timed to
            assert d["file_path"] == "" and d["media_path"].startswith("https://www.youtube.com/watch?v=")
