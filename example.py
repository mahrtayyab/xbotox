import asyncio
from xbotox import XBotox


async def main():
    # Dynamic: fetches the page + signer chunk and recovers the indices.
    client = await XBotox.from_url()
    print(client)
    print("indices:", client.indices)

    tid = await client.generate_token("https://api.x.com/1.1/flow/viewer.json", "POST")
    print(tid)

    # Offline / HTML-only fast path (uses DEFAULT_INDICES unless you pass your own):
    # from xbotox.fetch import fetch_html
    # client = XBotox.from_html(await fetch_html())


if __name__ == "__main__":
    asyncio.run(main())