"""The three analytics scripts every page carries in its <head> (tools/shell.py head_block, web/mapa.html by hand).

One allowlist for every test that polices what a page loads: exact match on the src, nothing broader.
/_m/v1.js is served by a separate Worker route on hispania.dev, so it is not a file in web/."""
ANALYTICS_SRC = (
    "/_m/v1.js",
    "https://s.tweetfeed.live/script.js",
    "https://static.cloudflareinsights.com/beacon.min.js",
)


def is_analytics(src: str) -> bool:
    return src in ANALYTICS_SRC
