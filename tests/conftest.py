"""Isolate tests from application credentials and persistent state."""
import os
import tempfile
import shutil
import atexit

_test_data = tempfile.mkdtemp(prefix="studio-tests-")
os.environ["STUDIO_DATA_DIR"] = _test_data
os.environ["STUDIO_CONFIG_FILE"] = os.path.join(_test_data, "config.json")
os.environ["STUDIO_API_TOKEN"] = "test-suite-token"
# The token login is off by default (the login gateway in front of the app does that job, and the
# backend only listens on localhost). The security tests check the token login, so they switch it on.
os.environ["STUDIO_AUTH_DISABLED"] = "false"
os.environ["STUDIO_SECURE_COOKIES"] = "false"
atexit.register(shutil.rmtree, _test_data, ignore_errors=True)
