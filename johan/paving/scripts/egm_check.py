"""Shows whether the controller is ready for EGM. Only reads.

    python3 -s scripts/egm_check.py [--device PAVING_PC]
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from paving.robot import connect  # noqa: E402
from paving.robot.rws import local_ip_in_subnet  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--device", default="PAVING_PC")
    a = ap.parse_args()
    robot = connect()
    rws = robot.rws
    try:
        host = rws.base.split("//")[1]
        my_ip = local_ip_in_subnet(host)
        options = [o.get("option", "") for o in rws.get("/rw/system/options").get("state", [])]
        print("EGM option installed :", "yes" if any("Externally Guided Motion" in o for o in options) else "NO")
        hosts = rws.get("/rw/cfg/SIO/UDPUC_HOST/instances").get("_embedded", {}).get("resources", [])
        found = False
        for h in hosts:
            at = {x["_title"]: x["value"] for x in h.get("attrib", [])}
            mine = at.get("Name") == a.device
            found |= mine
            ok = mine and at.get("RemoteAddress") == my_ip
            print(f"UDP device {at.get('Name'):12s}: {at.get('RemoteAddress')}:{at.get('RemotePortNumber')}"
                  + ("   <- ours, points at this PC" if ok else "   <- ours, but this PC is " + str(my_ip) if mine else ""))
        if not found:
            print(f"UDP device {a.device:12s}: MISSING (add it in RobotStudio, then restart the controller)")
        print("PavingEgm loaded     :", "yes" if robot.module_loaded("PavingEgm") else "no")
        st = robot.state()
        print(f"robot                : {st.ctrl_state}, mode {st.op_mode}, RAPID {'running' if st.rapid_running else 'stopped'}")
        pcp = rws.get("/rw/rapid/tasks/T_ROB1/pcp").get("state", [{}])[0]
        print(f"program pointer      : {pcp.get('modulemame', pcp.get('modulename', '?'))}.{pcp.get('routinename', '?')}")
        print("this PC's address    :", my_ip)
    finally:
        robot.close()


if __name__ == "__main__":
    main()
