"""Synthetic source lookup; real selection/filtering, no vector search claims."""
from types import SimpleNamespace
from uuid import UUID

from app.orchestra.ai.knowledge.retrieval.retrieve_chunks import retrieve_evidence
from app.yullo.schemas.inference import SpaceChatProfile
from app.yullo.schemas.retrieval import RetrievedContext, YulloExecutionContext


SPACE_ID = UUID('00000000-0000-4000-8000-000000000071')
QUESTION = 'How much does the Cedar Review cost, and how many business days does delivery take?'
PRICE = '3740'
INTRO = 'Northstar Studio offers business reviews. This overview does not list prices or delivery periods.'
DETAIL = 'The Cedar Review costs INR 3740. Delivery takes 6 business days after receipt of the brief.'


def document(content, *, doc_id='fixture-price', space_id=SPACE_ID, index=0):
    return SimpleNamespace(content=content, meta_data={
        'doc_id': doc_id, 'client_id': str(space_id), 'chunk_index': index,
        'page': 1, 'title': 'Synthetic Cedar Review policy',
    })


class FixtureLookup:
    """Predetermined search results; query semantics/embeddings are not evaluated."""

    def __init__(self, scenario):
        self.scenario = scenario
        self.context = YulloExecutionContext(space_id=SPACE_ID, kb_ids=[])
        self.features = SimpleNamespace(
            chunks_enabled=True, facts_enabled=False, continuations_enabled=False,
        )
        self.lookups = []
        self.backend = SimpleNamespace(name=lambda: 'controlled_source_lookup', for_agent=self.for_agent)
        self.documents = []
        self.sources = {
            key: SimpleNamespace(title='Synthetic Cedar Review policy', source_locator=None)
            for key in ('fixture-intro', 'fixture-price')
        }

    def for_agent(self, **scope):
        def search(**kwargs):
            self.lookups[-1].update(
                scope=scope, requested_candidates=kwargs['max_results'],
                returned_candidates=len(self.documents),
            )
            return list(self.documents)
        return SimpleNamespace(has_knowledge=True, filters={'fixture_only': True},
                               knowledge=SimpleNamespace(max_results=5, search=search))

    async def load_sources(self, context, **kwargs):
        if context.space_id != SPACE_ID:
            raise ValueError('Fixture Space mismatch')
        return ['fixture-kb'], self.sources

    async def load_facts(self, context, kb_ids):
        return []

    async def retrieve(self, context, query, *, refresh=False):
        self.lookups.append({'query': query, 'followup': refresh, 'top_k': 2})
        if refresh and self.scenario == 'search_failure':
            raise RuntimeError('Injected fixture lookup failure')
        if not refresh:
            self.documents = [document(INTRO, doc_id='fixture-intro')]
        elif self.scenario == 'search_empty':
            self.documents = []
        else:
            self.documents = [
                document('FOREIGN_SPACE_SENTINEL', space_id=UUID(int=999)),
                document('UNAUTHORIZED_DOC_SENTINEL', doc_id='not-allowed'),
                document(DETAIL),
                document('The Cedar Review price is quoted in INR.', index=1),
                document('EXCESS_TOP_K_SENTINEL', index=2),
            ]
        pack = await retrieve_evidence(
            context, query, limit=2, backend=self.backend,
            load_sources=self.load_sources, load_facts=self.load_facts,
            attach_assets=lambda *args: None, config=self.features,
            evidence_factory=RetrievedContext,
        )
        self.lookups[-1]['selected_passages'] = len(pack.passages)
        return pack

    async def load_profile(self, context):
        return SpaceChatProfile(name='Northstar Studio', description='Fictional business for a backend benchmark.')

    async def load_entities(self, context):
        return []

    async def expand(self, *args):
        return {'status': 'unavailable', 'passages': [], 'expansion_closed': True}
