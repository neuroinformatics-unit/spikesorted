from importlib.metadata import PackageNotFoundError, version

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
    __version__ = version("spikesorted")
except PackageNotFoundError:
    # package is not installed
    pass
