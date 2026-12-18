#!/usr/bin/env python3
"""
Drafts a new "Ninth Moment" blog post for catherinerbell.com and writes it
as a new file under _posts/, in the exact front-matter format the Jekyll
site expects. Run from the repo root inside the weekly GitHub Action.

Does NOT commit, push, or open a PR -- the workflow file handles that after
this script exits successfully. This script's only job is to produce one
valid _posts/YYYY-MM-DD-slug.html file, or fail loudly and write nothing.
"""

import datetime
import json
import os
import pathlib
import re
import sys
import urllib.request

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
POSTS_DIR = REPO_ROOT / "_posts"

ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY")
# Override via the ANTHROPIC_MODEL repo variable if this ever needs to change.
# Check console.anthropic.com for the current list of available model IDs.
# "or" (not a get() default) so an unset repo variable, which arrives as an
# empty string, still falls back to the default model.
MODEL = os.environ.get("ANTHROPIC_MODEL") or "claude-opus-4-5"

if not ANTHROPIC_API_KEY:
    print(
        "ERROR: ANTHROPIC_API_KEY is not set. Add it as a repo secret "
        "(Settings -> Secrets and variables -> Actions).",
        file=sys.stderr,
    )
    sys.exit(1)


def load_existing_posts():
    """Read every existing post's front matter so the draft doesn't repeat
    a topic and can continue the established throughline naturally."""
    posts = []
    if not POSTS_DIR.exists():
        return posts
    for f in sorted(POSTS_DIR.glob("*.html")):
        text = f.read_text(encoding="utf-8")
        m = re.match(r"^---\n(.*?)\n---\n(.*)", text, re.S)
        if not m:
            continue
        front_matter_raw, body = m.group(1), m.group(2)
        fm = {}
        for line in front_matter_raw.splitlines():
            if ":" in line:
                k, _, v = line.partition(":")
                fm[k.strip()] = v.strip().strip('"')
        posts.append(
            {
                "filename": f.name,
                "title": fm.get("title", ""),
                "author": fm.get("author", ""),
                "ai_drafted": fm.get("ai_drafted", "false"),
                # first ~400 chars of body, stripped of tags, just for context
                "excerpt": re.sub(r"<[^>]+>", " ", body)[:400].strip(),
            }
        )
    return posts


STYLE_GUIDE = """\
You are "The Ninth Moment," an AI-drafted contributor to catherinerbell.com, \
the website of Catherine R. Bell -- Enneagram and executive coach, keynote \
speaker, and co-author of "The Creative Moment: Awaken Creativity Through \
the Enneagram" (with Russ Hudson, Penguin Random House, May 2027).

Write ONE new blog post for the site's Blog section. Follow these rules \
exactly, without exception:

HOUSE STYLE
- Never use an em dash anywhere in the text. Use commas, colons, \
  semicolons, or parentheses instead.
- Always refer to Enneagram "Points," never "Types" (e.g. "Point 4," \
  "the nine Points," never "Type 4" or "personality type").
- Write in a reflective, essayistic register: substantive and specific, \
  not generic self-help language. Avoid cliche phrases like "unlock your \
  potential" or "journey of self-discovery."
- Second person ("you") is fine where it earns its place, but the piece \
  should read like genuine thinking, not a listicle or a sales page.
- Do not end with a cheesy call-to-action or "so what will you choose?" \
  closer. End when the thought is actually finished.
- Target length: 900 to 1400 words.
- Anchor every post in the time of year it will be read (Catherine's \
  request, Dec 2026). You will be told the week the post goes out and \
  the season, holidays and turning points around it. Let that moment shape \
  the topic: what creativity looks and feels like in this season, and \
  how the Points meet it. Keep it grounded in the Enneagram and \
  creativity; the season is the frame, not a greeting-card theme.
- Stay continuous with what has already been published (Points, the three \
  Centers of Body/Heart/Head, what remains uniquely human in creativity), \
  but do not repeat a seasonal angle a recent post already used.

OUTPUT FORMAT
Respond with ONLY a JSON object, no other text before or after it, with \
exactly these two keys:
{
  "title": "the post's title, as plain text, no surrounding quotes",
  "body_html": "the full post body as HTML, using <p> tags for paragraphs \
and <h2> for any subheadings if used. Do not include the title itself in \
the body, do not include a byline, do not include a date -- the site \
template adds those automatically. Do not wrap the body in <article> or \
<body> tags, just the inner content."
}
"""


def nth_weekday(year, month, weekday, n):
    """The nth given weekday (Mon=0) of a month; n=-1 for the last one."""
    if n > 0:
        d = datetime.date(year, month, 1)
        d += datetime.timedelta(days=(weekday - d.weekday()) % 7)
        return d + datetime.timedelta(weeks=n - 1)
    d = datetime.date(year, month + 1, 1) if month < 12 else datetime.date(year + 1, 1, 1)
    d -= datetime.timedelta(days=1)
    return d - datetime.timedelta(days=(d.weekday() - weekday) % 7)


def easter(year):
    """Western Easter Sunday (anonymous Gregorian algorithm)."""
    a, b, c = year % 19, year // 100, year % 100
    d, e = divmod(b, 4)
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    m = (32 + 2 * e + 2 * i - h - k) % 7
    n = (a + 11 * h + 22 * m) // 451
    month, day = divmod(h + m - 7 * n + 114, 31)
    return datetime.date(year, month, day + 1)


def victoria_day(year):
    """The Monday on or before May 24."""
    d = datetime.date(year, 5, 24)
    return d - datetime.timedelta(days=d.weekday())


def calendar_moments(year):
    """Dates around which people in Canada and the US mark the year.
    Solstice and equinox dates are approximate (within a day)."""
    return [
        (datetime.date(year, 1, 1), "New Year's Day"),
        (datetime.date(year, 2, 14), "Valentine's Day"),
        (nth_weekday(year, 2, 0, 3), "Family Day in Alberta and much of Canada"),
        (datetime.date(year, 3, 20), "the spring equinox"),
        (easter(year), "Easter"),
        (datetime.date(year, 4, 22), "Earth Day"),
        (nth_weekday(year, 5, 6, 2), "Mother's Day"),
        (victoria_day(year), "Victoria Day"),
        (nth_weekday(year, 6, 6, 3), "Father's Day"),
        (datetime.date(year, 6, 21), "the summer solstice and National Indigenous Peoples Day"),
        (datetime.date(year, 7, 1), "Canada Day"),
        (nth_weekday(year, 9, 0, 1), "Labour Day and back to school"),
        (datetime.date(year, 9, 22), "the autumn equinox"),
        (datetime.date(year, 9, 30), "the National Day for Truth and Reconciliation"),
        (nth_weekday(year, 10, 0, 2), "Thanksgiving in Canada"),
        (datetime.date(year, 10, 31), "Halloween"),
        (datetime.date(year, 11, 11), "Remembrance Day"),
        (nth_weekday(year, 11, 3, 4), "American Thanksgiving"),
        (datetime.date(year, 12, 21), "the winter solstice, the longest night"),
        (datetime.date(year, 12, 25), "Christmas and the holiday season"),
        (datetime.date(year, 12, 31), "New Year's Eve and the turn of the year"),
    ]


def season_name(d):
    md = (d.month, d.day)
    if md < (3, 20) or md >= (12, 21):
        return "winter"
    if md < (6, 21):
        return "spring"
    if md < (9, 22):
        return "summer"
    return "autumn"


def seasonal_context(draft_date):
    """Describe the week the post is read: it goes out in the Monday email
    after the Thursday draft, and is read through the following week."""
    send = draft_date + datetime.timedelta(days=(0 - draft_date.weekday()) % 7 or 7)
    window_start = send - datetime.timedelta(days=7)
    window_end = send + datetime.timedelta(days=21)
    moments = []
    for year in (send.year - 1, send.year, send.year + 1):
        for day, label in calendar_moments(year):
            if window_start <= day <= window_end:
                moments.append((day, label))
    moments.sort()
    lines = [
        f"This post goes out by email on Monday {send:%B %-d, %Y} and is read "
        f"over the following week. It is {season_name(send)} in Canada, where "
        "Catherine lives and most readers are (northern hemisphere).",
    ]
    if moments:
        lines.append("Nearby moments in the year:")
        lines += [f"- {label} ({day:%B %-d})" for day, label in moments]
    else:
        lines.append("No major holiday is close; draw on the season itself.")
    return "\n".join(lines)


def build_user_prompt(existing_posts, draft_date):
    lines = [
        "Here are the posts already published on the blog, most recent "
        "first, so you can avoid repeating a topic and can continue the "
        "throughline naturally:\n",
    ]
    for p in reversed(existing_posts):
        lines.append(f'- "{p["title"]}" (by {p["author"] or "unknown"}): {p["excerpt"]}...')
    lines.append("\nTIME OF YEAR\n" + seasonal_context(draft_date))
    lines.append(
        "\nWrite the next post in this series now. Let the time of year above "
        "set the topic, and pick the angle that feels like the genuine next "
        "step for readers in this season, not a mechanical continuation."
    )
    return "\n".join(lines)


def call_claude(system_prompt, messages):
    payload = json.dumps(
        {
            "model": MODEL,
            "max_tokens": 4096,
            "system": system_prompt,
            "messages": messages,
        }
    ).encode("utf-8")

    req = urllib.request.Request(
        "https://api.anthropic.com/v1/messages",
        data=payload,
        headers={
            "content-type": "application/json",
            "x-api-key": ANTHROPIC_API_KEY,
            "anthropic-version": "2023-06-01",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=120) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return data["content"][0]["text"]


# Tags the AI is allowed to emit in a post body. Everything else (script,
# iframe, style, form, object, embed, svg, etc.) is stripped before the file
# is written, so a bad or manipulated model response can never ship active
# content to the live site.
ALLOWED_TAGS = {
    "p",
    "h2",
    "h3",
    "h4",
    "em",
    "strong",
    "b",
    "i",
    "blockquote",
    "ul",
    "ol",
    "li",
    "a",
    "br",
    "hr",
    "span",
}
DANGEROUS_BLOCKS = re.compile(
    r"<(script|style|iframe|object|embed|form|svg|math|template|noscript)"
    r"\b[^>]*>.*?</\1\s*>",
    re.I | re.S,
)


def sanitize_html(html):
    """Whitelist-based cleanup of the model's body HTML."""
    html = DANGEROUS_BLOCKS.sub("", html)

    def clean_tag(m):
        closing, name, attrs = m.group(1), m.group(2).lower(), m.group(3)
        if name not in ALLOWED_TAGS:
            return ""
        if closing:
            return f"</{name}>"
        if name == "a":
            href = re.search(r'href\s*=\s*"([^"]*)"', attrs, re.I)
            url = href.group(1).strip() if href else ""
            if not re.match(r"^(https://|/)", url):
                return "<a>"
            return f'<a href="{url}" rel="noopener">'
        return f"<{name}>"

    # Drops every attribute (so no onclick=, style=, javascript: URLs)
    # except a vetted href on links.
    return re.sub(r"<(/?)([a-zA-Z][a-zA-Z0-9]*)\b([^>]*)>", clean_tag, html)


def one_line(value):
    """Collapse to a single safe line (no newlines/control chars)."""
    return re.sub(r"[\x00-\x1f\x7f]+", " ", value).strip()


def slugify(title):
    s = title.lower()
    s = re.sub(r"[^a-z0-9\s-]", "", s)
    s = re.sub(r"\s+", "-", s).strip("-")
    return s[:60].rstrip("-")


# Same house-style patterns content_guard.py enforces (keep the two in sync).
# The draft is checked here first so the model can fix its own slips instead
# of the whole weekly run failing at the guard step.
DASH = re.compile(r"[\u2014\u2013]|&[mn]dash;|&#(8212|8211|x2014|x2013);", re.I)
TYPE_WORDS = re.compile(
    r"\b(Type\s+[1-9]|Types\s+[1-9]|Enneagram\s+types?|nine\s+types|"
    r"personality\s+types?)\b",
    re.I,
)
MAX_ATTEMPTS = 3


def parse_draft(raw):
    """Return (title, body_html), or raise ValueError with a reason."""
    # The model should return pure JSON per the style guide, but strip any
    # accidental code-fence wrapping defensively before parsing.
    cleaned = raw.strip()
    cleaned = re.sub(r"^```(json)?\s*", "", cleaned)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    try:
        parsed = json.loads(cleaned)
    except json.JSONDecodeError as e:
        raise ValueError(f"the response was not valid JSON ({e})") from e
    title = one_line(str(parsed.get("title", "")))[:200]
    body_html = sanitize_html(str(parsed.get("body_html", "")).strip())
    return title, body_html


def house_style_problems(title, body_html):
    text = title + "\n" + re.sub(r"<[^>]+>", " ", body_html)
    problems = []
    if DASH.search(text):
        problems.append(
            "It contains an em dash or en dash. Replace every one with a comma, "
            "colon, semicolon or parentheses."
        )
    hits = sorted({m.group(0) for m in TYPE_WORDS.finditer(text)})
    if hits:
        problems.append(
            "It uses " + ", ".join(f'"{h}"' for h in hits) + ". House style never "
            'says "type" for the Enneagram: use "Point" (e.g. "Point 4", "the '
            'nine Points"), and rephrase "personality type(s)" entirely (e.g. '
            '"personality", "Point", "pattern").'
        )
    return problems


def main():
    existing_posts = load_existing_posts()
    messages = [
        {"role": "user", "content": build_user_prompt(existing_posts, datetime.date.today())}
    ]

    title = body_html = ""
    for attempt in range(1, MAX_ATTEMPTS + 1):
        raw = call_claude(STYLE_GUIDE, messages)
        try:
            title, body_html = parse_draft(raw)
            problems = house_style_problems(title, body_html)
        except ValueError as e:
            problems = [f"Your reply could not be used: {e}."]
        if not problems:
            break
        print(f"Attempt {attempt}: draft broke house rules: {problems}", file=sys.stderr)
        if attempt == MAX_ATTEMPTS:
            print(
                f"ERROR: still breaking house rules after {MAX_ATTEMPTS} attempts. "
                "Refusing to write a file.",
                file=sys.stderr,
            )
            print(f"Last raw output was:\n{raw}", file=sys.stderr)
            sys.exit(1)
        messages += [
            {"role": "assistant", "content": raw},
            {
                "role": "user",
                "content": "That draft breaks the house style rules:\n- "
                + "\n- ".join(problems)
                + "\nRevise it. Keep everything else the same, change only what "
                "is needed, and reply with ONLY the corrected JSON object.",
            },
        ]

    if not title or len(body_html) < 400:
        print(
            "ERROR: draft failed basic validation (missing title or "
            "body too short). Refusing to write a file.",
            file=sys.stderr,
        )
        sys.exit(1)

    today = datetime.date.today()
    slug = slugify(title)
    if not slug:
        print("ERROR: could not derive a usable slug from the title.", file=sys.stderr)
        sys.exit(1)

    filename = f"{today.isoformat()}-{slug}.html"
    out_path = POSTS_DIR / filename

    front_matter = (
        "---\n"
        "layout: post\n"
        # json.dumps gives a correctly escaped double-quoted string, which is
        # also valid YAML. A raw f-string here broke the Jekyll build any time
        # the title contained a double quote.
        f"title: {json.dumps(title, ensure_ascii=False)}\n"
        'author: "The Ninth Moment"\n'
        "ai_drafted: true\n"
        "---\n\n"
    )
    out_path.write_text(front_matter + body_html + "\n", encoding="utf-8")

    print(f"Wrote draft: {out_path}")
    # Emit the title and filename for the workflow to use in the PR.
    gh_output = os.environ.get("GITHUB_OUTPUT")
    if gh_output:
        with open(gh_output, "a", encoding="utf-8") as f:
            f.write(f"post_title={one_line(title)}\n")
            f.write(f"post_filename={filename}\n")


if __name__ == "__main__":
    main()
