from sqlalchemy import select
from app.database.session import AsyncSessionLocal
from app.models.domain import Task, AgentExecution, Approval
from app.agents.registry import AGENT_PIPELINE
from app.services.ollama_service import ollama_service


async def run_agent_pipeline(task_id: str) -> None:
    async with AsyncSessionLocal() as db:
        result = await db.execute(select(Task).where(Task.id == task_id))
        task = result.scalar_one_or_none()
        if not task:
            return

        task.status = "running"
        await db.commit()

        context_history: list[str] = [f"Task Title: {task.title}\nTask Brief: {task.description}"]

        try:
            for spec in AGENT_PIPELINE:
                if spec.step_order == 10 and task.status != "approved_to_finalize":
                    break

                recent_context = "\n\n".join(context_history[-3:])
                user_prompt = (
                    f"Project Goal: {task.title}\n"
                    f"Details: {task.description}\n\n"
                    f"Recent Pipeline Context:\n{recent_context}\n\n"
                    f"Produce your deliverable as {spec.role_title}."
                )

                execution = AgentExecution(
                    task_id=task.id,
                    agent_name=spec.name,
                    step_order=spec.step_order,
                    status="running",
                    input_payload={"role": spec.role_title, "prompt_preview": user_prompt[:500]},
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
