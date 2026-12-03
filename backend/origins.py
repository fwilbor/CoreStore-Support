"""
CoreStore Support: websites allowed to call the API.

Two levels:

* The deployment: CORESTORE_ALLOWED_ORIGINS lists
  the websites whose browsers may call this API at
  all (CORS). The default is local development.
* Each business: its allowed_origins setting lists
  the websites that may open a session with its
  assistant. An empty list means not restricted yet.

The website widget (v0.7 step 4) runs in a frame
served by this deployment, so the browser's Origin
header names the deployment, not the website the
frame sits in. The widget therefore reports that
website itself, in the X-CoreStore-Embed-Origin
header. It learns it from the browser (the verified
origin of the embedding page's message), so a
website cannot make the widget report another one.

An origin check is a signal against abuse, not
authentication: a program that is not a browser can
send any Origin it likes, or none.
"""

import os
import re


# Sent by the widget when it runs inside a frame.
EMBED_ORIGIN_HEADER = "X-CoreStore-Embed-Origin"

# The widget is framed but could not tell by whom.
UNKNOWN_EMBED_ORIGIN = "unknown"

ORIGIN_PATTERN = re.compile(
    r"^https?://[a-z0-9]([a-z0-9.-]{0,251}[a-z0-9])?(:[0-9]{1,5})?$"
)

LOCAL_HOSTS = ("localhost", "127.0.0.1")


DEFAULT_ORIGINS = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:3000"
]


def allowed_origins() -> list[str]:
    """Websites the deployment accepts browser calls from."""

    configured = [
        origin.strip().rstrip("/")
        for origin in os.getenv(
            "CORESTORE_ALLOWED_ORIGINS", ""
        ).split(",")
        if origin.strip()
    ]

    # "*" would let any website use the API.
    configured = [
        origin for origin in configured if origin != "*"
    ]

    return configured or DEFAULT_ORIGINS


def origin_allowed_for(
    origin: str | None,
    business_origins: tuple[str, ...]
) -> bool:
    """May this website open a session with this business?"""

    # Not a browser, or the business has no list yet.
    if not origin or not business_origins:
        return True

    origin = origin.rstrip("/")

    # The deployment's own pages (the hosted customer
    # workspace) can serve every business.
    return origin in business_origins or origin in allowed_origins()


def clean_origin(value: str | None) -> str | None:
    """
    A website's origin in its standard form
    (scheme://host[:port], lower case), or None if
    the value is not one.
    """

    if not isinstance(value, str):
        return None

    origin = value.strip().rstrip("/").lower()

    return origin if ORIGIN_PATTERN.match(origin) else None


def is_local(origin: str) -> bool:

    host = origin.split("://", 1)[-1].split(":", 1)[0]

    return host in LOCAL_HOSTS


def embed_allowed_for(
    embed_origin: str | None,
    business_origins: tuple[str, ...]
) -> bool:
    """
    May the widget run inside a page of this website?

    embed_origin is the X-CoreStore-Embed-Origin
    header: absent when the widget is not framed.
    """

    # Not framed, or the business has no list yet.
    if embed_origin is None or not business_origins:
        return True

    origin = clean_origin(embed_origin)

    # Framed by a page that could not be identified:
    # refused once a business has listed its websites.
    if origin is None:
        return False

    # The deployment's own pages include the preview
    # in the Business Operations Center.
    return origin in business_origins or origin in allowed_origins()
