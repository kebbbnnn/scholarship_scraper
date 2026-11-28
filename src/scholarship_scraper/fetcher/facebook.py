"""Public Facebook page scraping helpers for BrowserFetcher (invisible-playwright / Playwright)."""

from __future__ import annotations

import html
import json
import logging
import re
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse
from zoneinfo import ZoneInfo

from bs4 import BeautifulSoup

LOGGER = logging.getLogger(__name__)

DEFAULT_FACEBOOK_SCROLL_STEPS = 20
DEFAULT_FACEBOOK_SCROLL_VIEWPORT_RATIO = 1.25
MIN_FACEBOOK_SCROLL_PIXELS = 650
MAX_FACEBOOK_SCROLL_PIXELS = 1400
DEFAULT_FACEBOOK_SCROLL_WAIT_MS = 1200
DEFAULT_FACEBOOK_NETWORKIDLE_TIMEOUT_MS = 10_000
DEFAULT_FACEBOOK_CLOSE_TIMEOUT_MS = 5_000
MAX_STALE_SCROLL_STEPS = 3

_FACEBOOK_HOSTS = frozenset(
    {
        "facebook.com",
        "www.facebook.com",
        "m.facebook.com",
        "web.facebook.com",
        "mbasic.facebook.com",
    }
)

_FACEBOOK_TRACKING_PREFIXES = ("__cft__", "__tn__", "utm_")
_FACEBOOK_TRACKING_KEYS = frozenset({"fbclid", "ref", "mibextid", "rdid", "share_url"})

_FACEBOOK_CHECKPOINT_MARKERS = (
    "/checkpoint/",
    "security check",
    "enter the characters you see",
    "confirm your identity",
    "temporarily blocked",
    "you must log in to continue",
    "log in or sign up to view",
)

_SCHOLARSHIP_POST_SIGNALS = (
    "scholarship",
    "edukar",
    "tuition",
    "stipend",
    "allowance",
    "who is eligible",
    "eligibility",
    "qualifications",
    "walk-in application",
    "online registration",
    "application form",
    "scholarship examination",
    "requirements",
    "deadline",
    "forms.gle",
    "financial assistance",
    "grant",
    "iskolar",
)

_NON_SCHOLARSHIP_CONGRATS_MARKERS = (
    "licensure examination",
    "board exam",
    "passing the",
    "top 10 -",
    "pamaskong handog",
    "coastal clean-up",
    "public market",
    "solo parent",
    "dswd aics",
    "thanksgiving party",
)


@dataclass(frozen=True)
class FacebookPost:
    """Single official public post captured from a Facebook Page feed."""

    text: str
    published_at: date | None = None
    permalink_url: str | None = None


@dataclass(frozen=True)
class FacebookPageCapture:
    """Structured result of loading and scrolling a public Facebook Page."""

    status_code: int
    canonical_url: str
    page_title: str
    page_description: str
    posts: tuple[FacebookPost, ...]
    blocked_reason: str | None = None


def is_facebook_url(url: str) -> bool:
    """Return True if url targets a public Facebook web host."""
    host = (urlparse(url.strip()).hostname or "").lower()
    return host in _FACEBOOK_HOSTS


def normalize_facebook_text(raw_text: str) -> str:
    """Normalize Unicode mathematical styling (e.g. bold headings) into plain searchable text."""
    normalized = unicodedata.normalize("NFKC", raw_text)
    normalized = normalized.replace("\r\n", "\n").replace("\r", "\n")
    lines = [re.sub(r"[ \t]+", " ", line).strip() for line in normalized.splitlines()]
    collapsed: list[str] = []
    previous_blank = False
    for line in lines:
        if not line:
            if not previous_blank and collapsed:
                collapsed.append("")
            previous_blank = True
        else:
            collapsed.append(line)
            previous_blank = False
    return "\n".join(collapsed).strip()


def clean_facebook_permalink(raw_url: str | None) -> str | None:
    """Strip Facebook tracking query parameters from a post permalink URL."""
    if not raw_url:
        return None
    parsed = urlparse(raw_url.strip())
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return None
    clean_query = [
        (key, val)
        for key, val in parse_qsl(parsed.query, keep_blank_values=False)
        if not key.startswith(_FACEBOOK_TRACKING_PREFIXES)
        and key.lower() not in _FACEBOOK_TRACKING_KEYS
    ]
    return urlunparse(
        (
            parsed.scheme,
            parsed.netloc,
            parsed.path,
            "",
            urlencode(clean_query),
            "",
        )
    )


def extract_facebook_stories_from_payload(
    payload: Any,
    timezone_name: str = "Asia/Manila",
) -> list[FacebookPost]:
    """Recursively extract official Page story posts (excluding comments) from Relay/GraphQL JSON."""
    tz = _resolve_zoneinfo(timezone_name)
    results: list[FacebookPost] = []
    seen_fingerprints: set[str] = set()
    _walk_story_nodes(payload, tz=tz, out=results, seen=seen_fingerprints)
    return results


def is_scholarship_relevant_post(text: str) -> bool:
    """Identify scholarship announcements while filtering out individual congrats/civic posts."""
    lower = normalize_facebook_text(text).lower()
    has_non_scholarship_marker = any(marker in lower for marker in _NON_SCHOLARSHIP_CONGRATS_MARKERS)
    has_strong_program_signal = any(
        strong in lower
        for strong in (
            "scholarship program",
            "edukar benefits",
            "who is eligible",
            "online registration",
            "walk-in application",
            "tuition fee",
        )
    )
    if has_non_scholarship_marker and not has_strong_program_signal:
        return False
    return any(signal in lower for signal in _SCHOLARSHIP_POST_SIGNALS)


def select_scholarship_relevant_posts(posts: Sequence[FacebookPost]) -> list[FacebookPost]:
    """Keep scholarship announcement posts to protect privacy (RA 10173) and reduce prompt noise."""
    relevant = [post for post in posts if is_scholarship_relevant_post(post.text)]
    return relevant


def render_facebook_posts_document(
    *,
    page_title: str,
    page_description: str,
    source_url: str,
    posts: Sequence[FacebookPost],
) -> tuple[str, str]:
    """Build deterministic semantic HTML and plain text from captured official Facebook posts."""
    clean_title = normalize_facebook_text(page_title) or "Facebook Public Page"
    clean_desc = normalize_facebook_text(page_description)
    selected_posts = select_scholarship_relevant_posts(posts)

    html_parts = [
        "<!DOCTYPE html>",
        '<html lang="en">',
        "<head>",
        f"  <title>{html.escape(clean_title)}</title>",
    ]
    if clean_desc:
        html_parts.append(f'  <meta name="description" content="{html.escape(clean_desc)}">')
    html_parts.extend(
        [
            "</head>",
            "<body>",
            "  <main>",
            f"    <header><h1>{html.escape(clean_title)}</h1>",
        ]
    )
    if clean_desc:
        html_parts.append(f"    <p>{html.escape(clean_desc)}</p>")
    html_parts.append("    </header>")

    text_blocks: list[str] = [clean_title]
    if clean_desc:
        text_blocks.append(clean_desc)

    for post in selected_posts:
        pub_iso = post.published_at.isoformat() if post.published_at else ""
        post_url = post.permalink_url or source_url
        attrs = ['class="facebook-post"']
        if pub_iso:
            attrs.append(f'data-published="{html.escape(pub_iso)}"')
        if post_url:
            attrs.append(f'data-post-url="{html.escape(post_url)}"')

        html_parts.append(f"    <article {' '.join(attrs)}>")
        if pub_iso:
            html_parts.append(f'      <time datetime="{html.escape(pub_iso)}">{html.escape(pub_iso)}</time>')
        for line in post.text.splitlines():
            if line.strip():
                html_parts.append(f"      <p>{html.escape(line.strip())}</p>")
        html_parts.append("    </article>")

        header_line = f"[Post Date: {pub_iso}]" if pub_iso else "[Official Page Post]"
        text_blocks.append(f"{header_line}\n{post.text}")

    html_parts.extend(["  </main>", "</body>", "</html>"])
    raw_html = "\n".join(html_parts)
    text_content = "\n\n".join(block for block in text_blocks if block.strip())
    return raw_html, text_content


def detect_facebook_login_wall(
    *,
    canonical_url: str,
    raw_html: str,
    page_title: str,
    captured_posts: int,
    relevant_posts: int | None = None,
    has_undismissible_dialog: bool = False,
) -> str | None:
    """Return a clear block reason if Facebook restricted unauthenticated access."""
    lower_url = canonical_url.lower()
    if "/checkpoint/" in lower_url:
        return "Blocked by Facebook security checkpoint."
    if "/login" in lower_url and captured_posts == 0:
        return "Blocked by Facebook login redirect (unauthenticated access restricted)."

    combined = f"{page_title}\n{raw_html[:20_000]}".lower()
    if any(
        marker in combined
        for marker in (
            "/checkpoint/",
            "security check",
            "enter the characters you see",
            "verify you are human",
            "g-recaptcha",
            "hcaptcha.com",
            "cf-turnstile",
        )
    ):
        return "Blocked by Facebook security verification challenge."

    effective_relevant = captured_posts if relevant_posts is None else relevant_posts
    if captured_posts == 0 and has_undismissible_dialog:
        return "Blocked by non-dismissible Facebook login wall."

    if effective_relevant == 0 and has_undismissible_dialog:
        return (
            f"Blocked by non-dismissible Facebook login wall after {captured_posts} "
            "non-scholarship post(s); older announcements require an unthrottled session."
        )

    if captured_posts == 0 and any(
        marker in combined for marker in ("you must log in to continue", "log in or sign up to view")
    ):
        return "Blocked by Facebook login wall (unauthenticated access restricted)."

    return None


def capture_facebook_public_page(
    *,
    page: Any,
    url: str,
    timeout_ms: int,
    timezone_name: str = "Asia/Manila",
    max_scroll_steps: int = DEFAULT_FACEBOOK_SCROLL_STEPS,
) -> FacebookPageCapture:
    """Navigate, incrementally scroll, and collect official public posts from a Facebook Page."""
    captured: list[FacebookPost] = []
    seen_fingerprints: set[str] = set()
    tz = _resolve_zoneinfo(timezone_name)

    def _absorb_payload(payload: Any) -> None:
        _walk_story_nodes(payload, tz=tz, out=captured, seen=seen_fingerprints)

    def _on_response(response: Any) -> None:
        try:
            resp_url = str(getattr(response, "url", ""))
            if "/api/graphql/" not in resp_url:
                return
            body = response.text()
        except Exception:
            return
        for raw_line in body.splitlines():
            line = raw_line.strip()
            if not line or "comet_sections" not in line:
                continue
            try:
                _absorb_payload(json.loads(line))
            except Exception as exc:
                LOGGER.debug("Skipping non-JSON Facebook GraphQL chunk: %s", exc)

    if hasattr(page, "on"):
        page.on("response", _on_response)

    response = page.goto(url, wait_until="domcontentloaded", timeout=timeout_ms)
    status_code = response.status if response is not None else 200

    try:
        page.wait_for_load_state("networkidle", timeout=min(timeout_ms, DEFAULT_FACEBOOK_NETWORKIDLE_TIMEOUT_MS))
    except Exception:
        pass
    page.wait_for_timeout(1200)

    # Extract any stories already embedded in initial server-rendered Relay JSON scripts
    _extract_ssr_json_stories(page, _absorb_payload)

    # Dismiss Facebook's standard public-page welcome overlay if it exposes a Close button
    has_undismissible_dialog = _handle_facebook_dialog(page)

    if not has_undismissible_dialog:
        stale_steps = 0
        for _step in range(max(0, max_scroll_steps)):
            prev_count = len(captured)
            prev_height, _prev_y, prev_vh = _safe_scroll_metrics(page)
            scroll_delta = _compute_scroll_step_pixels(prev_vh)

            # Scroll in viewport-proportional increments (~1.25x viewport height) rather
            # than jumping straight to scrollHeight, which triggers Facebook's login wall.
            page.evaluate(f"window.scrollBy(0, {scroll_delta})")
            page.wait_for_timeout(DEFAULT_FACEBOOK_SCROLL_WAIT_MS)

            if _handle_facebook_dialog(page):
                has_undismissible_dialog = True
                break

            curr_height, curr_y, curr_vh = _safe_scroll_metrics(page)
            at_bottom = curr_height > 0 and (curr_y + curr_vh) >= (curr_height - 250)
            if len(captured) == prev_count and curr_height == prev_height and at_bottom:
                stale_steps += 1
                if stale_steps >= MAX_STALE_SCROLL_STEPS:
                    break
            elif len(captured) > prev_count or curr_height > prev_height:
                stale_steps = 0

    canonical_url = str(getattr(page, "url", "") or url)
    raw_html = str(page.content())
    page_title = str(page.title() or "")
    og_title, og_description = _extract_og_metadata(raw_html)
    effective_title = og_title or page_title

    relevant_count = len(select_scholarship_relevant_posts(captured))
    blocked_reason = detect_facebook_login_wall(
        canonical_url=canonical_url,
        raw_html=raw_html,
        page_title=effective_title,
        captured_posts=len(captured),
        relevant_posts=relevant_count,
        has_undismissible_dialog=has_undismissible_dialog,
    )
    return FacebookPageCapture(
        status_code=status_code,
        canonical_url=canonical_url,
        page_title=effective_title,
        page_description=og_description,
        posts=tuple(captured),
        blocked_reason=blocked_reason,
    )


def _extract_ssr_json_stories(page: Any, absorb_fn: Any) -> None:
    try:
        script_texts = page.locator('script[type="application/json"]').all_text_contents()
    except Exception:
        return
    for raw_json in script_texts:
        if "comet_sections" not in raw_json:
            continue
        try:
            absorb_fn(json.loads(raw_json))
        except Exception as exc:
            LOGGER.debug("Skipping malformed Facebook SSR JSON block: %s", exc)


def _handle_facebook_dialog(page: Any) -> bool:
    """Close a dismissible Facebook dialog. Return True if a non-dismissible dialog blocks view."""
    try:
        dialog_count = page.locator('[role="dialog"]').count()
    except Exception:
        return False
    if dialog_count <= 0:
        return False

    close_locator = page.locator('[role="dialog"] [role="button"][aria-label="Close"]').first
    try:
        if close_locator.count() > 0:
            close_locator.click(timeout=DEFAULT_FACEBOOK_CLOSE_TIMEOUT_MS)
            page.wait_for_timeout(600)
            return False
    except Exception:
        return True
    return True


def _compute_scroll_step_pixels(viewport_height: int) -> int:
    if viewport_height <= 0:
        return 900
    raw = int(viewport_height * DEFAULT_FACEBOOK_SCROLL_VIEWPORT_RATIO)
    return max(MIN_FACEBOOK_SCROLL_PIXELS, min(MAX_FACEBOOK_SCROLL_PIXELS, raw))


def _safe_scroll_metrics(page: Any) -> tuple[int, int, int]:
    """Return (scroll_height, scroll_y, viewport_height) safely."""
    try:
        metrics = page.evaluate(
            "() => [document.body ? document.body.scrollHeight : 0, window.scrollY || 0, window.innerHeight || 0]"
        )
        if isinstance(metrics, (list, tuple)) and len(metrics) == 3:
            return int(metrics[0]), int(metrics[1]), int(metrics[2])
        if isinstance(metrics, (int, float)):
            return int(metrics), int(metrics), 0
    except Exception:
        return 0, 0, 0
    return 0, 0, 0


def _extract_og_metadata(raw_html: str) -> tuple[str, str]:
    soup = BeautifulSoup(raw_html, "html.parser")
    og_title = ""
    og_description = ""
    for meta in soup.find_all("meta"):
        prop = str(meta.get("property") or meta.get("name") or "").lower()
        content = str(meta.get("content") or "").strip()
        if not content:
            continue
        if prop == "og:title" and not og_title:
            og_title = content
        elif prop in {"og:description", "description"} and not og_description:
            og_description = content
    return og_title, og_description


def _walk_story_nodes(
    node: Any,
    *,
    tz: ZoneInfo,
    out: list[FacebookPost],
    seen: set[str],
) -> None:
    if isinstance(node, dict):
        comet = node.get("comet_sections")
        if isinstance(comet, dict):
            post = _extract_single_story(node, comet, tz=tz)
            if post is not None:
                fp = _post_fingerprint(post.text)
                if fp not in seen:
                    seen.add(fp)
                    out.append(post)
        for value in node.values():
            _walk_story_nodes(value, tz=tz, out=out, seen=seen)
    elif isinstance(node, list):
        for item in node:
            _walk_story_nodes(item, tz=tz, out=out, seen=seen)


def _extract_single_story(
    parent_node: dict[str, Any],
    comet_sections: dict[str, Any],
    *,
    tz: ZoneInfo,
) -> FacebookPost | None:
    content = comet_sections.get("content")
    if not isinstance(content, dict):
        return None
    story = content.get("story")
    if not isinstance(story, dict):
        return None

    segments: list[str] = []
    primary = _extract_message_text(story)
    if primary:
        segments.append(primary)

    attached = story.get("attached_story")
    if isinstance(attached, dict):
        attached_text = _extract_message_text(attached)
        if attached_text and not _is_duplicate_segment(attached_text, segments):
            segments.append(attached_text)

    if not segments:
        return None

    combined_text = "\n\n".join(segments)
    creation_ts = _find_creation_timestamp(comet_sections) or _find_creation_timestamp(story)
    published_at = (
        datetime.fromtimestamp(creation_ts, tz=tz).date()
        if creation_ts is not None
        else None
    )

    raw_permalink = (
        story.get("wwwURL")
        or parent_node.get("wwwURL")
        or story.get("url")
        or parent_node.get("url")
        or _find_facebook_permalink(comet_sections)
    )
    permalink_url = clean_facebook_permalink(str(raw_permalink) if raw_permalink else None)
    return FacebookPost(
        text=combined_text,
        published_at=published_at,
        permalink_url=permalink_url,
    )


def _extract_message_text(story_obj: dict[str, Any]) -> str:
    msg = story_obj.get("message")
    if isinstance(msg, dict) and isinstance(msg.get("text"), str):
        return normalize_facebook_text(msg["text"])
    return ""


def _is_duplicate_segment(candidate: str, existing: Sequence[str]) -> bool:
    cand_compact = _compact_alnum(candidate)
    if not cand_compact:
        return True
    for item in existing:
        item_compact = _compact_alnum(item)
        if cand_compact == item_compact or cand_compact in item_compact or item_compact in cand_compact:
            return True
    return False


def _compact_alnum(text: str) -> str:
    return re.sub(r"\s+", " ", text.lower()).strip()


def _post_fingerprint(text: str) -> str:
    return re.sub(r"\W+", "", text.lower())[:180]


def _find_creation_timestamp(node: Any) -> int | None:
    if isinstance(node, dict):
        ts = node.get("creation_time")
        if isinstance(ts, int) and ts > 1_000_000_000:
            return ts
        for value in node.values():
            found = _find_creation_timestamp(value)
            if found is not None:
                return found
    elif isinstance(node, list):
        for item in node:
            found = _find_creation_timestamp(item)
            if found is not None:
                return found
    return None


def _find_facebook_permalink(node: Any) -> str | None:
    if isinstance(node, dict):
        raw_url = node.get("url")
        if isinstance(raw_url, str) and "facebook.com" in raw_url and any(
            token in raw_url for token in ("/posts/", "permalink.php", "story_fbid", "/p/")
        ):
            return raw_url
        for value in node.values():
            found = _find_facebook_permalink(value)
            if found:
                return found
    elif isinstance(node, list):
        for item in node:
            found = _find_facebook_permalink(item)
            if found:
                return found
    return None


def _resolve_zoneinfo(timezone_name: str) -> ZoneInfo:
    try:
        return ZoneInfo(timezone_name)
    except Exception:
        return ZoneInfo("Asia/Manila")
