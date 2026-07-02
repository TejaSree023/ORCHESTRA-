from typing import Optional

def calculate_next_delay(
    strategy: str,
    max_retries: int,
    base_delay: int,
    multiplier: float,
    retry_count: int
) -> Optional[int]:
    """
    Calculates the delay (in seconds) for the next retry attempt.
    Returns None if the retry count has reached the maximum allowed retries.
    """
    if retry_count > max_retries:
        return None

    # retry_count is 1-indexed for calculations (first retry = 1, second retry = 2, etc.)
    # Make sure we bound the retry count to at least 1
    count = max(1, retry_count)

    if strategy == "fixed":
        return base_delay
    elif strategy == "linear":
        return base_delay * count
    elif strategy == "exponential":
        return int(base_delay * (multiplier ** (count - 1)))
    else:
        # Default fallback
        return base_delay
