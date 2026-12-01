import asyncio

import yandex_tracker_mcp.server as server


def test_tracker_tools_registered() -> None:
    async def run() -> None:
        names = sorted(tool.name for tool in await server.mcp.list_tools())
        assert names == [
            "tracker.add_comment",
            "tracker.build_context",
            "tracker.create_task",
            "tracker.get_components",
            "tracker.get_linked_tasks",
            "tracker.get_transitions",
            "tracker.link_tasks",
            "tracker.transition_task",
            "tracker.update_task",
        ]

    asyncio.run(run())
