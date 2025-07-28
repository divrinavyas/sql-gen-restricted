import os
from datetime import datetime
from app.utils.logger import transaction_context, get_logger


def save_captured_prompt_with_usage(
    prompt: str,
    response_json: dict = None,
    usage_stats: dict = None,
    transaction_id: str = None,
) -> None:
    """
    Utility function to save a captured prompt with usage statistics.
    This should be called after receiving the LLM response.

    Args:
        prompt: The sanitized prompt to save
        response_json: Optional LLM response JSON containing usage statistics
        usage_stats: Optional usage statistics dict with keys: prompt_tokens, completion_tokens, total_tokens
        transaction_id: Optional transaction ID, will be fetched from context if not provided
    """
    is_local = os.getenv("IS_LOCAL", "False").lower() in ("true", "1", "yes")
    if not is_local:
        return

    # Extract usage stats and response content from response_json
    final_usage_stats = None
    response_content = None

    if response_json:
        usage = response_json.get("usage", {})
        if usage:
            final_usage_stats = {
                "prompt_tokens": usage.get("prompt_tokens", 0),
                "completion_tokens": usage.get("completion_tokens", 0),
                "total_tokens": usage.get("total_tokens", 0),
            }
        response_content = (
            response_json.get("choices", [{}])[0].get("message", {}).get("content", "")
        )
    elif usage_stats:
        final_usage_stats = usage_stats

    _save_prompt_to_file(prompt, response_content, transaction_id, final_usage_stats)


def save_captured_prompt(
    prompt: str, transaction_id: str = None, usage_stats: dict = None
) -> None:
    """
    Utility function to manually save a captured prompt.

    Args:
        prompt: The sanitized prompt to save
        transaction_id: Optional transaction ID, will be fetched from context if not provided
        usage_stats: Optional usage statistics dict with keys: prompt_tokens, completion_tokens, total_tokens
    """
    _save_prompt_to_file(prompt, None, transaction_id, usage_stats)


def save_captured_prompt_with_response(
    prompt: str,
    response_content: str = None,
    transaction_id: str = None,
    usage_stats: dict = None,
) -> None:
    """
    Utility function to manually save a captured prompt with response content.

    Args:
        prompt: The sanitized prompt to save
        response_content: The LLM response content to save
        transaction_id: Optional transaction ID, will be fetched from context if not provided
        usage_stats: Optional usage statistics dict with keys: prompt_tokens, completion_tokens, total_tokens
    """
    _save_prompt_to_file(prompt, response_content, transaction_id, usage_stats)


def _save_prompt_to_file(
    prompt: str,
    response_content: str = None,
    transaction_id: str = None,
    usage_stats: dict = None,
) -> None:
    """
    Internal function to save prompt and optional response to markdown file.
    Handles both async and sync execution automatically.
    """
    logger = get_logger()

    if not transaction_id:
        try:
            transaction_id = transaction_context.get()
        except LookupError:
            transaction_id = f"unknown_{int(datetime.now().timestamp())}"
            logger.warning(
                f"Transaction ID not found in context, using fallback: {transaction_id}"
            )

    try:
        import asyncio

        # Try async execution first
        if asyncio.get_event_loop().is_running():
            asyncio.create_task(
                _save_prompt_async(
                    prompt, response_content, transaction_id, logger, usage_stats
                )
            )
        else:
            asyncio.run(
                _save_prompt_async(
                    prompt, response_content, transaction_id, logger, usage_stats
                )
            )
    except Exception as e:
        logger.error(f"Error in async save, falling back to sync: {e}")
        _save_prompt_sync(prompt, response_content, transaction_id, logger, usage_stats)


def _format_usage_stats(usage_stats: dict) -> str:
    """Format usage statistics for markdown display."""
    if not usage_stats:
        return ""

    prompt_tokens = usage_stats.get("prompt_tokens", 0)
    completion_tokens = usage_stats.get("completion_tokens", 0)
    total_tokens = usage_stats.get("total_tokens", 0)

    return f"""
**Usage Statistics:**
- Prompt Tokens: {prompt_tokens}
- Completion Tokens: {completion_tokens}  
- Total Tokens: {total_tokens}
"""


def _create_prompt_entry(
    prompt_number: int,
    timestamp: str,
    prompt: str,
    usage_stats: dict = None,
    response_content: str = None,
) -> str:
    """Create a formatted prompt entry for markdown."""
    usage_info = _format_usage_stats(usage_stats)

    # Create nested collapsible section for response if it exists
    response_section = ""
    if response_content:
        response_section = f"""

<details>
<summary><strong>Response</strong></summary>

{response_content}

</details>"""

    return f"""

---

<details>
<summary><strong>Prompt #{prompt_number}</strong> - {timestamp}</summary>

**Timestamp:** {timestamp}{usage_info}

<details>
<summary><strong>Prompt Content</strong></summary>

{prompt}

</details>{response_section}

</details>
"""


def _create_initial_markdown(
    transaction_id: str,
    timestamp: str,
    prompt: str,
    usage_stats: dict = None,
    response_content: str = None,
) -> str:
    """Create initial markdown content for new file."""
    usage_info = _format_usage_stats(usage_stats)

    prompt_tokens = usage_stats.get("prompt_tokens", 0) if usage_stats else 0
    completion_tokens = usage_stats.get("completion_tokens", 0) if usage_stats else 0
    total_tokens = usage_stats.get("total_tokens", 0) if usage_stats else 0

    # Create nested collapsible section for response if it exists
    response_section = ""
    if response_content:
        response_section = f"""

<details>
<summary><strong>Response</strong></summary>

{response_content}

</details>"""

    return f"""# Captured Prompts

**Transaction ID:** {transaction_id}  
**Created:** {timestamp}

---

## Summary

**Total Prompts:** 1  
**Total Prompt Tokens:** {prompt_tokens}  
**Total Completion Tokens:** {completion_tokens}  
**Total Tokens:** {total_tokens}

---

<details>
<summary><strong>Prompt #1</strong> - {timestamp}</summary>

**Timestamp:** {timestamp}{usage_info}

<details>
<summary><strong>Prompt Content</strong></summary>

{prompt}

</details>{response_section}

</details>

---
"""


def _get_next_prompt_number(filepath: str) -> int:
    """Get the next prompt number by counting existing prompts in the file."""
    try:
        with open(filepath, "r", encoding="utf-8") as f:
            content = f.read()
            import re

            matches = re.findall(r"<strong>Prompt #(\d+)</strong>", content)
            if matches:
                return max(int(match) for match in matches) + 1
            return 2
    except Exception:
        return 2


def _update_summary_section(
    filepath: str,
    new_prompt_tokens: int,
    new_completion_tokens: int,
    new_total_tokens: int,
) -> None:
    """Update the summary section in the markdown file with new token counts."""
    try:
        with open(filepath, "r", encoding="utf-8") as f:
            content = f.read()

        import re

        # Extract current totals
        prompt_match = re.search(r"\*\*Total Prompt Tokens:\*\* (\d+)", content)
        completion_match = re.search(r"\*\*Total Completion Tokens:\*\* (\d+)", content)
        total_match = re.search(r"\*\*Total Tokens:\*\* (\d+)", content)
        prompts_match = re.search(r"\*\*Total Prompts:\*\* (\d+)", content)

        # Calculate new totals
        current_prompt_tokens = int(prompt_match.group(1)) if prompt_match else 0
        current_completion_tokens = (
            int(completion_match.group(1)) if completion_match else 0
        )
        current_total_tokens = int(total_match.group(1)) if total_match else 0
        current_prompts = int(prompts_match.group(1)) if prompts_match else 0

        updated_prompt_tokens = current_prompt_tokens + new_prompt_tokens
        updated_completion_tokens = current_completion_tokens + new_completion_tokens
        updated_total_tokens = current_total_tokens + new_total_tokens
        updated_prompts = current_prompts + 1

        # Replace the summary section
        new_summary = f"""## Summary

**Total Prompts:** {updated_prompts}  
**Total Prompt Tokens:** {updated_prompt_tokens}  
**Total Completion Tokens:** {updated_completion_tokens}  
**Total Tokens:** {updated_total_tokens}

---"""

        # More precise regex to match only the summary section
        updated_content = re.sub(
            r"## Summary\s*\n\n\*\*Total Prompts:\*\* \d+\s*\n\*\*Total Prompt Tokens:\*\* \d+\s*\n\*\*Total Completion Tokens:\*\* \d+\s*\n\*\*Total Tokens:\*\* \d+\s*\n\n---",
            new_summary,
            content,
            flags=re.MULTILINE,
        )

        with open(filepath, "w", encoding="utf-8") as f:
            f.write(updated_content)

    except Exception:
        pass  # If updating fails, continue without crashing


def _save_prompt_sync(
    prompt: str,
    response_content: str = None,
    transaction_id: str = None,
    logger=None,
    usage_stats: dict = None,
) -> None:
    """Synchronous version of prompt saving."""
    try:
        # Setup file paths
        prompts_dir = os.path.join(os.getcwd(), "captured_prompts")
        os.makedirs(prompts_dir, exist_ok=True)

        filename = f"{transaction_id}.md"
        filepath = os.path.join(prompts_dir, filename)
        file_exists = os.path.exists(filepath)
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        logger.info(f"Saving prompt to markdown file: {filepath}")

        # Extract token counts
        prompt_tokens = usage_stats.get("prompt_tokens", 0) if usage_stats else 0
        completion_tokens = (
            usage_stats.get("completion_tokens", 0) if usage_stats else 0
        )
        total_tokens = usage_stats.get("total_tokens", 0) if usage_stats else 0

        if file_exists:
            # Append to existing file
            prompt_number = _get_next_prompt_number(filepath)
            append_content = _create_prompt_entry(
                prompt_number, timestamp, prompt, usage_stats, response_content
            )

            with open(filepath, "a", encoding="utf-8") as f:
                f.write(append_content)

            _update_summary_section(
                filepath, prompt_tokens, completion_tokens, total_tokens
            )

            action = "with response " if response_content else ""
            logger.info(
                f"Prompt #{prompt_number} {action}appended to existing file: {filepath}"
            )
        else:
            # Create new file
            markdown_content = _create_initial_markdown(
                transaction_id, timestamp, prompt, usage_stats, response_content
            )

            with open(filepath, "w", encoding="utf-8") as f:
                f.write(markdown_content)

            action = "with response " if response_content else ""
            logger.info(f"New prompt file {action}created: {filepath}")

    except Exception as e:
        logger.error(f"Failed to save prompt to markdown file: {e}")


async def _save_prompt_async(
    prompt: str,
    response_content: str = None,
    transaction_id: str = None,
    logger=None,
    usage_stats: dict = None,
) -> None:
    """Async version of prompt saving - delegates to sync version for file I/O."""
    _save_prompt_sync(prompt, response_content, transaction_id, logger, usage_stats)
