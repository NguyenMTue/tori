from hooks import staff_only


def test_staff_operations_come_from_the_routes() -> None:
    assert len(staff_only) >= 78
    assert {op for op in staff_only if "/admin/" not in op} == {
        "GET /api/support/hours",
        "PUT /api/support/hours",
        "POST /api/support/threads/{thread_id}/claim",
    }
