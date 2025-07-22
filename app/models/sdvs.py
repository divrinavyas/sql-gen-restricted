from typing import List

from pydantic import BaseModel


class CatalogSchemaConfig(BaseModel):
    catalog_name: str
    schema_name: str
    config_name: str

class SchemaConfigPayload(BaseModel):
    schemas: List[CatalogSchemaConfig]
