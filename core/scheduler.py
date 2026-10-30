"""Avto rejim: belgilangan oraliqda zanjirni navbatga qo'yadi.

Oraliq 0 bo'lsa — zanjir bir marta ishlaydi va avto rejim o'zi o'chadi.
"""
import time

from core.jobs import Job, JobRunner
from core.settings import Settings
from core.stanoks import StanokRepo


class AutoScheduler:
    def __init__(self, runner: JobRunner, settings: Settings, stanoks: StanokRepo, clock=time.time):
        self.runner, self.settings, self.stanoks = runner, settings, stanoks
        self.clock = clock
        self.enabled = False
        self.next_at: float | None = None
        self._once = False

    @property
    def interval_min(self) -> int:
        return max(0, int(self.settings.get("auto_interval_min") or 0))

    def start(self) -> str:
        self.enabled = True
        self._once = self.interval_min == 0
        self.next_at = self.clock()          # darhol birinchi marta
        return "bir marta" if self._once else f"har {self.interval_min} daqiqada"

    def stop(self) -> None:
        self.enabled = False
        self.next_at = None

    def seconds_left(self) -> int | None:
        if not self.enabled or self.next_at is None:
            return None
        return max(0, int(self.next_at - self.clock()))

    def tick(self) -> Job | None:
        """Har soniyada chaqiriladi. Navbatga qo'yilgan ishni qaytaradi (yoki None)."""
        if not self.enabled or self.next_at is None or self.clock() < self.next_at:
            return None
        if self.runner.has_auto_job():       # oldingi avto ish hali tugamagan — ustma-ust qo'ymaymiz
            self.next_at = self.clock() + 30
            return None
        ids = [s.id for s in self.stanoks.list(only_active=True) if s.in_auto]
        job = None
        if ids:
            job = Job("chain", source="auto", stanok_ids=ids)
            self.runner.submit(job)
        if self._once:
            self.stop()
        else:
            self.next_at = self.clock() + self.interval_min * 60
        return job
