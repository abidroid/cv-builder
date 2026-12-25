"""The four product agents, one module each: pure-ish async steps.

Each step is ``async def <step>(inputs: <Schema>, llm) -> <Schema>`` and never
touches the database or HTTP; graph nodes wrap the steps. analyst.py (analyse_job,
parse_cv, analyse_gaps) exists; planned: interviewer.py, writer.py (write_cv,
write_cover_letter), fact_checker.py. Versioned prompts live in prompts/.
"""
