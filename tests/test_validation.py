import base64

import pytest

from xbotox import PageKeyError
from xbotox.debug import decode_token
from xbotox.models import PageKeys, frames_from_html, frames_from_svgs


def svg(index):
    return f'<svg id="loading-x-anim-{index}"><path d="static"/><path d="frame-{index}"/></svg>'


@pytest.mark.parametrize("length", [47, 49])
def test_rejects_wrong_size_key(length):
    key = base64.b64encode(bytes(length)).decode()
    keys = PageKeys.from_svgs(key, [svg(i) for i in range(4)])
    with pytest.raises(PageKeyError, match="expected 48"):
        _ = keys.key_bytes


def test_rejects_malformed_base64_key():
    keys = PageKeys.from_svgs("A", [svg(i) for i in range(4)])
    with pytest.raises(PageKeyError, match="base64"):
        _ = keys.key_bytes


def test_rejects_out_of_range_frame_in_both_input_formats():
    frames = [svg(i) for i in range(5)]
    with pytest.raises(PageKeyError, match="frame 4"):
        frames_from_html("".join(frames))
    with pytest.raises(PageKeyError, match="frame 4"):
        frames_from_svgs(frames)


def test_empty_frame_cannot_borrow_an_unrelated_path():
    html = "".join(svg(i) for i in range(3))
    html += '<svg id="loading-x-anim-3"></svg><svg><path d="unrelated"/></svg>'
    with pytest.raises(PageKeyError, match="3"):
        frames_from_html(html)


def test_nested_wrappers_preserve_frame_order_and_scope():
    html = "".join(
        f'<div id="loading-x-anim-{i}"><div></div><svg><path d="frame-{i}"/></svg></div>'
        for i in reversed(range(4))
    )
    html += '<svg><path d="unrelated"/></svg>'
    assert frames_from_html(html) == tuple(f"frame-{i}" for i in range(4))


@pytest.mark.parametrize("value", ["", "AA"])
def test_decoder_rejects_empty_or_truncated_data(value):
    with pytest.raises(ValueError, match="expected 70"):
        decode_token(value)
