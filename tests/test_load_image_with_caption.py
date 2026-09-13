import importlib.util
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest import mock

import numpy as np
from PIL import Image


class DummyRoutes:
    def post(self, _path):
        return lambda handler: handler


class BuiltInLoadImage:
    input_types = {
        "required": {
            "image": (["sample.png"], {"image_upload": True}),
        }
    }

    @classmethod
    def INPUT_TYPES(cls):  # pylint: disable=invalid-name
        return cls.input_types

    def load_image(self, image):
        return (f"image:{image}", f"mask:{image}")

    @classmethod
    def IS_CHANGED(cls, image):  # pylint: disable=invalid-name
        return f"hash:{image}"

    @classmethod
    def VALIDATE_INPUTS(cls, image):  # pylint: disable=invalid-name
        return image == "sample.png"


class BuiltInPreviewImage:
    save_images = mock.Mock(
        return_value={
            "ui": {
                "images": [
                    {"filename": "preview.png", "subfolder": "", "type": "temp"}
                ]
            }
        }
    )


node_helpers_stub = types.SimpleNamespace(
    pillow=lambda function, *args, **kwargs: function(*args, **kwargs)
)
torch_stub = types.SimpleNamespace(from_numpy=lambda array: array)
nodes_stub = types.SimpleNamespace(
    LoadImage=BuiltInLoadImage,
    PreviewImage=BuiltInPreviewImage,
)
server_stub = types.SimpleNamespace(
    PromptServer=types.SimpleNamespace(
        instance=types.SimpleNamespace(routes=DummyRoutes())
    )
)
folder_paths_stub = types.SimpleNamespace(
    get_annotated_filepath=lambda image: str(Path("/input") / image)
)

original_modules = {
    name: sys.modules.get(name)
    for name in ("folder_paths", "node_helpers", "nodes", "server", "torch")
}
sys.modules["folder_paths"] = folder_paths_stub
sys.modules["node_helpers"] = node_helpers_stub
sys.modules["nodes"] = nodes_stub
sys.modules["server"] = server_stub
sys.modules["torch"] = torch_stub

package_name = "acgc99_caption_test_nodes"
nodes_path = Path(__file__).parents[1] / "nodes"
package = types.ModuleType(package_name)
package.__path__ = [str(nodes_path)]
sys.modules[package_name] = package


def load_package_module(short_name):
    full_name = f"{package_name}.{short_name}"
    spec = importlib.util.spec_from_file_location(
        full_name,
        nodes_path / f"{short_name}.py",
    )
    module = importlib.util.module_from_spec(spec)
    sys.modules[full_name] = module
    spec.loader.exec_module(module)
    return module


try:
    folder_module = load_package_module("load_image_from_folder")
    serial_module = load_package_module("load_image_serially_from_folder")
    filename_module = load_package_module("load_image_with_filename")
    caption_module = load_package_module("load_image_with_caption")
    package_spec = importlib.util.spec_from_file_location(
        package_name,
        nodes_path / "__init__.py",
        submodule_search_locations=[str(nodes_path)],
    )
    package.__spec__ = package_spec
    package_spec.loader.exec_module(package)
finally:
    for name, original in original_modules.items():
        if original is None:
            del sys.modules[name]
        else:
            sys.modules[name] = original


class CaptionHelperTests(unittest.TestCase):
    def test_replaces_only_final_extension_with_lowercase_txt(self):
        self.assertEqual(
            caption_module.caption_path_for_image("/images/photo.v2.PNG"),
            "/images/photo.v2.txt",
        )

    def test_loads_utf8_and_strips_surrounding_whitespace(self):
        with tempfile.TemporaryDirectory() as directory:
            image_path = Path(directory) / "sample.png"
            (Path(directory) / "sample.txt").write_text(
                "  café caption\n",
                encoding="utf-8",
            )
            result = caption_module.load_caption(str(image_path))

        self.assertEqual(result, "café caption")

    def test_missing_caption_returns_empty_string(self):
        with tempfile.TemporaryDirectory() as directory:
            result = caption_module.load_caption(
                str(Path(directory) / "sample.png")
            )

        self.assertEqual(result, "")

    def test_invalid_utf8_is_not_hidden_as_a_missing_caption(self):
        with tempfile.TemporaryDirectory() as directory:
            image_path = Path(directory) / "sample.png"
            (Path(directory) / "sample.txt").write_bytes(b"\xff")

            with self.assertRaises(UnicodeDecodeError):
                caption_module.load_caption(str(image_path))


class RegistrationTests(unittest.TestCase):
    def test_original_node_ids_register_caption_aware_implementations(self):
        expected = {
            "acgc99_LoadImageWithFilename": (
                caption_module.LoadImageWithFilenameAndCaption,
                "Load Image",
            ),
            "acgc99_LoadImageFromFolder": (
                caption_module.LoadImageFromFolderWithCaptions,
                "Load Image (from Folder)",
            ),
            "acgc99_LoadImageSeriallyFromFolder": (
                caption_module.LoadImageSeriallyFromFolderWithCaption,
                "Load Image Serially (from Folder)",
            ),
        }

        for node_id, (node_class, display_name) in expected.items():
            self.assertIs(package.NODE_CLASS_MAPPINGS[node_id], node_class)
            self.assertEqual(
                package.NODE_DISPLAY_NAME_MAPPINGS[node_id],
                display_name,
            )

    def test_caption_specific_node_ids_are_not_registered(self):
        removed_ids = {
            "acgc99_LoadImageWithFilenameAndCaption",
            "acgc99_LoadImageFromFolderWithCaptions",
            "acgc99_LoadImageSeriallyFromFolderWithCaption",
        }

        self.assertTrue(removed_ids.isdisjoint(package.NODE_CLASS_MAPPINGS))
        self.assertTrue(removed_ids.isdisjoint(package.NODE_DISPLAY_NAME_MAPPINGS))


class FilenameCaptionLoaderTests(unittest.TestCase):
    def test_preserves_picker_validation_and_appends_caption(self):
        node_class = caption_module.LoadImageWithFilenameAndCaption
        self.assertIs(node_class.INPUT_TYPES(), BuiltInLoadImage.input_types)
        self.assertTrue(node_class.VALIDATE_INPUTS("sample.png"))

        with tempfile.TemporaryDirectory() as directory, mock.patch.object(
            caption_module.folder_paths,
            "get_annotated_filepath",
            return_value=str(Path(directory) / "sample.png"),
        ):
            (Path(directory) / "sample.txt").write_text(
                " selected caption ", encoding="utf-8"
            )
            result = node_class().load_image_with_filename_and_caption("sample.png")

        self.assertEqual(
            result,
            (
                "image:sample.png",
                "mask:sample.png",
                "sample.png",
                directory,
                "selected caption",
            ),
        )

    def test_declares_original_outputs_then_caption(self):
        node = caption_module.LoadImageWithFilenameAndCaption
        self.assertEqual(
            node.RETURN_TYPES,
            ("IMAGE", "MASK", "STRING", "STRING", "STRING"),
        )
        self.assertEqual(
            node.RETURN_NAMES,
            ("image", "mask", "filename", "foldername", "caption"),
        )

    def test_caption_creation_invalidates_cache(self):
        with tempfile.TemporaryDirectory() as directory, mock.patch.object(
            caption_module.folder_paths,
            "get_annotated_filepath",
            return_value=str(Path(directory) / "sample.png"),
        ):
            before = caption_module.LoadImageWithFilenameAndCaption.IS_CHANGED(
                "sample.png"
            )
            (Path(directory) / "sample.txt").write_text("caption", encoding="utf-8")
            after = caption_module.LoadImageWithFilenameAndCaption.IS_CHANGED(
                "sample.png"
            )

        self.assertNotEqual(before, after)


class FolderCaptionLoaderTests(unittest.TestCase):
    def test_returns_captions_aligned_with_images(self):
        with tempfile.TemporaryDirectory() as directory:
            Image.new("RGB", (1, 1)).save(Path(directory) / "first.PNG")
            Image.new("RGB", (1, 1)).save(Path(directory) / "second.webp")
            (Path(directory) / "first.txt").write_text(
                " first caption ", encoding="utf-8"
            )

            with mock.patch.object(
                caption_module,
                "list_image_files",
                return_value=["first.PNG", "second.webp"],
            ), mock.patch.object(
                caption_module,
                "load_and_process_images",
                return_value=["first image", "second image"],
            ):
                result = caption_module.LoadImageFromFolderWithCaptions().load(
                    directory
                )

        self.assertEqual(
            result,
            (
                ["first image", "second image"],
                directory,
                ["first caption", ""],
            ),
        )

    def test_declares_image_and_caption_lists(self):
        node = caption_module.LoadImageFromFolderWithCaptions
        self.assertEqual(node.RETURN_TYPES, ("IMAGE", "STRING", "STRING"))
        self.assertEqual(node.RETURN_NAMES, ("images", "foldername", "captions"))
        self.assertEqual(node.OUTPUT_IS_LIST, (True, False, True))

    def test_caption_edit_invalidates_folder_cache(self):
        with tempfile.TemporaryDirectory() as directory:
            Image.new("RGB", (1, 1)).save(Path(directory) / "sample.png")
            caption_path = Path(directory) / "sample.txt"
            caption_path.write_text("one", encoding="utf-8")
            before = caption_module.LoadImageFromFolderWithCaptions.IS_CHANGED(
                directory
            )
            caption_path.write_text("a longer caption", encoding="utf-8")
            after = caption_module.LoadImageFromFolderWithCaptions.IS_CHANGED(
                directory
            )

        self.assertNotEqual(before, after)


class SerialCaptionLoaderTests(unittest.TestCase):
    def test_appends_current_caption_and_preserves_preview(self):
        with tempfile.TemporaryDirectory() as directory:
            Image.new("RGB", (1, 1)).save(Path(directory) / "sample.png")
            (Path(directory) / "sample.txt").write_text(
                "serial caption", encoding="utf-8"
            )
            with mock.patch.object(
                serial_module,
                "load_and_process_images",
                return_value=["image tensor"],
            ):
                result = (
                    caption_module.LoadImageSeriallyFromFolderWithCaption().load(
                        directory,
                        "sample.png",
                        True,
                        True,
                    )
                )

        self.assertEqual(
            result["result"],
            ("image tensor", "sample.png", directory, 1, 1, "serial caption"),
        )
        self.assertEqual(result["ui"]["images"][0]["filename"], "preview.png")

    def test_inactive_branch_appends_empty_caption(self):
        result = caption_module.LoadImageSeriallyFromFolderWithCaption().load(
            "/unused", "stale.png", False
        )

        self.assertEqual(result["result"][0].shape, (1, 1, 1, 3))
        self.assertEqual(result["result"][1:], ("", "", 0, 0, ""))

    def test_declares_original_outputs_then_caption(self):
        node = caption_module.LoadImageSeriallyFromFolderWithCaption
        self.assertEqual(
            node.RETURN_TYPES,
            ("IMAGE", "STRING", "STRING", "INT", "INT", "STRING"),
        )
        self.assertEqual(
            node.RETURN_NAMES,
            ("image", "filename", "foldername", "index", "total", "caption"),
        )
        self.assertFalse(hasattr(node, "OUTPUT_IS_LIST"))

    def test_caption_deletion_invalidates_serial_cache(self):
        with tempfile.TemporaryDirectory() as directory:
            Image.new("RGB", (1, 1)).save(Path(directory) / "sample.png")
            caption_path = Path(directory) / "sample.txt"
            caption_path.write_text("caption", encoding="utf-8")
            before = (
                caption_module.LoadImageSeriallyFromFolderWithCaption.IS_CHANGED(
                    directory, "sample.png", True
                )
            )
            caption_path.unlink()
            after = (
                caption_module.LoadImageSeriallyFromFolderWithCaption.IS_CHANGED(
                    directory, "sample.png", True
                )
            )

        self.assertNotEqual(before, after)


if __name__ == "__main__":
    unittest.main()
