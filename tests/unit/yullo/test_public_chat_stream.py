import uuid
from types import SimpleNamespace

import pytest

from app.yullo.api.public import stream_aura_chat
from app.yullo.schemas.inference import AuraInferenceRequest


_VISITOR = SimpleNamespace(id=uuid.uuid4())


class _Runtime:
    async def __call__(self, _request, **session):
        assert session == {"user_id": _VISITOR.id, "guest_token": None}
        yield '{"type":"message.start","messageId":"m1"}\n'
        yield '{"type":"message.done"}\n'


class _DB:
    def __init__(self, space_id):
        self.space = SimpleNamespace(
            id=space_id, owner_user_id=uuid.uuid4(), active=True,
            product="yullo", status="live", slug="studio",
        )

    async def execute(self, _statement):
        extension = SimpleNamespace(lifecycle_status="live", parent_space_id=None)
        return SimpleNamespace(first=lambda: (self.space, extension))

    async def scalar(self, _statement):
        return SimpleNamespace(yullo_user_id=_VISITOR.id, guest_token_hash=None)

    async def scalars(self, _statement):
        return SimpleNamespace(all=lambda: [])


@pytest.mark.asyncio
async def test_public_chat_frames_runtime_json_as_sse():
    space_id = uuid.uuid4()
    session_id = uuid.uuid4()
    request = AuraInferenceRequest(
        space_id=space_id,
        session_id=str(session_id),
        message="Hello",
    )

    response = await stream_aura_chat(
        space_id=space_id,
        session_id=session_id,
        request=request,
        db=_DB(space_id),
        chat=_Runtime(),
        user=_VISITOR,
    )
    chunks = [chunk async for chunk in response.body_iterator]

    assert chunks == [
        'data: {"type":"message.start","messageId":"m1"}\n\n',
        'data: {"type":"message.done"}\n\n',
    ]
