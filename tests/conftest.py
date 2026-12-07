import zipfile

import pytest

from hermes_cinema import db


@pytest.fixture
def conn():
    connection = db.connect(":memory:")
    yield connection
    connection.close()


FILES = {
    "watched.csv": "Date,Name,Year,Letterboxd URI\n"
    "2026-01-01,Alien,1979,https://boxd.it/a1\n"
    "2026-01-01,Heat,1995,https://boxd.it/h1\n",
    "ratings.csv": "Date,Name,Year,Letterboxd URI,Rating\n2026-01-02,Alien,1979,https://boxd.it/a1,4.5\n",
    "diary.csv": "Date,Name,Year,Letterboxd URI,Rating,Rewatch,Tags,Watched Date\n"
    "2026-01-02,Alien,1979,https://boxd.it/d1,4.5,,,2026-01-01\n"
    "2026-01-03,Heat,1995,https://boxd.it/d2,,Yes,vu au cinéma,2026-01-03\n",
    "reviews.csv": "Date,Name,Year,Letterboxd URI,Rating,Rewatch,Review,Tags,Watched Date\n"
    '2026-01-02,Alien,1979,https://boxd.it/r1,4.5,,"Great, tense. ",,2026-01-01\n',
    "watchlist.csv": "Date,Name,Year,Letterboxd URI\n2026-01-05,Dune,2021,https://boxd.it/w1\n",
    "likes/films.csv": "Date,Name,Year,Letterboxd URI\n2026-01-02,Alien,1979,https://boxd.it/a1\n",
}


@pytest.fixture
def export_zip(tmp_path):
    path = tmp_path / "letterboxd-export.zip"
    with zipfile.ZipFile(path, "w") as zf:
        for name, content in FILES.items():
            zf.writestr(name, content)
    return path
