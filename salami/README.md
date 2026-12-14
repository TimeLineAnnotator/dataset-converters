# SALAMI v2.0, timed to YouTube

Converts the structural annotations of [SALAMI](https://github.com/DDMAL/salami-data-public) (CC0 1.0) into TiLiA
files that play the matching YouTube video, as paired by [matching-salami](https://github.com/jblsmith/matching-salami):
one per piece, 642, called `SALAMI_<id>.tla` after SALAMI's piece id (`SALAMI_2.tla`). Times are in seconds of the
video: SALAMI's times are moved by the pairing's offset, `t_video = t_salami - onset_in_salami + onset_in_youtube`,
and what lies outside the video is cut off.

Each file has one hierarchy timeline per annotator's file, **Structure (ann1)**, **Structure (ann2)** (and, for piece
275, **Structure (ann2b)**):

- level 2: the uppercase sections, labelled with the letter and the line's functions (`A – Intro`);
- level 1: the lowercase segments; a function on a line without an uppercase letter is added to the segment's label;
- Silence on both levels; the lead instruments (`(piano`, `piano)`) in the segment's comment (`Lead: piano (starts)`);
  a line with no letter as a comment, with its time in the video, on the segment it falls in.

[`NOTICE.md`](NOTICE.md) gives the details: the time shift and the cuts, the pieces without a video length, the
unlabelled segments, and which videos TiLiA can play (398 of 642: YouTube offers the others in formats TiLiA's player
cannot decode, or not at all).

## Run

Install as described in the top-level README, and set `TILIA` to the `tilia` executable and `QT_QPA_PLATFORM=offscreen`
if there is no display.

```
python salami/convert.py --out DIR [--only ID ...] [--package DIR] [--no-tilia] [--jobs N]
```

- The pairings (`salami_youtube_pairings.csv` of matching-salami at c93d581), SALAMI's metadata and the annotations of
  the pieces to convert (salami-data-public at 8e4f95d) are downloaded file by file into the cache and checked against
  `md5s.json` (1,151 files, 1.8 MB, for all pieces).
- `DIR/csv/<ID>/*.csv` and `DIR/scripts/<ID>.txt` are written for each piece, the script is run through TiLiA
  (`common.runner.run_script`) and saved as `DIR/tla/<ID>.tla`. TiLiA does not load the video: it would ask YouTube for
  its length. The script sets the pairing's video length, and the video's address is written into the saved file
  afterwards, as TiLiA writes it when it loads one. `DIR/summary.json` holds, for each level of each timeline, the
  number of components in the saved file, the number of units in the annotation and the number of those outside the
  video (`components + outside_video == source_rows`), and under `lint` the checks of `common.lint`.
- `--only` converts the given pieces, such as `SALAMI_2` (or `2`).
- `--package DIR` builds `DIR/salami-v2.0-tilia.zip` from the `.tla` files without their file paths, with `LICENSE` and
  `NOTICE.md`. The files keep the video's address.
- `--no-tilia` writes the CSVs and scripts only.

`convert.ipynb` does the full run into `DATASET_CONVERTERS_OUT`. `write_script` in `convert.py` is the one function
that makes the script text.

## Tests

```
pytest salami/tests
```

The tests read five pieces: 2 (instruments between the letters, `A, Intro, (piano, b`), 51 (no video length in the
pairing, and units before and after the video), 275 (three annotation files), 412 (lines with no letter) and 869 (an
annotation with no lowercase letters). They check the parsing of lines, the sections and segments, the time shift and
the cuts, the metadata and the script, and, through TiLiA, the counts in the saved files, the video's address, the
roles and the package.

## Earlier version

This converter replaces `salami2tilia.py`, which wrote the `.tla` JSON itself from a local checkout of SALAMI. It
keeps that script's layout of the timelines, and fixes its reading of instruments: it read `(piano, b` as one
instrument, so a letter written after an instrument that opens was lost: on 344 lines of the paired pieces, 325 of
them a segment's letter, whose unit was left unlabelled.
