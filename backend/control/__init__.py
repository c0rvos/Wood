"""Local-only operations, behind the same bridge and owner session as chat."""
from fastapi import APIRouter, Depends, Request

from backend.providers.models import ModelError
from .browser import BrowserAction
from .desktop import Frame, MediaAction, WindowAction, analyze, media, window_action, windows
from .files import Files, FileAction
from .remote import addresses, OwnerAction


def loopback(request: Request):
    if not request.client or request.client.host not in ("127.0.0.1", "::1"):
        raise ModelError("access_denied", 403)


def control_routes(directory, browser, remote):
    router = APIRouter(prefix="/api/v1/computer", dependencies=[Depends(loopback)])
    files = Files(directory)

    @router.get("/windows")
    def list_windows():
        return windows()

    @router.post("/windows")
    def control_window(body: WindowAction):
        return window_action(body)

    @router.post("/media")
    def media_control(body: MediaAction):
        return media(body)

    @router.post("/analyze")
    async def analyze_screen(body: Frame):
        return await analyze(body)

    @router.get("/files")
    def list_files():
        try:
            return files.listing()
        except OSError:
            raise ModelError("file_denied") from None

    @router.post("/files")
    def manage_file(body: FileAction):
        try:
            return files.apply(body)
        except FileExistsError:
            raise ModelError("file_exists",409) from None
        except FileNotFoundError:
            raise ModelError("file_changed",409) from None
        except (OSError,UnicodeError):
            raise ModelError("file_denied") from None

    @router.post("/browser")
    def automate(body: BrowserAction):
        return browser.perform(body)

    @router.get("/remote")
    def networks():
        return addresses()

    @router.post("/remote")
    async def remote_control(body: OwnerAction):
        return remote.control(body)

    return router
