import argparse
from getpass import getpass

from backend.admin import ManagedUser, create_managed_user
from backend.config import Settings
from backend.db import Database


def main():
    parser=argparse.ArgumentParser(description="Manage local FocusFlow accounts.")
    parser.add_argument("command",choices=["create-admin"])
    parser.add_argument("--email",required=True)
    parser.add_argument("--name",required=True)
    args=parser.parse_args()
    first=getpass("New admin password: ")
    if first!=getpass("Confirm password: "):
        raise SystemExit("Passwords do not match.")
    body=ManagedUser(name=args.name,email=args.email,password=first,role="admin")
    db=Database(Settings.from_env().data_dir)
    user=create_managed_user(db,body)
    print("Administrator created:",user["id"])


if __name__=="__main__":
    main()
