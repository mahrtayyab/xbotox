import asyncio
from xbotox import XBotox, XClientTransactionError


async def main():
    # The dynamic example must not present fallback values as a successful lookup.
    client = await XBotox.from_url(fallback=True)
    print(client)
    print("indices:", client.indices)

    tid = await client.generate_token("https://jf.x.com/onboarding/web/actions/begin_login", "POST")
    print(tid)

    # Offline / HTML-only fast path (uses DEFAULT_INDICES unless you pass your own):
    # from xbotox.fetch import fetch_html
    # client = XBotox.from_html(await fetch_html())


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except XClientTransactionError as exc:
        raise SystemExit(f"xbotox: {exc}. No token generated.") from None
