from __future__ import annotations

import os
import tempfile
import unittest

from cb_exec_bot.edge_lab.security import RateLimiter, manual_action_allowed, record_manual_action


class DummyHeaders(dict):
    def get(self, key, default=None):  # type: ignore[override]
        return super().get(key, default)


class SecurityControlTests(unittest.TestCase):
    def tearDown(self) -> None:
        os.environ.pop("CB_EXEC_READ_ONLY", None)
        os.environ.pop("CB_EXEC_CSRF_TOKEN", None)

    def test_read_only_mode_blocks_manual_actions(self) -> None:
        os.environ["CB_EXEC_READ_ONLY"] = "1"
        allowed, reason = manual_action_allowed("manual_close", DummyHeaders(), {})
        self.assertFalse(allowed)
        self.assertEqual(reason, "read_only_mode")

    def test_csrf_token_required_for_dangerous_browser_post(self) -> None:
        os.environ["CB_EXEC_CSRF_TOKEN"] = "token"
        allowed, reason = manual_action_allowed("resume_trading", DummyHeaders(), {})
        self.assertFalse(allowed)
        self.assertEqual(reason, "csrf_token_required")
        allowed, _ = manual_action_allowed("resume_trading", DummyHeaders({"X-CSRF-Token": "token"}), {})
        self.assertTrue(allowed)

    def test_manual_action_writes_audit_event(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = record_manual_action(tmp, {"action": "manual_close", "result_ok": True})
            self.assertTrue(path.exists())
            self.assertIn("manual_close", path.read_text(encoding="utf-8"))

    def test_rate_limiter_blocks_after_limit(self) -> None:
        limiter = RateLimiter(max_requests=1, window_seconds=60)
        self.assertTrue(limiter.allow("local"))
        self.assertFalse(limiter.allow("local"))


if __name__ == "__main__":
    unittest.main()
