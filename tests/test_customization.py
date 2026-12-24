"""Link customizations: hosted request create calls send ``customization`` only when given."""
import asyncio
import json
import unittest

import httpx

from banklink._client import AsyncClient, SyncClient
from banklink.resources.requests import AsyncRequests, Requests
from banklink.v2 import HostedRequests


def created(request):
    body = json.loads(request.content)
    return httpx.Response(201, json={'data': {
        'id': 'r1', 'reference': body['reference'], 'token': 'lr_x', 'url': 'https://link.banklink.co.za/?request=lr_x',
        'status': 'pending', 'bank_id': None, 'return_options': {}, 'destinations': [], 'expires_at': None,
        'created_at': '2026-12-18T00:00:00.000Z', 'customization': body.get('customization'),
    }})


class V1CustomizationTest(unittest.TestCase):
    def test_sync_create_link_and_access(self):
        bodies = []
        def handle(request):
            bodies.append((request.url.path, json.loads(request.content)))
            return created(request)
        client = SyncClient('synthetic')
        client._http.close()
        client._http = httpx.Client(transport=httpx.MockTransport(handle))
        try:
            requests = Requests(client)
            link = requests.create_link(reference='r', destinations=[], save_data=True, customization='lending_v1')
            self.assertEqual(link.customization, 'lending_v1')
            self.assertEqual(bodies[0][0], '/v1/link-requests')
            self.assertEqual(bodies[0][1]['customization'], 'lending_v1')
            access = requests.create_access(reference='r', destinations=[{'type': 'email', 'address': 'ops@example.co.za'}])
            self.assertIsNone(access.customization)
            self.assertNotIn('customization', bodies[1][1])
        finally:
            client.close()

    def test_async_create_access(self):
        async def run():
            bodies = []
            def handle(request):
                bodies.append(json.loads(request.content))
                return created(request)
            client = AsyncClient('synthetic')
            await client._http.aclose()
            client._http = httpx.AsyncClient(transport=httpx.MockTransport(handle))
            try:
                access = await AsyncRequests(client).create_access(reference='r', destinations=[], customization='onboarding')
                self.assertEqual(access.customization, 'onboarding')
                self.assertEqual(bodies[0]['customization'], 'onboarding')
            finally:
                await client.close()
        asyncio.run(run())


class V2CustomizationTest(unittest.TestCase):
    def test_hosted_create_passes_customization_to_the_runtime(self):
        calls = []
        class Bridge:
            def call(self, name, *args, **kwargs):
                calls.append((name, args))
                return {'id': 'req-1', 'customization': args[0].get('customization')}
        links = HostedRequests(Bridge(), 'linkRequests')
        self.assertEqual(links.create(reference='r', customization='lending_v1')['customization'], 'lending_v1')
        self.assertEqual(calls[0], ('linkRequests.create', ({'reference': 'r', 'customization': 'lending_v1'},)))
        links.create(reference='r')
        self.assertEqual(calls[1][1][0], {'reference': 'r'})


if __name__ == '__main__':
    unittest.main()
