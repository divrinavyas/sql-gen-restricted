"""
Test suite for the combined critical analysis functionality.

This module tests the integration of both SQL generation analysis and SQL execution analysis
into a unified critical analysis structure for the SQL outputs.
"""

from unittest.mock import MagicMock

import pytest

from app.models.critical_analysis import SQLOutputAnalysis, SQLQueryAnalysis
from app.services.critical_analysis_service import CriticalAnalysisService


class TestCombinedCriticalAnalysis:
    """Test cases for combined critical analysis functionality."""

    @pytest.fixture
    def mock_logger(self):
        """Create a mock logger for testing."""
        return MagicMock()

    @pytest.fixture
    def critical_analysis_service(self, mock_logger):
        """Create a CriticalAnalysisService instance for testing."""
        return CriticalAnalysisService(auth_token="test_token", logger=mock_logger)

    @pytest.fixture
    def sample_sql_outputs(self):
        """Create sample SQL outputs structure for testing."""
        return [
            {
                "group_label": "1",
                "queries": [
                    {
                        "sql_query_label": "1.1",
                        "user_query": "Retrieve Net Revenue for Q4 2024 in Canada",
                        "sql_query": "SELECT SUM(AMT) as revenue FROM fact_table WHERE country='Canada' AND quarter='Q4 2024'",
                        "status": "success",
                        "response": "mock_dataframe",
                        "is_empty": False,
                    },
                    {
                        "sql_query_label": "1.2",
                        "user_query": "Get volume data for Q4 2024 in Canada",
                        "sql_query": "SELECT SUM(VOLUME) as total_volume FROM fact_table WHERE country='Canada' AND quarter='Q4 2024'",
                        "status": "error",
                        "response": "Error: Table not found",
                        "is_empty": True,
                    },
                ],
            },
        ]

    @pytest.fixture
    def sample_sql_generation_analyses(self):
        """Create sample SQL generation analysis results for testing."""
        return [
            SQLQueryAnalysis(
                subquery="Retrieve Net Revenue for Q4 2024 in Canada",
                scenario="Financial Analysis",
                report_type="Quarterly Report",
                sql="SELECT SUM(AMT) as revenue FROM fact_table WHERE country='Canada' AND quarter='Q4 2024'",
                adherence_score="PASS",
                analysis_details="Query effectively addresses the business requirements with appropriate filtering.",
                issues_found=[],
                recommendations=["Consider adding indexes for better performance"],
            ),
            SQLQueryAnalysis(
                subquery="Get volume data for Q4 2024 in Canada",
                scenario="Volume Analysis",
                report_type="Quarterly Report",
                sql="SELECT SUM(VOLUME) as total_volume FROM fact_table WHERE country='Canada' AND quarter='Q4 2024'",
                adherence_score="PARTIAL",
                analysis_details="Query structure is correct but may have table reference issues.",
                issues_found=["Potential table reference issue"],
                recommendations=["Verify table name and schema"],
            ),
        ]

    @pytest.fixture
    def sample_sql_execution_analyses(self):
        """Create sample SQL execution analysis results for testing."""
        return [
            SQLOutputAnalysis(
                query_label="1.1",
                user_query="Retrieve Net Revenue for Q4 2024 in Canada",
                sql_query="SELECT SUM(AMT) as revenue FROM fact_table WHERE country='Canada' AND quarter='Q4 2024'",
                has_errors=False,
                error_types=[],
                error_details="Query executed successfully and returned expected results.",
                impact_assessment="No negative impact on business operations.",
                status="success",
                is_empty=False,
            ),
            SQLOutputAnalysis(
                query_label="1.2",
                user_query="Get volume data for Q4 2024 in Canada",
                sql_query="SELECT SUM(VOLUME) as total_volume FROM fact_table WHERE country='Canada' AND quarter='Q4 2024'",
                has_errors=True,
                error_types=["DATA_ACCESS_ERROR"],
                error_details="Table 'fact_table' was not found in the database schema.",
                impact_assessment="Query failure prevents retrieval of volume data, impacting analysis completeness.",
                status="error",
                is_empty=True,
            ),
        ]

    def test_combined_critical_analysis_mapping_success(
        self,
        critical_analysis_service,
        sample_sql_outputs,
        sample_sql_generation_analyses,
        sample_sql_execution_analyses,
    ):
        """Test successful mapping of both SQL generation and execution analyses."""
        # Act
        result = critical_analysis_service._map_critical_analysis_to_sql_outputs(sample_sql_outputs, sample_sql_generation_analyses, sample_sql_execution_analyses)

        # Assert
        assert len(result) == 1  # One group
        assert len(result[0]["queries"]) == 2  # Two queries in group

        # Check first query has both analysis types
        first_query = result[0]["queries"][0]
        assert "critical_analysis" in first_query
        assert "sql_generation_analysis" in first_query["critical_analysis"]
        assert "sql_execution_analysis" in first_query["critical_analysis"]

        # Verify SQL Generation Analysis
        gen_analysis = first_query["critical_analysis"]["sql_generation_analysis"]
        assert gen_analysis["adherence_score"] == "PASS"
        assert gen_analysis["analysis_details"] == "Query effectively addresses the business requirements with appropriate filtering."
        assert gen_analysis["issues_found"] == []
        assert "Consider adding indexes for better performance" in gen_analysis["recommendations"]

        # Verify SQL Execution Analysis
        exec_analysis = first_query["critical_analysis"]["sql_execution_analysis"]
        assert not exec_analysis["has_errors"]
        assert exec_analysis["error_types"] == []
        assert exec_analysis["status"] == "success"
        assert not exec_analysis["is_empty"]

        # Check second query with errors
        second_query = result[0]["queries"][1]
        gen_analysis_2 = second_query["critical_analysis"]["sql_generation_analysis"]
        exec_analysis_2 = second_query["critical_analysis"]["sql_execution_analysis"]

        assert gen_analysis_2["adherence_score"] == "PARTIAL"
        assert "Potential table reference issue" in gen_analysis_2["issues_found"]

        assert exec_analysis_2["has_errors"]
        assert "DATA_ACCESS_ERROR" in exec_analysis_2["error_types"]
        assert exec_analysis_2["status"] == "error"

    def test_mapping_with_missing_execution_analysis(self, critical_analysis_service, sample_sql_outputs, sample_sql_generation_analyses):
        """Test mapping when only SQL generation analysis is available."""
        # Act
        result = critical_analysis_service._map_critical_analysis_to_sql_outputs(sample_sql_outputs, sample_sql_generation_analyses, None)

        # Assert
        first_query = result[0]["queries"][0]
        assert "critical_analysis" in first_query

        # SQL Generation Analysis should be present
        gen_analysis = first_query["critical_analysis"]["sql_generation_analysis"]
        assert gen_analysis["adherence_score"] == "PASS"

        # SQL Execution Analysis should have default values
        exec_analysis = first_query["critical_analysis"]["sql_execution_analysis"]
        assert not exec_analysis["has_errors"]
        assert exec_analysis["error_details"] == "SQL Execution analysis not available for this query"
        assert exec_analysis["status"] == "unknown"

    def test_mapping_with_missing_generation_analysis(self, critical_analysis_service, sample_sql_outputs, sample_sql_execution_analyses):
        """Test mapping when only SQL execution analysis is available."""
        # Act
        result = critical_analysis_service._map_critical_analysis_to_sql_outputs(sample_sql_outputs, [], sample_sql_execution_analyses)

        # Assert
        first_query = result[0]["queries"][0]
        assert "critical_analysis" in first_query

        # SQL Generation Analysis should have default values
        gen_analysis = first_query["critical_analysis"]["sql_generation_analysis"]
        assert gen_analysis["adherence_score"] == "UNKNOWN"
        assert gen_analysis["analysis_details"] == "SQL Generation analysis not available for this query"

        # SQL Execution Analysis should be present
        exec_analysis = first_query["critical_analysis"]["sql_execution_analysis"]
        assert not exec_analysis["has_errors"]
        assert exec_analysis["status"] == "success"

    def test_empty_critical_analysis_structure(self, critical_analysis_service, sample_sql_outputs):
        """Test adding empty critical analysis structure when analysis fails."""
        # Act
        result = critical_analysis_service._add_empty_critical_analysis_to_sql_outputs(sample_sql_outputs)

        # Assert
        assert len(result) == 1
        for group in result:
            for query in group["queries"]:
                assert "critical_analysis" in query

                # Check SQL Generation Analysis error structure
                gen_analysis = query["critical_analysis"]["sql_generation_analysis"]
                assert gen_analysis["adherence_score"] == "ERROR"
                assert gen_analysis["analysis_details"] == "SQL Generation analysis failed to process"
                assert "Analysis system error" in gen_analysis["issues_found"]
                assert "Contact technical support" in gen_analysis["recommendations"]

                # Check SQL Execution Analysis error structure
                exec_analysis = query["critical_analysis"]["sql_execution_analysis"]
                assert exec_analysis["has_errors"]
                assert exec_analysis["error_details"] == "SQL Execution analysis failed to process"
                assert "ANALYSIS_SYSTEM_ERROR" in exec_analysis["error_types"]
                assert exec_analysis["status"] == "error"

    def test_critical_analysis_structure_completeness(
        self,
        critical_analysis_service,
        sample_sql_outputs,
        sample_sql_generation_analyses,
        sample_sql_execution_analyses,
    ):
        """Test that the critical analysis structure contains all required fields."""
        # Act
        result = critical_analysis_service._map_critical_analysis_to_sql_outputs(sample_sql_outputs, sample_sql_generation_analyses, sample_sql_execution_analyses)

        # Assert
        query = result[0]["queries"][0]
        critical_analysis = query["critical_analysis"]

        # Verify structure contains both components
        assert "sql_generation_analysis" in critical_analysis
        assert "sql_execution_analysis" in critical_analysis

        # Verify SQL Generation Analysis fields
        gen_analysis = critical_analysis["sql_generation_analysis"]
        required_gen_fields = [
            "adherence_score",
            "analysis_details",
            "issues_found",
            "recommendations",
            "scenario",
            "report_type",
        ]
        for field in required_gen_fields:
            assert field in gen_analysis

        # Verify SQL Execution Analysis fields
        exec_analysis = critical_analysis["sql_execution_analysis"]
        required_exec_fields = [
            "has_errors",
            "error_types",
            "error_details",
            "impact_assessment",
            "status",
            "is_empty",
        ]
        for field in required_exec_fields:
            assert field in exec_analysis


if __name__ == "__main__":
    pytest.main([__file__])
