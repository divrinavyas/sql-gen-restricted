"""
Text Scaling Service for intelligent scaling of numeric values in text content.

This service provides smart scaling that:
- Preserves time-based values (years, quarters, months, dates)
- Applies appropriate scaling to financial and large numeric values
- Maintains context and formatting
- Provides detailed metadata about scaling operations
"""

import re
from typing import Any, Dict, List, Tuple

from app.utils.logger import get_logger
from app.utils.scaling import Scale, format_large_number, get_scale_from_glossary


class TextScalingService:
    """Service for intelligent scaling of text-based content in SummaryResponse.answer"""

    def __init__(self):
        self.logger = get_logger()

        # Pattern to identify UUID values that should NOT be scaled
        # self.uuid_pattern = [
        #     r"\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b",  # UUIDs
        # ]
        # Patterns to identify UUID and time-based values that should NOT be scaled
        self.time_uuid_patterns = [
            r"\b(19|20)\d{2}\b",  # Years (1900-2099)
            r"\b(Q[1-4]|Quarter\s*[1-4])\b",  # Quarters
            r"\b(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\b",  # Months (short)
            r"\b(January|February|March|April|May|June|July|August|September|October|November|December)\b",  # Months (full)
            r"\b(Month\s*\d{1,2})\b",  # Month numbers
            r"\b\d{1,2}/\d{1,2}/\d{2,4}\b",  # Date formats (MM/DD/YYYY)
            r"\b\d{4}-\d{2}-\d{2}\b",  # ISO date format (YYYY-MM-DD)
            r"\b\d{1,2}-\d{1,2}-\d{2,4}\b",  # Date formats (DD-MM-YYYY)
            r"\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b",  # UUIDs
        ]

        # Patterns for currency and financial values that SHOULD be scaled
        self.financial_patterns = [
            r"\$\s*\d{1,3}(?:,\d{3})+(?:\.\d+)?",  # Currency with commas ($1,500,000)
            r"\$\s*\d+(?:\.\d+)?(?:\s*(?:million|billion|thousand|M|B|K))?",  # Currency with scale words
            r"\b\d{1,3}(?:,\d{3})+(?:\.\d+)?\s*(?:dollars?|USD|\$)",  # Numbers with currency words
            r"\b\d+(?:\.\d+)?\s*(?:million|billion|thousand)\b",  # Numbers with scale words
        ]

        # General number patterns (more conservative - only large numbers)
        # self.number_patterns = [
        #     r"\b\d{4,}(?:,\d{3})*(?:\.\d+)?\b",  # Large numbers (4+ digits) with optional commas
        # ]
        # self.number_patterns = [
        #     r"\b\d+(?:\.\d+)?[eE][+-]?\d+\b",  # Scientific notation (e.g., 1.23e+09)
        #     r"\b\d{4,}(?:,\d{3})*(?:\.\d+)?",  # 4+ digits before decimal
        #     r"\b\d+\.\d{4,}\b",  # 1+ digit before, 4+ after decimal
        #     r"\b\d{1,3}\.\d{4,}\b",  # 1-3 digits before, 4+ after decimal
        # ]
        self.number_patterns = [
            r"\b\d+(?:\.\d+)?[eE][+-]?\d+\b",  # Scientific notation
            r"(?<![.\d])\b\d{4,}(?:,\d{3})*(?:\.\d+)?(?![.\d])",  # Large numbers not part of decimals
            r"(?<![.\d])\b\d+\.\d{4,}\b(?![.\d])",  # Decimal numbers with many places
            r"(?<![.\d])\b\d{1,3}\.\d{4,}\b(?![.\d])",  # Small numbers with many decimal places
        ]

    def scale_answer_text(self, answer_text: str, glossary: List[Dict[str, Any]]) -> Tuple[str, Dict[str, Any]]:
        """
        Apply intelligent scaling to numeric values in answer text.
        Returns: (scaled_text, scaling_metadata)
        """
        if not answer_text:
            return answer_text, {}

        scale = get_scale_from_glossary(glossary)
        # Use auto-scaling if no specific scale is defined in glossary
        use_auto_scaling = scale is None or scale == Scale.NONE

        scaling_metadata = {
            "primary_scale": scale.value if scale else "Auto",
            "scaled_values_count": 0,
            "preserved_time_uuid_values": [],
            "scaled_financial_values": [],
            "auto_detected_scales": [],
        }

        scaled_text = answer_text

        # First, identify and protect time-based values
        time_matches = []
        for pattern in self.time_uuid_patterns:
            matches = re.finditer(pattern, scaled_text, re.IGNORECASE)
            for match in matches:
                time_matches.append((match.start(), match.end(), match.group()))
                scaling_metadata["preserved_time_uuid_values"].append(match.group())

        # Sort time matches by position (reverse order for safe replacement)
        time_matches.sort(key=lambda x: x[0], reverse=True)

        # Process financial values with high priority
        scaled_text = self._scale_financial_values(scaled_text, scale, use_auto_scaling, scaling_metadata, time_matches)

        # Process general large numbers (excluding protected time values)
        scaled_text = self._scale_general_numbers(scaled_text, scale, use_auto_scaling, scaling_metadata, time_matches)

        # Handle markdown tables separately
        scaled_text = self._scale_markdown_tables(scaled_text, scale, use_auto_scaling, scaling_metadata)

        return scaled_text, scaling_metadata

    def _is_protected_value(self, start: int, end: int, time_matches: List[Tuple[int, int, str]]) -> bool:
        """Check if a number position overlaps with protected time values"""
        for t_start, t_end, _ in time_matches:
            if not (end <= t_start or start >= t_end):  # Overlapping ranges
                return True
        return False

    def _scale_financial_values(self, text: str, scale: Scale, use_auto_scaling: bool, metadata: Dict, time_matches: List) -> str:
        """Scale financial values while preserving time-based numbers"""

        def replace_financial(match):
            start, end = match.span()
            if self._is_protected_value(start, end, time_matches):
                return match.group(0)  # Don't scale protected values

            try:
                # Extract the numeric part
                value_text = match.group(0)
                # Remove currency symbols and scale words
                clean_value = re.sub(r"[\$,]|(?:million|billion|thousand|M|B|K|dollars?|USD)", "", value_text, flags=re.IGNORECASE)
                clean_value = clean_value.strip()

                if clean_value and clean_value.replace(".", "").isdigit():
                    num_value = float(clean_value)

                    # Apply scale multiplier if original had scale words
                    if re.search(r"\b(?:million|M)\b", value_text, re.IGNORECASE):
                        num_value *= 1_000_000
                    elif re.search(r"\b(?:billion|B)\b", value_text, re.IGNORECASE):
                        num_value *= 1_000_000_000
                    elif re.search(r"\b(?:thousand|K)\b", value_text, re.IGNORECASE):
                        num_value *= 1_000

                    # Only scale if the number is large enough
                    if num_value >= 1000:
                        # Use auto-scaling (Scale.NONE) if no specific scale defined
                        scale_to_use = Scale.NONE if use_auto_scaling else scale
                        formatted = format_large_number(num_value, scale_to_use)

                        # Preserve currency context
                        if "$" in value_text or "dollar" in value_text.lower():
                            result = f"${formatted}"
                        else:
                            result = formatted
                        metadata["scaled_values_count"] += 1
                        metadata["scaled_financial_values"].append({"original": value_text, "scaled": result, "value": num_value})
                        return result
                    else:
                        metadata["scaled_values_count"] += 1
                        return f"{num_value:.2f}"
            except (ValueError, AttributeError) as e:
                self.logger.debug(f"Could not scale financial value '{match.group(0)}': {e}")

            return match.group(0)  # Return original if scaling fails

        for pattern in self.financial_patterns:
            text = re.sub(pattern, replace_financial, text)

        return text

    def _scale_general_numbers(self, text: str, scale: Scale, use_auto_scaling: bool, metadata: Dict, time_matches: List) -> str:
        """Scale general large numbers while preserving time-based numbers"""

        def replace_number(match):
            start, end = match.span()
            if self._is_protected_value(start, end, time_matches):
                return match.group(0)  # Don't scale protected values

            num_str = match.group(0).replace(",", "")
            try:
                num_value = float(num_str)
                # Check if this looks like a percentage/ratio (0-100 range with many decimals)
                if 0 <= num_value <= 100 and len(num_str.split(".")[-1]) >= 4:
                    return f"{num_value:.2f}"
                elif num_value >= 1000:
                    scale_to_use = Scale.NONE if use_auto_scaling else scale
                    formatted = format_large_number(num_value, scale_to_use)
                    metadata["scaled_values_count"] += 1
                    metadata["auto_detected_scales"].append({"original": num_str, "scaled": formatted, "value": num_value})
                    return formatted
                else:
                    # For small numbers, just format to 2 decimals (no commas, no scaling)
                    metadata["scaled_values_count"] += 1
                    return f"{num_value:.2f}"
            except Exception as e:
                self.logger.debug(f"Could not scale number '{match.group(0)}': {e}")
                return match.group(0)  # Return original if scaling fails

        for pattern in self.number_patterns:
            text = re.sub(pattern, replace_number, text)
            print("Text scaled.", text)
        return text

    # def _scale_markdown_tables(self, text: str, scale: Scale, use_auto_scaling: bool, metadata: Dict) -> str:
    #     """Scale numbers within markdown tables, preserving time columns"""
    #     table_pattern = r"(\|.*?\|(?:\n\|.*?\|)*)"

    #     def scale_table(match):
    #         table_text = match.group(1)
    #         lines = table_text.split("\n")
    #         scaled_lines = []

    #         # Identify time-related columns by header analysis
    #         time_columns = set()

    #         for i, line in enumerate(lines):
    #             if "|" in line and "---" not in line:  # Header line (not separator)
    #                 cells = line.split("|")
    #                 headers = [h.strip().lower() for h in cells[1:-1]]  # Remove empty first/last cells

    #                 # Identify time-related columns
    #                 for idx, header in enumerate(headers):
    #                     if any(time_word in header for time_word in ["year", "quarter", "month", "date", "period", "q1", "q2", "q3", "q4"]):
    #                         time_columns.add(idx)
    #                 break

    #         for line in lines:
    #             if "|" in line and "---" not in line:  # Data line
    #                 cells = line.split("|")
    #                 scaled_cells = []

    #                 for idx, cell in enumerate(cells):
    #                     cell = cell.strip()

    #                     # Don't scale if this is a time column (adjust for first/last empty cells)
    #                     content_cell_index = idx - 1  # Adjust for empty first cell
    #                     if content_cell_index in time_columns and 0 <= content_cell_index < len(cells) - 2:
    #                         scaled_cells.append(cell)
    #                         continue

    #                     # Also check if cell content itself is a time value
    #                     is_time_value = any(re.search(pattern, cell) for pattern in self.time_uuid_patterns)
    #                     if is_time_value:
    #                         scaled_cells.append(cell)
    #                         continue

    #                     try:
    #                         # Try to parse and scale numeric cells
    #                         if cell and cell.replace(",", "").replace(".", "").replace("$", "").isdigit():
    #                             num_str = cell.replace(",", "").replace("$", "")
    #                             num_value = float(num_str)

    #                             # if 0 <= num_value <= 100 and len(num_str.split(".")[-1]) >= 4:
    #                             #     return f"{num_value:.2f}"

    #                             if num_value >= 1000:
    #                                 # Use auto-scaling (Scale.NONE) if no specific scale defined, otherwise use glossary scale
    #                                 scale_to_use = Scale.NONE if use_auto_scaling else scale
    #                                 formatted = format_large_number(num_value, scale_to_use)
    #                                 if "$" in cell:
    #                                     cell = f"${formatted}"
    #                                 else:
    #                                     cell = formatted
    #                                 metadata["scaled_values_count"] += 1
    #                             else:
    #                                 metadata["scaled_values_count"] += 1
    #                                 return f"{num_value:.2f}"
    #                     except (ValueError, AttributeError):
    #                         pass
    #                     scaled_cells.append(cell)

    #                 scaled_lines.append("|".join(scaled_cells))
    #             else:
    #                 scaled_lines.append(line)

    #         return "\n".join(scaled_lines)

    #     return re.sub(table_pattern, scale_table, text, flags=re.MULTILINE)

    def _scale_markdown_tables(self, text: str, scale: Scale, use_auto_scaling: bool, metadata: Dict) -> str:
        """Scale numbers within markdown tables, preserving time columns"""
        table_pattern = r"(\|.*?\|(?:\n\|.*?\|)*)"

        def scale_table(match):
            table_text = match.group(1)
            lines = table_text.split("\n")
            scaled_lines = []

            # Identify time-related columns by header analysis
            time_columns = set()

            for i, line in enumerate(lines):
                if "|" in line and "---" not in line:  # Header line (not separator)
                    cells = line.split("|")
                    headers = [h.strip().lower() for h in cells[1:-1]]  # Remove empty first/last cells

                    # Identify time-related columns
                    for idx, header in enumerate(headers):
                        if any(time_word in header for time_word in ["year", "quarter", "month", "date", "period", "q1", "q2", "q3", "q4"]):
                            time_columns.add(idx)
                    break

            for line in lines:
                if "|" in line and "---" not in line:  # Data line
                    cells = line.split("|")
                    scaled_cells = []

                    for idx, cell in enumerate(cells):
                        cell = cell.strip()

                        # Don't scale if this is a time column (adjust for first/last empty cells)
                        content_cell_index = idx - 1  # Adjust for empty first cell
                        if content_cell_index in time_columns and 0 <= content_cell_index < len(cells) - 2:
                            scaled_cells.append(cell)
                            continue

                        # Also check if cell content itself is a time value
                        is_time_value = any(re.search(pattern, cell) for pattern in self.time_uuid_patterns)
                        if is_time_value:
                            scaled_cells.append(cell)
                            continue

                        # Skip cells with "inf" or non-numeric content
                        if cell.lower() == "inf" or not cell:
                            scaled_cells.append(cell)
                            continue

                        try:
                            # Clean and validate numeric content
                            has_currency = "$" in cell
                            num_str = cell.replace(",", "").replace("$", "").strip()

                            # Use float() to properly parse decimal numbers
                            num_value = float(num_str)

                            # Check if this looks like a percentage/ratio (0-100 range with many decimals)
                            if 0 <= num_value <= 100 and len(num_str.split(".")[-1]) >= 4:
                                scaled_cells.append(f"{num_value:.2f}")
                                continue

                            if num_value >= 1000:
                                # Use auto-scaling (Scale.NONE) if no specific scale defined, otherwise use glossary scale
                                scale_to_use = Scale.NONE if use_auto_scaling else scale
                                formatted = format_large_number(num_value, scale_to_use)
                                if has_currency:
                                    cell = f"${formatted}"
                                else:
                                    cell = formatted
                                metadata["scaled_values_count"] += 1
                            else:
                                # For small numbers, format to 2 decimals
                                cell = f"{num_value:.2f}"
                                metadata["scaled_values_count"] += 1

                        except (ValueError, AttributeError):
                            # If parsing fails, keep original cell content
                            pass

                        scaled_cells.append(cell)

                    scaled_lines.append("|".join(scaled_cells))
                else:
                    scaled_lines.append(line)

            return "\n".join(scaled_lines)

        return re.sub(table_pattern, scale_table, text, flags=re.MULTILINE)


if __name__ == "__main__":
    # Example usage
    text = """##### Calculations
        Suggested Expression(s):
        - (df1['Total_AMT'] / df2['Net_Revenue']) * 100
        Calculation Result(s):
        - EMEA HQ: inf
        - KBS: inf
        - EMEA Flex: 45.09986377564822
        - Middle East F BU: 27.281155312176875
        - Turkey BU: 21.160105894536198
        - BCCA BU: 20.91218574425398
        - UKI BU: 20.030670531494145
        - Russia BU: 19.049338957799026
        - CEGB BU: 15.93379389346582
        - SWE BU: 14.900617310432002
        - NE BU: 14.20562191583567
        - Ukraine BU: 11.134852888978648
        - Egypt BU: 9.898671348922697
        - Pakistan F BU: 9.381818900230455
        - France BU: 7.944005452227959
        - WECA BU: 7.910028149176239
        - South Africa BU: 6.351905114787638"""

    text_scaling_service = TextScalingService()
    scaled_prompt, scaling_metadata = text_scaling_service.scale_answer_text(text, [])
