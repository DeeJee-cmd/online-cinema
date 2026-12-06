from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from crud import get_user, set_user_role
from database import get_db
from dependencies import ADMIN_ROLE, require_admin
from models import User
from schemas import UserRead

router = APIRouter()


@router.post("/users/{user_id}/make_admin", response_model=UserRead)
async def make_admin(
        user_id: int,
        db: AsyncSession = Depends(get_db),
        admin: User = Depends(require_admin),
):
    user = await get_user(db, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")
    return await set_user_role(db, user, ADMIN_ROLE)
