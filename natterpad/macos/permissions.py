"""The macOS permissions Natterpad needs: what is missing, and how to ask for it."""
import logging
import platform
import subprocess
from collections.abc import Callable
from dataclasses import dataclass

import Quartz
from ApplicationServices import AXIsProcessTrusted, AXIsProcessTrustedWithOptions, kAXTrustedCheckOptionPrompt
from AVFoundation import AVAuthorizationStatusAuthorized, AVCaptureDevice, AVMediaTypeAudio
from Foundation import NSBundle

from .asked import already_asked, remember
from .paths import app_bundle
from .privacy_pages import OVERRIDE, control_page

log = logging.getLogger(__name__)

_PANES = "x-apple.systempreferences:com.apple.preference.security?"
_CONTROL_PAGE = control_page(platform.mac_ver()[0])


@dataclass(frozen=True)
class Permission:
    page: str  # its name in System Settings > Privacy & Security
    reason: str
    services: tuple[str, ...]  # its names for tccutil
    address: str
    granted: Callable[[], bool]
    ask: Callable[[], object]
    needs_restart: bool = True  # macOS tells a running program about some of them only in part

    def request(self, again: bool = False) -> None:
        """Ask from scratch, but only once for each build unless the user wants to be asked again.

        After an update, macOS still lists the old Natterpad as allowed but refuses the new one,
        and it does not ask again until that entry is gone.
        """
        if self.granted():
            return
        if app_bundle():
            if already_asked(self.page) and not again:
                return
            remember(self.page)
            log.info("asking for the %s permission", self.page)
            for service in self.services:
                subprocess.run(["/usr/bin/tccutil", "reset", service, NSBundle.mainBundle().bundleIdentifier()],
                               capture_output=True)
        self.ask()

    def open_settings(self) -> None:
        subprocess.run(["/usr/bin/open", _PANES + self.address])


def _may_type() -> bool:
    """CGPreflightPostEventAccess keeps saying yes after the permission is taken away, so it is a last resort."""
    return AXIsProcessTrusted() or (_CONTROL_PAGE == OVERRIDE and Quartz.CGPreflightPostEventAccess())


def _ask_to_type() -> None:
    AXIsProcessTrustedWithOptions({kAXTrustedCheckOptionPrompt: True})
    if _CONTROL_PAGE == OVERRIDE:  # where the call above only speaks for assistive apps
        Quartz.CGRequestPostEventAccess()


def _may_listen() -> bool:
    """The permission to type includes this one, so it is asked for only if macOS ever separates them."""
    return not _may_type() or Quartz.CGPreflightListenEventAccess()


def _may_record() -> bool:
    return AVCaptureDevice.authorizationStatusForMediaType_(AVMediaTypeAudio) == AVAuthorizationStatusAuthorized


def _ask_to_record() -> None:
    AVCaptureDevice.requestAccessForMediaType_completionHandler_(AVMediaTypeAudio, lambda _granted: None)


PERMISSIONS = (
    Permission("Microphone", "to hear you", ("Microphone",), "Privacy_Microphone", _may_record, _ask_to_record,
               needs_restart=False),
    Permission(_CONTROL_PAGE, "to type for you and see which window is in use",
               ("Accessibility", "PostEvent"), "Privacy_Accessibility", _may_type, _ask_to_type),
    Permission("Input Monitoring", "to notice when you let go of the talk key, or press a key during a correction",
               ("ListenEvent",), "Privacy_ListenEvent", _may_listen, Quartz.CGRequestListenEventAccess),
)


def missing() -> list[Permission]:
    return [permission for permission in PERMISSIONS if not permission.granted()]
