from app.documents.native_pdf import ExtractedPage
from app.documents.node_writer import anchor_nodes
from app.documents.tree_parser import OUTLINE_SOFT_MAX_CHARS, parse_legal_tree
from app.storage.comprehensive import heading_of
from app.workflow.chat_answer import split_label


def test_does_not_invent_article_for_unstructured_document() -> None:
    pages = [ExtractedPage(1, 595, 842, 0, "Hướng dẫn thực hiện\nNội dung hướng dẫn.", ())]
    nodes = parse_legal_tree(pages)
    assert {node.node_type for node in nodes} == {"paragraph"}
    assert all(node.node_type != "article" for node in nodes)


def test_parses_explicit_article_and_clause() -> None:
    pages = [ExtractedPage(1, 595, 842, 0, "Điều 5. Quy định chung\n1. Nội dung áp dụng.", ())]
    nodes = parse_legal_tree(pages)
    assert {node.node_type for node in nodes} == {"article", "clause"}


def test_continuation_stays_with_point_and_page_number_is_ignored() -> None:
    pages = [
        ExtractedPage(
            1,
            595,
            842,
            0,
            "Điều 2. Quy định\n1. Khoản một\na) Điểm a\nNội dung tiếp của điểm a",
            (),
        ),
        ExtractedPage(2, 595, 842, 0, "2\nNội dung qua trang\nb) Điểm b\n2. Khoản hai", ()),
    ]
    nodes = parse_legal_tree(pages)
    assert [node.node_type for node in nodes] == ["article", "clause", "point", "point", "clause"]
    assert nodes[2].text_original == "a) Điểm a\nNội dung tiếp của điểm a\nNội dung qua trang"
    assert nodes[3].text_original == "b) Điểm b"
    assert nodes[4].text_original == "2. Khoản hai"


def test_ocr_nodes_keep_low_parse_confidence_for_review() -> None:
    pages = [
        ExtractedPage(
            1,
            595,
            842,
            0,
            "Điều 1. Phạm vi\n1. Nội dung OCR",
            (),
            extraction_method="local_ocr",
            text_quality="needs_review",
        )
    ]
    nodes = parse_legal_tree(pages)
    assert [node.node_type for node in nodes] == ["article", "clause"]
    assert all(node.parse_confidence <= 0.5 for node in nodes)


def test_words_chuong_trinh_and_muc_tieu_are_not_section_headings() -> None:
    pages = [ExtractedPage(
        1, 595, 842, 0,
        "Điều 1. Phạm vi\n1. Nội dung\na) Quy định\n"
        "Chương trình áp dụng\nMục tiêu thực hiện\nb) Quy định khác", (),
    )]
    nodes = parse_legal_tree(pages)
    assert [node.node_type for node in nodes] == ["article", "clause", "point", "point"]
    assert "Chương trình áp dụng" in nodes[2].text_original
    assert "Mục tiêu thực hiện" in nodes[2].text_original


def test_explicit_numbered_sections_remain_headings() -> None:
    pages = [ExtractedPage(
        1, 595, 842, 0, "Chương II. Quy định\nMục 1. Nguyên tắc\nĐiều 3. Nội dung", (),
    )]
    assert [node.node_type for node in parse_legal_tree(pages)] == ["heading", "heading", "article"]


def test_outline_mode_parses_report_hierarchy_and_anchors_cleanly() -> None:
    page1_text = "\n".join([
        "UBND TỈNH X",
        "BÁO CÁO",
        "Kết quả thực hiện kế hoạch quý I năm 2026",
        "I. Tình hình thực hiện",
        "1. Kết quả thu ngân sách",
        "1.1. Nguồn thu nội địa",
        "Tổng thu đạt 1.5 tỷ đồng, tăng 12,4% so với cùng kỳ.",
        "2.2. Nguồn thu khác",
        "Tỷ lệ giải ngân đạt 85% kế hoạch.",
        "II. Nhiệm vụ trọng tâm quý II",
        "1. Đẩy mạnh cải cách hành chính",
        "Giao Sở Nội vụ chủ trì triển khai.",
    ])
    page2_text = "\n".join([
        "2",
        "2. Hoàn thiện hạ tầng số",
        "Hoàn thành trong tháng 6/2026.",
        "Nơi nhận:",
        "- Như trên;",
        "- Lưu: VT.",
    ])
    pages = [
        ExtractedPage(1, 595, 842, 0, page1_text, ()),
        ExtractedPage(2, 595, 842, 0, page2_text, ()),
    ]
    nodes = parse_legal_tree(pages)

    # No Điều is fabricated; hierarchy uses part/heading/section/paragraph enum values.
    assert all(node.node_type != "article" for node in nodes)
    by_label = {node.citation_label: node for node in nodes if node.citation_label}
    assert "Mục I" in by_label
    assert "Mục I.1" in by_label
    assert "Mục 1.1" in by_label
    assert "Mục II" in by_label
    assert "Mục II.1" in by_label
    assert "Mục II.2" in by_label
    assert "Nơi nhận và chữ ký" in by_label

    # Numeric data "1.5 tỷ" must not be misread as a section heading.
    sec_1_1 = by_label["Mục 1.1"]
    assert "1.5 tỷ đồng" in sec_1_1.text_original
    assert sec_1_1.parent_index is not None
    assert nodes[sec_1_1.parent_index].citation_label == "Mục I.1"

    # Recipient block is detached from the last substantive section.
    sec_ii_2 = by_label["Mục II.2"]
    assert "Nơi nhận" not in sec_ii_2.text_original
    assert by_label["Nơi nhận và chữ ký"].parent_index is None

    # Every node anchors byte-for-byte back to its source page(s).
    anchors = anchor_nodes({1: page1_text, 2: page2_text}, nodes)
    assert all(item is not None for item in anchors)


def test_outline_mode_splits_numbered_official_letter_and_ignores_toc_or_year() -> None:
    text = "\n".join([
        "VĂN PHÒNG CHÍNH PHỦ",
        "Số: 12449/VPCP-KGVX",
        "V/v tăng cường công tác truyền thông trong lĩnh vực y tế",
        "1. Mục lục minh họa .......... 5",
        "2026. Năm triển khai chương trình mới.",
        "Xét đề xuất, kiến nghị của Bộ Y tế, Phó Thủ tướng có ý kiến như sau:",
        "1. Bộ Y tế chủ động có kế hoạch truyền thông, định hướng dư luận.",
        "2. Bộ Công an và các bộ liên quan phối hợp triển khai thực hiện.",
        "Nơi nhận:",
        "- Như trên;",
    ])
    pages = [ExtractedPage(1, 595, 842, 0, text, ())]
    nodes = parse_legal_tree(pages)
    labels = [node.citation_label for node in nodes]
    assert "Mục 1" in labels
    assert "Mục 2" in labels
    assert "Nơi nhận và chữ ký" in labels
    # TOC line and "2026." stay inside the preamble paragraph, not separate sections.
    assert "Mục lục minh họa" in nodes[0].text_original
    assert "2026." in nodes[0].text_original


def test_outline_mode_soft_splits_long_section_within_embedding_window() -> None:
    body_lines = [
        f"- Dòng nội dung báo cáo số {idx}: kết quả thực hiện đạt chỉ tiêu kế hoạch đề ra."
        for idx in range(1, 45)
    ]
    text = "I. Tình hình thực hiện\n1. Kết quả chi tiết\n" + "\n".join(body_lines)
    pages = [ExtractedPage(1, 595, 842, 0, text, ())]
    nodes = parse_legal_tree(pages)
    assert len(nodes) >= 3
    for node in nodes:
        assert len(node.text_original) <= OUTLINE_SOFT_MAX_CHARS + 120
    continuations = [n for n in nodes if "/tiep:" in n.path_key]
    assert continuations
    assert continuations[0].citation_label == "Mục I.1 (phần 2)"
    # Continuation keeps its parent heading and readable label in chat_answer.
    label, heading = split_label(
        continuations[0].citation_label or "",
        "1. Kết quả chi tiết",
        continuations[0].node_type,
        f"000003:{continuations[0].path_key}",
    )
    assert label == "Mục I.1 (phần 2)"
    assert heading == "1. Kết quả chi tiết"
    assert heading_of({
        "parent1": "1. Kết quả chi tiết",
        "parent1_type": "section",
        "parent2": "I. Tình hình thực hiện",
        "parent2_type": "heading",
    }) == "1. Kết quả chi tiết"
