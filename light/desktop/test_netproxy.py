"""Network-independent checks for the internal browser's CONNECT policy."""
import asyncio
import socket
import unittest
from unittest.mock import AsyncMock, patch

import netproxy


def request(name='example.org', port='443', extra=''):
    target = f'{name}:{port}'
    return f'CONNECT {target} HTTP/1.1\r\nHost: {target}\r\n{extra}\r\n'.encode()


class Routing(unittest.IsolatedAsyncioTestCase):
    def test_browser_connect(self):
        self.assertEqual(netproxy.destination(request('Example.ORG', extra='Proxy-Connection: keep-alive\r\n')), 'example.org')

    def test_deny_local_numeric_and_invalid_hosts(self):
        for name in ('127.0.0.1', '2130706433', '10.1', 'localhost', 'g.localhost', 'host.docker.internal',
                     'gateway', 'metadata.google.internal', 'metadata.example.org', 'host.lan', 'sub.local',
                     'net.example', 'user@example.org', 'example.org/a', 'example..org', '-a.example.org',
                     'test%00.org', 'docs.org.', '[::1]', 'a.' + 'x'*64 + '.net'):
            with self.subTest(name=name), self.assertRaises(netproxy.Denied):
                netproxy.destination(request(name))

    def test_deny_inconsistent_or_unsupported_requests(self):
        for wire in (request(port='80'),request(port='8443'),request(port='0443'),
                     request().replace(b'CONNECT', b'GET'), request().replace(b'Host: ', b'Host: x.'),
                     request(extra='Host: example.org:443\r\n'), request(extra='Content-Length: 4\r\n'),
                     request(extra='Transfer-Encoding: chunked\r\n'),request(extra='Broken\r\n'),
                     request(extra='X: ' + 'x'*netproxy.LIMIT + '\r\n')):
            with self.assertRaises(netproxy.Denied):
                netproxy.destination(wire)

    def test_upstream_rejects_credentials_and_bad_configuration(self):
        self.assertIsNone(netproxy.upstream_address(''))
        self.assertEqual(netproxy.upstream_address('http://10.0.2.2:3129'),('10.0.2.2',3129))
        for value in ('http://user:pass@proxy:3428', 'https://proxy:443', 'http://proxy:65536',
                      'http://proxy:0', 'http://proxy:80/path'):
            with self.assertRaises(ValueError):
                netproxy.upstream_address(value)

    def resolver(self, *addresses):
        return patch.object(asyncio.get_running_loop(), 'getaddrinfo', new=AsyncMock(
            return_value=[(socket.AF_INET,socket.SOCK_STREAM,6,'',(ip,443)) for ip in addresses]))

    async def test_pin_numeric_address(self):
        with self.resolver('93.184.216.34') as dns, patch.object(asyncio,'open_connection',new=AsyncMock()) as dial:
            await netproxy.connect('example.org',None)
            dns.assert_awaited_once_with('example.org.',443,family=socket.AF_INET,type=socket.SOCK_STREAM)
            dial.assert_awaited_once_with('93.184.216.34',443,family=socket.AF_INET,
                                          flags=socket.AI_NUMERICHOST,limit=netproxy.LIMIT)

    async def test_reject_entire_mixed_answer(self):
        with patch.object(asyncio,'open_connection',new=AsyncMock()) as dial:
            for ip in ('10.0.0.1','100.100.100.200','127.0.0.1','169.254.169.254','168.63.129.16',
                       '172.20.0.2','192.0.2.55','192.168.0.1','224.0.0.1','240.0.0.1','0.0.0.0'):
                with self.subTest(ip=ip), self.resolver('93.184.216.34',ip), self.assertRaises(netproxy.Denied):
                    await netproxy.connect('example.org',None)
            with self.resolver(), self.assertRaises(netproxy.Denied):
                await netproxy.connect('example.org',None)
            dial.assert_not_awaited()

    async def exercise(self, data, payload, status=200):
        """Real loopback stream with a mock parent. No internet, no real secrets."""
        received = []
        done = asyncio.Event()
        async def mock_parent(reader,writer):
            try:
                received.append(await reader.readuntil(b'\r\n\r\n'))
                writer.write(f'HTTP/1.1 {status} Lab\r\n\r\n'.encode())
                await writer.drain()
                part = await reader.read(1024)
                if part:
                    received.append(part)
                    writer.write(b'response')
                    await writer.drain()
            finally:
                writer.close()
                done.set()
        async with await asyncio.start_server(mock_parent,'127.0.0.1',0) as parent:
            proxy = netproxy.Proxy(parent.sockets[0].getsockname())
            async with await asyncio.start_server(proxy.handle,'127.0.0.1',0) as server:
                async with asyncio.timeout(4):
                    client,w = await asyncio.open_connection(*server.sockets[0].getsockname())
                    try:
                        w.write(data+payload)
                        await w.drain()
                        reply = await client.read()
                        if received:
                            await done.wait()
                    finally:
                        w.close()
                        await w.wait_closed()
        self.assertEqual(proxy.active,0)
        return received,reply

    async def test_relay_tls_prefix_with_no_header_forwarding(self):
        first = b'\x16\x03\x01'
        seen,reply = await self.exercise(request(extra='X-Local: test\r\n'),first)
        self.assertEqual(seen,[request(),first])
        self.assertTrue(reply.startswith(b'HTTP/1.1 200 ') and reply.endswith(b'\r\n\r\nresponse'))

    async def test_parent_denial_does_not_fall_back_to_direct(self):
        seen,reply = await self.exercise(request(),b'',403)
        self.assertEqual(seen,[request()])
        self.assertTrue(reply.startswith(b'HTTP/1.1 403 '))

    async def test_local_target_rejected_before_parent_connection(self):
        seen,reply = await self.exercise(request('host.docker.internal'),b'')
        self.assertEqual(seen,[])
        self.assertTrue(reply.startswith(b'HTTP/1.1 403 '))

    async def test_reject_plaintext_inside_tunnel(self):
        seen,reply = await self.exercise(request(),b'GET / HTTP/1.1\r\n\r\n')
        self.assertEqual(seen,[request()])
        self.assertTrue(reply.endswith(b'\r\n\r\n'))


if __name__ == '__main__':
    unittest.main()
