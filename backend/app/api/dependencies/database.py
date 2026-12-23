from typing import Callable, Type
from databases import Database

from fastapi import Depends
from starlette.requests import Request

from app.core.errors import ServiceUnavailableError, UNAVAILABLE_DETAIL
from app.db.repositories.base import BaseRepository
from app.db.tasks import try_connect


async def get_database(request: Request) -> Database:
    # A query on a Database that never connected is a bare AssertionError, so
    # an outage is caught here, before any repository exists.
    if not await try_connect(request.app):
        raise ServiceUnavailableError(UNAVAILABLE_DETAIL)
    return request.app.state._db


def get_repository(Repo_type: Type[BaseRepository]) -> Callable:
    def get_repo(db: Database = Depends(get_database)) -> Type[BaseRepository]:
        return Repo_type(db)

    return get_repo
