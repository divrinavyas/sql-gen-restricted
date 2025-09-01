import asyncio
import os

from app.services.query_llama import PepXLlama
from app.utils.logger import get_logger

PROMPT_FILE = os.path.join(os.path.dirname(__file__), "prompt.txt")
TOKEN_FILE = os.path.join(os.path.dirname(__file__), "token.txt")


async def main():
    logger = get_logger()
    # Read prompt from file
    try:
        with open(PROMPT_FILE, "r", encoding="utf-8") as f:
            prompt = f.read().strip()
        if not prompt:
            print(f"Error: {PROMPT_FILE} is empty.")
            return
    except FileNotFoundError:
        print(f"Error: {PROMPT_FILE} not found.")
        return
    except Exception as e:
        print(f"Error reading {PROMPT_FILE}: {e}")
        return

    # Read token from file
    try:
        with open(TOKEN_FILE, "r", encoding="utf-8") as f:
            bearer_token = f.read().strip()
        if not bearer_token:
            print(f"Error: {TOKEN_FILE} is empty.")
            return
    except FileNotFoundError:
        print(f"Error: {TOKEN_FILE} not found.")
        return
    except Exception as e:
        print(f"Error reading {TOKEN_FILE}: {e}")
        return

    llama = PepXLlama(
        bearer_token=bearer_token,
        max_token=500,
        temperature=0.5,
        top_n=1,
        logger=logger,
    )

    try:
        response = await llama.invoke(prompt)
        print("LLM Response:", response["response"])
    except Exception as e:
        logger.error(f"Error invoking Llama: {e}")
        print(f"Error: {e}")


if __name__ == "__main__":
    asyncio.run(main())
