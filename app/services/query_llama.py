import os
import traceback
import time
from enum import Enum
from typing import Dict, Any
import aiohttp
from aiohttp import ClientResponseError
from tenacity import (
    retry,
    stop_after_attempt,
    wait_exponential,
    retry_if_exception_type,
)
from app.services import get_ssl_context
from app.utils.keyvault_secrets import get_settings
from app.utils.logger import transaction_context, user_context
from app.utils.prompt_capture import save_captured_prompt_with_usage

ENV_MODE = os.getenv("ENV_MODE")

# Define the retry logic
retry_attempt = 3
we = wait_exponential(multiplier=1, min=2, max=10)
exception_call_back = retry_if_exception_type(
    (aiohttp.ClientResponseError, aiohttp.ClientConnectionError)
)


class PepGenAPIVersion(Enum):
    V1 = "v1"
    V2 = "v2"


class Models(Enum):
    LLAMA_INSTRUCT_3_1 = "llama-3.1-70b-instruct"
    LLAMA_INSTRUCT_3_3 = "llama-3.3-70b-optimized"


def get_headers(bearer_token: str) -> Dict[str, str]:
    """
    Retrieves the headers required for making API requests.

    Args:
        bearer_token (str): Used for authorization on apigee gateway.
        Dict[str, str]: Headers dictionary.
    """
    settings = get_settings()

    # Get user_id and transaction_id from context variables
    try:
        user_id = user_context.get()
        transaction_id = transaction_context.get()
    except LookupError:
        # Use default values if context variables are not set
        user_id = settings.user_id
        transaction_id = ""

    headers = {
        "Authorization": "Bearer " + bearer_token,
        "team_id": settings.team_id,
        "project_id": settings.project_id,
        "user_id": f"{user_id}_{transaction_id}",
        # "transaction_id": f"{transaction_id}_{int(time.time() * 1000)}",
        "x-pepgenx-apikey": settings.pepgenx_api_key,
    }
    return headers


def get_gateway() -> str:
    """
    Retrieves the PEPGENX gateway hostname from environment variables.

    Returns:
        str: PEPGENX gateway hostname.
    """
    settings = get_settings()
    gateway = settings.restricted_pepgenx_hostname
    return gateway


class PepXLlama:
    def __init__(
        self,
        bearer_token: str = "",
        model: str = "llama-3.3-70b-optimized",
        max_token: int = 500,
        temperature: float = 0,
        top_n: int = 1,
        logger=None,
    ):
        """
        Initializes the OpenAI class.

        Args:
            model (str): Model name to be used for text generation.
            max_token (int): max output token
            temperature (float): Sampling temperature.
        """
        self.model = model
        self.temperature = temperature
        self.max_token = max_token
        self.n = top_n
        self.verify_certificate = True if ENV_MODE in ["prod", "qa", "dev"] else False
        self.api_gateway_hostname = get_gateway()
        self.headers = get_headers(bearer_token)
        self.logger = logger
        self.logger.info("Llama initialized")

    async def log_and_format_response(self, res, prmpt, latency_ms):
        # Parse response
        self.response_json = await res.json()
        content = (
            self.response_json.get("choices", [{}])[0]
            .get("message", {})
            .get("content", "")
        )

        # Format prompt for logging
        p = " ".join(p["content"] for p in prmpt) if isinstance(prmpt, list) else prmpt

        # Extract usage statistics
        usage = self.response_json.get("usage", {})
        prompt_tokens = usage.get("prompt_tokens", 0)
        completion_tokens = usage.get("completion_tokens", 0)
        total_tokens = usage.get("total_tokens", 0)

        # Calculate cost (example rates - adjust based on your models)
        cost_rates = {"llama-3.3": {"prompt": 0, "completion": 0}}
        model_rates = cost_rates.get(self.model, {"prompt": 0, "completion": 0})
        cost_usd = (prompt_tokens * model_rates["prompt"]) + (
            completion_tokens * model_rates["completion"]
        )
        self.logger.info(
            f"Pepgenx Resrtricted Request Metrics - "
            f"prompt_tokens: {prompt_tokens}, "
            f"completion_tokens: {completion_tokens}, "
            f"total_tokens: {total_tokens}, "
            f"latency_ms: {latency_ms}, "
            f"cost_usd: {round(cost_usd, 6)}, "
        )
        # Create LLM metrics object - transaction_id will be added by the logger
        formatted_response = {"response": content, "prompt": p, "functions": []}

        return formatted_response

    @retry(
        retry=retry_if_exception_type(ClientResponseError),
        stop=stop_after_attempt(retry_attempt),
        wait=we,
    )
    async def invoke(self, prompt: str) -> Dict[str, Any]:
        """
        Invokes the Llama model to generate a response for a given query.

        Args:
            prompt: string prompt

        Returns:
            Dict[str, Any]: Generation response from the API.

        Raises:
            ValueError: If the query format is invalid or no prompt is provided
        """
        if self.model not in [
            Models.LLAMA_INSTRUCT_3_1.value,
            Models.LLAMA_INSTRUCT_3_3.value,
        ]:
            raise ValueError("Model name is incorrect, you can choose only 'llama'")
        api_gateway_hostname = self.api_gateway_hostname

        if "https://pepgenx" in api_gateway_hostname:
            ssl_context = get_ssl_context()
        elif "https://apim" in api_gateway_hostname:
            ssl_context = True
        else:
            ssl_context = None

        headers = self.headers
        endpoint = f"{api_gateway_hostname}/{PepGenAPIVersion.V2.value}/llm/metallama/generate-response"

        # Create a sanitized version of the prompt for the request
        sanitized_prompt = prompt

        # Special handling for complex prompts with JSON structures
        try:
            # Check if there are JSON-like structures in the prompt that may need special handling
            if '"infM"' in sanitized_prompt or '"-infM"' in sanitized_prompt:
                self.logger.info("Detected potential problematic values in JSON (infM)")
                # Replace problematic values with string representations
                sanitized_prompt = sanitized_prompt.replace('"infM"', '"Infinity"')
                sanitized_prompt = sanitized_prompt.replace('"-infM"', '"-Infinity"')

        except Exception as e:
            # If any errors occur during sanitization, log them and continue with original prompt
            self.logger.warning(
                f"Error during prompt sanitization: {e}. Using original prompt."
            )
            sanitized_prompt = prompt

        body = {
            "generation_model": self.model,
            "max_tokens": 3000,
            "temperature": self.temperature,
            "top_p": 0.01,
            "presence_penalty": 0,
            "frequency_penalty": 0,
            "tools_choice": "auto",
            "custom_prompt": sanitized_prompt,
            "raw_response": True,
            "restricted_guardail_input": False,
            "restricted_guardail_output": False,
        }
        try:
            self.logger.info(f"Invoking Llama model: {self.model}")
            start_time = time.time()

            async with aiohttp.ClientSession() as session:
                async with session.post(
                    endpoint, headers=headers, json=body, ssl=ssl_context
                ) as response:
                    time_taken = time.time() - start_time
                    if response.status == 200:
                        # Capture the sanitized prompt with usage statistics
                        try:
                            formatted_res = await self.log_and_format_response(
                                response, prompt, time_taken
                            )
                            save_captured_prompt_with_usage(
                                sanitized_prompt, await response.json()
                            )
                        except Exception as e:
                            self.logger.warning(
                                f"Failed to capture prompt with usage stats: {e}"
                            )

                        return formatted_res
                    else:
                        # Properly await the json response
                        res = await response.text()
                        self.logger.error(
                            f"Error in Llama invoke. Status: {response.status}, Reason: {res}"
                        )
                        response.raise_for_status()
        except Exception as e:
            self.logger.error(f"Failed generating response. Reason: {e}")
            traceback.print_exc()
            raise
