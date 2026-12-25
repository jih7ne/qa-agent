from claude_agent_sdk import ClaudeAgentOptions, ResultMessage, query


async def ask(system: str, prompt: str, schema: dict, server=None, tool_names=()) -> dict:
    """Send one request to Claude and get back JSON that follows the schema.

    With a server, Claude can also call the tools listed in tool_names.
    """
    options = ClaudeAgentOptions(
        tools=[],  # no built-in tools: no file or shell access
        mcp_servers={"qa": server} if server else {},
        allowed_tools=[f"mcp__qa__{name}" for name in tool_names],
        system_prompt=system,
        output_format={"type": "json_schema", "schema": schema},
        max_turns=30,
    )
    result = None
    async for message in query(prompt=prompt, options=options):
        if isinstance(message, ResultMessage):
            result = message
    if result is None or not result.structured_output:
        raise SystemExit(f"No answer returned: {result}")
    return result.structured_output
