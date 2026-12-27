"""Freeze one job profile per golden case, as the common ruler for keyword scores.

Run once with ``uv run python -m evals.make_job_profiles``, then review the file by
hand. Running it again replaces the ruler, so older results are no longer comparable.
"""

import asyncio

from app.agents.analyst import analyse_job
from app.llm import haiku
from evals.golden import JOBS, JOBS_FILE, load_path_a, load_path_b


async def main() -> None:
    """Read all job descriptions at the same time and save the profiles."""
    cases = [*load_path_a(), *load_path_b()]
    jobs = await asyncio.gather(*(analyse_job(case.jd, haiku()) for case in cases))
    profiles = {case.id: job for case, job in zip(cases, jobs, strict=True)}
    JOBS_FILE.write_bytes(JOBS.dump_json(profiles, indent=2) + b"\n")


if __name__ == "__main__":
    asyncio.run(main())
