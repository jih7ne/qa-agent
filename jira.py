"""Connects the agent to Jira. No AI here.

python jira.py pull  US-03   reads the story from Jira and saves it as US-03.md
python jira.py story US-03   creates the story in Jira from US-03.md
python jira.py bugs  US-03   creates a Jira bug for each bug report you confirmed

The address, email and token are read from the .env file (see .env.example).
"""
import json
import re
import sys
from pathlib import Path

import httpx

ACTIONS = ("pull", "story", "bugs")


# ---------- settings ----------


def read(path: Path) -> str:
    if not path.exists():
        raise SystemExit(f"Missing file: {path}")
    return path.read_text(encoding="utf-8-sig")


def read_env() -> dict:
    """Read the secrets from .env, one NAME=value per line."""
    values = {}
    for line in read(Path(".env")).splitlines():
        name, sign, value = line.partition("=")
        if sign and not line.lstrip().startswith("#"):
            values[name.strip()] = value.strip().strip("\"'")
    missing = [name for name in ("JIRA_URL", "JIRA_EMAIL", "JIRA_TOKEN") if not values.get(name)]
    if missing:
        raise SystemExit(f"Missing in .env: {', '.join(missing)}")
    if not values["JIRA_URL"].startswith("https://"):
        raise SystemExit("JIRA_URL must start with https://")
    return values


def yes(question: str) -> bool:
    reply = input(question + " (y/n) ").strip().lower()
    while reply not in ("y", "yes", "n", "no"):
        reply = input("Please type y or n: ").strip().lower()
    return reply in ("y", "yes")


# ---------- Jira's text format (ADF) <-> Markdown ----------


def text_to_adf(text: str) -> list[dict]:
    """Turn a line into ADF text, keeping `code` parts."""
    parts = []
    for part in re.split(r"(`[^`]+`)", text):
        if part.startswith("`") and part.endswith("`") and len(part) > 2:
            parts.append({"type": "text", "text": part[1:-1], "marks": [{"type": "code"}]})
        elif part:
            parts.append({"type": "text", "text": part})
    return parts


def markdown_to_adf(markdown: str) -> dict:
    content = []
    for line in markdown.splitlines():
        line = line.strip()
        heading = re.match(r"(#{1,6}) (.+)", line)
        bullet = re.match(r"[-*] (.+)", line)
        number = re.match(r"\d+\. (.+)", line)
        if heading:
            content.append(
                {"type": "heading", "attrs": {"level": len(heading[1])}, "content": text_to_adf(heading[2])}
            )
        elif bullet or number:
            kind = "bulletList" if bullet else "orderedList"
            if not content or content[-1]["type"] != kind:
                content.append({"type": kind, "content": []})
            paragraph = {"type": "paragraph", "content": text_to_adf((bullet or number)[1])}
            content[-1]["content"].append({"type": "listItem", "content": [paragraph]})
        elif line:
            content.append({"type": "paragraph", "content": text_to_adf(line)})
    return {"type": "doc", "version": 1, "content": content}


def inline_text(node: dict) -> str:
    if node["type"] == "text":
        is_code = any(mark["type"] == "code" for mark in node.get("marks", []))
        return f"`{node['text']}`" if is_code else node["text"]
    if node["type"] == "hardBreak":
        return "\n"
    if "content" in node:
        return "".join(inline_text(child) for child in node["content"])
    attrs = node.get("attrs", {})
    return attrs.get("text") or attrs.get("url") or ""


def adf_to_markdown(document: dict | None) -> str:
    blocks = []
    for node in (document or {}).get("content", []):
        if node["type"] == "heading":
            blocks.append("#" * node["attrs"]["level"] + " " + inline_text(node))
        elif node["type"] in ("bulletList", "orderedList"):
            items = []
            for number, item in enumerate(node["content"], 1):
                sign = "-" if node["type"] == "bulletList" else f"{number}."
                items.append(f"{sign} " + " ".join(inline_text(child) for child in item["content"]))
            blocks.append("\n".join(items))
        else:
            blocks.append(inline_text(node))
    return "\n\n".join(block for block in blocks if block.strip())


# ---------- talking to Jira ----------


class Jira:
    def __init__(self, env: dict, project_key: str):
        self.url = env["JIRA_URL"].rstrip("/")
        self.project_key = project_key
        self.client = httpx.Client(
            base_url=f"{self.url}/rest/api/3/", auth=(env["JIRA_EMAIL"], env["JIRA_TOKEN"]), timeout=30
        )

    def send(self, path: str, body: dict) -> dict:
        try:
            response = self.client.post(path, json=body)
        except httpx.HTTPError as error:
            raise SystemExit(f"Could not reach Jira: {error}")
        if response.status_code in (401, 403):
            raise SystemExit("Jira refused the connection. Check the email, the token and your access.")
        if response.is_error:
            raise SystemExit(f"Jira answered {response.status_code}: {response.text[:500]}")
        return response.json() if response.content else {}

    def find_story(self, story_id: str) -> dict | None:
        """Find the ticket whose title starts with 'US-03:'."""
        body = {
            "jql": f'project = "{self.project_key}" ORDER BY created ASC',
            "fields": ["summary", "description"],
            "maxResults": 100,
        }
        while True:
            page = self.send("search/jql", body)
            for issue in page.get("issues", []):
                if issue["fields"]["summary"].upper().startswith(f"{story_id}:"):
                    return issue
            if not page.get("nextPageToken"):
                return None
            body["nextPageToken"] = page["nextPageToken"]

    def create(self, kind: str, title: str, markdown: str) -> str:
        fields = {
            "project": {"key": self.project_key},
            "issuetype": {"name": kind},
            "summary": title[:255],
            "description": markdown_to_adf(markdown),
        }
        return self.send("issue", {"fields": fields})["key"]

    def link(self, first: str, second: str) -> None:
        body = {"type": {"name": "Relates"}, "inwardIssue": {"key": first}, "outwardIssue": {"key": second}}
        self.send("issueLink", body)

    def address(self, key: str) -> str:
        return f"{self.url}/browse/{key}"


# ---------- the three actions ----------


def split_title(markdown: str) -> tuple[str, str]:
    """Separate the '# title' line from the rest."""
    first, _, rest = markdown.strip().partition("\n")
    return first.lstrip("# ").strip(), rest.strip()


def pull(jira: Jira, story_id: str, file: Path) -> None:
    issue = jira.find_story(story_id)
    if issue is None:
        raise SystemExit(f"No Jira ticket has a title starting with '{story_id}:'")
    fields = issue["fields"]
    text = f"# {fields['summary'].strip()}\n\n{adf_to_markdown(fields.get('description'))}\n"
    if not re.search(r"^- AC\d+: ", text, re.MULTILINE):
        raise SystemExit(f"{issue['key']} has no acceptance criteria. Write them as a list: AC1: ..., AC2: ...")
    if file.exists():
        if read(file).strip() == text.strip():
            print(f"{file} is already the same as {issue['key']}")
            return
        print(f"\n{issue['key']} says:\n\n{text}")
        if not yes(f"This is different from {file}. Replace the file?"):
            print("Kept your file.")
            return
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(text, encoding="utf-8")
    print(f"{issue['key']} saved to {file}")


def create_story(jira: Jira, story_id: str, file: Path) -> None:
    title, body = split_title(read(file))
    issue = jira.find_story(story_id)
    if issue:
        print(f"Already in Jira: {jira.address(issue['key'])}")
        return
    print(f"\n{title}\n\n{body}\n")
    if yes("Create this story in Jira?"):
        print("Created:", jira.address(jira.create("Story", title, body)))


def create_bugs(jira: Jira, story_id: str, folder: Path) -> None:
    waiting = []
    for file in sorted(folder.glob(f"BUG-{story_id}-*.md")):
        text = read(file)
        confirmed = re.search(r"^([-*]) Status: confirmed.*$", text, re.MULTILINE)
        if confirmed and not re.search(r"^[-*] Jira: ", text, re.MULTILINE):
            waiting.append((file, text, confirmed))
    if not waiting:
        print("No confirmed bug is waiting to be created in Jira.")
        return

    story = jira.find_story(story_id)
    for file, text, confirmed in waiting:
        title, body = split_title(text)
        print(f"\n{title}\n\n{body}\n")
        if not yes("Create this bug in Jira?"):
            continue
        key = jira.create("Bug", title, body)
        # save the ticket number at once, so the same bug is never created twice
        text = text.replace(confirmed[0], f"{confirmed[0]}\n{confirmed[1]} Jira: {key}", 1)
        file.write_text(text, encoding="utf-8")
        print("Created:", jira.address(key))
        if story:
            jira.link(key, story["key"])
            print(f"Linked to {story['key']}")
        else:
            print(f"Not linked: no Jira ticket has a title starting with '{story_id}:'")


def main():
    if len(sys.argv) < 3 or sys.argv[1] not in ACTIONS:
        raise SystemExit(__doc__)
    action, story_id = sys.argv[1], sys.argv[2].upper()
    folder = Path("projects") / (sys.argv[3] if len(sys.argv) > 3 else "parcel")
    project_key = json.loads(read(folder / "project.json")).get("jira_project")
    if not project_key:
        raise SystemExit(f'Add "jira_project": "PT" to {folder / "project.json"}')

    jira = Jira(read_env(), project_key)
    story_file = folder / "stories" / f"{story_id}.md"
    if action == "pull":
        pull(jira, story_id, story_file)
    elif action == "story":
        create_story(jira, story_id, story_file)
    else:
        create_bugs(jira, story_id, folder / "bug_reports")


if __name__ == "__main__":
    main()
