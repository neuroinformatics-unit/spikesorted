def test_import_run_spikesorted():
    """Check that the public run_spikesorted function is importable and callable."""
    from spikesorted import run_spikesorted

    assert callable(run_spikesorted)
