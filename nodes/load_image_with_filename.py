"""ComfyUI's built-in image loader with an additional filename output."""

import os

import folder_paths
from nodes import LoadImage


class LoadImageWithFilename(LoadImage):
    """Load an image and return its basename and containing folder path."""

    RETURN_TYPES = ("IMAGE", "MASK", "STRING", "STRING")
    RETURN_NAMES = ("image", "mask", "filename", "foldername")
    FUNCTION = "load_image_with_filename"
    CATEGORY = "acgc99"
    DESCRIPTION = (
        "Behaves like ComfyUI's built-in Load Image node and additionally "
        "returns the selected file's name and containing folder's full path."
    )

    def load_image_with_filename(self, image):
        """Delegate image processing and append the basename and folder path."""
        output_image, output_mask = super().load_image(image)
        image_path = folder_paths.get_annotated_filepath(image)
        return (
            output_image,
            output_mask,
            os.path.basename(image_path),
            os.path.abspath(os.path.dirname(image_path)),
        )
