"""
CSC3034 Assignment 2 - Neural network for wall-following robot navigation
=========================================================================
Trains and evaluates a multilayer perceptron (MLP) that decides how a mobile
robot should steer from 24 ultrasound readings, following the same workflow as
Lab 6 (load -> examine -> split -> standardise -> construct -> train -> predict
-> evaluate -> visualise), extended with model selection, benchmarks and the
performance metrics from Lecture 10.

Dataset: Wall-Following Robot Navigation Data (UCI Machine Learning Repository)
         https://doi.org/10.24432/C57C8W  (CC BY 4.0)

Execution:
    python src/wall_following_mlp.py            # full run, figures saved to outputs/figures
    python src/wall_following_mlp.py --quick    # skip the slower studies
    python src/wall_following_mlp.py --show     # also open the figures on screen

The trained network is exported to outputs/models/ so that
src/isaac_wall_following.py can drive a simulated robot with it.
"""

import argparse
import json
import os
import sys
import time
import warnings

import numpy as np
import pandas as pd

try:
    import matplotlib
    from sklearn.dummy import DummyClassifier
    from sklearn.exceptions import ConvergenceWarning
    from sklearn.linear_model import Perceptron
    from sklearn.metrics import (accuracy_score, classification_report, confusion_matrix, f1_score,
                                 roc_auc_score, roc_curve)
    from sklearn.model_selection import StratifiedKFold, cross_val_score, train_test_split
    from sklearn.neighbors import KNeighborsClassifier
    from sklearn.neural_network import MLPClassifier
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import FunctionTransformer, StandardScaler, label_binarize
    from sklearn.tree import DecisionTreeClassifier
    from scipy.stats import mannwhitneyu
    HAS_DEPENDENCIES = True
except ImportError as e:
    HAS_DEPENDENCIES = False
    MISSING_PKG = str(e)

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

from wallfollow_common import (CLASS_NAMES, FRONT_ARC, LEFT_ARC, MIN_READING_M, SENSOR_ANGLES_DEG,  # noqa: E402
                               NumpyClassifier, SENSOR_NAMES, save_classifier)

DATA_DIR = os.path.join(ROOT, "data", "raw")
FIG_DIR = os.path.join(ROOT, "outputs", "figures")
MODEL_DIR = os.path.join(ROOT, "outputs", "models")
METRICS_PATH = os.path.join(ROOT, "outputs", "metrics.json")
SEED = 42

# Candidate architectures for the model-selection study (hidden layer sizes).
CANDIDATE_LAYERS = [(4,), (8,), (16,), (32,), (16, 8), (32, 16), (64, 32)]
CANDIDATE_ACTIVATIONS = ["logistic", "relu"]
QUICK_LAYERS, QUICK_ACTIVATION = (32,), "relu"   # used with --quick; set to the result of the full search


def _identity(x):
    return x


def _log(x):
    return np.log(np.maximum(x, MIN_READING_M))


def _reciprocal(x):
    return 1.0 / np.maximum(x, MIN_READING_M)


# Candidate ways of presenting a distance d (metres) to the network.
INPUT_TRANSFORMS = {"none": _identity, "log": _log, "reciprocal": _reciprocal}
TRANSFORM_LABELS = {"none": "raw distance d", "log": "log(d)", "reciprocal": "proximity 1/d"}


def heading(number, title):
    print(f"\n{'=' * 78}\n[{number}] {title}\n{'=' * 78}")


def make_mlp(hidden_layer_sizes, activation, seed=SEED, early_stopping=True):
    """The network used throughout: feedforward, trained by back-propagation."""
    return MLPClassifier(
        hidden_layer_sizes=hidden_layer_sizes,
        activation=activation,
        solver="adam",                # back-propagation with adaptive learning rates
        learning_rate_init=0.001,
        alpha=1e-4,                   # small L2 penalty on the weights
        batch_size=32,
        max_iter=1000,                # upper limit on epochs
        early_stopping=early_stopping,  # hold out part of the training data for validation
        validation_fraction=0.15,
        n_iter_no_change=25,          # stop after 25 epochs without validation improvement
        tol=1e-4,
        random_state=seed,
    )


def make_pipeline_for(transform, hidden_layer_sizes, activation, seed=SEED):
    """Input transform -> standardisation -> MLP, refitted from scratch on every call."""
    return make_pipeline(FunctionTransformer(INPUT_TRANSFORMS[transform]), StandardScaler(),
                         make_mlp(hidden_layer_sizes, activation, seed))


def count_weights(n_inputs, hidden_layer_sizes, n_outputs=4):
    sizes = [n_inputs, *hidden_layer_sizes, n_outputs]
    return sum((a + 1) * b for a, b in zip(sizes[:-1], sizes[1:]))


def load_dataset():
    """Load the three UCI files (24, 4 and 2 inputs) into data frames."""
    d24 = pd.read_csv(os.path.join(DATA_DIR, "sensor_readings_24.data"), header=None,
                      names=SENSOR_NAMES + ["Class"])
    d4 = pd.read_csv(os.path.join(DATA_DIR, "sensor_readings_4.data"), header=None,
                     names=["SD_front", "SD_left", "SD_right", "SD_back", "Class"])
    d2 = pd.read_csv(os.path.join(DATA_DIR, "sensor_readings_2.data"), header=None,
                     names=["SD_front", "SD_left", "Class"])
    return d24, d4, d2


def average_sum_squared_error(y_true_onehot, y_proba):
    """Lecture 10: E_t = 0.5 * sum of squared errors; average over the patterns."""
    total = 0.5 * np.sum((y_true_onehot - y_proba) ** 2)
    return float(total / len(y_true_onehot))


# ---------------------------------------------------------------------
# Figures
# ---------------------------------------------------------------------
def save_figure(fig, name, show):
    import matplotlib.pyplot as plt
    os.makedirs(FIG_DIR, exist_ok=True)
    path = os.path.join(FIG_DIR, name)
    fig.savefig(path)
    print(f"    figure saved -> {os.path.relpath(path, ROOT)}")
    if show:
        plt.show()
    plt.close(fig)


def plot_dataset_overview(d24, show):
    import matplotlib.pyplot as plt
    from plot_style import CLASS_COLORS, TEXT_SECONDARY
    fig = plt.figure(figsize=(10, 4.2))
    ax = fig.add_subplot(1, 2, 1)
    counts = d24["Class"].value_counts().reindex(CLASS_NAMES)
    bars = ax.barh(CLASS_NAMES[::-1], counts.values[::-1], height=0.55,
                   color=[CLASS_COLORS[c] for c in CLASS_NAMES[::-1]])
    for bar, value in zip(bars, counts.values[::-1]):
        ax.text(bar.get_width() + 30, bar.get_y() + bar.get_height() / 2,
                f"{value:,} ({value / len(d24) * 100:.1f}%)", va="center", fontsize=9, color=TEXT_SECONDARY)
    ax.set_xlim(0, counts.max() * 1.32)
    ax.set_title("Samples per class (5,456 in total)")
    ax.set_xlabel("Number of samples")
    ax.grid(axis="y", visible=False)

    ax = fig.add_subplot(1, 2, 2, projection="polar")
    theta = np.deg2rad(SENSOR_ANGLES_DEG)
    order = np.argsort(theta)
    for name in CLASS_NAMES:
        median = d24.loc[d24["Class"] == name, SENSOR_NAMES].median().values
        t = np.r_[theta[order], theta[order][0]]
        r = np.r_[median[order], median[order][0]]
        ax.plot(t, r, color=CLASS_COLORS[name], linewidth=1.8, label=name)
    ax.set_theta_zero_location("N")          # 0 deg (direction of travel) points up
    ax.set_thetagrids([0, 90, 180, 270], ["front (US13)", "left (US19)", "back (US1)", "right (US7)"])
    ax.set_rticks([1, 2, 3])
    ax.set_rlabel_position(-45)
    ax.tick_params(axis="x", pad=10)
    ax.tick_params(axis="y", labelsize=7)
    ax.set_title("Median reading of each sensor by class (metres)", pad=18)
    ax.legend(loc="upper left", bbox_to_anchor=(1.12, 1.0), fontsize=8)
    fig.tight_layout()
    save_figure(fig, "fig01_dataset_overview.png", show)


def plot_architecture_search(results, chosen, show):
    import matplotlib.pyplot as plt
    from plot_style import SERIES, TEXT_SECONDARY
    fig, ax = plt.subplots(figsize=(8, 3.8))
    labels = ["-".join(str(n) for n in layers) for layers in CANDIDATE_LAYERS]
    x = np.arange(len(labels))
    for k, activation in enumerate(CANDIDATE_ACTIVATIONS):
        rows = [r for r in results if r["activation"] == activation]
        means = np.array([r["cv_mean"] for r in rows]) * 100
        stds = np.array([r["cv_std"] for r in rows]) * 100
        ax.errorbar(x, means, yerr=stds, color=SERIES[k], marker="o", markersize=6, capsize=3,
                    linewidth=1.8, label=f"{activation} hidden units")
    cx = labels.index("-".join(str(n) for n in chosen["hidden_layer_sizes"]))
    ax.annotate("chosen", xy=(cx, chosen["cv_mean"] * 100), xytext=(cx, chosen["cv_mean"] * 100 - 6),
                ha="center", color=TEXT_SECONDARY, arrowprops={"arrowstyle": "->", "color": TEXT_SECONDARY})
    ax.set_xticks(x)
    ax.set_xticklabels(labels)
    ax.set_xlabel("Hidden layer sizes (neurons per hidden layer)")
    ax.set_ylabel("5-fold CV accuracy (%)")
    ax.set_title("Model selection: accuracy against network size (bars = 1 std over folds)")
    ax.legend(loc="lower right")
    save_figure(fig, "fig02_architecture_search.png", show)


def plot_training_curves(mlp, show):
    import matplotlib.pyplot as plt
    from plot_style import SERIES, TEXT_SECONDARY
    fig, axes = plt.subplots(1, 2, figsize=(10, 3.6))
    epochs = np.arange(1, len(mlp.loss_curve_) + 1)
    best_epoch = int(np.argmax(mlp.validation_scores_)) + 1
    axes[0].plot(epochs, mlp.loss_curve_, color=SERIES[0])
    axes[0].set_title("Training loss (cross-entropy)")
    axes[0].set_xlabel("Epoch")
    axes[0].set_ylabel("Loss")
    axes[1].plot(epochs, np.array(mlp.validation_scores_) * 100, color=SERIES[1])
    axes[1].axvline(best_epoch, color=TEXT_SECONDARY, linewidth=1, linestyle="--")
    axes[1].text(best_epoch, min(mlp.validation_scores_) * 100 + 1, f" best epoch {best_epoch}",
                 color=TEXT_SECONDARY, fontsize=9, ha="left")
    axes[1].set_title("Validation accuracy (15% of the training data)")
    axes[1].set_xlabel("Epoch")
    axes[1].set_ylabel("Accuracy (%)")
    fig.tight_layout()
    save_figure(fig, "fig03_training_curves.png", show)


def plot_confusion(cm, labels, show):
    import matplotlib.pyplot as plt
    from plot_style import TEXT, sequential_cmap
    row_norm = cm / cm.sum(axis=1, keepdims=True)
    fig, axes = plt.subplots(1, 2, figsize=(10.5, 4.2))
    panels = [(cm, "Confusion matrix (test samples)", "{:d}"), (row_norm, "Class confusion matrix (each row sums to 1)", "{:.3f}")]
    for ax, (values, title, fmt) in zip(axes, panels):
        ax.imshow(row_norm, cmap=sequential_cmap(), vmin=0, vmax=1)
        for i in range(len(labels)):
            for j in range(len(labels)):
                ax.text(j, i, fmt.format(values[i, j]), ha="center", va="center", fontsize=10,
                        color="white" if row_norm[i, j] > 0.55 else TEXT)
        ax.set_xticks(range(len(labels)))
        ax.set_yticks(range(len(labels)))
        ax.set_xticklabels([l.replace("-Turn", "").replace("-", "\n") for l in labels], fontsize=8)
        ax.set_yticklabels([l.replace("-Turn", "") for l in labels], fontsize=8)
        ax.set_xlabel("Predicted by the network")
        ax.set_ylabel("Gold standard (dataset label)")
        ax.set_title(title)
        ax.grid(False)
    fig.tight_layout()
    save_figure(fig, "fig04_confusion_matrix.png", show)


def plot_roc(y_test, proba, classes, show):
    import matplotlib.pyplot as plt
    from plot_style import CLASS_COLORS, NEUTRAL
    y_bin = label_binarize(y_test, classes=classes)
    fig, axes = plt.subplots(1, 2, figsize=(10, 4))
    for ax, zoom in zip(axes, (False, True)):
        for k, name in enumerate(classes):
            fpr, tpr, _ = roc_curve(y_bin[:, k], proba[:, k])
            auc = roc_auc_score(y_bin[:, k], proba[:, k])
            ax.plot(fpr, tpr, color=CLASS_COLORS[name], linewidth=1.8, label=f"{name} (AUC {auc:.4f})")
        ax.plot([0, 1], [0, 1], color=NEUTRAL, linewidth=1, linestyle="--")
        ax.set_xlabel("False positive ratio (1 - specificity)")
        ax.set_ylabel("True positive ratio (sensitivity)")
        if zoom:
            ax.set_xlim(-0.005, 0.2)
            ax.set_ylim(0.8, 1.005)
            ax.set_title("Zoom on the top-left corner")
        else:
            ax.set_title("ROC curves, one class against the rest")
            ax.legend(loc="lower right", fontsize=8)
    fig.tight_layout()
    save_figure(fig, "fig05_roc_curves.png", show)


def plot_benchmarks(benchmarks, show):
    import matplotlib.pyplot as plt
    from plot_style import NEUTRAL, SERIES, TEXT_SECONDARY
    fig, ax = plt.subplots(figsize=(8, 3.6))
    names = [b["model"] for b in benchmarks][::-1]
    values = [b["accuracy"] * 100 for b in benchmarks][::-1]
    colors = [SERIES[0] if "MLP" in n else NEUTRAL for n in names]
    bars = ax.barh(names, values, color=colors, height=0.55)
    for bar, value in zip(bars, values):
        ax.text(value + 0.8, bar.get_y() + bar.get_height() / 2, f"{value:.1f}%", va="center",
                fontsize=9, color=TEXT_SECONDARY)
    ax.set_xlim(0, 108)
    ax.set_xlabel("Test accuracy (%)")
    ax.set_title("Our MLP against benchmark classifiers (same train/test split, 24 inputs)")
    ax.grid(axis="y", visible=False)
    save_figure(fig, "fig06_benchmarks.png", show)


def visualise(mlp, title, filename, show):
    """Lab 6 network diagram: line width = |weight|, blue = positive, red = negative."""
    import matplotlib.pyplot as plt
    n_neurons = [len(layer) for layer in mlp.coefs_]
    n_neurons.append(mlp.n_outputs_)
    y_max = max(n_neurons)
    loc = [[[l, (n + 1) * (y_max / (layer + 1))] for n in range(layer)] for l, layer in enumerate(n_neurons)]
    max_abs = max(abs(layer).max() for layer in mlp.coefs_) or 1.0
    fig, ax = plt.subplots(figsize=(8, 5))
    for l, layer in enumerate(mlp.coefs_):
        for i, neuron in enumerate(layer):
            for j, w in enumerate(neuron):
                norm_w = abs(w) / max_abs
                ax.plot([loc[l][i][0], loc[l + 1][j][0]], [loc[l][i][1], loc[l + 1][j][1]],
                        color="#b2182b" if w < 0 else "#2166ac", linewidth=norm_w * 2.5 + 0.05,
                        alpha=0.25 + 0.75 * norm_w, zorder=3)
    ax.scatter([x for layer in loc for x, _ in layer], [y for layer in loc for _, y in layer],
               s=28, c="#0b0b0b", zorder=5)
    names = ["Input\n(24 sensors)"] + [f"Hidden {k + 1}\n({n} neurons)" for k, n in enumerate(n_neurons[1:-1])]
    names.append("Output\n(4 classes)")
    ax.set_xticks(range(len(n_neurons)))
    ax.set_xticklabels(names)
    ax.set_yticks([])
    ax.grid(False)
    ax.set_title(title)
    save_figure(fig, filename, show)


# ---------------------------------------------------------------------
# Main pipeline
# ---------------------------------------------------------------------
def main():
    parser = argparse.ArgumentParser(description="Train and evaluate the wall-following MLP.")
    parser.add_argument("--quick", action="store_true", help="skip the architecture search and repeated-seed study")
    parser.add_argument("--show", action="store_true", help="open figures on screen as well as saving them")
    args = parser.parse_args()

    if not HAS_DEPENDENCIES:
        print(f"[!] Missing required library: {MISSING_PKG}")
        print("    Please install dependencies via: pip install -r requirements.txt")
        return 1
    if not args.show:
        matplotlib.use("Agg")
    from plot_style import apply_style
    apply_style()
    warnings.filterwarnings("ignore", category=ConvergenceWarning)
    started = time.time()
    metrics = {"seed": SEED}

    print("=" * 78)
    print(" CSC3034 Assignment 2: MLP for wall-following robot navigation (UCI dataset)")
    print("=" * 78)

    # -----------------------------------------------------------------
    heading(1, "Load the dataset")
    d24, d4, d2 = load_dataset()
    print(f"Loaded {len(d24):,} samples. Each sample is one moment (1/9 s) of a SCITOS G5 robot")
    print("following the wall of a room: 24 ultrasound distances (metres) and the steering")
    print("command that was active at that moment (the class to predict).")
    print(f"Missing values: {int(d24.isna().sum().sum())} | duplicated rows: {int(d24.duplicated().sum())}")

    # -----------------------------------------------------------------
    heading(2, "Examine the dataset")
    stats = d24[SENSOR_NAMES].describe().transpose()[["mean", "std", "min", "50%", "max"]]
    stats.insert(0, "angle_deg", SENSOR_ANGLES_DEG.astype(int))
    print(stats.round(3).to_string())
    counts = d24["Class"].value_counts().reindex(CLASS_NAMES)
    print("\nClass distribution (the classes are imbalanced, so accuracy alone is not enough):")
    for name, value in counts.items():
        print(f"  {name:<18} {value:5d}  ({value / len(d24) * 100:5.2f}%)")
    saturated = float((d24[SENSOR_NAMES].values >= 5.0).mean())
    print(f"\nReadings at the 5 m ceiling (no echo returned): {saturated * 100:.1f}% of all values.")

    # Which way is 'front'? Check against the simplified file and the robot's motion.
    X_all = d24[SENSOR_NAMES].values
    front_ok = float(np.isclose(X_all[:, FRONT_ARC].min(axis=1), d4["SD_front"].values).mean())
    left_ok = float(np.isclose(X_all[:, LEFT_ARC].min(axis=1), d4["SD_left"].values).mean())
    forward = (d24["Class"].values[1:] == "Move-Forward") & (d24["Class"].values[:-1] == "Move-Forward")
    d_us13 = np.diff(X_all[:, 12])[forward]
    d_us1 = np.diff(X_all[:, 0])[forward]
    print("\nSensor orientation check:")
    print(f"  min(US11..US15) equals SD_front in {front_ok * 100:.1f}% of rows; "
          f"min(US18..US20) equals SD_left in {left_ok * 100:.1f}%.")
    print(f"  While moving forward US13 shrinks in {np.mean(d_us13 < 0) * 100:.0f}% of steps and "
          f"US1 grows in {np.mean(d_us1 > 0) * 100:.0f}%.")
    print("  => the robot drives towards US13 (reference angle 0), with the followed wall on its left (US19).")

    rule_tree = DecisionTreeClassifier(max_depth=3, random_state=SEED).fit(d2[["SD_front", "SD_left"]], d2["Class"])
    rule_acc = rule_tree.score(d2[["SD_front", "SD_left"]], d2["Class"])
    print(f"\nA depth-3 decision tree on (SD_front, SD_left) reproduces {rule_acc * 100:.1f}% of the labels:")
    print("  front <= 0.9 m -> Sharp-Right-Turn; else left <= 0.49 m -> Slight-Right-Turn;")
    print("  else left <= 0.9 m -> Move-Forward; else -> Slight-Left-Turn.")
    print("  The labels therefore come from a simple rule on two summary distances. The network")
    print("  is not given those summaries: it must discover them from the 24 raw sensors.")
    metrics["dataset"] = {
        "n_samples": int(len(d24)), "n_features": 24,
        "class_counts": {k: int(v) for k, v in counts.items()},
        "saturated_fraction": saturated, "front_arc_match": front_ok, "left_arc_match": left_ok,
        "us13_shrinks_when_forward": float(np.mean(d_us13 < 0)), "us1_grows_when_forward": float(np.mean(d_us1 > 0)),
        "rule_tree_accuracy": float(rule_acc),
        "sensor_stats": {n: {k: float(v) for k, v in stats.loc[n].items()} for n in SENSOR_NAMES},
    }
    plot_dataset_overview(d24, args.show)

    # -----------------------------------------------------------------
    heading(3, "Split into training (80%) and testing (20%) sets")
    y_all = d24["Class"].values
    X_train, X_test, y_train, y_test = train_test_split(
        X_all, y_all, train_size=0.8, stratify=y_all, random_state=SEED)
    print(f"Training samples: {len(X_train):,} | testing samples: {len(X_test):,} (stratified by class).")
    print("During training a further 15% of the training samples is held out as a validation")
    print("set that decides when to stop. The test set is used once, at the end.")

    # -----------------------------------------------------------------
    heading(4, "Data conditioning: how should a distance be presented to the network?")
    folds = StratifiedKFold(n_splits=5, shuffle=True, random_state=SEED)
    reference_layers, reference_activation = (32, 16), "relu"
    print("Steering depends on what is close to the robot, yet the raw readings spend most of")
    print("their range (1 m to 5 m) on far-away walls. Three encodings are compared with the")
    print(f"same reference network {reference_layers} using 5-fold cross-validation on the training set:")
    transform_study = []
    if args.quick:
        print("--quick given: skipping the comparison and using the previously selected encoding.")
        transform = "reciprocal"
    else:
        for name in INPUT_TRANSFORMS:
            scores = cross_val_score(make_pipeline_for(name, reference_layers, reference_activation),
                                     X_train, y_train, cv=folds, n_jobs=-1)
            transform_study.append({"transform": name, "label": TRANSFORM_LABELS[name],
                                    "cv_mean": float(scores.mean()), "cv_std": float(scores.std())})
            print(f"  {TRANSFORM_LABELS[name]:<16} CV accuracy {scores.mean() * 100:6.2f}%  (std {scores.std() * 100:.2f}%)")
        transform = max(transform_study, key=lambda r: r["cv_mean"])["transform"]
    print(f"Selected encoding: {TRANSFORM_LABELS[transform]}. It stretches the short distances where the")
    print("decisions are made and squeezes the saturated 5 m readings together.")
    to_inputs = INPUT_TRANSFORMS[transform]
    scaler = StandardScaler().fit(to_inputs(X_train))
    X_train_s, X_test_s = scaler.transform(to_inputs(X_train)), scaler.transform(to_inputs(X_test))
    print("The encoded inputs are then standardised with a StandardScaler fitted on the training")
    print(f"set only: every input ends with mean {abs(X_train_s.mean(0)).max():.1e} and std {X_train_s.std(0).mean():.2f}, "
          "so no sensor dominates the weight updates.")
    metrics["transform_study"] = transform_study
    metrics["input_transform"] = transform

    # -----------------------------------------------------------------
    heading(5, "Choose the architecture with 5-fold cross-validation on the training set")
    search = []
    if args.quick:
        print("--quick given: skipping the search and using the previously selected architecture.")
        chosen = {"hidden_layer_sizes": QUICK_LAYERS, "activation": QUICK_ACTIVATION,
                  "cv_mean": float("nan"), "cv_std": float("nan")}
    else:
        print(f"{'hidden layers':<14}{'activation':<11}{'weights':>8}{'CV accuracy':>14}{'std':>8}")
        for activation in CANDIDATE_ACTIVATIONS:
            for layers in CANDIDATE_LAYERS:
                scores = cross_val_score(make_pipeline_for(transform, layers, activation),
                                         X_train, y_train, cv=folds, n_jobs=-1)
                row = {"hidden_layer_sizes": layers, "activation": activation,
                       "n_weights": count_weights(24, layers), "cv_mean": float(scores.mean()),
                       "cv_std": float(scores.std())}
                search.append(row)
                print(f"{str(layers):<14}{activation:<11}{row['n_weights']:>8}{row['cv_mean'] * 100:>13.2f}%{row['cv_std'] * 100:>7.2f}%")
        best = max(search, key=lambda r: r["cv_mean"])
        # Lecture 8: prefer the smallest network that generalises well. Take the
        # smallest candidate within one standard deviation of the best score.
        eligible = [r for r in search if r["cv_mean"] >= best["cv_mean"] - best["cv_std"]]
        chosen = min(eligible, key=lambda r: r["n_weights"])
        print(f"\nBest mean accuracy: {best['hidden_layer_sizes']} / {best['activation']} "
              f"({best['cv_mean'] * 100:.2f}%, std {best['cv_std'] * 100:.2f}%).")
        print(f"Chosen (smallest network within one std of the best): {chosen['hidden_layer_sizes']} / "
              f"{chosen['activation']} with {chosen['n_weights']} weights ({chosen['cv_mean'] * 100:.2f}%).")
        print("No larger network beats it by more than the fold-to-fold spread, so extra weights")
        print("are not justified: they would only add room to overfit.")
        metrics["best_by_mean"] = {"hidden_layer_sizes": list(best["hidden_layer_sizes"]), "activation": best["activation"],
                                   "cv_mean": best["cv_mean"], "cv_std": best["cv_std"], "n_weights": best["n_weights"]}
        plot_architecture_search(search, chosen, args.show)
    layers, activation = tuple(chosen["hidden_layer_sizes"]), chosen["activation"]
    metrics["architecture_search"] = [{**r, "hidden_layer_sizes": list(r["hidden_layer_sizes"])} for r in search]
    metrics["chosen"] = {"hidden_layer_sizes": list(layers), "activation": activation,
                         "n_weights": count_weights(24, layers),
                         "cv_mean": chosen["cv_mean"], "cv_std": chosen["cv_std"]}

    # -----------------------------------------------------------------
    heading(6, "Construct and train the final network")
    mlp = make_mlp(layers, activation)
    print(f"Feedforward MLP: 24 inputs -> {' -> '.join(str(n) for n in layers)} hidden ({activation}) -> 4 outputs (softmax).")
    print(f"Trainable weights and biases: {count_weights(24, layers):,}.")
    first = make_mlp(layers, activation, early_stopping=False)
    first.partial_fit(X_train_s, y_train, classes=np.unique(y_all))
    visualise(first, "Network weights after one training pass", "fig07_weights_before.png", args.show)
    mlp.fit(X_train_s, y_train)
    best_epoch = int(np.argmax(mlp.validation_scores_)) + 1
    print(f"Training stopped after {mlp.n_iter_} epochs: the validation accuracy had not improved for 25")
    print(f"epochs. Best validation accuracy {max(mlp.validation_scores_) * 100:.2f}% at epoch {best_epoch}; "
          "those weights are kept.")
    print(f"Final training loss: {mlp.loss_curve_[-1]:.4f}")
    plot_training_curves(mlp, args.show)
    visualise(mlp, "Network weights after training (blue = positive, red = negative)", "fig08_weights_after.png", args.show)
    metrics["training"] = {"epochs": int(mlp.n_iter_), "best_epoch": best_epoch,
                           "best_validation_accuracy": float(max(mlp.validation_scores_)),
                           "final_loss": float(mlp.loss_curve_[-1]),
                           "train_accuracy": float(mlp.score(X_train_s, y_train))}

    # -----------------------------------------------------------------
    heading(7, "Predict on the unseen test set and evaluate")
    predictions = mlp.predict(X_test_s)
    proba = mlp.predict_proba(X_test_s)
    classes = list(mlp.classes_)
    acc = accuracy_score(y_test, predictions)
    cm = confusion_matrix(y_test, predictions, labels=CLASS_NAMES)
    report = classification_report(y_test, predictions, labels=CLASS_NAMES, digits=4, output_dict=True)
    onehot = label_binarize(y_test, classes=classes)
    asse = average_sum_squared_error(onehot, proba)
    mae = float(np.abs(onehot - proba).mean())
    auc = float(roc_auc_score(onehot, proba, average="macro"))
    print(f"Percent correct (accuracy): {acc * 100:.2f}% on {len(y_test):,} test samples "
          f"(training accuracy {metrics['training']['train_accuracy'] * 100:.2f}%).")
    print("\n--- Confusion matrix (rows = gold standard, columns = network output) ---")
    print(pd.DataFrame(cm, index=CLASS_NAMES, columns=[c.replace("-Turn", "") for c in CLASS_NAMES]).to_string())
    print("\n--- Classification report ---")
    print(classification_report(y_test, predictions, labels=CLASS_NAMES, digits=4))
    print("Reading the report: recall = share of a class the network finds (the diagonal of the")
    print("class confusion matrix); precision = share of its predictions for that class that are right.")
    print(f"\nAverage sum-squared error: {asse:.4f} per pattern ({asse / 4:.4f} per output neuron)")
    print(f"Mean absolute error      : {mae:.4f}")
    print(f"Macro-averaged ROC AUC   : {auc:.4f} (1.0 = perfect ranking, 0.5 = chance)")
    wrong = np.flatnonzero(predictions != y_test)
    front_all, left_all = X_test[:, FRONT_ARC].min(axis=1), X_test[:, LEFT_ARC].min(axis=1)
    near_mask = (np.abs(front_all - 0.9) < 0.1) | (np.abs(left_all - 0.9) < 0.1) | (np.abs(left_all - 0.49) < 0.1)
    near = float(near_mask[wrong].mean()) if len(wrong) else float("nan")
    print(f"\nOf the {len(wrong)} test errors, {near * 100:.0f}% lie within 10 cm of one of the labelling rule's")
    print(f"thresholds (0.49 m and 0.9 m), although only {near_mask.mean() * 100:.0f}% of all test samples are that close.")
    print("The network is unsure exactly where a boundary sits, not confused about the situation.")
    plot_confusion(cm, CLASS_NAMES, args.show)
    plot_roc(y_test, proba, classes, args.show)
    metrics["test"] = {
        "accuracy": float(acc), "macro_f1": float(report["macro avg"]["f1-score"]),
        "weighted_f1": float(report["weighted avg"]["f1-score"]),
        "confusion_matrix": cm.tolist(), "labels": CLASS_NAMES,
        "per_class": {c: {k: float(report[c][k]) for k in ("precision", "recall", "f1-score", "support")} for c in CLASS_NAMES},
        "average_sum_squared_error": asse, "mean_absolute_error": mae, "macro_auc": auc,
        "n_errors": int(len(wrong)), "errors_near_threshold": near,
        "test_samples_near_threshold": float(near_mask.mean()),
    }

    # -----------------------------------------------------------------
    heading(8, "Benchmarks on the same split and the same prepared inputs")
    perceptron = Perceptron(max_iter=1000, tol=1e-4, random_state=SEED).fit(X_train_s, y_train)
    candidates = [
        ("Majority class (always Move-Forward)", DummyClassifier(strategy="most_frequent").fit(X_train_s, y_train)),
        ("Single-layer perceptron (linear)", perceptron),
        ("k-nearest neighbours (k=5)", KNeighborsClassifier(5).fit(X_train_s, y_train)),
        (f"MLP {'-'.join(str(n) for n in layers)} (this work)", mlp),
        ("Decision tree", DecisionTreeClassifier(random_state=SEED).fit(X_train_s, y_train)),
    ]
    benchmarks = []
    print(f"{'model':<40}{'accuracy':>10}{'macro F1':>10}")
    for name, model in candidates:
        pred = model.predict(X_test_s)
        row = {"model": name, "accuracy": float(accuracy_score(y_test, pred)),
               "macro_f1": float(f1_score(y_test, pred, average="macro"))}
        benchmarks.append(row)
        print(f"{name:<40}{row['accuracy'] * 100:>9.2f}%{row['macro_f1']:>10.4f}")
    print("\nThe linear perceptron stays well below the MLP: with raw sensors the task is not")
    print("linearly separable, which is what the dataset's authors set out to show. The decision")
    print("tree does best because the labels were produced by axis-aligned thresholds, which is")
    print("exactly the kind of boundary a tree draws.")
    plot_benchmarks(benchmarks, args.show)
    metrics["benchmarks"] = benchmarks

    # -----------------------------------------------------------------
    heading(9, "Effect of the number of inputs (24 raw sensors vs 4 vs 2 simplified distances)")
    input_study = []
    for label, frame in (("24 raw sensors", d24), ("4 simplified distances", d4), ("2 simplified distances", d2)):
        Xf = frame.drop(columns="Class").values
        a, b, ya, yb = train_test_split(Xf, y_all, train_size=0.8, stratify=y_all, random_state=SEED)
        pipe = make_pipeline_for(transform, layers, activation).fit(a, ya)
        row = {"inputs": label, "accuracy": float(pipe.score(b, yb)),
               "macro_f1": float(f1_score(yb, pipe.predict(b), average="macro"))}
        input_study.append(row)
        print(f"  {label:<24} accuracy {row['accuracy'] * 100:6.2f}%   macro F1 {row['macro_f1']:.4f}")
    print("Fewer, better-prepared inputs make the problem easier: the two summary distances")
    print("already contain everything the labelling rule used.")
    metrics["input_study"] = input_study

    # -----------------------------------------------------------------
    heading(10, "A harder test: train on the first 80% of the drive, test on the last 20%")
    cut = int(0.8 * len(X_all))
    chrono_scaler = StandardScaler().fit(to_inputs(X_all[:cut]))
    chrono_train, chrono_test = chrono_scaler.transform(to_inputs(X_all[:cut])), chrono_scaler.transform(to_inputs(X_all[cut:]))
    chrono_pred = make_mlp(layers, activation).fit(chrono_train, y_all[:cut]).predict(chrono_test)
    chrono_perc = Perceptron(max_iter=1000, tol=1e-4, random_state=SEED).fit(chrono_train, y_all[:cut])
    chrono = {"mlp_accuracy": float(accuracy_score(y_all[cut:], chrono_pred)),
              "mlp_macro_f1": float(f1_score(y_all[cut:], chrono_pred, average="macro")),
              "perceptron_accuracy": float(chrono_perc.score(chrono_test, y_all[cut:])),
              "n_test": int(len(X_all) - cut)}
    print("Consecutive samples are 1/9 s apart and nearly identical, so a random split lets the")
    print("network see close neighbours of every test sample. Holding out the final part of the")
    print("drive removes that advantage.")
    print(f"  MLP accuracy on the last {chrono['n_test']:,} samples: {chrono['mlp_accuracy'] * 100:.2f}% "
          f"(macro F1 {chrono['mlp_macro_f1']:.4f}); perceptron {chrono['perceptron_accuracy'] * 100:.2f}%.")
    metrics["chronological_split"] = chrono

    # -----------------------------------------------------------------
    heading(11, "Is the result repeatable? 10 different splits and weight initialisations")
    if args.quick:
        print("--quick given: skipped.")
    else:
        mlp_scores, perc_scores = [], []
        for seed in range(10):
            a, b, ya, yb = train_test_split(X_all, y_all, train_size=0.8, stratify=y_all, random_state=seed)
            sc = StandardScaler().fit(to_inputs(a))
            a_s, b_s = sc.transform(to_inputs(a)), sc.transform(to_inputs(b))
            mlp_scores.append(make_mlp(layers, activation, seed).fit(a_s, ya).score(b_s, yb))
            perc_scores.append(Perceptron(max_iter=1000, tol=1e-4, random_state=seed).fit(a_s, ya).score(b_s, yb))
        u_stat, p_value = mannwhitneyu(mlp_scores, perc_scores, alternative="two-sided")
        u_value = float(min(u_stat, len(mlp_scores) * len(perc_scores) - u_stat))
        print(f"  MLP        : mean {np.mean(mlp_scores) * 100:.2f}%, std {np.std(mlp_scores) * 100:.2f}%, "
              f"range {min(mlp_scores) * 100:.2f}..{max(mlp_scores) * 100:.2f}%")
        print(f"  Perceptron : mean {np.mean(perc_scores) * 100:.2f}%, std {np.std(perc_scores) * 100:.2f}%, "
              f"range {min(perc_scores) * 100:.2f}..{max(perc_scores) * 100:.2f}%")
        verdict = ("U is below the critical value, so the MLP's advantage over the linear perceptron is statistically significant."
                   if u_value < 23 else "U is not below the critical value, so the difference is not statistically significant.")
        print(f"  Mann-Whitney U test (Lecture 10): U = {u_value:.0f}; the critical value for n1 = n2 = 10 at the")
        print(f"  0.05 level is 23 (p = {p_value:.5f}). {verdict}")
        metrics["repeatability"] = {"mlp_scores": [float(s) for s in mlp_scores],
                                    "perceptron_scores": [float(s) for s in perc_scores],
                                    "u_value": u_value, "p_value": float(p_value)}

    # -----------------------------------------------------------------
    heading(12, "Export the trained networks for the simulation")
    mlp_path = os.path.join(MODEL_DIR, "mlp_wall_following.npz")
    perc_path = os.path.join(MODEL_DIR, "perceptron_wall_following.npz")
    save_classifier(mlp_path, mlp.coefs_, mlp.intercepts_, mlp.activation, scaler.mean_, scaler.scale_,
                    mlp.classes_, f"MLP {'-'.join(str(n) for n in layers)}", transform)
    save_classifier(perc_path, [perceptron.coef_.T], [perceptron.intercept_], "identity", scaler.mean_,
                    scaler.scale_, perceptron.classes_, "Single-layer perceptron", transform)
    restored = NumpyClassifier.load(mlp_path)
    same = float(np.mean([restored.classes[i] for i in restored.predict_proba(X_test).argmax(axis=1)] == predictions))
    print(f"  {os.path.relpath(mlp_path, ROOT)}")
    print(f"  {os.path.relpath(perc_path, ROOT)}")
    print("These files hold the weights, biases, input encoding and scaler values. The simulation")
    print("script reloads them with NumPy alone, so scikit-learn is not needed inside Isaac Sim.")
    print(f"Check: the NumPy copy gives the same prediction as scikit-learn on {same * 100:.1f}% of the test set.")
    metrics["export_matches_sklearn"] = same

    metrics["runtime_s"] = round(time.time() - started, 1)
    os.makedirs(os.path.dirname(METRICS_PATH), exist_ok=True)
    with open(METRICS_PATH, "w") as f:
        json.dump(metrics, f, indent=2)
    print(f"\nAll numbers saved to {os.path.relpath(METRICS_PATH, ROOT)}")
    print(f"[SUCCESS] Pipeline finished in {metrics['runtime_s']} s. "
          "Next: run src/isaac_wall_following.py to let the network drive the robot.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
