"""
Shared building blocks for the wall-following project (NumPy only).
====================================================================
This module is imported by both the training script and the simulation script.
It deliberately depends on NumPy alone so that it can be loaded by the Python
interpreter bundled with NVIDIA Isaac Sim without installing extra packages.

Contents
--------
1. Dataset facts          - sensor layout, class names, the labelling rule.
2. NumpyClassifier        - runs a trained network from an exported .npz file.
3. Arena / ray casting    - the test room, used by the fallback simulator and
                            mirrored as 3D geometry inside Isaac Sim.
4. Robot motion           - class label -> wheel command -> new pose.
5. Episode bookkeeping    - metrics that describe how well the robot drove.
"""

import json
import math
import os

import numpy as np

# =====================================================================
# 1. Dataset facts
# =====================================================================
CLASS_NAMES = ["Move-Forward", "Slight-Right-Turn", "Sharp-Right-Turn", "Slight-Left-Turn"]
SENSOR_NAMES = [f"US{i}" for i in range(1, 25)]

# Reference angle of each ultrasound sensor in degrees, exactly as listed in the
# UCI documentation: US1 = 180, US2 = -165, ... US13 = 0, ... US24 = 165.
SENSOR_ANGLES_DEG = np.array([((180 + 15 * i + 180) % 360) - 180 for i in range(24)], dtype=float)
SENSOR_ANGLES_DEG[0] = 180.0

# IMPORTANT (found by analysing the data, see the report): the robot actually
# travels towards reference angle 0 (US13). During "Move-Forward" the US13
# reading shrinks while US1 grows, and the file sensor_readings_4.data computes
# its "front" distance from US11-US15. So in the robot frame used here:
#   bearing 0 deg = straight ahead, +90 deg = left, -90 deg = right, 180 = back.
SENSOR_BEARINGS_RAD = np.deg2rad(SENSOR_ANGLES_DEG)

# Sensors that make up the "simplified distances" of the UCI files
# (verified to reproduce sensor_readings_4.data exactly for front and left).
FRONT_ARC = [10, 11, 12, 13, 14]   # US11-US15, bearings -30..+30 deg
LEFT_ARC = [17, 18, 19]            # US18-US20, bearings +75..+105 deg

MAX_RANGE_M = 5.0                  # ultrasound readings saturate at about 5 m
MIN_READING_M = 0.05               # floor applied before taking log or reciprocal
SAMPLE_RATE_HZ = 9.0               # dataset sampling rate (samples per second)


def simplified_distances(readings):
    """Return (front, left) simplified distances from 24 raw readings."""
    readings = np.asarray(readings, dtype=float)
    return float(readings[FRONT_ARC].min()), float(readings[LEFT_ARC].min())


def teacher_rule(readings):
    """The hand-written controller that labelled the dataset.

    Recovered with a depth-3 decision tree that reproduces all 5,456 labels of
    sensor_readings_2.data. Returns an index into CLASS_NAMES.
    """
    front, left = simplified_distances(readings)
    if front <= 0.9:
        return 2            # Sharp-Right-Turn: something is ahead
    if left <= 0.49:
        return 1            # Slight-Right-Turn: too close to the wall
    if left <= 0.9:
        return 0            # Move-Forward: inside the comfortable band
    return 3                # Slight-Left-Turn: drifting away from the wall


# =====================================================================
# 2. Running an exported neural network with NumPy
# =====================================================================
def _activation(name, z):
    if name == "relu":
        return np.maximum(z, 0.0)
    if name == "logistic":
        return 1.0 / (1.0 + np.exp(-z))
    if name == "tanh":
        return np.tanh(z)
    if name == "identity":
        return z
    raise ValueError(f"Unknown activation: {name}")


class NumpyClassifier:
    """Feedforward classifier restored from an .npz file (no scikit-learn needed)."""

    def __init__(self, weights, biases, activation, mean, scale, classes, name="model", input_transform="none"):
        self.weights = [np.asarray(w, dtype=float) for w in weights]
        self.biases = [np.asarray(b, dtype=float) for b in biases]
        self.activation = activation
        self.mean = np.asarray(mean, dtype=float)
        self.scale = np.asarray(scale, dtype=float)
        self.classes = [str(c) for c in classes]
        self.name = name
        self.input_transform = input_transform

    @classmethod
    def load(cls, path):
        data = np.load(path, allow_pickle=False)
        n_layers = int(data["n_layers"])
        return cls(
            weights=[data[f"W{i}"] for i in range(n_layers)],
            biases=[data[f"b{i}"] for i in range(n_layers)],
            activation=str(data["activation"]),
            mean=data["scaler_mean"],
            scale=data["scaler_scale"],
            classes=data["classes"],
            name=str(data["name"]),
            input_transform=str(data["input_transform"]),
        )

    def predict_proba(self, readings):
        """Class probabilities for one row or a batch of raw sensor readings."""
        x = np.atleast_2d(np.asarray(readings, dtype=float))
        if self.input_transform == "reciprocal":              # distance -> proximity
            x = 1.0 / np.maximum(x, MIN_READING_M)
        elif self.input_transform == "log":
            x = np.log(np.maximum(x, MIN_READING_M))
        a = (x - self.mean) / self.scale                      # same scaling as training
        for w, b in zip(self.weights[:-1], self.biases[:-1]):
            a = _activation(self.activation, a @ w + b)       # hidden layers
        z = a @ self.weights[-1] + self.biases[-1]            # output layer
        z = z - z.max(axis=1, keepdims=True)
        e = np.exp(z)
        return e / e.sum(axis=1, keepdims=True)               # softmax

    def predict_index(self, readings):
        """Index into CLASS_NAMES of the most likely class for one reading."""
        proba = self.predict_proba(readings)[0]
        return CLASS_NAMES.index(self.classes[int(np.argmax(proba))])

    def describe(self):
        sizes = [self.weights[0].shape[0]] + [w.shape[1] for w in self.weights]
        return (f"{self.name}: layers {'-'.join(str(s) for s in sizes)}, hidden activation = {self.activation}, "
                f"input encoding = {self.input_transform}")


def save_classifier(path, weights, biases, activation, mean, scale, classes, name, input_transform="none"):
    """Write a network to .npz in the format NumpyClassifier.load expects."""
    arrays = {
        "n_layers": np.array(len(weights)),
        "activation": np.array(activation),
        "scaler_mean": np.asarray(mean, dtype=float),
        "scaler_scale": np.asarray(scale, dtype=float),
        "classes": np.array([str(c) for c in classes]),
        "name": np.array(name),
        "input_transform": np.array(input_transform),
    }
    for i, (w, b) in enumerate(zip(weights, biases)):
        arrays[f"W{i}"] = np.asarray(w, dtype=float)
        arrays[f"b{i}"] = np.asarray(b, dtype=float)
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    np.savez(path, **arrays)


# =====================================================================
# 3. Arena and analytic ray casting
# =====================================================================
ROBOT_RADIUS_M = 0.25      # the sensor ring sits on the robot's "waist"
WALL_HEIGHT_M = 0.8
WALL_THICKNESS_M = 0.1
SENSOR_HEIGHT_M = 0.35
CONE_OFFSETS_RAD = np.deg2rad([-7.5, 0.0, 7.5])   # an ultrasound beam is a cone, not a line


def build_arena(name="room"):
    """Return the arena as a dict with axis-aligned boxes (cx, cy, size_x, size_y).

    "room"  - a 5 m x 4 m rectangular room (four inside corners).
    "notch" - the same room with a 1.5 m x 1.2 m block in one corner, which adds
              an outside corner the robot has to steer left around.
    """
    width, depth, t = 5.0, 4.0, WALL_THICKNESS_M
    boxes = [
        (width / 2, -t / 2, width + 2 * t, t),          # south wall
        (width / 2, depth + t / 2, width + 2 * t, t),   # north wall
        (-t / 2, depth / 2, t, depth),                  # west wall
        (width + t / 2, depth / 2, t, depth),           # east wall
    ]
    if name == "notch":
        boxes.append((width - 0.75, depth - 0.6, 1.5, 1.2))   # block in the north-east corner
    elif name != "room":
        raise ValueError(f"Unknown arena: {name}")
    return {
        "name": name,
        "width": width,
        "depth": depth,
        "boxes": boxes,
        # start beside the west wall, facing north, 0.65 m between sensor ring and wall
        "start_pose": (ROBOT_RADIUS_M + 0.65, 1.0, math.pi / 2),
    }


def _ray_box_distances(origins, directions, boxes):
    """Distance from each ray origin to the nearest box (slab method, vectorised)."""
    boxes = np.asarray(boxes, dtype=float)
    lo = boxes[:, :2] - boxes[:, 2:] / 2.0
    hi = boxes[:, :2] + boxes[:, 2:] / 2.0
    d = np.where(np.abs(directions) < 1e-12, 1e-12, directions)
    t1 = (lo[None, :, :] - origins[:, None, :]) / d[:, None, :]
    t2 = (hi[None, :, :] - origins[:, None, :]) / d[:, None, :]
    t_near = np.minimum(t1, t2).max(axis=2)
    t_far = np.maximum(t1, t2).min(axis=2)
    hit = (t_far >= np.maximum(t_near, 0.0))
    dist = np.where(hit, np.maximum(t_near, 0.0), np.inf)
    return dist.min(axis=1)


def sensor_ray_layout(pose):
    """Origins and unit directions (world frame) of all 24 x 3 ultrasound sub-rays."""
    x, y, heading = pose
    angles = heading + SENSOR_BEARINGS_RAD[:, None] + CONE_OFFSETS_RAD[None, :]
    ring = heading + SENSOR_BEARINGS_RAD
    origins = np.stack([x + ROBOT_RADIUS_M * np.cos(ring), y + ROBOT_RADIUS_M * np.sin(ring)], axis=1)
    origins = np.repeat(origins, len(CONE_OFFSETS_RAD), axis=0)
    directions = np.stack([np.cos(angles).ravel(), np.sin(angles).ravel()], axis=1)
    return origins, directions


def cone_min(sub_ray_distances, noise_std=0.0, rng=None):
    """Collapse 72 sub-ray distances into 24 sensor readings (nearest echo wins)."""
    readings = np.asarray(sub_ray_distances, dtype=float).reshape(24, len(CONE_OFFSETS_RAD)).min(axis=1)
    if noise_std > 0.0 and rng is not None:
        readings = readings + rng.normal(0.0, noise_std, size=24)
    return np.clip(readings, 0.0, MAX_RANGE_M)


def analytic_readings(pose, arena, noise_std=0.0, rng=None):
    """24 simulated ultrasound readings computed with 2D geometry."""
    origins, directions = sensor_ray_layout(pose)
    return cone_min(_ray_box_distances(origins, directions, arena["boxes"]), noise_std, rng)


def clearance(pose, arena):
    """Smallest gap in metres between the robot body and any wall (negative = overlap)."""
    x, y, _ = pose
    boxes = np.asarray(arena["boxes"], dtype=float)
    dx = np.maximum(np.abs(x - boxes[:, 0]) - boxes[:, 2] / 2.0, 0.0)
    dy = np.maximum(np.abs(y - boxes[:, 1]) - boxes[:, 3] / 2.0, 0.0)
    return float(np.hypot(dx, dy).min() - ROBOT_RADIUS_M)


# =====================================================================
# 4. Robot motion
# =====================================================================
# (forward speed m/s, turn rate rad/s) for each class. The forward speed matches
# the dataset: during Move-Forward the front reading shrinks ~0.0127 m per
# sample at 9 samples/s, i.e. about 0.11 m/s. Negative turn rate = turn right.
ACTION_COMMANDS = {
    0: (0.11, 0.0),      # Move-Forward
    1: (0.09, -0.30),    # Slight-Right-Turn
    2: (0.02, -0.70),    # Sharp-Right-Turn
    3: (0.09, 0.30),     # Slight-Left-Turn
}
CONTROL_DT_S = 1.0 / SAMPLE_RATE_HZ


def step_pose(pose, action, arena, dt=CONTROL_DT_S):
    """Advance the differential-drive robot by one control step.

    The robot is a solid body: if the move would push it into a wall it stays
    where it is (it may still rotate) and the step is reported as a collision.
    """
    x, y, heading = pose
    v, w = ACTION_COMMANDS[int(action)]
    new_heading = (heading + w * dt + math.pi) % (2 * math.pi) - math.pi
    mid = heading + 0.5 * w * dt
    candidate = (x + v * math.cos(mid) * dt, y + v * math.sin(mid) * dt, new_heading)
    if clearance(candidate, arena) < 0.0:
        return (x, y, new_heading), True
    return candidate, False


# =====================================================================
# 5. Episode bookkeeping
# =====================================================================
class EpisodeLog:
    """Collects one closed-loop run and turns it into summary metrics."""

    def __init__(self, controller_name, arena, backend):
        self.controller_name = controller_name
        self.arena = arena
        self.backend = backend
        self.rows = []
        self._unwrapped = 0.0
        self._last_bearing = None

    def record(self, step, pose, readings, action, teacher_action, collided):
        cx, cy = self.arena["width"] / 2.0, self.arena["depth"] / 2.0
        bearing = math.atan2(pose[1] - cy, pose[0] - cx)
        if self._last_bearing is not None:
            delta = (bearing - self._last_bearing + math.pi) % (2 * math.pi) - math.pi
            self._unwrapped += delta
        self._last_bearing = bearing
        front, left = simplified_distances(readings)
        self.rows.append({
            "step": int(step), "time_s": step * CONTROL_DT_S,
            "x": float(pose[0]), "y": float(pose[1]), "heading_rad": float(pose[2]),
            "front_m": front, "left_m": left,
            "action": int(action), "teacher_action": int(teacher_action),
            "collided": bool(collided), "clearance_m": clearance(pose, self.arena),
        })

    def laps(self):
        """Clockwise laps around the room centre (the dataset robot drove 4)."""
        return -self._unwrapped / (2 * math.pi)

    def summary(self):
        rows = self.rows
        actions = np.array([r["action"] for r in rows])
        teacher = np.array([r["teacher_action"] for r in rows])
        left = np.array([r["left_m"] for r in rows])
        xy = np.array([[r["x"], r["y"]] for r in rows])
        distance = float(np.linalg.norm(np.diff(xy, axis=0), axis=1).sum()) if len(rows) > 1 else 0.0
        collisions = int(sum(r["collided"] for r in rows))
        return {
            "controller": self.controller_name,
            "arena": self.arena["name"],
            "backend": self.backend,
            "steps": len(rows),
            "sim_time_s": round(len(rows) * CONTROL_DT_S, 1),
            "laps_completed": round(self.laps(), 2),
            "distance_m": round(distance, 2),
            "collision_steps": collisions,
            "min_clearance_m": round(float(min(r["clearance_m"] for r in rows)), 3),
            "mean_left_distance_m": round(float(left.mean()), 3),
            "std_left_distance_m": round(float(left.std()), 3),
            "share_of_time_in_target_band": round(float(((left > 0.49) & (left <= 0.9)).mean()), 4),
            "agreement_with_teacher_rule": round(float((actions == teacher).mean()), 4),
            "action_share": {CLASS_NAMES[i]: round(float((actions == i).mean()), 4) for i in range(4)},
        }

    def save(self, csv_path, json_path):
        os.makedirs(os.path.dirname(os.path.abspath(csv_path)), exist_ok=True)
        keys = list(self.rows[0].keys())
        with open(csv_path, "w") as f:
            f.write(",".join(keys) + "\n")
            for r in self.rows:
                f.write(",".join(str(r[k]) for k in keys) + "\n")
        with open(json_path, "w") as f:
            json.dump(self.summary(), f, indent=2)


def print_summary(summary):
    """Explain an episode summary in plain language."""
    print("\n--- Closed-loop driving summary ---")
    print(f"Controller            : {summary['controller']}")
    print(f"Arena / backend       : {summary['arena']} / {summary['backend']}")
    print(f"Simulated time        : {summary['sim_time_s']} s ({summary['steps']} control steps at 9 Hz)")
    print(f"Laps completed        : {summary['laps_completed']} (clockwise, wall on the left)")
    print(f"Distance travelled    : {summary['distance_m']} m")
    print(f"Collision steps       : {summary['collision_steps']} (steps where a wall blocked the move)")
    print(f"Minimum clearance     : {summary['min_clearance_m']} m between robot body and wall")
    print(f"Left wall distance    : mean {summary['mean_left_distance_m']} m, std {summary['std_left_distance_m']} m "
          f"(the labelling rule keeps it between 0.49 and 0.90 m)")
    print(f"Time inside the band  : {summary['share_of_time_in_target_band'] * 100:.1f}% of steps")
    print(f"Agreement with rule   : {summary['agreement_with_teacher_rule'] * 100:.1f}% of steps match the "
          f"rule that labelled the dataset")
    print("Share of each action  : " + ", ".join(f"{k} {v * 100:.1f}%" for k, v in summary["action_share"].items()))
