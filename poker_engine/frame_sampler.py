"""Poll screenshots independently of state recognition."""
from collections import deque
from threading import Condition, Event, Thread
import time


class FrameSampler:
    def __init__(self, capture, interval=.2):
        self.capture = capture
        self.interval = interval
        self.frames = deque(maxlen=2)
        self.changed = Condition()
        self.stop = Event()
        self.thread = Thread(target=self._sample, daemon=True)
        self.error = None
        self.count = 0
        self.max_gap = 0
        self.gaps_over_second = 0

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *exc):
        self.stop.set()
        self.thread.join()

    def _sample(self):
        while not self.stop.is_set():
            started = time.monotonic()
            try:
                image = self.capture()
            except Exception as exc:
                with self.changed:
                    self.error = exc
                    self.changed.notify()
                return
            now = time.monotonic()
            with self.changed:
                if self.frames:
                    gap = now - self.frames[-1][1]
                    self.max_gap = max(self.max_gap, gap)
                    self.gaps_over_second += (gap > 1)
                self.count += 1
                self.frames.append((self.count, now, image))
                self.changed.notify()
            self.stop.wait(max(0, self.interval - (now - started)))

    def pair(self, after, deadline):
        with self.changed:
            ready = self.changed.wait_for(
                lambda: self.error or (len(self.frames) == 2 and self.frames[-1][0] > after),
                timeout=max(0, deadline - time.monotonic()),
            )
            if self.error:
                raise self.error
            if ready:
                return tuple(self.frames)
            return None
