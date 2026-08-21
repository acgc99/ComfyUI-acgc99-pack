import importlib.util
from pathlib import Path
import sys
import types
import unittest
from unittest import mock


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
        return ("image tensor", "mask tensor")

    @classmethod
    def IS_CHANGED(cls, image):  # pylint: disable=invalid-name
        return f"hash:{image}"

    @classmethod
    def VALIDATE_INPUTS(cls, image):  # pylint: disable=invalid-name
        return image == "sample.png"


nodes_stub = types.SimpleNamespace(LoadImage=BuiltInLoadImage)
folder_paths_stub = types.SimpleNamespace(
    get_annotated_filepath=lambda image: str(Path("/input") / image)
)

original_modules = {
    name: sys.modules.get(name) for name in ("folder_paths", "nodes")
}
sys.modules["folder_paths"] = folder_paths_stub
sys.modules["nodes"] = nodes_stub
try:
    module_path = Path(__file__).parents[1] / "nodes" / "load_image_with_filename.py"
    spec = importlib.util.spec_from_file_location(
        "load_image_with_filename", module_path
    )
    load_image_with_filename = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = load_image_with_filename
    spec.loader.exec_module(load_image_with_filename)
finally:
    for name, original in original_modules.items():
        if original is None:
            del sys.modules[name]
        else:
            sys.modules[name] = original


class LoadImageWithFilenameTests(unittest.TestCase):
    def test_preserves_builtin_input_picker_and_validation(self):
        node = load_image_with_filename.LoadImageWithFilename

        self.assertIs(node.INPUT_TYPES(), BuiltInLoadImage.input_types)
        self.assertEqual(node.IS_CHANGED("sample.png"), "hash:sample.png")
        self.assertTrue(node.VALIDATE_INPUTS("sample.png"))

    def test_appends_resolved_basename_and_folder_to_builtin_outputs(self):
        node = load_image_with_filename.LoadImageWithFilename()

        with mock.patch.object(
            BuiltInLoadImage,
            "load_image",
            return_value=("loaded image", "loaded mask"),
        ) as builtin_load:
            result = node.load_image_with_filename("subfolder/sample.png")

        self.assertEqual(
            result,
            ("loaded image", "loaded mask", "sample.png", "/input/subfolder"),
        )
        builtin_load.assert_called_once_with("subfolder/sample.png")

    def test_declares_builtin_outputs_plus_filename_and_folder(self):
        node = load_image_with_filename.LoadImageWithFilename

        self.assertEqual(
            node.RETURN_TYPES,
            ("IMAGE", "MASK", "STRING", "STRING"),
        )
        self.assertEqual(
            node.RETURN_NAMES,
            ("image", "mask", "filename", "foldername"),
        )
        self.assertEqual(node.CATEGORY, "acgc99")


if __name__ == "__main__":
    unittest.main()
