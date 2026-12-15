"""Run a test (or a whole module) as dev mode: dev_mode.IS_DEV is True while it runs.
Without it, tests run as the released copy does."""

from unittest import mock

import dev_mode

dev_on = mock.patch.object(dev_mode, "IS_DEV", True)
dev_off = mock.patch.object(dev_mode, "IS_DEV", False)
