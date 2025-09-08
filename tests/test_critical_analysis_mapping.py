"""
Test suite for critical analysis mapping functionality.

This module tests the integration of critical analysis results with SQL outputs,
ensuring that each SQL query in the final response includes its corresponding
critical analysis data.
"""

from unittest.mock import MagicMock, patch

import pytest

from app.models.critical_analysis import CriticalAnalysisResult, SQLQueryAnalysis
from app.services.critical_analysis_service import CriticalAnalysisService


class TestCriticalAnalysisMapping:
    """Test cases for critical analysis mapping to SQL outputs."""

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
                        "status": "success",
                        "response": "mock_dataframe",
                        "is_empty": False,
                    },
                ],
            },
            {
                "group_label": "2",
                "queries": [
                    {
                        "sql_query_label": "2.1",
                        "user_query": "Calculate growth rate for Q4 2024",
                        "sql_query": "SELECT (current_revenue - previous_revenue) / previous_revenue * 100 as growth_rate FROM revenue_comparison",
                        "status": "success",
                        "response": "mock_dataframe",
                        "is_empty": False,
                    }
                ],
            },
        ]

    @pytest.fixture
    def sample_sql_query_analyses(self):
        """Create sample SQL query analyses for testing."""
        return [
            SQLQueryAnalysis(
                subquery="Retrieve Net Revenue for Q4 2024 in Canada",
                scenario="Financial Analysis",
                report_type="Quarterly Report",
                sql="SELECT SUM(AMT) as revenue FROM fact_table WHERE country='Canada' AND quarter='Q4 2024'",
                adherence_score="PASS",
                analysis_details="Query effectively addresses the business requirements with appropriate filtering.",
                issues_found=[],
                recommendations=["Consider adding an index on country and quarter columns"],
            ),
            SQLQueryAnalysis(
                subquery="Get volume data for Q4 2024 in Canada",
                scenario="Financial Analysis",
                report_type="Quarterly Report",
                sql="SELECT SUM(VOLUME) as total_volume FROM fact_table WHERE country='Canada' AND quarter='Q4 2024'",
                adherence_score="PARTIAL",
                analysis_details="Query mostly correct but could benefit from additional validation.",
                issues_found=["Missing NULL value handling"],
                recommendations=["Add COALESCE for NULL values", "Consider data validation"],
            ),
            SQLQueryAnalysis(
                subquery="Calculate growth rate for Q4 2024",
                scenario="Financial Analysis",
                report_type="Quarterly Report",
                sql="SELECT (current_revenue - previous_revenue) / previous_revenue * 100 as growth_rate FROM revenue_comparison",
                adherence_score="FAIL",
                analysis_details="Query has significant issues with division by zero handling.",
                issues_found=["Potential division by zero", "Missing error handling"],
                recommendations=["Add NULLIF to prevent division by zero", "Include error handling logic"],
            ),
        ]

    def test_map_critical_analysis_to_sql_outputs_success(self, critical_analysis_service, sample_sql_outputs, sample_sql_query_analyses):
        """Test successful mapping of critical analysis to SQL outputs."""
        # Act
        result = critical_analysis_service._map_critical_analysis_to_sql_outputs(sample_sql_outputs, sample_sql_query_analyses)

        # Assert
        assert len(result) == 2  # Two groups
        assert len(result[0]["queries"]) == 2  # Two queries in first group
        assert len(result[1]["queries"]) == 1  # One query in second group

        # Check first query has critical analysis with both components
        first_query = result[0]["queries"][0]
        assert "critical_analysis" in first_query
        assert "sql_generation_analysis" in first_query["critical_analysis"]
        assert "sql_execution_analysis" in first_query["critical_analysis"]

        # Check SQL Generation Analysis
        gen_analysis = first_query["critical_analysis"]["sql_generation_analysis"]
        assert gen_analysis["adherence_score"] == "PASS"
        assert gen_analysis["analysis_details"] == "Query effectively addresses the business requirements with appropriate filtering."
        assert gen_analysis["issues_found"] == []
        assert len(gen_analysis["recommendations"]) == 1

        # Check SQL Execution Analysis (should have default values since no execution analysis provided)
        exec_analysis = first_query["critical_analysis"]["sql_execution_analysis"]
        assert not exec_analysis["has_errors"]
        assert exec_analysis["error_details"] == "SQL Execution analysis not available for this query"

        # Check second query has critical analysis
        second_query = result[0]["queries"][1]
        assert "critical_analysis" in second_query
        gen_analysis_2 = second_query["critical_analysis"]["sql_generation_analysis"]
        assert gen_analysis_2["adherence_score"] == "PARTIAL"
        assert "Missing NULL value handling" in gen_analysis_2["issues_found"]

        # Check third query has critical analysis
        third_query = result[1]["queries"][0]
        assert "critical_analysis" in third_query
        gen_analysis_3 = third_query["critical_analysis"]["sql_generation_analysis"]
        assert gen_analysis_3["adherence_score"] == "FAIL"
        assert "Potential division by zero" in gen_analysis_3["issues_found"]

    def test_map_critical_analysis_with_missing_analysis(self, critical_analysis_service, sample_sql_outputs):
        """Test mapping when some queries don't have corresponding analysis."""
        # Arrange - Only provide analysis for one query
        partial_analyses = [
            SQLQueryAnalysis(
                subquery="Retrieve Net Revenue for Q4 2024 in Canada",
                scenario="Financial Analysis",
                report_type="Quarterly Report",
                sql="SELECT SUM(AMT) as revenue FROM fact_table WHERE country='Canada' AND quarter='Q4 2024'",
                adherence_score="PASS",
                analysis_details="Query effectively addresses the business requirements.",
                issues_found=[],
                recommendations=[],
            )
        ]

        # Act
        result = critical_analysis_service._map_critical_analysis_to_sql_outputs(sample_sql_outputs, partial_analyses)

        # Assert
        first_query = result[0]["queries"][0]
        gen_analysis = first_query["critical_analysis"]["sql_generation_analysis"]
        assert gen_analysis["adherence_score"] == "PASS"

        # Other queries should have UNKNOWN status
        second_query = result[0]["queries"][1]
        gen_analysis_2 = second_query["critical_analysis"]["sql_generation_analysis"]
        assert gen_analysis_2["adherence_score"] == "UNKNOWN"
        assert gen_analysis_2["analysis_details"] == "SQL Generation analysis not available for this query"

        third_query = result[1]["queries"][0]
        gen_analysis_3 = third_query["critical_analysis"]["sql_generation_analysis"]
        assert gen_analysis_3["adherence_score"] == "UNKNOWN"

    def test_add_empty_critical_analysis_to_sql_outputs(self, critical_analysis_service, sample_sql_outputs):
        """Test adding empty critical analysis structure when analysis fails."""
        # Act
        result = critical_analysis_service._add_empty_critical_analysis_to_sql_outputs(sample_sql_outputs)

        # Assert
        assert len(result) == 2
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

    @pytest.mark.asyncio
    async def test_analyze_and_map_to_sql_outputs_success(self, critical_analysis_service, sample_sql_outputs):
        """Test the full analyze_and_map_to_sql_outputs method."""
        # Arrange
        mock_backend_response = MagicMock()
        mock_analysis_result = CriticalAnalysisResult(
            sql_query_analysis=[
                SQLQueryAnalysis(
                    subquery="Test Query",
                    scenario="Test Scenario",
                    report_type="Test Report",
                    sql="SELECT 1",
                    adherence_score="PASS",
                    analysis_details="Test analysis",
                    issues_found=[],
                    recommendations=[],
                )
            ],
            sql_output_analysis=[],
            overall_assessment="Test assessment",
            critical_issues_count=0,
            warnings_count=0,
            recommendations=[],
            analysis_metadata={},
        )

        # Mock the perform_critical_analysis method
        with patch.object(critical_analysis_service, "perform_critical_analysis", return_value=mock_analysis_result):
            with patch.object(critical_analysis_service, "_format_analysis_as_text", return_value="Test summary"):
                # Act
                updated_sql_outputs, analysis_summary = await critical_analysis_service.analyze_and_map_to_sql_outputs(mock_backend_response, sample_sql_outputs, "test query")

                # Assert
                assert analysis_summary == "Test summary"
                assert len(updated_sql_outputs) == 2
                for group in updated_sql_outputs:
                    for query in group["queries"]:
                        assert "critical_analysis" in query

    @pytest.mark.asyncio
    async def test_analyze_and_map_to_sql_outputs_error_handling(self, critical_analysis_service, sample_sql_outputs):
        """Test error handling in analyze_and_map_to_sql_outputs method."""
        # Arrange
        mock_backend_response = MagicMock()

        # Mock perform_critical_analysis to raise an exception
        with patch.object(critical_analysis_service, "perform_critical_analysis", side_effect=Exception("Test error")):
            # Act
            updated_sql_outputs, analysis_summary = await critical_analysis_service.analyze_and_map_to_sql_outputs(mock_backend_response, sample_sql_outputs, "test query")

            # Assert
            assert "Critical Analysis Error: Test error" in analysis_summary
            assert len(updated_sql_outputs) == 2
            for group in updated_sql_outputs:
                for query in group["queries"]:
                    assert "critical_analysis" in query
                    assert query["critical_analysis"]["adherence_score"] == "ERROR"

    def test_critical_analysis_structure_completeness(self, critical_analysis_service, sample_sql_outputs, sample_sql_query_analyses):
        """Test that all required fields are present in the critical analysis structure."""
        # Act
        result = critical_analysis_service._map_critical_analysis_to_sql_outputs(sample_sql_outputs, sample_sql_query_analyses)

        # Assert
        required_fields = ["adherence_score", "analysis_details", "issues_found", "recommendations", "scenario", "report_type"]

        for group in result:
            for query in group["queries"]:
                critical_analysis = query["critical_analysis"]
                for field in required_fields:
                    assert field in critical_analysis, f"Missing field: {field}"

    def test_query_identification_robustness(self, critical_analysis_service):
        """Test that query identification works with various edge cases."""
        # Arrange
        sql_outputs_with_edge_cases = [
            {
                "group_label": "1",
                "queries": [
                    {
                        "sql_query_label": "1.1",
                        "user_query": "   Retrieve Net Revenue with   extra spaces  ",
                        "sql_query": "SELECT SUM(AMT) as revenue FROM fact_table",
                        "status": "success",
                        "response": "mock_dataframe",
                        "is_empty": False,
                    }
                ],
            }
        ]

        analyses_with_normalized_queries = [
            SQLQueryAnalysis(
                subquery="Retrieve Net Revenue with   extra spaces",  # Slightly different spacing
                scenario="Test",
                report_type="Test",
                sql="SELECT SUM(AMT) as revenue FROM fact_table",
                adherence_score="PASS",
                analysis_details="Test analysis",
                issues_found=[],
                recommendations=[],
            )
        ]

        # Act
        result = critical_analysis_service._map_critical_analysis_to_sql_outputs(sql_outputs_with_edge_cases, analyses_with_normalized_queries)

        # Assert
        query = result[0]["queries"][0]
        assert query["critical_analysis"]["adherence_score"] == "PASS"


if __name__ == "__main__":
    pytest.main([__file__])
