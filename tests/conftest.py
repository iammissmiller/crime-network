"""Tests write notes, watchlist entries and log lines to a throwaway database, never app_data.db."""

import os
import tempfile

os.environ["CNA_DB"] = os.path.join(tempfile.mkdtemp(prefix="cna-test-"), "test.db")
