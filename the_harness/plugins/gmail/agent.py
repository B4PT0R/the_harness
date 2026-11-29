from the_framework.agent import AgentExtension, Artifact, tool


class GmailExtension(AgentExtension):
    name = "gmail"
    description = "Search and read Gmail, or prepare a message for human confirmation."
    instructions_file = "instructions.md"

    async def _call(self, method, **payload):
        return await self.agent.bridge.call("gmail", method, payload, timeout_ms=55_000)

    @tool
    async def status(self):
        """Check local Gmail credential configuration without contacting Google."""
        return await self._call("status")

    @tool
    async def search(self, query: str = "in:inbox", limit: int = 10, page_token: str = ""):
        """Search Gmail with native operators and pagination, e.g. from:, subject:, quoted words, in:inbox, after:, before:. Date bounds also accept Unix seconds for exact timezone cutoffs."""
        return await self._call("search", query=query, limit=limit, page_token=page_token)

    @tool
    async def read(self, message_id: str):
        """Read one Gmail message by ID; returns bounded plain text and attachment names, without changing read state."""
        return await self._call("read", message_id=message_id)

    @tool
    async def prepare_send(self, to: list[str], subject: str, body: str):
        """Present the exact recipients, subject and plain-text body for human review. Does not send. Only the user may approve from the chat card."""
        result = await self._call("prepare", to=to, subject=subject, body=body)
        return result, Artifact(kind="gmail_approval", payload={"id": result["id"]})

    @tool
    async def approval_status(self, id: str):
        """Check whether a recent Gmail review was approved and sent, cancelled, or is still pending. Cannot change it."""
        return await self._call("approval_status", id=id)
