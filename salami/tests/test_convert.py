"""Unit tests of the parsing, the CSVs and the scripts (no TiLiA needed)."""
import pytest

FIXTURES = ["SALAMI_2", "SALAMI_51", "SALAMI_275", "SALAMI_412", "SALAMI_869"]


def rows(piece, file, level=None):
    return [r for r in piece.csvs[file][1] if level is None or r["level"] == level]


# ------------------------------------------------------------------ the item list
def test_the_items_are_the_paired_pieces_with_annotations(salami, sources):
    assert len(salami.ITEMS) == 642 == len(set(salami.ITEMS))
    assert all(item in salami.ITEMS for item in FIXTURES)
    paired = {salami.item_id(sid) for sid in sources.pairings}
    assert len(paired) == 671 and set(salami.ITEMS) <= paired
    # the other 29 paired pieces have no public annotation
    assert "SALAMI_61" in paired - set(salami.ITEMS)
    assert all(sid in sources.metadata for sid in map(salami.salami_id, salami.ITEMS))


def test_annotation_files(salami):
    assert salami.annotation_files("2") == ["textfile1", "textfile2"]
    assert salami.annotation_files("275") == ["textfile1", "textfile2", "textfile2b"]
    assert salami.timeline_name("textfile2b") == "Structure (ann2b)"


# ------------------------------------------------------------------ one line
@pytest.mark.parametrize("text,upper,lower,functions,instruments,special", [
    # an instrument is one token: the letter after it is the line's segment
    ("A, Intro, (piano, b", "A", "b", ["Intro"], ["(piano"], None),
    ("B, b (horns", "B", "b", [], ["(horns"], None),
    ("b, Verse (vocals, B", "B", "b", ["Verse"], ["(vocals"], None),
    ("Chorus (voice 1", None, None, ["Chorus"], ["(voice 1"], None),
    ("piano), b", None, "b", [], ["piano)"], None),
    ("piano)_", None, None, [], ["piano)_"], None),
    ("A, a, Theme, (piano, (violin", "A", "a", ["Theme"], ["(piano", "(violin"], None),
    ("a'/a'', Main_Theme", None, "a'/a''", ["Main_Theme"], [], None),
    ("C'', cc'", "C''", "cc'", [], [], None),
    ("Silence", None, None, [], [], "Silence"),
    ("end", None, None, [], [], "End"),
])
def test_parse_line(salami, text, upper, lower, functions, instruments, special):
    line = salami.parse_line(1.0, text)
    assert (line.upper, line.lower, line.functions, line.instruments, line.special) == (
        upper, lower, functions, instruments, special)


def test_instrument_text(salami):
    assert salami.instrument_text(["(oboe", "lead_guitar)", "(voice)", "piano)_"]) == (
        "oboe (starts), lead guitar (ends), voice, piano (ends)")


# ------------------------------------------------------------------ segments
ANNOTATION = """0.0\tSilence
0.0\tA, a, Intro, (piano
4.0\tb
8.0\tB, Verse
10.0\tPre-Chorus, (sax)
12.0\tc, Chorus, piano)
16.0\tSilence
20.0\tEnd
"""


def as_tuples(layer):
    return [(s.start, s.end, s.label, s.comments) for s in layer]


def test_segments(salami):
    upper, lower = salami.segments(salami.read_lines(ANNOTATION), 21.0, shift=1.5)
    # the Silence at 0.0 has no duration and is left out
    assert as_tuples(upper) == [(0.0, 8.0, "A – Intro", []), (8.0, 16.0, "B – Verse", []),
                                (16.0, 20.0, "Silence", [])]
    # B has no lowercase letter: an unlabelled segment, so that the segments stay inside the sections; the line
    # with no letter is noted at its time in the video
    assert as_tuples(lower) == [
        (0.0, 4.0, "a", ["Lead: piano (starts)"]), (4.0, 8.0, "b", []),
        (8.0, 12.0, "", ["at 11.500 s: Pre-Chorus; Lead: sax"]),
        (12.0, 16.0, "c – Chorus", ["Lead: piano (ends)"]), (16.0, 20.0, "Silence", [])]


def test_an_annotation_without_lowercase_letters_has_no_segments(salami):
    upper, lower = salami.segments(salami.read_lines("0.0\tZ\n2.0\tA, Intro, (sham)\n6.0\tEnd\n"), 6.0, 0.0)
    assert as_tuples(upper) == [(0.0, 2.0, "Z", []), (2.0, 6.0, "A – Intro", ["Lead: sham"])]
    assert lower == []


def test_without_end_the_piece_ends_with_salamis_audio(salami):
    upper, _ = salami.segments(salami.read_lines("0.0\tA, a\n5.0\tB, b\n"), 9.0, 0.0)
    assert as_tuples(upper)[-1] == (5.0, 9.0, "B", [])


def test_to_video_moves_cuts_and_drops(salami):
    S = salami.Segment
    layer = [S(0.0, 1.0, "x"), S(1.0, 1.04, "y"), S(1.04, 5.0, "z"), S(5.0, 9.0, "w"), S(9.0, 12.0, "v")]
    moved = salami.to_video(layer, -1.0, 8.0)
    # x lies before the video, y is too short once cut, v lies after it; w is cut at the video's end
    assert [(s.start, s.end, s.label) for s in moved] == [(0.04, 4.0, "z"), (4.0, 8.0, "w")]


# ------------------------------------------------------------------ the fixtures
def test_instruments_no_longer_hide_the_segment(built):
    segs = rows(built["SALAMI_2"], "structure-ann1.csv", 1)
    assert segs[:3] == [
        {"start": "0.1", "end": "0.564", "level": 1, "label": "Silence", "comments": ""},
        {"start": "0.564", "end": "5.291", "level": 1, "label": "b", "comments": "Lead: piano (starts)"},
        {"start": "5.291", "end": "10.08", "level": 1, "label": "b", "comments": ""},
    ]
    sections = rows(built["SALAMI_2"], "structure-ann1.csv", 2)
    assert [r["label"] for r in sections[:5]] == ["Silence", "A – Intro", "B", "B", "C – Verse"]


def test_times_move_to_the_video(built, sources):
    pair = sources.pairings["2"]
    assert float(pair["onset_in_youtube"]) - float(pair["onset_in_salami"]) == pytest.approx(0.1)
    first = rows(built["SALAMI_2"], "structure-ann1.csv", 2)[1]
    assert (first["start"], first["end"]) == ("0.564", "14.48")  # SALAMI: 0.464399092 and 14.379863945


def test_what_lies_outside_the_video_is_counted(built):
    p = built["SALAMI_51"]  # moved by -4.8 s: the opening Silence falls before the video, the end after it
    assert rows(p, "structure-ann1.csv", 2)[0] == {"start": "0.0", "end": "2.269", "level": 2, "label": "Z – Intro",
                                                    "comments": ""}
    assert p.outside["Structure (ann1)/sections"] == 2
    assert rows(p, "structure-ann1.csv", 2)[-1]["end"] == "234.0"
    for piece in built.values():
        for layer, n in piece.source_rows.items():
            name, level = layer.split("/")
            kept = rows(piece, piece.timelines[name], 2 if level == "sections" else 1)
            assert len(kept) + piece.outside[layer] == n, (piece.id, layer)


def test_the_media_length(built, salami):
    assert built["SALAMI_2"].media_length == 265.0
    assert built["SALAMI_51"].media_length == salami.VIDEO_LENGTHS["51"] == 234.0  # the pairing gives 0
    for piece in built.values():
        assert all(float(r["end"]) <= piece.media_length for _, rs in piece.csvs.values() for r in rs)


def test_three_files_three_timelines(built):
    assert list(built["SALAMI_275"].timelines) == ["Structure (ann1)", "Structure (ann2)", "Structure (ann2b)"]
    assert list(built["SALAMI_2"].timelines.values()) == ["structure-ann1.csv", "structure-ann2.csv"]


def test_an_annotation_without_segments(built):
    p = built["SALAMI_869"]
    assert rows(p, "structure-ann1.csv", 1) == [] and p.source_rows["Structure (ann1)/segments"] == 0
    assert rows(p, "structure-ann1.csv", 2)[1]["comments"] == "Lead: sham"


def test_lines_without_a_letter_are_comments(built):
    segs = rows(built["SALAMI_412"], "structure-ann2.csv", 1)
    assert any(r["label"] == "d – Bridge" and r["comments"] ==
               "Lead: rap (ends); at 243.845 s: Instrumental / Solo; Lead: trumpet" for r in segs)


# ------------------------------------------------------------------ metadata and script
def test_metadata(built):
    md = built["SALAMI_2"].metadata
    assert (md["title"], md["performer"], md["album"]) == ("For God And Country", "The Smashing Pumpkins", "Zeitgeist")
    assert md["genre"] == "Alternative Pop & Rock" and md["class"] == "popular" and md["salami id"] == "2"
    assert md["licence"] == md["analysis license"] == "CC0 1.0"
    assert md["analysis author"] == "SALAMI annotators #5 (ann1), #8 (ann2)"
    assert md["youtube coverage"] == "98.7% of SALAMI's audio"
    for part in ("Smith, J. B. L.", "https://www.youtube.com/watch?v=DKzFw_i6Ffg", "+0.100 s", "matching-salami"):
        assert part in md["notes"]
    assert "composer" not in md  # empty values are not set
    assert all('"' not in v for v in md.values())


def test_script(salami, built, tmp_path):
    script = salami.write_script(built["SALAMI_275"], tmp_path / "csv", tmp_path / "x.tla")
    lines = script.splitlines()
    assert lines[0].startswith('metadata set "title" "')
    assert "metadata set-media-length " + repr(built["SALAMI_275"].media_length) in lines
    assert 'timelines add hierarchy --name "Structure (ann2b)"' in lines
    assert (f'timelines import hierarchy by-time --target-name "Structure (ann2b)" '
            f'--file {tmp_path / "csv" / "structure-ann2b.csv"}') in lines
    assert not any(line.startswith("load-media") for line in lines)
    assert lines[-1] == f"save {tmp_path / 'x.tla'} --overwrite"


def test_roles(salami, built):
    assert salami.roles(built["SALAMI_275"]) == {"Structure (ann1)": {"role": "form"}}


def test_no_tilia_writes_csvs_and_scripts_only(salami, sources, tmp_path):
    assert salami.convert(["SALAMI_2"], tmp_path, sources=sources, run_tilia=False) == {}
    assert sorted(p.name for p in (tmp_path / "csv" / "SALAMI_2").iterdir()) == ["structure-ann1.csv",
                                                                                  "structure-ann2.csv"]
    assert (tmp_path / "scripts" / "SALAMI_2.txt").exists()
    assert not any((tmp_path / "tla").iterdir())


def test_unknown_items_are_refused(salami, tmp_path):
    with pytest.raises(SystemExit):
        salami.main(["--out", str(tmp_path), "--only", "SALAMI_61", "--no-tilia"])
