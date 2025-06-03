import datetime
from datetime import timezone


def format_time_ago(dt):
    """
    Convert a datetime object to a user-friendly time ago string.
    
    Format examples:
    - "just now" (less than 60 seconds ago)
    - "5 minutes ago" (less than 1 hour ago)
    - "2 hours ago" (less than 24 hours ago)
    - "Yesterday at 3:45 PM" (yesterday)
    - "Monday at 2:30 PM" (earlier this week, up to 6 days ago)
    - "May 28, 2024" (older than a week)
    
    Args:
        dt (datetime): The datetime object to format
        
    Returns:
        str: A user-friendly string representing how long ago the datetime was
    """
    # Ensure we're working with timezone-aware datetimes
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
        
    now = datetime.datetime.now(timezone.utc)
    
    # Calculate time difference
    delta = now - dt
    
    # Less than 60 seconds ago
    if delta.total_seconds() < 60:
        return "just now"
    
    # Less than 1 hour ago
    if delta.total_seconds() < 3600:
        minutes = int(delta.total_seconds() / 60)
        return f"{minutes} minute{'s' if minutes != 1 else ''} ago"
    
    # Less than 24 hours ago
    if delta.total_seconds() < 86400:
        hours = int(delta.total_seconds() / 3600)
        return f"{hours} hour{'s' if hours != 1 else ''} ago"
    
    # Convert to local time for display
    dt_local = dt.astimezone()
    now_local = now.astimezone()
    
    # Format for time display
    time_str = dt_local.strftime("%I:%M %p").lstrip("0")
    
    # Yesterday
    if (now_local.date() - dt_local.date()).days == 1:
        return f"Yesterday at {time_str}"
    
    # Within the last 7 days
    if (now_local.date() - dt_local.date()).days < 7:
        return f"{dt_local.strftime('%A')} at {time_str}"
    
    # More than 7 days ago
    return dt_local.strftime("%b %d, %Y")
