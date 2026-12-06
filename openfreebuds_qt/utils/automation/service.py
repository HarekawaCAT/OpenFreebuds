import asyncio
from contextlib import suppress
from typing import Optional

from openfreebuds import IOpenFreebuds, OfbEventKind
from openfreebuds.utils.logger import create_logger
from openfreebuds_qt.config import OfbQtConfigParser
from openfreebuds_qt.utils import OfbCoreEvent

log = create_logger("OfbQtAutomationService")


class OfbQtAutomationService:
    instance = None

    def __init__(self, ofb: IOpenFreebuds, ctx=None):
        self.ofb = ofb
        self.ctx = ctx
        self.config = OfbQtConfigParser.get_instance()

        self._task: Optional[asyncio.Task] = None
        self._replay_task: Optional[asyncio.Task] = None

    @staticmethod
    def get_instance(ofb: IOpenFreebuds, ctx=None):
        if OfbQtAutomationService.instance is None:
            OfbQtAutomationService.instance = OfbQtAutomationService(ofb, ctx)
        return OfbQtAutomationService.instance

    async def stop(self):
        for task in (self._task, self._replay_task):
            if task is not None:
                with suppress(Exception):
                    task.cancel()
                    await task
        self._task = None
        self._replay_task = None

    async def start(self):
        await self.stop()
        # if not self.config.get("automation", "enabled", False):
        #     return

        self._task = asyncio.create_task(self._main())
        self._replay_task = asyncio.create_task(self._replay_on_connect())

    async def _replay_on_connect(self):
        """Fire on_connect once for a device that was already connected.

        The core starts (and connects) before this service subscribes, so the
        STATE_CHANGED event is gone. Poll briefly instead: at boot the device is
        usually still transitioning to CONNECTED.
        """
        for _ in range(20):
            await asyncio.sleep(1)
            try:
                if await self.ofb.get_state() == IOpenFreebuds.STATE_CONNECTED:
                    log.info("Replaying on_connect automation for already-connected device")
                    await self._trigger("on_connect")
                    return
            except Exception:
                log.exception("Failed to replay on_connect automation")
                return

    async def _handle(self, event: OfbCoreEvent):
        if event.kind_match(OfbEventKind.STATE_CHANGED):
            # if event.args[0] == IOpenFreebuds.STATE_DISCONNECTED:
            #     await self._trigger("on_disconnect")
            if event.args[0] == IOpenFreebuds.STATE_CONNECTED:
                # The real event arrived, so the boot-time replay is moot.
                if self._replay_task is not None and not self._replay_task.done():
                    self._replay_task.cancel()
                    self._replay_task = None
                await self._trigger("on_connect")

    async def _trigger(self, local_kind: str):
        shortcut = self.config.get("automation", local_kind, False)
        if not shortcut:
            return

        if shortcut == "show_tray_popup":
            log.info(f"Show tray popup due to automation event {local_kind}")
            if self.ctx is not None:
                self.ctx.show_tray_popup()
            return

        log.info(f"Trigger shortcut {shortcut} due to automation event {local_kind}")
        await self.ofb.run_shortcut(shortcut)

    async def _main(self):
        log.info("Started")
        member_id = await self.ofb.subscribe(kind_filters=[OfbEventKind.STATE_CHANGED])

        while True:
            try:
                event = OfbCoreEvent(*await self.ofb.wait_for_event(member_id))
                await self._handle(event)
            except Exception:
                log.exception("Failure")
