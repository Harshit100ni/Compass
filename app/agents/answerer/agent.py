from dataclasses import dataclass

from app.agents.answerer.prompt import ANSWERER_PERSONA
from app.protocols import LLM, Message, RetrievedChunk


@dataclass(frozen=True)
class Citation:
    source: str
    doc_title: str
    header_path: str
    section_number: str


@dataclass(frozen=True)
class AnswerWithCitations:
    answer: str
    citations: list[Citation]


def _format_chunks(chunks: list[RetrievedChunk]) -> str:
    blocks = []
    for i, retrieved in enumerate(chunks, start=1):
        c = retrieved.chunk
        section_label = f"§{c.section_number}" if c.section_number else "(top)"
        header = c.header_path or "(top)"
        blocks.append(f"[Chunk {i}] {c.doc_title} > {header} {section_label}\n{c.content}")
    return "\n\n---\n\n".join(blocks)


def _to_citation(chunk: RetrievedChunk) -> Citation:
    c = chunk.chunk
    return Citation(
        source=c.source,
        doc_title=c.doc_title,
        header_path=c.header_path,
        section_number=c.section_number,
    )


class Answerer:
    def __init__(self, llm: LLM, persona: str = ANSWERER_PERSONA):
        self._llm = llm
        self._persona = persona

    async def answer(self, query: str, chunks: list[RetrievedChunk]) -> AnswerWithCitations:
        user_prompt = (
            f"User question:\n{query}\n\nHandbook chunks:\n{_format_chunks(chunks)}\n\nAnswer:"
        )
        text = await self._llm.complete(
            messages=[
                Message(role="system", content=self._persona),
                Message(role="user", content=user_prompt),
            ],
            temperature=0.2,
        )
        return AnswerWithCitations(
            answer=text,
            citations=[_to_citation(c) for c in chunks],
        )
