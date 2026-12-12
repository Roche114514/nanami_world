"""Per-realm session leases. No wall time, leases or elapsed offline time in saves."""
from dataclasses import dataclass, field


@dataclass
class Clock:
    last: float
    clients: dict = field(default_factory=dict)
    pending: float = 0.0
    reading: set = field(default_factory=set)

    def due(self, now, speed):
        end = max(self.clients.values(), default=self.last)
        # Temporary holds are attached to a renewable session, never saved in
        # the game. If its window dies, only the part after expiry runs.
        resume = max((self.clients.get(k, self.last) for k in self.reading), default=self.last)
        self.pending += max(0.0, min(now, end) - max(self.last, resume)) * speed
        self.last = now
        self.clients = {k: expiry for k, expiry in self.clients.items() if expiry > now}
        self.reading.intersection_update(self.clients)
        return min(64, int(self.pending + 1e-8))
