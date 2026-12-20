from uuid import UUID

from sqlalchemy import func, literal, select, union_all
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import EDGE_PAIR, MemoryChunk, MemoryEdge, MemoryItem
from app.schemas.capture import RelatedMemoryView
from app.services.llm import LinkCandidate, LinkMemoryContext, LLMProvider, ProposedEdge


def _context(item: MemoryItem) -> LinkMemoryContext:
    return LinkMemoryContext(
        memory_id=item.id,
        title=item.title[:512],
        ai_summary=(item.ai_summary or "")[:1000],
        user_intent=item.user_intent,
        tags=[t[:100] for t in item.tags[:5]],
    )


def link_inputs(session: Session, memory_id: UUID) -> tuple[LinkMemoryContext, list[LinkCandidate]]:
    item = session.get_one(MemoryItem, memory_id)
    source = _context(item)
    if item.processing_status != "ready":
        return source, []
    mean = session.scalar(
        select(func.avg(MemoryChunk.embedding, type_=MemoryChunk.embedding.type)).where(
            MemoryChunk.memory_id == memory_id
        )
    )
    if mean is None:
        return source, []

    distance = MemoryChunk.embedding.cosine_distance(mean)
    nearest = (
        select(MemoryChunk.memory_id, distance.label("distance"))
        .where(
            MemoryChunk.memory_id != memory_id,
            distance <= 2,
            MemoryChunk.memory_id.in_(
                select(MemoryItem.id).where(MemoryItem.processing_status == "ready")
            ),
        )
        .order_by(distance)
        .limit(max(settings.link_candidate_k * 8, 64))
        .subquery()
    )
    score = func.max(1 - nearest.c.distance)
    query = (
        select(MemoryItem, score)
        .join(nearest, MemoryItem.id == nearest.c.memory_id)
        .group_by(MemoryItem.id)
        .having(score >= settings.link_min_candidate_similarity, score <= 1)
        .order_by(score.desc(), MemoryItem.created_at.desc(), MemoryItem.id.desc())
        .limit(settings.link_candidate_k)
    )
    return source, [
        LinkCandidate(**_context(other).model_dump(), similarity=value)
        for other, value in session.execute(query)
    ]


def propose_links(
    llm: LLMProvider, source: LinkMemoryContext, candidates: list[LinkCandidate]
) -> list[ProposedEdge]:
    if not candidates:
        return []
    allowed = {c.memory_id for c in candidates} - {source.memory_id}
    proposals = llm.link_memories(source, candidates)
    edges = []
    for edge in sorted(proposals.edges, key=lambda e: e.strength, reverse=True):
        if edge.target_memory_id in allowed and edge.strength >= settings.link_min_strength:
            allowed.remove(edge.target_memory_id)
            edges.append(edge)
            if len(edges) == settings.link_max_edges:
                break
    return edges


def write_edges(session: Session, source_id: UUID, edges: list[ProposedEdge]) -> None:
    if not edges:
        return
    # Lock unique index entries in the same order even for reciprocal proposals.
    edges = sorted(
        edges,
        key=lambda e: (min(source_id, e.target_memory_id), max(source_id, e.target_memory_id)),
    )
    stmt = insert(MemoryEdge).values(
        [{"source_memory_id": source_id, **edge.model_dump()} for edge in edges]
    )
    session.execute(
        stmt.on_conflict_do_update(
            index_elements=EDGE_PAIR,
            set_={
                key: stmt.excluded[key]
                for key in (
                    "source_memory_id",
                    "target_memory_id",
                    "relation_type",
                    "strength",
                    "reason",
                )
            },
        )
    )


def related_memories(
    session: Session, ids: list[UUID], limit: int | None = None
) -> dict[UUID, list[RelatedMemoryView]]:
    result = {mid: [] for mid in ids}
    if not ids:
        return result

    def side(owner, other, direction):
        return (
            select(
                owner.label("owner"),
                other.label("memory_id"),
                literal(direction).label("direction"),
                MemoryEdge.relation_type,
                MemoryEdge.strength,
                MemoryEdge.reason,
                MemoryEdge.created_at,
                MemoryItem.title,
                MemoryItem.canonical_url,
                MemoryItem.ai_summary,
            )
            .join_from(MemoryEdge, MemoryItem, MemoryItem.id == other)
            .where(owner.in_(ids), MemoryItem.processing_status == "ready")
        )

    a, b = MemoryEdge.source_memory_id, MemoryEdge.target_memory_id
    both = union_all(side(a, b, "outgoing"), side(b, a, "incoming")).subquery()
    cols = both.c
    position = func.row_number().over(
        partition_by=cols.owner,
        order_by=(cols.strength.desc(), cols.created_at.desc(), cols.memory_id.desc()),
    )
    ranked = select(both, position.label("position")).subquery()
    query = select(ranked).order_by(ranked.c.owner, ranked.c.position)
    if limit is not None:
        query = query.where(ranked.c.position <= limit)
    for row in session.execute(query).mappings():
        result[row.owner].append(RelatedMemoryView.model_validate(row))
    return result
