import asyncio
from xbotox import XBotox
from xbotox.fetch import fetch_html

async def main():
    client = XBotox.from_html(
        await fetch_html()
    )
    print(client)

    print(await client.generate_token("https://api.x.com/1.1/flow/viewer.json", "POST"))


if __name__ == '__main__':
    asyncio.run(main())