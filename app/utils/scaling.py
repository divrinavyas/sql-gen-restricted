from enum import Enum

from app.utils.logger import get_logger

logger = get_logger()


class Scale(str, Enum):
    NONE = "None"
    THOUSANDS = "Thousands"
    MILLIONS = "Millions"
    BILLIONS = "Billions"
    ABSOLUTE = "Absolute"


def format_large_number(num, scale=Scale.NONE):
    """
    Formats a number into a human-readable string.

    - If scale == 'Thousands', divide by 1,000 and return with 'K'
    - If scale == 'Millions', divide by 1,000,000 and return with 'M'
    - If scale == 'Billions', divide by 1,000,000,000 and return with 'B'
    - If scale == 'Absolute', return rounded number without any suffix
    - If scale == 'None' or unspecified, auto-scale using M/K logic
    """
    try:
        # Convert scientific notation to float if string
        if isinstance(num, str):
            try:
                num = float(num)
            except ValueError:
                return num

        # Preserve plausible year values (auto-scaling only)
        if (scale in (Scale.NONE, None)) and isinstance(num, (int, float)) and 1950 <= num <= 2050 and float(num).is_integer():
            return f"{int(num)}"

        # Check if this looks like a percentage/ratio (0-100 range)
        # Don't scale percentages, just format them
        if 0 <= abs(num) <= 100:
            return f"{num:.2f}"

        # Handle explicit scaling
        if scale == Scale.THOUSANDS:
            return f"{round(num / 1_000, 3):,.2f}K"
        elif scale == Scale.MILLIONS:
            return f"{round(num / 1_000_000, 3):,.2f}M"
        elif scale == Scale.BILLIONS:
            return f"{round(num / 1_000_000_000, 3):,.2f}B"
        elif scale == Scale.ABSOLUTE:
            # return f"{round(num, 3):,.2f}"
            return f"{num:,.2f}"
        else:
            # Auto-scale - handle potential scientific notation values
            abs_num = abs(float(num))
            # if abs_num >= 1_000_000_000:
            #     return f"{num / 1_000_000_000:.2f}B"
            if abs_num >= 1_000_000:
                return f"{round(num / 1_000_000, 3):,.2f}M"
            elif abs_num >= 1_000:
                return f"{round(num / 1_000, 3):,.2f}K"
            else:
                return f"{num:.2f}"
                # return f"{round(num, 3):,.2f}"
    except Exception:
        # Return the original value as string if any error occurs
        return str(num)


def get_scale_from_glossary(glossary):
    # Check if any item in glossary has Scale business type and scale value
    for item in glossary:
        # Handle both businessType and business_type field names for compatibility
        business_types = item.get("businessType", []) or item.get("business_type", [])
        if "Scale" in business_types:
            # Check both 'value' and 'term' fields for scale specification
            scale_value = item.get("value", "").lower() or item.get("term", "").lower()
            if scale_value == "thousands":
                return Scale.THOUSANDS
            elif scale_value == "millions":
                return Scale.MILLIONS
            elif scale_value == "billions":
                return Scale.BILLIONS
            elif scale_value == "absolute":
                return Scale.ABSOLUTE
    return None
