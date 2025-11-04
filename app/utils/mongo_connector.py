import asyncio
import logging
import threading
import time
import traceback
from enum import Enum
from typing import List

from fastapi import HTTPException
from motor.motor_asyncio import AsyncIOMotorClient
from pymongo import ASCENDING, DESCENDING
from pymongo.errors import ConnectionFailure, ServerSelectionTimeoutError

from app.utils.keyvault_secrets import get_settings

logging.getLogger("pymongo").setLevel(logging.WARNING)


class MongoCollections(Enum):
    GLOSSARY_COLLECTION_O = "Glossary-o"
    CHAT_HISTORY_COLLECTION = "ChatHistory"
    PROMPT_TEMPLATE_COLLECTION = "PromptTemplates"
    AIHELP_MARKDOWN_COLLECTION = "AIHelp"


async def is_connected(client):
    try:
        await client.admin.command("ping")
        return True
    except Exception:
        return False


class MongoAdapter:
    _instance = None
    _client = None
    _sync_lock = threading.Lock()  # For synchronous singleton creation
    _async_lock = asyncio.Lock()  # For async methods

    def __new__(cls, *args, **kwargs):
        with cls._sync_lock:  # Use sync lock for thread-safe instance creation
            if not cls._instance:
                cls._instance = super(MongoAdapter, cls).__new__(cls)
        return cls._instance

    def __init__(self, logger, **kwargs):
        """
        Initialize MongoDB Data Provider with connection pool settings.
        """
        self.logger = logger  # Assigning logger to the instance

        if not MongoAdapter._client:  # Double-checked locking
            start_time = time.time()
            self.logger.info(f"Initializing new MongoDB connection at {start_time}...")
            secrets = get_settings()
            self.database_name = secrets.mongo_db_name
            self.connection_string = secrets.mongo_connection_string
            self.logger.info(f"MongoDB Database Name: {self.database_name}")
            self.logger.info(f"MongoDB Connection String: {self.connection_string}")
            MongoAdapter._client = AsyncIOMotorClient(
                self.connection_string,
                maxPoolSize=kwargs.get("max_pool_size", 100),
                minPoolSize=kwargs.get("min_pool_size", 1),
                maxIdleTimeMS=kwargs.get("max_idle_time_ms", 30000),
                waitQueueTimeoutMS=kwargs.get("wait_queue_timeout_ms", 2000),
                serverSelectionTimeoutMS=kwargs.get(
                    "server_selection_timeout_ms", 5000
                ),
                connectTimeoutMS=kwargs.get("connect_timeout_ms", 30000),
                retryWrites=True,
                tls=True
            )
            end_time = time.time()
            time_taken = end_time - start_time
            self.logger.info(
                f"MongoDB connection established successfully in {time_taken:.2f} seconds."
            )
        self.client = MongoAdapter._client
        self.db = self.client[self.database_name]

    async def close_connection(self):
        """Properly closes the MongoDB client connection."""
        try:
            if MongoAdapter._client:
                MongoAdapter._client.close()
                MongoAdapter._client = None
                self.logger.info("MongoDB connection closed.")
        except Exception as e:
            self.logger.error(f"Error closing MongoDB connection: {e}")

    async def check_health(self):
        """Check if the MongoDB connection is healthy."""
        try:
            await self.client.admin.command("ping")
            return True, "MongoDB connection is healthy"
        except ConnectionFailure:
            return False, "MongoDB connection failed"
        except Exception as e:
            return False, f"MongoDB health check failed: {str(e)}"

    @staticmethod
    def _get_cursor(
        collection, query, projection=None, sort=None, limit=None, skip=None
    ):
        """
        Get MongoDB cursor with pagination support.
        """
        cursor = collection.find(query, projection)
        if sort:
            cursor = cursor.sort(sort)
        if skip:
            cursor = cursor.skip(skip)
        if limit:
            cursor = cursor.limit(limit)
        return cursor

    async def ensure_index(self, collection_name, fields, unique=False):
        """Ensure an index exists on specified fields."""
        try:
            collection = self.db[collection_name]
            index_spec = [
                (field_name, ASCENDING if order == "asc" else DESCENDING)
                for field_name, order in fields
            ]
            return await collection.create_index(index_spec, unique=unique)
        except Exception as e:
            self.logger.error(f"Error setting index on {fields}: {e}")
            raise

    async def execute_query(
        self,
        collection_name,
        query: dict,
        projection=None,
        sort=None,
        limit=None,
        skip=None,
    ) -> List:
        """Execute a query on MongoDB."""
        try:
            collection = self.db[collection_name]
            cursor = self._get_cursor(collection, query, projection, sort, limit, skip)
            try:
                results = await cursor.to_list(length=None)
                return results
            except RuntimeError as re:
                if "Event loop is closed" in str(re):
                    self.logger.warning(
                        "Event loop is closed. Creating a new connection."
                    )
                    # Reinitialize the client if the event loop is closed
                    MongoAdapter._client = None
                    self.__init__(self.logger)
                    collection = self.db[collection_name]
                    cursor = self._get_cursor(
                        collection, query, projection, sort, limit, skip
                    )
                    results = await cursor.to_list(length=None)
                    return results
                else:
                    raise
        except ServerSelectionTimeoutError:
            self.logger.error("MongoDB server selection timeout")
            raise HTTPException(status_code=503, detail="Database connection error")
        except Exception as e:
            self.logger.error(f"Error executing query: {e}")
            traceback.print_exc()
            raise

    async def insert_or_update_document(
        self, collection_name, document, index_fields, return_result: bool = False
    ):
        """
        Insert a document into MongoDB collection or update it if it already exists based on index fields.

        :param collection_name: Name of the collection.
        :param document: Document to insert or update.
        :param index_fields: List of tuples (field_name, order) for creating an index.
        :param return_result: Boolean indicating if the result should be returned.
        :return: The upstarted document's ID or the number of documents updated.
        """
        try:
            collection = self.db[collection_name]
            await self.ensure_index(collection_name, index_fields)
            query = {field: document[field] for field, _ in index_fields}
            update = {"$set": document}
            result = await collection.update_one(query, update, upsert=True)
            if return_result:
                return result
            else:
                return result.raw_result.get("upserted", "") or result.raw_result.get(
                    "nModified", 0
                )
        except Exception as e:
            self.logger.error(f"Error inserting or updating document: {e}")
            raise

    async def update_document(self, collection_name, query, update):
        """
        Update documents in MongoDB collection.

        :param collection_name: Name of the collection.
        :param query: Query to identify documents to update.
        :param update: Update operation to perform.
        :return: Update result.
        """
        try:
            collection = self.db[collection_name]
            result = await collection.update_many(query, update)
            return result
        except Exception as e:
            self.logger.error(f"Error updating document: {e}")
            raise

    async def bulk_write(self, collection_name, operations):
        """
        Perform bulk write operations for better efficiency.

        :param collection_name: Name of the collection.
        :param operations: List of pymongo write operations.
        :return: Bulk write result.
        """
        try:
            collection = self.db[collection_name]
            result = await collection.bulk_write(operations)
            return result
        except Exception as e:
            self.logger.error(f"Error performing bulk write: {e}")
            raise


class QueryBuilder:
    def __init__(self):
        """
        Initialize the QueryBuilder.
        """
        self.query = {}
        self.operator_map = {
            "=": "$eq",
            "!=": "$ne",
            ">": "$gt",
            ">=": "$gte",
            "<": "$lt",
            "<=": "$lte",
            "in": "$in",
            "not_in": "$nin",
            "exists": "$exists",
            "elemMatch": "$elemMatch",
            "regex": "$regex",
            "regex_options": "$options",
            "increment_by": "$inc",
            "startswith": "startswith",
        }
        self.merge_operator_map = {"or": "$or"}

    def add_condition(self, field, operator, value):
        """
        Add a condition to the query.

        :param field: Field name.
        :param operator: Operator (e.g., '=', '>', '<').
        :param value: Value to compare with.
        :return: self (to allow method chaining).
        """
        mongo_operator = self.operator_map.get(operator)
        if not mongo_operator:
            raise ValueError(f"Unsupported operator: {operator}")
        if mongo_operator == "$elemMatch":
            self.query[field] = {mongo_operator: value}
        else:
            if field not in self.query:
                self.query[field] = {}
            self.query[field][mongo_operator] = value
        return self

    def build(self):
        """
        Build the query.

        :return: The constructed query.
        """
        return self.query
