"""Fixtures: the pairings, SALAMI's metadata and the annotations of five pieces, downloaded (md5-checked) into the
cache."""
import importlib.util
from pathlib import Path

import pytest

SPEC = importlib.util.spec_from_file_location("salami_convert", Path(__file__).resolve().parents[1] / "convert.py")
convert = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(convert)

# 2: an instrument between the letters ("A, Intro, (piano, b"); 51: no video length in the pairing, and the start
# cut off; 275: three files (annotator 2's third layer, textfile2b); 412: lines with no letter; 869: an annotation
# with no lowercase letters
FIXTURES = ["SALAMI_2", "SALAMI_51", "SALAMI_275", "SALAMI_412", "SALAMI_869"]


@pytest.fixture(scope="session")
def salami():
    return convert


@pytest.fixture(scope="session")
def files():
    return convert.fetch_sources(FIXTURES)


@pytest.fixture(scope="session")
def sources(files):
    return convert.read_sources(files)


@pytest.fixture(scope="session")
def built(sources):
    return {item: convert.build_piece(item, sources) for item in FIXTURES}
