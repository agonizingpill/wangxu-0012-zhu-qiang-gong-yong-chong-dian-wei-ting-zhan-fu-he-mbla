"""Record charger maintenance that must be excluded from customer idle evidence."""
from domain.charge_bays import find_bay
from domain.plug_sessions import assert_evidence_open, touch_evidence


def book(conn, bay_code, block):
    find_bay(conn, bay_code, lock=True)
    affected = conn.execute(
        """
        SELECT code FROM plug_sessions WHERE bay_code=%s
        AND connected_at<%s AND unplugged_at>%s ORDER BY code FOR UPDATE
        """, (bay_code, block.ended_at, block.started_at),
    ).fetchall()
    for session in affected:
        assert_evidence_open(conn, session["code"])
    registered = conn.execute(
        """
        INSERT INTO service_blocks(reference,bay_code,started_at,ended_at,category)
        VALUES (%s,%s,%s,%s,%s) RETURNING *
        """, (block.reference, bay_code, block.started_at, block.ended_at, block.category),
    ).fetchone()
    for session in affected:
        touch_evidence(conn, session["code"])
    return {**registered, "invalidated_sessions": [row["code"] for row in affected]}


def during(conn, bay_code, from_at=None, to_at=None):
    if from_at is not None:
        return conn.execute(
            """
            SELECT * FROM service_blocks WHERE bay_code=%s AND started_at<%s AND ended_at>%s
            ORDER BY started_at,reference
            """, (bay_code, to_at, from_at),
        ).fetchall()
    return conn.execute(
        "SELECT * FROM service_blocks WHERE bay_code=%s ORDER BY started_at DESC,reference LIMIT 50",
        (bay_code,),
    ).fetchall()
