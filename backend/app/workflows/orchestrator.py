import logging
import time
from sqlalchemy import delete, select
from app.database.session import AsyncSessionLocal
from app.models.domain import BrandProfile, Task, AgentExecution, Approval
from app.agents.registry import get_effective_pipeline
from app.services.ollama_service import ollama_service
from app.services.scheduler_service import dispatch_webhook
from app.services.url_fetcher import fetch_url_context
from app.tools.web_search import search_web_snippets

logger = logging.getLogger("craftloop.pipeline")

# How much previous-agent text each step may see (characters).
ENTRY_CAP = 2500          # per previous output
CONTEXT_BUDGET = 9000     # normal steps: newest outputs first, within this budget
FINAL_BUDGET = 22000      # step 10 needs to see EVERYTHING


def build_context(history: list[str], budget: int, entry_cap: int = ENTRY_CAP) -> str:
    """Always keep the task brief (first entry) + as many of the newest outputs as fit."""
    if not history:
        return ""
    head_parts, rest = [history[0]], history[1:]
    if rest and rest[0].startswith("[Saved Brand Memory]"):
        head_parts.append(rest[0])
        rest = rest[1:]
    head = "\n\n".join(head_parts)
    kept: list[str] = []
    used = len(head)
    for entry in reversed(rest):
        chunk = entry if len(entry) <= entry_cap else entry[:entry_cap] + "\n...[trimmed]"
        if used + len(chunk) > budget:
            break
        kept.append(chunk)
        used += len(chunk)
    kept.reverse()
    return "\n\n".join([head] + kept)


async def run_agent_pipeline(task_id: str) -> None:
    async with AsyncSessionLocal() as db:
        result = await db.execute(select(Task).where(Task.id == task_id))
        task = result.scalar_one_or_none()
        if not task:
            return

        pipeline = await get_effective_pipeline(db)

        brand_context = ""
        if task.brand_id:
            b_res = await db.execute(select(BrandProfile).where(BrandProfile.id == task.brand_id))
            brand = b_res.scalar_one_or_none()
            if brand:
                brand_context = (
                    f"Brand Name: {brand.name} ({brand.industry})\n"
                    f"Target Audience: {brand.target_audience}\n"
                    f"Brand Voice: {brand.brand_voice}\n"
                    f"Core Offerings: {brand.core_offerings}\n"
                )

        # Fetch live webpage content if any URL is mentioned in title or brief
        verified_url_context = await fetch_url_context(f"{task.title} {task.description}")

        exec_res = await db.execute(
            select(AgentExecution)
            .where(AgentExecution.task_id == task.id, AgentExecution.status == "completed")
            .order_by(AgentExecution.step_order)
        )
        completed_execs = list(exec_res.scalars().all())
        completed_steps = {e.step_order for e in completed_execs}

        approved_res = await db.execute(
            select(Approval.id).where(Approval.task_id == task.id, Approval.status == "approved")
        )
        # approved once => finalizing, even if the server restarted and status was reset
        is_finalizing = task.status == "approved_to_finalize" or approved_res.first() is not None
        task.status = "running"
        await db.commit()

        brief_with_url = f"{task.description}{verified_url_context}"
        context_history: list[str] = [f"Task Title: {task.title}\nTask Brief: {brief_with_url}"]
        if brand_context:
            context_history.append(f"[Saved Brand Memory]:\n{brand_context}")
        for prev in completed_execs:
            if prev.output_payload and prev.output_payload.get("response"):
                role = prev.output_payload.get("role", prev.agent_name)
                context_history.append(f"[{role}]:\n{prev.output_payload['response']}")

        selected_set = set(task.selected_agents or [])

        current_exec_id = None
        last_output = ""
        current_step = None
        try:
            for spec in pipeline:
                if not spec.is_active and spec.step_order not in (9, 10):
                    continue
                # If per-mission agents were chosen, skip unselected worker steps (keep 9 & 10)
                if selected_set and spec.step_order not in (9, 10) and spec.name not in selected_set:
                    continue
                if spec.step_order in completed_steps:
                    continue
                if spec.step_order == 10 and not is_finalizing:
                    break

                web_intel = ""
                if spec.step_order in (2, 3):
                    query = (
                        f"{task.title} market trends keywords"
                        if spec.step_order == 2
                        else f"{task.title} SEO keywords search intent"
                    )
                    snippets = await search_web_snippets(query)
                    web_intel = f"\nLive Web Intelligence:\n{snippets}\n"

                if spec.step_order == 10:
                    recent_context = build_context(context_history, FINAL_BUDGET)
                else:
                    recent_context = build_context(context_history, CONTEXT_BUDGET)

                user_prompt = (
                    f"Project Goal: {task.title}\n"
                    f"Details: {brief_with_url}\n"
                    f"{web_intel}\n"
                    f"Pipeline Context:\n{recent_context}\n\n"
                    f"Produce your deliverable as {spec.role_title}."
                )

                execution = AgentExecution(
                    task_id=task.id,
                    agent_name=spec.name,
                    step_order=spec.step_order,
                    status="running",
                    input_payload={
                        "role": spec.role_title,
                        "used_web_search": bool(web_intel),
                        "used_url_fetch": bool(verified_url_context),
                        "used_brand_memory": bool(brand_context),
                        "max_tokens": spec.max_tokens,
                    },
                )
                db.add(execution)
                await db.commit()
                await db.refresh(execution)
                current_exec_id, current_step = execution.id, spec.step_order

                t0 = time.perf_counter()
                output_text = await ollama_service.generate(
                    spec.system_prompt,
                    user_prompt,
                    max_tokens=spec.max_tokens,
                    agent_key=spec.name,
                )
                elapsed_ms = int((time.perf_counter() - t0) * 1000)

                execution.status = "completed"
                execution.duration_ms = elapsed_ms
                execution.output_payload = {"role": spec.role_title, "response": output_text}
                await db.commit()

                context_history.append(f"[{spec.role_title}]:\n{output_text}")
                last_output = output_text

                if spec.step_order == 9:
                    approval = Approval(
                        task_id=task.id,
                        agent_name=spec.name,
                        action_summary=f"Approve campaign & deliverables for '{task.title}'",
                        proposed_data={"gatekeeper_brief": output_text},
                        status="pending",
                    )
                    db.add(approval)
                    task.status = "awaiting_approval"
                    await db.commit()
                    return

            task.final_output = last_output or (context_history[-1] if context_history else "")
            task.status = "completed"
            await db.commit()

            if task.webhook_url:
                await dispatch_webhook(
                    task.webhook_url,
                    {
                        "event": "craftloop.mission.completed",
                        "task_id": task.id,
                        "title": task.title,
                        "final_output": task.final_output,
                    },
                )

        except Exception as exc:
            logger.exception("Pipeline failed for task %s", task_id)
            await db.rollback()
            # remove the half-finished step so "Run / Resume" starts it cleanly (no duplicates)
            if current_exec_id is not None:
                await db.execute(
                    delete(AgentExecution).where(
                        AgentExecution.id == current_exec_id, AgentExecution.status == "running"
                    )
                )
            task = (await db.execute(select(Task).where(Task.id == task_id))).scalar_one()
            task.status = "failed"
            step = f" at step {current_step}" if current_step is not None else ""
            task.final_output = (
                f"Pipeline stopped{step}: {exc}\n\n"
                "Your completed steps are saved. Click 'Run / Resume' to continue from where it stopped."
            )
            await db.commit()
