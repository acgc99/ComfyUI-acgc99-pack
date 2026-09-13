"""Node registrations for ComfyUI-acgc99-pack."""

from .folder_selection import SelectFolder
from .load_image_with_caption import (
    LoadImageFromFolderWithCaptions,
    LoadImageSeriallyFromFolderWithCaption,
    LoadImageWithFilenameAndCaption,
)


NODE_CLASS_MAPPINGS = {
    "acgc99_SelectFolder": SelectFolder,
    "acgc99_LoadImageFromFolder": LoadImageFromFolderWithCaptions,
    "acgc99_LoadImageSeriallyFromFolder": (
        LoadImageSeriallyFromFolderWithCaption
    ),
    "acgc99_LoadImageWithFilename": LoadImageWithFilenameAndCaption,
}

NODE_DISPLAY_NAME_MAPPINGS = {
    "acgc99_SelectFolder": "Select Folder",
    "acgc99_LoadImageFromFolder": "Load Image (from Folder)",
    "acgc99_LoadImageSeriallyFromFolder": "Load Image Serially (from Folder)",
    "acgc99_LoadImageWithFilename": "Load Image",
}

__all__ = ["NODE_CLASS_MAPPINGS", "NODE_DISPLAY_NAME_MAPPINGS"]
