"""Caption-aware alternatives to this package's image-loading nodes."""

import hashlib
import os

import folder_paths

from .load_image_from_folder import (
    LoadImageFromFolder,
    list_image_files,
    load_and_process_images,
    resolve_directory,
)
from .load_image_serially_from_folder import (
    LoadImageSeriallyFromFolder,
    resolve_image,
)
from .load_image_with_filename import LoadImageWithFilename


def caption_path_for_image(image_path):
    """Return the lowercase .txt sidecar path for an image path."""
    return os.path.splitext(image_path)[0] + ".txt"


def load_caption(image_path):
    """Load and trim an image's UTF-8 caption, or return empty if absent."""
    caption_path = caption_path_for_image(image_path)
    try:
        with open(caption_path, "r", encoding="utf-8") as caption_file:
            return caption_file.read().strip()
    except FileNotFoundError:
        return ""


def path_metadata(path):
    """Return cache-relevant metadata for a path, including missing state."""
    try:
        stat = os.stat(path)
    except FileNotFoundError:
        return "missing"
    return f"{stat.st_mtime_ns}:{stat.st_size}"


def caption_metadata(image_path):
    """Return cache-relevant metadata for an image's caption sidecar."""
    return path_metadata(caption_path_for_image(image_path))


class LoadImageWithFilenameAndCaption(LoadImageWithFilename):
    """Load a ComfyUI input image together with its optional caption."""

    RETURN_TYPES = ("IMAGE", "MASK", "STRING", "STRING", "STRING")
    RETURN_NAMES = ("image", "mask", "filename", "foldername", "caption")
    FUNCTION = "load_image_with_filename_and_caption"
    DESCRIPTION = (
        "Behaves like ComfyUI's built-in Load Image node and additionally "
        "returns the filename, folder path, and contents of a same-named .txt "
        "caption file. A missing caption returns an empty string."
    )

    def load_image_with_filename_and_caption(self, image):
        """Load the original outputs and append the image's caption."""
        result = super().load_image_with_filename(image)
        image_path = folder_paths.get_annotated_filepath(image)
        return (*result, load_caption(image_path))

    @classmethod
    def IS_CHANGED(cls, image):  # pylint: disable=invalid-name
        image_state = super().IS_CHANGED(image)
        image_path = folder_paths.get_annotated_filepath(image)
        return f"{image_state}:{caption_metadata(image_path)}"


class LoadImageFromFolderWithCaptions(LoadImageFromFolder):
    """Load lists of host-folder images and their aligned captions."""

    RETURN_TYPES = ("IMAGE", "STRING", "STRING")
    RETURN_NAMES = ("images", "foldername", "captions")
    OUTPUT_IS_LIST = (True, False, True)
    DESCRIPTION = (
        "Load images from any host folder together with an aligned list of "
        "same-named .txt captions. Missing captions are empty strings."
    )

    def load(self, folder):  # pylint: disable=missing-function-docstring
        directory = resolve_directory(folder)
        image_files = list_image_files(directory)
        images = load_and_process_images(image_files, directory)
        captions = [
            load_caption(os.path.join(directory, filename))
            for filename in image_files
        ]
        return (images, directory, captions)

    @classmethod
    def IS_CHANGED(cls, folder):  # pylint: disable=invalid-name
        del cls
        try:
            directory = resolve_directory(folder)
            state = []
            for filename in list_image_files(directory):
                image_path = os.path.join(directory, filename)
                state.append(
                    (
                        filename,
                        path_metadata(image_path),
                        caption_metadata(image_path),
                    )
                )
            return hashlib.sha256(repr(state).encode("utf-8")).hexdigest()
        except (OSError, TypeError, ValueError):
            return float("nan")


class LoadImageSeriallyFromFolderWithCaption(LoadImageSeriallyFromFolder):
    """Load one queued host-folder image and its optional caption."""

    RETURN_TYPES = ("IMAGE", "STRING", "STRING", "INT", "INT", "STRING")
    RETURN_NAMES = (
        "image",
        "filename",
        "foldername",
        "index",
        "total",
        "caption",
    )
    DESCRIPTION = (
        "Queue one workflow execution per image in a host folder and return "
        "the current image's same-named .txt caption. A missing caption "
        "returns an empty string."
    )

    def load(
        self,
        folder,
        filename,
        queue_folder_submission=False,
        show_preview=False,
    ):  # pylint: disable=missing-function-docstring
        output = super().load(
            folder,
            filename,
            queue_folder_submission,
            show_preview,
        )
        caption = ""
        if queue_folder_submission:
            image_path = os.path.join(output["result"][2], output["result"][1])
            caption = load_caption(image_path)
        return {**output, "result": (*output["result"], caption)}

    @classmethod
    def IS_CHANGED(
        cls,
        folder,
        filename,
        queue_folder_submission=False,
        show_preview=False,
    ):  # pylint: disable=invalid-name
        image_state = super().IS_CHANGED(
            folder,
            filename,
            queue_folder_submission,
            show_preview,
        )
        if not queue_folder_submission:
            return image_state
        if not isinstance(folder, str) or not isinstance(filename, str):
            return float("nan")

        try:
            directory = resolve_directory(folder)
            image_path = resolve_image(directory, filename)
            return f"{image_state}:{caption_metadata(image_path)}"
        except (OSError, ValueError):
            return float("nan")
