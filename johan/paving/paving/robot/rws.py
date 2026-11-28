"""ABB OmniCore (RobotWare 7) over Robot Web Services 2.0, driving the PavingServer RAPID module.

Reading needs only the login. Writing RAPID variables needs edit rights ("mastership"): in manual mode
the FlexPendant must grant them, in automatic mode the controller hands them out directly.
"""
from __future__ import annotations

import time
from contextlib import contextmanager

import requests
import urllib3

from .base import Pose, RobotError, RobotState

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)  # the controller uses a self-signed certificate

ACCEPT = "application/hal+json;v=2.0"
FORM = "application/x-www-form-urlencoded;v=2.0"


class RWSClient:
    """Thin HTTP layer: login, session cookie, JSON parsing, error messages."""

    def __init__(self, host: str, user: str, password: str, timeout: float = 5.0):
        self.base = f"https://{host}"
        self.timeout = timeout
        self.s = requests.Session()
        self.s.auth = (user, password)
        self.s.verify = False
        self.s.headers["Accept"] = ACCEPT

    def get(self, path: str) -> dict:
        r = self.s.get(self.base + path, timeout=self.timeout)
        return self._check(r, path)

    def post(self, path: str, data: dict | None = None) -> dict:
        r = self.s.post(self.base + path, data=data or {}, headers={"Content-Type": FORM}, timeout=self.timeout)
        return self._check(r, path)

    @staticmethod
    def _check(r: requests.Response, path: str) -> dict:
        if r.status_code >= 400:
            try:
                msg = r.json()["status"]["msg"]
            except Exception:
                msg = r.text[:200]
            raise RobotError(f"{path}: HTTP {r.status_code} {msg}")
        return r.json() if r.content else {}

    @staticmethod
    def first_state(d: dict) -> dict:
        items = d.get("state") or d.get("_embedded", {}).get("resources") or [{}]
        return items[0]

    def logout(self) -> None:
        try:
            self.s.get(self.base + "/logout", timeout=self.timeout)
        except requests.RequestException:
            pass

    @contextmanager
    def edit_rights(self):
        self.post("/rw/mastership/edit/request")
        try:
            yield
        finally:
            self.post("/rw/mastership/edit/release")


class ABBRobot:
    """The real GoFa. Commands go through the PavingServer module running in task T_ROB1."""

    def __init__(self, host: str, user: str, password: str, task: str = "T_ROB1", module: str = "PavingServer"):
        self.rws = RWSClient(host, user, password)
        self.sym = f"/rw/rapid/symbol/RAPID/{task}/{module}"

    # ---- reading
    def state(self) -> RobotState:
        ctrl = self.rws.first_state(self.rws.get("/rw/panel/ctrl-state"))["ctrlstate"]
        mode = self.rws.first_state(self.rws.get("/rw/panel/opmode"))["opmode"]
        exe = self.rws.first_state(self.rws.get("/rw/rapid/execution"))["ctrlexecstate"]
        return RobotState(ctrl_state=ctrl, op_mode=mode, rapid_running=(exe == "running"))

    def pose(self) -> Pose:
        # always the frame PavingServer moves in, whatever the FlexPendant's jog settings say
        t = self.rws.first_state(self.rws.get(
            "/rw/motionsystem/mechunits/ROB_1/robtarget?tool=tool0&wobj=wobj0&coordinate=Base"))
        f = lambda k: float(t[k])
        return Pose(f("x"), f("y"), f("z"), (f("q1"), f("q2"), f("q3"), f("q4")),
                    (int(f("cf1")), int(f("cf4")), int(f("cf6")), int(f("cfx"))))

    def read(self, name: str) -> str:
        return self.rws.first_state(self.rws.get(f"{self.sym}/{name}/data"))["value"]

    # ---- commands
    def move(self, target: Pose, speed: float = 50.0, linear: bool = True, timeout: float = 60.0) -> None:
        self._command(2 if linear else 1, timeout, cmd_target=to_robtarget(target), cmd_speed=f"{speed:g}")

    def vacuum(self, on: bool) -> None:
        self._command(3 if on else 4, timeout=5.0)

    def _command(self, cmd_type: int, timeout: float, **values: str) -> None:
        st = self.state()
        if not st.ready_to_move:
            raise RobotError(f"robot not ready: {st.ctrl_state}, mode {st.op_mode}, RAPID running={st.rapid_running}")
        cmd_id = int(float(self.read("cmd_id"))) + 1
        with self.rws.edit_rights():
            for name, value in {**values, "cmd_type": str(cmd_type)}.items():
                self.rws.post(f"{self.sym}/{name}/data", {"value": value})
            self.rws.post(f"{self.sym}/cmd_id/data", {"value": str(cmd_id)})  # last: this starts the command
        deadline = time.monotonic() + timeout
        while int(float(self.read("done_id"))) != cmd_id:
            if time.monotonic() > deadline:
                raise RobotError(f"command {cmd_id} not finished after {timeout:.0f} s")
            time.sleep(0.05)
        status = int(float(self.read("status")))
        if status < 0:
            raise RobotError(self.read("status_msg").strip('"'))

    # ---- I/O (the PC only reads signals; RAPID switches the vacuum output)
    def io_signals(self) -> list[dict]:
        """All I/O signals on the controller: name, type (DI, DO, ...), value and title (network/device/name)."""
        signals, path, seen = [], "/rw/iosystem/signals?start=0&limit=100", set()
        while path and path not in seen and len(seen) < 100:
            seen.add(path)
            d = self.rws.get(path)
            for s in d.get("_embedded", {}).get("resources") or d.get("state") or []:
                signals.append({"name": s.get("name", ""), "type": s.get("type", ""),
                                "value": s.get("lvalue", ""), "title": s.get("_title", "")})
            href = d.get("_links", {}).get("next", {}).get("href")
            path = None if not href else href if href.startswith("/") else "/rw/iosystem/" + href
        return signals

    def io_value(self, name: str) -> str:
        for s in self.io_signals():
            if s["name"] == name:
                return s["value"]
        raise RobotError(f"no I/O signal called {name}")

    def set_vacuum_signal(self, name: str) -> None:
        """Tells PavingServer which digital output drives the vacuum valve. PavingMain reads it only when it
        starts, so this stops the program and puts the program pointer back to PavingMain. Start it again after."""
        if self.state().rapid_running:
            self.stop_program()
        with self.rws.edit_rights():
            self.rws.post(f"{self.sym}/vacuum_signal/data", {"value": f'"{name}"'})
        self.pp_to_routine()

    def set_limits(self, x: tuple, y: tuple, z: tuple) -> None:
        """Workspace box (mm, base frame) that PavingServer checks every target against."""
        values = {"lim_xmin": x[0], "lim_xmax": x[1], "lim_ymin": y[0], "lim_ymax": y[1],
                  "lim_zmin": z[0], "lim_zmax": z[1]}
        with self.rws.edit_rights():
            for name, v in values.items():
                self.rws.post(f"{self.sym}/{name}/data", {"value": f"{v:g}"})

    # ---- program handling (the robot is shared with other teams)
    def stop_program(self) -> None:
        self.rws.post("/rw/rapid/execution/stop", {"stopmode": "stop", "usetsp": "normal"})

    def start_program(self) -> None:
        self.rws.post("/rw/rapid/execution/start", {
            "regain": "continue", "execmode": "continue", "cycle": "forever",
            "condition": "none", "stopatbp": "disabled", "alltaskbytsp": "false"})

    def module_loaded(self, module: str = "PavingServer", task: str = "T_ROB1") -> bool:
        mods = self.rws.get(f"/rw/rapid/tasks/{task}/modules").get("state", [])
        return any(m.get("name") == module for m in mods)

    def install_module(self, local_file: str, task: str = "T_ROB1") -> None:
        """Copies the .mod file to the controller's HOME and loads it into the task (replacing an older copy)."""
        name = local_file.replace("\\", "/").rsplit("/", 1)[-1]
        with open(local_file, "rb") as f:
            r = self.rws.s.put(f"{self.rws.base}/fileservice/$HOME/{name}", data=f.read(),
                               headers={"Content-Type": "text/plain;v=2.0"}, timeout=self.rws.timeout)
        self.rws._check(r, f"upload {name}")
        with self.rws.edit_rights():
            self.rws.post(f"/rw/rapid/tasks/{task}/loadmod", {"modulepath": f"$HOME/{name}", "replace": "true"})

    def uninstall_module(self, module: str = "PavingServer", task: str = "T_ROB1") -> None:
        with self.rws.edit_rights():
            self.rws.post(f"/rw/rapid/tasks/{task}/unloadmod", {"module": module})

    def pp_to_routine(self, routine: str = "PavingMain", module: str = "PavingServer", task: str = "T_ROB1") -> None:
        with self.rws.edit_rights():
            self.rws.post(f"/rw/rapid/tasks/{task}/pcp/routine", {"routine": routine, "module": module, "userlevel": "false"})

    def pp_to_main(self) -> None:
        with self.rws.edit_rights():
            self.rws.post("/rw/rapid/execution/resetpp")

    def close(self) -> None:
        self.rws.logout()


def to_robtarget(p: Pose) -> str:
    q = ",".join(f"{v:.6f}" for v in p.q)
    c = ",".join(str(int(v)) for v in p.conf)
    return f"[[{p.x:.2f},{p.y:.2f},{p.z:.2f}],[{q}],[{c}],[9E+09,9E+09,9E+09,9E+09,9E+09,9E+09]]"
