from flask import current_app as app


class WishlistItem:
    def __init__(self, id, uid, pid, time_added, name=None, price=None):
        self.id = id
        self.uid = uid
        self.pid = pid
        self.time_added = time_added
        self.name = name
        self.price = price

    @staticmethod
    def get_all_by_uid(uid):
        rows = app.db.execute("""
SELECT w.id, w.uid, w.pid, w.time_added, p.name, p.price
FROM Wishes w JOIN Products p ON p.id=w.pid
WHERE w.uid = :uid
ORDER BY w.time_added DESC, w.id DESC
""", uid=uid)
        return [WishlistItem(*row) for row in rows]

    @staticmethod
    def add(uid, pid):
        # INSERT ... SELECT also handles a missing product without an invalid FK.
        rows = app.db.execute("""
INSERT INTO Wishes (uid, pid)
SELECT :uid, id FROM Products WHERE id = :pid
RETURNING id
""", uid=uid, pid=pid)
        return rows[0][0] if rows else None
