"""Starting at login, which the user can also see and turn off in System Settings."""
import logging

from ServiceManagement import SMAppService, SMAppServiceStatusEnabled

from .paths import app_bundle

log = logging.getLogger(__name__)


def available() -> bool:
    return app_bundle() is not None


def is_on() -> bool:
    return available() and SMAppService.mainAppService().status() == SMAppServiceStatusEnabled


def switch() -> None:
    service = SMAppService.mainAppService()
    if is_on():
        done, error = service.unregisterAndReturnError_(None)
    else:
        done, error = service.registerAndReturnError_(None)
    if not done:
        log.warning("could not change the login item: %s", error)
        SMAppService.openSystemSettingsLoginItems()
