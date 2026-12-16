"""Rollout camera inputs must match the training export exactly, or refuse."""

from __future__ import annotations

import json
from types import SimpleNamespace

import numpy as np
import pytest

from so101.policy.image_inputs import (
    ImageInputError,
    checkpoint_preprocessing,
    declared_image_shapes,
    export_preprocessing,
    prepare_policy_images,
)
from so101.policy.runner import _build_observation

TABLE = "observation.images.table"
WRIST = "observation.images.wrist"
SPEC = {
    TABLE: {
        "camera": "realsense",
        "source_hw": [20, 40],
        "roi_pixels": [20, 0, 40, 20],
        "resize_wh": [10, 10],
    },
    WRIST: {"camera": "d405", "source_hw": [10, 20], "roi_pixels": None, "resize_wh": None},
}


def _frame(height, width):
    image = np.zeros((height, width, 3), dtype=np.uint8)
    image[:, width // 2 :] = 200  # right half bright
    return image


def test_crop_then_resize_reproduces_the_export():
    obs = {TABLE: _frame(20, 40), WRIST: _frame(10, 20), "observation.state": np.zeros(6)}
    out = prepare_policy_images(
        obs,
        declared=frozenset({TABLE, WRIST, "observation.state"}),
        preprocessing=SPEC,
        expected_shapes={TABLE: (10, 10, 3), WRIST: (10, 20, 3)},
    )
    assert out[TABLE].shape == (10, 10, 3) and out[TABLE].min() == 200  # kept right half
    assert out[WRIST].shape == (10, 20, 3)


def test_missing_declared_camera_fails_closed():
    with pytest.raises(ImageInputError, match="needs camera inputs"):
        prepare_policy_images(
            {"observation.images.realsense": _frame(20, 40)},
            declared=frozenset({TABLE}),
            preprocessing=None,
            expected_shapes=None,
        )


def test_wrong_live_resolution_or_untransformed_shape_fails_closed():
    with pytest.raises(ImageInputError, match="recorded resolution"):
        prepare_policy_images(
            {TABLE: _frame(30, 40)}, declared=None, preprocessing=SPEC, expected_shapes=None
        )
    # A checkpoint trained on cropped frames refuses a full frame with no preprocessing.
    with pytest.raises(ImageInputError, match="trained on"):
        prepare_policy_images(
            {TABLE: _frame(20, 40)},
            declared=frozenset({TABLE}),
            preprocessing=None,
            expected_shapes={TABLE: (10, 10, 3)},
        )


def test_declared_shapes_read_lerobot_chw():
    features = {
        TABLE: SimpleNamespace(shape=(3, 10, 12)),
        WRIST: {"shape": [3, 4, 5]},
        "observation.state": SimpleNamespace(shape=(6,)),
    }
    assert declared_image_shapes(features) == {TABLE: (10, 12, 3), WRIST: (4, 5, 3)}


def test_preprocessing_found_via_run_manifest_or_train_config(tmp_path):
    dataset = tmp_path / "dataset"
    dataset.mkdir()
    (dataset / "so101_export.json").write_text(json.dumps({"image_preprocessing": SPEC}))
    assert export_preprocessing(dataset) == SPEC
    plain = tmp_path / "plain" / "pretrained_model"
    plain.mkdir(parents=True)
    (plain / "train_config.json").write_text(json.dumps({"dataset": {"root": str(dataset)}}))
    assert checkpoint_preprocessing(plain) == SPEC
    assert checkpoint_preprocessing(tmp_path / "plain") is None


def test_runner_observation_applies_parity_before_the_policy():
    class Follower:
        def read_positions(self):
            return {}

    class Policy:
        input_feature_keys = frozenset({"observation.state", TABLE})
        image_preprocessing = SPEC
        input_image_shapes = {TABLE: (10, 10, 3)}

    obs = _build_observation(
        Follower(),
        {"table": _frame(20, 40), "obsbot": _frame(5, 5)},
        policy=Policy(),
        feature_names={"table": "table", "obsbot": "obsbot"},
    )
    assert set(obs) == {"observation.state", TABLE}
    assert obs[TABLE].shape == (10, 10, 3)
    with pytest.raises(ImageInputError, match="needs camera inputs"):
        _build_observation(
            Follower(),
            {"realsense": _frame(20, 40)},
            policy=Policy(),
            feature_names={"realsense": "realsense"},
        )


# ---------------------------------------------------------------- portability


def test_stamp_checkpoint_travels_with_weights_and_missing_dataset_refuses(tmp_path):
    from so101.policy.image_inputs import CHECKPOINT_SIDECAR, stamp_checkpoint

    dataset = tmp_path / "dataset"
    dataset.mkdir()
    (dataset / "so101_export.json").write_text(json.dumps({"image_preprocessing": SPEC}))
    model = tmp_path / "run" / "pretrained_model"
    model.mkdir(parents=True)
    (model / "config.json").write_text("{}")
    (model / "train_config.json").write_text(json.dumps({"dataset": {"root": str(dataset)}}))
    stamp_checkpoint(model, dataset)
    assert (model / CHECKPOINT_SIDECAR).is_file()
    # Copy the weights somewhere the dataset is not: the sidecar still answers.
    moved = tmp_path / "elsewhere"
    import shutil

    shutil.copytree(model, moved)
    shutil.rmtree(dataset)
    assert checkpoint_preprocessing(moved) == SPEC
    # Without the sidecar, a vanished training dataset is refused, not ignored.
    (moved / CHECKPOINT_SIDECAR).unlink()
    with pytest.raises(ImageInputError, match="not available here"):
        checkpoint_preprocessing(moved)


# ---------------------------------------------------------------- mixed-resolution sim


def test_sim_renders_each_role_at_its_recorded_size_end_to_end():
    pytest.importorskip("mujoco")
    from so101.simulation.policy import ActSimulationPolicy
    from so101.simulation.rollout import EpisodeRunner
    from so101.simulation.tasks import make_task

    spec = {
        TABLE: {
            "source_hw": [1080, 1920],
            "roi_pixels": [384, 0, 1920, 1080],
            "resize_wh": [64, 45],
        },
        WRIST: {"source_hw": [720, 1280], "roi_pixels": None, "resize_wh": [64, 36]},
    }

    class Inner:
        input_feature_keys = frozenset({"observation.state", TABLE, WRIST})
        image_preprocessing = spec
        input_image_shapes = {TABLE: (45, 64, 3), WRIST: (36, 64, 3)}

        def __init__(self):
            self.seen = []

        def reset(self):
            pass

        def select_action(self, observation):
            self.seen.append({k: v.shape for k, v in observation.items() if "images" in k})
            return np.asarray(observation["observation.state"], dtype=np.float32)

    rendered = []

    def frames(world, camera, width, height):
        rendered.append((camera, width, height))
        return np.zeros((height, width, 3), dtype=np.uint8)

    inner = Inner()
    policy = ActSimulationPolicy(inner)
    sizes = policy.render_sizes()
    assert sizes == {"front": (1920, 1080), "wrist_cam": (1280, 720)}
    runner = EpisodeRunner(
        make_task("reach"),
        cameras=("front", "wrist_cam"),
        frames=frames,
        camera_sizes=sizes,
    )
    runner.run(policy, 0, max_steps=3)
    assert ("front", 1920, 1080) in rendered and ("wrist_cam", 1280, 720) in rendered
    assert inner.seen[0] == {TABLE: (45, 64, 3), WRIST: (36, 64, 3)}
    # One shared size cannot satisfy both recorded sources: refused, not guessed.
    single = EpisodeRunner(make_task("reach"), cameras=("front", "wrist_cam"), frames=frames)
    with pytest.raises(ImageInputError, match="recorded resolution"):
        single.run(ActSimulationPolicy(Inner()), 0, max_steps=1)


def test_out_of_bounds_crop_and_missing_shape_key_fail_closed():
    bad = {TABLE: {"source_hw": [20, 40], "roi_pixels": [0, 0, 60, 20], "resize_wh": [10, 10]}}
    with pytest.raises(ImageInputError, match="does not fit"):
        prepare_policy_images(
            {TABLE: _frame(20, 40)}, declared=None, preprocessing=bad, expected_shapes=None
        )
    with pytest.raises(ImageInputError, match="needs camera inputs"):
        prepare_policy_images(
            {}, declared=None, preprocessing=None, expected_shapes={WRIST: (10, 10, 3)}
        )


def test_depth_trained_policy_is_refused_until_rollout_supplies_depth():
    depth_key = "observation.images.wrist_depth"
    for preprocessing, declared in (
        ({depth_key: {"kind": "depth", "camera": "d405"}}, None),
        (None, frozenset({TABLE, depth_key})),
    ):
        with pytest.raises(ImageInputError, match="depth inputs"):
            prepare_policy_images(
                {TABLE: _frame(20, 40)},
                declared=declared,
                preprocessing=preprocessing,
                expected_shapes=None,
            )
