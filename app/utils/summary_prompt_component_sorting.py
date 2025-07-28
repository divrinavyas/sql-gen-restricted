def sort_narrative_summary_by_group_index(narrative_summary_group_prompt):
    """
    Sort narrative summary group prompt by group index.
    Each prompt starts with 'Group {idx}:' where idx is a number.
    """
    try:
        # Split by the separator and filter out empty strings
        prompts = [prompt.strip() for prompt in narrative_summary_group_prompt if prompt.strip()]

        # Extract group index and sort
        def get_group_index(prompt):
            try:
                # Find "Group " and extract the number after it
                start = prompt.find("Group ") + 6
                end = prompt.find(":", start)
                if start > 5 and end > start:  # Valid indices found
                    return int(prompt[start:end])
                return float('inf')  # Put items without valid group number at the end
            except (ValueError, AttributeError):
                return float('inf')

        # Sort by group index
        sorted_prompts = sorted(prompts, key=get_group_index)
        return sorted_prompts

    except Exception:
        # If any error occurs, return original order
        return narrative_summary_group_prompt