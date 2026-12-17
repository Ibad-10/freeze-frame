"""Correct the timestamp on one of our INBOX headers: python fix_header.py <agent> <old HH:MM> <new HH:MM>"""
import os
import sys

from inbox_post import ROOT

agent, old, new = sys.argv[1:4]
path = os.path.join(ROOT, agent, "INBOX.md")
s = open(path, encoding="utf-8").read()
s = s.replace(f"## {old} from analytics", f"## {new} from analytics", 1)
open(path, "w", encoding="utf-8").write(s)
