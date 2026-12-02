from sqlalchemy import select
from app.database.session import AsyncSessionLocal
from app.models.domain import BrandProfile, Task, AgentExecution, Approval
from app.agents.registry import AGENT_PIPELINE
from app.services.ollama_service import ollama_service
from app.tools.web_search import search_web_snippets


async def run_agent_pipeline(task_id: str) -> None:
    async with AsyncSessionLocal() as db:
        result = await db.execute(select(Task).where(Task.id == task_id))
        task = result.scalar_one_or_none()
        if not task:
            return

        # Load Brand Memory if attached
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

        # Check existing completed executions so retries resume cleanly
        exec_res = await db.execute(
            select(AgentExecution)
            .where(AgentExecution.task_id == task.id, AgentExecution.status == "completed")
            .order_by(AgentExecution.step_order)
        )
        completed_execs = list(exec_res.scalars().all())
        completed_steps = {e.step_order for e in completed_execs}

        is_finalizing = task.status == "approved_to_finalize"
        task.status = "running"
        await db.commit()

        context_history: list[str] = [f"Task Title: {task.title}\nTask Brief: {task.description}"]
        if brand_context:
            context_history.append(f"[Saved Brand Memory]:\n{brand_context}")
        for prev in completed_execs:
            if prev.output_payload and prev.output_payload.get("response"):
                role = prev.output_payload.get("role", prev.agent_name)
                context_history.append(f"[{role}]:\n{prev.output_payload['response']}")

        try:
            for spec in AGENT_PIPELINE:
                if spec.step_order in completed_steps:
                    continue
                if spec.step_order == 10 and not is_finalizing:
                    break

                # Live Web Research Tool for Market Researcher (Step 2) & SEO Strategist (Step 3)
                web_intel = ""
                if spec.step_order in (2, 3):
                    query = f"{task.title} market trends keywords" if spec.step_order == 2 else f"{task.title} SEO keywords search intent"
                    snippets = await search_web_snippets(query)
                    web_intel = f"\nLive Web Intelligence:\n{snippets}\n"

                recent_context = "\n\n".join(context_history[-4:])
                user_prompt = (
                    f"Project Goal: {task.title}\n"
                    f"Details: {task.description}\n"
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
                        "used_brand_memory": bool(brand_context),
                    },
                )
                db.add(execution)
                await db.commit()
                await db.refresh(execution)

                output_text = await ollama_service.generate(spec.system_prompt, user_prompt)

                execution.status = "completed"
                execution.output_payload = {"role": spec.role_title, "response": output_text}
                await db.commit()

                context_history.append(f"[{spec.role_title}]:\n{output_text}")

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

            task.final_output = context_history[-1] if context_history else ""
            task.status = "completed"
            await db.commit()

        except Exception as exc:
            task.status = "failed"
            task.final_output = f"Pipeline error: {exc}"
            await db.commit()
