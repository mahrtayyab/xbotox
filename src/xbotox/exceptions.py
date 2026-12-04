from __future__ import annotations


class XClientTransactionError(Exception):
    """Base class for every error raised by this package."""


class PageKeyError(XClientTransactionError):
    """The page source does not contain the material the token is derived from.

    Typically raised when the HTML is not an x.com / twitter.com document, when it was
    fetched from a different origin than the page the client actually loaded, or when
    X changed the markup (``twitter-site-verification`` meta tag or the four
    ``loading-x-anim-N`` SVG frames).
    """


class HostNotAllowlistedError(XClientTransactionError):
    """The URL's host is not one the browser client signs.

    The live client only attaches ``x-client-transaction-id`` to
    ``jf|grok|api|mobile.(twitter|x).com`` and explicitly skips ``caps.*``.
    """


class ClockError(XClientTransactionError):
    """The token clock value does not fit into the 32-bit field of the payload."""

class SignerNotFoundError(XClientTransactionError):
    """The signer JS chunk could not be located from the page/entry script."""

class IndicesError(XClientTransactionError):
    """The KEY_BYTE indices could not be extracted from the signer chunk.

    Usually means X rolled the client and the minification shape changed —
    update ``indices.INDICES_REGEX`` (and re-derive ``DEFAULT_INDICES``).
    """