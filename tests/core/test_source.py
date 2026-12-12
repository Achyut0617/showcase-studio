import pytest

from showcase.core.source import project_name_from_source, split_browser_url


@pytest.mark.parametrize(
    "src,expected",
    [
        ("https://github.com/Achyut0617/NearbyConnect", "nearbyconnect"),
        ("https://github.com/Achyut0617/NearbyConnect.git", "nearbyconnect"),
        ("https://github.com/Achyut0617/NearbyConnect/", "nearbyconnect"),
        ("git@github.com:Achyut0617/StealthLedger-v1.git", "stealthledger-v1"),
        ("/home/me/My Project", "my-project"),
        ("C:\\code\\Smart_Scholar", "smart-scholar"),
        ("https://github.com/Achyut0617/NearbyConnect?tab=readme", "nearbyconnect"),
        ("https://github.com/Achyut0617/NearbyConnect#readme", "nearbyconnect"),
        ("https://github.com/Achyut0617/NearbyConnect/tree/main", "nearbyconnect"),
        ("https://github.com/Achyut0617/revivo/blob/dev/app/build.gradle", "revivo"),
        ("https://gitlab.com/group/sub/my-tool/-/tree/main", "my-tool"),
    ],
)
def test_project_name(src, expected):
    assert project_name_from_source(src) == expected


def test_empty_source_raises():
    with pytest.raises(ValueError):
        project_name_from_source("  ")


def test_source_with_no_usable_characters_raises():
    with pytest.raises(ValueError):
        project_name_from_source("https://github.com/!!!/")


def test_dot_paths_use_the_folder_they_point_to(tmp_path, monkeypatch):
    project = tmp_path / "Revivo_App"
    (project / "sub").mkdir(parents=True)
    monkeypatch.chdir(project)
    assert project_name_from_source(".") == "revivo-app"
    assert project_name_from_source("./") == "revivo-app"
    monkeypatch.chdir(project / "sub")
    assert project_name_from_source("..") == "revivo-app"


@pytest.mark.parametrize(
    "src,expected",
    [
        ("https://github.com/u/repo/tree/dev/src", ("https://github.com/u/repo", "dev")),
        ("https://github.com/u/repo/blob/main/README.md", ("https://github.com/u/repo", "main")),
        ("https://gitlab.com/g/repo/-/tree/v2", ("https://gitlab.com/g/repo", "v2")),
        ("https://github.com/u/repo", ("https://github.com/u/repo", None)),
        ("https://github.com/u/tree", ("https://github.com/u/tree", None)),
        ("git@github.com:u/repo.git", ("git@github.com:u/repo.git", None)),
        ("/home/me/tree/blob/x", ("/home/me/tree/blob/x", None)),
    ],
)
def test_split_browser_url(src, expected):
    assert split_browser_url(src) == expected
