from redis.asyncio import Redis

from backend.core.settings import get_redis_url


class RedisCoordination:
    def __init__(self, client: Redis) -> None:
        self._client = client

    @classmethod
    def from_environment(cls) -> "RedisCoordination | None":
        url = get_redis_url()
        if not url:
            return None
        return cls(Redis.from_url(url, decode_responses=True))

    async def check(self) -> None:
        if not await self._client.ping():
            raise RuntimeError("Redis health check returned false.")

    async def reserve(self, key: str, ttl_seconds: int) -> bool:
        if ttl_seconds < 1:
            raise ValueError("ttl_seconds must be at least one.")
        return bool(await self._client.set(key, "1", nx=True, ex=ttl_seconds))

    async def close(self) -> None:
        await self._client.aclose()
