import os
import unittest
from unittest.mock import patch

from backend.core.settings import get_database_url, get_redis_url


class RuntimeSettingsTests(unittest.TestCase):
    def test_builds_database_url_without_losing_reserved_password_characters(self) -> None:
        with patch.dict(
            os.environ,
            {
                "DB_HOST": "db.example",
                "DB_PORT": "5432",
                "DB_NAME": "buddy",
                "DB_USERNAME": "buddy",
                "DB_PASSWORD": "safe@pass/word",
            },
            clear=True,
        ):
            url = get_database_url()
        self.assertEqual(
            url,
            "postgresql+asyncpg://buddy:safe%40pass%2Fword@db.example:5432/buddy",
        )

    def test_builds_tls_redis_url_with_secret_password(self) -> None:
        with patch.dict(
            os.environ,
            {
                "REDIS_HOST": "cache.example",
                "REDIS_PORT": "6379",
                "REDIS_PASSWORD": "secret-token",
                "REDIS_TLS": "true",
            },
            clear=True,
        ):
            url = get_redis_url()
        self.assertEqual(
            url,
            "rediss://:secret-token@cache.example:6379/0",
        )


if __name__ == "__main__":
    unittest.main()
