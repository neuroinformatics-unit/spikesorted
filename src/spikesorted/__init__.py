import importlib.metadata

from spikesorted.spikesorted import (
    show_error,
    print_step_names,
    run_spikesorted,
    show_complete_config,
    show_last_run,
    show_log,
    show_status,
)

try:
    __version__ = importlib.metadata.version("spikesorted")
except importlib.metadata.PackageNotFoundError:
    # package is not installed
    pass
