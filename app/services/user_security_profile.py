import traceback

import pandas as pd

from app.utils.exchange_token import exchange_token
from app.utils.keyvault_secrets import get_settings
from app.utils.security_validator import validate_response_data
from app.utils.timed_request import timed_request

settings = get_settings()
SQL_EXEC_API_URL = settings.sql_exec_hostname + "/api/v2/query"


class UserSecurityProfileService:
    """
    Service for retrieving user security profile information.

    This service handles the complete workflow of:
    1. Token exchange (Okta to Microsoft token)
    2. SQL query execution to get user security mappings
    3. Business logic processing to determine geography and category access
    """

    async def get_user_security_profile(self, bearer_token: str, user_id: str, logger):
        """
        Retrieves user security profile by performing token exchange and executing SQL query.

        Business Logic Overview:
        - Queries user_security_mapping table for active user access levels
        - Processes access levels according to hierarchy: Global > MU > BU > OU/Country > Region
        - Returns geography string and category based on user's access permissions

        Args:
            bearer_token: The bearer token for authentication
            user_id: The user ID to query for
            logger: Logger instance for logging

        Returns:
            dict: Dictionary with geography and category information
                - geography: String describing geographical access (e.g., "Global", "MU: US, CA")
                - category: String with category access or None if unrestricted
        """
        try:
            logger.info(f"Starting user security profile retrieval for user: {user_id}")

            # Step 1: Perform token exchange (Okta -> Microsoft)
            logger.info("Performing token exchange")
            microsoft_token = await exchange_token(bearer_token, user_id, "", logger)

            if not microsoft_token:
                logger.error("Token exchange failed")
                raise Exception("Token exchange failed")

            # Step 2: Execute SQL query with catalog name and security schema from Key Vault
            catalog_name = settings.catalog_name
            security_schema = settings.security_schema

            if not catalog_name:
                logger.error("Catalog name not found in Key Vault settings")
                raise Exception("Catalog name not configured")

            if not security_schema:
                logger.error("Security schema not found in Key Vault settings")
                raise Exception("Security schema not configured")

            sql_query = f"""
            SELECT user_access_level, user_access
            FROM {catalog_name}.{security_schema}.user_security_mapping
            WHERE user_id = "{user_id}" AND is_active = "true"
            """

            logger.info(f"Executing SQL query for user security mapping with catalog: {catalog_name}, security schema: {security_schema}")
            sql_response = await timed_request(
                method="POST",
                url=SQL_EXEC_API_URL,
                payload={
                    "sql_query": sql_query,
                    "conversation_id": "",
                    "user_id": user_id,
                    "is_sdvs": False,
                },
                headers={"x-authorization-token": microsoft_token},
                logger=logger,
            )

            is_databricks_available = True
            # Check if the response indicates an error
            if ("error" in sql_response and sql_response["error"] is not None) or ("code" in sql_response and sql_response["code"] != 200):
                logger.error(f"SQL execution failed: {sql_response}")
                raise Exception(f"SQL execution failed: {sql_response}")

            # Step 3: Process the response according to business rules
            data = validate_response_data(sql_response, "data", {})
            if not data:
                logger.warning("No data returned from SQL query")
                is_databricks_available = False
                return {"geography": "", "category": "", "is_databricks_available": is_databricks_available}

            # Convert to DataFrame for easier processing
            df = pd.DataFrame(data)
            logger.info(f"Retrieved {len(df)} rows from user security mapping")

            # Step 4: Apply business logic to determine geography and category
            access_profile = self._process_security_data(df, logger)
            access_profile["is_databricks_available"] = is_databricks_available
            return access_profile

        except Exception as e:
            logger.error(f"Error in get_user_security_profile: {str(e)}")
            logger.error(traceback.format_exc())
            raise

    def _process_security_data(self, df: pd.DataFrame, logger) -> dict:
        """
        Process the security data DataFrame according to hierarchical business logic.

        Business Rules (in strict hierarchical order):
        1. GLOBAL ACCESS: If any row has "Global" access level
           → geography = "Global", category = None (highest priority)

        2. MU ACCESS: Check for Market Unit access first
           → If MU exists with valid values: geography = "MU: <comma-separated list>"
           → If MU doesn't exist or has wildcards: proceed to BU check

        3. BU ACCESS: Only checked if no valid MU access exists
           → If BU exists with valid values: geography = "BU: <comma-separated list>"
           → If BU doesn't exist or has wildcards: proceed to OU/Country check

        4. OU/COUNTRY ACCESS: Only checked if no valid MU or BU access exists
           → If OU or Country exists with valid values: geography = "OU: <list> , Country: <list>"
           → If neither OU nor Country exist or have wildcards: proceed to Region check

        5. REGION ACCESS: Only checked if no valid MU, BU, OU, or Country access exists
           → If Region exists with valid values: geography = "Region: <list>"

        CATEGORY PROCESSING:
        - Category comes from rows where USER_ACCESS_LEVEL = "Category"
        - If category value is "*", return None (unrestricted)
        - Otherwise return the actual category value

        Args:
            df: DataFrame with USER_ACCESS_LEVEL and USER_ACCESS columns
            logger: Logger instance

        Returns:
            dict: Dictionary with geography and category keys
        """
        try:
            if df.empty:
                logger.info("No security data found for user")
                return {"geography": "", "category": ""}

            # RULE 1: Check for Global access (highest priority)
            global_rows = df[df["USER_ACCESS_LEVEL"] == "Global"]
            if not global_rows.empty:
                logger.info("User has Global access level - returning Global geography")
                return {"geography": "Global", "category": None}

            # Initialize result variables
            geography = ""
            category = None

            # CATEGORY PROCESSING: Extract category from Category access level
            category_rows = df[df["USER_ACCESS_LEVEL"] == "Category"]
            if not category_rows.empty:
                category_access = category_rows["USER_ACCESS"].iloc[0]
                # If category is "*", user has unrestricted category access
                category = None if category_access == "*" else category_access
                logger.info(f"Category access found: {category_access} -> {category}")

            # HIERARCHICAL GEOGRAPHY PROCESSING - Check each level in order, stop at first valid match

            # RULE 2: Check MU (Market Unit) access first
            mu_rows = df[df["USER_ACCESS_LEVEL"] == "MU"]
            if not mu_rows.empty:
                mu_values = mu_rows["USER_ACCESS"].tolist()
                # Filter out wildcard values (*, ALL) and empty values
                mu_list = [mu for mu in mu_values if mu and mu not in ["*", "ALL"]]
                if mu_list:
                    geography = f"MU: {', '.join(mu_list)}"
                    logger.info(f"MU access found with valid values: {mu_list} - stopping hierarchy check")
                    return {"geography": geography, "category": category}
                else:
                    logger.info("MU access exists but has wildcards/empty values - continuing to BU check")
            else:
                logger.info("No MU access found - continuing to BU check")

            # RULE 3: Check BU (Business Unit) access - only if no valid MU found
            bu_rows = df[df["USER_ACCESS_LEVEL"] == "BU"]
            if not bu_rows.empty:
                bu_values = bu_rows["USER_ACCESS"].tolist()
                bu_list = [bu for bu in bu_values if bu and bu not in ["*", "ALL"]]
                if bu_list:
                    geography = f"BU: {', '.join(bu_list)}"
                    logger.info(f"BU access found with valid values: {bu_list} - stopping hierarchy check")
                    return {"geography": geography, "category": category}
                else:
                    logger.info("BU access exists but has wildcards/empty values - continuing to OU/Country check")
            else:
                logger.info("No BU access found - continuing to OU/Country check")

            # RULE 4: Check OU and Country access - only if no valid MU or BU found
            ou_rows = df[df["USER_ACCESS_LEVEL"] == "OU"]
            country_rows = df[df["USER_ACCESS_LEVEL"] == "Country"]

            geography_parts = []
            has_valid_ou_country = False

            if not ou_rows.empty:
                ou_values = ou_rows["USER_ACCESS"].tolist()
                ou_list = [ou for ou in ou_values if ou and ou not in ["*", "ALL"]]
                if ou_list:
                    geography_parts.append(f"OU: {', '.join(ou_list)}")
                    has_valid_ou_country = True
                    logger.info(f"OU access found with valid values: {ou_list}")

            if not country_rows.empty:
                country_values = country_rows["USER_ACCESS"].tolist()
                country_list = [country for country in country_values if country and country not in ["*", "ALL"]]
                if country_list:
                    geography_parts.append(f"Country: {', '.join(country_list)}")
                    has_valid_ou_country = True
                    logger.info(f"Country access found with valid values: {country_list}")

            if has_valid_ou_country:
                geography = " , ".join(geography_parts)
                logger.info("OU/Country access found - stopping hierarchy check")
                return {"geography": geography, "category": category}
            else:
                logger.info("No valid OU/Country access found - continuing to Region check")

            # RULE 5: Check Region access - only if no valid MU, BU, OU, or Country found
            region_rows = df[df["USER_ACCESS_LEVEL"] == "Region"]
            if not region_rows.empty:
                region_values = region_rows["USER_ACCESS"].tolist()
                region_list = [region for region in region_values if region and region not in ["*", "ALL"]]
                if region_list:
                    geography = f"Region: {', '.join(region_list)}"
                    logger.info(f"Region access found with valid values: {region_list}")
                    return {"geography": geography, "category": category}
                else:
                    logger.info("Region access exists but has wildcards/empty values")
            else:
                logger.info("No Region access found")

            # If no valid access found at any level
            logger.info("No valid geographical access found at any hierarchy level")
            return {"geography": geography, "category": category}

        except Exception as e:
            logger.error(f"Error processing security data: {str(e)}")
            logger.error(traceback.format_exc())
            raise
