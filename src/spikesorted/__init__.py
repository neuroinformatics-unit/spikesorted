from importlib.metadata import PackageNotFoundError, version

from spikesorted.spikesorted import (
    find_error,
    print_step_names,
    run_spikesorted,
    show_log,
    show_status,
)

try:
    __version__ = version("spikesorted")
except PackageNotFoundError:
    # package is not installed
    pass
