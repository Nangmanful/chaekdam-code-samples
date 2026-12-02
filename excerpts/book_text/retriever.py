"""한 책의 색인을 만들고·불러오고·검색한다 (103 research R2).

- 벡터: LlamaIndex `VectorStoreIndex`(원문 + 예상 질문을 임베딩) — 저장/불러오기도 LlamaIndex
- 키워드: `bm25s` 직접(T002 — `llama-index-retrievers-bm25`는 PyStemmer 때문에 뺐다)
- 둘을 상호 순위 융합(RRF, k=60)으로 합쳐 상위 k개 — 결과는 **원문 순서**로 돌려준다(장면의 앞뒤가
  섞이지
  않게, contracts/reply-with-book-text.md)

예상 질문은 색인에만 쓰고 돌려주지 않는다(data-model).
"""

import json
from dataclasses import dataclass
from pathlib import Path

import bm25s
from llama_index.core import Settings, StorageContext, VectorStoreIndex, load_index_from_storage
from llama_index.core.schema import TextNode

# LlamaIndex는 LLM을 지정하지 않으면 OpenAI를 기본으로 잡는다(실험에서 확인). 이 패키지는 LLM을 쓰지
# 않는다
Settings.llm = None

RRF_K = 60
CANDIDATES = 10
_META_HIDDEN_FROM_EMBED = ["order", "position", "chapter"]

#: 매니페스트 `endingFrom`부터 끝까지의 대목에 붙는 자리 표시(US4 · C37)
ENDING = "결말"
#: 결말 대목에 고정으로 붙이는 예상 질문. "마지막에 어떻게 돼?"는 결말 장면과 겹치는 낱말이 없어
#: 예상 질문만으로는 결말 대목을 못 찾았다(docs/experiments/book-text-grounding.md 1차)
ENDING_QUESTIONS = ("결말이 어떻게 돼?", "마지막에 어떻게 끝나?", "끝에 가서 결국 어떻게 됐어?")


@dataclass(frozen=True)
class Passage:
    order: int
    text: str
    position: str
    chapter: str | None


@dataclass(frozen=True)
class PassageNode:
    """색인에 들어가는 대목 하나 — 예상 질문을 함께 든다."""

    order: int
    text: str
    position: str
    chapter: str | None
    questions: tuple[str, ...]

    def index_questions(self) -> tuple[str, ...]:
        """색인에 쓰는 질문 — 예상 질문에, 결말 대목이면 고정 질문을 더한다."""
        return self.questions + (ENDING_QUESTIONS if self.position == ENDING else ())

    def embed_text(self) -> str:
        questions = self.index_questions()
        if not questions:
            return self.text
        return f"예상 질문: {' / '.join(questions)}\n\n{self.text}"


def position_of(start: int, total: int) -> str:
    """원문 길이를 셋으로 나눈 자리 — 근거 블록 제목에 붙는다(FR-010 · US4)."""
    if total <= 0:
        return "앞부분"
    ratio = start / total
    return "앞부분" if ratio < 1 / 3 else "중간" if ratio < 2 / 3 else "뒷부분"


def _text_node(node: PassageNode) -> TextNode:
    metadata: dict[str, object] = {
        "order": node.order,
        "position": node.position,
        "chapter": node.chapter or "",
    }
    if node.questions:
        # 다음 판이 원문이 같은 대목의 질문을 다시 쓴다(indexer `previous_questions`)
        metadata["예상 질문"] = " / ".join(node.questions)
    if node.position == ENDING:
        metadata["결말 질문"] = " / ".join(ENDING_QUESTIONS)
    return TextNode(
        id_=f"p{node.order:06d}",
        text=node.text,
        metadata=metadata,
        excluded_embed_metadata_keys=_META_HIDDEN_FROM_EMBED,
        excluded_llm_metadata_keys=[*_META_HIDDEN_FROM_EMBED, "예상 질문", "결말 질문"],
    )


def build_book_index(nodes: list[PassageNode], out_dir: Path, embed_model) -> None:
    """한 책의 색인을 `out_dir`에 저장한다. 벡터와 BM25가 같은 노드 순서를 쓴다."""
    out_dir.mkdir(parents=True, exist_ok=True)
    text_nodes = [_text_node(n) for n in nodes]
    index = VectorStoreIndex(text_nodes, embed_model=embed_model, show_progress=False)
    index.storage_context.persist(persist_dir=str(out_dir / "vector"))

    corpus_tokens = bm25s.tokenize([n.embed_text() for n in nodes], show_progress=False)
    bm25 = bm25s.BM25()
    bm25.index(corpus_tokens, show_progress=False)
    bm25.save(str(out_dir / "bm25"))
    (out_dir / "nodes.json").write_text(
        json.dumps([t.node_id for t in text_nodes], ensure_ascii=False), encoding="utf-8"
    )


class BookIndex:
    """불러온 한 책의 색인. 대화 서비스가 LRU로 들고 있는다."""

    def __init__(self, directory: Path, embed_model) -> None:
        storage = StorageContext.from_defaults(persist_dir=str(directory / "vector"))
        self._index = load_index_from_storage(storage, embed_model=embed_model)
        self._bm25 = bm25s.BM25.load(str(directory / "bm25"))
        self._node_ids: list[str] = json.loads((directory / "nodes.json").read_text("utf-8"))
        self._docstore = self._index.docstore

    def search(self, query: str, top_k: int, *, in_text_order: bool = True) -> list[Passage]:
        """상위 `top_k` 대목.

        응답에는 원문 순서로 넘긴다 — 평가만 `in_text_order=False`로 순위를 본다.
        """
        if not query.strip():
            return []
        vector_hits = self._index.as_retriever(similarity_top_k=CANDIDATES).retrieve(query)
        vector_ranked = [hit.node.node_id for hit in vector_hits]

        k = min(CANDIDATES, len(self._node_ids))
        docs, _scores = self._bm25.retrieve(
            bm25s.tokenize([query], show_progress=False), k=k, show_progress=False
        )
        bm25_ranked = [self._node_ids[int(i)] for i in docs[0]]

        fused: dict[str, float] = {}
        for ranked in (vector_ranked, bm25_ranked):
            for rank, node_id in enumerate(ranked):
                fused[node_id] = fused.get(node_id, 0.0) + 1.0 / (RRF_K + rank + 1)
        ranked = sorted(fused, key=lambda node_id: fused[node_id], reverse=True)

        # **결말 대목은 1위일 때만 싣는다**(C37 · FR-010). 프롬프트로 "묻지 않은 결말은
        # 쓰지 마라"고만 하면 모델이 4·5위에 섞인 결말을 끌어다 말했다(2026-11-13 실기기 —
        # 운수 좋은 날 "설렁탕을 사다 주려던 이유"에 아내의 죽음을 꺼냈다). 결말을 직접 물으면
        # 결말 대목이 1위로 오고(결말 질문이 함께 색인돼 있다 — ENDING_QUESTIONS), 그때는
        # 결말 대목을 함께 싣는다
        passages: list[Passage] = []
        allow_ending = True
        for node_id in ranked:
            node = self._docstore.get_node(node_id)
            meta = node.metadata
            passage = Passage(
                order=int(meta["order"]),
                text=node.get_content(),
                position=str(meta["position"]),
                chapter=str(meta["chapter"]) or None,
            )
            if not passages:
                allow_ending = passage.position == ENDING
            elif passage.position == ENDING and not allow_ending:
                continue
            passages.append(passage)
            if len(passages) == top_k:
                break
        return sorted(passages, key=lambda p: p.order) if in_text_order else passages
