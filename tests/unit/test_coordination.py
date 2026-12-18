import unittest
from unittest.mock import AsyncMock

from backend.core.coordination import RedisCoordination


class RedisCoordinationTests(unittest.IsolatedAsyncioTestCase):
    async def test_reserve_uses_atomic_expiring_set(self) -> None:
        client = AsyncMock()
        client.set.return_value = True
        coordination = RedisCoordination(client)

        reserved = await coordination.reserve("idempotency:run-1", ttl_seconds=60)

        self.assertTrue(reserved)
        client.set.assert_awaited_once_with(
            "idempotency:run-1",
            "1",
            nx=True,
            ex=60,
        )

    async def test_rejects_non_positive_ttl(self) -> None:
        coordination = RedisCoordination(AsyncMock())
        with self.assertRaisesRegex(ValueError, "at least one"):
            await coordination.reserve("key", ttl_seconds=0)


if __name__ == "__main__":
    unittest.main()
