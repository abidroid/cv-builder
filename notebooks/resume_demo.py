"""Proof that an interview survives a restart: every command is a new Python process.

    uv run python -m notebooks.resume_demo start
    uv run python -m notebooks.resume_demo answer <thread_id> "my answer"
    uv run python -m notebooks.resume_demo delete <thread_id>

Uses the Neon ``test`` branch and real Claude calls, with an invented job.
"""

import argparse
import asyncio
import sys
import uuid

from langgraph.types import Command

from app.config import settings
from app.db import open_checkpointer
from app.graph import build_graph
from app.llm import haiku, sonnet
from app.schemas.activity import ActivityEntry
from app.schemas.state import CVState
from evals.golden import load_path_a


async def print_activity(entry: ActivityEntry) -> None:
    """Show an activity line on screen instead of saving it.

    Args:
        entry: What a step did.
    """
    print(f"  [{entry.agent} - {entry.step}] {entry.decision} ({entry.latency_ms / 1000:.1f} s)")


async def main(command: str, thread_id: str, answer: str) -> None:
    """Run one command and print where the interview stands.

    Args:
        command: ``start``, ``answer`` or ``delete``.
        thread_id: The session; a new one for ``start``.
        answer: The reply to the current question.
    """
    if settings.test_database_url is None:
        sys.exit("Set TEST_DATABASE_URL in .env first.")
    config = {"configurable": {"thread_id": thread_id}}
    async with open_checkpointer(settings.test_database_url.get_secret_value()) as checkpointer:
        if command == "delete":
            await checkpointer.adelete_thread(thread_id)
            print("Deleted.")
            return
        graph = build_graph(checkpointer, haiku, sonnet, print_activity)
        if command == "start":
            start = CVState(session_id=thread_id, path="A", jd_text=load_path_a()[0].jd)
            await graph.ainvoke(start, config)
        else:
            await graph.ainvoke(Command(resume=answer), config)
        state = CVState.model_validate((await graph.aget_state(config)).values)

    print(f"thread_id: {thread_id}\nfacts so far: {len(state.profile.facts)}")
    question = state.current_question
    if question and question.notice:
        print(f"({question.notice})")
    print(f"{question.id}: {question.text}" if question else "Interview finished.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["start", "answer", "delete"])
    parser.add_argument("thread_id", nargs="?", default=str(uuid.uuid4()))
    parser.add_argument("text", nargs="?", default="")
    args = parser.parse_args()
    # psycopg's async mode cannot run on Windows' default event loop.
    loop_factory = asyncio.SelectorEventLoop if sys.platform == "win32" else None
    with asyncio.Runner(loop_factory=loop_factory) as runner:
        runner.run(main(args.command, args.thread_id, args.text))
