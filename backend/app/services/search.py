import re

from pgvector.sqlalchemy import Vector
from sqlalchemy import bindparam, text
from sqlalchemy.orm import Session

from app.core.config import settings
from app.schemas.search import SearchHit, SearchRequest, SearchResponse
from app.services.graph import related_memories
from app.services.llm import EmbeddingProvider


class EmbeddingUnavailable(Exception):
    pass


# A filtered request scores all eligible chunks exactly. Applying filters after
# a global ANN limit can discard every eligible result.
_SEARCH_SQL = """
WITH eligible AS (
    SELECT id,created_at,title,user_intent,ai_summary,tags,canonical_url,consumption_status
    FROM memory_items
    WHERE processing_status='ready'
      AND (CAST(:statuses AS text[]) IS NULL OR consumption_status=ANY(CAST(:statuses AS text[])))
      AND (CAST(:tags AS text[]) IS NULL OR tags && CAST(:tags AS text[]))
), dense_chunks AS MATERIALIZED (
    SELECT c.memory_id,c.chunk_index,c.chunk_text,m.created_at,c.embedding <=> :vector AS dist
    FROM memory_chunks c JOIN eligible m ON m.id=c.memory_id
    {dense_order}
), dense_best AS (
    SELECT DISTINCT ON (memory_id) *, 1-dist AS similarity FROM dense_chunks
    WHERE 1-dist BETWEEN :dense_min AND 1
    ORDER BY memory_id, dist, chunk_index
), dense AS (
    SELECT *, row_number() OVER w AS rank FROM dense_best
    WINDOW w AS (ORDER BY similarity DESC, created_at DESC, memory_id DESC)
    ORDER BY rank LIMIT :candidate_k
), fields AS (
    SELECT c.memory_id,c.chunk_index,c.chunk_text AS body,c.tsv,0 AS priority
    FROM memory_chunks c JOIN eligible m ON m.id=c.memory_id
    UNION ALL
    SELECT m.id,NULL,v.body,to_tsvector('simple',v.body),v.priority
    FROM eligible m CROSS JOIN LATERAL (VALUES
        (m.title,1),(m.user_intent,2),(m.ai_summary,3),(array_to_string(m.tags,' '),4)
    ) AS v(body,priority) WHERE v.body IS NOT NULL
),
-- A single shared token (e.g. a year) is weak evidence for a long query.
-- Count distinct query terms, including overlapping Han bigrams.
evidence AS MATERIALIZED (
    SELECT memory_id,chunk_index,body,priority,
           tsv @@ plainto_tsquery('simple',:query)
             OR (:han_phrase AND body LIKE '%' || :query || '%') AS exact,
           word_similarity(:query,body) AS fuzzy,
           (SELECT count(*) FROM unnest(CAST(:words AS text[])) term
            WHERE term = ANY(regexp_split_to_array(lower(body), '[^a-z0-9_]+')))
         + (SELECT count(*) FROM unnest(CAST(:pairs AS text[])) term
            WHERE strpos(body,term)>0) AS matches
    FROM fields
), scored AS (
    SELECT memory_id,chunk_index,body,priority,
           -- The simple parser splits underscores. Check short identifiers
           -- before trusting either a tsv hit or a trigram prefix.
           CASE WHEN :short_words AND matches=0 THEN 0
                WHEN exact THEN 1.0
                WHEN :term_count>=4 AND matches<2 THEN fuzzy*fuzzy
                ELSE (fuzzy + greatest(fuzzy,matches::float / greatest(1,:term_count))) / 2
           END AS similarity
    FROM evidence
), sparse_best AS (
    SELECT DISTINCT ON (memory_id) memory_id,chunk_index,body,
           max(similarity) OVER (PARTITION BY memory_id) AS similarity
    FROM scored s WHERE similarity>=:sparse_min
    ORDER BY memory_id, (chunk_index IS NULL), s.similarity DESC, priority, chunk_index
), sparse AS (
    SELECT s.*, row_number() OVER w AS rank
    FROM sparse_best s JOIN eligible m ON m.id=s.memory_id
    WINDOW w AS (ORDER BY s.similarity DESC, m.created_at DESC, memory_id DESC)
    ORDER BY rank LIMIT :candidate_k
)
SELECT m.id AS memory_id,m.title,m.canonical_url,m.user_intent,m.ai_summary,m.tags,
       m.consumption_status,m.created_at,d.similarity AS dense_score,s.similarity AS sparse_score,
       CASE WHEN s.rank IS NULL THEN d.chunk_index ELSE s.chunk_index END AS matched_chunk_index,
       coalesce(s.body,d.chunk_text) AS fragment,
       coalesce(1.0 / (:k+d.rank),0) + coalesce(1.0 / (:k+s.rank),0) AS score
FROM dense d FULL JOIN sparse s USING(memory_id)
JOIN eligible m ON m.id=coalesce(d.memory_id,s.memory_id)
ORDER BY score DESC,m.created_at DESC,m.id DESC LIMIT :result_limit
"""

_VECTOR = bindparam("vector", type_=Vector(settings.embedding_dim))
_SEARCH = text(
    _SEARCH_SQL.format(dense_order="ORDER BY c.embedding <=> :vector LIMIT :dense_scan_limit")
).bindparams(_VECTOR)
_FILTERED_SEARCH = text(_SEARCH_SQL.format(dense_order="")).bindparams(_VECTOR)


def _terms(query: str) -> tuple[list[str], list[str]]:
    words = re.findall(r"[a-z0-9_]+", query.lower())
    pairs = re.findall(r"(?=([\u4e00-\u9fff]{2}))", query)
    return sorted(set(words)), sorted(set(pairs))


def _snippet(body: str, query: str) -> str:
    lowered = body.lower()
    start = lowered.find(query.lower())
    if start < 0:
        words, pairs = _terms(query)
        positions = [m.start() for m in re.finditer(r"[a-z0-9_]+", lowered) if m.group() in words]
        positions.extend(lowered.find(pair) for pair in pairs)
        start = max(positions, default=0)
    start = max(0, start - max(0, (300 - len(query)) // 2))
    return body[start : start + 300]


def search(session: Session, request: SearchRequest, provider: EmbeddingProvider) -> SearchResponse:
    try:
        result = provider.embed_texts([request.query])
        (vector,) = result.vectors
        if result.dim != settings.embedding_dim or len(vector) != settings.embedding_dim:
            raise ValueError
    except Exception:  # noqa: BLE001 - redact third-party provider failures
        raise EmbeddingUnavailable from None

    words, pairs = _terms(request.query)
    candidate_k = max(request.limit * 4, 20)
    filtered = request.consumption_status is not None or request.tags is not None
    rows = (
        session.execute(
            _FILTERED_SEARCH if filtered else _SEARCH,
            {
                "query": request.query,
                "words": words,
                "pairs": pairs,
                "han_phrase": bool(re.fullmatch(r"[\u4e00-\u9fff]+", request.query)),
                "short_words": bool(words) and all(len(word) <= 2 for word in words),
                "term_count": len(words) + len(pairs),
                "statuses": request.consumption_status,
                "tags": request.tags,
                "vector": vector,
                "dense_min": settings.search_min_dense_similarity,
                "sparse_min": settings.search_min_sparse_score,
                "k": settings.search_rrf_k,
                "candidate_k": candidate_k,
                "dense_scan_limit": max(candidate_k * 8, 200),
                "result_limit": request.limit,
            },
        )
        .mappings()
        .all()
    )
    related = related_memories(session, [r.memory_id for r in rows], limit=3)
    items = []
    for row in rows:
        items.append(
            SearchHit(
                **row,
                match_sources=[
                    name for name in ("dense", "sparse") if row[name + "_score"] is not None
                ],
                matched_snippet=_snippet(row.fragment, request.query),
                related_memories=related[row.memory_id],
            )
        )
    return SearchResponse(query=request.query, total=len(items), items=items)
