"""Convert SALAMI's structural annotations (v2.0) into TiLiA files that play the matching YouTube video.

    python salami/convert.py --out DIR [--only ID ...] [--package DIR] [--no-tilia] [--jobs N]

SALAMI's audio cannot be shared. jblsmith/matching-salami pairs 671 of its pieces with YouTube videos,
found by audio fingerprint, and gives one onset in each, so that an annotation's times move to the video:

    t_video = t_salami - onset_in_salami + onset_in_youtube

What then lies outside the video is cut off. Each annotator's file is one hierarchy: SALAMI's uppercase
sections on level 2, its lowercase segments on level 1.
"""
import argparse
import csv
import json
import re
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from common.download import fetch  # noqa: E402
from common.lint import lint  # noqa: E402
from common.package import build_package  # noqa: E402
from common.roles import set_roles  # noqa: E402
from common.runner import run_script  # noqa: E402

SALAMI_COMMIT = "8e4f95d18a3ab628c53011fa5a43e9d3be27965d"
SALAMI_URL = f"https://raw.githubusercontent.com/DDMAL/salami-data-public/{SALAMI_COMMIT}/"
PAIRINGS_COMMIT = "c93d581563a381cde6353c3cba68d7c95d9b6573"
PAIRINGS_URL = (f"https://raw.githubusercontent.com/jblsmith/matching-salami/{PAIRINGS_COMMIT}/"
                "salami_youtube_pairings.csv")
PAIRINGS_MD5 = "ad655b9792a6ca24052e51a2540aafb3"
# md5 of every file of salami-data-public the converter reads: the metadata, and the annotations of the paired pieces
MD5S = json.loads((HERE / "md5s.json").read_text(encoding="utf-8"))
METADATA_FILES = ("metadata/metadata.csv", "metadata/SALAMI_iTunes_library.csv",
                  "metadata/id_index_internetarchive.csv", "metadata/id_index_isophonics.csv",
                  "metadata/id_index_rwc.csv")

PACKAGE_NAME = "salami-v2.0-tilia"
LICENCE_ID = "CC0-1.0"
LICENCE = "CC0 1.0"
CORPUS = "SALAMI (Structural Analysis of Large Amounts of Music Information), v2.0, DDMAL/salami-data-public"
CITATION = (
    "Smith, J. B. L., Burgoyne, J. A., Fujinaga, I., De Roure, D. and Downie, J. S. (2011) Design and creation "
    "of a large-scale database of structural annotations. Proceedings of the International Society for Music "
    "Information Retrieval Conference, Miami, FL, 555-560"
)
MATCHING = "jblsmith/matching-salami"

MIN_DURATION = 0.05  # seconds: a cut segment shorter than this is left out
# The pairings give no video length (0) for pieces 51 and 93. TiLiA drops what lies past the length YouTube reports
# when it loads the video, so 51's is YouTube's, as TiLiA 0.7.5 read it in December 2026. 93's video is gone.
VIDEO_LENGTHS = {"51": 234.0}
UPPER = re.compile(r"^[A-Z]'*$")
LOWER = re.compile(r"^[a-z]{1,2}'*(/[a-z]{1,2}'*)?$")

FORM_FIELDS = ["start", "end", "level", "label", "comments"]


# --------------------------------------------------------------------------- reading the source
def annotation_files(sid: str) -> list[str]:
    """The annotators' files of a piece, as named in the source: textfile1, textfile2, textfile2b."""
    prefix = f"annotations/{sid}/"
    return sorted(rel[len(prefix):-len(".txt")] for rel in MD5S if rel.startswith(prefix))


def item_id(sid: str) -> str:
    return f"SALAMI_{sid}"


def salami_id(item: str) -> str:
    return item.removeprefix("SALAMI_")


ITEMS = [item_id(sid) for sid in sorted({rel.split("/")[1] for rel in MD5S if rel.startswith("annotations/")}, key=int)]


def fetch_sources(items=ITEMS, cache_dir=None, threads: int = 8) -> dict[str, Path]:
    """Download (checksummed, cached) the pairings, the metadata and the annotations of ``items``.
    Returns relative path -> local path; the pairings are under "salami_youtube_pairings.csv"."""
    rels = list(METADATA_FILES)
    for item in items:
        sid = salami_id(item)
        rels += [f"annotations/{sid}/{name}.txt" for name in annotation_files(sid)]
    with ThreadPoolExecutor(threads) as pool:
        paths = dict(zip(rels, pool.map(lambda rel: fetch(SALAMI_URL + rel, MD5S[rel], cache_dir=cache_dir), rels)))
    paths["salami_youtube_pairings.csv"] = fetch(PAIRINGS_URL, PAIRINGS_MD5, cache_dir=cache_dir)
    return paths


def read_csv(path, key: str) -> dict[str, dict]:
    with open(path, encoding="utf-8", newline="") as f:
        return {r[key]: r for r in csv.DictReader(f)}


@dataclass
class Sources:
    pairings: dict[str, dict]
    metadata: dict[str, dict]
    itunes: dict[str, dict]
    internet_archive: dict[str, dict]
    isophonics: dict[str, dict]
    rwc: dict[str, dict]
    files: dict[str, Path]

    def annotation(self, sid: str, name: str) -> str:
        return self.files[f"annotations/{sid}/{name}.txt"].read_text(encoding="utf-8")


def read_sources(files: dict[str, Path]) -> Sources:
    return Sources(
        pairings=read_csv(files["salami_youtube_pairings.csv"], "salami_id"),
        metadata=read_csv(files["metadata/metadata.csv"], "SONG_ID"),
        itunes=read_csv(files["metadata/SALAMI_iTunes_library.csv"], "salami_id"),
        internet_archive=read_csv(files["metadata/id_index_internetarchive.csv"], "SONG_ID"),
        isophonics=read_csv(files["metadata/id_index_isophonics.csv"], "SONG_ID"),
        rwc=read_csv(files["metadata/id_index_rwc.csv"], "SONG_ID"),
        files=files,
    )


# --------------------------------------------------------------------------- one annotation line
@dataclass
class Line:
    time: float
    upper: str | None = None
    lower: str | None = None
    functions: list[str] = field(default_factory=list)
    instruments: list[str] = field(default_factory=list)
    special: str | None = None  # "Silence" or "End"


def parse_line(time: float, text: str) -> Line:
    """One line of an annotation, as SALAMI's guide and parser read it: comma-separated tokens, each an uppercase
    letter (a section), a lowercase one (a segment), Silence or End, an instrument (a token that opens with "(" or
    closes with ")") or else a function. A token such as "b (horns" is a letter and an instrument."""
    line = Line(time)

    def word(t):
        if t.lower() in ("silence", "end"):
            line.special = t.capitalize()
        elif UPPER.match(t):
            line.upper = t
        elif LOWER.match(t):
            line.lower = t
        else:
            line.functions.append(t)

    for raw in text.split(","):
        t = raw.strip()
        if not t:
            continue
        if "(" in t:
            head, _, rest = t.partition("(")
            if head.strip():
                word(head.strip())
            line.instruments.append("(" + rest.strip())
        elif ")" in t:
            line.instruments.append(t)
        else:
            word(t)
    return line


def read_lines(text: str) -> list[Line]:
    """The annotation's lines in time order (lines at the same time keep the file's order)."""
    lines = []
    for raw in text.splitlines():
        time, _, rest = raw.partition("\t")
        if time.strip() and rest.strip():
            lines.append(parse_line(float(time), rest))
    return sorted(lines, key=lambda line: line.time)


def function_text(functions: list[str]) -> str:
    return " / ".join(f.replace("_", " ") for f in functions)


def instrument_text(tokens: list[str]) -> str:
    """'(oboe' -> 'oboe (starts)', 'oboe)' -> 'oboe (ends)', '(oboe)' -> 'oboe'."""
    out = []
    for t in tokens:
        name = t.strip("()_ ").replace("_", " ")
        if t.startswith("(") and ")" not in t:
            name += " (starts)"
        elif ")" in t and not t.startswith("("):
            name += " (ends)"
        out.append(name)
    return ", ".join(out)


# --------------------------------------------------------------------------- segments
@dataclass
class Segment:
    start: float
    end: float | None
    label: str
    comments: list[str] = field(default_factory=list)


def segments(lines: list[Line], salami_length: float, shift: float) -> tuple[list[Segment], list[Segment]]:
    """(sections, segments) in SALAMI's time: the uppercase and the lowercase layer.

    A line with an uppercase letter starts a section, labelled with the letter and the line's functions
    ("A – Verse"); a line with a lowercase letter starts a segment, which takes the functions when the line has
    no uppercase letter. An uppercase letter without a lowercase one also starts a segment, without a label, so
    that the segments stay inside the sections, unless the annotation has no lowercase layer at all. Silence is a
    section and a segment; End closes the piece. A line's instruments are a comment on its segment (on its
    section where there are no segments); a line with no letter at all is noted on the unit it falls in, with its
    time in the video (``shift`` is added). Units of no duration, such as a Silence at the time of End, are left
    out."""
    has_lower = any(line.lower for line in lines)
    end_time = next((line.time for line in lines if line.special == "End"), None)
    if end_time is None:
        end_time = max([salami_length] + [line.time for line in lines])
    upper, lower, loose = [], [], []
    for line in lines:
        if line.special == "End":
            break
        if line.special == "Silence":
            upper.append(Segment(line.time, None, "Silence"))
            lower.append(Segment(line.time, None, "Silence"))
            continue
        functions = function_text(line.functions)
        lead = f"Lead: {instrument_text(line.instruments)}" if line.instruments else ""
        if line.upper:
            upper.append(Segment(line.time, None, line.upper + (f" – {functions}" if functions else "")))
        if line.lower or (line.upper and has_lower):
            label = line.lower or ""
            if functions and not line.upper:
                label = f"{label} – {functions}" if label else functions
            lower.append(Segment(line.time, None, label, [lead] if lead else []))
        elif line.upper and lead:
            upper[-1].comments.append(lead)
        elif not line.upper and (functions or lead):
            loose.append((line.time, "; ".join(filter(None, [functions, lead]))))
    for layer in (upper, lower):
        for a, b in zip(layer, layer[1:] + [Segment(end_time, None, "")]):
            a.end = b.start
    upper = [s for s in upper if s.end > s.start]
    lower = [s for s in lower if s.end > s.start]
    for t, note in loose:
        target = next((s for s in (lower or upper) if s.start <= t < s.end), None)
        if target is not None:
            target.comments.append(f"at {t + shift:.3f} s: {note}")
    return upper, lower


def to_video(layer: list[Segment], shift: float, length: float) -> list[Segment]:
    """The segments moved by ``shift`` and cut to the video; those left shorter than MIN_DURATION are dropped."""
    out = []
    for s in layer:
        start, end = max(0.0, s.start + shift), min(length, s.end + shift)
        if end - start >= MIN_DURATION:
            out.append(Segment(round(start, 3), round(end, 3), s.label, s.comments))
    return out


# --------------------------------------------------------------------------- one piece
@dataclass
class Converted:
    id: str
    csvs: dict[str, tuple[list[str], list[dict]]]  # file name -> (fields, rows)
    timelines: dict[str, str]  # timeline name -> its CSV
    media_length: float
    youtube_url: str
    source_rows: dict[str, int]  # layer -> units in the annotation
    outside: dict[str, int]  # layer -> units that lie outside the video
    metadata: dict[str, str]


def timeline_name(annotation: str) -> str:
    """textfile1 -> Structure (ann1), textfile2b -> Structure (ann2b)."""
    return f"Structure (ann{annotation.removeprefix('textfile')})"


def annotator(meta_row: dict, annotation: str) -> str:
    """SALAMI's id of the annotator of textfile1, textfile2 or textfile2b (annotator 2's third layer)."""
    return meta_row[f"ANNOTATOR{annotation.removeprefix('textfile')[0]}"]


def describe(sid: str, sources: Sources) -> dict[str, str]:
    """Title, performer, composer and album, from the source collection's own index where there is one."""
    m = sources.metadata[sid]
    title, performer, composer, album = m["SONG_TITLE"].replace("_", " "), m["ARTIST"].replace("_", " "), "", ""
    if sid in sources.itunes:
        x = sources.itunes[sid]
        title, performer, composer, album = x["Name"] or title, x["Artist"] or performer, x["Composer"], x["Album"]
    elif sid in sources.internet_archive:
        x = sources.internet_archive[sid]
        title, performer, album = x["TITLE"], x["ARTIST"], x["ALBUM"]
    elif sid in sources.isophonics:
        x = sources.isophonics[sid]
        title, performer, album = x["TITLE"], x["ARTIST"], x["ALBUM"]
    elif sid in sources.rwc:
        title, performer = sources.rwc[sid]["TITLE"], sources.rwc[sid]["ARTIST"]
        composer = performer.split("/")[0]
    genre = m["GENRE"].replace("___", " & ").replace("_-_", " – ").replace("_", " ")
    return {"title": title, "performer": performer, "composer": composer, "album": album, "genre": genre}


def piece_metadata(sid: str, sources: Sources, annotations: list[str], url: str, shift: float) -> dict[str, str]:
    m, pair = sources.metadata[sid], sources.pairings[sid]
    coverage = f"{100 * float(pair['coverage_percent']):.1f}%"
    authors = ", ".join(f"#{annotator(m, a)} (ann{a.removeprefix('textfile')})" for a in annotations)
    notes = (f"Structural annotation of SALAMI piece {sid} ({m['SOURCE']}) from {CORPUS}, licensed {LICENCE}. "
             f"Please cite: {CITATION}. Timed to the YouTube video {url}, which {MATCHING} matched to SALAMI's audio "
             f"(it covers {coverage} of it): SALAMI's times are moved by {shift:+.3f} s, and what lies outside the "
             f"video is cut off. Uppercase sections on level 2, with SALAMI's functions; lowercase segments on "
             f"level 1; lead instruments in the comments. Converted to TiLiA.")
    values = {**describe(sid, sources), "class": m["CLASS"], "salami id": sid, "salami source": m["SOURCE"],
              "youtube coverage": f"{coverage} of SALAMI's audio", "corpus": CORPUS, "licence": LICENCE,
              # the fields TiLiA's web platform reads for an analysis's author and licence
              "analysis author": f"SALAMI annotators {authors}", "analysis license": LICENCE, "notes": notes}
    return {k: v for k, v in values.items() if v}


def form_rows(sections: list[Segment], segs: list[Segment]) -> list[dict]:
    return [{"start": repr(s.start), "end": repr(s.end), "level": level, "label": s.label,
             "comments": "; ".join(s.comments)}
            for level, layer in ((2, sections), (1, segs)) for s in layer]


def media_length(pair: dict, layers: list[list[Segment]], shift: float) -> float:
    """The video's length. Where the pairing has none (0), the length YouTube gives (VIDEO_LENGTHS), else the end of
    SALAMI's audio and annotations on the video."""
    if float(pair["youtube_length"]) > 0:
        return float(pair["youtube_length"])
    if pair["salami_id"] in VIDEO_LENGTHS:
        return VIDEO_LENGTHS[pair["salami_id"]]
    end = max([float(pair["salami_length"])] + [s.end for layer in layers for s in layer])
    return round(end + shift, 3)


def build_piece(item: str, sources: Sources) -> Converted:
    sid = salami_id(item)
    pair = sources.pairings[sid]
    shift = float(pair["onset_in_youtube"]) - float(pair["onset_in_salami"])
    url = f"https://www.youtube.com/watch?v={pair['youtube_id']}"
    annotations = annotation_files(sid)
    parsed = {a: segments(read_lines(sources.annotation(sid, a)), float(pair["salami_length"]), shift)
              for a in annotations}
    length = media_length(pair, [layer for both in parsed.values() for layer in both], shift)
    csvs, timelines, source_rows, outside = {}, {}, {}, {}
    for a, (sections, segs) in parsed.items():
        name = timeline_name(a)
        kept = to_video(sections, shift, length), to_video(segs, shift, length)
        file = f"{a.replace('textfile', 'structure-ann')}.csv"
        csvs[file] = (FORM_FIELDS, form_rows(*kept))
        timelines[name] = file
        for layer, before, after in (("sections", sections, kept[0]), ("segments", segs, kept[1])):
            source_rows[f"{name}/{layer}"] = len(before)
            outside[f"{name}/{layer}"] = len(before) - len(after)
    return Converted(item, csvs, timelines, length, url, source_rows, outside,
                     piece_metadata(sid, sources, annotations, url, shift))


def write_csvs(converted: Converted, out: Path) -> Path:
    folder = out / "csv" / converted.id
    folder.mkdir(parents=True, exist_ok=True)
    for name, (fields, rows) in converted.csvs.items():
        with open(folder / name, "w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fields, lineterminator="\n")
            w.writeheader()
            w.writerows(rows)
    return folder


# --------------------------------------------------------------------------- the TiLiA script
def _q(value: str) -> str:
    """A value for TiLiA's command line, which splits on single spaces and has no escapes."""
    return '"' + " ".join(str(value).replace('"', "'").split()) + '"'


def write_script(converted: Converted, csv_dir: Path, tla_path: Path) -> str:
    """The text of the TiLiA script for one piece. Only this function depends on how TiLiA is driven.

    The video is not loaded here: TiLiA would ask YouTube for its length. The media length is the pairing's,
    and the video's address is written into the saved file (``set_media``)."""
    lines = [f"metadata set {_q(k)} {_q(v)}" for k, v in converted.metadata.items()]
    lines.append(f"metadata set-media-length {converted.media_length!r}")
    lines += [f"timelines add hierarchy --name {_q(name)}" for name in converted.timelines]
    for name, file in converted.timelines.items():
        if converted.csvs[file][1]:
            lines.append(f"timelines import hierarchy by-time --target-name {_q(name)} --file {Path(csv_dir) / file}")
    lines.append(f"save {tla_path} --overwrite")
    return "\n".join(lines) + "\n"


def roles(converted: Converted) -> dict[str, dict[str, str]]:
    """The first annotator's structure is the file's form; the others are further opinions."""
    return {next(iter(converted.timelines)): {"role": "form"}}


def set_media(tla_path, url: str) -> None:
    """Point the saved file at the YouTube video, as TiLiA does when it loads one."""
    path = Path(tla_path)
    data = json.loads(path.read_text(encoding="utf-8"))
    data["media_path"] = url
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)


# --------------------------------------------------------------------------- counting the saved files
def count_tla(path) -> dict[str, int]:
    """Components per layer (a structure timeline's level) in a saved .tla file."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    out = {}
    for t in data["timelines"].values():
        if t.get("kind", "").lower() != "hierarchy":
            continue
        c = t.get("components", {})
        comps = list(c.values()) if isinstance(c, dict) else list(c)
        out[f"{t['name']}/sections"] = sum(1 for x in comps if x.get("level") == 2)
        out[f"{t['name']}/segments"] = sum(1 for x in comps if x.get("level") == 1)
    return out


def convert(items, out: Path, *, sources=None, run_tilia=True, jobs: int = 4) -> dict:
    """Write CSVs, scripts and (with ``run_tilia``) .tla files for ``items``; returns the summary.

    TiLiA runs in separate processes, ``jobs`` at a time; the summary keeps the order of ``items``.
    """
    out = Path(out)
    sources = sources or read_sources(fetch_sources(items))
    (out / "scripts").mkdir(parents=True, exist_ok=True)
    (out / "tla").mkdir(parents=True, exist_ok=True)
    converted, scripts = {}, {}
    for item in items:
        c = build_piece(item, sources)
        csv_dir = write_csvs(c, out).resolve()
        tla = (out / "tla" / f"{item}.tla").resolve()
        scripts[item] = out / "scripts" / f"{item}.txt"
        scripts[item].write_text(write_script(c, csv_dir, tla), encoding="utf-8")
        converted[item] = c
    if not run_tilia:
        return {}

    def run(item):
        tla = (out / "tla" / f"{item}.tla").resolve()
        run_script(scripts[item], check=True)
        set_roles(tla, roles(converted[item]))
        set_media(tla, converted[item].youtube_url)
        counted = count_tla(tla)
        print(f"{item}: {counted}", flush=True)
        return item, counted

    with ThreadPoolExecutor(max_workers=max(1, jobs)) as pool:
        counts = dict(pool.map(run, items))
    summary = {}
    for item in items:
        c = converted[item]
        summary[item] = {layer: {"components": counts[item][layer], "source_rows": rows,
                                 "outside_video": c.outside[layer]} for layer, rows in c.source_rows.items()}
        summary[item]["lint"] = lint(out / "tla" / f"{item}.tla")
    (out / "summary.json").write_text(json.dumps(summary, indent=1) + "\n", encoding="utf-8")
    return summary


def package(out: Path, package_dir: Path) -> Path:
    """Zip the .tla files of ``out`` without their file paths, with LICENSE and NOTICE.md. They keep the video's
    address: it is what they are timed to, and no media is in the package."""
    out = Path(out)
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        files = []
        for tla in sorted((out / "tla").glob("*.tla")):
            data = json.loads(tla.read_text(encoding="utf-8"))
            data["file_path"] = ""
            target = Path(tmp) / tla.name
            target.write_text(json.dumps(data), encoding="utf-8")
            files.append(target)
        return build_package(PACKAGE_NAME, files, LICENCE_ID, (HERE / "NOTICE.md").read_text(encoding="utf-8"),
                             out_dir=package_dir)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--only", nargs="+", metavar="ID",
                    help=f"pieces to convert, e.g. SALAMI_2 or 2 (default: all {len(ITEMS)})")
    ap.add_argument("--package", type=Path, metavar="DIR", help="also build the zip package in DIR")
    ap.add_argument("--jobs", type=int, default=4, help="TiLiA processes at a time")
    ap.add_argument("--no-tilia", action="store_true", help="write the CSVs and scripts only")
    args = ap.parse_args(argv)
    items = [item_id(i) if i.isdigit() else i for i in args.only] if args.only else ITEMS
    unknown = [i for i in items if i not in ITEMS]
    if unknown:
        ap.error(f"unknown piece(s): {', '.join(unknown)}")
    convert(items, args.out, run_tilia=not args.no_tilia, jobs=args.jobs)
    if args.package:
        if args.no_tilia:
            ap.error("--package needs the .tla files: drop --no-tilia")
        print(package(args.out, args.package))


if __name__ == "__main__":
    main()
