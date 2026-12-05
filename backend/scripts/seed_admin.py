import argparse

from sqlalchemy import select

from app.core.database import SessionLocal
from app.core.security import hash_password
from app.models import User, UserRole


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("email")
    parser.add_argument("password")
    parser.add_argument("--name", default="Администратор")
    parser.add_argument(
        "--role", choices=[role.value for role in UserRole], default=UserRole.ADMIN.value
    )
    args = parser.parse_args()
    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.email == args.email.lower()))
        if user is None:
            user = User(
                email=args.email.lower(),
                display_name=args.name,
                password_hash=hash_password(args.password),
                role=UserRole(args.role),
            )
            db.add(user)
        else:
            user.role = UserRole(args.role)
            user.password_hash = hash_password(args.password)
            user.is_active = True
        db.commit()
        print(user.id)


if __name__ == "__main__":
    main()
