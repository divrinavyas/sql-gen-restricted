import time
from datetime import datetime, timedelta

from fastapi import HTTPException

from app.utils.mongo_connector import MongoCollections, MongoAdapter

# Configure these values based on your needs
STALE_THRESHOLD = timedelta(minutes=30)
MAX_RETRIES = 3
RETRY_DELAY = 1  # second


class PromptManager:
    def __init__(self, logger):
        self.cached_prompt_template = {}
        self.last_check_time = {}
        self.collection_name = MongoCollections.PROMPT_TEMPLATE_COLLECTION.value
        self.logger = logger

    async def get_prompt(self, schema: str, prompt_types: list):
        current_time = datetime.utcnow()
        mongo_db_provider = MongoAdapter(self.logger)

        # Initialize nested dictionaries if they don't exist
        for prompt_type in prompt_types:
            if prompt_type not in self.cached_prompt_template:
                self.cached_prompt_template[prompt_type] = {}
            if prompt_type not in self.last_check_time:
                self.last_check_time[prompt_type] = {}

        # Check if we need to refresh the cache
    
        prompts_to_retrieve = []
        for prompt_type in prompt_types:
            if schema not in self.cached_prompt_template[prompt_type] or schema not in self.last_check_time[prompt_type] or   current_time - self.last_check_time[prompt_type][schema] > STALE_THRESHOLD:
                    prompts_to_retrieve.append(prompt_type)

        if len(prompts_to_retrieve) > 0:
            for attempt in range(MAX_RETRIES):
                try:
                    document = await mongo_db_provider.execute_query(self.collection_name, 
                    {"type": {"$in": prompts_to_retrieve}, "$or": [{"schema": {"$in": [schema]}}, {"schema": {"$eq": []}}]}, projection=dict(_id=1, type=1, prompt_template=1, version=1))

                    if document and len(document):
                        for doc in document:
                            prompt_type = doc["type"]
                            self.cached_prompt_template[prompt_type][schema] = doc["prompt_template"]
                            self.last_check_time[prompt_type][schema] = current_time                                  
                        break
                    else:
                        # Handle case where no document is found
                        if attempt == MAX_RETRIES - 1:
                            self.logger.error(f"No prompt found for schema: {schema}, type: {prompt_types} after {MAX_RETRIES} attempts")
                            # Try to get a fallback prompt with empty schema if specific schema failed
                            if schema:  # Only try fallback if we had a specific schema
                                fallback_document = await mongo_db_provider.execute_query(self.collection_name, {"type": {"$in": prompts_to_retrieve}, "schema": {"$eq": []}}, projection=dict(_id=1, type=1, prompt_template=1, version=1))

                                if fallback_document and len(fallback_document):
                                    self.logger.warning(f"Using fallback prompt for type: {prompt_types}")
                                    for doc in fallback_document:
                                        prompt_type = doc["type"]
                                        self.cached_prompt_template[prompt_type][schema] = doc["prompt_template"]
                                        self.last_check_time[prompt_type][schema] = current_time    
                                    break
                            return None
                        else:
                            self.logger.warning(f"Attempt {attempt + 1}: No prompt found for schema: {schema}, type: {prompt_types}, retrying...")
                            time.sleep(RETRY_DELAY)
                            continue

                except Exception as e:
                    if attempt == MAX_RETRIES - 1:
                        raise HTTPException(status_code=500, detail=f"Failed to fetch prompt after {MAX_RETRIES} attempts {e}")
                    time.sleep(RETRY_DELAY)


        prompts = []
        for prompt_type in prompt_types:
            prompt ={
                "prompt_type": prompt_type,
                "prompt_template": self.cached_prompt_template[prompt_type][schema]
            }
            prompts.append(prompt)
        return prompts
