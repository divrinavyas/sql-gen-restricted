"""
Utility function to check if a question is of type "per volume" using regex patterns.
"""
import re
from typing import Optional


def is_per_volume_question(question: str) -> bool:
    """
    Check if a question is of type "per volume" using regex patterns.

    This function checks for the following patterns (case-insensitive):
    - per<up to 3 whitespaces>volume
    - per<up to 3 whitespaces>vol
    - /<up to 2 whitespaces>volume
    - /<up to 2 whitespaces>vol
    - by<up to 3 whitespaces>volume
    - by<up to 3 whitespaces>vol

    Args:
        question (str): The user question to check

    Returns:
        bool: True if the question is of type "per volume", False otherwise
    """
    if not question or not isinstance(question, str):
        return False

    # Define regex patterns for per volume detection
    patterns = [
        r'\bper\s{0,3}volume\b',      # per<up to 3 spaces>volume
        r'\bper\s{0,3}vol\b',         # per<up to 3 spaces>vol
        r'/\s{0,2}volume\b',          # /<up to 2 spaces>volume
        r'/\s{0,2}vol\b',             # /<up to 2 spaces>vol
        r'\bby\s{0,3}volume\b',       # by<up to 3 spaces>volume
        r'\bby\s{0,3}vol\b'           # by<up to 3 spaces>vol
    ]

    # Combine all patterns with OR operator
    combined_pattern = '|'.join(patterns)

    # Search for any of the patterns (case-insensitive)
    match = re.search(combined_pattern, question.lower())

    return match is not None
