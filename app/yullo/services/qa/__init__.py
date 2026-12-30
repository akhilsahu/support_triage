"""Q&A storage boundary. The host supplies authorized Space and actor IDs."""
from typing import Protocol
from uuid import UUID


class Board(Protocol):
    async def settings(self, space: UUID, *, lock: bool = False) -> dict:
        ...

    async def configure(self, space: UUID, revision: int, enabled: bool, ranking: str) -> None:
        ...

    async def threads(
        self,
        space: UUID,
        actor: UUID | None,
        owner: UUID,
        manage: bool,
        ranking: str,
        offset: int,
        search: str,
    ) -> dict:
        ...

    async def create(
        self,
        space: UUID,
        actor: UUID,
        owner: UUID,
        post: UUID,
        parent: UUID | None,
        kind: str,
        body: str,
    ) -> None:
        ...

    async def vote(self, space: UUID, actor: UUID, post: UUID, value: int) -> None:
        ...

    async def change(
        self,
        space: UUID,
        actor: UUID,
        owner: UUID,
        post: UUID,
        revision: int,
        action: str,
        body: str | None,
    ) -> None:
        ...
