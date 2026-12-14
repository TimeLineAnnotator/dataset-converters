# SALAMI v2.0, timed to YouTube, as TiLiA files

642 pieces of popular, jazz, classical and world music, one `.tla` file each, with the structural
annotations of *SALAMI* (Structural Analysis of Large Amounts of Music Information), version 2.0
(<https://github.com/DDMAL/salami-data-public>, commit 8e4f95d), timed to the YouTube videos that
*matching-salami* (<https://github.com/jblsmith/matching-salami>, commit c93d581) pairs with SALAMI's audio.
Each file plays its video in TiLiA. No audio or video is in this package.

## Licence and attribution

SALAMI's annotations are released under Creative Commons Zero 1.0 (see `LICENSE`), which dedicates them to
the public domain, and so are these files. SALAMI asks that work based on its data cite:

> Smith, J. B. L., Burgoyne, J. A., Fujinaga, I., De Roure, D. and Downie, J. S. (2011) Design and creation of
> a large-scale database of structural annotations. Proceedings of the International Society for Music
> Information Retrieval Conference, Miami, FL, 555-560.

The pairings with YouTube (the video of each piece and the offset between it and SALAMI's audio) are from
matching-salami's `salami_youtube_pairings.csv` (by jblsmith), found by audio fingerprint with Dan Ellis's audfprint. That
repository states no licence. The videos belong to those who posted them; the files only point to them.

The converter is at <https://github.com/TimeLineAnnotator/dataset-converters> (folder `salami/`).

## What a file holds

Each file is named `SALAMI_<id>.tla` after SALAMI's piece id, such as `SALAMI_2.tla`. Times are in seconds of
the video. Every annotator's file of the piece is one hierarchy timeline:

| Timeline | Source |
| --- | --- |
| Structure (ann1) | `annotations/<id>/textfile1.txt` |
| Structure (ann2) | `annotations/<id>/textfile2.txt` |
| Structure (ann2b) | `annotations/275/textfile2b.txt`, a third layer by annotator 2 (piece 275 only) |

Pieces with one annotation have one timeline. On each:

- **Level 2** holds SALAMI's uppercase sections (A, B, C, A', Z, ...). A section's label is its letter and the
  functions on its line, such as `A – Intro` or `C – Verse / Solo` (underscores read as spaces).
- **Level 1** holds the lowercase segments (a, b, a', aa, ...). A function on a line with a lowercase letter and
  no uppercase one is added to the segment's label (`i – Pre-Chorus`).
- **Silence** is a section and a segment. **End** closes the piece.
- The lead instruments that SALAMI writes in parentheses are in the comment of the segment where they start or end:
  `Lead: piano (starts)`, `Lead: piano (ends)`, `Lead: voice`.

The first annotator's timeline has the role `form`.

File metadata: title, performer, composer and album (from the index of SALAMI's source collection: iTunes for
Codaich, Internet Archive, Isophonics or RWC), genre and class, SALAMI's id and source, the share of SALAMI's
audio the video covers, the annotators' SALAMI ids, licence and notes.

## What the conversion did

- **Time.** SALAMI's times are moved to the video by the offset in the pairing,
  `t_video = t_salami - onset_in_salami + onset_in_youtube`, and rounded to the millisecond. What then lies
  before the video's start or after its end is cut off; a unit left shorter than 0.05 s, or wholly outside the
  video, is left out. The converter's `summary.json` counts them per timeline and level (`outside_video`; 302
  sections and 673 segments, out of 12,473 and 39,385). The pairings cover between 14% and 99.8% of SALAMI's
  audio; each file's metadata says how much (`youtube coverage`).
- **Video length.** The file's media length is the pairing's video length. The pairing has none for pieces 51 and
  93: 51's is the length YouTube gives (234 s); 93's video is gone, and its length is the end of SALAMI's audio
  on the video.
- **Sections and segments.** A line with an uppercase letter and no lowercase one starts an unlabelled segment, so
  that the segments stay inside the sections (232 segments), except in an annotation with no lowercase letters at
  all, which has no level 1 (annotator 1 of piece 869). Units of no duration, such as a Silence written at the time
  of End, are left out.
- **Lines with no letter.** A line with only functions or instruments starts no unit. It is noted in the comment of
  the segment it falls in, with its time in the video: `at 243.845 s: Instrumental / Solo; Lead: trumpet` (10
  lines).
- **Pieces.** matching-salami pairs 671 pieces with videos. 29 of them have no public annotation in SALAMI and
  are not converted.

## The videos

TiLiA plays these videos in YouTube's embedded player, inside the Qt WebEngine that comes with PySide6. That engine
decodes VP9, AV1 and Opus, but not H.264 or AAC. A video therefore plays only if YouTube offers it in VP9 or AV1 and
with Opus audio. In December 2026, the 642 videos were each loaded in that player (Qt WebEngine 6.11.2,
Chromium 140), from one place in Europe; what YouTube allows differs by country.

| Videos | In TiLiA |
| --- | --- |
| 398 | load: YouTube offers VP9 or AV1 video and Opus audio |
| 54 | fail: the video is offered in H.264 only |
| 30 | fail: the video is offered in VP9, but its audio in AAC only |
| 83 | not available: removed or private |
| 76 | not available to the embedded player ("Video not available"), for instance in that country |
| 1 | not available: age-restricted |

The 84 that fail give "The requested content cannot be played in an HTML5 player" (YouTube's `html5.missingapi`,
reported to TiLiA as error 5; TimeLineAnnotator/desktop#589). They fail in the same way when loaded in TiLiA by hand:
it is not a fault of these files. In every case the file still opens, and the annotations stay.
They can be followed with another copy of the same recording loaded as local media; a different recording would
need a new offset.
