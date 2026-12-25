"""Review public Aura answers and PDF citations before and after unsharing the original."""
import argparse
import asyncio
from contextlib import contextmanager
import io
import mimetypes
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile
import time
from unittest.mock import patch
from uuid import UUID, uuid4
from urllib.parse import urlsplit


QUESTIONS = (
    'Walk me through what happens after intake and show me the diagram that explains it.',
    'Does that still apply to a damaged sample?',
)
ORIGIN = 'http://review.localhost'
API = '/api/v1/yullo/public'


def summarize_evidence(report):
    """Rank the known source passage separately from a human judgment of the answer."""
    rows = []
    for turn, phrase in zip(report['turns'], ('inspect the sample next', 'amber hold tray')):
        def contains(text):
            return phrase in ' '.join(text.casefold().split())
        rows.append({
            'source_phrase': phrase,
            'indexed_chunks_with_phrase': sum(contains(row['text']) for row in report.get('indexed_chunks', [])),
            'rank_per_search': [next((rank for rank, hit in enumerate(search['hits'], 1)
                                      if contains(hit['text'])), None) for search in turn['searches']],
            'citation_count': len(turn['citations']),
            'opened_citations': sum(row.get('open_status') == 200 for row in turn['citations']),
            'displayed_figures': [card.get('title') for card in turn['cards'] if card.get('size')],
        })
    return rows


@contextmanager
def local_container(image, port, *options, env=None):
    """Only bind a fresh container on loopback; never reuse or flush a running service."""
    name = 'aura-review-' + uuid4().hex
    subprocess.run(['docker', 'run', '--pull=never', '--rm', '-d', '--name', name,
                    '-p', f'127.0.0.1::{port}', *options, image], env=env,
                   check=True, stdout=subprocess.DEVNULL)
    try:
        address = subprocess.check_output(['docker', 'port', name, f'{port}/tcp'], text=True).strip()
        if not address.startswith('127.0.0.1:'):
            raise RuntimeError('Expected an isolated loopback port')
        yield int(address.split(':')[1])
    finally:
        subprocess.run(['docker', 'stop', '-t', '2', name], check=True, stdout=subprocess.DEVNULL)


def make_guide(path):
    import fitz
    from PIL import Image, ImageDraw
    sections = [
        ('Visitor orientation', 'Visitors sign the welcome register and leave bags in the lockers.'),
        ('Receiving workflow', 'Read the intake card first. Inspect the sample next. Archive it only after inspection.'),
        ('Cabinet arrangement', 'The cabinet labels run from Alder to Birch to Cedar. These labels identify shelf positions.'),
        ('Desk supplies', 'The desk contains labels, blank folders and pencils. Refill the label tray at the end of a shift.'),
        ('Stationery orders', 'Order folders through the weekly stationery list. Record quantities in packs of ten.'),
        ('Damaged material', 'Use the condition recorded on the intake card when choosing a handling route.'),
        ('Closing the room', 'Return the visitor register to the reception drawer and turn off the desk lights.'),
    ]
    inventories = (
        ('visitor badge', 'front desk'), ('receipt sleeve', 'receiving station'),
        ('shelf tag', 'cabinet'), ('pencil box', 'desk'), ('folder pack', 'supplies room'),
        ('condition slip', 'records room'), ('locker key', 'closing desk'),
    )
    with fitz.open() as doc:
        for number, (title, text) in enumerate(sections, 1):
            page = doc.new_page()
            page.insert_text((48, 64), title, fontsize=19)
            page.insert_textbox(fitz.Rect(48, 88, 540, 160), text, fontsize=12)
            item, station = inventories[number - 1]
            # Distractor entries keep the workflow and distant exception from collapsing
            # into one chunk under the normal production PDF chunking configuration.
            for slot, colour in enumerate(('red', 'blue', 'green', 'violet', 'silver', 'white',
                                           'navy', 'teal', 'lime', 'bronze', 'coral', 'black'), 1):
                entry = (f'{colour.title()} {item} {number:02}-{slot:02}. Store at the {station}, '
                         f'drawer {slot}. Reorder when fewer than {slot + 5} remain.')
                page.insert_text((48, 390 + slot * 20), entry, fontsize=9)
            if number in (2, 3):
                labels = ('INTAKE', 'INSPECT', 'ARCHIVE') if number == 2 else ('ALDER', 'BIRCH', 'CEDAR')
                image = Image.new('RGB', (510, 140), 'white')
                draw = ImageDraw.Draw(image)
                for index, label in enumerate(labels):
                    left = 10 + index * 164
                    draw.rectangle((left, 22, left + 142, 112), fill=('#bae0e6', '#f4d985', '#d8bfd2')[index])
                    draw.text((left + 14, 55), label, fill='black', font_size=21)
                data = io.BytesIO()
                image.save(data, format='PNG')
                page.insert_image(fitz.Rect(48, 190, 558, 330), stream=data.getvalue())
                caption = 'Figure 1. Diagram of the receiving sequence' if number == 2 else 'Figure 2. Diagram of cabinet shelf labels'
                page.insert_text((48, 349), caption, fontsize=11)
            if number == 6:
                page.insert_textbox(fitz.Rect(48, 712, 540, 795),
                    '1. Exception for a damaged sample: place it in the amber hold tray and notify the intake lead. '
                    'Do not archive it until the lead releases it.', fontsize=9)
        doc.save(path)


async def open_evidence(client, turn, directory):
    from PIL import Image
    async def get(url):
        if isinstance(url, str) and url.startswith(API + '/'):
            url = ORIGIN + url
        if not isinstance(url, str) or not url.startswith(ORIGIN + API + '/'):
            return None
        return await client.get(url)

    for citation in turn['citations']:
        url = citation.get('sourceUrl')
        response = await get(url)
        citation['open_status'] = response.status_code if response is not None else None
        if response is not None:
            citation['media_type'] = response.headers.get('content-type')
            if response.is_success and citation['media_type'] == 'application/pdf':
                import fitz
                fragment = urlsplit(url).fragment.removeprefix('page=')
                if fragment.isdecimal():
                    with fitz.open(stream=response.content, filetype='pdf') as pdf:
                        page_text = ' '.join(pdf[int(fragment) - 1].get_text().split())
                        snippet = ' '.join((citation.get('snippet') or '').split())
                        citation['excerpt_on_page'] = bool(snippet) and snippet in page_text
            elif response.is_success and citation['media_type'].startswith('text/plain'):
                snippet = ' '.join((citation.get('snippet') or '').split())
                citation['excerpt_in_text'] = bool(snippet) and snippet in ' '.join(response.text.split())
        elif not url:
            citation['link_status'] = 'no URL supplied'
        elif not url.startswith(('https://', 'http://', '/')):
            citation['link_status'] = 'internal locator, unusable as a visitor link'
        else:
            citation['link_status'] = 'outside the fixture API'
    for card in turn['cards']:
        result = await client.get(turn['space_path'] + '/aura/images/' + card['id'])
        card['metadata_status'] = result.status_code
        if result.is_success:
            asset = result.json()
            card.update(title=asset['title'], page=asset.get('pdfPage'))
            response = await get(asset['url'])
            card['image_status'] = response.status_code if response is not None else None
            if response is not None and response.is_success:
                with Image.open(io.BytesIO(response.content)) as image:
                    image.load()
                    card['size'] = image.size
                    image.save(directory / (card['id'] + '.png'))
            original = await get(asset.get('sourceUrl'))
            card['original_pdf_opened'] = original is not None and original.is_success and original.content.startswith(b'%PDF-')


async def evaluate(directory, report, source=None, questions=()):
    import httpx
    from fastapi import FastAPI
    from sqlalchemy import text
    from app.api.v1 import yullo_onboarding
    from app.core.auth import current_user
    from app.core.database import Base, engine, AsyncSessionLocal
    from app.core.redis import redis_client
    from app.models.user import User
    from app.models.knowledge_base import KnowledgeBaseItem
    from app.orchestra.ai.ingestion.jobs.tasks import ingest_knowledge_item
    from app.orchestra.ai.knowledge.vector_store import get_vector_store
    from app.orchestra.ai.knowledge.retrieval import retrieve_chunks
    from app.orchestra.ai.inference.agno import AgnoOrchestrator
    from app.yullo.services.spaces.creation import create_or_resolve_yullo_space
    from app.yullo.services.spaces.publication import publish_space
    from app.yullo.api import public

    report['stage'] = 'database preparation'
    for attempt in range(40):
        try:
            async with engine.begin() as conn:
                await conn.execute(text('CREATE EXTENSION IF NOT EXISTS vector'))
                await conn.run_sync(Base.metadata.create_all)
            break
        except (ConnectionError, OSError):
            if attempt == 39:
                raise
            await asyncio.sleep(.5)
    await redis_client.connect()
    try:
        async with AsyncSessionLocal.begin() as db:
            owner = User(id=uuid4(), full_name='Northstar review')
            db.add(owner)
            await db.flush()
            space = await create_or_resolve_yullo_space(db, owner_user_id=owner.id, slug='northstar-review',
                                                       title='Northstar Studio', purpose='business')
            sid = space.space.id
            await publish_space(db, space_id=sid, owner_user_id=owner.id)

        api = FastAPI()
        api.include_router(public.router, prefix=API)
        api.include_router(yullo_onboarding.router)
        api.dependency_overrides[current_user] = lambda: owner
        upload_path = next(route.path for route in yullo_onboarding.router.routes if getattr(route, 'endpoint', None) is yullo_onboarding.add_source_file)
        path = source or directory / 'Cedar-guide.pdf'
        if source is None:
            make_guide(path)
        async def timed_api(scope, receive, send):
            started = time.monotonic()
            async def timed_send(message):
                if scope['path'].endswith('/chat') and message['type'] == 'http.response.body':
                    for frame in message.get('body', b'').splitlines():
                        if frame.startswith(b'data: '):
                            event = json.loads(frame[6:])
                            if event.get('type') == 'message.start':
                                report['turns'][-1]['writing_status_seconds'] = round(time.monotonic() - started, 2)
                            if event.get('type') == 'text.delta' and event.get('delta', '').strip():
                                report['turns'][-1].setdefault('first_text_seconds', round(time.monotonic() - started, 2))
                await send(message)
            await api(scope, receive, timed_send)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=timed_api), base_url=ORIGIN) as client:
            report['stage'] = 'upload and ingestion'
            started = time.monotonic()
            # Run the job captured from the real upload route in this process.
            with patch.object(yullo_onboarding, '_enqueue_ingestion') as dispatch:
                upload = await client.post(upload_path, data={'space_id': str(sid), 'public_resource': 'true'},
                                           files={'file': (path.name, path.read_bytes(), mimetypes.guess_type(path.name)[0] or 'application/octet-stream')})
            upload.raise_for_status()
            job_id, = dispatch.call_args.args
            await ingest_knowledge_item(job_id=str(job_id))
            async with AsyncSessionLocal() as db:
                item = await db.get(KnowledgeBaseItem, UUID(upload.json()['id']))
                metadata = item.source_metadata or {}
                report['ingestion'] = {'status': item.ingestion_status, 'figures': len(metadata.get('pdf_figures', [])),
                                       'pages': metadata.get('page_count'), 'index_status': metadata.get('indexing_status'),
                                       'facts': metadata.get('fact_extraction_status'),
                                       'entities': metadata.get('entity_extraction_status'),
                                       'elapsed_seconds': round(time.monotonic() - started, 2)}
                if not item.indexed_doc_id:
                    raise RuntimeError('Upload produced no published index')
                chunks = get_vector_store().read_client_chunks(str(sid), doc_id=item.indexed_doc_id, limit=None)
                report['indexed_chunks'] = [{'page': meta.get('page'), 'text': body}
                    for meta, body in zip(chunks['metadatas'], chunks['documents'])]
                if source is None and len(report['indexed_chunks']) <= 5:
                    raise RuntimeError('Fixture must produce more than five competing chunks')
            report['stage'] = 'public chat'
            api.dependency_overrides.pop(current_user)
            space_path = f'{API}/spaces/{sid}'
            session = await client.post(space_path + '/aura/sessions')
            session.raise_for_status()
            session_id = session.json()['session_id']
            headers = {'X-Yullo-Chat-Token': session.json()['guest_token']}
            retrieve = retrieve_chunks.retrieve_evidence
            expand = retrieve_chunks.expand_continuations
            for index, question in enumerate(questions or (*QUESTIONS, 'How do I handle a damaged sample?')):
                if source is None and index == len(QUESTIONS):
                    from app.yullo.services.sources.resources import update_resource
                    from app.yullo.schemas.knowledge import PublicResourceUpdate
                    async with AsyncSessionLocal() as db:
                        await update_resource(db, user_id=owner.id, space_id=sid, source_id=item.id,
                            data=PublicResourceUpdate(enabled=False, expected_source_version=1,
                                                      expected_revision=upload.json()['resource_revision']))
                    urls = {c['sourceUrl'] for t in report['turns'] for c in t['citations'] if c.get('sourceUrl')}
                    report['revoked_link_statuses'] = [(await client.get(url)).status_code for url in urls if url.startswith(ORIGIN + API + '/')]
                    session = await client.post(space_path + '/aura/sessions')
                    session.raise_for_status()
                    session_id = session.json()['session_id']
                    headers = {'X-Yullo-Chat-Token': session.json()['guest_token']}
                turn = {'question': question, 'space_path': space_path, 'searches': [], 'answer': '',
                        'cards': [], 'citations': [], 'expansions': [], 'errors': [], 'completed': False}
                report['turns'].append(turn)
                async def observe(context, query, *args, **kwargs):
                    lookup_start = time.monotonic()
                    pack = await retrieve(context, query, *args, **kwargs)
                    turn['searches'].append({'query': query, 'status': pack.retrieval_status,
                        'elapsed_seconds': round(time.monotonic() - lookup_start, 3),
                        'facts': pack.structured_facts, 'available_images': [img['caption'] for img in pack.images], 'hits': [
                        {'page': p['meta'].get('page'), 'chunk': p['meta'].get('chunk_index'), 'text': p['content']}
                        for p in pack.passages]})
                    return pack
                async def observe_expansion(*args, **kwargs):
                    result = await expand(*args, **kwargs)
                    turn['expansions'].append({'status': result['status'], 'passages': [
                        p['content'] for p in result['passages']]})
                    return result
                start = time.monotonic()
                stream = AgnoOrchestrator.stream
                timeline = turn['model_events'] = []
                async def observe_stream(executor, *args, **kwargs):
                    def mark(event):
                        timeline.append([event, round(time.monotonic() - start, 3)])
                    mark('model.start')
                    first = True
                    async for kind, value in stream(executor, *args, **kwargs):
                        if kind == 'tool.start':
                            mark(getattr(value, 'tool_name', 'tool'))
                            first = True
                        elif kind in ('content', 'final_content') and first and value.strip():
                            mark('model.final_text' if kind == 'final_content' else 'model.text')
                            first = False
                        yield kind, value
                    mark('model.done')
                with (patch.object(retrieve_chunks, 'retrieve_evidence', observe),
                      patch.object(retrieve_chunks, 'expand_continuations', observe_expansion),
                      patch.object(AgnoOrchestrator, 'stream', observe_stream)):
                    response = await client.post(space_path + f'/aura/sessions/{session_id}/chat', headers=headers,
                        json={'space_id': str(sid), 'session_id': session_id, 'message': question, 'request_id': str(uuid4())})
                response.raise_for_status()
                turn['elapsed_seconds'] = round(time.monotonic() - start, 2)
                for line in response.text.splitlines():
                    if not line.startswith('data: '):
                        continue
                    event = json.loads(line[6:])
                    kind = event['type']
                    if kind == 'text.delta':
                        turn['answer'] += event['delta']
                    elif kind == 'ui.add':
                        turn['cards'].extend({'id': key} for key in event['node'].get('imageIds', []))
                    elif kind == 'citation.add':
                        turn['citations'].append(event['citation'])
                    elif kind == 'error':
                        turn['errors'].append(event.get('message'))
                    elif kind == 'message.done':
                        turn['completed'] = True
                await open_evidence(client, turn, directory)
                if not turn['completed'] or turn['errors']:
                    raise RuntimeError('Public response interrupted')
            report['stage'] = 'ready for qualitative review'
    finally:
        await redis_client.disconnect()
        await engine.dispose()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--live', action='store_true', required=True, help='Allow configured ingestion, embedding and chat model calls')
    parser.add_argument('--source', type=Path, help='Use a local document in the isolated visitor Space')
    parser.add_argument('--question', action='append', default=[], help='Visitor question, in conversation order')
    args = parser.parse_args()
    if bool(args.source) != bool(args.question):
        parser.error('--source and --question must be supplied together')
    if args.source and (not args.source.is_file() or args.source.suffix.lower() not in {'.pdf', '.txt', '.png', '.textclipping'}):
        parser.error('Expected a readable PDF, TXT, PNG or text clipping')
    directory = Path(tempfile.mkdtemp(prefix='aura-document-chat-'))
    sys.stdout.write(f'Review artifacts: {directory}\n')
    sys.stdout.flush()
    report = {'stage': 'isolated services', 'turns': []}
    password = secrets.token_hex(20)
    try:
        with local_container('pgvector/pgvector:pg15', 5432, '-e', 'POSTGRES_PASSWORD',
                             env={**os.environ, 'POSTGRES_PASSWORD': password}) as pg, local_container('redis:7-alpine', 6379) as redis:
            # Environment is bound before any application configuration or engine is imported.
            with patch.dict(os.environ, {
                'DATABASE_URL': f'postgresql+asyncpg://postgres:{password}@127.0.0.1:{pg}/postgres',
                'REDIS_URL': f'redis://127.0.0.1:{redis}/0', 'CHROMA_PERSIST_DIR': str(directory / 'index'),
                'CHROMA_SERVER_HOST': '', 'DATA_DIR': str(directory / 'data'), 'MEM0_ENABLED': 'false',
                'SESSION_STORE': 'sqlite', 'AGNO_SESSION_DB_URL': str(directory / 'history.db'),
                'FRONTEND_URL': ORIGIN, 'DEBUG': 'false', 'ANONYMIZED_TELEMETRY': 'false',
            }):
                asyncio.run(asyncio.wait_for(evaluate(directory, report, args.source, args.question), timeout=1200 if args.source else 600))
    except Exception as error:
        report['error_type'] = type(error).__name__
        raise
    finally:
        if args.source:
            report['source'] = args.source.name
        else:
            report['evidence_review'] = summarize_evidence(report)
        (directory / 'report.json').write_text(json.dumps(report, indent=2), encoding='utf-8')


if __name__ == '__main__':
    main()
