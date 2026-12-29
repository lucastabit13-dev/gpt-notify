import importlib.util
import io
import json
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch


MODULE_PATH = Path(__file__).parents[1] / "plugins" / "gpt-notify" / "hooks" / "notify.py"
SPEC = importlib.util.spec_from_file_location("gpt_notify", MODULE_PATH)
notify = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(notify)


class NotificationMappingTests(unittest.TestCase):
    def test_codex_required_input_keeps_existing_notification(self):
        event = {
            "hook_event_name": "Stop",
            "last_assistant_message": "I need your input before I can continue. Which color?",
        }
        self.assertEqual(
            notify.build_notification(event),
            (
                "Codex needs your input",
                "I need your input before I can continue. Which color?",
                "question",
            ),
        )

    def test_claude_stop_maps_to_same_required_input_behavior(self):
        event = {
            "hook_event_name": "Stop",
            "last_assistant_message": "I need your input before I can continue. Which color?",
        }
        self.assertEqual(
            notify.build_notification(event, "Claude Code"),
            (
                "Claude Code needs your input",
                "I need your input before I can continue. Which color?",
                "question",
            ),
        )

    def test_completion_and_permission_events_stay_silent(self):
        completed = {
            "hook_event_name": "Stop",
            "last_assistant_message": "I completed the task successfully.",
        }
        permission = {"hook_event_name": "PermissionRequest", "tool_name": "Bash"}
        self.assertEqual(notify.build_notification(completed), ("", "", ""))
        self.assertEqual(notify.build_notification(permission), ("", "", ""))

    def test_generic_contract_only_notifies_for_needs_input(self):
        event = {
            "gpt_notify": {
                "event": "needs_input",
                "message": "Choose a color",
                "source": "My host",
            }
        }
        self.assertEqual(
            notify.build_notification(event),
            ("My host needs your input", "Choose a color", "question"),
        )
        self.assertEqual(
            notify.build_notification({"gpt_notify": {"event": "complete", "message": "Done"}}),
            ("", "", ""),
        )
        self.assertEqual(
            notify.build_notification({"hook_event_name": ["Stop"], "last_assistant_message": "Please answer?"}),
            ("", "", ""),
        )

    def test_main_uses_stubbed_transport_for_input_and_skips_completion(self):
        config = json.dumps({"server": "https://ntfy.sh", "topic": "a" * 24})
        input_event = {"gpt_notify": {"event": "needs_input", "message": "Choose a color"}}
        complete_event = {"gpt_notify": {"event": "complete", "message": "Done"}}
        with (
            patch.dict(os.environ, {"GPT_NOTIFY_CONFIG": "unused.json"}),
            patch.object(Path, "read_text", return_value=config),
            patch.object(notify.urllib.request, "urlopen") as sender,
            patch.object(sys, "argv", [str(MODULE_PATH)]),
            patch.object(sys, "stdin", io.StringIO(json.dumps(input_event))),
        ):
            self.assertEqual(notify.main(), 0)
            sender.assert_called_once()
            request = sender.call_args.args[0]
            self.assertIn("Choose a color", request.data.decode("utf-8"))
            sender.reset_mock()
            sys.stdin = io.StringIO(json.dumps(complete_event))
            self.assertEqual(notify.main(), 0)
            sender.assert_not_called()


if __name__ == "__main__":
    unittest.main()
