import importlib.metadata

from spikesorted.spikesorted import (
    show_error,
    print_step_names,
    run_spikesorted,
    setup_project,
    setup_project_swc,
    show_last_run,
    show_log,
    status,
)

try:
    __version__ = importlib.metadata.version("spikesorted")
except importlib.metadata.PackageNotFoundError:
    # package is not installed
    pass
