"""
JSON-RPC обработчики файловой подсистемы ядра (`files.*`).
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from pyferro2.core.constants import USER_ROLE, admRole
from pyferro2.core.session_data import SessionData
from pyferro2.files.models import StoredFile
from pyferro2.files.storage import FileStorage
from pyferro2.rpc.errors import ForbiddenError, InvalidParamsError, RpcError
from pyferro2.rpc.router import RpcRouter

if TYPE_CHECKING:
    from pyferro2.server.tokens import TokenManager

_AUTHENTICATED_ROLES = (USER_ROLE, admRole.admin.value)


def register_file_rpc(
    router: RpcRouter,
    storage: FileStorage,
    token_manager: TokenManager,
) -> None:
    """Регистрирует стандартные RPC-методы работы с файлами (`files.*`) в указанном роутере."""

    class files:
        @router.rpc_method(role=_AUTHENTICATED_ROLES)
        async def init_upload(session_data: SessionData) -> dict[str, Any]:
            try:
                tx = await storage.init_upload_async(creator_id=session_data.user_id)
            except ValueError as exc:
                raise InvalidParamsError(str(exc)) from exc
            return {
                "status": "ready",
                "folder_hash": tx.folder_hash,
                "upload_url": f"/upload?folder={tx.folder_hash}",
            }

        @router.rpc_method(role=_AUTHENTICATED_ROLES)
        async def commit(
            session_data: SessionData,
            db: AsyncSession,
            folder_hash: str,
            is_public: bool | None = None,
        ) -> dict[str, Any]:
            if not folder_hash:
                raise InvalidParamsError("Параметр 'folder_hash' не может быть пустым")
            effective_public = storage.default_file_public if is_public is None else bool(is_public)
            try:
                records = await storage.commit_upload(
                    db=db,
                    folder_hash=folder_hash,
                    creator_id=session_data.user_id,
                    is_public=effective_public,
                )
            except PermissionError as exc:
                raise ForbiddenError(str(exc)) from exc
            except ValueError as exc:
                raise InvalidParamsError(str(exc)) from exc

            return {
                "status": "committed",
                "folder_hash": folder_hash,
                "files": [r.to_dict() for r in records],
            }

        @router.rpc_method(role=_AUTHENTICATED_ROLES)
        async def rollback(session_data: SessionData, folder_hash: str) -> dict[str, Any]:
            if not folder_hash:
                raise InvalidParamsError("Параметр 'folder_hash' не может быть пустым")
            tx = await storage.get_transaction_async(folder_hash)
            if tx is not None and not session_data.is_admin and tx.creator_id != session_data.user_id:
                raise ForbiddenError("Нельзя отменить чужую транзакцию загрузки")
            aborted = await storage.rollback_upload_async(folder_hash)
            return {"status": "aborted" if aborted else "not_found", "folder_hash": folder_hash}

        @router.rpc_method(role=_AUTHENTICATED_ROLES)
        async def list_my(
            session_data: SessionData,
            db: AsyncSession,
            page: int = 1,
            limit: int = 50,
        ) -> list[dict[str, Any]]:
            offset = (max(1, page) - 1) * min(max(1, limit), 200)
            stmt = (
                select(StoredFile)
                .where(StoredFile.creator_id == session_data.user_id)
                .order_by(StoredFile.id.desc())
                .offset(offset)
                .limit(min(max(1, limit), 200))
            )
            rows = (await db.execute(stmt)).scalars().all()
            return [r.to_dict() for r in rows]

        @router.rpc_method(role=_AUTHENTICATED_ROLES)
        async def delete(
            session_data: SessionData,
            db: AsyncSession,
            file_id: int,
        ) -> dict[str, Any]:
            try:
                deleted = await storage.delete_file(db=db, file_id=file_id, session_data=session_data)
            except PermissionError as exc:
                raise ForbiddenError(str(exc)) from exc
            if not deleted:
                raise RpcError(f"Файл с id={file_id} не найден", code=-32004)
            return {"deleted": True, "id": file_id}

        @router.rpc_method(role=_AUTHENTICATED_ROLES)
        async def get_download_token(
            session_data: SessionData,
            db: AsyncSession,
            file_id: int,
            ttl_seconds: int = 3600,
        ) -> dict[str, Any]:
            record = (
                await db.execute(select(StoredFile).where(StoredFile.id == file_id))
            ).scalar_one_or_none()
            if record is None:
                raise RpcError(f"Файл с id={file_id} не найден", code=-32004)
            if not record.is_public and not session_data.is_admin and record.creator_id != session_data.user_id:
                raise ForbiddenError("Нет прав на скачивание приватного файла")

            if int(ttl_seconds) <= 0:
                raise InvalidParamsError("Параметр 'ttl_seconds' должен быть положительным")
            capped_ttl = min(int(ttl_seconds), storage.max_file_token_ttl)

            token = token_manager.issue_file_token(file_id=record.id, ttl_seconds=capped_ttl)
            return {
                "id": record.id,
                "token": token,
                "download_url": f"{record.url}?token={token}",
            }
