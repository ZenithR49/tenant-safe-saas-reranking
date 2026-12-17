from src.rerank_service import RerankRequest, SearchCandidate, choose_local


def test_active_tenant_gets_its_account_result_before_other_documents():
    request = RerankRequest(
        tenant_id="clinic-a",
        account_state="active",
        admin_query="deactivate account",
        candidates=(
            SearchCandidate("invite", "Invite a workspace member", "clinic-a"),
            SearchCandidate("deactivate", "Deactivate an account in Admin", "clinic-a"),
            SearchCandidate("foreign", "Deactivate an account", "clinic-b"),
        ),
    )

    result = choose_local(request)

    assert [item.document_id for item in result] == ["deactivate", "invite"]


def test_inactive_account_state_blocks_results():
    request = RerankRequest("clinic-a", "suspended", "deactivate account", ())

    assert choose_local(request) == []
