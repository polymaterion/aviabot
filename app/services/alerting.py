"""Оповещения администраторам в Telegram о сбоях бота."""
from __future__ import annotations

import logging
import time
from collections.abc import Callable, Collection

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError

from app.bot.texts import admin as t

logger = logging.getLogger(__name__)


class AdminAlerter:
    """Шлёт сообщения всем админам, не чаще одного раза за cooldown на каждый
    «вид» оповещения (kind): при массовом сбое админ получит одно сообщение,
    а не сотню одинаковых."""

    def __init__(
        self,
        bot: Bot,
        admin_ids: Collection[int],
        cooldown_seconds: float = 1800,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._bot = bot
        self._admin_ids = sorted(admin_ids)
        self._cooldown = cooldown_seconds
        self._clock = clock
        self._last_sent: dict[str, float] = {}

    async def alert(self, kind: str, text: str, *, throttle: bool = True) -> bool:
        """True - сообщение отправлено, False - подавлено (cooldown) или некому слать."""
        if not self._admin_ids:
            return False

        now = self._clock()
        last = self._last_sent.get(kind)
        if throttle and last is not None and now - last < self._cooldown:
            return False
        self._last_sent[kind] = now

        for admin_id in self._admin_ids:
            try:
                await self._bot.send_message(admin_id, text)
            except TelegramAPIError as exc:
                # Оповещение не должно само ронять бота (например, админ
                # заблокировал бота) - только пишем в лог.
                logger.warning("admin_alert_failed", extra={"admin_id": admin_id, "error": str(exc)})
        return True


class MonitoringHealth:
    """Следит за подряд идущими сбоями цикла мониторинга цен.

    Сбойный цикл - когда провайдер не ответил ни на один запрос цикла или
    цикл завершился исключением. Админу уходит ОДНО сообщение, когда подряд
    накопилось failure_threshold сбойных циклов, и одно - когда мониторинг
    снова заработал."""

    def __init__(self, alerter: AdminAlerter, failure_threshold: int = 3) -> None:
        self._alerter = alerter
        self._threshold = failure_threshold
        self._consecutive_failures = 0
        self._alerted = False

    @property
    def consecutive_failures(self) -> int:
        return self._consecutive_failures

    async def record(self, *, failed: bool, detail: str = "") -> None:
        if failed:
            self._consecutive_failures += 1
            if self._consecutive_failures >= self._threshold and not self._alerted:
                self._alerted = True
                await self._alerter.alert(
                    "monitoring_down",
                    t.ALERT_MONITORING_DOWN.format(failures=self._consecutive_failures, detail=detail),
                    throttle=False,
                )
            return

        if self._alerted:
            await self._alerter.alert("monitoring_recovered", t.ALERT_MONITORING_RECOVERED, throttle=False)
        self._consecutive_failures = 0
        self._alerted = False
