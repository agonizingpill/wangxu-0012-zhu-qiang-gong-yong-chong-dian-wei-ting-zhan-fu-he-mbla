"""Install the Sluice Garage demo receipts and the immutable early-shift evidence."""
from datetime import datetime, timedelta

from domain.contracts import TICK_SECONDS

START = datetime.fromisoformat("2026-11-26T08:30:00+08:00")
DEMO_TICKS = (
    (563, 300), (8, 8), (590, 291), (546, 286), (598, 298), (571, 300),
    (420, 200), (6, 1), (9, 5), (12, 12), (7, 4), (4, 0),
)


def seed(conn):
    conn.execute(
        """
        INSERT INTO charge_bays(code,site,connector,max_kw,idle_rate_cents) VALUES
            ('SL-A03','石闸公用停车库东口','type2',7.40,16),
            ('SL-B11','石闸公用停车库西口','gbt_ac',11,12)
        ON CONFLICT (code) DO NOTHING
        """
    )
    conn.execute(
        """
        INSERT INTO plug_sessions(code,bay_code,receipt_ref,connected_at,unplugged_at,evidence_revision)
        VALUES ('PLUG-0830','SL-A03','RECEIPT-8340',%s,%s,3)
        ON CONFLICT (code) DO NOTHING
        """, (START, START + timedelta(hours=1)),
    )
    conn.execute(
        """
        INSERT INTO gate_witnesses(session_code,arrival_ticket,departure_ticket,entered_at,exited_at,recorded_by)
        VALUES ('PLUG-0830','E-0827','X-0936',%s,%s,'operator')
        ON CONFLICT (session_code) DO NOTHING
        """, (START - timedelta(minutes=3), START + timedelta(minutes=66)),
    )
    with conn.cursor() as cursor:
        cursor.executemany(
            """
            INSERT INTO meter_ticks(session_code,tick_at,watt_hours,active_seconds,export_ref)
            VALUES ('PLUG-0830',%s,%s,%s,'lane-a03-0830.csv')
            ON CONFLICT (session_code,tick_at) DO NOTHING
            """,
            [(START + timedelta(seconds=TICK_SECONDS * i), *pair) for i, pair in enumerate(DEMO_TICKS)],
        )
    conn.execute(
        """
        INSERT INTO service_blocks(reference,bay_code,started_at,ended_at,category)
        VALUES ('LOAD-0900','SL-A03',%s,%s,'load_test')
        ON CONFLICT (reference) DO NOTHING
        """, (START + timedelta(minutes=30), START + timedelta(minutes=35)),
    )
    conn.execute(
        """
        INSERT INTO idle_disputes(reference,session_code,billed_idle_minutes,opened_by,reason)
        VALUES ('CASE-8340','PLUG-0830',35,'operator','单据把充电暂停与 09:00 负载自检计入停占')
        ON CONFLICT (reference) DO NOTHING
        """
    )
