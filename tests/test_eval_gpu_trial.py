"""GPU process supervision without subprocesses, CUDA, or hardware."""

import signal
from pathlib import Path
from unittest.mock import Mock

from so101.eval.gpu_trial import GpuTrial, GpuTrialConfig, parse_report


def test_gpu_trial_interrupt_reaps_child_and_keeps_report(tmp_path):
    config = GpuTrialConfig(
        Path("/cuda/python"),
        Path("/suite/client.py"),
        Path("/models/act"),
        "http://127.0.0.1:8000",
        30,
        2,
        n_action_steps=3,
    )
    child = Mock()
    child.poll.return_value = None
    child.kill.side_effect = lambda: setattr(child.poll, "return_value", -9)
    launch = Mock(return_value=child)
    trial = GpuTrial(config, tmp_path, "run", popen=launch, clock=lambda: 1)
    trial.start()
    args, opts = launch.call_args
    assert args[0][:4] == ["/cuda/python", "/suite/client.py", "/models/act", "--execute"]
    assert opts["env"]["SO101_POLICY_DEVICE"] == "cuda"
    assert opts["start_new_session"]
    opts["stdout"].write('CUDA initialized\n{"stop_reason":"completed","steps_sent":8}\n')
    trial.interrupt("stopped", grace_s=0)
    child.send_signal.assert_called_once_with(signal.SIGINT)
    child.kill.assert_called_once()
    child.wait.assert_called_once()
    outcome = trial.outcome()
    assert outcome.report["steps_sent"] == 8
    assert outcome.stop_reason == "stopped" and not outcome.completed
    assert opts["stdout"].closed and opts["stderr"].closed


def test_gpu_trial_outcome_requires_success_exit_and_client_receipt():
    assert parse_report('loaded CUDA\n{\n  "stop_reason": "completed"\n}\n') == {
        "stop_reason": "completed",
    }
    assert parse_report("error\n{incomplete") == {}
