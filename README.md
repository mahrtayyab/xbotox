# xbotox

`xbotox` generates the `x-client-transaction-id` header used by the X web client.

## Installation

Requires Python 3.11 or newer. Install from PyPI:

```sh
python -m pip install xbotox
```

To install from a source checkout instead:

```sh
python -m pip install .
```

## Usage

Pass the HTML from an X page to `XBotox.from_html()`. The resulting client can
generate a transaction ID for a supported request URL and HTTP method:

```python
from xbotox import XBotox


async def transaction_id(page_html: str, url: str, method: str = "GET") -> str:
    client = XBotox.from_html(page_html)
    return await client.generate_token(url, method)
```

## Building for PyPI

Run these commands from the project root to build and check the wheel and source
distribution in `dist/`:

```sh
python -m pip install build twine
python -m build
python -m twine check dist/*
```
