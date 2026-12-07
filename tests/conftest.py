import pytest

from hermes_cinema import db


@pytest.fixture
def conn():
    connection = db.connect(":memory:")
    yield connection
    connection.close()
