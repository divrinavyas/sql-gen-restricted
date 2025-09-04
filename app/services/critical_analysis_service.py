"""
Critical Analysis Service for SQL Query and Output Evaluation.
This service provides comprehensive analysis of SQL queries and their execution outputs,
evaluating adherence to requirements and detecting errors or issues.
"""

import asyncio
import json
import time
import traceback
from typing import Any, Dict, List

from app.models.critical_analysis import AnalysisPromptData, CriticalAnalysisResult, SQLOutputAnalysis, SQLQueryAnalysis
from app.services.query_llama import PepXLlama


class CriticalAnalysisService:
    """
    Professional service class for performing critical analysis of SQL queries and outputs.

    This service evaluates:
    1. SQL query adherence to provided subquery, scenario, and report_type context
    2. SQL execution outputs for errors, failures, and empty results

    Uses LLM-powered analysis with Context7-enhanced prompts for accurate evaluation.
    """

    def __init__(self, auth_token: str, logger):
        """
        Initialize the Critical Analysis Service.

        Args:
            auth_token (str): Authentication token for LLM services
            logger: Logger instance for tracking operations
        """
        self.auth_token = auth_token
        self.logger = logger
        self.llm_client = None

    def _initialize_llm_client(self) -> PepXLlama:
        """
        Initialize LLM client with optimized settings for analysis tasks.

        Returns:
            PepXLlama: Configured LLM client instance
        """
        if not self.llm_client:
            self.llm_client = PepXLlama(
                bearer_token=self.auth_token,
                model="llama-3.3-70b-optimized",
                max_token=1500,
                temperature=0.1,  # Low temperature for consistent analysis
                top_n=1,
                logger=self.logger,
            )
        return self.llm_client

    def _create_sql_adherence_prompt(self, analysis_data: AnalysisPromptData) -> str:
        """
        Create a Context7-enhanced prompt for SQL query adherence analysis.

        Args:
            analysis_data (AnalysisPromptData): Data structure containing query context

        Returns:
            str: Formatted prompt for LLM analysis
        """
        prompt = f"""
You are an expert SQL analyst. Analyze whether a SQL query properly adheres to business requirements.

CONTEXT:
- Subquery Intent: {analysis_data.subquery}
- Business Scenario: {analysis_data.scenario or "Not specified"}
- Report Type: {analysis_data.report_type or "Not specified"}

SQL TO ANALYZE:
```sql
{analysis_data.sql}
```

EVALUATION CRITERIA:
1. Does the SQL logically address the subquery intent?
2. Are selected columns relevant to the business question?
3. Does the query align with the specified scenario context?
4. Are appropriate filters/conditions applied for the report type?
5. Are JOINs, WHERE clauses, and aggregate functions used correctly?
6. Will the query produce actionable business insights?

RESPONSE FORMAT:
Return ONLY a valid JSON object with this exact structure:

{{
    "adherence_score": "PASS",
    "analysis_details": "Brief explanation of assessment (2-3 sentences)",
    "issues_found": ["List of specific issues if any"],
    "recommendations": ["List of improvement suggestions if any"]
}}

SCORING:
- PASS: Query fully meets requirements and follows best practices
- PARTIAL: Query mostly correct but has minor issues or inefficiencies
- FAIL: Query has significant problems or doesn't address requirements

Important: Return only the JSON object, no additional text or explanation."""
        return prompt

    def _create_output_error_analysis_prompt(self, output_data: Dict[str, Any]) -> str:
        """
        Create a Context7-enhanced prompt for SQL output error analysis.

        Args:
            output_data (Dict[str, Any]): SQL execution output data

        Returns:
            str: Formatted prompt for LLM analysis
        """
        status = output_data.get("status", "unknown")
        response = output_data.get("response")
        error = output_data.get("error", "")
        is_empty = output_data.get("is_empty", False)
        query_label = output_data.get("sql_query_label", "Unknown")
        user_query = output_data.get("user_query", "Not provided")
        sql_query = output_data.get("sql_query", "Not provided")

        prompt = f"""
You are an expert database analyst. Analyze SQL execution results to identify errors and issues.

EXECUTION CONTEXT:
- Query Label: {query_label}
- User Query: {user_query}
- SQL Query: {sql_query[:200]}...
- Status: {status}
- Is Empty Result: {is_empty}
- Error Message: {error if error else "None"}
- Response Content: {str(response)[:200] + "..." if response and len(str(response)) > 200 else str(response)}

ANALYSIS TASKS:
1. Evaluate execution status (success/failed/unknown)
2. Identify error patterns and root causes
3. Distinguish between "no data found" vs execution failure
4. Assess business impact of any errors

RESPONSE FORMAT:
Return ONLY a valid JSON object with this exact structure:

{{
    "has_errors": true,
    "error_types": ["List of error categories"],
    "error_details": "Comprehensive explanation of issues identified",
    "impact_assessment": "How errors affect business results and reliability"
}}

ERROR CATEGORIES:
- EXECUTION_FAILURE: Query failed to execute
- SYNTAX_ERROR: SQL syntax problems
- DATA_ACCESS_ERROR: Permission or connectivity issues
- EMPTY_RESULT: No data returned (may or may not be an error)
- TIMEOUT_ERROR: Query execution timeout
- RESOURCE_ERROR: Insufficient resources or limits exceeded
- DATA_QUALITY_ISSUE: Unexpected data patterns or values

Important: Return only the JSON object, no additional text or explanation."""
        return prompt

    async def _analyze_sql_adherence_batch(self, sql_data_list: List[AnalysisPromptData]) -> List[SQLQueryAnalysis]:
        """
        Analyze multiple SQL queries for adherence in parallel.

        Args:
            sql_data_list (List[AnalysisPromptData]): List of SQL query data to analyze

        Returns:
            List[SQLQueryAnalysis]: List of analysis results
        """
        if not sql_data_list:
            return []

        self.logger.info(f"Starting batch SQL adherence analysis for {len(sql_data_list)} queries")

        # Create analysis tasks
        tasks = []
        for sql_data in sql_data_list:
            task = self._analyze_single_sql_adherence(sql_data)
            tasks.append(task)

        # Execute all analyses in parallel
        results = await asyncio.gather(*tasks, return_exceptions=True)

        # Process results and handle exceptions
        analysis_results = []
        for i, result in enumerate(results):
            if isinstance(result, Exception):
                self.logger.error(f"Error analyzing SQL query {i}: {result}")
                # Create fallback analysis for failed cases
                fallback_analysis = SQLQueryAnalysis(
                    subquery=sql_data_list[i].subquery,
                    scenario=sql_data_list[i].scenario,
                    report_type=sql_data_list[i].report_type,
                    sql=sql_data_list[i].sql,
                    adherence_score="FAIL",
                    analysis_details=f"Analysis failed due to technical error: {str(result)}",
                    issues_found=["Technical analysis failure"],
                    recommendations=["Re-run analysis with corrected configuration"],
                )
                analysis_results.append(fallback_analysis)
            else:
                analysis_results.append(result)

        self.logger.info(f"Completed batch SQL adherence analysis with {len(analysis_results)} results")
        return analysis_results

    async def _analyze_single_sql_adherence(self, sql_data: AnalysisPromptData) -> SQLQueryAnalysis:
        """
        Analyze a single SQL query for adherence.

        Args:
            sql_data (AnalysisPromptData): SQL query data to analyze

        Returns:
            SQLQueryAnalysis: Analysis result
        """
        try:
            llm_client = self._initialize_llm_client()
            prompt = self._create_sql_adherence_prompt(sql_data)

            self.logger.debug(f"Analyzing SQL adherence for subquery: {sql_data.subquery[:50]}...")

            # Get LLM analysis
            response = await llm_client.invoke(prompt)
            response_content = response.get("choices", [{}])[0].get("message", {}).get("content", "")

            # Parse JSON response with improved extraction
            try:
                # Method 1: Try direct JSON parsing first
                analysis_data = json.loads(response_content.strip())
            except (json.JSONDecodeError, ValueError):
                try:
                    # Method 2: Extract JSON from response (in case there's extra text)
                    json_start = response_content.find("{")
                    json_end = response_content.rfind("}") + 1
                    if json_start >= 0 and json_end > json_start:
                        json_content = response_content[json_start:json_end]
                        analysis_data = json.loads(json_content)
                    else:
                        raise ValueError("No valid JSON found in response")
                except (json.JSONDecodeError, ValueError) as e:
                    self.logger.warning(f"Failed to parse JSON response: {e}. Response content: {response_content[:200]}...")
                    # Method 3: Use fallback parsing
                    analysis_data = self._parse_text_response(response_content)

            # Create structured result
            return SQLQueryAnalysis(
                subquery=sql_data.subquery,
                scenario=sql_data.scenario,
                report_type=sql_data.report_type,
                sql=sql_data.sql,
                adherence_score=analysis_data.get("adherence_score", "FAIL"),
                analysis_details=analysis_data.get("analysis_details", "Analysis completed"),
                issues_found=analysis_data.get("issues_found", []),
                recommendations=analysis_data.get("recommendations", []),
            )

        except Exception as e:
            self.logger.error(f"Error in SQL adherence analysis: {e}")
            return SQLQueryAnalysis(
                subquery=sql_data.subquery,
                scenario=sql_data.scenario,
                report_type=sql_data.report_type,
                sql=sql_data.sql,
                adherence_score="FAIL",
                analysis_details=f"Technical analysis error: {str(e)}",
                issues_found=["Analysis system error"],
                recommendations=["Contact technical support"],
            )

    async def _analyze_output_errors_batch(self, output_data_list: List[Dict[str, Any]]) -> List[SQLOutputAnalysis]:
        """
        Analyze multiple SQL outputs for errors in parallel.

        Args:
            output_data_list (List[Dict[str, Any]]): List of SQL output data to analyze

        Returns:
            List[SQLOutputAnalysis]: List of analysis results
        """
        if not output_data_list:
            return []

        self.logger.info(f"Starting batch SQL output error analysis for {len(output_data_list)} outputs")

        # Create analysis tasks
        tasks = []
        for output_data in output_data_list:
            task = self._analyze_single_output_errors(output_data)
            tasks.append(task)

        # Execute all analyses in parallel
        results = await asyncio.gather(*tasks, return_exceptions=True)

        # Process results and handle exceptions
        analysis_results = []
        for i, result in enumerate(results):
            if isinstance(result, Exception):
                self.logger.error(f"Error analyzing SQL output {i}: {result}")
                # Create fallback analysis for failed cases
                output_data = output_data_list[i]
                fallback_analysis = SQLOutputAnalysis(
                    query_label=output_data.get("sql_query_label", "Unknown"),
                    user_query=output_data.get("user_query", "Unknown"),
                    sql_query=output_data.get("sql_query", "Unknown"),
                    has_errors=True,
                    error_types=["ANALYSIS_FAILURE"],
                    error_details=f"Critical analysis system error: {str(result)}",
                    impact_assessment="Unable to assess due to analysis failure",
                    status=output_data.get("status", "unknown"),
                    is_empty=output_data.get("is_empty", False),
                )
                analysis_results.append(fallback_analysis)
            else:
                analysis_results.append(result)

        self.logger.info(f"Completed batch SQL output error analysis with {len(analysis_results)} results")
        return analysis_results

    async def _analyze_single_output_errors(self, output_data: Dict[str, Any]) -> SQLOutputAnalysis:
        """
        Analyze a single SQL output for errors.

        Args:
            output_data (Dict[str, Any]): SQL output data to analyze

        Returns:
            SQLOutputAnalysis: Analysis result
        """
        try:
            llm_client = self._initialize_llm_client()
            prompt = self._create_output_error_analysis_prompt(output_data)

            query_label = output_data.get("sql_query_label", "Unknown")
            self.logger.debug(f"Analyzing SQL output errors for query: {query_label}")

            # Get LLM analysis
            response = await llm_client.invoke(prompt)
            response_content = response.get("choices", [{}])[0].get("message", {}).get("content", "")

            # Parse JSON response with improved extraction
            try:
                # Method 1: Try direct JSON parsing first
                analysis_data = json.loads(response_content.strip())
            except (json.JSONDecodeError, ValueError):
                try:
                    # Method 2: Extract JSON from response (in case there's extra text)
                    json_start = response_content.find("{")
                    json_end = response_content.rfind("}") + 1
                    if json_start >= 0 and json_end > json_start:
                        json_content = response_content[json_start:json_end]
                        analysis_data = json.loads(json_content)
                    else:
                        raise ValueError("No valid JSON found in response")
                except (json.JSONDecodeError, ValueError) as e:
                    self.logger.warning(f"Failed to parse JSON response: {e}. Response content: {response_content[:200]}...")
                    # Method 3: Use fallback parsing for error analysis
                    analysis_data = self._parse_text_response(response_content, is_error_analysis=True)

            # Create structured result
            return SQLOutputAnalysis(
                query_label=output_data.get("sql_query_label", "Unknown"),
                user_query=output_data.get("user_query", "Unknown"),
                sql_query=output_data.get("sql_query", "Unknown"),
                has_errors=analysis_data.get("has_errors", False),
                error_types=analysis_data.get("error_types", []),
                error_details=analysis_data.get("error_details", "No detailed analysis available"),
                impact_assessment=analysis_data.get("impact_assessment", "Impact assessment not available"),
                status=output_data.get("status", "unknown"),
                is_empty=output_data.get("is_empty", False),
            )

        except Exception as e:
            self.logger.error(f"Error in SQL output error analysis: {e}")
            return SQLOutputAnalysis(
                query_label=output_data.get("sql_query_label", "Unknown"),
                user_query=output_data.get("user_query", "Unknown"),
                sql_query=output_data.get("sql_query", "Unknown"),
                has_errors=True,
                error_types=["ANALYSIS_SYSTEM_ERROR"],
                error_details=f"Critical error in analysis system: {str(e)}",
                impact_assessment="Cannot assess impact due to system error",
                status=output_data.get("status", "unknown"),
                is_empty=output_data.get("is_empty", False),
            )

    def _parse_text_response(self, response_text: str, is_error_analysis: bool = False) -> Dict[str, Any]:
        """
        Fallback parser for non-JSON LLM responses.

        Args:
            response_text (str): LLM response text
            is_error_analysis (bool): Whether this is for error analysis or SQL adherence

        Returns:
            Dict[str, Any]: Parsed response data
        """
        if is_error_analysis:
            # Simple parsing for error analysis
            has_errors = any(keyword in response_text.lower() for keyword in ["error", "failed", "problem", "issue"])
            return {
                "has_errors": has_errors,
                "error_types": ["PARSING_FALLBACK"],
                "error_details": response_text[:500] + "..." if len(response_text) > 500 else response_text,
                "impact_assessment": "Analysis using fallback parsing - review manually",
            }
        else:
            # Simple parsing for SQL adherence
            if any(keyword in response_text.lower() for keyword in ["pass", "good", "correct", "appropriate"]):
                score = "PASS"
            elif any(keyword in response_text.lower() for keyword in ["fail", "wrong", "incorrect", "inappropriate"]):
                score = "FAIL"
            else:
                score = "PARTIAL"

            return {
                "adherence_score": score,
                "analysis_details": response_text[:300] + "..." if len(response_text) > 300 else response_text,
                "issues_found": ["Fallback parsing used"],
                "recommendations": ["Review analysis manually"],
            }

    def _extract_sql_data_from_backend_response(self, backend_response) -> List[AnalysisPromptData]:
        """
        Extract SQL query data from backend response for analysis.

        Args:
            backend_response: Backend response object containing SQL query data

        Returns:
            List[AnalysisPromptData]: List of SQL data for analysis
        """
        sql_data_list = []

        try:
            sql_query_data = backend_response.data.sql_query
            if not sql_query_data or sql_query_data.get("code", 200) != 200:
                self.logger.warning("No valid SQL query data found in backend response")
                return sql_data_list

            sql_queries_groups = sql_query_data.get("response", {})
            scenario = backend_response.data.scenario

            for group_label, group_info in sql_queries_groups.items():
                sql_queries = group_info.get("sql_response", [])
                for query_obj in sql_queries:
                    if query_obj.get("type") == "sql":
                        sql_data = AnalysisPromptData(
                            subquery=query_obj.get("subquery", ""),
                            scenario=scenario,
                            report_type=group_info.get("REPORT_TYPE"),
                            sql=query_obj.get("sql", ""),
                            query_label=query_obj.get("label"),
                            user_query=query_obj.get("subquery"),
                        )
                        sql_data_list.append(sql_data)

            self.logger.info(f"Extracted {len(sql_data_list)} SQL queries for analysis")

        except Exception as e:
            self.logger.error(f"Error extracting SQL data from backend response: {e}")
            traceback.print_exc()

        return sql_data_list

    async def perform_critical_analysis(self, backend_response, sql_outputs: List[Dict[str, Any]]) -> CriticalAnalysisResult:
        """
        Perform comprehensive critical analysis of SQL queries and outputs.

        Args:
            backend_response: Backend response containing SQL query definitions
            sql_outputs (List[Dict[str, Any]]): List of SQL execution outputs

        Returns:
            CriticalAnalysisResult: Complete analysis results
        """
        start_time = time.time()
        self.logger.info("Starting comprehensive critical analysis")

        try:
            # Extract SQL query data for analysis
            sql_data_list = self._extract_sql_data_from_backend_response(backend_response)

            # Phase 1: Analyze SQL query adherence in parallel
            self.logger.info("Phase 1: Analyzing SQL query adherence")
            sql_query_analyses = await self._analyze_sql_adherence_batch(sql_data_list)

            # Phase 2: Analyze SQL output errors in parallel
            self.logger.info("Phase 2: Analyzing SQL output errors")
            sql_output_analyses = await self._analyze_output_errors_batch(sql_outputs)

            # Generate overall assessment
            overall_assessment = self._generate_overall_assessment(sql_query_analyses, sql_output_analyses)

            # Count issues
            critical_issues = sum(1 for analysis in sql_query_analyses if analysis.adherence_score == "FAIL")
            critical_issues += sum(1 for analysis in sql_output_analyses if analysis.has_errors)

            warnings = sum(1 for analysis in sql_query_analyses if analysis.adherence_score == "PARTIAL")

            # Generate high-level recommendations
            recommendations = self._generate_recommendations(sql_query_analyses, sql_output_analyses)

            # Create final result
            result = CriticalAnalysisResult(
                sql_query_analysis=sql_query_analyses,
                sql_output_analysis=sql_output_analyses,
                overall_assessment=overall_assessment,
                critical_issues_count=critical_issues,
                warnings_count=warnings,
                recommendations=recommendations,
                analysis_metadata={
                    "analysis_duration_seconds": round(time.time() - start_time, 2),
                    "queries_analyzed": len(sql_query_analyses),
                    "outputs_analyzed": len(sql_output_analyses),
                    "timestamp": time.time(),
                    "llm_model_used": "llama-3.3-70b-optimized",
                },
            )

            self.logger.info(f"Critical analysis completed in {result.analysis_metadata['analysis_duration_seconds']}s")
            self.logger.info(f"Results: {critical_issues} critical issues, {warnings} warnings")

            return result

        except Exception as e:
            self.logger.error(f"Critical error in analysis process: {e}")
            traceback.print_exc()

            # Return fallback result
            return CriticalAnalysisResult(
                sql_query_analysis=[],
                sql_output_analysis=[],
                overall_assessment=f"Critical analysis failed due to system error: {str(e)}",
                critical_issues_count=1,
                warnings_count=0,
                recommendations=["Contact technical support to resolve analysis system issues"],
                analysis_metadata={"analysis_duration_seconds": round(time.time() - start_time, 2), "error": str(e), "timestamp": time.time()},
            )

    def _generate_overall_assessment(self, sql_analyses: List[SQLQueryAnalysis], output_analyses: List[SQLOutputAnalysis]) -> str:
        """
        Generate an overall assessment based on all analyses.

        Args:
            sql_analyses (List[SQLQueryAnalysis]): SQL query analysis results
            output_analyses (List[SQLOutputAnalysis]): SQL output analysis results

        Returns:
            str: Overall assessment summary
        """
        total_queries = len(sql_analyses)
        total_outputs = len(output_analyses)

        if total_queries == 0 and total_outputs == 0:
            return "No data available for analysis"

        # Count SQL adherence results
        sql_pass = sum(1 for a in sql_analyses if a.adherence_score == "PASS")
        sql_partial = sum(1 for a in sql_analyses if a.adherence_score == "PARTIAL")
        sql_fail = sum(1 for a in sql_analyses if a.adherence_score == "FAIL")

        # Count output errors
        output_errors = sum(1 for a in output_analyses if a.has_errors)
        output_success = total_outputs - output_errors

        # Generate assessment
        assessment_parts = []

        if total_queries > 0:
            sql_quality = self._get_sql_quality_rating(sql_fail, sql_partial)
            assessment_parts.append(f"SQL Quality: {sql_quality} ({sql_pass} pass, {sql_partial} partial, {sql_fail} fail out of {total_queries})")

        if total_outputs > 0:
            execution_quality = self._get_execution_quality_rating(output_errors)
            assessment_parts.append(f"Execution Quality: {execution_quality} ({output_success} successful, {output_errors} errors out of {total_outputs})")

        # Overall recommendation
        overall = self._get_overall_recommendation(sql_fail, output_errors)

        return f"{overall}. {' | '.join(assessment_parts)}"

    def _get_sql_quality_rating(self, sql_fail: int, sql_partial: int) -> str:
        """Get SQL quality rating based on failure and partial counts."""
        if sql_fail == 0 and sql_partial <= 1:
            return "EXCELLENT"
        elif sql_fail <= 1:
            return "GOOD"
        else:
            return "POOR"

    def _get_execution_quality_rating(self, output_errors: int) -> str:
        """Get execution quality rating based on error count."""
        if output_errors == 0:
            return "EXCELLENT"
        elif output_errors <= 1:
            return "GOOD"
        else:
            return "POOR"

    def _get_overall_recommendation(self, sql_fail: int, output_errors: int) -> str:
        """Get overall system recommendation based on failures and errors."""
        if sql_fail == 0 and output_errors == 0:
            return "System is performing well with high-quality queries and reliable execution"
        elif sql_fail <= 1 and output_errors <= 1:
            return "System is performing adequately with minor issues that should be addressed"
        else:
            return "System has significant issues requiring immediate attention"

    def _generate_recommendations(self, sql_analyses: List[SQLQueryAnalysis], output_analyses: List[SQLOutputAnalysis]) -> List[str]:
        """
        Generate high-level recommendations based on analysis results.

        Args:
            sql_analyses (List[SQLQueryAnalysis]): SQL query analysis results
            output_analyses (List[SQLOutputAnalysis]): SQL output analysis results

        Returns:
            List[str]: List of actionable recommendations
        """
        recommendations = []

        # SQL-related recommendations
        sql_failures = [a for a in sql_analyses if a.adherence_score == "FAIL"]
        if sql_failures:
            recommendations.append(f"Review and fix {len(sql_failures)} SQL queries with adherence failures")

        sql_partials = [a for a in sql_analyses if a.adherence_score == "PARTIAL"]
        if sql_partials:
            recommendations.append(f"Optimize {len(sql_partials)} SQL queries with partial adherence")

        # Output-related recommendations
        error_outputs = [a for a in output_analyses if a.has_errors]
        if error_outputs:
            error_types = set()
            for analysis in error_outputs:
                error_types.update(analysis.error_types)
            recommendations.append(f"Address {len(error_outputs)} execution errors (types: {', '.join(list(error_types)[:3])})")

        # General recommendations
        if len(sql_analyses) > 0 and len(output_analyses) > 0:
            success_rate = (len([a for a in sql_analyses if a.adherence_score == "PASS"]) + len([a for a in output_analyses if not a.has_errors])) / (
                len(sql_analyses) + len(output_analyses)
            )

            if success_rate < 0.8:
                recommendations.append("Consider implementing additional validation and testing processes")

        if not recommendations:
            recommendations.append("System is performing well - maintain current quality standards")

        return recommendations

    def _format_analysis_as_text(self, analysis_result: CriticalAnalysisResult) -> str:
        """
        Format the critical analysis result as a comprehensive text summary.

        Args:
            analysis_result (CriticalAnalysisResult): Structured analysis result

        Returns:
            str: Formatted text summary of the analysis
        """
        lines = []

        # Header
        lines.append("=== CRITICAL ANALYSIS SUMMARY ===")
        lines.append("")

        # Overall Assessment
        lines.append(f"Overall Assessment: {analysis_result.overall_assessment}")
        lines.append("")

        # Key Metrics
        lines.append("Key Metrics:")
        lines.append(f"• Critical Issues: {analysis_result.critical_issues_count}")
        lines.append(f"• Warnings: {analysis_result.warnings_count}")
        lines.append(f"• Queries Analyzed: {analysis_result.analysis_metadata.get('queries_analyzed', 0)}")
        lines.append(f"• Outputs Analyzed: {analysis_result.analysis_metadata.get('outputs_analyzed', 0)}")
        lines.append("")

        # SQL Query Analysis Summary
        if analysis_result.sql_query_analysis:
            lines.append("SQL Query Analysis:")
            for i, sql_analysis in enumerate(analysis_result.sql_query_analysis, 1):
                lines.append(f"  {i}. {sql_analysis.subquery[:60]}...")
                lines.append(f"     Status: {sql_analysis.adherence_score}")
                lines.append(f"     Details: {sql_analysis.analysis_details}")
                if sql_analysis.issues_found:
                    lines.append(f"     Issues: {', '.join(sql_analysis.issues_found)}")
                lines.append("")

        # SQL Output Analysis Summary
        if analysis_result.sql_output_analysis:
            error_outputs = [a for a in analysis_result.sql_output_analysis if a.has_errors]
            if error_outputs:
                lines.append("Execution Errors:")
                for i, output_analysis in enumerate(error_outputs, 1):
                    lines.append(f"  {i}. {output_analysis.query_label}")
                    lines.append(f"     Error Types: {', '.join(output_analysis.error_types)}")
                    lines.append(f"     Details: {output_analysis.error_details}")
                    lines.append("")

        # Recommendations
        if analysis_result.recommendations:
            lines.append("Recommendations:")
            for i, recommendation in enumerate(analysis_result.recommendations, 1):
                lines.append(f"  {i}. {recommendation}")
            lines.append("")

        # Analysis Info
        duration = analysis_result.analysis_metadata.get("analysis_duration_seconds", 0)
        lines.append(f"Analysis completed in {duration}s using {analysis_result.analysis_metadata.get('llm_model_used', 'N/A')}")

        return "\n".join(lines)

    async def analyze_query_execution(self, backend_response, sql_outputs: List[Dict[str, Any]], user_query: str = None) -> str:
        """
        Main interface method for analyzing query execution.

        This method serves as the primary entry point for the critical analysis service,
        providing a clean interface that matches the controller's expectations.
        Based on Context7 FastAPI best practices for service method naming.

        Args:
            backend_response: Backend response containing SQL query definitions
            sql_outputs (List[Dict[str, Any]]): List of SQL execution outputs
            user_query (str, optional): Original user query for additional context

        Returns:
            str: Critical analysis summary as formatted text
        """
        self.logger.info(f"Starting query execution analysis for user query: {user_query[:50] if user_query else 'N/A'}...")

        try:
            # Get the structured analysis result
            analysis_result = await self.perform_critical_analysis(backend_response, sql_outputs)

            # Convert to formatted text summary
            return self._format_analysis_as_text(analysis_result)

        except Exception as e:
            self.logger.error(f"Critical analysis failed: {e}")
            return f"Critical Analysis Error: {str(e)}"
