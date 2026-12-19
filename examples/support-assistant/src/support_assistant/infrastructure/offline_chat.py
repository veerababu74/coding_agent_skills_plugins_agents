"""A deterministic, offline ``ChatModel``: no API key, no network, no cost.

It answers by quoting the first sentence of the first document in the prompt,
with a citation. Use it for local demos, CI smoke tests and as the last link
of a fallback chain where an extractive answer beats an error page.
"""

import re

from support_assistant.application.prompts import NOT_IN_DOCUMENTS
from support_assistant.domain.models import ChatRequest, ChatResponse, Message, Role, StopReason

DOCUMENT = re.compile(r'<document index="(\d+)"[^>]*>\n(.*?)\n</document>', re.DOTALL)
SENTENCE = re.compile(r"(.+?[.!?])(\s|$)", re.DOTALL)


class ExtractiveChatModel:
    """Quotes the best-ranked document's opening sentence."""

    name = "offline-extractive"

    def complete(self, request: ChatRequest) -> ChatResponse:
        """Reply from the documents in the last user message."""
        prompt = request.messages[-1].text if request.messages else ""
        match = DOCUMENT.search(prompt)
        if match is None:
            text = NOT_IN_DOCUMENTS
        else:
            number, body = match.groups()
            sentence = SENTENCE.match(body.strip())
            text = f"{(sentence.group(1) if sentence else body).strip()} [{number}]"
        return ChatResponse(Message(Role.ASSISTANT, text), StopReason.END_TURN, self.name)
