from importlib.metadata import PackageNotFoundError, version

from spikesorted.spikesorted import run_spikesorted

try:
    __version__ = version("spikesorted")
except PackageNotFoundError:
    # package is not installed
    pass
