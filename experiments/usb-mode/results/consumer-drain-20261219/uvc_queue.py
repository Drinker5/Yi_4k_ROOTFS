"""Pure-Python bounded queue primitives used by the offline harness."""
from collections import deque


class PendingQueues:
    def __init__(self):
        self._queues = {}

    def put(self, queue_id, payload):
        self._queues.setdefault(queue_id, deque()).append(bytes(payload))

    def pending(self, queue_id):
        return len(self._queues.get(queue_id, ()))

    def total_pending(self):
        return sum(map(len, self._queues.values()))

    def receive(self, queue_id, snapshot_size):
        queue = self._queues.get(queue_id)
        if not queue:
            return None
        item = queue.popleft()
        if len(item) != snapshot_size:
            raise ValueError("queue item size does not match receive snapshot")
        return item
