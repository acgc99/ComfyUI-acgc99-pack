"""Load one host-folder image per independently queued ComfyUI prompt."""

import os

from aiohttp import web
import numpy as np
import server
import torch
from nodes import PreviewImage

from .load_image_from_folder import (
    list_image_files,
    load_and_process_images,
    resolve_directory,
)


def resolve_image(directory, filename, image_files=None):
    """Resolve a queued filename and ensure it still belongs to the folder."""
    if not filename:
        raise ValueError("No image is queued. Use the Queue Folder button.")

    image_files = list_image_files(directory) if image_files is None else image_files
    if filename not in image_files:
        raise ValueError(f"Image is not a supported file in the folder: {filename}")

    return os.path.join(directory, filename)


def inactive_image():
    """Return a valid placeholder for eager switches that ignore this branch."""
    return torch.from_numpy(np.zeros((1, 1, 1, 3), dtype=np.float32))


class LoadImageSeriallyFromFolder:
    """Load the single image assigned to the current queued prompt."""

    @classmethod
    def INPUT_TYPES(cls):  # pylint: disable=invalid-name,missing-function-docstring
        return {
            "required": {
                "folder": ("STRING", {"default": ""}),
                "filename": (
                    "STRING",
                    {"default": "", "socketless": True},
                ),
                "queue_folder_submission": (
                    "BOOLEAN",
                    {"default": False, "socketless": True},
                ),
                "show_preview": ("BOOLEAN", {"default": False}),
            }
        }

    RETURN_TYPES = ("IMAGE", "STRING", "STRING", "INT", "INT")
    RETURN_NAMES = ("image", "filename", "foldername", "index", "total")
    FUNCTION = "load"
    CATEGORY = "acgc99"
    DESCRIPTION = (
        "Queue one independent workflow execution per image in a host folder. "
        "Only the image assigned to the current prompt is loaded into memory. "
        "Also returns the folder's full path."
    )

    def load(
        self,
        folder,
        filename,
        queue_folder_submission=False,
        show_preview=False,
    ):  # pylint: disable=missing-function-docstring
        # Many switch nodes eagerly execute both branches. A normal Queue Prompt
        # must therefore give the unselected serial branch a valid, cheap value.
        if not queue_folder_submission:
            return {
                "ui": {"images": []},
                "result": (inactive_image(), "", "", 0, 0),
            }

        directory = resolve_directory(folder)
        image_files = list_image_files(directory)
        resolve_image(directory, filename, image_files)
        image = load_and_process_images([filename], directory)[0]
        result = (
            image,
            filename,
            directory,
            image_files.index(filename) + 1,
            len(image_files),
        )
        if not show_preview:
            return {"ui": {"images": []}, "result": result}

        preview = PreviewImage().save_images(image)
        return {"ui": preview["ui"], "result": result}

    @classmethod
    def IS_CHANGED(
        cls,
        folder,
        filename,
        queue_folder_submission=False,
        show_preview=False,
    ):  # pylint: disable=invalid-name
        del show_preview
        if not queue_folder_submission:
            return "inactive"
        if not isinstance(folder, str) or not isinstance(filename, str):
            return float("nan")

        try:
            directory = resolve_directory(folder)
            image_path = resolve_image(directory, filename)
            stat = os.stat(image_path)
            return f"{stat.st_mtime_ns}:{stat.st_size}"
        except (OSError, ValueError):
            return float("nan")

    @classmethod
    def VALIDATE_INPUTS(
        cls,
        folder,
        filename,
        queue_folder_submission=False,
        show_preview=False,
    ):  # pylint: disable=invalid-name
        del cls, folder, filename, queue_folder_submission, show_preview
        # ComfyUI validates every submitted node before lazy switches choose which
        # inputs to execute. Validating the browser-populated filename here would
        # therefore reject a prompt even when this node is on an inactive branch.
        # ``load`` performs the same checks if the branch is actually selected.
        return True


@server.PromptServer.instance.routes.post("/acgc99/serial-image/list")
async def list_serial_images(request):
    """List images that the browser should submit as individual prompts."""
    try:
        body = await request.json()
        directory = resolve_directory(body.get("folder", ""))
        files = list_image_files(directory)
        if not files:
            raise ValueError("No supported images found in folder")
    except (OSError, ValueError) as error:
        return web.json_response({"error": str(error)}, status=400)

    return web.json_response({"files": files, "count": len(files)})
