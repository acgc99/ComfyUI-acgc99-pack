"""ComfyUI's built-in image loader with an additional filename output."""

import os

import folder_paths
from nodes import LoadImage


class LoadImageWithFilename(LoadImage):
    """Load an input image and return its basename alongside image and mask."""

    RETURN_TYPES = ("IMAGE", "MASK", "STRING")
    RETURN_NAMES = ("image", "mask", "filename")
    FUNCTION = "load_image_with_filename"
    CATEGORY = "acgc99"
    DESCRIPTION = (
        "Behaves like ComfyUI's built-in Load Image node and additionally "
        "returns the selected file's name."
    )

    def load_image_with_filename(self, image):
        """Delegate image processing to ComfyUI and append the basename."""
        output_image, output_mask = super().load_image(image)
        image_path = folder_paths.get_annotated_filepath(image)
        return (output_image, output_mask, os.path.basename(image_path))
