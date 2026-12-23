from core.version import APP_VERSION


def test_it_reports_dev_when_no_version_was_built_in():
    assert APP_VERSION == "dev"
