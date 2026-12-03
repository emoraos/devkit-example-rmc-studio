"""Read matching ACTIVE calibration from Manager's private local socket.

File version: 0.5.5
"""

import json
import os
from pathlib import Path
import socket
import stat
import uuid

from .comparison import CalibrationWindow


def control_path():
    explicit = os.environ.get("EMORAOS_RMC_LOCAL_CONTROL")
    if explicit:
        return Path(explicit)
    state = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state")
    return state / "finnox-sensor/local-control/control.sock"


def query_calibration(selection, service_instance):
    uid = selection.device_id[4:]
    request_id = uuid.uuid4().hex
    path = control_path()
    try:
        info = path.lstat()
        if not (
            stat.S_ISSOCK(info.st_mode)
            and hasattr(os, "getuid")
            and info.st_uid == os.getuid()
            and info.st_mode & 0o077 == 0
        ):
            return None, "waiting_calibration"
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
            connection.settimeout(1)
            connection.connect(str(path))
            request = {
                "request_id": request_id, "command": "rmc-comparison-calibration", "uid": uid,
                "service_instance": service_instance, "instance_id": selection.instance_id,
                "arguments": {"capture_session": selection.capture_id},
            }
            connection.sendall((json.dumps(request) + "\n").encode())
            with connection.makefile("rb") as reply:
                response = json.loads(reply.readline(8193))
        if (
            response.get("schema") != "finnox.local.response/1"
            or response.get("request_id") != request_id
            or response.get("service_instance") != service_instance
        ):
            return None, "waiting_calibration"
        result = response.get("response") or {}
        error = result.get("error") or {}
        if error.get("code") == "UNKNOWN_COMMAND":
            return None, "manager_unsupported"
        body = result.get("result")
        if (
            not isinstance(body, dict)
            or body.get("schema") != "emoraos.rmc.private-calibration/1"
            or body.get("device_uid") != uid
            or body.get("instance_id") != selection.instance_id
            or body.get("service_instance") != service_instance
            or body.get("capture_session") != selection.capture_id
        ):
            return None, "waiting_calibration"
        return CalibrationWindow.from_manager(body), "waiting_calibration"
    except (OSError, ValueError, TypeError, AttributeError):
        return None, "waiting_calibration"


def read_calibration(selection, service_instance):
    return query_calibration(selection, service_instance)[0]
