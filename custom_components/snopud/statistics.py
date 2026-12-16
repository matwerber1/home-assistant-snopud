"""Compare and repair complete hourly readings in Home Assistant Recorder."""

from datetime import UTC, datetime, timedelta

from homeassistant.components.recorder import get_instance
from homeassistant.components.recorder.models import (
    StatisticData,
    StatisticMeanType,
    StatisticMetaData,
)
from homeassistant.components.recorder.statistics import (
    async_add_external_statistics,
    statistics_during_period,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util.unit_conversion import EnergyConverter

from .history import History
from .intervals import PACIFIC
from .issues import issue
from .quality import differences


class RecorderCoordinator(DataUpdateCoordinator):
    hass: HomeAssistant
    entry: ConfigEntry
    history: History
    prefix: str
    title: str
    health: dict
    repaired: int

    async def compare(self, rows, full=False):
        recorder = get_instance(self.hass)
        ids = {self.prefix + "_" + key for key in ("energy", "cost")}
        if not self.history.cost:
            ids.discard(self.prefix + "_cost")
        actual = await recorder.async_add_executor_job(
            statistics_during_period,
            self.hass,
            datetime.fromtimestamp(0, PACIFIC) if full else rows[0][0],
            None if full else rows[-1][0] + timedelta(hours=1),
            ids,
            "hour",
            None,
            {"start", "state", "sum"},
        )
        changes = differences(rows, actual, self.prefix)
        extra = set()
        if full:
            for i, key in enumerate(("energy", "cost"), 1):
                local = {h[0].timestamp() for h in rows if h[i] is not None}
                extra.update(
                    r["start"]
                    for r in actual.get(self.prefix + "_" + key, [])
                    if r["start"] not in local
                )
        return changes, extra

    def report(self, count):
        self.health.update(discrepancies=count, verified=datetime.now(UTC))
        issue(self.hass, self.entry, "statistics", bool(count))
        self.async_update_listeners()

    async def verify(self, rows):
        changes, extra = await self.compare(rows, True)
        count = len(extra | {h[0].timestamp() for h in changes})
        self.report(count)
        return {
            "local_hours": len(rows),
            "discrepancies": count,
            "recorder_only_hours": len(extra),
        }

    async def audit(self, rows, pending=(), *, full=False):
        """Write only missing or incorrect pairs, then verify before acknowledgement."""
        if not rows and not full:
            return
        changes, extra = await self.compare(rows, full)
        if extra:
            self.report(len(extra | {h[0].timestamp() for h in changes}))
            raise UpdateFailed(
                "Restore missing archive hours before rebuilding statistics."
            )
        if changes:
            self.publish(changes)
            await get_instance(self.hass).async_block_till_done()
            remaining, _ = await self.compare(changes)
            if remaining:
                self.report(len(remaining))
                self.health["status"] = "Recorder verification failed"
                raise UpdateFailed("Recorder verification failed")
            expected = {h[0] for h in pending}
            self.repaired += sum(h[0] not in expected for h in changes)

        if full:
            self.report(0)

    def publish(self, hours):
        for index, key in enumerate(("energy", "cost"), 1):
            meta = StatisticMetaData(
                mean_type=StatisticMeanType.NONE,
                has_sum=True,
                name=self.title + " grid " + key,
                source="snopud",
                statistic_id=self.prefix + "_" + key,
                unit_class=EnergyConverter.UNIT_CLASS if index == 1 else None,
                unit_of_measurement="kWh" if index == 1 else None,
            )
            stats = [
                StatisticData(start=row[0], state=row[index], sum=row[index + 2])
                for row in hours
                if row[index] is not None
            ]
            if stats:
                async_add_external_statistics(self.hass, meta, stats)
