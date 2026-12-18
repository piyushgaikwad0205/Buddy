import asyncio
import unittest

from pydantic import ValidationError

from backend.schemas.state import StateSyncRequest, StateUpdateSource
from backend.services.state_service import StateService


def state_request(
    app_id: str,
    source: StateUpdateSource,
    changes: list[dict[str, object]],
) -> StateSyncRequest:
    return StateSyncRequest(
        app_id=app_id,
        source=source,
        changes=changes,
    )


class StateServiceTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.service = StateService()

    async def test_applies_changes_and_emits_monotonic_events(self) -> None:
        result = await self.service.synchronize(
            state_request(
                "app-1",
                StateUpdateSource.DOM,
                [
                    {"path": "title", "base_version": 0, "value": "Welcome"},
                    {"path": "started", "base_version": 0, "value": False},
                ],
            )
        )

        self.assertEqual(result.applied_paths, ["title", "started"])
        self.assertEqual(result.conflicts, [])
        self.assertEqual([event.version for event in result.events], [1, 2])
        self.assertEqual(result.snapshot.version, 2)
        self.assertEqual(result.snapshot.values["started"], False)
        self.assertEqual(result.snapshot.field_versions["title"], 1)
        self.assertEqual(
            [event.path for event in await self.service.get_events("app-1", 1)],
            ["started"],
        )

    async def test_applies_non_conflicting_fields_and_reports_stale_fields(self) -> None:
        await self.service.synchronize(
            state_request(
                "app-1",
                StateUpdateSource.DOM,
                [{"path": "title", "base_version": 0, "value": "DOM title"}],
            )
        )

        result = await self.service.synchronize(
            state_request(
                "app-1",
                StateUpdateSource.AGENT,
                [
                    {"path": "title", "base_version": 0, "value": "Agent title"},
                    {"path": "count", "base_version": 0, "value": 1},
                ],
            )
        )

        self.assertEqual(result.applied_paths, ["count"])
        self.assertEqual(
            [conflict.model_dump() for conflict in result.conflicts],
            [
                {
                    "path": "title",
                    "expected_version": 0,
                    "current_version": 1,
                }
            ],
        )
        self.assertEqual(result.snapshot.version, 2)
        self.assertEqual(result.snapshot.values, {"title": "DOM title", "count": 1})

    async def test_concurrent_updates_from_same_field_version_conflict(self) -> None:
        requests = [
            state_request(
                "app-1",
                StateUpdateSource.DOM,
                [{"path": "title", "base_version": 0, "value": value}],
            )
            for value in ("DOM title", "Agent title")
        ]
        results = await asyncio.gather(
            *(self.service.synchronize(request) for request in requests)
        )

        self.assertEqual(sum(bool(result.applied_paths) for result in results), 1)
        self.assertEqual(sum(len(result.conflicts) for result in results), 1)
        snapshot = await self.service.get_snapshot("app-1")
        self.assertEqual(snapshot.version, 1)

    async def test_rejects_duplicate_paths_in_one_batch(self) -> None:
        with self.assertRaises(ValidationError):
            state_request(
                "app-1",
                StateUpdateSource.DOM,
                [
                    {"path": "title", "base_version": 0, "value": "First"},
                    {"path": "title", "base_version": 0, "value": "Second"},
                ],
            )

    async def test_unknown_app_snapshot_fails_explicitly(self) -> None:
        with self.assertRaisesRegex(KeyError, "No state exists"):
            await self.service.get_snapshot("missing-app")


if __name__ == "__main__":
    unittest.main()
