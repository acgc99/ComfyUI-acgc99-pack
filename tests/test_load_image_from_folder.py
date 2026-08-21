import importlib.util
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest import mock

import numpy as np
from PIL import Image


node_helpers_stub = types.SimpleNamespace(
    pillow=lambda function, *args, **kwargs: function(*args, **kwargs)
)
torch_stub = types.SimpleNamespace(from_numpy=lambda array: array)

original_node_helpers = sys.modules.get("node_helpers")
original_torch = sys.modules.get("torch")
sys.modules["node_helpers"] = node_helpers_stub
sys.modules["torch"] = torch_stub
try:
    module_path = Path(__file__).parents[1] / "nodes" / "load_image_from_folder.py"
    spec = importlib.util.spec_from_file_location("load_image_from_folder", module_path)
    load_image_from_folder = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = load_image_from_folder
    spec.loader.exec_module(load_image_from_folder)
finally:
    if original_node_helpers is None:
        del sys.modules["node_helpers"]
    else:
        sys.modules["node_helpers"] = original_node_helpers
    if original_torch is None:
        del sys.modules["torch"]
    else:
        sys.modules["torch"] = original_torch


class ImageProcessingTests(unittest.TestCase):
    def test_rgb_image_becomes_normalized_batched_array(self):
        with tempfile.TemporaryDirectory() as directory:
            image_path = Path(directory) / "sample.png"
            Image.new("RGB", (2, 1), (255, 0, 128)).save(image_path)

            images = load_image_from_folder.load_and_process_images(
                [image_path.name], directory
            )

        self.assertEqual(len(images), 1)
        self.assertEqual(images[0].shape, (1, 1, 2, 3))
        self.assertEqual(images[0].dtype, np.float32)
        np.testing.assert_allclose(images[0][0, 0, 0], [1.0, 0.0, 128 / 255])

    def test_empty_file_list_has_a_clear_error(self):
        with self.assertRaisesRegex(ValueError, "No valid images found in folder"):
            load_image_from_folder.load_and_process_images([], "/unused")


class LoadImageFromFolderTests(unittest.TestCase):
    def test_filters_supported_extensions_without_reordering(self):
        with tempfile.TemporaryDirectory() as directory, mock.patch.object(
            load_image_from_folder.os,
            "listdir",
            return_value=["second.WEBP", "notes.txt", "first.PNG", "animation.gif"],
        ), mock.patch.object(
            load_image_from_folder.os.path,
            "isfile",
            return_value=True,
        ), mock.patch.object(
            load_image_from_folder,
            "load_and_process_images",
            return_value=["loaded images"],
        ) as process:
            result = load_image_from_folder.LoadImageFromFolder().load(directory)

        self.assertEqual(result, (["loaded images"], directory))
        process.assert_called_once_with(["second.WEBP", "first.PNG"], directory)

    def test_accepts_a_folder_outside_comfyui_input(self):
        with tempfile.TemporaryDirectory() as directory, mock.patch.object(
            load_image_from_folder,
            "load_and_process_images",
            return_value=[],
        ) as process:
            load_image_from_folder.LoadImageFromFolder().load(directory)

        process.assert_called_once_with([], directory)

    def test_rejects_a_missing_folder(self):
        with tempfile.TemporaryDirectory() as directory:
            missing = str(Path(directory) / "missing")
            with self.assertRaisesRegex(ValueError, "Folder does not exist"):
                load_image_from_folder.LoadImageFromFolder().load(missing)

    def test_outputs_an_image_list_and_full_folder_path(self):
        node = load_image_from_folder.LoadImageFromFolder
        self.assertEqual(node.RETURN_TYPES, ("IMAGE", "STRING"))
        self.assertEqual(node.RETURN_NAMES, ("images", "foldername"))
        self.assertEqual(node.OUTPUT_IS_LIST, (True, False))
        self.assertEqual(node.CATEGORY, "acgc99")


if __name__ == "__main__":
    unittest.main()
