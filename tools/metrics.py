"""Print a dated repository snapshot with aggregate GitHub statistics only."""
from datetime import datetime, timezone
import json
import subprocess

REPO = "repos/LionheartLann/DeepRead"


def get(path):
    result = subprocess.run(["gh", "api", REPO + path], capture_output=True)
    if result.returncode:
        raise SystemExit("Cannot read GitHub metrics. Check repository access and traffic permissions.")
    return json.loads(result.stdout)


if __name__ == "__main__":
    repo = get("")
    traffic = get("/traffic/views")
    downloads = {asset["name"]: asset["download_count"] for asset in get("/releases/latest")["assets"]}
    print(json.dumps({"utc": datetime.now(timezone.utc).isoformat(), "stars": repo["stargazers_count"],
                      "visitors_14d": traffic["uniques"], "views_14d": traffic["count"],
                      "latest_release_downloads": downloads}, ensure_ascii=False, indent=2))
