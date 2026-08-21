import asyncio
import importlib.util
import json
import math
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest import mock

import numpy as np
from PIL import Image


class DummyRoutes:
    def __init__(self):
        self.paths = []

    def post(self, path):
        self.paths.append(path)
        return lambda handler: handler


node_helpers_stub = types.SimpleNamespace(
    pillow=lambda function, *args, **kwargs: function(*args, **kwargs)
)
torch_stub = types.SimpleNamespace(from_numpy=lambda array: array)


class BuiltInPreviewImage:
    save_images = mock.Mock(
        return_value={
            "ui": {
                "images": [
                    {"filename": "preview.png", "subfolder": "", "type": "temp"}
                ]
            },
            "result": ("preview tensor",),
        }
    )


nodes_stub = types.SimpleNamespace(PreviewImage=BuiltInPreviewImage)
routes = DummyRoutes()
server_stub = types.SimpleNamespace(
    PromptServer=types.SimpleNamespace(
        instance=types.SimpleNamespace(routes=routes)
    )
)

original_modules = {
    name: sys.modules.get(name)
    for name in ("node_helpers", "torch", "server", "nodes")
}
sys.modules["node_helpers"] = node_helpers_stub
sys.modules["torch"] = torch_stub
sys.modules["server"] = server_stub
sys.modules["nodes"] = nodes_stub
package_name = "acgc99_serial_test_nodes"
nodes_path = Path(__file__).parents[1] / "nodes"
package = types.ModuleType(package_name)
package.__path__ = [str(nodes_path)]
sys.modules[package_name] = package
try:
    loader_name = f"{package_name}.load_image_from_folder"
    loader_spec = importlib.util.spec_from_file_location(
        loader_name, nodes_path / "load_image_from_folder.py"
    )
    loader_module = importlib.util.module_from_spec(loader_spec)
    sys.modules[loader_name] = loader_module
    loader_spec.loader.exec_module(loader_module)

    serial_name = f"{package_name}.load_image_serially_from_folder"
    serial_spec = importlib.util.spec_from_file_location(
        serial_name, nodes_path / "load_image_serially_from_folder.py"
    )
    serial = importlib.util.module_from_spec(serial_spec)
    sys.modules[serial_name] = serial
    serial_spec.loader.exec_module(serial)
finally:
    for name, original in original_modules.items():
        if original is None:
            del sys.modules[name]
        else:
            sys.modules[name] = original


class SerialLoaderTests(unittest.TestCase):
    def test_loads_only_the_filename_assigned_to_the_prompt(self):
        with tempfile.TemporaryDirectory() as directory:
            Image.new("RGB", (1, 1), (255, 0, 0)).save(
                Path(directory) / "first.png"
            )
            Image.new("RGB", (1, 1), (0, 255, 0)).save(
                Path(directory) / "second.png"
            )
            files = loader_module.list_image_files(directory)

            with mock.patch.object(
                serial, "load_and_process_images", return_value=["one tensor"]
            ) as process:
                result = serial.LoadImageSeriallyFromFolder().load(
                    directory, "second.png", True
                )

        self.assertEqual(
            result["result"],
            (
                "one tensor",
                "second.png",
                directory,
                files.index("second.png") + 1,
                2,
            ),
        )
        self.assertEqual(result["ui"], {"images": []})
        process.assert_called_once_with(["second.png"], directory)

    def test_rejects_a_filename_outside_the_selected_folder(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaisesRegex(ValueError, "not a supported file"):
                serial.resolve_image(directory, "../outside.png")

    def test_validation_allows_an_unselected_serial_branch(self):
        with tempfile.TemporaryDirectory() as directory:
            result = serial.LoadImageSeriallyFromFolder.VALIDATE_INPUTS(
                directory, ""
            )
        self.assertIs(result, True)

    def test_validation_allows_a_stale_filename_on_an_unselected_branch(self):
        with tempfile.TemporaryDirectory() as directory:
            result = serial.LoadImageSeriallyFromFolder.VALIDATE_INPUTS(
                directory, "no-longer-present.png"
            )
        self.assertIs(result, True)

    def test_normal_queue_returns_placeholder_for_an_eager_inactive_branch(self):
        result = serial.LoadImageSeriallyFromFolder().load(
            "/folder/does/not/need/to/exist", "stale.png", False
        )

        self.assertEqual(result["result"][0].shape, (1, 1, 1, 3))
        self.assertEqual(result["result"][1:], ("", "", 0, 0))
        self.assertEqual(result["ui"], {"images": []})

    def test_show_preview_returns_comfyui_preview_metadata(self):
        with tempfile.TemporaryDirectory() as directory:
            Image.new("RGB", (1, 1)).save(Path(directory) / "sample.png")
            with mock.patch.object(
                serial, "load_and_process_images", return_value=["image tensor"]
            ):
                with mock.patch.object(
                    BuiltInPreviewImage,
                    "save_images",
                    wraps=BuiltInPreviewImage.save_images,
                ) as save_preview:
                    result = serial.LoadImageSeriallyFromFolder().load(
                        directory, "sample.png", True, True
                    )

        self.assertEqual(
            result["ui"]["images"][0],
            {"filename": "preview.png", "subfolder": "", "type": "temp"},
        )
        self.assertEqual(
            result["result"],
            ("image tensor", "sample.png", directory, 1, 1),
        )
        save_preview.assert_called_once_with("image tensor")

    def test_queue_folder_submission_still_requires_an_assigned_image(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaisesRegex(ValueError, "Queue Folder button"):
                serial.LoadImageSeriallyFromFolder().load(directory, "", True)

    def test_image_content_participates_in_cache_invalidation(self):
        with tempfile.TemporaryDirectory() as directory:
            image_path = Path(directory) / "sample.png"
            Image.new("RGB", (1, 1), (0, 0, 0)).save(image_path)
            before = serial.LoadImageSeriallyFromFolder.IS_CHANGED(
                directory, image_path.name, True
            )
            Image.new("RGB", (2, 1), (0, 0, 0)).save(image_path)
            after = serial.LoadImageSeriallyFromFolder.IS_CHANGED(
                directory, image_path.name, True
            )
        self.assertNotEqual(before, after)

    def test_cache_check_accepts_an_unresolved_linked_folder(self):
        result = serial.LoadImageSeriallyFromFolder.IS_CHANGED(
            None, "sample.png", True
        )

        self.assertTrue(math.isnan(result))

    def test_declares_one_image_per_prompt(self):
        node = serial.LoadImageSeriallyFromFolder
        self.assertEqual(
            node.RETURN_TYPES,
            ("IMAGE", "STRING", "STRING", "INT", "INT"),
        )
        self.assertEqual(
            node.RETURN_NAMES,
            ("image", "filename", "foldername", "index", "total"),
        )
        self.assertFalse(hasattr(node, "OUTPUT_IS_LIST"))

    def test_internal_filename_input_has_no_visible_socket(self):
        required = serial.LoadImageSeriallyFromFolder.INPUT_TYPES()["required"]
        filename_options = required["filename"][1]
        submission_options = required["queue_folder_submission"][1]
        preview_options = required["show_preview"][1]
        self.assertTrue(filename_options["socketless"])
        self.assertTrue(submission_options["socketless"])
        self.assertFalse(preview_options["default"])


class SerialListingRouteTests(unittest.IsolatedAsyncioTestCase):
    async def test_route_returns_supported_files_without_loading_them(self):
        with tempfile.TemporaryDirectory() as directory:
            Image.new("RGB", (1, 1)).save(Path(directory) / "sample.PNG")
            (Path(directory) / "notes.txt").write_text("ignored", encoding="utf-8")
            request = types.SimpleNamespace(
                json=mock.AsyncMock(return_value={"folder": directory})
            )

            with mock.patch.object(
                serial, "load_and_process_images"
            ) as process:
                response = await serial.list_serial_images(request)

        self.assertEqual(response.status, 200)
        self.assertEqual(json.loads(response.text), {"files": ["sample.PNG"], "count": 1})
        process.assert_not_called()

    async def test_route_rejects_an_empty_folder(self):
        with tempfile.TemporaryDirectory() as directory:
            request = types.SimpleNamespace(
                json=mock.AsyncMock(return_value={"folder": directory})
            )
            response = await serial.list_serial_images(request)

        self.assertEqual(response.status, 400)
        self.assertIn("No supported images", json.loads(response.text)["error"])


if __name__ == "__main__":
    unittest.main()
