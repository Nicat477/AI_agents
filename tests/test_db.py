import asyncio
from core.db import init_db
from core.task_store import create_task, update_status, get_task


async def test():
    await init_db()

    task = await create_task(
        task_type="test",
        target_agent="director",
        description="task_store test",
    )
    print(f"Yaradıldı: id={task.id[:8]} status={task.status}")

    task = await update_status(task.id, "dispatched", actor="test_script", note="director göndərdi")
    print(f"Yeniləndi: status={task.status}")

    fetched = await get_task(task.id)
    print(f"Oxundu: id={fetched.id[:8]} status={fetched.status}")


if __name__ == "__main__":
    asyncio.run(test())
