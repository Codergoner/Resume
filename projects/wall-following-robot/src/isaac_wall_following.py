r"""
Closed-loop test of the wall-following network in NVIDIA Isaac Sim
==================================================================
The network trained by wall_following_mlp.py only ever saw recorded sensor
readings. Here it is put in charge of a robot: at every control step (9 Hz, the
dataset's sampling rate) 24 simulated ultrasound sensors are read, the network
picks one of the four steering classes, and the robot moves accordingly. Its
next readings therefore depend on its own previous decisions, which a test-set
accuracy cannot measure.

Execution Modes:
1. NVIDIA Isaac Sim mode (3D room, PhysX ray-cast ultrasound sensors):
   Windows: `C:\isaacsim\python.bat src\isaac_wall_following.py`
   Linux:   `~/isaacsim/python.sh src/isaac_wall_following.py`
   Isaac Lab installs can use `./isaaclab.sh -p src/isaac_wall_following.py`.

2. Standalone fallback mode (same robot, same room, 2D geometry + Matplotlib):
   `python src/isaac_wall_following.py`

Useful options:
   --controller mlp|perceptron|rule|all   which controller drives (default: mlp in
                                          Isaac Sim, all three in fallback mode)
   --arena room|notch                     plain room, or room with a corner block
   --steps 2700                           control steps to simulate (2700 = 5 minutes)
   --headless                             Isaac Sim without a window
   --sensor physx|analytic                Isaac Sim sensing backend (default physx)
   --no-isaac                             force the fallback even inside Isaac Sim

Run wall_following_mlp.py first: it creates outputs/models/*.npz.
"""

import argparse
import math
import os
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

from wallfollow_common import (ACTION_COMMANDS, CLASS_NAMES, CONTROL_DT_S, MAX_RANGE_M, ROBOT_RADIUS_M,  # noqa: E402
                               SENSOR_HEIGHT_M, WALL_HEIGHT_M, EpisodeLog, NumpyClassifier,
                               analytic_readings, build_arena, cone_min, print_summary,
                               sensor_ray_layout, step_pose, teacher_rule)

MODEL_DIR = os.path.join(ROOT, "outputs", "models")
MODEL_FILES = {"mlp": "mlp_wall_following.npz", "perceptron": "perceptron_wall_following.npz"}
CONTROLLER_LABELS = {"mlp": "MLP (trained network)", "perceptron": "Single-layer perceptron",
                     "rule": "Labelling rule (reference)"}

# Try importing NVIDIA Isaac Sim (same detection pattern as the course labs).
HAS_ISAAC_SIM = False
try:
    from isaacsim import SimulationApp
    HAS_ISAAC_SIM = True
except ImportError:
    try:
        from omni.isaac.kit import SimulationApp
        HAS_ISAAC_SIM = True
    except ImportError:
        HAS_ISAAC_SIM = False


# =====================================================================
# Controllers
# =====================================================================
def load_controller(kind):
    """Return (label, function mapping 24 readings -> class index)."""
    if kind == "rule":
        return CONTROLLER_LABELS[kind], teacher_rule
    path = os.path.join(MODEL_DIR, MODEL_FILES[kind])
    if not os.path.exists(path):
        raise FileNotFoundError(
            f"{os.path.relpath(path, ROOT)} not found. Run `python src/wall_following_mlp.py` first.")
    model = NumpyClassifier.load(path)
    print(f"[INFO] Loaded {model.describe()}")
    return CONTROLLER_LABELS[kind], model.predict_index


def run_episode(kind, arena, steps, read_sensors, backend, on_step=None, should_continue=None):
    """Sense -> decide -> act loop shared by Isaac Sim and the fallback."""
    label, decide = load_controller(kind)
    log = EpisodeLog(label, arena, backend)
    pose = arena["start_pose"]
    for step in range(steps):
        if should_continue is not None and not should_continue():
            print("[INFO] Simulation window closed; stopping early.")
            break
        readings = read_sensors(pose)                 # 1. sense: 24 ultrasound distances
        action = decide(readings)                     # 2. decide: the controller's class
        new_pose, collided = step_pose(pose, action, arena)   # 3. act: move the robot
        log.record(step, pose, readings, action, teacher_rule(readings), collided)
        if on_step is not None:
            on_step(step, pose, readings, action, collided)
        if step % 450 == 0:
            print(f"  t = {step * CONTROL_DT_S:6.1f} s | position ({pose[0]:.2f}, {pose[1]:.2f}) m | "
                  f"action: {CLASS_NAMES[action]:<17} | laps so far {abs(round(log.laps(), 2)) if abs(log.laps()) < 0.005 else log.laps():.2f}")
        pose = new_pose
    return log


# =====================================================================
# Plotting (used by both modes)
# =====================================================================
def plot_runs(logs, arena, path, title):
    """One panel per controller: the path driven, coloured by the action taken."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.lines import Line2D
    from matplotlib.patches import Rectangle
    from plot_style import CLASS_COLORS, TEXT_SECONDARY, apply_style
    apply_style()

    n = len(logs)
    fig, axes = plt.subplots(2, n, figsize=(4.6 * n, 6.6), squeeze=False,
                             gridspec_kw={"height_ratios": [3.0, 1.2]})
    for col, log in enumerate(logs):
        summary = log.summary()
        ax = axes[0][col]
        for cx, cy, sx, sy in arena["boxes"]:
            ax.add_patch(Rectangle((cx - sx / 2, cy - sy / 2), sx, sy, color="#3b3a37", zorder=2))
        xy = np.array([[r["x"], r["y"]] for r in log.rows])
        actions = np.array([r["action"] for r in log.rows])
        for i, name in enumerate(CLASS_NAMES):
            mask = actions == i
            ax.scatter(xy[mask, 0], xy[mask, 1], s=3, color=CLASS_COLORS[name], zorder=3, linewidths=0)
        hits = np.array([r["collided"] for r in log.rows])
        if hits.any():
            ax.scatter(xy[hits, 0], xy[hits, 1], s=40, marker="x", color="#d03b3b", zorder=4, linewidths=1.2)
        ax.scatter([xy[0, 0]], [xy[0, 1]], s=60, facecolors="none", edgecolors="#0b0b0b", zorder=5)
        ax.annotate("start", xy[0], xytext=(8, -4), textcoords="offset points", fontsize=8, color=TEXT_SECONDARY)
        ax.set_aspect("equal")
        ax.set_xlim(-0.3, arena["width"] + 0.3)
        ax.set_ylim(-0.3, arena["depth"] + 0.3)
        ax.grid(False)
        ax.set_xlabel("x (m)")
        ax.set_ylabel("y (m)")
        ax.set_title(f"{summary['controller']}\n{summary['laps_completed']:.1f} laps, "
                     f"{summary['collision_steps']} collision steps, "
                     f"{summary['agreement_with_teacher_rule'] * 100:.0f}% agree with rule", fontsize=9.5)

        ax = axes[1][col]
        t = np.array([r["time_s"] for r in log.rows])
        left = np.array([r["left_m"] for r in log.rows])
        ax.axhspan(0.49, 0.9, color="#cde2fb", zorder=1)
        ax.plot(t, np.clip(left, 0, 2.5), color="#256abf", linewidth=0.9, zorder=3)
        ax.set_ylim(0, 2.5)
        ax.set_xlabel("time (s)")
        ax.set_ylabel("left distance (m)")
        ax.set_title("Distance to the followed wall (band = rule's target 0.49-0.90 m)", fontsize=8.5)
    handles = [Line2D([], [], marker="o", linestyle="", markersize=6, color=CLASS_COLORS[c], label=c) for c in CLASS_NAMES]
    handles.append(Line2D([], [], marker="x", linestyle="", markersize=7, color="#d03b3b", label="collision"))
    handles.append(Line2D([], [], marker="s", linestyle="", markersize=7, color="#3b3a37", label="wall"))
    fig.legend(handles=handles, loc="lower center", ncol=6, fontsize=8.5, bbox_to_anchor=(0.5, -0.01))
    fig.suptitle(title, x=0.01, ha="left", fontsize=11.5, fontweight="bold")
    fig.tight_layout(rect=(0, 0.035, 1, 0.97), h_pad=3.6)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fig.savefig(path)
    plt.close(fig)
    print(f"[INFO] Figure saved -> {os.path.relpath(path, ROOT)}")


# =====================================================================
# 1. NVIDIA Isaac Sim implementation
# =====================================================================
def run_isaac_sim(args):
    """Build the room in Isaac Sim and let the chosen controller drive the robot."""
    simulation_app = SimulationApp({"headless": args.headless})

    # Isaac Sim 6 keeps the legacy core API importable; older releases use omni.isaac.
    try:
        from isaacsim.core.api import World
    except ImportError:
        from omni.isaac.core import World
    import carb
    import omni.usd
    from omni.physx import get_physx_scene_query_interface
    from omni.physx.scripts import physicsUtils
    from pxr import Gf, UsdGeom, UsdLux, UsdPhysics

    arena = build_arena(args.arena)
    kind = "mlp" if args.controller == "all" else args.controller
    out_dir = os.path.join(ROOT, "outputs", "isaac")
    os.makedirs(out_dir, exist_ok=True)

    world = World()
    stage = omni.usd.get_context().get_stage()

    # --- Scene: ground, light, walls (local prims only, no asset server needed) ---
    physicsUtils.add_ground_plane(stage, "/World/GroundPlane", "Z", 20.0,
                                  Gf.Vec3f(0.0, 0.0, 0.0), Gf.Vec3f(0.35, 0.35, 0.35))
    UsdLux.DomeLight.Define(stage, "/World/DomeLight").CreateIntensityAttr(1000.0)
    UsdGeom.Xform.Define(stage, "/World/Arena")
    for i, (cx, cy, sx, sy) in enumerate(arena["boxes"]):
        wall = UsdGeom.Cube.Define(stage, f"/World/Arena/Wall_{i}")
        wall.CreateSizeAttr(1.0)
        wall.CreateDisplayColorAttr([Gf.Vec3f(0.80, 0.78, 0.72)])
        wall_xform = UsdGeom.XformCommonAPI(wall)
        wall_xform.SetTranslate(Gf.Vec3d(cx, cy, WALL_HEIGHT_M / 2.0))
        wall_xform.SetScale(Gf.Vec3f(sx, sy, WALL_HEIGHT_M))
        UsdPhysics.CollisionAPI.Apply(wall.GetPrim())      # makes the wall visible to ray casts

    # --- Robot: a visual stand-in for the SCITOS G5 (no collider, so its own
    #     body never blocks the sensor rays). Its pose is driven kinematically. ---
    robot = UsdGeom.Xform.Define(stage, "/World/Robot")
    body = UsdGeom.Cylinder.Define(stage, "/World/Robot/Body")
    body.CreateRadiusAttr(ROBOT_RADIUS_M)
    body.CreateHeightAttr(0.5)
    body.CreateAxisAttr("Z")
    body.CreateDisplayColorAttr([Gf.Vec3f(0.16, 0.47, 0.84)])
    UsdGeom.XformCommonAPI(body).SetTranslate(Gf.Vec3d(0.0, 0.0, 0.25))
    nose = UsdGeom.Cube.Define(stage, "/World/Robot/Nose")       # shows which way is forward
    nose.CreateSizeAttr(1.0)
    nose.CreateDisplayColorAttr([Gf.Vec3f(0.92, 0.41, 0.20)])
    nose_xform = UsdGeom.XformCommonAPI(nose)
    nose_xform.SetTranslate(Gf.Vec3d(ROBOT_RADIUS_M * 0.8, 0.0, 0.52))
    nose_xform.SetScale(Gf.Vec3f(0.18, 0.08, 0.04))
    robot_xform = UsdGeom.XformCommonAPI(robot)

    def set_robot_pose(pose):
        robot_xform.SetTranslate(Gf.Vec3d(float(pose[0]), float(pose[1]), 0.0))
        robot_xform.SetRotate(Gf.Vec3f(0.0, 0.0, math.degrees(pose[2])))

    set_robot_pose(arena["start_pose"])
    world.reset()
    for _ in range(10):                      # let PhysX register the wall colliders
        world.step(render=not args.headless)

    try:                                     # optional: a bird's-eye camera
        from isaacsim.core.utils.viewports import set_camera_view
        set_camera_view(eye=[arena["width"] / 2, -2.5, 8.0], target=[arena["width"] / 2, arena["depth"] / 2, 0.0])
    except Exception as exc:
        print(f"[WARN] Could not move the viewport camera ({exc}); using the default view.")

    # --- Ultrasound sensors: 24 sensors x 3 rays each, cast through the PhysX scene ---
    rng = np.random.default_rng(args.seed)
    scene_query = get_physx_scene_query_interface()

    def physx_distances(pose):
        origins, directions = sensor_ray_layout(pose)
        distances = np.full(len(origins), np.inf)
        for k in range(len(origins)):
            hit = scene_query.raycast_closest(
                carb.Float3(float(origins[k, 0]), float(origins[k, 1]), SENSOR_HEIGHT_M),
                carb.Float3(float(directions[k, 0]), float(directions[k, 1]), 0.0),
                MAX_RANGE_M)
            if hit["hit"]:
                distances[k] = hit["distance"]
        return distances

    sensor_backend = args.sensor
    if sensor_backend == "physx":
        try:
            physx_start = cone_min(physx_distances(arena["start_pose"]))
            geometry_start = analytic_readings(arena["start_pose"], arena)
            gap = float(np.abs(physx_start - geometry_start).max())
            print(f"[INFO] PhysX ray casts vs 2D geometry at the start pose: largest difference {gap * 1000:.1f} mm.")
            if gap > 0.05:
                print("[WARN] The difference is larger than 5 cm. Check that the walls have colliders; "
                      "results below still use PhysX.")
        except Exception as exc:
            print(f"[WARN] PhysX ray casting failed ({exc}). Falling back to analytic sensing.")
            sensor_backend = "analytic"

    def read_sensors(pose):
        if sensor_backend == "physx":
            return cone_min(physx_distances(pose), args.noise, rng)
        return analytic_readings(pose, arena, args.noise, rng)

    # --- Optional debug drawing of the sensor rays in the viewport ---
    draw = None
    if not args.headless:
        try:
            from isaacsim.util.debug_draw import _debug_draw
            draw = _debug_draw.acquire_debug_draw_interface()
        except Exception as exc:
            print(f"[INFO] Sensor rays will not be drawn ({exc}).")

    def on_step(step, pose, readings, action, collided):
        nonlocal draw
        set_robot_pose(pose)
        if draw is not None and step % 3 == 0:
            try:
                origins, directions = sensor_ray_layout(pose)
                starts, ends = [], []
                for s in range(24):
                    o, d = origins[3 * s + 1], directions[3 * s + 1]
                    starts.append((float(o[0]), float(o[1]), SENSOR_HEIGHT_M))
                    ends.append((float(o[0] + d[0] * readings[s]), float(o[1] + d[1] * readings[s]), SENSOR_HEIGHT_M))
                draw.clear_lines()
                draw.draw_lines(starts, ends, [(1.0, 0.75, 0.1, 0.6)] * 24, [1.5] * 24)
            except Exception as exc:
                print(f"[INFO] Stopped drawing sensor rays ({exc}).")
                draw = None
        world.step(render=not args.headless)
        if args.realtime and not args.headless:
            time.sleep(CONTROL_DT_S)

    backend = f"Isaac Sim ({'PhysX ray casts' if sensor_backend == 'physx' else 'analytic sensing'})"
    print(f"[INFO] Starting closed-loop run in Isaac Sim: controller = {kind}, arena = {arena['name']}, "
          f"{args.steps} steps ({args.steps * CONTROL_DT_S / 60:.1f} simulated minutes).")
    log = run_episode(kind, arena, args.steps, read_sensors, backend, on_step, simulation_app.is_running)

    summary = log.summary()
    print_summary(summary)
    stem = os.path.join(out_dir, f"isaac_{kind}_{arena['name']}")
    log.save(stem + "_trajectory.csv", stem + "_summary.json")
    print(f"[INFO] Trajectory and summary saved -> {os.path.relpath(stem, ROOT)}_trajectory.csv / _summary.json")
    if not args.headless:
        try:                                 # optional: screenshot of the final scene
            from omni.kit.viewport.utility import capture_viewport_to_file, get_active_viewport
            capture_viewport_to_file(get_active_viewport(), stem + "_viewport.png")
            for _ in range(5):
                world.step(render=True)
            print(f"[INFO] Viewport screenshot saved -> {os.path.relpath(stem, ROOT)}_viewport.png")
        except Exception as exc:
            print(f"[WARN] Could not save a viewport screenshot ({exc}). Take one manually for the report.")
    try:
        plot_runs([log], arena, stem + "_path.png", f"Isaac Sim closed-loop run ({arena['name']} arena)")
    except Exception as exc:
        print(f"[WARN] Matplotlib plot skipped ({exc}). Plot the CSV later with "
              "`python src/isaac_wall_following.py --plot-csv <file>`.")
    print("[SUCCESS] Isaac Sim closed-loop run finished.")
    simulation_app.close()


# =====================================================================
# 2. Standalone fallback (no Isaac Sim available)
# =====================================================================
def run_fallback(args):
    """Same control loop with 2D geometric sensing and a Matplotlib figure."""
    print("=======================================================================")
    print(" Standalone fallback: 2D kinematic simulation (no Isaac Sim detected)   ")
    print("=======================================================================")
    arena = build_arena(args.arena)
    kinds = ["rule", "mlp", "perceptron"] if args.controller == "all" else [args.controller]
    out_dir = os.path.join(ROOT, "outputs", "fallback")
    logs = []
    for kind in kinds:
        rng = np.random.default_rng(args.seed)      # same sensor noise sequence for every controller
        print(f"\n[INFO] Controller: {CONTROLLER_LABELS[kind]} | arena: {arena['name']} | "
              f"{args.steps} steps ({args.steps * CONTROL_DT_S / 60:.1f} simulated minutes)")
        log = run_episode(kind, arena, args.steps,
                          lambda pose: analytic_readings(pose, arena, args.noise, rng),
                          "2D fallback (analytic sensing)")
        print_summary(log.summary())
        stem = os.path.join(out_dir, f"fallback_{kind}_{arena['name']}")
        log.save(stem + "_trajectory.csv", stem + "_summary.json")
        logs.append(log)
    figure = os.path.join(ROOT, "outputs", "figures", f"fig09_closed_loop_{arena['name']}.png")
    plot_runs(logs, arena, figure, f"Closed-loop driving in the '{arena['name']}' arena (2D fallback simulation)")
    print("\n[SUCCESS] Fallback simulation finished. Run this script with Isaac Sim's Python for the 3D version.")


def main():
    parser = argparse.ArgumentParser(description="Closed-loop wall following in Isaac Sim (with 2D fallback).")
    parser.add_argument("--controller", choices=["mlp", "perceptron", "rule", "all"], default="all")
    parser.add_argument("--arena", choices=["room", "notch"], default="room")
    parser.add_argument("--steps", type=int, default=2700, help="control steps at 9 Hz (2700 = 5 minutes)")
    parser.add_argument("--noise", type=float, default=0.01, help="std of sensor noise in metres")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--sensor", choices=["physx", "analytic"], default="physx")
    parser.add_argument("--headless", action="store_true")
    parser.add_argument("--realtime", action="store_true", help="slow the Isaac Sim viewport to real time")
    parser.add_argument("--no-isaac", action="store_true", help="force the standalone fallback")
    args, _unknown = parser.parse_known_args()

    print("Action commands (forward speed m/s, turn rate rad/s): " +
          ", ".join(f"{CLASS_NAMES[k]} {v}" for k, v in ACTION_COMMANDS.items()))
    if HAS_ISAAC_SIM and not args.no_isaac:
        print("[INFO] NVIDIA Isaac Sim detected. Building the 3D room...")
        run_isaac_sim(args)
    else:
        if not HAS_ISAAC_SIM:
            print("[INFO] NVIDIA Isaac Sim environment not detected. Running standalone fallback mode.")
        run_fallback(args)


if __name__ == "__main__":
    main()
