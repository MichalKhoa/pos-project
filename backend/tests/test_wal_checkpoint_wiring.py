"""main.py calls run_wal_checkpoint (15-min loop and shutdown); a missing import hid a NameError for weeks."""
import os
import sys
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import database
import main


class WalCheckpointWiringTest(unittest.TestCase):
    def test_main_uses_the_database_checkpoint_function(self):
        self.assertIs(main.run_wal_checkpoint, database.run_wal_checkpoint)

    def test_shutdown_endpoint_checkpoints_the_wal_before_exit(self):
        with patch("routers.system.run_wal_checkpoint") as checkpoint, \
                patch("routers.system.threading.Timer"), \
                patch("services.eet_resend_daemon.resend_pending_offline_sales"):
            res = TestClient(main.app).post("/api/v1/system/shutdown")
        self.assertEqual(res.status_code, 200)
        checkpoint.assert_called_once()


if __name__ == "__main__":
    unittest.main()
