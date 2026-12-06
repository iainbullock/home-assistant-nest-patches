"""Small, bounded CCTV audit independent of HA's main log rotation.

Deliberately records classifications and safe fields, never raw log messages,
exception tracebacks, Google event IDs, URLs, credentials or notification text.
"""
from datetime import datetime, timezone
import json
import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path
import re


def classify(record):
    name = record.name
    if not (name.startswith("homelab.") or name.startswith("homeassistant.components.nest")
            or name.startswith("homeassistant.components.stream")
            or name == "google_nest_sdm.event_media"
            or name == "homeassistant.components.shell_command"
            or name.startswith("homeassistant.components.automation.nest_")):
        return None
    message = record.getMessage()
    event = None
    if name.startswith("homelab."):
        if "cctv_notification" in name:
            event = "notification_attachment"
        elif "nest" in name or "cctv" in name:
            event = "recovery_or_capture_status"
    elif name.startswith("homeassistant.components.automation.nest_"):
        if "Running automation actions" in message:
            event = "automation_started"
        elif record.levelno >= logging.WARNING:
            event = "automation_problem"
    elif name == "homeassistant.components.shell_command":
        if record.levelno >= logging.WARNING and any(x in message for x in
                ("nest_motion_clips", "archive_nest_motion")):
            event = "media_helper_problem"
    elif name == "google_nest_sdm.event_media":
        if "recovered after retry" in message:
            event = "jpeg_retry_recovered"
        elif "Retrying transient" in message:
            event = "jpeg_retry"
        elif record.levelno >= logging.WARNING:
            event = "jpeg_problem"
    elif "Skipped packets with non-increasing" in message:
        event = "timestamp_guard"
    elif record.levelno >= logging.WARNING:
        event = "stream_or_camera_problem"
    if event is None:
        return None
    data = {
        "time": datetime.fromtimestamp(record.created, timezone.utc).isoformat(),
        "event": event, "logger": name, "level": record.levelname,
    }
    if record.exc_info and record.exc_info[0]:
        data["exception"] = record.exc_info[0].__name__
    camera = re.search(r"(?:camera\.)?(driveway|garage)(?![a-z_])", message, re.I)
    if camera:
        data["camera"] = "garage" if "garage" in camera[1].lower() else "driveway"
    attachment = re.search(r"attachment=(video|image|none)\b", message)
    if attachment:
        data["attachment"] = attachment[1]
    filename = re.search(r"\b(?:video-)?\d{14}\.(?:mp4|jpg)\b", message)
    if filename:
        data["file"] = filename[0]
    for phrase, status in (
        ("recovery starting", "reload_start"),
        ("reload action returned", "reload_returned"),
        ("cooldown ended", "cooldown_ended"),
        ("short", "short_clip"),
        ("cancel", "watchdog_cancel"),
        ("audit installed", "audit_started"),
    ):
        if phrase in message.lower():
            data["status"] = status
            break
    if event == "timestamp_guard":
        for track, count in re.findall(r"'(audio|video)': (\d+)", message):
            data[track + "_packets_skipped"] = int(count)
    return data


class AuditHandler(RotatingFileHandler):
    def emit(self, record):
        try:
            data = classify(record)
            if data is None:
                return
            safe = logging.LogRecord("cctv.audit", logging.INFO, "", 0,
                                     json.dumps(data, separators=(",", ":")), (), None)
            super().emit(safe)
        except Exception:
            # Diagnostics must never prevent a capture or notification.
            pass


def install():
    root = logging.getLogger()
    if any(getattr(h, "_cctv_audit", False) for h in root.handlers):
        return
    try:
        directory = Path("/config/cctv_diagnostics")
        directory.mkdir(mode=0o700, exist_ok=True)
        handler = AuditHandler(directory / "events.jsonl", maxBytes=2 * 1024 * 1024,
                               backupCount=15, encoding="utf-8", delay=True)
        handler._cctv_audit = True
        handler.setLevel(logging.INFO)
        root.addHandler(handler)
        logging.getLogger("homelab.cctv_diagnostics").warning("CCTV durable audit installed")
    except OSError:
        logging.getLogger(__name__).warning("CCTV durable audit unavailable")
