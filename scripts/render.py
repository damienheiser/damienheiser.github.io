"""Render the GitHub directory and the original After Hours board as one page."""
import json
import re
from datetime import date
from hashlib import sha256
from html import escape
from pathlib import Path
from string import Template
from urllib.parse import urlsplit

from markdown_it import MarkdownIt

ROOT = Path(__file__).resolve().parents[1]
GROUPS = {
    "Personal": ("personal", "Personal projects"),
    "Augment Research Foundry": ("foundry", "Augment Research Foundry"),
    "Contributed fork": ("forks", "Contributed forks"),
    "Upstream contribution": ("upstream", "Upstream contributions"),
}


def github_url(value):
    parts = urlsplit(value)
    if parts.scheme != "https" or parts.netloc != "github.com":
        raise ValueError(f"Expected a public GitHub link, got {value!r}")
    return escape(value, quote=True)


def intro_html(markdown):
    # Keep the README's authored breaks. Its GitHub alignment wrapper has no
    # semantic content, and the site supplies its own responsive layout.
    lines = [line for line in markdown.splitlines()
             if not re.fullmatch(r'\s*(?:<div align="center">|</div>)\s*', line, re.I)]
    content = re.sub(r"<br\s*/?>[ \t]*\n?", "  \n", "\n".join(lines), flags=re.I)
    return MarkdownIt("commonmark", {"html": False}).enable("table").render(content)


def repository_html(repo):
    title = escape(repo["full_name"])
    metadata = [escape(repo["language"])] if repo["language"] else []
    if repo["archived"]:
        metadata.append("Archived")
    evidence = repo.get("evidence_url")
    if repo["category"] in {"Contributed fork", "Upstream contribution"} and evidence and evidence.rstrip("/") != repo["url"].rstrip("/"):
        metadata.append(f'<a href="{github_url(evidence)}">Contribution</a>')
    description = escape(repo["description"] or "")
    desc = f'<p class="repo-desc">{description}</p>' if description else ""
    detail = f'<p class="repo-meta">{" · ".join(metadata)}</p>' if metadata else ""
    return (f'<li class="repository"><div><a class="repo-name" href="{github_url(repo["url"])}">'
            f'{title}</a>{desc}</div>{detail}</li>')


def render(profile):
    projects = profile["projects"]
    categories = []
    sections = []
    if unknown := {repo["category"] for repo in projects} - GROUPS.keys():
        raise ValueError(f"Missing display labels for {sorted(unknown)}")
    for category, (slug, label) in GROUPS.items():
        entries = sorted((p for p in projects if p["category"] == category),
                         key=lambda p: p["full_name"].casefold())
        if not entries:
            continue
        categories.append(f'<a href="#{slug}">{label} <span>{len(entries)}</span></a>')
        rows = "\n".join(repository_html(repo) for repo in entries)
        sections.append(f'<section class="group" id="{slug}" aria-labelledby="{slug}-title">'
                        f'<h3 id="{slug}-title">{label} <span>{len(entries)}</span></h3>'
                        f'<ul class="repo-list">{rows}</ul></section>')
    template = Template((ROOT / "templates/index.html").read_text())
    return template.substitute(
        stylesheet_version=sha256((ROOT / "assets/site.css").read_bytes()).hexdigest()[:12],
        description="Damien Christian Heiser’s GitHub projects and open-source contributions.",
        rule="━──╴ · ─╶ " * 20, sparks="  ·    ·  " * 20,
        intro=intro_html(profile["intro_markdown"]), readme_url=github_url(profile["readme_url"]),
        count=len(projects), login=escape(profile["login"], quote=True),
        category_links="\n".join(categories), sections="\n".join(sections), year=date.today().year,
    )


if __name__ == "__main__":
    profile = json.loads((ROOT / "data/profile.json").read_text())
    (ROOT / "index.html").write_text(render(profile))
