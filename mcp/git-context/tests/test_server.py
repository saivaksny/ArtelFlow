import asyncio

import git_context_mcp.server as server


def test_mcp_server_registers_git_native_tools() -> None:
    async def run() -> None:
        names = [tool.name for tool in await server.mcp.list_tools()]

        # git-native primary contract
        for expected in (
            "task.prepare",
            "task.create",
            "task.get",
            "task.inspect",
            "task.update",
            "task.set_status",
            "task.link",
            "task.comment",
            "context.build",
        ):
            assert expected in names

        # retired tools must be gone
        for retired in (
            "context.build_context",
            "context.prepare_task_payload",
            "context.create_hot_context",
            "context.hot_save",
            "context.hot_load",
            "context.update_ai_context",
            "context.archive_task_context",
            "tracker.create_task",
            "tracker.transition_task",
            "knowledge.write_task_context",
            "tracker_legacy.build_context",
            "tracker_legacy.create_task",
        ):
            assert retired not in names

    asyncio.run(run())
