import re
from pathlib import Path

from langchain_text_splitters import MarkdownHeaderTextSplitter, RecursiveCharacterTextSplitter

from app.protocols import Chunk

DEFAULT_CHUNK_SIZE = 400
DEFAULT_CHUNK_OVERLAP = 50

_HEADERS_TO_SPLIT_ON = [("#", "h1"), ("##", "h2"), ("###", "h3")]
_SECTION_NUMBER_RE = re.compile(r"^\s*(\d+(?:\.\d+)*)")


def chunk_document(
    text: str,
    source: str,
    *,
    chunk_size: int = DEFAULT_CHUNK_SIZE,
    chunk_overlap: int = DEFAULT_CHUNK_OVERLAP,
) -> list[Chunk]:
    """Split a Markdown document into header-aware, token-budgeted chunks.

    Sections come from H1/H2/H3 boundaries; any section that exceeds the
    token budget is recursively split. Each chunk's content is prefixed
    with the document title and header path for hybrid-search and citation.
    """
    header_splitter = MarkdownHeaderTextSplitter(
        headers_to_split_on=_HEADERS_TO_SPLIT_ON,
        strip_headers=True,
    )
    body_splitter = RecursiveCharacterTextSplitter.from_tiktoken_encoder(
        encoding_name="cl100k_base",
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
    )

    sections = header_splitter.split_text(text)
    doc_title = _resolve_doc_title(sections, source)

    chunks: list[Chunk] = []
    for section in sections:
        header_path = _build_header_path(section.metadata)
        section_number = _extract_section_number(section.metadata)

        for body in body_splitter.split_text(section.page_content):
            content = _prepend_header_context(body, doc_title, header_path)
            chunks.append(
                Chunk(
                    content=content,
                    source=source,
                    doc_title=doc_title,
                    header_path=header_path,
                    section_number=section_number,
                    chunk_index=len(chunks),
                )
            )

    return chunks


def _resolve_doc_title(sections: list, source: str) -> str:
    for section in sections:
        h1 = section.metadata.get("h1")
        if h1:
            return h1.strip()
    return Path(source).stem


def _build_header_path(metadata: dict[str, str]) -> str:
    parts = [metadata.get(level, "").strip() for level in ("h2", "h3")]
    return " > ".join(p for p in parts if p)


def _extract_section_number(metadata: dict[str, str]) -> str:
    deepest = metadata.get("h3") or metadata.get("h2") or ""
    match = _SECTION_NUMBER_RE.match(deepest)
    return match.group(1) if match else ""


def _prepend_header_context(body: str, doc_title: str, header_path: str) -> str:
    prefix = f"{doc_title} — {header_path}" if header_path else doc_title
    return f"{prefix}\n\n{body}"
