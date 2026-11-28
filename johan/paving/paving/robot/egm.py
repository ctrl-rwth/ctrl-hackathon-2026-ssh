"""ABB Externally Guided Motion (EGM) over UDP, joint mode, without external dependencies.

The controller sends its state (EgmRobot) to this PC every 4 ms and expects the next joint reference
(EgmSensor) back. Messages are protobuf (ABB's egm.proto); the few fields used here are coded by hand.

Safety on this side, because with EGM the PC steers the joints itself:
  * the reference only ever moves toward a target at max_speed_deg_s (ramped, never a jump)
  * targets are refused outside the joint limits or outside the tool workspace box
  * with motion disabled, or after any gap in the stream, the reference is the latched standstill position
The RAPID side (rapid/PavingEgm.mod) adds its own speed cap (\\MaxSpeedDeviation).
"""
from __future__ import annotations

import socket
import struct
import threading
import time
from dataclasses import dataclass, field

# ---- minimal protobuf wire format ------------------------------------------------------------------

def _varint(n: int) -> bytes:
    out = bytearray()
    while True:
        b = n & 0x7F
        n >>= 7
        out.append(b | (0x80 if n else 0))
        if not n:
            return bytes(out)


def _field_varint(num: int, value: int) -> bytes:
    return _varint(num << 3) + _varint(value)


def _field_bytes(num: int, payload: bytes) -> bytes:
    return _varint(num << 3 | 2) + _varint(len(payload)) + payload


def _field_double(num: int, value: float) -> bytes:
    return _varint(num << 3 | 1) + struct.pack("<d", value)


def _parse(buf: bytes) -> dict:
    """field number -> list of raw values (int for varint, bytes for length-delimited, float for fixed64)."""
    out: dict = {}
    i = 0
    while i < len(buf):
        key = shift = 0
        while True:
            b = buf[i]; i += 1
            key |= (b & 0x7F) << shift; shift += 7
            if not b & 0x80:
                break
        num, wire = key >> 3, key & 7
        if wire == 0:
            val = shift = 0
            while True:
                b = buf[i]; i += 1
                val |= (b & 0x7F) << shift; shift += 7
                if not b & 0x80:
                    break
        elif wire == 1:
            val = struct.unpack_from("<d", buf, i)[0]; i += 8
        elif wire == 2:
            n = shift = 0
            while True:
                b = buf[i]; i += 1
                n |= (b & 0x7F) << shift; shift += 7
                if not b & 0x80:
                    break
            val = buf[i:i + n]; i += n
        elif wire == 5:
            val = struct.unpack_from("<f", buf, i)[0]; i += 4
        else:
            raise ValueError(f"unsupported wire type {wire}")
        out.setdefault(num, []).append(val)
    return out


def _doubles(msg: dict, num: int = 1) -> list:
    """A repeated double field, packed or not."""
    vals = []
    for v in msg.get(num, []):
        if isinstance(v, bytes):
            vals += list(struct.unpack(f"<{len(v) // 8}d", v))
        else:
            vals.append(float(v))
    return vals


def _sub(msg: dict, num: int) -> dict:
    return _parse(msg[num][0]) if num in msg else {}


# ---- EGM messages -----------------------------------------------------------------------------------

MOTORS = {0: "undefined", 1: "on", 2: "off"}
MCI = {0: "undefined", 1: "error", 2: "stopped", 3: "running"}
RAPID = {0: "undefined", 1: "stopped", 2: "running"}


@dataclass
class EgmState:
    seqno: int = 0
    joints: list = field(default_factory=list)       # measured, degrees
    planned: list = field(default_factory=list)      # controller's planned joints, degrees
    xyz: tuple = ()                                  # measured tool position, mm
    quat: tuple = ()                                 # measured orientation (w, x, y, z)
    motors: str = "undefined"
    mci: str = "undefined"                           # EGM state on the controller
    rapid: str = "undefined"
    converged: bool = False


def decode_robot(data: bytes) -> EgmState:
    m = _parse(data)
    st = EgmState()
    st.seqno = _sub(m, 1).get(1, [0])[0]
    fb = _sub(m, 2)
    st.joints = _doubles(_sub(fb, 1))
    pose = _sub(fb, 2)
    pos, ori = _sub(pose, 1), _sub(pose, 2)
    if pos:
        st.xyz = tuple(pos.get(k, [0.0])[0] for k in (1, 2, 3))
    if ori:
        st.quat = tuple(ori.get(k, [0.0])[0] for k in (1, 2, 3, 4))
    st.planned = _doubles(_sub(_sub(m, 3), 1))
    st.motors = MOTORS.get(_sub(m, 4).get(1, [0])[0], "undefined")
    st.mci = MCI.get(_sub(m, 5).get(1, [0])[0], "undefined")
    st.converged = bool(m.get(6, [0])[0])
    st.rapid = RAPID.get(_sub(m, 8).get(1, [0])[0], "undefined")
    return st


def encode_sensor(seqno: int, joints_deg: list) -> bytes:
    """EgmSensor with a joint position reference (MSGTYPE_CORRECTION)."""
    header = _field_varint(1, seqno) + _field_varint(2, int(time.monotonic() * 1000) & 0xFFFFFFFF) + _field_varint(3, 3)
    joints = b"".join(_field_double(1, float(j)) for j in joints_deg)
    planned = _field_bytes(1, joints)
    return _field_bytes(1, header) + _field_bytes(2, planned)


def encode_robot(seqno: int, joints_deg: list, mci: int = 3, motors: int = 1, rapid: int = 2, converged: bool = False) -> bytes:
    """EgmRobot as the controller sends it. Only used by the simulator and the tests."""
    header = _field_varint(1, seqno) + _field_varint(3, 2)
    joints = _field_bytes(1, b"".join(_field_double(1, float(j)) for j in joints_deg))
    return (_field_bytes(1, header) + _field_bytes(2, joints) + _field_bytes(3, joints)
            + _field_bytes(4, _field_varint(1, motors)) + _field_bytes(5, _field_varint(1, mci))
            + _field_varint(6, int(converged)) + _field_bytes(8, _field_varint(1, rapid)))


def decode_sensor(data: bytes) -> tuple:
    """(seqno, joints) from an EgmSensor. Only used by the simulator and the tests."""
    m = _parse(data)
    return _sub(m, 1).get(1, [0])[0], _doubles(_sub(_sub(m, 2), 1))


# ---- the streaming loop ----------------------------------------------------------------------------

class EgmStreamer:
    """Answers every controller packet with the next joint reference. Runs in its own thread."""

    def __init__(self, port: int = 6510, bind: str = "0.0.0.0", max_speed_deg_s: float = 10.0,
                 enable_motion: bool = False, joint_limits_deg: list | None = None, target_check=None):
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.bind((bind, port))
        self.sock.settimeout(0.25)
        self.max_speed = max_speed_deg_s
        self.enable_motion = enable_motion
        self.joint_limits = joint_limits_deg          # [(lo, hi)] * 6 in degrees, or None
        self.target_check = target_check              # callable(joints_deg) -> error text or None
        self.lock = threading.Lock()
        self.state = EgmState()
        self.reference: list | None = None            # what we command, degrees
        self.target: list | None = None
        self.connected = False
        self.packets = 0
        self.rate_hz = 0.0
        self.last_error = ""
        self._seq = 0
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)

    def start(self):
        self._thread.start()
        return self

    def close(self):
        self._stop.set()
        self._thread.join(timeout=1.0)
        self.sock.close()

    def set_target(self, joints_deg: list) -> str | None:
        """Returns None if accepted, otherwise the reason for refusing."""
        if len(joints_deg) != 6:
            return "need 6 joint values"
        if self.joint_limits:
            for i, (v, (lo, hi)) in enumerate(zip(joints_deg, self.joint_limits), 1):
                if not lo <= v <= hi:
                    return f"joint {i} = {v:.1f} deg outside {lo:.0f}..{hi:.0f}"
        if self.target_check:
            err = self.target_check(joints_deg)
            if err:
                return err
        with self.lock:
            if not self.connected or self.reference is None:
                return "no EGM stream from the robot"
            if not self.enable_motion:
                return "motion disabled (dry run)"
            self.target = [float(v) for v in joints_deg]
        return None

    def hold(self):
        """Stop where the reference is now."""
        with self.lock:
            self.target = None

    def snapshot(self) -> dict:
        with self.lock:
            return {"connected": self.connected, "rate_hz": round(self.rate_hz, 1), "packets": self.packets,
                    "motors": self.state.motors, "egm": self.state.mci, "rapid": self.state.rapid,
                    "converged": self.state.converged, "joints": list(self.state.joints),
                    "reference": list(self.reference) if self.reference else None,
                    "target": list(self.target) if self.target else None,
                    "motion_enabled": self.enable_motion, "last_error": self.last_error}

    def _run(self):
        last = None
        window_start, window_count = time.monotonic(), 0
        while not self._stop.is_set():
            try:
                data, addr = self.sock.recvfrom(2048)
            except socket.timeout:
                with self.lock:
                    self.connected, self.target, self.reference, self.rate_hz = False, None, None, 0.0
                last = None
                continue
            except OSError:
                return
            now = time.monotonic()
            try:
                st = decode_robot(data)
            except Exception as e:  # never let a bad packet kill the loop
                self.last_error = f"decode: {e}"
                continue
            if len(st.joints) < 6:
                self.last_error = "packet without 6 joints"
                continue
            dt = min(now - last, 0.02) if last is not None else 0.0
            gap = last is None or now - last > 0.2
            last = now
            with self.lock:
                self.state, self.connected = st, True
                self.packets += 1
                window_count += 1
                if now - window_start >= 1.0:
                    self.rate_hz, window_start, window_count = window_count / (now - window_start), now, 0
                if gap or self.reference is None or st.mci != "running":
                    # stream (re)started or EGM not active: stand still at the measured position
                    self.reference, self.target = list(st.joints[:6]), None
                elif self.target is not None and self.enable_motion:
                    step = self.max_speed * dt
                    self.reference = [r + max(-step, min(step, t - r)) for r, t in zip(self.reference, self.target)]
                    if all(abs(t - r) < 1e-6 for r, t in zip(self.reference, self.target)):
                        self.target = None
                ref = list(self.reference)
            self._seq += 1
            try:
                self.sock.sendto(encode_sensor(self._seq, ref), addr)
            except OSError as e:
                self.last_error = f"send: {e}"
