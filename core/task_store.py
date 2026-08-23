from sqlalchemy import select
from core.db import async_session
from core.models import Task, TaskLog


async def create_task(task_type: str, target_agent: str, description: str,
                       source_agent: str | None = None,
                       parent_task_id: str | None = None,
                       payload: str | None = None) -> Task:
    async with async_session() as session:
        task = Task(
            type=task_type,
            target_agent=target_agent,
            description=description,
            source_agent=source_agent,
            parent_task_id=parent_task_id,
            payload=payload,
        )
        session.add(task)
        await session.commit()
        await session.refresh(task)

        await _log(session, task.id, None, task.status, actor="system", note="task yaradıldı")
        return task


async def update_status(task_id: str, new_status: str, actor: str, note: str | None = None) -> Task:
    async with async_session() as session:
        result = await session.execute(select(Task).where(Task.id == task_id))
        task = result.scalar_one()
        old_status = task.status
        task.status = new_status
        if new_status == "rejected":
            task.rejection_count += 1
        await session.commit()
        await session.refresh(task)

        await _log(session, task.id, old_status, new_status, actor=actor, note=note)
        return task


async def get_task(task_id: str) -> Task | None:
    async with async_session() as session:
        result = await session.execute(select(Task).where(Task.id == task_id))
        return result.scalar_one_or_none()


async def _log(session, task_id: str, from_status: str | None, to_status: str,
                actor: str, note: str | None = None):
    log = TaskLog(
        task_id=task_id,
        from_status=from_status,
        to_status=to_status,
        actor=actor,
        note=note,
    )
    session.add(log)
    await session.commit()
