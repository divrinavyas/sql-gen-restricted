from enum import Enum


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

        # Handle explicit scaling
        if scale == Scale.THOUSANDS:
            return f"{round(num / 1_000, 3):,.2f}K"
        elif scale == Scale.MILLIONS:
            return f"{round(num / 1_000_000, 3):,.2f}M"
        elif scale == Scale.BILLIONS:
            return f"{round(num / 1_000_000_000, 3):,.2f}B"
        elif scale == Scale.ABSOLUTE:
            return f"{round(num, 3):,.2f}"
        else:
            # Auto-scale - handle potential scientific notation values
            abs_num = abs(float(num))
            if abs_num >= 1_000_000_000:
                return f"{round(num / 1_000_000_000, 3):,.2f}B"
            elif abs_num >= 1_000_000:
                return f"{round(num / 1_000_000, 3):,.2f}M"
            elif abs_num >= 1_000:
                return f"{round(num / 1_000, 3):,.2f}K"
            else:
                return f"{round(num, 3):,.2f}"
    except Exception:
        # Return the original value as string if any error occurs
        return str(num)


def get_scale_from_glossary(glossary):
    # Check if any item in glossary has Scale business type and scale value
    for item in glossary:
        if "Scale" in item.get("businessType", []):
            value = item.get("value", "").lower()
            if value == "thousands":
                return Scale.THOUSANDS
            elif value == "millions":
                return Scale.MILLIONS
            elif value == "billions":
                return Scale.BILLIONS
            elif value == "absolute":
                return Scale.ABSOLUTE
    return None
