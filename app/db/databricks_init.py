from app.services.databricks_connector import DatabricksConnector

connector = DatabricksConnector()
conn = connector.connect()
