"""Restricted CONNECT listener for PageVM's internal Chromium.

Do not publish this port. In normal use the resolver must return only public
IPv4 addresses, and the connection uses a checked numeric address. An explicit
lab proxy is a separate trust boundary. It must enforce equivalent DNS and
destination restrictions itself. TLS stays end to end.
"""
import asyncio
from contextlib import suppress
import ipaddress
import os
import re
import socket


LIMIT = 16384
MAX_TUNNELS = 48
LABEL = re.compile(r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?')
SPECIAL = {'localhost', 'localdomain', 'local', 'lan', 'internal', 'intranet',
           'test', 'invalid', 'example', 'onion', 'alt', 'arpa', 'home', 'corp'}


class Denied(Exception):
    pass


def destination(data):
    """Accept an unambiguous ASCII CONNECT authority, with no request body."""
    if len(data) > LIMIT or not data.endswith(b'\r\n\r\n'):
        raise Denied
    line, *headers = data[:-4].decode('ascii').split('\r\n')
    match = re.fullmatch(r'CONNECT ([A-Za-z0-9.-]{3,253}):443 HTTP/1\.1', line)
    if not match:
        raise Denied
    host = match[1].lower()
    labels = host.split('.')
    if (len(labels) < 2 or not all(LABEL.fullmatch(s) for s in labels)
            or labels[-1] in SPECIAL or labels[0] in ('localhost', 'metadata')
            or not re.fullmatch(r'(?:[a-z]{2,63}|xn--[a-z0-9-]+)', labels[-1])):
        raise Denied
    authorities = []
    for field in headers:
        name, sep, value = field.partition(':')
        if not sep or not re.fullmatch('[a-zA-Z0-9-]+', name) or not value.isprintable():
            raise Denied
        if name.lower() == 'host':
            authorities.append(value.strip().lower())
        if name.lower() in ('content-length', 'transfer-encoding', 'proxy-authorization'):
            raise Denied
    if authorities != [host + ':443']:
        raise Denied
    return host


def upstream_address(value):
    if not value:
        return None
    match = re.fullmatch(r'http://([a-zA-Z0-9.-]+):([0-9]{1,5})/?', value)
    if not match or not 1 <= int(match[2]) <= 65535:
        raise ValueError('Invalid PAGEVM_UPSTREAM_PROXY')
    return match[1], int(match[2])


async def public_ipv4(host):
    answers = await asyncio.get_running_loop().getaddrinfo(
        host + '.', 443, family=socket.AF_INET, type=socket.SOCK_STREAM)
    if not answers:
        raise Denied
    ips = [ipaddress.IPv4Address(rr[4][0]) for rr in answers]
    for ip in ips:
        if (not ip.is_global or ip.is_multicast or ip.is_reserved
                or ip in ipaddress.IPv4Network('192.0.0.0/24')
                or ip in ipaddress.IPv4Network('192.88.99.0/24')
                or str(ip) == '168.63.129.16'):
            raise Denied
    return str(ips[0])


async def connect(host, upstream):
    if upstream is None:
        ip = await public_ipv4(host)
        return await asyncio.open_connection(ip, 443, family=socket.AF_INET,
                                             flags=socket.AI_NUMERICHOST, limit=LIMIT)
    # Trusted test infrastructure performs the DNS lookup. Do not copy client
    # headers, follow redirects, or retry a rejected connection directly.
    reader, writer = await asyncio.open_connection(*upstream, limit=LIMIT)
    try:
        writer.write(f'CONNECT {host}:443 HTTP/1.1\r\nHost: {host}:443\r\n\r\n'.encode())
        await writer.drain()
        response = await reader.readuntil(b'\r\n\r\n')
        if not re.fullmatch(rb'HTTP/1\.[01] 200(?: [ -~]*)?', response.split(b'\r\n')[0]):
            raise Denied
        return reader, writer
    except BaseException:
        writer.close()
        raise


async def copy(reader, writer):
    while chunk := await asyncio.wait_for(reader.read(32768), 180):
        writer.write(chunk)
        await asyncio.wait_for(writer.drain(), 30)


async def relay(reader, writer, remote, peer):
    # Discard accidental plaintext requests to the TLS port. Application
    # protocol and certificate validation inside the tunnel belong to Chromium.
    head = await asyncio.wait_for(reader.readexactly(3), 20)
    if head not in (b'\x16\x03\x01', b'\x16\x03\x02', b'\x16\x03\x03'):
        return
    peer.write(head)
    await peer.drain()
    tasks = (asyncio.create_task(copy(reader, peer)), asyncio.create_task(copy(remote, writer)))
    try:
        await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)


class Proxy:
    def __init__(self, upstream=None):
        self.upstream = upstream
        self.active = 0

    async def handle(self, reader, writer):
        self.active += 1
        peer = None
        try:
            if self.active > MAX_TUNNELS:
                raise Denied
            data = await asyncio.wait_for(reader.readuntil(b'\r\n\r\n'), 12)
            name = destination(data)
            remote, peer = await asyncio.wait_for(connect(name, self.upstream), 25)
            writer.write(b'HTTP/1.1 200 Connection Established\r\n\r\n')
            await writer.drain()
            await relay(reader, writer, remote, peer)
        except (Denied, OSError, ValueError, asyncio.LimitOverrunError, asyncio.IncompleteReadError):
            if peer is None:
                with suppress(OSError):
                    writer.write(b'HTTP/1.1 403 Forbidden\r\nConnection: close\r\nContent-Length: 0\r\n\r\n')
        finally:
            self.active -= 1
            if peer is not None:
                peer.close()
            writer.close()


async def start():
    proxy = Proxy(upstream_address(os.environ.get('PAGEVM_UPSTREAM_PROXY')))
    return await asyncio.start_server(proxy.handle, '0.0.0.0', 3128, limit=LIMIT)


async def main():
    async with await start() as server:
        await server.serve_forever()


if __name__ == '__main__':
    asyncio.run(main())
