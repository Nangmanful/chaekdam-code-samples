"""카드 문서의 모양 (104 data-model · research R7).

**출처와 상관없는 하나의 모양이다**(FR-023). 모든 항목은 `sourceRefs`로 `sources`의 번호를 가리킨다.
첫 판의 출처는
웹(`WEB`)뿐이고, 원문에서 만든 카드(D-51)는 같은 모양에 다른 `kind`의 출처를 넣으면 된다.

출판사·출간 연도 칸이 **없다** — 서지는 판본마다 다르므로 응답 때 사용자의 책 행에서 붙인다(FR-006).
"""

from enum import StrEnum
from typing import Literal

from pydantic import Field

from ..schemas import CamelModel

#: 줄거리 칸의 네 자리. 결말·결정적 반전은 `결말`에만 둔다(FR-007)
PLOT_PARTS = ("앞부분", "중간", "뒷부분", "결말")
ENDING = "결말"

PlotPart = Literal["앞부분", "중간", "뒷부분", "결말"]


class BookCardStatus(StrEnum):
    READY = "READY"
    #: 같은 작품임을 확인하지 못했거나 남은 항목이 없다(FR-003 · US4)
    NOT_FOUND = "NOT_FOUND"
    #: 103 원문 매니페스트에 맞는 책 — 만들지 않는다(FR-020)
    HAS_BOOK_TEXT = "HAS_BOOK_TEXT"


class CardItem(CamelModel):
    text: str
    source_refs: list[int] = Field(min_length=1)


class CardCharacter(CamelModel):
    """한 사람만 다룬다(FR-008)."""

    name: str
    text: str
    source_refs: list[int] = Field(min_length=1)


class CardPlot(CamelModel):
    part: PlotPart
    text: str
    source_refs: list[int] = Field(min_length=1)


class CardSource(CamelModel):
    kind: Literal["WEB"] = "WEB"
    url: str
    title: str = ""
    # 출처 페이지의 글(인용 조각)은 담지 않는다 — 만드는 동안 확인 단계에서만 쓰고 버린다.
    # 카드는 웹 글의 표현이 아니라 사실만 남긴다(D-50 · 2026-11-16). 운영자는 주소로 원문을 본다


class CardBuild(CamelModel):
    model: str
    built_at: str
    searches: int = 0
    cost_usd: float = 0.0


class BookCardDocument(CamelModel):
    schema_version: int = 1
    intro: CardItem | None = None
    setting: CardItem | None = None
    characters: list[CardCharacter] = Field(default_factory=list)
    plot: list[CardPlot] = Field(default_factory=list)
    themes: CardItem | None = None
    sources: list[CardSource] = Field(default_factory=list)
    build: CardBuild

    def is_empty(self) -> bool:
        return not (self.intro or self.setting or self.characters or self.plot or self.themes)


class BookCardRequest(CamelModel):
    """`POST /internal/ai/book-card` 요청 (contracts/internal-book-card.md).

    **사용자 id·책 id·대화 내용 필드가 없다**(FR-009). 모르는 필드는 버린다(pydantic 기본 `ignore`).
    서지는 같은 작품인지 가리는 데만 쓰고 카드에 넣지 않는다(FR-006).
    """

    title: str = Field(min_length=1, max_length=255)
    author: str = Field(min_length=1, max_length=255)
    publisher: str | None = Field(default=None, max_length=255)
    published_year: int | None = None
    isbn: str | None = Field(default=None, max_length=20)


class BookCardResponse(CamelModel):
    status: BookCardStatus
    card: BookCardDocument | None = None
