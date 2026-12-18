import getpass
from server import connect, generate_password_hash

name = input("User name: ").strip()
pw = getpass.getpass("New password (6 or more): ")
if len(pw) < 6:
    raise SystemExit("Too short")
with connect() as c:
    done = c.execute("UPDATE users SET pw=?, active=1, role='admin' WHERE username=?",
                     (generate_password_hash(pw), name)).rowcount
print("Password changed; this user is now an admin." if done else "No such user.")
