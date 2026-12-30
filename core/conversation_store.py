from sqlalchemy import select

from core.db import async_session
from core.models import Conversation


async def get_conversation(conversation_key: str) -> Conversation | None:
    async with async_session() as session:
        result = await session.execute(
            select(Conversation).where(Conversation.conversation_key == conversation_key)
        )
        return result.scalar_one_or_none()


async def save_conversation(
    *,
    conversation_key: str,
    channel: str,
    agent: str,
    interaction_id: str | None,
    task_id: str | None = None,
    task_description: str | None = None,
    status: str = "active",
) -> Conversation:
    """Söhbəti yaradır və ya son LLM interaction ID-si ilə yeniləyir."""
    async with async_session() as session:
        result = await session.execute(
            select(Conversation).where(Conversation.conversation_key == conversation_key)
        )
        conversation = result.scalar_one_or_none()

        if conversation is None:
            conversation = Conversation(
                conversation_key=conversation_key,
                channel=channel,
                agent=agent,
                interaction_id=interaction_id,
                task_id=task_id,
                task_description=task_description,
                status=status,
            )
            session.add(conversation)
        else:
            conversation.channel = channel
            conversation.agent = agent
            conversation.interaction_id = interaction_id
            conversation.status = status
            if task_id is not None:
                conversation.task_id = task_id
            if task_description is not None:
                conversation.task_description = task_description

        await session.commit()
        await session.refresh(conversation)
        return conversation


async def delete_conversation(conversation_key: str) -> None:
    async with async_session() as session:
        result = await session.execute(
            select(Conversation).where(Conversation.conversation_key == conversation_key)
        )
        conversation = result.scalar_one_or_none()
        if conversation is not None:
            await session.delete(conversation)
            await session.commit()
