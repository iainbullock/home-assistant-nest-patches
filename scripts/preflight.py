"""Offline validation of a rendered deployment against its existing container."""
import ast
import hashlib
import json
from pathlib import Path
import re
import sys

IMAGE = "sha256:493a07e8f6530fc640223f4a0a5248f20a61ca2f718bb1d31efbf08a2c5ea28f"
PATCH_TARGETS = {
    "/usr/src/homeassistant/homeassistant/components/nest/camera.py",
    "/usr/src/homeassistant/homeassistant/components/stream/recorder.py",
    "/usr/local/lib/python3.14/site-packages/google_nest_sdm/event_media.py",
    "/usr/src/homeassistant/homeassistant/components/nest/cctv_diagnostics.py",
}

def validate_widths(raw):
    obj = json.loads(raw or "{}")
    assert isinstance(obj, dict), "Width overrides must be an object"
    for tag, kinds in obj.items():
        assert re.fullmatch(r"[a-f0-9]{10}", tag), "Invalid camera tag"
        assert isinstance(kinds, dict)
        for kind, width in kinds.items():
            assert kind in {"motion", "person", "sound"}
            assert type(width) is int and 160 <= width <= 1600
    return obj

def validate(config, current):
    assert config["name"] == "hass", "Preserve the existing Compose project"
    assert set(config["services"]) == {"hass"}, "Do not manage unrelated services"
    service = config["services"]["hass"]
    labels = current["Config"].get("Labels", {})
    assert labels.get("com.docker.compose.project") == "hass"
    assert labels.get("com.docker.compose.service") == "hass"
    assert current["Image"] == IMAGE and service["image"].endswith("@" + IMAGE)
    assert current["Name"] == "/" + service["container_name"]
    assert current["HostConfig"]["NetworkMode"] == service["network_mode"] == "host"
    assert current["HostConfig"]["Privileged"] == service["privileged"]
    assert current["HostConfig"]["RestartPolicy"]["Name"] == service["restart"]
    assert not current["HostConfig"].get("PortBindings")
    assert not current["HostConfig"].get("Devices")
    assert service.get("healthcheck") == {"test": ["CMD", "curl", "-f", "http://localhost:8123"], "timeout": "20s", "interval": "1m0s", "retries": 3, "start_period": "5m0s"}, "Health check changed"
    assert service.get("logging") == {"driver": "json-file", "options": {"max-file": "3", "max-size": "10m"}}, "Docker log rotation changed"
    existing_proxy = {k:v for k,v in labels.items() if k.startswith("tsdproxy.")}
    if existing_proxy:
        assert service.get("labels") == existing_proxy, "Existing proxy discovery settings changed"
    env = dict(value.split("=", 1) for value in current["Config"]["Env"])
    assert service["environment"]["TZ"] == env["TZ"]
    validate_widths(service["environment"].get("NEST_EVENT_IMAGE_WIDTH_OVERRIDES"))
    old = {m["Destination"]: m for m in current["Mounts"]}
    new = {m["target"]: m for m in service["volumes"]}
    assert set(old) == set(new), "Mount targets changed"
    for target, desired in new.items():
        actual = old[target]
        assert desired["type"] == actual["Type"]
        assert bool(desired.get("read_only", False)) == (not actual["RW"])
        if target in PATCH_TARGETS:
            assert desired["read_only"] is True
        elif desired["type"] == "volume":
            assert config["volumes"][desired["source"]]["name"] == actual["Name"]
            assert config["volumes"][desired["source"]]["external"] is True
        else:
            assert desired["source"] == actual["Source"], f"Data path changed: {target}"
    return True

if __name__ == "__main__":
    root, state = Path(sys.argv[1]), Path(sys.argv[2])
    for line in (root / "SHA256SUMS").read_text().splitlines():
        digest, name = line.split("  ", 1)
        assert hashlib.sha256((root / name).read_bytes()).hexdigest() == digest, name
    for path in (root / "patches").glob("*/*.py"):
        ast.parse(path.read_text())
    validate(json.loads((state / "desired.json").read_text()), json.loads((state / "before.json").read_text())[0])
    print("PASS version, hashes, project/container identity, image, network, restart, mounts and private width settings")
