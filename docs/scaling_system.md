# Intelligent Text Scaling System

## Overview

The Intelligent Text Scaling System provides smart numeric value formatting in the Cockpit GenAI service. It applies scaling only to the final answer text while preserving raw data for calculations and visualizations.

## Key Features

### 🎯 **Single Point of Scaling**
- Scaling is applied **only** to the `SummaryResponse.answer` field
- All other data (`calculations`, `chart_data`) remains unscaled
- Ensures consistency and maintainability

### 🕐 **Time Value Protection**
- Years (1900-2099): `2023`, `2024`
- Quarters: `Q1`, `Q2`, `Q3`, `Q4`, `Quarter 1`
- Months: `January`, `Feb`, `Mar`, etc.
- Dates: `01/15/2023`, `2023-01-15`
- **These values are NEVER scaled**

### 💰 **Financial Value Scaling**
- Currency values: `$1,500,000` → `$1.5M`
- Large numbers: `2,500,000` → `2.5M`
- Preserves currency symbols and context
- Only scales values ≥ 1,000

### 📊 **Markdown Table Intelligence**
- Identifies time-related columns by header analysis
- Preserves time columns while scaling numeric columns
- Maintains table structure and formatting

## Architecture

### Components

#### 1. TextScalingService (`app/services/text_scaling_service.py`)
```python
class TextScalingService:
    def scale_answer_text(self, answer_text: str, glossary: List[Dict]) -> Tuple[str, Dict]:
        """
        Apply intelligent scaling to text content.
        Returns: (scaled_text, scaling_metadata)
        """
```

#### 2. Enhanced SummaryResponse (`app/models/query.py`)
```python
class SummaryResponse(BaseModel):
    answer: Optional[str] = None  # Scaled for user display
    chart_data: Optional[str] = None  # Unscaled for accuracy
    scaling_metadata: Optional[Dict[str, Any]] = None  # Scaling details
    raw_data: Optional[Dict[str, Any]] = None  # Original unscaled data
```

#### 3. Updated SummaryService (`app/services/summary_service.py`)
- Integrates `TextScalingService` for answer scaling
- Preserves raw data in `raw_data` field
- Provides detailed scaling metadata

## Scale Types

### Supported Scales (from Glossary)
- **Thousands** (`"thousands"`): Divides by 1,000, adds "K" suffix
- **Millions** (`"millions"`): Divides by 1,000,000, adds "M" suffix (strictly respected)
- **Billions** (`"billions"`): Divides by 1,000,000,000, adds "B" suffix  
- **Absolute** (`"absolute"`): Rounds without suffix
- **Auto-scale** (default when no glossary): Automatically chooses B/M/K based on magnitude

### Scale Behavior
- **Explicit Glossary Scale**: When glossary specifies a scale, it is ALWAYS respected
  - `5,000,000,000` with millions scale → `5,000.00M` (not auto-converted to billions)
  - User's explicit choice takes precedence over readability
- **Auto-scale (no glossary)**: Intelligent scaling based on number magnitude
  - `5,000,000,000` → `5.00B` (billions for readability)
  - `1,500,000` → `1.50M` (millions for readability)

### Scale Detection
```python
# From glossary terms with "Scale" business type
glossary = [
    {"term": "Revenue", "businessType": ["Scale"], "value": "millions"}
]
# Results in millions scaling for ALL values (5,000,000,000 → 5,000.00M)
# Glossary scale is ALWAYS respected - no automatic override to billions
```

## Scaling Metadata

### Structure
```python
scaling_metadata = {
    "primary_scale": "Millions",
    "scaled_values_count": 5,
    "preserved_time_values": ["2023", "Q1", "Q2", "January"],
    "scaled_financial_values": [
        {
            "original": "$1,500,000",
            "scaled": "$1.5M", 
            "value": 1500000
        }
    ],
    "auto_detected_scales": [
        {
            "original": "2,500,000",
            "scaled": "2.5M",
            "value": 2500000
        }
    ]
}
```

### Benefits
- **Transparency**: See exactly what was scaled
- **Debugging**: Identify scaling issues easily
- **Auditability**: Track scaling decisions
- **Analytics**: Understand scaling patterns

## Raw Data Preservation

### Purpose
- **Chart Accuracy**: Visualizations need precise numeric values
- **Follow-up Queries**: Calculations require unscaled data
- **Mathematical Operations**: Accurate arithmetic operations

### Structure
```python
raw_data = {
    "calculations": "Original calculation text with unscaled values",
    "chart_data": "Original chart data with precise numbers",
    "original_answer": "Answer text before any scaling was applied"
}
```

## Implementation Examples

### Basic Financial Scaling
```python
# Input
text = "The revenue is $1,500,000 and profit is $750,000"
glossary = [{"term": "Revenue", "businessType": ["Scale"], "value": "millions"}]

# Output  
scaled_text = "The revenue is $1.50M and profit is $0.75M"
metadata = {
    "primary_scale": "Millions",
    "scaled_values_count": 2,
    "scaled_financial_values": [
        {"original": "$1,500,000", "scaled": "$1.50M", "value": 1500000},
        {"original": "$750,000", "scaled": "$0.75M", "value": 750000}
    ]
}
```

### Explicit Scale Respect
```python
# Input
text = "Market cap is 5,000,000,000"
glossary = [{"term": "Market Cap", "businessType": ["Scale"], "value": "millions"}]

# Output - Millions scale is strictly respected
scaled_text = "Market cap is 5,000.00M"
metadata = {
    "primary_scale": "Millions",
    "scaled_values_count": 1
}

# Compare with auto-scale (no glossary)
text = "Market cap is 5,000,000,000"
glossary = []

# Output - Auto-scale chooses billions for readability  
scaled_text = "Market cap is 5.00B"
metadata = {
    "primary_scale": "Millions",  # Default fallback
    "scaled_values_count": 1
}
```

### Time Value Protection
```python
# Input
text = "In 2023 Q1, revenue was 1500000. In January 2024, it was 2000000."

# Output
scaled_text = "In 2023 Q1, revenue was 1.5M. In January 2024, it was 2.0M."
metadata = {
    "preserved_time_values": ["2023", "Q1", "January", "2024"],
    "scaled_values_count": 2
}
```

### Markdown Table Scaling
```python
# Input
text = """
| Quarter | Year | Revenue | Profit |
|---------|------|---------|--------|
| Q1      | 2023 | 1500000 | 750000 |
| Q2      | 2023 | 1800000 | 900000 |
"""
glossary = [{"term": "Revenue", "businessType": ["Scale"], "value": "millions"}]

# Output - Time columns preserved, numeric columns scaled per glossary
scaled_text = """
| Quarter | Year | Revenue | Profit |
|---------|------|---------|--------|
| Q1      | 2023 | 1.50M   | 0.75M  |
| Q2      | 2023 | 1.80M   | 0.90M  |
"""
```

## Migration from Legacy System

### Before (Multiple Scaling Points) - REMOVED
```python
# Old approach - scaling everywhere (THESE METHODS HAVE BEEN REMOVED)
# df = apply_scaling(df, glossary)  # DataFrame scaling - REMOVED
# response = format_response_with_scaling(response, glossary)  # Response scaling - REMOVED
# calculation = format_large_number(value, scale)  # Individual scaling in LLM input - REMOVED
```

### After (Single Point Scaling)
```python
# New approach - scaling only in answer
scaled_answer, metadata = text_scaling_service.scale_answer_text(answer, glossary)
summary_response.answer = scaled_answer
summary_response.scaling_metadata = metadata
# chart_data, calculations, and LLM input remain unscaled
# format_large_number is NOT invoked in follow-up calculation assembly; all scaling now centralized
# in TextScalingService. Follow-up calculation results are persisted unscaled and later displayed
# with protected years/dates in the answer narrative only.
```

### Benefits of Migration
1. **Consistency**: One scaling rule for all user-facing text
2. **Performance**: Single scaling operation instead of multiple
3. **Accuracy**: Charts and calculations use precise values
4. **Maintainability**: Changes only need updates in one place
5. **Transparency**: Detailed metadata about scaling operations

## Testing

### Test Coverage
- Financial value scaling with currency preservation
- Time value protection across all formats
- Markdown table intelligence with time column detection
- Mixed content with various number formats
- Edge cases and error handling
- Metadata structure and content validation

### Example Test
```python
def test_time_value_preservation():
    service = TextScalingService()
    text = "In 2023 Q1, revenue was 1500000"
    glossary = [{"term": "Revenue", "businessType": ["Scale"], "value": "millions"}]
    
    scaled_text, metadata = service.scale_answer_text(text, glossary)
    
    assert "2023" in scaled_text  # Year preserved
    assert "Q1" in scaled_text    # Quarter preserved
    assert "1.5M" in scaled_text  # Revenue scaled
    assert "2023" in metadata["preserved_time_values"]
```

## Best Practices

### When to Use
✅ **Use intelligent text scaling for:**
- Final answer text in `SummaryResponse.answer`
- User-facing narrative summaries  
- Report generation where business-specified scaling matters

❌ **Do NOT use for:**
- Chart data (`chart_data` field)
- Calculation intermediates (`calculations` field)
- SQL query results
- Mathematical operations
- Follow-up query processing (now explicitly deferred; raw numeric values preserved)

### Scale Guidelines
- **Respect Glossary**: When users specify a scale, always use it exactly
  - Millions scale: All numbers display as "X.XXM" regardless of size
  - Billions scale: All numbers display as "X.XXB" regardless of size
- **Auto-scale Wisely**: When no glossary scale specified, choose most readable format
  - Use intelligent thresholds (100K+ for millions scale)
  - Preserve small numbers to avoid "0.00M" display

### Performance Considerations
- Scaling happens once per response at the final stage
- Regex patterns are optimized for performance
- Time value detection uses efficient overlap checking
- Metadata collection has minimal overhead

### Debugging
- Use `scaling_metadata` to understand what was scaled
- Check `raw_data` for original unscaled content
- Enable debug logging to see scaling decisions
- Test with various numeric formats and time values

## Future Enhancements

### Planned Features
1. **Custom Scale Patterns**: User-defined scaling rules
2. **Localization Support**: Regional number formatting
3. **Advanced Time Detection**: More sophisticated date/time recognition
4. **Context-Aware Scaling**: Different scales for different contexts
5. **Performance Optimization**: Caching and pattern compilation

### Extensibility
The system is designed for easy extension:
- Add new scale types in `Scale` enum
- Extend pattern matching in `TextScalingService`
- Customize metadata collection
- Add new time value patterns
- Implement custom formatting rules
