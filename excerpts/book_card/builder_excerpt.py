# Review-only excerpts; original bodies retained. See docs/02-book-card.md.
from __future__ import annotations

WEB_SEARCH_TOOL = "web_search_20250305"


_MAX_RESEARCH_ROUNDS = 3


_DIGITS = re.compile(r"\d{2,}")


_MAX_TOKENS = 16000


_CHECK_ROUNDS = 2


_SINGLE_FIELDS = ("intro", "setting", "themes")


@dataclass(frozen=True)
class _Source:
    url: str
    title: str
    cited_text: str


@dataclass(frozen=True)
class Statement:
    """웹 검색이 출처를 붙여 돌려준 문장 하나.

    `context`는 그 문장이 들어 있던 조사 글의 한 줄이다. 출처는 설명 조각에만 붙고 인물 이름은
    같은 줄의 출처 없는 앞부분("- 선자: …")에 있는 일이 잦다 — 누구 이야기인지 알리는 데만 쓴다.
    사실의 근거는 `text`와 출처 글뿐이다(실측 『파친코』: 인물 문장이 주어 없는 조각이 돼
    카드가 얇았다).
    """

    text: str
    sources: tuple[_Source, ...]
    context: str = ""


@dataclass(frozen=True)
class _Claim:
    """카드의 한 항목. `field`는 `intro`·`setting`·`themes`·`character`·`plot`."""

    field: str
    text: str
    evidence: tuple[int, ...]
    name: str = ""
    part: str = ""

    @property
    def where(self) -> str:
        if self.field == "character":
            return f"인물 {self.name}"
        if self.field == "plot":
            return f"줄거리 {self.part}"
        return self.field


def digits_supported(statement: Statement) -> bool:
    """문장 속 두 자리 이상 숫자가 모두 그 출처 글에 있다."""
    cited = " ".join(source.cited_text for source in statement.sources)
    return all(digits in cited for digits in _DIGITS.findall(statement.text))


class _TruncatedError(Exception):
    """JSON 단계의 답이 토큰 상한에서 잘렸다 — `_call`이 한 번 다시 부른다."""


class BookCardBuilder:
    async def _research(self, request: BookCardRequest, usage: _Usage) -> list[Statement]:
        # 검색 상한은 카드 하나의 조사 전체에 건다 — `max_uses`는 요청 하나의 상한이라 `pause_turn`
        # 이어 받기·빈 조사 재시도마다 다시 채워졌다(실측 8판 『달러구트』 9번 · 14.5¢)
        def remaining() -> int:
            return self._max_searches - usage.searches

        tool: dict[str, object] = {
            "type": WEB_SEARCH_TOOL,
            "name": "web_search",
            "max_uses": remaining(),
            "user_location": {"type": "approximate", "country": "KR"},
        }
        if self._blocked:
            tool["blocked_domains"] = self._blocked
        messages: list[dict[str, object]] = [
            {"role": "user", "content": "\n".join(_book_lines(request))}
        ]
        content: list[Any] = []
        for _ in range(_MAX_RESEARCH_ROUNDS):
            message = await self._call(
                "research",
                usage,
                system=RESEARCH_SYSTEM,
                messages=messages,
                tools=[tool],
            )
            content += list(message.content)
            # 상한을 다 썼으면 이어 받지 않고 받은 만큼 쓴다
            if message.stop_reason != "pause_turn" or remaining() <= 0:
                break
            # 서버 도구가 멈춘 자리에서 이어 받는다 — 받은 내용을 그대로 돌려준다
            messages = [*messages, {"role": "assistant", "content": message.content}]
            tool = {**tool, "max_uses": remaining()}
        return _statements_from(content)


    async def _check(
        self,
        claims: list[_Claim],
        statements: list[Statement],
        usage: _Usage,
        *,
        document: bool = False,
    ) -> tuple[list[_Claim], int]:
        if not claims:
            return [], 0
        lines: list[str] = []
        for i, claim in enumerate(claims):
            lines.append(f"### 항목 {i} ({claim.where})\n{claim.text}\n근거:")
            for e in claim.evidence:
                if document:
                    # 문서 판은 문장이 곧 출처 글이다 — 두 번 싣지 않는다
                    source = statements[e].sources[0]
                    lines.append(f"- [{e}] 출처 글: ({_host(source.url)}) {statements[e].text}")
                    if statements[e].context:
                        lines.append(f"  문맥: {statements[e].context}")
                    continue
                # 출처 글마다 어느 곳의 글인지 붙인다 — 세부 값은 서로 다른 곳 둘이 받쳐야 한다
                cited = " / ".join(
                    f"({_host(source.url)}) {source.cited_text}" for source in statements[e].sources
                )
                lines.append(f"- [{e}] {statements[e].text}\n  출처 글: {cited}")
                if statements[e].context:
                    lines.append(f"  문맥: {statements[e].context}")
        # 같은 입력을 _CHECK_ROUNDS번 따로 판정해 모두 true인 항목만 남긴다 — 한 번 판정은 같은
        # 항목에도 흔들렸다(실측 5판: 주어 오류를 3번 중 2번만 잡음)
        passed: set[int] | None = None
        for _ in range(_CHECK_ROUNDS):
            message = await self._call(
                "check",
                usage,
                system=CHECK_SYSTEM_DOCUMENT if document else CHECK_SYSTEM,
                messages=[{"role": "user", "content": "\n".join(lines)}],
                output_config={
                    "format": {
                        "type": "json_schema",
                        "schema": CHECK_SCHEMA_DOCUMENT if document else CHECK_SCHEMA,
                    }
                },
            )
            # 판정이 없는 항목도 지운다 — 확인되지 않은 것은 카드에 없다(FR-004)
            round_passed = {
                r.get("id")
                for r in _json_of(message).get("results", [])
                if isinstance(r, dict) and r.get("supported") is True
            }
            passed = round_passed if passed is None else passed & round_passed
        kept = [claim for i, claim in enumerate(claims) if i in (passed or set())]
        return kept, len(claims) - len(kept)


    async def _call(self, step: str, usage: _Usage, **kwargs: Any) -> Any:
        # JSON 단계(묶기·확인·결말)가 상한까지 쓰다 잘리는 일이 가끔 있다 — 같은 입력이 다음엔
        # 정상으로 끝났으므로 한 번만 다시 부른다(실측: 6번 중 2번, 묶기·확인 각 1번)
        try:
            return await self._call_once(step, usage, **kwargs)
        except _TruncatedError:
            return await self._call_once(step, usage, retry_truncated=False, **kwargs)


    async def _call_once(
        self, step: str, usage: _Usage, *, retry_truncated: bool = True, **kwargs: Any
    ) -> Any:
        task = f"book_card_{step}"
        started = time.perf_counter()
        try:
            message = await self._client.messages.create(
                model=self._model, max_tokens=_MAX_TOKENS, timeout=self._timeout, **kwargs
            )
        except Exception as exc:
            _log_call(
                task=task,
                latency_ms=(time.perf_counter() - started) * 1000,
                ok=False,
                model=self._model,
                error=type(exc).__name__,
            )
            raise _upstream_failed() from exc
        usage.add(message)
        stop = getattr(message, "stop_reason", None)
        _log_call(
            task=task,
            latency_ms=(time.perf_counter() - started) * 1000,
            ok=stop != "refusal",
            model=self._model,
            tokens_in=getattr(message.usage, "input_tokens", 0),
            tokens_out=getattr(message.usage, "output_tokens", 0),
            stop=stop,
        )
        # 거절은 장애처럼 다룬다 — 나중에 다시 시도한다. 조사 단계의 잘림은 받은 만큼 쓴다
        if stop == "refusal":
            raise _upstream_failed()
        if stop == "max_tokens" and step != "research":
            if retry_truncated:
                raise _TruncatedError()
            raise _upstream_failed()
        return message


def _statements_from(content: list[Any]) -> list[Statement]:
    """출처(citation)가 붙은 글 블록만 문장으로 남긴다. 문장마다 그 블록이 놓인 줄을 문맥으로."""
    texts = [b for b in content if getattr(b, "type", "") == "text"]
    # 조사 글 전체를 이어 붙이고 블록마다 자리를 적는다 — 문맥은 같은 줄의 앞부분이다
    full = ""
    spans: list[tuple[int, int]] = []
    for block in texts:
        start = len(full)
        full += getattr(block, "text", "") or ""
        spans.append((start, len(full)))
    statements: list[Statement] = []
    for block, (start, end) in zip(texts, spans, strict=True):
        citations = getattr(block, "citations", None) or []
        sources = tuple(
            _Source(
                url=getattr(c, "url", "") or "",
                title=getattr(c, "title", "") or "",
                cited_text=getattr(c, "cited_text", "") or "",
            )
            for c in citations
            if getattr(c, "url", None)
        )
        text = (getattr(block, "text", "") or "").strip()
        if sources and text:
            statements.append(
                Statement(text=text, sources=sources, context=_line_context(full, start, end, text))
            )
    return statements


_CONTEXT_BEFORE = (
    200  # 문맥으로 붙이는 블록 앞 글자 수 상한 — 주어는 대개 줄 머리나 바로 앞 문장에 있다
)


def _line_context(full: str, start: int, end: int, text: str) -> str:
    """`full[start:end]` 블록이 놓인 줄의 머리부터 블록 끝까지. 블록과 같으면 빈 문자열."""
    line_start = full.rfind("\n", 0, start) + 1
    head = max(line_start, start - _CONTEXT_BEFORE)
    window = full[head:end].replace("**", "").strip()
    window = re.sub(r"^[-*#\s]+", "", window)
    if head > line_start:
        window = "…" + window
    return "" if window == text else window


def _claims_from(draft: dict[str, Any], statement_count: int) -> tuple[list[_Claim], int]:
    """묶기 결과를 항목 목록으로. 근거 번호가 없거나 틀린 항목은 버린다 — (항목, 버린 수)."""
    raw: list[_Claim] = []

    def evidence(value: Any) -> tuple[int, ...]:
        if not isinstance(value, list):
            return ()
        ids = [e for e in value if isinstance(e, int) and not isinstance(e, bool)]
        return tuple(dict.fromkeys(e for e in ids if 0 <= e < statement_count))

    for name in _SINGLE_FIELDS:
        item = draft.get(name)
        if isinstance(item, dict) and str(item.get("text", "")).strip():
            raw.append(_Claim(name, str(item["text"]).strip(), evidence(item.get("evidence"))))
    for c in draft.get("characters") or []:
        if (
            isinstance(c, dict)
            and str(c.get("text", "")).strip()
            and str(c.get("name", "")).strip()
        ):
            raw.append(
                _Claim(
                    "character",
                    str(c["text"]).strip(),
                    evidence(c.get("evidence")),
                    name=str(c["name"]).strip(),
                )
            )
    for p in draft.get("plot") or []:
        if isinstance(p, dict) and str(p.get("text", "")).strip() and p.get("part") in PLOT_PARTS:
            raw.append(
                _Claim("plot", str(p["text"]).strip(), evidence(p.get("evidence")), part=p["part"])
            )
    kept = [claim for claim in raw if claim.evidence]
    return kept, len(raw) - len(kept)


