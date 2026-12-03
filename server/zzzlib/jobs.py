"""后台任务：同一时间只跑一个，前端轮询进度。"""
from __future__ import annotations

import threading
import time
import traceback
from collections import deque
from typing import Callable


class Cancelled(Exception):
    pass


class Job:
    def __init__(self, kind: str, title: str):
        self.kind = kind
        self.title = title
        self.status = "running"  # running | done | cancelled | error
        self.phase = ""
        self.total = 0
        self.done = 0
        self.errors = 0
        self.current = ""
        self.stats: dict = {}
        self.started = time.time()
        self.phase_started = self.started
        self.finished: float | None = None
        self.log: deque[str] = deque(maxlen=300)
        self.cancel_event = threading.Event()
        self._cancel_hooks: list[Callable[[], None]] = []
        self._lock = threading.Lock()

    def info(self, msg: str):
        self.log.append(time.strftime("%H:%M:%S ") + msg)

    def set_phase(self, phase: str, total: int = 0):
        with self._lock:
            self.phase = phase
            self.total = total
            self.done = 0
            self.current = ""
            self.phase_started = time.time()
        self.info(phase)

    def step(self, current: str = "", error: bool = False):
        with self._lock:
            self.done += 1
            if error:
                self.errors += 1
            if current:
                self.current = current

    def check(self):
        if self.cancel_event.is_set():
            raise Cancelled()

    def on_cancel(self, fn: Callable[[], None]):
        self._cancel_hooks.append(fn)

    def cancel(self):
        self.cancel_event.set()
        for fn in list(self._cancel_hooks):
            try:
                fn()
            except Exception:
                pass

    def to_dict(self) -> dict:
        with self._lock:
            return {
                "kind": self.kind,
                "title": self.title,
                "status": self.status,
                "phase": self.phase,
                "total": self.total,
                "done": self.done,
                "errors": self.errors,
                "current": self.current,
                "stats": self.stats,
                "started": self.started,
                "phase_started": self.phase_started,
                "finished": self.finished,
                "log": list(self.log),
            }


class JobManager:
    def __init__(self):
        self.current: Job | None = None
        self._lock = threading.Lock()

    def busy(self) -> bool:
        return self.current is not None and self.current.status == "running"

    def start(self, kind: str, title: str, fn: Callable[[Job], None]) -> Job:
        with self._lock:
            if self.busy():
                raise RuntimeError("已有任务在运行")
            job = Job(kind, title)
            self.current = job

        def run():
            try:
                fn(job)
                job.status = "cancelled" if job.cancel_event.is_set() else "done"
            except Cancelled:
                job.status = "cancelled"
                job.info("任务已取消")
            except Exception as e:  # noqa: BLE001
                job.status = "error"
                job.info(f"出错：{e}")
                job.info(traceback.format_exc(limit=5))
            finally:
                job.finished = time.time()

        threading.Thread(target=run, name=f"job-{kind}", daemon=True).start()
        return job


jobs = JobManager()
