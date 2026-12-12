import asyncio
import json
import unittest

import httpx

from banklink._client import SyncClient, AsyncClient
from banklink.errors import BanklinkError
from banklink.resources.link import LinkResource, AsyncLinkResource

RETRY_ID = '00000000-0000-4000-8000-000000000001'
UNTIL = '2026-11-13T14:00:00.000Z'
IMAGE = 'data:image/jpeg;base64,AAEC'


def stream():
    return ''.join(json.dumps(e) + '\n' for e in [
        {'type': 'progress', 'stage': 'awaiting_qr_scan', 'qr': {'image': IMAGE, 'expiresAt': UNTIL, 'attempt': 1}},
        {'type': 'progress', 'stage': 'qr_expired', 'retryId': RETRY_ID, 'retryUntil': UNTIL},
        {'type': 'result', 'data': {'data': {'type': 'success', 'profile_id': 'synthetic-profile'}}},
    ])


class CapitecTest(unittest.TestCase):
    def transport(self, calls, payload=None):
        def handle(request):
            calls.append(request)
            if request.url.path.endswith('/qr-retry'):
                self.assertEqual(json.loads(request.content), {'retryId': RETRY_ID})
                return httpx.Response(202, json={'status': 'accepted'})
            self.assertEqual(json.loads(request.content)['bankId'], 'capitec')
            self.assertEqual(request.headers['accept'], 'application/x-ndjson')
            return httpx.Response(200, text=stream() if payload is None else payload, headers={'content-type': 'application/x-ndjson'})
        return httpx.MockTransport(handle)

    def test_sync_link_and_retry(self):
        calls, seen = [], []
        client = SyncClient('synthetic')
        client._http.close()
        client._http = httpx.Client(transport=self.transport(calls))
        link = LinkResource(client)
        def progress(p):
            seen.append(p['stage'])
            if p['stage'] == 'awaiting_qr_scan':
                self.assertEqual(p['qr']['image'], IMAGE)
            if p['stage'] == 'qr_expired':
                link.request_qr_retry(p['retryId'])
        try:
            result = link.create(bank_id='capitec', credentials={'username': 'synthetic'}, on_progress=progress)
            self.assertEqual(result.profile_id, 'synthetic-profile')
            self.assertEqual(seen, ['awaiting_qr_scan', 'qr_expired'])
            self.assertEqual(len(calls), 2)
        finally:
            client.close()

    def test_async_link_and_retry(self):
        async def run():
            calls, seen = [], []
            client = AsyncClient('synthetic')
            await client._http.aclose()
            client._http = httpx.AsyncClient(transport=self.transport(calls))
            link = AsyncLinkResource(client)
            async def progress(p):
                seen.append(p['stage'])
                if p['stage'] == 'qr_expired':
                    await link.request_qr_retry(p['retryId'])
            try:
                result = await link.create(bank_id='capitec', credentials={'username': 'synthetic'}, on_progress=progress)
                self.assertEqual(result.profile_id, 'synthetic-profile')
                self.assertEqual(seen, ['awaiting_qr_scan', 'qr_expired'])
                self.assertEqual(len(calls), 2)
            finally:
                await client.close()
        asyncio.run(run())

    def test_rejects_hostile_qr_and_truncated_or_failed_stream(self):
        for payload in [
            json.dumps({'type': 'progress', 'stage': 'awaiting_qr_scan', 'qr': {'image': 'https://bad.example/qr', 'expiresAt': UNTIL, 'attempt': 1}}) + '\n',
            '{"type":"result","data":{}}',
            '{"type":"error","message":"Declined"}\n',
        ]:
            with self.subTest(payload=payload):
                client = SyncClient('synthetic')
                client._http.close()
                client._http = httpx.Client(transport=self.transport([], payload))
                try:
                    with self.assertRaises(BanklinkError):
                        LinkResource(client).create(bank_id='capitec', credentials={'username': 'synthetic'}, on_progress=lambda p: None)
                finally:
                    client.close()
