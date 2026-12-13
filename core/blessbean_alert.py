"""Reserve a BlessBean alert once across Actions and the local collector."""
import hashlib
import subprocess

REPO = "sheutsum/green-coffee-radar"


def claim(sku):
    if not sku.startswith("blessbean:"):
        raise ValueError("Expected BlessBean SKU")
    ref = "tags/blessbean-alert/" + hashlib.sha256(sku.encode()).hexdigest()
    api = ["gh", "api", f"repos/{REPO}/"]
    def request(path, *args):
        return subprocess.run([*api[:2], api[2] + path, *args], capture_output=True, text=True)

    head = request("commits/main", "--jq", ".sha")
    head.check_returncode()
    created = request("git/refs", "-X", "POST", "-f", "ref=refs/" + ref,
                      "-f", "sha=" + head.stdout.strip())
    if created.returncode == 0:
        return True
    if request("git/ref/" + ref).returncode == 0:
        return False
    created.check_returncode()
