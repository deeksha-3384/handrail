from backend.app.tools import TOOLS, get_tool


def test_catalogue_has_the_eight_contract_tools():
    assert set(TOOLS) == {
        "gmail_list_messages", "gmail_read_message", "gmail_create_draft", "gmail_send_message",
        "calendar_list_events", "calendar_create_event", "calendar_update_event", "calendar_delete_event",
    }


def test_tiers_and_undo_classes():
    assert get_tool("gmail_read_message").tier == "t0"
    assert get_tool("calendar_create_event").tier == "t1"
    assert get_tool("gmail_send_message").tier == "t2" and get_tool("gmail_send_message").undo_class == "irreversible"
    assert get_tool("calendar_delete_event").tier == "t3"
    assert get_tool("calendar_update_event").undo_class == "conditional"
    assert all(t.undo_class is None for t in TOOLS.values() if t.tier == "t0")


def test_sink_and_data_args_do_not_overlap():
    for t in TOOLS.values():
        assert not (set(t.sink_args) & set(t.data_args)), t.name
    assert "calendar_id" in get_tool("calendar_create_event").sink_args
    assert "to" in get_tool("gmail_send_message").sink_args


def test_unknown_tool():
    assert get_tool("nope") is None