"""Read a single bounded GitHub release asset. No repository code ever runs."""
from http.client import HTTPSConnection
from urllib.parse import urlsplit
import re
from .workflow import MAX_PACKAGE, REPO, VERSION, Invalid, require


def fetch(repository, version):
    require(type(repository) is str and re.fullmatch(REPO, repository)
            and type(version) is str and re.fullmatch(VERSION, version), "Expected owner/repo and X.Y.Z")
    host = "github.com"
    path = f"/{repository}/releases/download/v{version}/app.wollie"
    for attempt in range(2):
        conn = HTTPSConnection(host, timeout=6)
        try:
            conn.request("GET", path, headers={"Accept": "application/octet-stream"})
            response = conn.getresponse()
            if response.status == 200:
                data = response.read(MAX_PACKAGE + 1)
                require(0 < len(data) <= MAX_PACKAGE, "Invalid release asset size")
                return data
            if attempt == 0 and response.status in (301, 302, 303, 307, 308):
                target = urlsplit(response.getheader("Location", ""))
                require(target.scheme == "https" and target.netloc == "release-assets.githubusercontent.com"
                        and target.path.startswith("/github-production-release-asset/"),
                        "Unexpected release redirect")
                host = target.netloc
                path = target.path + ("?" + target.query if target.query else "")
                continue
            raise Invalid("No matching public app.wollie release")
        finally:
            conn.close()
    raise Invalid("Unexpected response")
