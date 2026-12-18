"""Install MATLAB Kilosort revisions for use with SpikeInterface."""

import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import typing
import urllib.request
import zipfile

_KILOSORT_NAMES = {"kilosort2_5": "Kilosort 2.5", "kilosort3": "Kilosort 3"}


def get_sorter_installation_path(
    sorter_name: typing.Literal["kilosort2_5", "kilosort3"],
) -> pathlib.Path:
    """Return the location reserved for SpikeSorted-managed installations."""
    return pathlib.Path.home() / ".spikesorted" / "sorters" / sorter_name


def _find_matlab() -> str:
    """Find MATLAB, trying the cluster module on Linux when needed."""
    matlab = shutil.which("matlab")
    if matlab:
        return matlab

    if sys.platform == "linux" and shutil.which("bash"):
        print("MATLAB not found on PATH. Trying `module load matlab`...", flush=True)
        # A login shell initialises modules but may replace the virtualenv PATH.
        result = subprocess.run(
            [
                "bash",
                "-lc",
                'export PATH="$1"; env -0 && printf "\\0" && '
                "module load matlab >&2 && command -v matlab >/dev/null && env -0",
                "spikesorted",
                os.environ["PATH"],
            ],
            stdout=subprocess.PIPE,
            check=False,
        )
        if result.returncode == 0:
            # Only propagate changes made by the module, not login shell settings.
            before, after = result.stdout.split(b"\0\0", 1)
            original = set(before.split(b"\0"))
            for entry in after.rstrip(b"\0").split(b"\0"):
                if entry not in original:
                    key, value = entry.split(b"=", 1)
                    os.environ[os.fsdecode(key)] = os.fsdecode(value)
            matlab = shutil.which("matlab")
            if matlab:
                return matlab

    raise FileNotFoundError(
        "MATLAB is not installed or is not available on PATH. "
        "If your cluster uses environment modules, check `module avail matlab` "
        "and load the appropriate version before starting SpikeSorted."
    )


def install_kilosort(
    sorter_name: typing.Literal["kilosort2_5", "kilosort3"],
) -> pathlib.Path:
    """Download a pinned commit, build its MEX files, and register its path.

    MATLAB needs a configured CUDA/C++ compiler and the toolboxes required
    by Kilosort. Incomplete installations are retried
    in the same folder. Registration applies to this process and its subprocesses.
    """
    # Latest MouseLand/Kilosort branch commits retrieved on 2026-11-19.
    commits = {
        "kilosort2_5": "f2e570c61b6e920d361bcae6e2350bea03a16506",  # kilosort25
        "kilosort3": "c43f52452e474024a75ffed4152bce1ebede4eed",  # kilosort3
    }
    commit = commits[sorter_name]
    display_name = _KILOSORT_NAMES[sorter_name]

    matlab_command = [_find_matlab()]
    if sys.platform == "win32":
        matlab_command.append("-wait")

    sorter_path = get_sorter_installation_path(sorter_name)
    with tempfile.TemporaryDirectory() as download_folder:
        download_path = pathlib.Path(download_folder)
        archive_path = download_path / "kilosort.zip"
        print(f"Downloading {display_name} (commit {commit[:7]})...", flush=True)
        urllib.request.urlretrieve(
            f"https://github.com/MouseLand/Kilosort/archive/{commit}.zip",
            archive_path,
        )
        print(f"Extracting {display_name}...", flush=True)
        with zipfile.ZipFile(archive_path) as archive:
            archive.extractall(download_path)
        shutil.copytree(
            download_path / f"Kilosort-{commit}",
            sorter_path,
            dirs_exist_ok=True,
        )

    print("Compiling CUDA MEX files using MATLAB...", flush=True)
    subprocess.run(
        [*matlab_command, "-batch", "echo on; mexGPUall; echo off"],
        cwd=sorter_path / "CUDA",
        check=True,
    )
    if not _has_kilosort_mex_files(sorter_name, sorter_path):
        raise FileNotFoundError(f"Kilosort MEX build is incomplete at {sorter_path}.")

    _set_kilosort_path(sorter_name, sorter_path)
    print(f"{display_name} installed successfully.", flush=True)

    return sorter_path


def ensure_kilosort_installed(
    sorter_name: typing.Literal["kilosort2_5", "kilosort3"],
) -> bool:
    """Reuse a built installation or install it, then register it with SI."""
    if _register_kilosort_from_environment(sorter_name):
        return True

    sorter_path = get_sorter_installation_path(sorter_name)
    display_name = _KILOSORT_NAMES[sorter_name]
    has_installation_folder = sorter_path.is_dir()
    if has_installation_folder and _has_kilosort_mex_files(sorter_name, sorter_path):
        print(
            f"Using existing {display_name} installation at {sorter_path}", flush=True
        )
        _set_kilosort_path(sorter_name, sorter_path)
    else:
        print(f"Checking {display_name} installation...", flush=True)
        if has_installation_folder:
            print(
                f"Incomplete {display_name} installation. Retrying at {sorter_path}",
                flush=True,
            )
        else:
            print(f"{display_name} not found. Installing to {sorter_path}", flush=True)
        install_kilosort(sorter_name)
    return True


def ensure_sorter_installed(sorter_name: str) -> None:
    """Check the configured sorter is installed, installing MATLAB Kilosort if not.

    Run by the ``spikesorted`` command before any job starts, on the machine
    the command is launched from. ``kilosort2_5`` and ``kilosort3`` are
    downloaded and built when missing unless their installation path is
    supplied via KILOSORT2_5_PATH or KILOSORT3_PATH. Any other sorter must
    already be installed in the environment.

    Parameters
    ----------
    sorter_name
        Name of the sorter in the config's ``sorting`` section.
    """
    # Defer heavy SI import for functions called from entry points
    import spikeinterface.sorters as ss

    if sorter_name == "kilosort2_5":
        ensure_kilosort_installed("kilosort2_5")
    elif sorter_name == "kilosort3":
        ensure_kilosort_installed("kilosort3")
    elif sorter_name not in ss.installed_sorters():
        raise RuntimeError(
            f"The sorter {sorter_name!r} is not installed. Install it in this "
            "environment before running the pipeline."
        )


def register_installed_kilosort(
    sorter_name: typing.Literal["kilosort2_5", "kilosort3"],
) -> None:
    """Register an already-built Kilosort installation with SpikeInterface.

    Used by the sorting step, which runs in its own process and so registers
    the path itself. It does not install the sorter.

    Parameters
    ----------
    sorter_name
        The MATLAB Kilosort version to register.
    """
    if sys.platform == "linux":
        _find_matlab()
    if _register_kilosort_from_environment(sorter_name):
        return

    sorter_path = get_sorter_installation_path(sorter_name)
    if not (sorter_path.is_dir() and _has_kilosort_mex_files(sorter_name, sorter_path)):
        raise FileNotFoundError(
            f"{sorter_name} is not installed at {sorter_path}. Run the pipeline "
            "with the `spikesorted` command, which installs it before starting."
        )
    _set_kilosort_path(sorter_name, sorter_path)


def _register_kilosort_from_environment(
    sorter_name: typing.Literal["kilosort2_5", "kilosort3"],
) -> bool:
    """Register an explicit installation without attempting to repair it."""
    variable = f"{sorter_name.upper()}_PATH"
    value = os.environ.get(variable)
    if value is None:
        return False

    from spikeinterface.sorters.external import kilosort2_5, kilosort3

    sorter_path = pathlib.Path(value).expanduser().absolute()
    display_name = _KILOSORT_NAMES[sorter_name]
    sorter = kilosort2_5 if sorter_name == "kilosort2_5" else kilosort3
    if (
        not value
        or not sorter.check_if_installed(str(sorter_path))
        or not _has_kilosort_mex_files(sorter_name, sorter_path)
    ):
        raise FileNotFoundError(
            f"{variable}={value!r} does not point to a complete {display_name} "
            f"installation. Set {variable} to the root containing the MATLAB "
            "scripts and compiled MEX files in CUDA/, or unset it to use "
            "automatic installation."
        )

    print(f"Using {display_name} from {variable} at {sorter_path}", flush=True)
    _set_kilosort_path(sorter_name, sorter_path)
    return True


def _has_kilosort_mex_files(sorter_name, sorter_path) -> bool:
    """Check all MEX outputs of the pinned version's CUDA/mexGPUall.m script."""
    mex_extension = {"win32": "mexw64", "linux": "mexa64"}[sys.platform]
    mex_names = [
        "spikedetector3",
        "mexThSpkPC",
        "mexGetSpikes2",
        "mexMPnu8",
        "mexSVDsmall2",
        "mexWtW2",
        "mexFilterPCs",
        "mexClustering2",
        "mexDistances2",
    ]
    if sorter_name == "kilosort3":
        mex_names.append("spikedetector3PC")
    return all(
        (sorter_path / "CUDA" / f"{name}.{mex_extension}").is_file()
        for name in mex_names
    )


def _set_kilosort_path(sorter_name, sorter_path) -> None:
    """Register the installation for this process and its subprocesses."""
    # Defer heavy SI import for functions called from entry points
    import spikeinterface.sorters as ss

    set_sorter_path = {
        "kilosort2_5": ss.Kilosort2_5Sorter.set_kilosort2_5_path,
        "kilosort3": ss.Kilosort3Sorter.set_kilosort3_path,
    }[sorter_name]
    set_sorter_path(sorter_path)
