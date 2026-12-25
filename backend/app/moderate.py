"""For whoever runs the server: look at what people reported, and decide.

npm run moderate                      lists reported recipes and comments
npm run moderate -- hide  <id>        hides one
npm run moderate -- show  <id>        shows it again and clears its reports
"""

import sys

import psycopg
from psycopg import sql

from .config import settings

LIST = """
    SELECT x.id, x.what, x.name, x.words, x.hidden_at IS NOT NULL AS hidden, array_agg(r.reason ORDER BY r.id) AS reasons
    FROM (SELECT p.id, 'recipe' AS what, c.name, p.guide->>'title' AS words, p.hidden_at, p.id AS post_id, NULL::uuid AS rating_id
          FROM posts p JOIN cooks c ON c.id = p.cook_id
          UNION ALL SELECT t.id, 'comment', c.name, t.body, t.hidden_at, t.post_id, t.id
          FROM ratings t JOIN cooks c ON c.id = t.cook_id) x
    JOIN reports r ON r.post_id = x.post_id AND r.rating_id IS NOT DISTINCT FROM x.rating_id
    GROUP BY 1, 2, 3, 4, 5, x.post_id ORDER BY hidden DESC, count(*) DESC"""


def decide(conn: psycopg.Connection, action: str, target: str) -> bool:
    when = sql.SQL("now()" if action == "hide" else "NULL")
    changed = 0
    for table in ("posts", "ratings"):
        update = sql.SQL("UPDATE {} SET hidden_at = {} WHERE id = %s").format(sql.Identifier(table), when)
        changed += conn.execute(update, [target]).rowcount
    if action == "show":
        conn.execute("DELETE FROM reports WHERE rating_id = %s OR (post_id = %s AND rating_id IS NULL)", [target, target])
    return changed > 0


def main(args: list[str]) -> None:
    s = settings()
    with psycopg.connect(host=s.db_host, port=s.db_port, dbname=s.db_name, user=s.db_owner,
                         password=s.db_owner_password.get_secret_value()) as conn:
        if len(args) == 2 and args[0] in ("hide", "show"):
            print("Done." if decide(conn, *args) else "Nothing has that id.")
        elif args:
            print(__doc__)
        else:
            found = conn.execute(LIST).fetchall()
            for id_, what, name, words, hidden, reasons in found:
                print(f"{id_}  {what} by {name}{' (hidden)' if hidden else ''}: {words!r}\n    " + "\n    ".join(map(repr, reasons)))
            print(f"{len(found)} reported.")


if __name__ == "__main__":
    main(sys.argv[1:])
