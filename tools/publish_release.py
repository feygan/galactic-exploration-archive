"""Publish the two checked Windows packages and fast-forward the public homepage."""

from argparse import ArgumentParser
from hashlib import file_digest
import json
import os
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
from time import sleep
from urllib.error import URLError
from urllib.request import Request, urlopen


REPOSITORY = "feygan/galactic-exploration-archive"
REPO_URL = f"https://github.com/{REPOSITORY}"
API = f"repos/{REPOSITORY}"
ROOT = Path(__file__).resolve().parents[1]
VERSION = re.compile(r"v(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)")
SUFFIXES = ("Windows-x64", "Update")


def gh(*args):
    return subprocess.check_output(["gh", *args], encoding="utf-8")


def api(path, *args):
    return json.loads(gh("api", f"{API}/{path}", *args))


def ref(name):
    return api(f"git/ref/{name}")["object"]["sha"]


def workflows_at(commit):
    return {file["path"]: file["sha"] for file in api(f"contents/.github/workflows?ref={commit}")}


def changelog_notes(tag):
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    for suffix in SUFFIXES:
        name = f"GalacticExplorationArchive-{tag}-{suffix}.zip"
        if f"{REPO_URL}/releases/download/{tag}/{name}" not in readme:
            raise ValueError(f"Update the homepage download link for {name}.")
    if f"## New in {tag}" not in readme or not re.search(
        rf"^\*\*Current release[^\n]* {re.escape(tag)}\*\*$", readme, re.MULTILINE,
    ):
        raise ValueError(f"Update the homepage version and feature summary to {tag}.")
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    notes = next((block for block in re.split(r"(?m)^## ", changelog)
                  if block.startswith(f"[{tag}]({REPO_URL}/releases/tag/{tag})\n")), None)
    if notes is None or not notes.partition("\n")[2].strip():
        raise ValueError(f"Add a changelog section for {tag} linked to its release.")
    return notes.partition("\n")[2].strip() + "\n"


def package_manifest(directory, tag):
    packages = {}
    for suffix in SUFFIXES:
        path = directory / f"GalacticExplorationArchive-{tag}-{suffix}.zip"
        with path.open("rb") as archive:
            if archive.read(4) != b"PK\x03\x04":
                raise ValueError(f"{path.name} is missing a ZIP header.")
            archive.seek(0)
            digest = "sha256:" + file_digest(archive, "sha256").hexdigest()
        packages[path.name] = (path, path.stat().st_size, digest)
    return packages


def upload_state(release, packages):
    uploaded = set()
    for asset in release["assets"]:
        name = asset["name"]
        expected = packages.get(name)
        if not expected or (asset["size"], asset.get("digest")) != expected[1:] or asset["state"] != "uploaded":
            raise ValueError(f"The existing release asset {name} differs from the checked package.")
        uploaded.add(name)
    return uploaded


def verify_public_download(url):
    request = Request(url, headers={"Range": "bytes=0-3"})
    for attempt in range(3):
        try:
            with urlopen(request, timeout=20) as response:
                if response.status in (200, 206) and response.read(4) == b"PK\x03\x04":
                    return
        except (URLError, TimeoutError):
            pass
        if attempt < 2:
            sleep(2 ** attempt)
    raise ValueError(f"The public download is not available at {url}.")


def publish(tag, directory):
    version = VERSION.fullmatch(tag)
    commit = os.environ["GITHUB_SHA"]
    if (not version or os.environ["GITHUB_REPOSITORY"] != REPOSITORY
            or os.environ["GITHUB_REF"] != f"refs/heads/release/{tag}"
            or not re.fullmatch(r"[a-f0-9]{40}", commit)):
        raise ValueError("Publish from a matching release/vX.Y.Z branch in the Archive repository.")
    if ref(f"heads/release/{tag}") != commit:
        raise ValueError("The release branch moved during this build. Use the latest run.")
    if json.loads((ROOT / "package.json").read_text(encoding="utf-8"))["version"] != tag[1:]:
        raise ValueError("The version in package.json differs from the release tag.")
    notes = changelog_notes(tag)
    packages = package_manifest(directory, tag)
    main = ref("heads/main")
    if main != commit and api(f"compare/{main}...{commit}")["status"] != "ahead":
        raise ValueError("The release is not based on the current main branch.")
    if main != commit and workflows_at(main) != workflows_at(commit):
        raise ValueError("Deploy workflow changes to main separately before preparing a versioned release.")

    releases = [
        release for page in api("releases?per_page=100", "--paginate", "--slurp") for release in page
        if release["tag_name"] == tag or (not release["draft"] and not release["prerelease"])
    ]
    for release in releases:
        other = VERSION.fullmatch(release["tag_name"])
        if other and release["tag_name"] != tag and tuple(map(int, other.groups())) > tuple(map(int, version.groups())):
            raise ValueError("A later stable release already exists.")
    existing = [release for release in releases if release["tag_name"] == tag]
    if len(existing) > 1:
        raise ValueError("Multiple releases share this tag. Check the release drafts.")
    if existing:
        release = existing[0]
        target = release["target_commitish"] if release["draft"] else ref(f"tags/{tag}")
        if target != commit:
            raise ValueError("The existing release targets a different commit.")
    else:
        with TemporaryDirectory() as temp:
            request = Path(temp) / "release-request.json"
            request.write_text(json.dumps({
                "tag_name": tag, "target_commitish": commit, "name": tag, "body": notes, "draft": True,
            }), encoding="utf-8")
            # The list endpoint may not show a new draft until after creation returns.
            release = api("releases", "--method", "POST", "--input", str(request))
        if release["tag_name"] != tag or release["target_commitish"] != commit or not release["draft"]:
            raise ValueError("GitHub returned a draft for a different release or source commit.")

    uploaded = upload_state(release, packages)
    if release["draft"]:
        missing = [str(package[0]) for name, package in packages.items() if name not in uploaded]
        if missing:
            gh("release", "upload", tag, *missing, "--repo", REPOSITORY)
        release = api(f"releases/{release['id']}")
        if upload_state(release, packages) != set(packages):
            raise ValueError("Both verified ZIPs must be attached before publication.")
        if ref(f"heads/release/{tag}") != commit or ref("heads/main") not in (main, commit):
            raise ValueError("A release branch moved during upload. Check the draft before retrying.")
        gh("release", "edit", tag, "--repo", REPOSITORY, "--draft=false", "--latest")

    public = api(f"releases/{release['id']}")
    if (public["draft"] or public["prerelease"] or ref(f"tags/{tag}") != commit
            or upload_state(public, packages) != set(packages)):
        raise ValueError("The published release does not match the checked source and ZIPs.")
    for asset in public["assets"]:
        url = f"{REPO_URL}/releases/download/{tag}/{asset['name']}"
        if asset["browser_download_url"] != url:
            raise ValueError("The public download URL differs from the homepage URL.")
        verify_public_download(url)
    if ref("heads/main") != commit:
        moved = api("git/refs/heads/main", "--method", "PATCH", "-f", f"sha={commit}", "-F", "force=false")
        if moved["object"]["sha"] != commit:
            raise ValueError("GitHub returned an unexpected main branch head.")
    print(public["html_url"])


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("tag")
    parser.add_argument("packages", type=Path)
    arguments = parser.parse_args()
    publish(arguments.tag, arguments.packages)
