"""
Pydantic models for Critical Analysis feature.
This module contains all data structures used for critical analysis of SQL queries and outputs.
"""

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class SQLQueryAnalysis(BaseModel):
    """Analysis result for individual SQL query adherence."""

    subquery: str = Field(..., description="The subquery being analyzed")
    scenario: Optional[str] = Field(None, description="The scenario context")
    report_type: Optional[str] = Field(None, description="The report type context")
    sql: str = Field(..., description="The SQL query being analyzed")
    adherence_score: str = Field(..., description="SQL adherence assessment (PASS/FAIL/PARTIAL)")
    analysis_details: str = Field(..., description="Detailed analysis of SQL adherence")
    issues_found: List[str] = Field(default_factory=list, description="List of specific issues identified")
    recommendations: List[str] = Field(default_factory=list, description="Recommended improvements")


class SQLOutputAnalysis(BaseModel):
    """Analysis result for SQL execution output errors."""

    query_label: str = Field(..., description="Label of the SQL query")
    user_query: str = Field(..., description="Original user query")
    sql_query: str = Field(..., description="The SQL query executed")
    has_errors: bool = Field(..., description="Whether errors were detected")
    error_types: List[str] = Field(default_factory=list, description="Types of errors found")
    error_details: str = Field(..., description="Detailed error analysis")
    impact_assessment: str = Field(..., description="Assessment of error impact on results")
    status: str = Field(..., description="Execution status")
    is_empty: bool = Field(default=False, description="Whether the result set is empty")


class CriticalAnalysisResult(BaseModel):
    """Complete critical analysis result containing both SQL and output analysis."""

    sql_query_analysis: List[SQLQueryAnalysis] = Field(default_factory=list, description="Analysis of SQL query adherence")
    sql_output_analysis: List[SQLOutputAnalysis] = Field(default_factory=list, description="Analysis of SQL execution outputs for errors")
    overall_assessment: str = Field(..., description="Overall quality assessment")
    critical_issues_count: int = Field(default=0, description="Number of critical issues found")
    warnings_count: int = Field(default=0, description="Number of warnings found")
    recommendations: List[str] = Field(default_factory=list, description="High-level recommendations for improvement")
    analysis_metadata: Dict[str, Any] = Field(default_factory=dict, description="Metadata about the analysis process")


class SQLCriticalAnalysis(BaseModel):
    """Combined critical analysis structure for SQL outputs containing both generation and execution analysis."""

    sql_generation_analysis: Optional[Dict[str, Any]] = Field(default_factory=dict, description="Analysis of SQL query adherence to requirements (SQL Generation Analysis)")
    sql_execution_analysis: Optional[Dict[str, Any]] = Field(default_factory=dict, description="Analysis of SQL execution outputs for errors and issues (SQL Execution Analysis)")


class AnalysisPromptData(BaseModel):
    """Data structure for constructing analysis prompts."""

    subquery: str
    scenario: Optional[str] = None
    report_type: Optional[str] = None
    sql: str
    query_label: Optional[str] = None
    user_query: Optional[str] = None
