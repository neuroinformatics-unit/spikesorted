"""Bad-channel union step: combine one shank's bad channels across sessions."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from spikesorted.steps.bad_channel_detection.bad_channel_detection_step import (
    BadChannelDetectionStep,
)
from spikesorted.steps.bad_channel_detection.utils import save_bad_channel_ids


@dataclass(frozen=True)
class BadChannelUnionStep:
    """Combine one shank's bad channels across sessions.

    Use this when combining sessions (concatenating or unit-matching), which
    needs the same channels in the same order in every session. The step
    checks each shank's ``bad_channel_labels.csv`` before combining the
    bad channels listed in each session's ``bad_channel_ids.csv``.

    Union of bad channel IDs across sessions are saved under
    ``bad-channels-union/shank-<id>/``. A ``sessions.yaml``
    beside the CSV records the contributing session names and date.

    Parameters
    ----------
    session_names
        The sessions whose bad channels are combined.
    shank_id
        ID of the shank to combine.
    output_path
        The subject folder containing each session's bad-channel outputs.

    Examples
    --------
    >>> BadChannelUnionStep(
    ...     session_names=("ses-001", "ses-002"),
    ...     shank_id="0",
    ...     output_path="/derivatives/sub-001",
    ... ).run()
    """

    session_names: tuple[str, ...]
    shank_id: str
    output_path: str | Path

    @classmethod
    def get_input_paths(
        cls,
        output_path: str | Path,
        session_names: tuple[str, ...],
        shank_id: str,
    ) -> list[Path]:
        """Return each session's bad-channel detection CSVs for a shank.

        Parameters
        ----------
        output_path
            The subject folder.
        session_names
            The sessions whose bad channels are combined.
        shank_id
            Shank ID.

        Returns
        -------
        input_paths
            The bad-channel IDs CSV followed by the labels CSV for each session.
        """
        input_paths = []
        for session_name in session_names:
            input_paths.extend(
                BadChannelDetectionStep.get_output_filepaths(
                    output_path, session_name, shank_id
                )
            )

        return input_paths

    @classmethod
    def get_output_filepaths(cls, output_path: str | Path, shank_id: str) -> list[Path]:
        """Return the files holding a shank's bad-channel union.

        Parameters
        ----------
        output_path
            The subject folder.
        shank_id
            Shank ID.

        Returns
        -------
        output_filepaths
            The bad-channel IDs CSV followed by the session metadata YAML.
        """
        union_path = Path(output_path) / "bad-channels-union" / f"shank-{shank_id}"
        return [union_path / "bad_channel_ids.csv", union_path / "sessions.yaml"]

    def perform_checks(self) -> None:
        """Check that channel IDs, order and dtype kinds agree across sessions."""
        reference_channels = None
        for session_name in self.session_names:
            _, labels_path = BadChannelDetectionStep.get_output_filepaths(
                self.output_path, session_name, self.shank_id
            )
            channels = pd.read_csv(
                labels_path,
                usecols=["channel_id", "channel_id_dtype"],
                dtype=str,
                keep_default_na=False,
            )
            channels["channel_id_dtype"] = channels["channel_id_dtype"].map(
                lambda dtype: np.dtype(dtype).kind
            )

            if reference_channels is None:
                reference_channels = channels
                continue

            if not channels["channel_id"].equals(reference_channels["channel_id"]):
                raise ValueError(
                    f"Channel IDs or their order differ between sessions "
                    f"'{self.session_names[0]}' and '{session_name}' for shank "
                    f"'{self.shank_id}'. Check their bad_channel_labels.csv files."
                )
            if not channels["channel_id_dtype"].equals(
                reference_channels["channel_id_dtype"]
            ):
                raise ValueError(
                    f"Incompatible channel ID dtypes between sessions "
                    f"'{self.session_names[0]}' and '{session_name}' for shank "
                    f"'{self.shank_id}'. Check their bad_channel_labels.csv files."
                )

    def run(self) -> None:
        """Check the channels and save the union of bad channel IDs."""
        self.perform_checks()

        bad_channel_ids: dict[str, str] = {}
        for session_name in self.session_names:
            session_bad_channel_ids_path, _ = (
                BadChannelDetectionStep.get_output_filepaths(
                    self.output_path, session_name, self.shank_id
                )
            )
            session_bad_channel_ids = pd.read_csv(
                session_bad_channel_ids_path,
                dtype={"channel_id": str},
                keep_default_na=False,
            )
            bad_channel_ids.update(
                zip(
                    session_bad_channel_ids["channel_id"],
                    session_bad_channel_ids["channel_id_dtype"],
                    strict=False,
                )
            )

        bad_channel_ids_path, sessions_path = self.get_output_filepaths(
            self.output_path, self.shank_id
        )
        union_path = bad_channel_ids_path.parent

        union_path.mkdir(parents=True, exist_ok=True)

        sorted_ids = sorted(bad_channel_ids.items())
        save_bad_channel_ids(
            union_path,
            [channel_id for channel_id, _ in sorted_ids],
            [dtype for _, dtype in sorted_ids],
        )
        with sessions_path.open("w", encoding="utf-8") as file:
            yaml.safe_dump(
                {
                    "sessions": list(self.session_names),
                    "date": date.today().isoformat(),
                },
                file,
                sort_keys=False,
            )
