"""Node registrations for ComfyUI-acgc99-pack."""

from .folder_selection import SelectFolder
from .load_image_from_folder import LoadImageFromFolder
from .load_image_serially_from_folder import LoadImageSeriallyFromFolder
from .load_image_with_filename import LoadImageWithFilename


NODE_CLASS_MAPPINGS = {
    "acgc99_SelectFolder": SelectFolder,
    "acgc99_LoadImageFromFolder": LoadImageFromFolder,
    "acgc99_LoadImageSeriallyFromFolder": LoadImageSeriallyFromFolder,
    "acgc99_LoadImageWithFilename": LoadImageWithFilename,
}

NODE_DISPLAY_NAME_MAPPINGS = {
    "acgc99_SelectFolder": "Select Folder",
    "acgc99_LoadImageFromFolder": "Load Image (from Any Folder)",
    "acgc99_LoadImageSeriallyFromFolder": "Load Image Serially (from Folder)",
    "acgc99_LoadImageWithFilename": "Load Image (with Filename)",
}

__all__ = ["NODE_CLASS_MAPPINGS", "NODE_DISPLAY_NAME_MAPPINGS"]
