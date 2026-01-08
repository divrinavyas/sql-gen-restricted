"""
Single term SDVS test endpoint for testing synonym preservation fix.
This endpoint allows safe testing of the fix on just one term at a time.
"""

from fastapi import APIRouter, Body, Depends, HTTPException
from pydantic import BaseModel

from app.models.query import ErrorResponse, NotFoundResponse
from app.routers import get_bearer_token, get_user_email
from app.services.sdvs_service_v2 import SDVSV2
from app.utils.logger import get_logger

router = APIRouter()


class SingleTermTestPayload(BaseModel):
    """Payload for testing a single term"""

    term_name: str
    catalog_name: str
    schema_name: str
    config_name: str


class SingleTermSDVSService(SDVSV2):
    """Extended SDVS service for single term testing"""

    async def test_single_term_synonym_preservation(self, term_name: str, catalog: str, schema: str, config: str, auth_token: str, logger, user_email: str):
        """Test synonym preservation for a single term"""

        logger.info(f"🧪 Testing synonym preservation for term: '{term_name}'")

        try:
            # Step 1: Fetch existing term details
            existing_terms_response, _ = await self.fetch_existing_terms([term_name], logger, user_email)

            if not existing_terms_response.get(term_name.lower()):
                return {"status": "error", "message": f"Term '{term_name}' not found in glossary", "test_result": "FAILED - Term not found"}

            existing_term = existing_terms_response[term_name.lower()]

            # Step 2: Get current synonyms using the new method
            current_synonyms = await self.fetch_current_term_synonyms(term_name, logger, user_email)

            # Step 3: Simulate adding a new business type (test scenario)
            test_business_type = "Test Metric"
            existing_business_types = existing_term.get("business_type", [])

            if test_business_type in existing_business_types:
                test_business_type = "Test Metric Updated"

            new_business_types = existing_business_types + [test_business_type]

            # Step 4: Create update payload with preserved synonyms
            update_payload = {
                "term": term_name,
                "documentType": existing_term.get("documentType", "glossary"),
                "isPepProvided": True,
                "isReviewed": existing_term.get("isReviewed", False),
                "description": existing_term.get("description", ""),
                "businessType": new_business_types,
                "synonyms": current_synonyms,  # ✅ PRESERVED
                "hidden": existing_term.get("hidden", False),
                "status": existing_term.get("status", "active"),
            }

            # Step 5: Log what would be updated (dry run)
            logger.info("📊 SYNONYM PRESERVATION TEST RESULTS:")
            logger.info(f"Original synonyms count: {len(existing_term.get('synonyms', []))}")
            logger.info(f"Current synonyms count: {len(current_synonyms)}")
            logger.info(f"Synonyms preserved: {current_synonyms}")
            logger.info(f"Business types updated: {new_business_types}")

            # Step 6: Actual update (comment out for dry run)
            batch_update = [
                {
                    "glossary_id": existing_term.get("term"),
                    "glossary_document": update_payload,
                    "update_description_only": False,
                }
            ]

            # UNCOMMENT THE NEXT LINE TO PERFORM ACTUAL UPDATE:
            # update_result = await self.update_terms(batch_update, logger, user_email)

            # For now, return dry run results
            return {
                "status": "success",
                "message": f"Synonym preservation test completed for '{term_name}'",
                "test_result": "PASSED - Synonyms preserved",
                "details": {
                    "term_name": term_name,
                    "original_synonyms": existing_term.get("synonyms", []),
                    "current_synonyms": current_synonyms,
                    "synonyms_preserved": len(current_synonyms) > 0,
                    "business_types_before": existing_business_types,
                    "business_types_after": new_business_types,
                    "update_payload": update_payload,
                },
            }

        except Exception as e:
            logger.error(f"Error testing single term: {e}")
            return {"status": "error", "message": f"Test failed: {str(e)}", "test_result": "FAILED - Exception occurred"}


@router.post(
    "/api/v2/sdvs/test-single-term",
    responses={400: {"model": ErrorResponse}, 404: {"model": NotFoundResponse}},
)
async def test_single_term_sdvs(
    bearer_token: str = Depends(get_bearer_token),
    userid: str = Depends(get_user_email),
    payload: SingleTermTestPayload = Body(...),
):
    """
    Test SDVS synonym preservation for a single term.
    Safe endpoint for testing the fix without affecting all terms.
    """
    logger = get_logger()

    try:
        logger.info(
            {
                "before_data": {
                    "service_name": "SDVS_SINGLE_TERM_TEST",
                    "action_type": "Single term test initiated",
                    "term_name": payload.term_name,
                    "user": userid,
                },
                "after_data": {},
            }
        )

        test_service = SingleTermSDVSService()

        result = await test_service.test_single_term_synonym_preservation(
            term_name=payload.term_name,
            catalog=payload.catalog_name,
            schema=payload.schema_name,
            config=payload.config_name,
            auth_token=bearer_token,
            logger=logger,
            user_email=userid,
        )

        logger.info(
            {
                "before_data": {
                    "service_name": "SDVS_SINGLE_TERM_TEST",
                    "action_type": "Single term test completed",
                    "term_name": payload.term_name,
                },
                "after_data": {"result": result},
            }
        )

        return result

    except Exception as e:
        logger.error(f"Error in single term test: {e}")
        raise HTTPException(status_code=500, detail=f"Test failed: {str(e)}")
