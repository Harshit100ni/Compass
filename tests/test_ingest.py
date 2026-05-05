import uuid

from app.adapters.weaviate_store import chunk_uuid
from app.ingest.chunker import chunk_document


def test_doc_title_taken_from_h1():
    chunks = chunk_document("# Leave Policy\n## A\nbody", source="anything.md")
    assert chunks[0].doc_title == "Leave Policy"


def test_doc_title_falls_back_to_filename_stem_when_no_h1():
    chunks = chunk_document("## Section without H1\nbody", source="loose_policy.md")
    assert chunks[0].doc_title == "loose_policy"


def test_header_path_includes_h2_and_h3_excludes_h1():
    chunks = chunk_document("# Doc\n## Outer\n### Inner\nbody", source="d.md")
    assert chunks[0].header_path == "Outer > Inner"


def test_section_number_extracted_from_deepest_numeric_header():
    chunks = chunk_document("# Doc\n## 2 Outer\n### 2.1 Inner\nbody", source="d.md")
    assert chunks[0].section_number == "2.1"


def test_section_number_is_empty_when_headers_are_unnumbered():
    chunks = chunk_document("# Doc\n## Overview\nbody", source="d.md")
    assert chunks[0].section_number == ""


def test_chunk_index_is_monotonic_starting_at_zero():
    chunks = chunk_document("# D\n## A\nx\n## B\ny\n## C\nz\n", source="d.md")
    assert [c.chunk_index for c in chunks] == list(range(len(chunks)))


def test_content_is_prefixed_with_doc_title_and_header_path():
    chunks = chunk_document("# Doc\n## 1. Section\nBody.\n", source="d.md")
    assert chunks[0].content.startswith("Doc — 1. Section\n\n")


def test_oversize_section_splits_into_multiple_chunks_with_shared_metadata():
    long_body = " ".join(["sentence."] * 800)
    chunks = chunk_document(
        f"# Doc\n## 1. Long\n{long_body}\n",
        source="d.md",
        chunk_size=200,
        chunk_overlap=20,
    )
    assert len(chunks) > 1
    assert all(c.header_path == "1. Long" for c in chunks)


def test_document_without_any_headers_still_produces_a_chunk():
    chunks = chunk_document("Just plain prose, no headers anywhere.", source="plain.md")
    assert len(chunks) >= 1
    assert chunks[0].doc_title == "plain"
    assert chunks[0].header_path == ""
    assert chunks[0].section_number == ""


def test_chunk_uuid_is_deterministic():
    assert chunk_uuid("doc.md", 0) == chunk_uuid("doc.md", 0)


def test_chunk_uuid_changes_when_either_input_changes():
    base = chunk_uuid("doc.md", 0)
    assert chunk_uuid("doc.md", 1) != base
    assert chunk_uuid("other.md", 0) != base


def test_chunk_uuid_returns_uuid_version_5():
    result = chunk_uuid("doc.md", 0)
    assert isinstance(result, uuid.UUID)
    assert result.version == 5
