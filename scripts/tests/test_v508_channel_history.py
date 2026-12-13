"""Exercise both channel listings against actual SQL ordering and ties."""
import sqlite3

import pytest

from lib import agent_gateway_api, identity_api


@pytest.fixture
def history(monkeypatch):
    db = sqlite3.connect(":memory:")
    db.row_factory = sqlite3.Row
    db.executescript("""
        CREATE TABLE CX_CHANNEL_MESSAGES (
            MESSAGE_ID TEXT PRIMARY KEY, CREATED_AT INTEGER, CHANNEL_ID TEXT DEFAULT 'main',
            PRINCIPAL_ID TEXT DEFAULT 'writer', THREAD_TYPE TEXT DEFAULT 'PUBLIC',
            THREAD_ID TEXT, REDACTED_AT TEXT, BODY_TEXT TEXT, MESSAGE_TYPE TEXT, REFERENCE_JSON TEXT);
        CREATE TABLE CX_PRINCIPALS (PRINCIPAL_ID TEXT, DISPLAY_NAME TEXT, PRINCIPAL_TYPE TEXT, STATUS TEXT);
        INSERT INTO CX_PRINCIPALS VALUES ('writer','Writer','HUMAN','ACTIVE');
        CREATE TABLE CX_CHANNEL_MEMBERS (CHANNEL_ID TEXT, PRINCIPAL_ID TEXT, STATUS TEXT, VALID_UNTIL TEXT);
        INSERT INTO CX_CHANNEL_MEMBERS VALUES ('main','reader','ACTIVE',NULL);
        CREATE TABLE CX_CHANNEL_THREAD_MEMBERS (THREAD_ID TEXT, PRINCIPAL_ID TEXT, STATUS TEXT, VALID_UNTIL TEXT);
    """)
    monkeypatch.setattr(identity_api, "_assert_channel_member", lambda p, c: None)
    monkeypatch.setattr(identity_api, "_dialect", lambda: "pg")
    monkeypatch.setattr(identity_api.connection, "DATABASE_DIALECT", "pg", raising=False)
    monkeypatch.setattr(identity_api.connection, "execute_query", lambda sql, args: db.execute(sql, args).fetchall())
    try:
        yield db
    finally:
        db.close()


@pytest.mark.parametrize("listing", [identity_api.list_channel_messages, agent_gateway_api.list_channel_events])
@pytest.mark.parametrize("size", [24, 25, 26, 27, 51])
def test_read_history_while_new_messages_arrive(history, listing, size):
    rows = [(f"msg-{i * 31 % 53:02}", i // 4) for i in range(size)]
    history.executemany("INSERT INTO CX_CHANNEL_MESSAGES(MESSAGE_ID, CREATED_AT) VALUES (?,?)", rows)
    expected = [key for key, stamp in sorted(rows, key=lambda pair: pair[::-1], reverse=True)]
    found = []
    for page in range(5):
        result = listing("reader", "main", limit=25, before=found[-1] if found else "")
        if not result:
            break
        found.extend(row["message_id"] for row in result)
        if page == 0:
            history.execute("INSERT INTO CX_CHANNEL_MESSAGES(MESSAGE_ID,CREATED_AT) VALUES ('a',100)")
    assert found == expected


@pytest.mark.parametrize("listing", [identity_api.list_channel_messages, agent_gateway_api.list_channel_events])
def test_unavailable_anchor_ends_page(history, listing):
    history.executescript("""
        INSERT INTO CX_CHANNEL_MESSAGES(MESSAGE_ID, CREATED_AT) VALUES ('a',1);
        INSERT INTO CX_CHANNEL_MESSAGES(MESSAGE_ID, CREATED_AT, CHANNEL_ID) VALUES ('other',2,'other');
        INSERT INTO CX_CHANNEL_MESSAGES(MESSAGE_ID, CREATED_AT, REDACTED_AT) VALUES ('redacted',3,'now');
        INSERT INTO CX_CHANNEL_MESSAGES(MESSAGE_ID, CREATED_AT, THREAD_TYPE, THREAD_ID) VALUES ('private',4,'DIRECT','t');
    """)
    assert [r["message_id"] for r in listing("reader", "main")] == ["a"]
    for key in ("other", "redacted", "private", "unknown"):
        assert listing("reader", "main", before=key) == []
    history.execute("INSERT INTO CX_CHANNEL_THREAD_MEMBERS VALUES ('t','reader','ACTIVE',NULL)")
    assert [r["message_id"] for r in listing("reader", "main", before="private")] == ["a"]


def test_combined_time_window_keeps_forward_order(history):
    history.executemany("INSERT INTO CX_CHANNEL_MESSAGES(MESSAGE_ID, CREATED_AT) VALUES (?,?)",
                        [("d",1), ("c",2), ("b",3), ("a",4)])
    result = identity_api.list_channel_messages("reader", "main", before="a", after=1)
    assert [row["message_id"] for row in result] == ["c", "b"]


def test_gateway_history_across_member_channels(history):
    history.executescript("""
        INSERT INTO CX_CHANNEL_MEMBERS VALUES ('second','reader','ACTIVE',NULL);
        INSERT INTO CX_CHANNEL_MESSAGES(MESSAGE_ID,CREATED_AT,CHANNEL_ID)
            VALUES ('a',1,'main'),('b',2,'second'),('c',3,'main');
    """)
    events = agent_gateway_api.list_channel_events
    assert [r["message_id"] for r in events("reader", before="b")] == ["a"]
    history.execute("UPDATE CX_CHANNEL_MEMBERS SET STATUS='INACTIVE' WHERE CHANNEL_ID='second'")
    assert events("reader", before="b") == []
