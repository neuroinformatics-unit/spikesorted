"""Open a session's recording from its path, working out the file format."""

from __future__ import annotations

import pathlib

import probeinterface
import spikeinterface as si
import spikeinterface.core as sic
import spikeinterface.extractors as se

_SPIKEINTERFACE_SUFFIXES = (".json", ".pkl", ".pickle")


def load_recording(
    recording_path: str | pathlib.Path,
    stream_name: str | None = None,
    probe_path: str | pathlib.Path | None = None,
) -> sic.BaseRecording:
    """Open a recording saved by SpikeInterface, SpikeGLX or Open Ephys.

    The format is worked out from the path:

    - SpikeInterface: a ``.json`` or ``.pkl`` dump, or a folder saved with
      ``recording.save()``.
    - SpikeGLX: an ``*.imec<N>.ap.bin`` file, or a folder containing one. The
      AP stream is used.
    - Open Ephys: a folder containing a ``Record Node`` folder or a
      ``structure.oebin`` file. A unique stream ending in ``-AP`` is used by default.
      Other stream names must be supplied explicitly.

    Folders are searched recursively and must contain exactly one recording.
    A saved SpikeInterface folder or an Open Ephys folder containing
    ``structure.oebin`` is treated as one recording.

    Parameters
    ----------
    recording_path
        Path to the recording.
    stream_name
        Explicit stream name, or None to select the AP stream automatically.
        Ignored for saved SpikeInterface recordings.
    probe_path
        A probeinterface ``.json`` or ``.prb`` file to attach to the
        recording, or None to keep the probe the recording was loaded with.

    Returns
    -------
    recording
        The recording, which still reads from the original files.

    Examples
    --------
    >>> recording = load_recording("/data/sub-001/ses-001/ephys/run_g0")
    """
    recording_path = pathlib.Path(recording_path)

    if recording_path.is_dir():
        recording_paths = _find_recording_paths(recording_path)
        if len(recording_paths) != 1:
            raise ValueError(
                f"Expected exactly one recording in {recording_path}, "
                f"but found {len(recording_paths)}: {recording_paths}"
            )
        recording_path = recording_paths[0]

    if _is_spikeinterface_recording(recording_path):
        recording = si.load(recording_path)

    elif _is_spikeglx_recording(recording_path):
        recording = _read_spikeglx(recording_path, stream_name)

    elif _is_openephys_recording(recording_path):
        recording = _read_openephys(recording_path, stream_name)

    else:
        raise ValueError(
            f"Cannot work out the recording format of {recording_path}. Supported "
            "formats are a SpikeInterface .json/.pkl dump or saved folder, a "
            "SpikeGLX *.imec<N>.ap.bin file or folder, and an Open Ephys folder."
        )

    if probe_path is not None:
        _attach_probe(recording, pathlib.Path(probe_path))

    return recording


def _attach_probe(recording: sic.BaseRecording, probe_path: pathlib.Path) -> None:
    """Attach a single probe in place, keeping all recording channels.

    Parameters
    ----------
    recording
        The recording to attach the probe to.
    probe_path
        A ``.prb`` file, or otherwise a probeinterface ``.json`` file.
    """
    # TODO: Test channel mapping and shank grouping with .prb and .json probes.
    if probe_path.suffix == ".prb":
        probegroup = probeinterface.read_prb(probe_path)
    else:
        probegroup = probeinterface.read_probeinterface(probe_path)

    if len(probegroup.probes) != 1:
        raise ValueError(
            f"Expected exactly one probe in {probe_path}, "
            f"but found {len(probegroup.probes)}."
        )

    recording.set_probe(probegroup.probes[0])


def _find_recording_paths(folder_path: pathlib.Path) -> list[pathlib.Path]:
    """Find recording paths without descending into saved recording folders.

    Parameters
    ----------
    folder_path
        The folder to search recursively.

    Returns
    -------
    recording_paths
        Paths to SI metadata, saved SI folders, SpikeGLX AP files, or
        Open Ephys recording folders.
    """
    if (folder_path / "si_folder.json").is_file():
        return [folder_path]

    if (folder_path / "structure.oebin").is_file():
        return [folder_path]

    recording_paths = []
    for file_path in sorted(folder_path.iterdir()):
        if file_path.is_dir():
            recording_paths.extend(_find_recording_paths(file_path))
        elif _is_spikeinterface_recording(file_path) or _is_spikeglx_ap_file(file_path):
            recording_paths.append(file_path)

    return recording_paths


def _is_spikeinterface_recording(recording_path: pathlib.Path) -> bool:
    """Return whether a path is a SpikeInterface dump or saved folder.

    Parameters
    ----------
    recording_path
        Path to the recording.

    Returns
    -------
    is_spikeinterface_recording
        Whether ``spikeinterface.load`` can open the path.
    """
    if recording_path.suffix in _SPIKEINTERFACE_SUFFIXES:
        return True
    return (recording_path / "si_folder.json").is_file()


def _is_spikeglx_recording(recording_path: pathlib.Path) -> bool:
    """Return whether a path is a SpikeGLX AP file or a folder containing one.

    Parameters
    ----------
    recording_path
        Path to the recording.

    Returns
    -------
    is_spikeglx_recording
        Whether the path holds a SpikeGLX ``*.imec<N>.ap.bin`` file.
    """
    if recording_path.is_file():
        return _is_spikeglx_ap_file(recording_path)
    return any(_is_spikeglx_ap_file(path) for path in recording_path.rglob("*.bin"))


def _is_spikeglx_ap_file(file_path: pathlib.Path) -> bool:
    """Return whether a file is a SpikeGLX AP binary, e.g. ``run_g0_t0.imec0.ap.bin``.

    Parameters
    ----------
    file_path
        The file to check.

    Returns
    -------
    is_spikeglx_ap_file
        Whether the file name has an ``imec`` probe and the ``ap`` stream.
    """
    name_parts = file_path.name.split(".")
    return (
        len(name_parts) >= 3
        and name_parts[-1] == "bin"
        and name_parts[-2] == "ap"
        and name_parts[-3].startswith("imec")
    )


def _read_spikeglx(
    recording_path: pathlib.Path, stream_name: str | None = None
) -> sic.BaseRecording:
    """Read the selected stream of a SpikeGLX recording.

    Parameters
    ----------
    recording_path
        A SpikeGLX AP file, or a folder containing the recording.
    stream_name
        Explicit stream name, or None to use the AP stream.

    Returns
    -------
    recording
        The selected stream.
    """
    if stream_name is not None:
        if recording_path.is_file():
            recording_path = recording_path.parent
        stream_names, _ = se.get_neo_streams("spikeglx", recording_path)
        stream_name = _select_recording_stream(
            recording_path, stream_names, ".ap", stream_name
        )
        return se.read_spikeglx(recording_path, stream_name=stream_name)

    if recording_path.is_file():
        # e.g. run_g0_t0.imec0.ap.bin is stream "imec0.ap" of its folder.
        name_parts = recording_path.name.split(".")
        stream_id = f"{name_parts[-3]}.{name_parts[-2]}"
        return se.read_spikeglx(recording_path.parent, stream_id=stream_id)

    _, stream_ids = se.get_neo_streams("spikeglx", recording_path)
    stream_id = _select_recording_stream(recording_path, stream_ids, ".ap")
    return se.read_spikeglx(recording_path, stream_id=stream_id)


def _is_openephys_recording(recording_path: pathlib.Path) -> bool:
    """Return whether a path is an Open Ephys recording folder.

    Parameters
    ----------
    recording_path
        Path to the recording.

    Returns
    -------
    is_openephys_recording
        Whether the folder contains a ``Record Node`` folder or a
        ``structure.oebin`` file.
    """
    if not recording_path.is_dir():
        return False
    if any(recording_path.rglob("structure.oebin")):
        return True
    return any(recording_path.rglob("Record Node*"))


def _read_openephys(
    recording_path: pathlib.Path, stream_name: str | None = None
) -> sic.BaseRecording:
    """Read the selected stream of an Open Ephys recording.

    Parameters
    ----------
    recording_path
        The Open Ephys recording folder.
    stream_name
        Explicit stream name, or None to use a unique stream ending in ``-AP``.

    Returns
    -------
    recording
        The selected stream.
    """
    stream_names, _ = se.get_neo_streams("openephysbinary", recording_path)
    stream_name = _select_recording_stream(
        recording_path, stream_names, "-AP", stream_name
    )
    return se.read_openephys(recording_path, stream_name=stream_name)


def _select_recording_stream(
    recording_path: pathlib.Path,
    stream_names: list[str],
    ap_suffix: str,
    stream_name: str | None = None,
) -> str:
    """Select an explicit stream or the unique stream with the AP suffix.

    Parameters
    ----------
    recording_path
        Path to the recording, for the error message.
    stream_names
        The recording's stream names or IDs.
    ap_suffix
        The ending that marks an AP stream, e.g. ``".ap"`` or ``"-AP"``.
    stream_name
        Explicit stream name, or None to select by suffix.

    Returns
    -------
    stream_name
        The explicit stream when given, otherwise the AP stream.
    """
    if stream_name is not None:
        if stream_name in stream_names:
            return stream_name
        selection_error = f"Stream {stream_name!r} was not found"
    else:
        ap_stream_names = [name for name in stream_names if name.endswith(ap_suffix)]
        if len(ap_stream_names) == 1:
            return ap_stream_names[0]
        selection_error = "Could not automatically select the AP stream"

    raise ValueError(
        f"{selection_error} in {recording_path}. Available streams: {stream_names}. "
        'Select a recording stream with --stream-name "NAME" '
        '(or stream_name="NAME" in run_spikesorted()).'
    )
