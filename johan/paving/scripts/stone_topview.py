"""Straight-down view of a stone layer in robot base coordinates, from one wrist-camera scan.

A scan is <tag>.npz (P: depth points in the colour camera frame in metres, tool: tool0 position in mm,
q: tool0 quaternion, joints) plus <tag>.png (the 2D image), next to handeye.json (camera in tool0 + lens).
load() turns the depth points into base coordinates; top_image() warps the 2D image onto a horizontal plane
at height z, at mm per pixel. The view is only true for things AT that height: a stone 60 mm higher or lower
is shifted and scaled by about 6 % per 60 mm at 1 m distance, so re-do it at the stone's own height.

    python scripts/stone_topview.py <tag>      prints the height levels found in the scan
"""
import json, sys, numpy as np, cv2
def quat_to_R(q):
    w, x, y, z = q / np.linalg.norm(q)
    return np.array([[1-2*(y*y+z*z), 2*(x*y-w*z), 2*(x*z+w*y)], [2*(x*y+w*z), 1-2*(x*x+z*z), 2*(y*z-w*x)], [2*(x*z-w*y), 2*(y*z+w*x), 1-2*(x*x+y*y)]])
def load(tag):
    S = np.load(f"{tag}.npz"); he = json.load(open("handeye.json"))
    Rc, tc = np.array(he["T_tool0_cam"]["R"]), np.array(he["T_tool0_cam"]["t_m"]) * 1000
    K, D = np.array(he["lens_fisheye"]["K"]), np.array(he["lens_fisheye"]["D"], float).reshape(4, 1)
    Rt, tt = quat_to_R(S["q"]), S["tool"]
    Rbc, tbc = Rt @ Rc, Rt @ tc + tt                       # camera -> base (mm)
    B = (S["P"] * 1000) @ Rbc.T + tbc
    return dict(img=cv2.imread(f"{tag}.png"), B=B, Rbc=Rbc, tbc=tbc, K=K, D=D, tool=tt, q=S["q"], joints=S["joints"])
def top_image(s, z, x0, x1, y0, y1, mm=1.0):
    xs, ys = np.arange(x0, x1, mm), np.arange(y0, y1, mm)
    X, Y = np.meshgrid(xs, ys); pts = np.stack([X, Y, np.full_like(X, z)], -1).reshape(-1, 3)
    pc = (pts - s["tbc"]) @ s["Rbc"]                      # base -> camera
    uv = cv2.fisheye.projectPoints(pc.reshape(-1, 1, 3).astype(np.float64), np.zeros(3), np.zeros(3), s["K"], s["D"])[0].reshape(len(ys), len(xs), 2).astype(np.float32)
    uv[(pc[:, 2] <= 0).reshape(len(ys), len(xs))] = -1
    return cv2.remap(s["img"], uv[..., 0], uv[..., 1], cv2.INTER_LINEAR), xs, ys   # row = y index, col = x index
if __name__ == "__main__":
    tag = sys.argv[1]; s = load(tag); B = s["B"]
    print("tool", s["tool"].round(1).tolist(), "points", len(B), "x", np.percentile(B[:, 0], [1, 99]).round(0).tolist(), "y", np.percentile(B[:, 1], [1, 99]).round(0).tolist())
    h, e = np.histogram(B[:, 2], bins=np.arange(-500, 100, 10)); order = np.argsort(h)[::-1][:8]
    print("z histogram peaks (mm: count):", sorted([(int(e[i]), int(h[i])) for i in order]))
