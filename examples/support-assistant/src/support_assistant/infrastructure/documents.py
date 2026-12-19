"""Load help-center documents from Markdown files."""

from pathlib import Path

from support_assistant.domain.models import Document


def load_markdown(directory: Path, tenant: str = "public") -> list[Document]:
    """One ``Document`` per ``*.md`` file; the first ``# heading`` is the title."""
    documents = []
    for path in sorted(directory.glob("*.md")):
        text = path.read_text(encoding="utf-8")
        first, _, rest = text.partition("\n")
        title = first.removeprefix("# ").strip() if first.startswith("# ") else path.stem
        body = rest if first.startswith("# ") else text
        documents.append(Document(path.stem, title, body.strip(), tenant))
    return documents
