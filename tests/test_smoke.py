import hermes_cinema
from hermes_cinema.config import Settings


def test_package_version():
    assert hermes_cinema.__version__


def test_settings_defaults():
    settings = Settings(_env_file=None)
    assert settings.db_path.name == "hermes_cinema.db"
