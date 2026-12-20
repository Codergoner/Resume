# Wall-Following Robot Navigation

A university team project using a feedforward neural network to classify steering actions from ultrasound readings. The code includes model training, evaluation, a trained MLP and perceptron, and closed-loop navigation in NVIDIA Isaac Sim with an independent 2D simulation fallback.

## Run the project

Install the Python dependencies from this directory:

```sh
python -m pip install -r requirements.txt
```

The exported models are included, so the standalone simulation can be run immediately:

```sh
python src/isaac_wall_following.py --no-isaac --controller mlp --arena room
```

For training, download the original UCI dataset and place `sensor_readings_24.data`, `sensor_readings_4.data` and `sensor_readings_2.data` under `data/raw/`. Run:

```sh
python src/wall_following_mlp.py --quick
```

On a supported NVIDIA host with Isaac Sim installed, use its bundled Python launcher to run `src/isaac_wall_following.py` without `--no-isaac`. The simulation builds its own scene. See the script's `--help` for controller, arena and sensing options.

## Dataset attribution

Freire, A., Veloso, M. and Barreto, G. (2009). *Wall-Following Robot Navigation Data*. UCI Machine Learning Repository. https://doi.org/10.24432/C57C8W. Licensed CC BY 4.0. The dataset is available from its original publisher.

This repository folder provides the implementation and trained models for portfolio review. The original university submission, group details and course materials are excluded.
