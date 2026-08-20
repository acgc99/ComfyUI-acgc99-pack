"""A ComfyUI node for selecting folders with the host system dialog."""

from dataclasses import dataclass
import asyncio
import os
import platform
import shutil
import subprocess

from aiohttp import web
import server

PICKER_TITLE = "Select a folder"
CANCELLED = "__FOLDER_SELECTION_CANCELLED__"
picker_lock = asyncio.Lock()


@dataclass(frozen=True)
class PickerResult:
    """Represents the result of a folder selection attempt."""

    status: str
    path: str = None
    provider: str = None
    error: str = None


def initial_folder(path):
    """Returns the initial folder to use for the folder selection dialog."""
    path = path if isinstance(path, str) else ""
    candidate = os.path.abspath(os.path.expanduser(path or "~"))
    if os.path.isdir(candidate):
        return candidate

    home = os.path.abspath(os.path.expanduser("~"))
    return home if os.path.isdir(home) else os.getcwd()


def available_providers(system=None, environ=None, which=None):
    """Returns a list of available folder picker providers for the current system."""
    system = system or platform.system()
    environ = os.environ if environ is None else environ
    which = which or shutil.which

    if system == "Linux":
        desktop = " ".join(
            (environ.get("XDG_CURRENT_DESKTOP", ""), environ.get("DESKTOP_SESSION", ""))
        ).lower()
        if "kde" in desktop or "plasma" in desktop:
            names = ("kdialog", "zenity")
        else:
            names = ("zenity", "kdialog")
    elif system == "Darwin":
        names = ("osascript",)
    elif system == "Windows":
        names = ("powershell.exe", "powershell", "pwsh.exe", "pwsh")
    else:
        names = ()

    providers = []
    for name in names:
        executable = which(name)
        if executable:
            provider = "powershell" if system == "Windows" else name
            providers.append((provider, executable))
            if system == "Windows":
                break
    return providers


def command_for_provider(provider, executable, folder):
    """Returns the command to run for the given provider and folder."""
    if provider == "kdialog":
        return [executable, "--getexistingdirectory", folder, "--title", PICKER_TITLE]
    if provider == "zenity":
        return [
            executable,
            "--file-selection",
            "--directory",
            "--title",
            PICKER_TITLE,
            "--filename",
            os.path.join(folder, ""),
        ]
    if provider == "osascript":
        script = f"""
on run argv
    try
        set chosenFolder to choose folder with prompt (item 2 of argv) default location (POSIX file (item 1 of argv))
        return POSIX path of chosenFolder
    on error number -128
        return "{CANCELLED}"
    end try
end run
"""
        return [executable, "-e", script, folder, PICKER_TITLE]
    if provider == "powershell":
        script = rf"""
Add-Type -AssemblyName System.Windows.Forms
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$dialog = New-Object System.Windows.Forms.FolderBrowserDialog
try {{
    $dialog.Description = '{PICKER_TITLE}'
    $dialog.ShowNewFolderButton = $true
    $dialog.SelectedPath = $args[0]
    if ($dialog.ShowDialog() -eq [System.Windows.Forms.DialogResult]::OK) {{
        Write-Output $dialog.SelectedPath
    }} else {{
        Write-Output '{CANCELLED}'
    }}
}} finally {{
    $dialog.Dispose()
}}
"""
        return [
            executable,
            "-NoProfile",
            "-NonInteractive",
            "-STA",
            "-Command",
            script,
            folder,
        ]
    raise ValueError("Unknown folder picker provider: " + provider)


def run_provider(provider, executable, folder):
    """Runs the folder picker provider and returns the result."""
    try:
        completed = subprocess.run(
            command_for_provider(provider, executable, folder),
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            text=True,
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as error:
        return PickerResult("error", provider=provider, error=str(error))

    output = completed.stdout.strip().lstrip("\ufeff")
    error_output = completed.stderr.strip()
    if completed.returncode == 0:
        if not output or output == CANCELLED:
            return PickerResult("cancelled", provider=provider)
        return PickerResult("selected", path=output, provider=provider)

    if (
        provider in ("kdialog", "zenity")
        and completed.returncode == 1
        and not error_output
    ):
        return PickerResult("cancelled", provider=provider)

    error = error_output or f"{provider} exited with status {completed.returncode}"
    return PickerResult("error", provider=provider, error=error)


def pick_folder(current):
    """Attempts to pick a folder using available providers and returns the result."""
    folder = initial_folder(current)
    errors = []

    for provider, executable in available_providers():
        result = run_provider(provider, executable, folder)
        if result.status == "cancelled":
            return result
        if result.status == "selected":
            selected = os.path.abspath(os.path.expanduser(result.path))
            if os.path.isdir(selected):
                return PickerResult("selected", path=selected, provider=result.provider)
            errors.append(
                f"{provider} returned a folder that does not exist: {result.path}"
            )
        else:
            errors.append(f"{provider}: {result.error}")

    if not errors:
        errors.append("No supported system folder picker is available")
    return PickerResult("error", error="; ".join(errors))


class SelectFolder:
    """A ComfyUI node for selecting folders with the host system dialog."""

    @classmethod
    def INPUT_TYPES(cls):  # pylint: disable=invalid-name,missing-function-docstring
        return {"required": {"folder": ("STRING", {"default": ""})}}

    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("folder",)
    FUNCTION = "select"
    CATEGORY = "acgc99"

    def select(self, folder):  # pylint: disable=missing-function-docstring
        return (folder,)


@server.PromptServer.instance.routes.post("/acgc99/select-folder")
async def select_folder(request):
    """Handles a request to select a folder using the system dialog."""
    body = await request.json()
    async with picker_lock:
        result = await asyncio.to_thread(pick_folder, body.get("current", ""))

    response = {"status": result.status}
    if result.path is not None:
        response["path"] = result.path
    if result.provider is not None:
        response["provider"] = result.provider
    if result.error is not None:
        response["error"] = result.error
    return web.json_response(response)
