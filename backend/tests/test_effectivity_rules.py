"""G1/G3 hard effectivity rules (design §4).  Fixture texts are HƯ CẤU."""

from __future__ import annotations

import os
from datetime import date
from pathlib import Path
from uuid import UUID, uuid4

import asyncpg
import pytest

from app.effectivity.extract import (
    NodeText,
    _clean,
    detect_dates,
    extract_relations,
    find_doc_refs,
    item_valid_from,
    number_key,
    parse_amend_item,
)
from app.effectivity.resolver import (
    NOTE_PENDING,
    Attestation,
    Relation,
    at_date,
    cap_verification,
    resolve_intervals,
)

D0 = date(2024, 1, 1)


def _status(intervals: list, day: date) -> tuple[str, str]:
    found = at_date(intervals, day)
    assert found is not None
    return found.status, found.verification


def test_rule1_active_verified_only_from_attestation() -> None:
    # No relation, no attestation: never "active + verified".
    intervals = resolve_intervals(effective_from=D0, relations=[])
    assert all(not (i.status == "active" and i.verification == "verified") for i in intervals)
    attested = resolve_intervals(
        effective_from=D0, relations=[],
        attestations=[Attestation("a1", "active", date(2024, 1, 1), date(2024, 6, 30), "valid",
                                  "reviewer", "2024-06-30T00:00:00", "Đối chiếu Công báo")],
    )
    assert _status(attested, date(2024, 3, 1)) == ("active", "verified")
    # Outside the attested period: not verified, with the earlier verification noted.
    status, verification = _status(attested, date(2024, 9, 1))
    assert (status, verification) == ("unknown", "unverified")
    assert any("Đã xác minh" in note for note in at_date(attested, date(2024, 9, 1)).notes)
    # Query-time guard: an "active + verified" that is not from an attestation is capped.
    assert cap_verification("active", "verified", "relation", as_of=D0, data_date=None)[0] == (
        "unverified"
    )
    # After the store's data date nothing is verified.
    assert cap_verification(
        "active", "verified", "attestation", as_of=date(2025, 1, 2), data_date=date(2025, 1, 1)
    )[0] == "unverified"


def test_rule2_no_termination_is_unknown_not_found() -> None:
    intervals = resolve_intervals(effective_from=D0, relations=[])
    assert _status(intervals, date(2023, 6, 1)) == ("not_yet_effective", "unverified")
    status, verification = _status(intervals, date(2025, 1, 1))
    assert (status, verification) == ("unknown", "not_found")
    assert any("Có hiệu lực từ 01/01/2024" in note for note in
               at_date(intervals, date(2025, 1, 1)).notes)


def test_rule3_unapproved_proposal_does_not_change_axis_a() -> None:
    proposal = Relation("r1", "repeal", date(2024, 5, 1), approved=False, source_label="X")
    intervals = resolve_intervals(effective_from=D0, relations=[proposal])
    found = at_date(intervals, date(2024, 6, 1))
    assert (found.status, found.verification) == ("unknown", "not_found")
    assert NOTE_PENDING in found.notes
    approved = Relation("r1", "repeal", date(2024, 5, 1), approved=True, source_label="X",
                        reviewed_by="u1", reviewed_at="2024-05-02T00:00:00")
    intervals = resolve_intervals(effective_from=D0, relations=[approved])
    assert _status(intervals, date(2024, 4, 30))[0] == "unknown"
    assert _status(intervals, date(2024, 6, 1)) == ("repealed", "verified")


def test_rule4_conditional_relation_is_not_computed() -> None:
    conditional = Relation("r2", "replace", date(2024, 5, 1), approved=True,
                           condition="trừ trường hợp hồ sơ đã nộp trước ngày này",
                           source_label="Y")
    found = at_date(resolve_intervals(effective_from=D0, relations=[conditional]),
                    date(2024, 6, 1))
    assert (found.status, found.verification) == ("unknown", "unverified")
    assert any("trừ trường hợp" in note for note in found.notes)


def test_rule5_stale_attestation_no_longer_verifies() -> None:
    stale = Attestation("a2", "active", D0, date(2024, 6, 30), "needs_reverify", "reviewer",
                        "2024-06-30T00:00:00", "Đối chiếu")
    found = at_date(resolve_intervals(effective_from=D0, relations=[], attestations=[stale]),
                    date(2024, 3, 1))
    assert found.verification != "verified"
    assert any("cần xác minh lại" in note for note in found.notes)


def test_status_is_computed_per_date_not_copied_from_today() -> None:
    replaced = Relation("r3", "replace", date(2026, 7, 1), approved=True, source_label="Z",
                        reviewed_by="u", reviewed_at="2026-05-20T00:00:00")
    intervals = resolve_intervals(effective_from=date(2017, 10, 1), relations=[replaced])
    assert _status(intervals, date(2020, 1, 1))[0] == "unknown"
    assert _status(intervals, date(2026, 7, 1)) == ("replaced", "verified")


def _nodes(*texts: str) -> list[NodeText]:
    return [NodeText(f"n{i}", "article" if t.startswith("Điều") else "paragraph", f"{i:06d}", t)
            for i, t in enumerate(texts)]


def test_rules_read_dates_replace_repeal_and_amend() -> None:
    nodes = _nodes(
        "BỘ CÔNG AN Số: 9/2030/TT-BCA Hà Nội, ngày 15 tháng 5 năm 2030 THÔNG TƯ HƯ CẤU",
        "Điều 1. Sửa đổi, bổ sung một số điều của Thông tư số 1/2029/TT-BCA ngày 01 tháng 2 "
        "năm 2029 của Bộ trưởng",
        "Điều 2. Hiệu lực thi hành 1. Thông tư này có hiệu lực thi hành kể từ ngày 01 tháng 7 "
        "năm 2030. 2. Thông tư số 2/2020/TT-BCA ngày 19/09/2020 của Bộ trưởng hết hiệu lực "
        "kể từ ngày Thông tư này có hiệu lực thi hành. 3. Bãi bỏ Điều 4; khoản 2 Điều 5 của "
        "Thông tư số 3/2021/TT-BCA ngày 01/02/2021.",
    )
    dates = detect_dates(nodes, doc_type="circular", consolidated=False)
    assert dates.issue_date == date(2030, 5, 15)
    assert dates.effective_from == date(2030, 7, 1)
    found = extract_relations(nodes, own_number_key=number_key("9/2030/TT-BCA"),
                              title="Thông tư hư cấu", document_number="9/2030/TT-BCA",
                              effective_from=dates.effective_from)
    actions = {(r.action, r.target.number if r.target else None) for r in found.relations}
    assert ("modify", "1/2029/TT-BCA") in actions
    assert ("replace", "2/2020/TT-BCA") in actions
    assert ("repeal_partial", "3/2021/TT-BCA") in actions
    assert all(r.valid_from == date(2030, 7, 1) for r in found.relations)


def test_clause_and_article_replace_vs_modify_and_scope() -> None:
    from app.effectivity.extract import node_amendment_items, parse_amend_item
    from app.effectivity.node_paths import node_exception_intervals

    nodes = [
        NodeText("n_hdr", "paragraph", "000001",
                 "BỘ CÔNG AN Số: 09/2026/TT-BCA Hà Nội, ngày 01 tháng 4 năm 2026 THÔNG TƯ"),
        NodeText("n_dieu1", "article", "000002:dieu:1",
                 "Điều 1. Sửa đổi, bổ sung một số điều của Thông tư số 55/2021/TT-BCA"),
        NodeText("n_k1", "clause", "000002:dieu:1/000001:khoan:1",
                 "1. Thay thế khoản 3 Điều 8 như sau:", parent_id="n_dieu1"),
        NodeText("n_k2", "clause", "000002:dieu:1/000002:khoan:2",
                 "2. Sửa đổi, bổ sung khoản 1 Điều 6 như sau:", parent_id="n_dieu1"),
        NodeText("n_dieu4", "article", "000003:dieu:4",
                 "Điều 4. Thủ tục đăng ký mới."),
        NodeText(
            "n_dieu10", "article", "000004:dieu:10",
            "Điều 10. Hiệu lực thi hành. "
            "1. Thông tư này có hiệu lực thi hành kể từ ngày 15 tháng 5 năm 2026. "
            "2. Điều 4 của Thông tư này thay thế Điều 8 của Thông tư số 55/2021/TT-BCA. "
            "3. Thay thế khoản 3 Điều 9 của Thông tư số 56/2021/TT-BCA và khoản 2 Điều 6 "
            "của Thông tư số 57/2021/TT-BCA kể từ ngày 01/07/2026. "
            "4. Điều 5 của Thông tư số 58/2021/TT-BCA được thay thế bởi Điều 4 của Thông tư này.",
        ),
    ]
    eff = date(2026, 5, 15)
    found = extract_relations(
        nodes, own_number_key=number_key("09/2026/TT-BCA"),
        title="Thông tư sửa đổi", document_number="09/2026/TT-BCA", effective_from=eff,
    )
    by_target = {
        (r.target.number if r.target else "", r.target_path): r for r in found.relations
    }
    # 1. "Điều 4 của Thông tư này thay thế Điều 8 của Thông tư số 55/2021/TT-BCA"
    r55 = by_target[("55/2021/TT-BCA", "Điều 8")]
    assert r55.action == "replace"
    assert r55.scope == "node"
    assert r55.source_node_id == "n_dieu4"
    assert r55.quote_node_id == "n_dieu10"
    assert r55.source_path == "Điều 4"
    assert r55.valid_from == eff

    # 2. Multi-object "Thay thế khoản 3 Điều 9 của 56/2021/TT-BCA và khoản 2 Điều 6 của 57/2021"
    r56 = by_target[("56/2021/TT-BCA", "khoản 3 Điều 9")]
    assert r56.action == "replace"
    assert r56.scope == "node"
    assert r56.valid_from == date(2026, 7, 1)

    r57 = by_target[("57/2021/TT-BCA", "khoản 2 Điều 6")]
    assert r57.action == "replace"
    assert r57.scope == "node"
    assert r57.valid_from == date(2026, 7, 1)

    # 3. Passive "Điều 5 của Thông tư số 58/2021/TT-BCA được thay thế bởi Điều 4 của Thông tư này"
    r58 = by_target[("58/2021/TT-BCA", "Điều 5")]
    assert r58.action == "replace"
    assert r58.scope == "node"
    assert r58.source_node_id == "n_dieu4"
    assert r58.quote_node_id == "n_dieu10"
    assert r58.source_path == "Điều 4"
    assert r58.valid_from == eff

    # 4. parse_amend_item & node_amendment_items distinguish replace vs modify
    assert parse_amend_item("1. Thay thế khoản 3 Điều 8 như sau:") == [
        ("replace", "khoản 3 Điều 8")
    ]
    assert parse_amend_item("2. Điều 4 thay thế Điều 8 của Thông tư số 55/2021/TT-BCA") == [
        ("replace", "Điều 8")
    ]
    assert parse_amend_item("3. Sửa đổi, bổ sung khoản 1 Điều 6 như sau:") == [
        ("modify", "khoản 1 Điều 6")
    ]
    amend_items = [
        (node.node_id, ref.number, action, path)
        for node, ref, action, path in node_amendment_items(
            nodes, own_number_key=number_key("09/2026/TT-BCA")
        )
    ]
    assert ("n_k1", "55/2021/TT-BCA", "replace", "khoản 3 Điều 8") in amend_items
    assert ("n_k2", "55/2021/TT-BCA", "modify", "khoản 1 Điều 6") in amend_items

    # 5. Resolver: node-scoped replace does NOT mark the whole document as replaced
    node_rel = Relation(
        id="rel-node-replace", action="replace", valid_from=eff, approved=True,
        source_label="09/2026/TT-BCA", scope="node", target_path="Điều 8",
    )
    doc_intervals = resolve_intervals(effective_from=date(2021, 7, 1), relations=[node_rel])
    after_doc = at_date(doc_intervals, date(2026, 6, 1))
    assert after_doc is not None
    assert after_doc.status == "modified"
    assert any("Được thay thế một phần từ 15/05/2026" in note for note in after_doc.notes)

    node_exc = node_exception_intervals([node_rel])
    assert len(node_exc) == 1
    # The replaced node itself is superseded ("replaced"), like a repealed node; only the
    # *document* stays "modified" because the rest of it is untouched.
    assert node_exc[0].status == "replaced"
    assert node_exc[0].verification == "verified"
    assert any("Được thay thế nội dung từ 15/05/2026" in note for note in node_exc[0].notes)

    # ``modify`` on the same node stays "modified" and unverified (text changed, not superseded).
    modify_rel = Relation(
        id="rel-node-modify", action="modify", valid_from=eff, approved=True,
        source_label="09/2026/TT-BCA", scope="node", target_path="Điều 8",
    )
    modify_exc = node_exception_intervals([modify_rel])
    assert modify_exc[0].status == "modified"
    assert modify_exc[0].verification == "unverified"


DSN = os.environ.get("EVIDENCE_TEST_DATABASE_URL")


@pytest.mark.skipif(not DSN, reason="No disposable PostgreSQL test database configured")
async def test_postgres_trigger_snapshot_and_review_scope() -> None:
    from app.effectivity.service import EffectivityError, create_attestation, review_proposals
    from app.effectivity.store import load_effectivity, publish_snapshot

    assert DSN
    schema = "test_eff_" + uuid4().hex
    connection = await asyncpg.connect(DSN)
    pool = None
    try:
        await connection.execute(f'CREATE SCHEMA "{schema}"')
        await connection.execute(f'SET search_path TO "{schema}", public')
        migrations = Path(__file__).resolve().parents[1] / "app" / "migrations"
        for path in sorted(migrations.glob("*.sql")):
            if not path.name.endswith(".down.sql"):
                await connection.execute(path.read_text(encoding="utf-8"))
        reviewer, outsider, category = uuid4(), uuid4(), uuid4()
        for user, name in ((reviewer, "rv"), (outsider, "out")):
            await connection.execute(
                "INSERT INTO users (id, username, display_name) VALUES ($1, $2, $2)", user, name
            )
        await connection.execute(
            "INSERT INTO categories (id, name, code) VALUES ($1, 'HƯ CẤU', 'hc')", category
        )
        await connection.execute(
            "INSERT INTO category_acl (category_id, user_id, can_query, can_review)"
            " VALUES ($1, $2, TRUE, TRUE)", category, reviewer,
        )
        docs: dict[str, UUID] = {}
        nodes: dict[str, UUID] = {}
        for number in ("1/2029/TT-BCA", "9/2030/TT-BCA"):
            doc, version = uuid4(), uuid4()
            docs[number] = doc
            await connection.execute(
                "INSERT INTO documents (id, doc_type, title, document_number)"
                " VALUES ($1, 'circular', 'Thông tư HƯ CẤU', $2)", doc, number,
            )
            await connection.execute(
                "INSERT INTO document_categories VALUES ($1, $2)", doc, category
            )
            await connection.execute(
                """INSERT INTO document_versions (id, document_id, version_number,
                     original_file_path, original_file_sha256, original_filename,
                     review_status, effective_from)
                   VALUES ($1, $2, 1, 'x.pdf', $3, 'x.pdf', 'approved', '2020-03-01')""",
                version, doc, uuid4().hex + uuid4().hex,
            )
            nodes[number] = await connection.fetchval(
                """INSERT INTO document_nodes (document_id, document_version_id, node_type,
                     path, text_original, text_indexed, text_normalized, text_folded,
                     parse_confidence, review_status)
                   VALUES ($1, $2, 'article', '000001:dieu:1', 'Điều 1. HƯ CẤU', '', '', '',
                           0.9, 'approved') RETURNING id""",
                doc, version,
            )
        pool = await asyncpg.create_pool(
            DSN, min_size=1, max_size=2, server_settings={"search_path": f"{schema},public"}
        )
        target, source = docs["1/2029/TT-BCA"], docs["9/2030/TT-BCA"]
        # Rule 1 at the API boundary: "active" is only stated up to the verification day.
        with pytest.raises(EffectivityError, match="ATTESTATION_FUTURE_DATE"):
            await create_attestation(
                pool, reviewer_id=reviewer, document_id=target, result="active",
                valid_for_from=date(2020, 3, 1), valid_for_to=date(2999, 1, 1),
                source_note="x",
            )
        await create_attestation(
            pool, reviewer_id=reviewer, document_id=target, result="active",
            valid_for_from=date(2020, 3, 1), valid_for_to=date(2021, 1, 1),
            source_note="Đối chiếu bản gốc HƯ CẤU",
        )
        async with pool.acquire() as conn:
            views, _, _ = await load_effectivity(conn, document_ids=[target],
                                                 as_of=date(2020, 6, 1))
        assert views[str(target)].status.value == "active"
        assert views[str(target)].verification.value == "verified"
        # A new relation touching the target marks the attestation (rule 5).
        relation = await connection.fetchval(
            """INSERT INTO node_amendments (source_node_id, source_document_id,
                 target_document_id, scope, action, valid_from, evidence_source, proposed_by)
               VALUES ($1, $2, $3, 'document', 'replace', '2022-07-01', 'rule', 'rule')
               RETURNING id""",
            nodes["9/2030/TT-BCA"], source, target,
        )
        assert await connection.fetchval(
            "SELECT status FROM effectivity_attestations WHERE target_document_id = $1", target
        ) == "needs_reverify"
        # The proposal changes nothing on axis A until a reviewer approves it (rule 3).
        async with pool.acquire() as conn, conn.transaction():
            await publish_snapshot(conn, actor_id=None)
            views, _, _ = await load_effectivity(conn, document_ids=[target],
                                                 as_of=date(2023, 1, 1))
        assert views[str(target)].status.value == "unknown"
        assert views[str(target)].pending_proposals == 1
        # Review scope (D10): a user without can_review on the category is refused.
        with pytest.raises(EffectivityError, match="REVIEW_SCOPE_REQUIRED"):
            await review_proposals(pool, reviewer_id=outsider, note="x", decisions=[
                {"relation_id": relation, "decision": "approve"}])
        result = await review_proposals(pool, reviewer_id=reviewer, note="Duyệt lô HƯ CẤU",
                                        decisions=[{"relation_id": relation,
                                                    "decision": "approve"}])
        assert result["results"][0]["decision"] == "approve"
        assert await connection.fetchval(
            "SELECT count(*) FROM audit_events WHERE action = 'effectivity.review_relation'"
            " AND metadata->>'batch_id' = $1", result["batch_id"],
        ) == 1
        async with pool.acquire() as conn:
            before, _, _ = await load_effectivity(conn, document_ids=[target],
                                                  as_of=date(2022, 6, 30))
            after, _, _ = await load_effectivity(conn, document_ids=[target],
                                                 as_of=date(2022, 7, 1))
        assert before[str(target)].status.value == "unknown"
        assert after[str(target)].status.value == "replaced"
        assert after[str(target)].verification.value in {"verified", "unverified"}
    finally:
        if pool is not None:
            await pool.close()
        await connection.execute(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE')
        await connection.close()


_OWN = "99/2026/TT-BCA"


def _article(text: str, node_id: str = "a1") -> NodeText:
    return NodeText(node_id, "article", f"000001:{node_id}", text)


def _relations(*nodes: NodeText, effective_from: date = date(2026, 7, 1)):
    return extract_relations(
        list(nodes), own_number_key=number_key(_OWN), title="Thông tư",
        document_number=_OWN, effective_from=effective_from,
    ).relations


def test_stated_date_survives_when_sentence_is_not_first_in_node() -> None:
    """Regression: the date was lost when the sentence offset shifted the reference span."""

    body = (
        "Điều 5 của Thông tư này thay thế Điều 3 của Thông tư số 12/2020/TT-BCA "
        "kể từ ngày 01 tháng 10 năm 2026."
    )
    for prefix in ("", "Điều 5. ", "Điều 5. Hiệu lực thi hành\n"):
        (rel,) = _relations(_article(prefix + body))
        assert rel.action == "replace" and rel.scope == "node"
        assert rel.source_path == "Điều 5" and rel.target_path == "Điều 3"
        assert rel.valid_from == date(2026, 10, 1), prefix
        assert rel.from_own_effective is False, prefix


def test_replace_keeps_scope_source_target_and_is_not_downgraded_to_modify() -> None:
    cases = {
        "Điều 5 của Thông tư này thay thế Điều 3 của Thông tư số 12/2020/TT-BCA.":
            ("node", "Điều 5", "Điều 3"),
        "Thay thế khoản 2 Điều 4 của Thông tư số 12/2020/TT-BCA như sau: nội dung mới.":
            ("node", "Điều 2", "khoản 2 Điều 4"),
        "Điều 3 của Thông tư số 12/2020/TT-BCA được thay thế bởi Điều 5 của Thông tư này.":
            ("node", "Điều 5", "Điều 3"),
        "Thông tư này thay thế Thông tư số 12/2020/TT-BCA.":
            ("document", None, None),
    }
    for text, (scope, source, target) in cases.items():
        (rel,) = _relations(_article("Điều 2. " + text))
        assert rel.action == "replace", text
        assert rel.scope == scope, text
        assert rel.target_path == target, text
        if source is not None:
            assert rel.source_path == source, text


def test_cum_tu_replacement_is_modify_not_replace() -> None:
    (item,) = parse_amend_item("3. Thay thế cụm từ “A” bằng cụm từ “B” tại khoản 5 Điều 4")
    assert item == ("modify", "khoản 5 Điều 4")


def test_partial_replace_without_unit_is_a_node_draft_with_empty_target() -> None:
    """Never ``modify`` and never the whole document: the reviewer must pick the Điều."""

    for text in (
        "Điều 1. Thay thế một số điều của Thông tư số 12/2020/TT-BCA như sau.",
        "Điều 1. Thông tư này thay thế một phần Thông tư số 12/2020/TT-BCA.",
        "Điều 1. Một số điều của Thông tư số 12/2020/TT-BCA được thay thế bởi Thông tư này.",
    ):
        (rel,) = _relations(_article(text))
        assert rel.action == "replace" and rel.scope == "node", text
        assert rel.target_path is None, text
        assert rel.target is not None and rel.target.number_key == number_key("12/2020/TT-BCA")
        assert rel.key.endswith("|partial"), text
    # A whole-document replacement keeps its document scope and its old key.
    (whole,) = _relations(_article("Điều 1. Thông tư này thay thế Thông tư số 12/2020/TT-BCA."))
    assert (whole.scope, whole.key) == ("document", "replace|12/2020/tt-bca|")


def test_partial_replace_heading_is_not_duplicated_when_items_name_the_units() -> None:
    heading = _article("Điều 1. Thay thế một số điều của Thông tư số 12/2020/TT-BCA như sau:")
    item = NodeText(
        "c1", "clause", "000001:a1:c1", "1. Thay thế khoản 2 Điều 4 như sau: nội dung mới.",
        parent_id="a1",
    )
    assert _relations(heading, item) == []


def test_replace_of_several_units_gives_one_relation_per_target() -> None:
    tt = "Thông tư số 12/2020/TT-BCA"
    cases = {
        f"Điều 5 và Điều 6 của Thông tư này thay thế Điều 3 và Điều 4 của {tt}.":
            ("Điều 5 và Điều 6", ["Điều 3", "Điều 4"]),
        f"Điều 3 và Điều 4 của {tt} được thay thế bởi Điều 5 và Điều 6 của Thông tư này.":
            ("Điều 5 và Điều 6", ["Điều 3", "Điều 4"]),
        f"Điều 5 của Thông tư này thay thế khoản 1 và khoản 2 Điều 4 của {tt}.":
            ("Điều 5", ["khoản 1 Điều 4", "khoản 2 Điều 4"]),
    }
    for text, (source, targets) in cases.items():
        relations = _relations(_article("Điều 2. " + text))
        assert [r.target_path for r in relations] == targets, text
        assert {(r.action, r.scope, r.source_path) for r in relations} == {
            ("replace", "node", source)
        }, text
        assert len({r.key for r in relations}) == len(targets), text


def test_same_target_replaced_by_two_source_units_keeps_both() -> None:
    first = _article(
        "Điều 5. Điều 5 của Thông tư này thay thế Điều 3 của Thông tư số 12/2020/TT-BCA "
        "kể từ ngày 01 tháng 10 năm 2026.", "a1",
    )
    second = _article(
        "Điều 6. Điều 6 của Thông tư này thay thế Điều 3 của Thông tư số 12/2020/TT-BCA "
        "kể từ ngày 01 tháng 01 năm 2027.", "a2",
    )
    relations = _relations(first, second)
    assert [(r.source_path, r.valid_from) for r in relations] == [
        ("Điều 5", date(2026, 10, 1)), ("Điều 6", date(2027, 1, 1)),
    ]
    assert relations[0].key == "replace|12/2020/tt-bca|điều 3"  # old key format unchanged
    assert len({r.key for r in relations}) == 2


def test_same_statement_repeated_is_still_deduplicated() -> None:
    text = "Điều 5 của Thông tư này thay thế Điều 3 của Thông tư số 12/2020/TT-BCA."
    relations = _relations(_article("Điều 5. " + text, "a1"), _article("Điều 9. " + text, "a2"))
    assert len(relations) == 1


def test_quy_dinh_tai_wording_keeps_replace_source_and_target() -> None:
    tt = "Thông tư số 12/2020/TT-BCA"
    cases = {
        f"Quy định tại Điều 5 của Thông tư này thay thế quy định tại Điều 3 của {tt}.":
            ("Điều 5", "Điều 3"),
        f"Điều 3 của {tt} được thay thế bởi quy định tại Điều 5 của Thông tư này.":
            ("Điều 5", "Điều 3"),
    }
    for text, (source, target) in cases.items():
        (rel,) = _relations(_article("Điều 2. " + text))
        assert rel.action == "replace" and rel.scope == "node", text
        assert (rel.source_path, rel.target_path) == (source, target), text


_HEAD = "Điều 1. Sửa đổi, bổ sung một số điều của Thông tư số 12/2020/TT-BCA như sau:"


def test_item_own_date_wins_over_document_date() -> None:
    doc = date(2026, 7, 1)
    own = "2. Thay thế khoản 2 Điều 4 kể từ ngày 01 tháng 01 năm 2027 như sau: nội dung mới."
    assert item_valid_from(own, doc) == date(2027, 1, 1)
    assert item_valid_from("2. Thay thế khoản 2 Điều 4 từ ngày 01/01/2027.", doc) == (
        date(2027, 1, 1))
    assert item_valid_from("2. Thay thế khoản 2 Điều 4 như sau: nội dung mới.", doc) == doc
    # Dates in the quoted new text, after "như sau" or of the cited document are not the item's.
    assert item_valid_from(
        "2. Thay thế khoản 2 Điều 4 như sau: “áp dụng kể từ ngày 05/05/2030”.", doc) == doc
    assert item_valid_from(
        "2. Sửa đổi Điều 4 của Thông tư số 12/2020/TT-BCA ngày 01/10/2020 như sau:", doc) == doc
    assert item_valid_from("2. Thay thế “kể từ ngày 05/05/2030” tại khoản 2 Điều 4", doc) == doc
    # Several different dates: unclear which applies to which target -> reviewer enters it.
    assert item_valid_from(
        "2. Sửa đổi khoản 2 từ ngày 01/01/2027 và khoản 3 từ ngày 01/07/2027 Điều 4", doc) is None
    assert item_valid_from("2. Sửa đổi Điều 4 từ ngày 01/01/2027 (từ ngày 01/01/2027)", doc) == (
        date(2027, 1, 1))
    assert item_valid_from("2. Sửa đổi Điều 4", None) is None


async def test_stored_amendment_items_use_their_own_date_and_fall_back_to_the_document() -> None:
    from app.effectivity.store import _store_node_amendments

    class Connection:
        def __init__(self) -> None:
            self.inserts: list[tuple] = []

        async def fetch(self, sql: str, *args: object) -> list:
            return []

        async def fetchval(self, sql: str, *args: object) -> UUID | None:
            if "INSERT INTO node_amendments" in sql:
                self.inserts.append(args)
                return uuid4()
            return None

    ids = [str(uuid4()) for _ in range(4)]
    nodes = [
        NodeText(ids[0], "article", "000001:a1", _HEAD),
        NodeText(ids[1], "clause", "000001:a1:c1",
                 "1. Thay thế khoản 2 Điều 4 kể từ ngày 01 tháng 01 năm 2027 như sau: mới.",
                 parent_id=ids[0]),
        NodeText(ids[2], "clause", "000001:a1:c2",
                 "2. Sửa đổi khoản 3 Điều 4 như sau: mới.", parent_id=ids[0]),
        NodeText(ids[3], "clause", "000001:a1:c3",
                 "3. Sửa đổi khoản 4 từ ngày 01/01/2027 và khoản 5 từ ngày 01/07/2027 Điều 4.",
                 parent_id=ids[0]),
    ]
    connection = Connection()
    meta = {"id": uuid4(), "effective_from": date(2026, 7, 1)}
    await _store_node_amendments(connection, meta, nodes, number_key(_OWN))
    stored = {(str(args[0]), args[9]): args[5] for args in connection.inserts}
    assert stored[(ids[1], "khoản 2 Điều 4")] == date(2027, 1, 1)
    assert stored[(ids[2], "khoản 3 Điều 4")] == date(2026, 7, 1)
    assert stored[(ids[3], "khoản 4 Điều 4")] is None
    assert stored[(ids[3], "khoản 5 Điều 4")] is None


def test_list_item_under_repeal_heading_keeps_its_own_date() -> None:
    heading = _article("Điều 3. Bãi bỏ các văn bản sau đây:", "a1")
    items = [
        NodeText("c1", "clause", "000001:a1:c1",
                 "1. Thông tư số 12/2020/TT-BCA kể từ ngày 01 tháng 01 năm 2027.",
                 parent_id="a1"),
        NodeText("c2", "clause", "000001:a1:c2", "2. Thông tư số 15/2021/TT-BCA.",
                 parent_id="a1"),
    ]
    first, second = _relations(heading, *items)
    assert (first.valid_from, first.from_own_effective) == (date(2027, 1, 1), False)
    assert (second.valid_from, second.from_own_effective) == (date(2026, 7, 1), True)


def test_modify_and_repeal_partial_with_named_unit_are_node_scoped() -> None:
    tt = "Thông tư số 12/2020/TT-BCA"
    cases = {
        f"Sửa đổi khoản 2 Điều 4 của {tt}.": ("modify", "khoản 2 Điều 4"),
        f"Bãi bỏ Điều 3 của {tt}.": ("repeal_partial", "Điều 3"),
        f"Bãi bỏ Điều 3 và Điều 4 của {tt}.": ("repeal_partial", "Điều 3"),
    }
    for text, (action, target) in cases.items():
        relations = _relations(_article("Điều 2. " + text))
        assert relations[0].action == action, text
        assert relations[0].target_path == target, text
        assert all(r.scope == "node" and r.action == action for r in relations), text
    # No unit named: still a document-level relation with the generic note.
    for text, action in (
        (f"Sửa đổi, bổ sung một số điều của {tt}.", "modify"),
        (f"Bãi bỏ một số điều của {tt}.", "repeal_partial"),
    ):
        (rel,) = _relations(_article("Điều 2. " + text))
        assert (rel.action, rel.scope, rel.target_path) == (action, "document", None), text
    # Whole-document repeal stays document-level.
    (rel,) = _relations(_article(f"Điều 2. Bãi bỏ {tt}."))
    assert (rel.action, rel.scope) == ("repeal", "document")


def test_node_scoped_modify_and_repeal_partial_resolve_on_the_amended_node() -> None:
    from datetime import UTC, datetime

    from app.effectivity.node_paths import node_exception_intervals

    now = datetime(2026, 7, 1, tzinfo=UTC).isoformat()
    modify = Relation("m", "modify", date(2026, 7, 1), True, scope="node",
                      target_path="khoản 2 Điều 4", source_label="TT mới", reviewed_at=now)
    repeal = Relation("r", "repeal_partial", date(2026, 7, 1), True, scope="node",
                      target_path="Điều 3", source_label="TT mới", reviewed_at=now)
    (changed,) = node_exception_intervals([modify])
    assert changed.status == "modified"
    (gone,) = node_exception_intervals([repeal])
    assert (gone.status, gone.verification) == ("repealed", "verified")
    # Approved node-scoped partial relations still mark the document as partly modified.
    intervals = resolve_intervals(effective_from=D0, relations=[modify, repeal])
    assert _status(intervals, date(2026, 8, 1))[0] == "modified"


def test_annex_and_form_replacement_items_reach_the_reviewer() -> None:
    assert parse_amend_item("5. Thay thế Phụ lục I ban hành kèm theo Thông tư") == [
        ("replace", "Phụ lục I")
    ]
    assert parse_amend_item("6. Thay thế Mẫu số 01 như sau:") == [("replace", "Mẫu số 01")]
    # ``modify`` stays ``modify`` for a phrase replacement even when it names an annex.
    assert parse_amend_item("7. Thay thế cụm từ “A” bằng cụm từ “B” tại Mẫu số 01") == [
        ("modify", "Mẫu số 01")
    ]


# --------------------------------------------------------------- L14 regression


def test_document_name_before_number_still_finds_the_reference() -> None:
    cleaned = _clean(
        "sửa đổi, bổ sung một số điều của Luật Quy hoạch đô thị và nông thôn "
        "số 47/2024/QH15"
    )
    refs = find_doc_refs(cleaned)
    assert [(ref.type_word, ref.number) for ref in refs] == [
        ("Luật", "47/2024/QH15")
    ]


def test_long_guidance_sentence_does_not_steal_the_document_type() -> None:
    # L14 regression: the proper-name group must stay short and must not swallow a
    # relation verb plus another document type.
    cleaned = _clean(
        "Căn cứ Thông tư này hướng dẫn Nghị định số 12/2024/NĐ-CP"
    )
    assert [(ref.type_word, ref.number) for ref in find_doc_refs(cleaned)] == [
        ("Nghị định", "12/2024/NĐ-CP")
    ]


def test_line_broken_number_is_one_target_without_truncated_duplicate() -> None:
    cleaned = _clean(
        "Thay thế Thông tư số 74/2025/QĐ-\nUBND và bãi bỏ Quyết định "
        "74/2025/QĐ – UBND"
    )
    numbers = [ref.number for ref in find_doc_refs(cleaned)]
    assert numbers == ["74/2025/QĐ-UBND", "74/2025/QĐ-UBND"]
    assert "74/2025/QĐ" not in numbers


# --------------------------------------------- L14: 132/2026/QĐ-UBND one sentence


_OWN_QD = "132/2026/QĐ-UBND"


def _qd_relations(text: str, *extra: NodeText):
    nodes = [NodeText("a1", "article", "000001:a1", text, page=1), *extra]
    extraction = extract_relations(
        nodes, own_number_key=number_key(_OWN_QD), title="Quyết định ban hành Quy chế",
        document_number=_OWN_QD, effective_from=None,
    )
    return extraction


def test_repeal_sentence_yields_exactly_one_full_target() -> None:
    # One citing sentence must propose one target: the full number written in it.
    # It must not also propose the basis law, nor a truncated "74/2025/QĐ".
    extraction = _qd_relations(
        "Điều 1. Bãi bỏ Quyết định số 74/2025/QĐ-UBND ngày 10 tháng 3 năm 2025 của "
        "Ủy ban nhân dân Thành phố theo quy định của Luật Tổ chức chính quyền địa "
        "phương số 72/2025/QH15."
    )
    assert [(rel.action, rel.target.number) for rel in extraction.relations] == [
        ("repeal", "74/2025/QĐ-UBND")
    ]
    assert "74/2025/QĐ" not in [
        ref.target.number for ref in (*extraction.relations, *extraction.references)
    ]

def test_basis_law_is_a_reference_not_a_repeal_target() -> None:
    # The grounds of the statement is cited by the sentence but is not what it changes.
    for connector in (
        "theo quy định của", "phù hợp với", "thực hiện", "căn cứ vào", "trên cơ sở của",
    ):
        extraction = _qd_relations(
            "Điều 1. Bãi bỏ Quyết định số 74/2025/QĐ-UBND ngày 10 tháng 3 năm 2025 "
            f"{connector} Luật Tổ chức chính quyền địa phương số 72/2025/QH15."
        )
        assert [rel.target.number for rel in extraction.relations] == [
            "74/2025/QĐ-UBND"
        ], connector
        assert [(ref.kind, ref.target.number) for ref in extraction.references] == [
            ("basis", "72/2025/QH15")
        ], connector


def test_unicode_hyphen_in_number_is_not_truncated() -> None:
    # Word/PDF text often carries a non-ASCII hyphen: "QĐ‑UBND" must stay one number.
    for hyphen in ("\u2010", "\u2011", "\u2013", "\u2014"):
        cleaned = _clean(f"Bãi bỏ Quyết định số 74/2025/QĐ{hyphen}UBND ngày 10 tháng 3 năm 2025.")
        assert [ref.number for ref in find_doc_refs(cleaned)] == ["74/2025/QĐ-UBND"], hyphen
        extraction = _qd_relations(
            f"Điều 1. Bãi bỏ Quyết định số 74/2025/QĐ {hyphen} UBND ngày 10 tháng 3 năm 2025."
        )
        assert [rel.target.number for rel in extraction.relations] == [
            "74/2025/QĐ-UBND"
        ], hyphen


def test_clause_restating_its_article_does_not_add_a_second_row() -> None:
    # The same whole-document repeal stated by the article and by its clause is one
    # relation, so the review queue does not list it twice.
    statement = "Bãi bỏ Quyết định số 74/2025/QĐ-UBND ngày 10 tháng 3 năm 2025."
    clause = NodeText(
        "c1", "clause", "000001:a1:c1", f"1. {statement}", page=1, parent_id="a1",
    )
    extraction = _qd_relations(f"Điều 1. {statement}", clause)
    assert [(rel.action, rel.target.number) for rel in extraction.relations] == [
        ("repeal", "74/2025/QĐ-UBND")
    ]


def test_circular_79_2024_article_39_extracts_both_repeals_without_title_citation() -> None:
    """Bug 3: Điều 39(2) of 79/2024/TT-BCA extracts 24/2023 (repeal) & 28/2024 (Điều 2)."""
    from app.effectivity.service import _deduplicate_proposal_rows

    tt79 = "79/2024/TT-BCA"
    inline_clause = NodeText(
        "c2", "clause", "000039:dieu:39/000002:khoan:2",
        "2. Kể từ ngày Thông tư này có hiệu lực thi hành, các văn bản sau đây hết hiệu lực "
        "thi hành: a) Thông tư số 24/2023/TT-BCA ngày 01 tháng 7 năm 2023 của Bộ trưởng "
        "Bộ Công an quy định về cấp, thu hồi đăng ký, biển số xe cơ giới, trừ trường hợp "
        "quy định tại khoản 7 Điều này; "
        "b) Điều 2 Thông tư số 28/2024/TT-BCA ngày 29 tháng 6 năm 2024 của Bộ trưởng Bộ Công an "
        "sửa đổi, bổ sung một số điều của Thông tư số 32/2023/TT-BCA ngày 01 tháng 8 năm 2023 "
        "và Thông tư số 24/2023/TT-BCA.",
        parent_id="a39",
    )
    res_inline = extract_relations(
        [_article("Điều 39. Hiệu lực thi hành", "a39"), inline_clause],
        own_number_key=number_key(tt79),
        title="Thông tư",
        document_number=tt79,
        effective_from=date(2025, 1, 1),
    )
    summary = [(r.action, r.target.number, r.target_path) for r in res_inline.relations]
    assert summary == [
        ("repeal", "24/2023/TT-BCA", None),
        ("repeal_partial", "28/2024/TT-BCA", "Điều 2"),
    ]
    assert "32/2023/TT-BCA" not in {r.target.number for r in res_inline.relations}
    assert res_inline.relations[0].condition and "khoản 7" in res_inline.relations[0].condition

    # Bug 4: basis law after "không còn phù hợp với" & deduplication of queue rows.
    basis_res = _qd_relations(
        "Điều 1. Bãi bỏ Quyết định số 74/2025/QĐ-UBND do không còn phù hợp với "
        "Luật Tổ chức chính quyền địa phương số 72/2025/QH15."
    )
    assert [(r.action, r.target.number) for r in basis_res.relations] == [
        ("repeal", "74/2025/QĐ-UBND")
    ]
    assert [r.target.number for r in basis_res.references] == ["72/2025/QH15"]

    deduped = _deduplicate_proposal_rows([
        {"source_document_id": "s1", "source_node_id": "n1", "action": "repeal",
         "target_number": "74/2025/QĐ", "target_path": None, "review_status": "draft",
         "resolution_state": "unresolved", "confidence": 0.8},
        {"source_document_id": "s1", "source_node_id": "n1", "action": "repeal",
         "target_number": "74/2025/QĐ-UBND", "target_path": None, "review_status": "draft",
         "resolution_state": "resolved", "confidence": 0.9},
        {"source_document_id": "s1", "source_node_id": "n1", "action": "repeal",
         "target_number": "74/2025/QĐ-UBND", "target_path": None, "review_status": "draft",
         "resolution_state": "unresolved", "confidence": 0.8},
    ])
    assert len(deduped) == 1
    assert deduped[0]["target_number"] == "74/2025/QĐ-UBND"


def test_repeal_list_with_bare_sau_colon_across_all_tree_shapes() -> None:
    """Regression: 'Bãi bỏ các văn bản sau:' + a), b) must yield repeal proposals."""
    eff = date(2026, 7, 1)

    # 1. Standard tree_parser shape: clause '2. Bãi bỏ các văn bản sau:' + child point nodes.
    art = _article("Điều 10. Hiệu lực thi hành", "a10")
    cl2 = NodeText("c2", "clause", "000010:dieu:10/khoan:2", "2. Bãi bỏ các văn bản sau:", 1, "a10")
    pt_a = NodeText(
        "pa", "point", "000010:dieu:10/khoan:2/diem:a",
        "a) Thông tư số 12/2020/TT-BTC ngày 01 tháng 3 năm 2020 của Bộ Tài chính;",
        1, "c2",
    )
    pt_b = NodeText(
        "pb", "point", "000010:dieu:10/khoan:2/diem:b",
        "b) Quyết định số 34/2021/QĐ-TTg ngày 15 tháng 6 năm 2021 của Thủ tướng Chính phủ.",
        1, "c2",
    )
    rels_tree = _relations(art, cl2, pt_a, pt_b, effective_from=eff)
    assert [(r.action, r.target.number) for r in rels_tree] == [
        ("repeal", "12/2020/TT-BTC"),
        ("repeal", "34/2021/QĐ-TTg"),
    ]

    # 2. Sibling shape: a), b) attached directly under the article as siblings of clause 2.
    sib_a = NodeText(
        "sa", "paragraph", "000010:dieu:10/p1",
        "a) Thông tư số 12/2020/TT-BTC ngày 01/03/2020;",
        1, "a10",
    )
    sib_b = NodeText(
        "sb", "paragraph", "000010:dieu:10/p2",
        "b) Thông tư số 56/2021/TT-BCA ngày 02/04/2021.",
        1, "a10",
    )
    rels_sib = _relations(art, cl2, sib_a, sib_b, effective_from=eff)
    assert [(r.action, r.target.number) for r in rels_sib] == [
        ("repeal", "12/2020/TT-BTC"),
        ("repeal", "56/2021/TT-BCA"),
    ]

    # 3. Inline inside a single article node WITHOUT semicolons (newline-separated a), b)),
    #    with another clause before and after.
    single_art = _article(
        "Điều 10. Hiệu lực thi hành\n"
        "1. Thông tư này thay thế Thông tư số 01/2019/TT-BTC.\n"
        "2. Bãi bỏ các văn bản sau:\n"
        "a) Thông tư số 12/2020/TT-BTC ngày 01/03/2020 của Bộ Tài chính\n"
        "b) Điều 3 Thông tư số 56/2021/TT-BCA ngày 02/04/2021 của Bộ Công an.\n"
        "3. Thủ trưởng các đơn vị chịu trách nhiệm thi hành.",
        "a10_inline",
    )
    rels_inline = _relations(single_art, effective_from=eff)
    assert {(r.action, r.target.number, r.target_path) for r in rels_inline} == {
        ("replace", "01/2019/TT-BTC", None),
        ("repeal", "12/2020/TT-BTC", None),
        ("repeal_partial", "56/2021/TT-BCA", "Điều 3"),
    }

    # 4. 'Các văn bản sau hết hiệu lực:' & 'Ngưng hiệu lực các văn bản sau:'.
    cl_het = NodeText(
        "ch", "clause", "000011:dieu:11/khoan:1",
        "1. Các văn bản sau hết hiệu lực: a) Thông tư số 11/2021/TT-BTC; "
        "b) Thông tư số 22/2021/TT-BTP.",
        1, "a10",
    )
    rels_het = _relations(art, cl_het, effective_from=eff)
    assert [(r.action, r.target.number) for r in rels_het] == [
        ("repeal", "11/2021/TT-BTC"),
        ("repeal", "22/2021/TT-BTP"),
    ]


def test_truncated_target_numbers_are_repaired_and_upgraded() -> None:
    """Regression: '.../2021/TT' must not lose agency suffix in _clean, extract, or store."""
    from app.effectivity.extract import node_amendment_items
    from app.effectivity.service import _deduplicate_proposal_rows, _proposal

    cases = [
        ("Thông tư số 12/2021/TT - BTC ngày 01/02/2021", "12/2021/TT-BTC"),
        ("Thông tư số 01/2021/TT \u2013 BKHĐT ngày 01/02/2021", "01/2021/TT-BKHĐT"),
        ("Thông tư số 01/2021/TT - BKHÐT ngày 01/02/2021", "01/2021/TT-BKHÐT"),
        ("Quyết định số 15/2021/QĐ - TTg ngày 01/02/2021", "15/2021/QĐ-TTg"),
        ("Thông tư số 10/2021/TT - BNN & PTNT ngày 01/02/2021", "10/2021/TT-BNN&PTNT"),
        ("Thông tư số 12/2021/TT BTC ngày 01/02/2021", "12/2021/TT-BTC"),
        ("Thông tư số 12/2021/TT\nBTC ngày 01/02/2021", "12/2021/TT-BTC"),
        ("Thông tư số 12/2021/TT/BTC ngày 01/02/2021", "12/2021/TT-BTC"),
        ("Thông tư số 12/2021/TT_BTC ngày 01/02/2021", "12/2021/TT-BTC"),
        ("Thông tư số 12/2021/TT.BTC ngày 01/02/2021", "12/2021/TT-BTC"),
        ("Thông tư số 12/2021/TT\uf02dBTC ngày 01/02/2021", "12/2021/TT-BTC"),
        ("Thông tư số 12 / 2021 / TT - BTC ngày 01/02/2021", "12/2021/TT-BTC"),
        ("Nghị quyết số 09/2021/NQ - TƯ ngày 01/02/2021", "09/2021/NQ-TƯ"),
    ]
    for raw, expected in cases:
        refs = find_doc_refs(_clean(raw))
        assert [r.number for r in refs] == [expected], raw

    # Guard: never glue prose words onto a document number.
    prose = _clean("Thông tư số 12/2021/TT-BTC - quy định về quản lý tài chính.")
    assert [r.number for r in find_doc_refs(prose)] == ["12/2021/TT-BTC"]
    upper_prose = _clean("THÔNG TƯ SỐ 12/2021/TT NGÀY 01/02/2021")
    assert [r.number for r in find_doc_refs(upper_prose)] == ["12/2021/TT"]

    # Same-document upgrade: preamble has full number, repeal clause has truncated number.
    preamble = NodeText("p0", "paragraph", "000000:p0", "Căn cứ Thông tư số 45/2021/TT-BTC.", 1)
    repeal_art = _article(
        "Điều 5. Bãi bỏ Thông tư số 45/2021/TT kể từ ngày Thông tư này có hiệu lực.", "a5"
    )
    rels = _relations(preamble, repeal_art)
    assert [(r.action, r.target.number) for r in rels] == [("repeal", "45/2021/TT-BTC")]

    # Long amending clause: doc number straddling char 500 must not be truncated by slicing.
    filler = "Nội dung giải thích dài. " * 20  # ~500 chars
    long_clause = NodeText(
        "c_long", "clause", "000001:dieu:1/khoan:1",
        f"1. Sửa đổi khoản 2 Điều 4: {filler}Thông tư số 55/2021/TT-BCA ngày 15/05/2021.",
        1, "a_long",
    )
    items = node_amendment_items(
        [_article("Điều 1. Sửa đổi quy định", "a_long"), long_clause],
        own_number_key=number_key(_OWN),
    )
    assert items and items[0][1].number == "55/2021/TT-BCA"

    # Proposal display prefers resolved target_doc_number when target_number was truncated.
    row = {
        "id": "r1", "action": "repeal", "scope": "document", "valid_from": None, "valid_to": None,
        "review_status": "draft", "proposed_by": "rule", "confidence": 0.9, "condition_text": None,
        "source_quote": "Bãi bỏ Thông tư 45/2021/TT", "source_page": 1, "source_label": "Điều 5",
        "source_node_id": "n1", "source_document_id": "s1",
        "target_number": "45/2021/TT", "target_path": None,
        "target_expression": "Thông tư 45/2021/TT", "resolution_state": "resolved",
        "target_document_id": "t1", "target_doc_number": "45/2021/TT-BTC",
        "target_title": "Thông tư 45", "target_node_id": None, "target_label": None,
        "model_version": "rule:effectivity-v1", "reviewer": None, "reviewed_at": None,
        "review_note": None, "review_batch_id": None,
    }
    assert _proposal(row)["target_number"] == "45/2021/TT-BTC"
    deduped = _deduplicate_proposal_rows([
        row,
        {**row, "id": "r2", "resolution_state": "unresolved", "target_doc_number": None},
    ])
    assert len(deduped) == 1 and deduped[0]["id"] == "r1"


async def test_match_target_with_number_repairs_truncated_circular_from_corpus() -> None:
    """Unique corpus prefix match resolves and returns the full document number."""
    from uuid import uuid4

    from app.effectivity.extract import DocRef
    from app.effectivity.store import match_target_with_number

    target_id = uuid4()

    class PrefixFakeConn:
        def __init__(self) -> None:
            self.calls = 0

        async def fetch(self, sql: str, *params: object) -> list[dict[str, object]]:
            self.calls += 1
            if self.calls == 1:
                return []  # exact match empty
            assert "LIKE $1 || '-%'" in sql
            assert params[0] == "45/2021/tt"
            return [{
                "id": target_id,
                "doc_type": "circular",
                "title": "Thông tư 45",
                "document_number": "45/2021/TT-BTC",
                "issuing_body": "Bộ Tài chính",
                "publication_date": date(2021, 6, 18),
                "effective_from": date(2021, 8, 1),
                "key": "45/2021/tt-btc",
            }]

    ref = DocRef(
        type_word="Thông tư", doc_type="circular", number="45/2021/TT",
        number_key="45/2021/tt", issue_date=date(2021, 6, 18), start=0, end=10,
    )
    state, doc_id, full_num = await match_target_with_number(PrefixFakeConn(), ref)
    assert state == "resolved"
    assert doc_id == target_id
    assert full_num == "45/2021/TT-BTC"


def test_repeal_with_exception_populates_condition_text() -> None:
    """Bug 6: 'trừ trường hợp...' in lead, item, or trailing sentence populates condition."""
    # Case 1: Inline list with condition in the lead-in.
    node_lead = _article(
        "Điều 5. 2. Bãi bỏ các văn bản sau đây, trừ trường hợp quy định tại Điều 6: "
        "a) Thông tư số 12/2021/TT-BNV ngày 01 tháng 01 năm 2021; "
        "b) Thông tư số 15/2021/TT-BNV ngày 02 tháng 02 năm 2021.",
        "a1",
    )
    rels = _relations(node_lead)
    assert len(rels) == 2
    assert all(r.condition and "trừ trường hợp" in r.condition.lower() for r in rels)

    # Case 2: Condition in immediately following sentence.
    node_trail = _article(
        "Điều 5. Bãi bỏ Thông tư số 12/2021/TT-BNV ngày 01 tháng 01 năm 2021. "
        "Trừ các trường hợp hồ sơ đã tiếp nhận trước ngày 01/01/2025 thì tiếp tục áp dụng.",
        "a2",
    )
    rels_trail = _relations(node_trail)
    assert len(rels_trail) == 1
    assert rels_trail[0].condition is not None
    assert "trừ các trường hợp" in rels_trail[0].condition.lower()


def test_hidden_ufffe_soft_hyphen_repairs_line_wrapped_doc_number() -> None:
    """Bug 7: U+FFFE between type code and agency ('TT\\ufffe\\nBNV') is not truncated."""
    node = _article(
        "Điều 4. Bãi bỏ Thông tư số 12/2021/TT\ufffe\nBNV ngày 10 tháng 5 năm 2021 "
        "và Quyết định số 74/2025/QĐ\ufffe-\nUBND ngày 01 tháng 6 năm 2025.",
        "a1",
    )
    rels = _relations(node)
    numbers = {r.target.number for r in rels if r.target is not None}
    assert "12/2021/TT-BNV" in numbers
    assert "74/2025/QĐ-UBND" in numbers
    assert "12/2021/TT" not in numbers


def test_duplicate_whole_doc_drafts_and_motto_header_are_deduplicated() -> None:
    """Bug 8: repeated whole-doc relations & motto header never produce duplicate drafts."""
    from app.effectivity.service import _deduplicate_proposal_rows

    motto = NodeText(
        "p0", "paragraph", "000001:doan",
        "CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM\nĐộc lập - Tự do - Hạnh phúc\n"
        "THÔNG TƯ Sửa đổi, bổ sung một số điều của Thông tư số 12/2021/TT-BNV",
    )
    art1 = _article("Điều 1. Sửa đổi, bổ sung một số điều của Thông tư số 12/2021/TT-BNV.", "a1")
    art2 = _article(
        "Điều 2. Sửa đổi, bổ sung Thông tư số 12/2021/TT-BNV, trừ trường hợp quy định tại Điều 3.",
        "a2",
    )
    art3 = _article("Điều 3. Sửa đổi Thông tư số 12/2021/TT-BNV.", "a3")
    rels = _relations(motto, art1, art2, art3)
    assert len(rels) == 1
    assert "CỘNG HÒA" not in rels[0].quote
    assert rels[0].condition and "trừ trường hợp" in rels[0].condition.lower()

    # Queue-level deduplication also collapses legacy duplicate drafts across source_node_ids.
    base_row = {
        "action": "modify", "scope": "document", "valid_from": None, "valid_to": None,
        "review_status": "draft", "proposed_by": "rule", "confidence": 0.8,
        "source_page": 1, "source_label": "Điều 1", "source_document_id": "src-1",
        "target_number": "12/2021/TT-BNV", "target_path": None,
        "target_expression": "Thông tư 12/2021/TT-BNV", "resolution_state": "resolved",
        "target_document_id": "tgt-1", "target_doc_number": "12/2021/TT-BNV",
        "target_title": "Thông tư 12", "target_node_id": None, "target_label": None,
        "model_version": "rule:effectivity-v1", "reviewer": None, "reviewed_at": None,
        "review_note": None, "review_batch_id": None,
    }
    motto_row = {
        **base_row, "id": "r-motto", "source_node_id": "n0", "condition_text": None,
        "source_quote": (
            "CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM THÔNG TƯ Sửa đổi Thông tư 12/2021/TT-BNV"
        ),
        "confidence": 0.9,
    }
    clause_row = {
        **base_row, "id": "r-clause", "source_node_id": "n2",
        "condition_text": "trừ trường hợp hồ sơ cũ",
        "source_quote": "Điều 2. Sửa đổi Thông tư 12/2021/TT-BNV, trừ trường hợp hồ sơ cũ.",
    }
    deduped = _deduplicate_proposal_rows([motto_row, clause_row])
    assert len(deduped) == 1
    assert deduped[0]["id"] == "r-clause"


def test_condition_propagates_from_sibling_clause_and_relation_word_exception() -> None:
    """Bug 4 (retest): 'Trừ trường hợp...' in sibling clause or sentence with 'hết hiệu lực'."""
    parent = _article("Điều 5. Hiệu lực thi hành", "a1")
    c1 = NodeText(
        "c1", "clause", "000001:a1:c1",
        "1. Bãi bỏ Thông tư số 12/2021/TT-BNV ngày 01 tháng 01 năm 2021.",
        parent_id="a1",
    )
    c2 = NodeText(
        "c2", "clause", "000001:a1:c2",
        "2. Trừ trường hợp hồ sơ nộp trước ngày 01/01/2025 thì tiếp tục áp dụng.",
        parent_id="a1",
    )
    rels = _relations(parent, c1, c2)
    assert len(rels) == 1
    assert rels[0].condition and "trừ trường hợp" in rels[0].condition.lower()

    # Exception sentence that itself mentions "hết hiệu lực".
    a2 = _article(
        "Điều 6. Bãi bỏ Thông tư số 15/2021/TT-BNV ngày 02 tháng 02 năm 2021. "
        "Trừ trường hợp quy định tại Điều 7 thì hết hiệu lực từ ngày 01/01/2026.",
        "a2",
    )
    rels2 = _relations(a2)
    assert len(rels2) == 1
    assert rels2[0].condition and "trừ trường hợp" in rels2[0].condition.lower()


def test_parse_amend_item_stops_before_embedded_body_and_dedups_across_nodes() -> None:
    """Bug 5 (retest): embedded quoted/colon body never spawns fake node rows; dedup by target."""
    from app.effectivity.extract import node_amendment_items
    from app.effectivity.service import _deduplicate_proposal_rows

    # Unclosed straight quote / colon body must not scrape Điều 10, Điều 11 from body text.
    body_text = (
        '1. Sửa đổi khoản 2 Điều 4: "2. Cơ quan thực hiện theo Điều 10, Điều 11 và Điều 12.'
    )
    assert parse_amend_item(body_text) == [("modify", "khoản 2 Điều 4")]

    # Parent clause and child point targeting the same path emit only 1 node_amendment_item.
    head = _article("Điều 1. Sửa đổi, bổ sung Thông tư số 55/2021/TT-BCA như sau:", "a1")
    c1 = NodeText(
        "c1", "clause", "000001:a1:c1", "1. Sửa đổi khoản 2 Điều 4 như sau:", parent_id="a1"
    )
    p1 = NodeText(
        "p1", "point", "000001:a1:c1:p1", "a) Sửa đổi khoản 2 Điều 4 như sau:", parent_id="c1"
    )
    items = node_amendment_items([head, c1, p1], own_number_key="99/2025/tt-bca")
    assert len(items) == 1

    # Queue dedup merges rows with same target_document_id and equivalent target_path punctuation.
    row_a = {
        "id": "r1", "action": "modify", "scope": "node", "valid_from": None, "valid_to": None,
        "review_status": "draft", "proposed_by": "rule", "confidence": 0.85,
        "condition_text": None, "source_quote": "Sửa đổi khoản 1, Điều 4",
        "source_page": 1, "source_label": "Khoản 1 Điều 1", "source_node_id": "n1",
        "source_document_id": "src-1", "target_number": "04/2022/NQ-HĐND",
        "target_path": "Khoản 1, Điều 4", "target_expression": "Nghị quyết 04/2022/NQ-HĐND",
        "resolution_state": "resolved", "target_document_id": "tgt-1",
        "target_doc_number": "04/2022/NQ-HĐND", "target_title": "NQ 04",
        "target_node_id": None, "target_label": None, "model_version": "rule:effectivity-v1",
        "reviewer": None, "reviewed_at": None, "review_note": None, "review_batch_id": None,
    }
    row_b = {
        **row_a, "id": "r2", "source_node_id": "n2", "target_number": "4/2022/NQ-HĐND",
        "target_path": "khoản 1 Điều 4",
    }
    assert len(_deduplicate_proposal_rows([row_a, row_b])) == 1
    # Whole-document draft without valid_from collapses into the dated draft.
    doc_a = {**row_a, "id": "d1", "scope": "document", "target_path": None, "valid_from": None}
    doc_b = {
        **row_a, "id": "d2", "scope": "document", "target_path": None,
        "valid_from": date(2026, 7, 1),
    }
    deduped_doc = _deduplicate_proposal_rows([doc_a, doc_b])
    assert len(deduped_doc) == 1
    assert deduped_doc[0]["valid_from"] == date(2026, 7, 1)


@pytest.mark.asyncio
async def test_store_node_amendments_keeps_distinct_dates_and_dedups_same_date() -> None:
    """Regression: skip_keys keeps Điều 5 khoản 1 (2027-01-01) alongside Điều 4 (2026-07-01)."""
    from typing import Any

    from app.effectivity.store import extract_version_relations

    src_doc = uuid4()
    tgt_doc = uuid4()
    ver_id = uuid4()
    n_d4 = uuid4()
    n_d5 = uuid4()
    n_d5_k1 = uuid4()
    n_d5_k2 = uuid4()
    inserted_amendments: list[tuple[Any, ...]] = []

    class FakeConn:
        async def fetchrow(self, sql: str, *args: Any) -> Any:
            if "FROM document_versions" in sql:
                return {
                    "id": src_doc,
                    "doc_type": "circular",
                    "title": "Thông tư sửa đổi",
                    "document_number": "99/2026/TT-BCA",
                    "effective_from": date(2026, 7, 1),
                }
            return None

        async def fetch(self, sql: str, *args: Any) -> list[Any]:
            if "FROM document_nodes WHERE document_version_id" in sql:
                tt = "Thông tư số 12/2020/TT-BCA ngày 01 tháng 01 năm 2020"
                return [
                    (str(n_d4), "article", "000004:dieu:4",
                     f"Điều 4. Sửa đổi khoản 2 Điều 4 của {tt}.", 1, None),
                    (str(n_d5), "article", "000005:dieu:5",
                     f"Điều 5. Sửa đổi, bổ sung một số điều của {tt}", 1, None),
                    (str(n_d5_k1), "clause", "000005:dieu:5/khoan:1",
                     "1. Sửa đổi khoản 2 Điều 4 kể từ ngày 01 tháng 01 năm 2027 như sau: mới.",
                     1, str(n_d5)),
                    (str(n_d5_k2), "clause", "000005:dieu:5/khoan:2",
                     "2. Sửa đổi khoản 2 Điều 4 như sau: trùng ngày hiệu lực 01/7/2026.",
                     1, str(n_d5)),
                ]
            if "FROM documents d" in sql:
                return [
                    {
                        "id": tgt_doc,
                        "document_number": "12/2020/TT-BCA",
                        "key": "12/2020/tt-bca",
                        "doc_type": "circular",
                        "issuing_body": "Bộ Công an",
                        "publication_date": date(2020, 1, 1),
                    }
                ]
            return []

        async def fetchval(self, sql: str, *args: Any) -> Any:
            if "INSERT INTO node_amendments" in sql:
                inserted_amendments.append(args)
                return uuid4()
            return None

    await extract_version_relations(FakeConn(), ver_id)
    k2_rows = [
        args for args in inserted_amendments
        if any(a == "khoản 2 Điều 4" for a in args)
    ]
    assert len(k2_rows) == 2
    keys = {
        next(a for a in args if isinstance(a, str) and "12/2020/tt-bca" in a)
        for args in k2_rows
    }
    assert any(k.startswith("node|") for k in keys)
    dates = {next(a for a in args if isinstance(a, date)) for args in k2_rows}
    assert dates == {date(2026, 7, 1), date(2027, 1, 1)}


def test_parse_target_path_supports_phu_luc_chuong_muc() -> None:
    """Phụ lục I/01/bare, Chương II, and Mục 1 resolve against G0 tree paths."""
    import re

    from app.effectivity.node_paths import parse_target_path

    p_annex_1 = parse_target_path("Phụ lục I")
    assert len(p_annex_1) == 1
    assert re.search(p_annex_1[0], "000010:phuluc:I", re.IGNORECASE)
    assert re.search(p_annex_1[0], "000010:phuluc:1", re.IGNORECASE)
    assert not re.search(p_annex_1[0], "000010:phuluc:II", re.IGNORECASE)
    assert not re.search(p_annex_1[0], "000010:phuluc:I/tiep:2", re.IGNORECASE)

    p_annex_02 = parse_target_path("Phụ lục số 02")
    assert re.search(p_annex_02[0], "000011:phuluc:02", re.IGNORECASE)
    assert re.search(p_annex_02[0], "000011:phuluc:II", re.IGNORECASE)

    p_bare = parse_target_path("Phụ lục")
    assert re.search(p_bare[0], "000010:phuluc:", re.IGNORECASE)

    p_chapter = parse_target_path("Chương II")
    assert re.search(p_chapter[0], "000002:chuong:II", re.IGNORECASE)
    p_sec = parse_target_path("Mục 1")
    assert re.search(p_sec[0], "000002:chuong:II/muc:1", re.IGNORECASE)


@pytest.mark.asyncio
async def test_rematch_unresolved_resolves_phu_luc_and_pending_target_nodes() -> None:
    """When target doc is approved later, rematch_unresolved links target_node_id too."""
    import re
    from typing import Any

    from app.effectivity.store import rematch_unresolved

    target_doc = uuid4()
    annex_node = uuid4()
    clause_node = uuid4()
    amend_unlinked = uuid4()
    amend_doc_only = uuid4()
    updates: list[tuple[str, tuple[Any, ...]]] = []

    stored_nodes = [
        {"id": annex_node, "path": "000010:phuluc:I"},
        {"id": clause_node, "path": "000004:dieu:4/khoan:2"},
    ]

    class FakeConn:
        async def fetchval(self, sql: str, *args: Any) -> Any:
            if "SELECT document_number FROM documents" in sql:
                return "12/2020/TT-BCA"
            return None

        async def fetch(self, sql: str, *args: Any) -> list[Any]:
            if "FROM node_amendments" in sql and "target_document_id IS NULL" in sql:
                return [
                    {
                        "id": amend_unlinked,
                        "target_number": "12/2020/TT-BCA",
                        "target_doc_type": "circular",
                        "target_issue_date": None,
                        "target_path": "Phụ lục I",
                        "scope": "node",
                    }
                ]
            if "FROM node_amendments" in sql and "target_node_id IS NULL" in sql:
                return [{"id": amend_doc_only, "target_path": "khoản 2 Điều 4"}]
            if "FROM documents d" in sql:
                return [
                    {
                        "id": target_doc,
                        "document_number": "12/2020/TT-BCA",
                        "key": "12/2020/tt-bca",
                        "doc_type": "circular",
                        "issuing_body": "Bộ Công an",
                        "publication_date": date(2020, 1, 1),
                    }
                ]
            if "FROM document_nodes n" in sql and "n.path ~*" in sql:
                pattern = args[1]
                return [
                    {"id": n["id"]}
                    for n in stored_nodes
                    if re.search(pattern, n["path"], re.IGNORECASE)
                ]
            return []

        async def execute(self, sql: str, *args: Any) -> str:
            updates.append((sql, args))
            return "UPDATE 1"

    changed = await rematch_unresolved(FakeConn(), target_doc)
    assert changed == 2
    by_id = {args[0]: args for _, args in updates}
    assert by_id[amend_unlinked] == (amend_unlinked, target_doc, annex_node, "resolved")
    assert by_id[amend_doc_only] == (amend_doc_only, clause_node)






