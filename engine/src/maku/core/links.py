"""The links the owner keeps with a title: its pages elsewhere, each a name and a web address.

An address is kept as typed, with https:// put in front when it has no scheme ("imdb.com/title"),
and only when it is a web address: http or https, to a host with a dot in its name. Nothing else
is kept (no file, no other app's address such as mailto: or ms-settings:), so opening a link can
only ever open a web page. A link without a name shows its site's (imdb.com).
"""

import re
from collections.abc import Iterable
from dataclasses import dataclass
from urllib.parse import urlsplit

MOST = 20  # links a title keeps, at most
LONGEST_NAME = 80
LONGEST_ADDRESS = 2000

_SCHEME = re.compile(r"^([A-Za-z][A-Za-z0-9+-]*):")


@dataclass(frozen=True)
class Link:
    name: str  # as the owner named it; "" for its site's own
    url: str


class LinkError(ValueError):
    """A link that can't be kept, with a sentence saying why and what to do."""


def web_address(typed: str) -> str | None:
    """The web address typed, with https:// in front when it has no scheme, or None when it isn't
    one."""
    text = typed.strip()
    if not text or any(char.isspace() for char in text):
        return None
    if _SCHEME.match(text) is None:
        text = f"https://{text}"
    if len(text) > LONGEST_ADDRESS:
        return None
    try:
        parts = urlsplit(text)
        host = parts.hostname
        _ = parts.port  # a port out of range ("example.com:99999") isn't an address
    except ValueError:
        return None
    if parts.scheme.lower() not in ("http", "https") or not host or "." not in host.strip("."):
        return None
    return text


def link_of(name: str, typed: str) -> Link:
    """A link as the owner left it, its name tidied: raises LinkError when its address isn't a
    web address."""
    tidy = " ".join(name.split())[:LONGEST_NAME]
    if not typed.strip():
        raise LinkError(f"Give “{tidy}” its web address, or take it away.")
    url = web_address(typed)
    if url is None:
        raise LinkError(
            f"“{typed.strip()}” isn't a web address. Use one such as imdb.com or "
            "https://example.com/page."
        )
    return Link(tidy, url)


def kept_links(typed: Iterable[tuple[str, str]]) -> list[Link]:
    """The links as the owner left them, each a name and an address, in their order: a row left
    empty goes, as does an address given twice (the first stays). Raises LinkError for one that
    isn't a web address, and for more than a title keeps."""
    kept: list[Link] = []
    for name, url in typed:
        if not name.strip() and not url.strip():
            continue
        link = link_of(name, url)
        if all(each.url != link.url for each in kept):
            kept.append(link)
    if len(kept) > MOST:
        raise LinkError(f"A title keeps {MOST} links at most.")
    return kept


def site(url: str) -> str:
    """The site a link is on, to name it by when it has no name: "imdb.com"."""
    host = urlsplit(url).hostname or url
    return host.removeprefix("www.")
