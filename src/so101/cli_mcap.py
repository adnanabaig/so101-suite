"""Offline MCAP tools: export accepted episodes for training. Never moves the arm."""

from __future__ import annotations

import contextlib
import json
import sys
from pathlib import Path
from typing import Annotated

import typer
from mcap.exceptions import McapError

from .cli_trial import _store
from .data.mcap_export import (
    ExportConfig,
    ExportError,
    export_lerobot,
    parse_resize,
    parse_roi,
)

app = typer.Typer(help="Read finalized MCAP recordings offline. No robot commands are sent.")


@app.callback()
def main() -> None:
    """Offline MCAP export and checks."""


DataDir = Annotated[Path | None, typer.Option(help="Suite data directory for episode annotations.")]
Recordings = Annotated[Path | None, typer.Option(help="Override the recorder's MCAP directory.")]


@app.command("export-lerobot")
def export_lerobot_command(
    output: Annotated[Path, typer.Argument(help="New dataset directory; must not exist.")],
    task: Annotated[
        list[str], typer.Option(help="Exact recorded task label to export (repeatable).")
    ],
    repo_id: Annotated[
        str | None, typer.Option(help="LeRobot repo id (default local/<output name>).")
    ] = None,
    episode: Annotated[
        list[str] | None,
        typer.Option("--episode", help="Export exactly these episode IDs (repeatable)."),
    ] = None,
    roi: Annotated[
        list[str] | None,
        typer.Option(
            "--roi",
            help="camera=left,top,right,bottom crop in frame fractions, e.g. "
            "realsense=0.2,0,1,1 drops the leftmost 20%% (repeatable).",
        ),
    ] = None,
    resize: Annotated[
        list[str] | None,
        typer.Option(
            "--resize",
            help="camera=WIDTHxHEIGHT after any ROI, e.g. realsense=640x450 (repeatable).",
        ),
    ] = None,
    max_skew_ms: float = 50.0,
    max_control_gap_ms: float = 100.0,
    max_preroll_s: float = 3.0,
    max_postroll_s: float = 0.5,
    dry_run: Annotated[
        bool, typer.Option(help="Check and report the episodes without writing anything.")
    ] = False,
    include_depth: Annotated[
        bool,
        typer.Option(
            help="Add <role>_depth keys (norm_rgb3) from recorded aligned depth; "
            "every episode must have it."
        ),
    ] = False,
    labels: Annotated[
        str,
        typer.Option(
            help="Whose review selects episodes: 'any' (the operator's, else the automatic "
            "reviewer's) or 'human' (the operator's only)."
        ),
    ] = "any",
    fps: Annotated[
        int | None, typer.Option(min=1, max=240, help="Dataset FPS. Must divide each source rate.")
    ] = None,
    data_dir: DataDir = None,
    recordings: Recordings = None,
) -> None:
    """Export saved, accepted episodes to a LeRobot v3 dataset."""
    try:
        rois = dict(parse_roi(item) for item in roi or [])
        if len(rois) != len(roi or []):
            raise ExportError("give at most one ROI per camera")
        sizes = dict(parse_resize(item) for item in resize or [])
        if len(sizes) != len(resize or []):
            raise ExportError("give at most one resize per camera")
        config = ExportConfig(
            task=task,
            max_skew_ms=max_skew_ms,
            max_control_gap_ms=max_control_gap_ms,
            max_preroll_s=max_preroll_s,
            max_postroll_s=max_postroll_s,
            rois=rois,
            resize=sizes,
            include_depth=include_depth,
            labels=labels,
            fps=fps,
        )
        # LeRobot and its encoders log to stdout; keep stdout for the JSON report.
        with contextlib.redirect_stdout(sys.stderr):
            result = export_lerobot(
                _store(data_dir, recordings),
                config,
                output,
                repo_id=repo_id or f"local/{output.name}",
                episode_ids=episode or None,
                dry_run=dry_run,
            )
    except (OSError, ValueError, McapError, ImportError, RuntimeError) as error:
        typer.echo(f"Export did not run: {error}", err=True)
        raise typer.Exit(1) from error
    typer.echo(json.dumps(result.report, indent=2, sort_keys=True))
    if result.report["result"] == "rejected":
        typer.echo("Export refused: fix or exclude the rejected episodes.", err=True)
        raise typer.Exit(1)


@app.command("stamp-checkpoint")
def stamp_checkpoint_command(
    checkpoint: Annotated[Path, typer.Argument(help="LeRobot pretrained_model directory.")],
    dataset: Annotated[Path, typer.Option(help="The so101 export the checkpoint trained on.")],
) -> None:
    """Record the export's camera crop/resize beside the weights (portable parity)."""
    from .policy.image_inputs import ImageInputError, stamp_checkpoint

    try:
        path = stamp_checkpoint(checkpoint, dataset)
    except (OSError, ValueError, ImageInputError) as error:
        typer.echo(f"Checkpoint not stamped: {error}", err=True)
        raise typer.Exit(1) from error
    typer.echo(str(path))
