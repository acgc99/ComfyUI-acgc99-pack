"""A ComfyUI node for loading images from any host folder."""

import os

import node_helpers
import numpy as np
import torch
from PIL import Image


VALID_EXTENSIONS = (".png", ".jpg", ".jpeg", ".webp")


def resolve_directory(folder):
    """Resolve and validate an arbitrary folder on the ComfyUI host."""
    directory = os.path.abspath(os.path.expanduser(folder))
    if not os.path.isdir(directory):
        raise ValueError(f"Folder does not exist: {directory}")
    return directory


def list_image_files(directory):
    """Return supported image filenames in the host filesystem's order."""
    return [
        filename
        for filename in os.listdir(directory)
        if filename.lower().endswith(VALID_EXTENSIONS)
        and os.path.isfile(os.path.join(directory, filename))
    ]


def load_and_process_images(image_files, directory):
    """Load image files as individual ComfyUI RGB image tensors."""
    if not image_files:
        raise ValueError("No valid images found in folder")

    output_images = []
    for filename in image_files:
        image_path = os.path.join(directory, filename)
        image = node_helpers.pillow(Image.open, image_path)

        if image.mode == "I":
            image = image.point(lambda value: value * (1 / 255))

        image = image.convert("RGB")
        image_array = np.array(image).astype(np.float32) / 255.0
        image_tensor = torch.from_numpy(image_array)[None,]
        output_images.append(image_tensor)

    return output_images


class LoadImageFromFolder:
    """Load a list of images from any folder on the ComfyUI host."""

    @classmethod
    def INPUT_TYPES(cls):  # pylint: disable=invalid-name,missing-function-docstring
        return {"required": {"folder": ("STRING", {"default": ""})}}

    RETURN_TYPES = ("IMAGE", "STRING")
    RETURN_NAMES = ("images", "foldername")
    OUTPUT_IS_LIST = (True, False)
    FUNCTION = "load"
    CATEGORY = "acgc99"
    DESCRIPTION = (
        "Load images from any folder on the ComfyUI host and return them as a "
        "list, together with the folder's full path. Supported formats: PNG, "
        "JPG, JPEG, and WEBP."
    )

    def load(self, folder):  # pylint: disable=missing-function-docstring
        directory = resolve_directory(folder)
        image_files = list_image_files(directory)
        return (load_and_process_images(image_files, directory), directory)
