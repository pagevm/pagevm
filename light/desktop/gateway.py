"""Fixed TCP path into the internal-only PageVM network. No routing from a client URL."""
import asyncio
import os
import netproxy

async def copy(source,dest):
    while chunk:=await source.read(65536):
        dest.write(chunk)
        await dest.drain()
    if dest.can_write_eof():dest.write_eof()

async def relay(reader,writer):
    peer=None
    try:
        back,peer=await asyncio.wait_for(asyncio.open_connection('desktop',6083),6)
        await asyncio.gather(copy(reader,peer),copy(back,writer))
    except (OSError,asyncio.TimeoutError):
        pass
    finally:
        writer.close()
        if peer:peer.close()

async def main():
    async with await asyncio.start_server(relay,'0.0.0.0',6083) as listener:
        if os.getenv('PAGEVM_INTERNET','1')=='1':
            async with await netproxy.start() as egress:
                await asyncio.gather(listener.serve_forever(),egress.serve_forever())
                return
        await listener.serve_forever()
asyncio.run(main())
