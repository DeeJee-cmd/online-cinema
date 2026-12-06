import asyncio
import sys

from crud import activate_user, create_user, get_user_by_email
from crud import set_user_role
from database import SessionLocal
from dependencies import ADMIN_ROLE
from schemas import UserCreate


async def main(email: str, password: str) -> None:
    async with SessionLocal() as db:
        user = await get_user_by_email(db, email)
        if user is None:
            user = await create_user(
                db,
                UserCreate(email=email, password=password),
                is_active=True,
            )
        else:
            await activate_user(db, user)
        await set_user_role(db, user, ADMIN_ROLE)
        print(f"{email} is now an active admin")


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1], sys.argv[2]))
