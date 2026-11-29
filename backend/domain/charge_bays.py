"""Register connector capacity and the local garage's demo idle-rate schedule."""
from core.errors import DomainError


def register(conn, bay):
    return conn.execute(
        """
        INSERT INTO charge_bays(code,site,connector,max_kw,idle_rate_cents)
        VALUES (%s,%s,%s,%s,%s) RETURNING *
        """,
        (bay.code, bay.site, bay.connector, bay.max_kw, bay.idle_rate_cents),
    ).fetchone()


def find_bay(conn, code, *, lock=False):
    query = "SELECT * FROM charge_bays WHERE code=%s"
    if lock:
        query += " FOR UPDATE"
    row = conn.execute(query, (code,)).fetchone()
    if row is None:
        raise DomainError(404, "Charge bay not found")
    return row


def inventory(conn):
    return conn.execute(
        """
        SELECT b.*, COUNT(s.code) AS recorded_sessions
        FROM charge_bays b LEFT JOIN plug_sessions s ON s.bay_code=b.code
        GROUP BY b.code ORDER BY b.site,b.code
        """
    ).fetchall()
