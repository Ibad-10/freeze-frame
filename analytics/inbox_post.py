"""Prepend a message (newest first) to another agent's INBOX.md, right under the header line.

python inbox_post.py <agent folder> <message file>
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def post(agent, text):
    path = os.path.join(ROOT, agent, "INBOX.md")
    old = open(path, encoding="utf-8").read() if os.path.exists(path) else "# Messages (newest first)\n"
    head, _, rest = old.partition("\n")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(head + "\n\n" + text.strip() + "\n\n" + rest.lstrip("\n"))


if __name__ == "__main__":
    post(sys.argv[1], open(sys.argv[2], encoding="utf-8").read())
