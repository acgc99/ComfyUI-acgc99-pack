import asyncio
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import types
import unittest
from unittest import mock


class DummyRoutes:
    def post(self, _path):
        return lambda handler: handler


class DummyResponse:
    def __init__(self, payload, status=200):
        self.text = json.dumps(payload)
        self.status = status


try:
    import aiohttp  # noqa: F401
except ImportError:
    sys.modules["aiohttp"] = types.SimpleNamespace(
        web=types.SimpleNamespace(json_response=DummyResponse)
    )


server_stub = types.SimpleNamespace(
    PromptServer=types.SimpleNamespace(
        instance=types.SimpleNamespace(routes=DummyRoutes())
    )
)
original_server = sys.modules.get("server")
sys.modules["server"] = server_stub
try:
    module_path = Path(__file__).parents[1] / "nodes" / "folder_selection.py"
    spec = importlib.util.spec_from_file_location("folder_selection", module_path)
    folder_selection = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = folder_selection
    spec.loader.exec_module(folder_selection)
finally:
    if original_server is None:
        del sys.modules["server"]
    else:
        sys.modules["server"] = original_server


class ProviderTests(unittest.TestCase):
    @staticmethod
    def which(name):
        return os.path.join("/usr/bin", name)

    def test_kde_prefers_kdialog(self):
        providers = folder_selection.available_providers(
            "Linux",
            {"XDG_CURRENT_DESKTOP": "KDE", "DESKTOP_SESSION": "plasma"},
            self.which,
        )
        self.assertEqual(
            providers,
            [("kdialog", "/usr/bin/kdialog"), ("zenity", "/usr/bin/zenity")],
        )

    def test_other_linux_desktops_prefer_zenity(self):
        providers = folder_selection.available_providers(
            "Linux", {"XDG_CURRENT_DESKTOP": "GNOME"}, self.which
        )
        self.assertEqual(
            providers,
            [("zenity", "/usr/bin/zenity"), ("kdialog", "/usr/bin/kdialog")],
        )

    def test_macos_and_windows_use_native_commands(self):
        mac = folder_selection.available_providers("Darwin", {}, self.which)

        def windows_which(name):
            return "C:\\Windows\\powershell.exe" if name == "powershell.exe" else None

        windows = folder_selection.available_providers("Windows", {}, windows_which)
        self.assertEqual(mac, [("osascript", "/usr/bin/osascript")])
        self.assertEqual(windows, [("powershell", "C:\\Windows\\powershell.exe")])

    def test_paths_are_passed_as_single_arguments(self):
        path = "/tmp/folder with spaces/á"
        command = folder_selection.command_for_provider("kdialog", "/usr/bin/kdialog", path)
        self.assertEqual(command[2], path)

    def test_no_provider_means_no_tkinter_fallback(self):
        providers = folder_selection.available_providers(
            "Linux", {}, lambda _name: None
        )
        self.assertEqual(providers, [])


class PickerFlowTests(unittest.TestCase):
    def test_invalid_initial_folder_falls_back_to_home(self):
        with tempfile.TemporaryDirectory() as home:
            def expanduser(path):
                return home if path == "~" else path

            with mock.patch.object(
                folder_selection.os.path, "expanduser", side_effect=expanduser
            ):
                result = folder_selection.initial_folder("/missing/folder-selection")
        self.assertEqual(result, home)

    def test_provider_error_falls_through(self):
        with tempfile.TemporaryDirectory() as selected, mock.patch.object(
            folder_selection,
            "available_providers",
            return_value=[("kdialog", "/kdialog"), ("zenity", "/zenity")],
        ), mock.patch.object(
            folder_selection,
            "run_provider",
            side_effect=[
                folder_selection.PickerResult("error", provider="kdialog", error="failed"),
                folder_selection.PickerResult("selected", selected, "zenity"),
            ],
        ) as run:
            result = folder_selection.pick_folder(selected)

        self.assertEqual(result.status, "selected")
        self.assertEqual(result.provider, "zenity")
        self.assertEqual(run.call_count, 2)

    def test_cancel_does_not_try_another_provider(self):
        with tempfile.TemporaryDirectory() as current, mock.patch.object(
            folder_selection,
            "available_providers",
            return_value=[("kdialog", "/kdialog"), ("zenity", "/zenity")],
        ), mock.patch.object(
            folder_selection,
            "run_provider",
            return_value=folder_selection.PickerResult("cancelled", provider="kdialog"),
        ) as run:
            result = folder_selection.pick_folder(current)

        self.assertEqual(result.status, "cancelled")
        run.assert_called_once()

    def test_missing_selected_folder_is_rejected(self):
        with tempfile.TemporaryDirectory() as current, mock.patch.object(
            folder_selection,
            "available_providers",
            return_value=[("zenity", "/zenity")],
        ), mock.patch.object(
            folder_selection,
            "run_provider",
            return_value=folder_selection.PickerResult(
                "selected", "/missing/selected/folder", "zenity"
            ),
        ):
            result = folder_selection.pick_folder(current)

        self.assertEqual(result.status, "error")
        self.assertIn("does not exist", result.error)

    def test_no_provider_returns_clear_error(self):
        with tempfile.TemporaryDirectory() as current, mock.patch.object(
            folder_selection, "available_providers", return_value=[]
        ):
            result = folder_selection.pick_folder(current)
        self.assertEqual(result.status, "error")
        self.assertIn("No supported system folder picker", result.error)

    def test_linux_cancel_exit_code_is_not_an_error(self):
        completed = subprocess.CompletedProcess([], 1, stdout="", stderr="")
        with mock.patch.object(folder_selection.subprocess, "run", return_value=completed):
            result = folder_selection.run_provider("zenity", "/zenity", "/tmp")
        self.assertEqual(result.status, "cancelled")


class SelectFolderNodeTests(unittest.TestCase):
    def test_outputs_the_selected_folder(self):
        with tempfile.TemporaryDirectory() as directory:
            result = folder_selection.SelectFolder().select(directory)

        self.assertEqual(result, (directory,))


class RouteTests(unittest.IsolatedAsyncioTestCase):
    async def test_selected_response_contains_normalized_path(self):
        folder_selection.picker_lock = asyncio.Lock()
        request = types.SimpleNamespace(
            json=mock.AsyncMock(return_value={"current": "/tmp"})
        )
        selected = folder_selection.PickerResult("selected", "/tmp/chosen", "zenity")
        with mock.patch.object(
            folder_selection.asyncio,
            "to_thread",
            new=mock.AsyncMock(return_value=selected),
        ):
            response = await folder_selection.select_folder(request)

        self.assertEqual(
            json.loads(response.text),
            {"status": "selected", "path": "/tmp/chosen", "provider": "zenity"},
        )


if __name__ == "__main__":
    unittest.main()
