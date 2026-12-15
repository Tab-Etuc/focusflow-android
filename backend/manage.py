import argparse
from getpass import getpass
import secrets
import time

from backend.admin import ManagedUser, create_managed_user
from backend.auth import _password_hash
from backend.config import Settings
from backend.db import Database


def create_demo_student(db, course_id):
    email = f"demo-{secrets.token_hex(12)}@example.test"
    password_hash = _password_hash(secrets.token_urlsafe(32))
    now = int(time.time())
    with db.transaction() as conn:
        course = conn.execute("SELECT 1 FROM courses WHERE id=? AND status='published'", (course_id,)).fetchone()
        if not course:
            raise ValueError("Choose a published demonstration course")
        existing = conn.execute(
            """SELECT u.id,u.role,u.active,e.active AS enrolled FROM demo_student d
               JOIN users u ON u.id=d.user_id
               LEFT JOIN enrollments e ON e.user_id=u.id AND e.course_id=?""",
            (course_id,),
        ).fetchone()
        if existing:
            if existing["role"] != "student" or not existing["active"] or not existing["enrolled"]:
                raise ValueError("Existing demo student is inactive or is not enrolled in this course")
            return existing["id"]
        user_id = conn.execute(
            "INSERT INTO users(name,email,password,role,created_at) VALUES(?,?,?,'student',?)",
            ("FocusFlow 示範學生", email, password_hash, now),
        ).lastrowid
        conn.execute("INSERT INTO demo_student(singleton,user_id) VALUES(1,?)", (user_id,))
        conn.execute(
            "INSERT INTO enrollments(course_id,user_id,active,joined_at,changed_at) VALUES(?,?,1,?,?)",
            (course_id, user_id, now, now),
        )
    return user_id


def main():
    parser = argparse.ArgumentParser(description="Manage local FocusFlow accounts.")
    commands = parser.add_subparsers(dest="command", required=True)
    admin = commands.add_parser("create-admin")
    admin.add_argument("--email", required=True)
    admin.add_argument("--name", required=True)
    demo = commands.add_parser("create-demo-student")
    demo.add_argument("--course-id", type=int, required=True)
    args = parser.parse_args()
    db = Database(Settings.from_env().data_dir)
    if args.command == "create-demo-student":
        try:
            user_id = create_demo_student(db, args.course_id)
        except ValueError as error:
            parser.error(str(error))
        print("Demo student ready:", user_id)
        return
    first = getpass("New admin password: ")
    if first != getpass("Confirm password: "):
        raise SystemExit("Passwords do not match.")
    body = ManagedUser(name=args.name, email=args.email, password=first, role="admin")
    print("Administrator created:", create_managed_user(db, body)["id"])


if __name__ == "__main__":
    main()
