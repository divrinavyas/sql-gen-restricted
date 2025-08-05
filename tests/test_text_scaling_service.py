"""
Unit tests for TextScalingService
Tests intelligent scaling of text content while preserving time-based values.
"""

import pytest

from app.services.text_scaling_service import TextScalingService


class TestTextScalingService:
    """Test cases for TextScalingService"""

    def setup_method(self):
        """Setup test fixtures"""
        self.service = TextScalingService()
        self.sample_glossary = [{"term": "Revenue", "businessType": ["Scale"], "value": "millions"}]
        self.no_scale_glossary = []

    def test_financial_value_scaling(self):
        """Test scaling of financial values with currency symbols"""
        text = "The revenue is $1,500,000 and profit is $750,000"

        scaled_text, metadata = self.service.scale_answer_text(text, self.sample_glossary)

        assert "$1.50M" in scaled_text
        assert "$0.75M" in scaled_text
        assert metadata["scaled_values_count"] == 2
        assert len(metadata["scaled_financial_values"]) == 2

    def test_time_value_preservation(self):
        """Test that years, quarters, months are not scaled"""
        text = "In 2023 Q1, the revenue was 1500000. In January 2024, it was 2000000."

        scaled_text, metadata = self.service.scale_answer_text(text, self.sample_glossary)

        # Time values should be preserved
        assert "2023" in scaled_text
        assert "Q1" in scaled_text
        assert "January" in scaled_text
        assert "2024" in scaled_text

        # Large numbers should be scaled
        assert "1.50M" in scaled_text
        assert "2.00M" in scaled_text

        # Check metadata
        assert "2023" in metadata["preserved_time_uuid_values"]
        assert "Q1" in metadata["preserved_time_uuid_values"]
        assert "January" in metadata["preserved_time_uuid_values"]
        assert "2024" in metadata["preserved_time_uuid_values"]

    def test_large_number_scaling(self):
        """Test scaling of large numbers without currency"""
        text = "The total is 2500000 units and average is 1800000"

        scaled_text, metadata = self.service.scale_answer_text(text, self.sample_glossary)

        assert "2.50M" in scaled_text
        assert "1.80M" in scaled_text
        assert metadata["scaled_values_count"] == 2
        assert len(metadata["auto_detected_scales"]) == 2

    def test_small_numbers_not_scaled(self):
        """Test that small numbers (< 1000) are not scaled"""
        text = "We have 500 items and 750 customers"

        scaled_text, metadata = self.service.scale_answer_text(text, self.sample_glossary)

        assert "500" in scaled_text
        assert "750" in scaled_text
        assert metadata["scaled_values_count"] == 0

    def test_markdown_table_scaling(self):
        """Test scaling within markdown tables while preserving time columns"""
        text = """
        | Region | Year | Revenue | Profit |
        |--------|------|---------|--------|
        | North  | 2023 | 1500000 | 750000 |
        | South  | 2024 | 2000000 | 900000 |
        """

        scaled_text, metadata = self.service.scale_answer_text(text, self.sample_glossary)

        # Year column should not be scaled
        assert "2023" in scaled_text
        assert "2024" in scaled_text

        # Revenue and profit should be scaled
        assert "1.50M" in scaled_text
        assert "0.75M" in scaled_text
        assert "2.00M" in scaled_text
        assert "0.90M" in scaled_text

    def test_mixed_content_scaling(self):
        """Test scaling in mixed content with various number formats"""
        text = """
        The year 2023 showed strong performance:
        - Q1 revenue: $1,500,000
        - Q2 revenue: 1800000
        - Total customers: 2500
        - Market cap: 5000000000
        """

        scaled_text, metadata = self.service.scale_answer_text(text, self.sample_glossary)

        # Time values preserved
        assert "2023" in scaled_text
        assert "Q1" in scaled_text
        assert "Q2" in scaled_text

        # Financial values scaled
        assert "$1.50M" in scaled_text
        assert "1.80M" in scaled_text
        assert "5,000.00M" in scaled_text  # Respects millions scale from glossary

        # Small numbers preserved
        assert "2500" in scaled_text

    def test_empty_text(self):
        """Test handling of empty or None text"""
        empty_text, metadata = self.service.scale_answer_text("", self.sample_glossary)
        assert empty_text == ""
        assert metadata == {}

        none_text, metadata = self.service.scale_answer_text(None, self.sample_glossary)
        assert none_text is None
        assert metadata == {}

    def test_scale_detection_from_glossary(self):
        """Test different scale detection from glossary"""
        billions_glossary = [{"term": "Market Cap", "businessType": ["Scale"], "value": "billions"}]

        text = "Market cap is 5000000000"
        scaled_text, metadata = self.service.scale_answer_text(text, billions_glossary)

        assert "5.00B" in scaled_text
        assert metadata["primary_scale"] == "Billions"

    def test_no_glossary_default_scaling(self):
        """Test default scaling behavior when no glossary provided"""
        text = "Revenue is 1500000"

        scaled_text, metadata = self.service.scale_answer_text(text, [])

        assert "1.50M" in scaled_text  # Should default to millions
        assert metadata["primary_scale"] == "Millions"

    def test_complex_markdown_table_with_time_columns(self):
        """Test complex table with multiple time-related columns"""
        text = """
        | Quarter | Month | Year | Revenue | Growth |
        |---------|-------|------|---------|--------|
        | Q1      | Jan   | 2023 | 1500000 | 250000 |
        | Q2      | Apr   | 2023 | 1800000 | 300000 |
        """

        scaled_text, metadata = self.service.scale_answer_text(text, self.sample_glossary)

        # All time columns should be preserved
        assert "Q1" in scaled_text
        assert "Jan" in scaled_text
        assert "2023" in scaled_text
        assert "Q2" in scaled_text
        assert "Apr" in scaled_text

        # Revenue and growth should be scaled
        assert "1.50M" in scaled_text
        assert "0.25M" in scaled_text
        assert "1.80M" in scaled_text
        assert "0.30M" in scaled_text

    def test_overlap_detection(self):
        """Test that overlapping ranges are properly detected"""
        # Test case where a year like "2023" might be detected as both time and number
        text = "In 2023, revenue was 2023000"

        scaled_text, metadata = self.service.scale_answer_text(text, self.sample_glossary)

        # First 2023 should be preserved as year, second should be scaled
        assert "2023" in scaled_text  # Year preserved
        assert "2.023M" in scaled_text or "2.02M" in scaled_text  # Revenue scaled
        assert "2023" in metadata["preserved_time_uuid_values"]

    def test_uuid_preservation(self):
        """Test that UUID patterns are preserved and not scaled"""
        text = """
        Transaction ID: 550e8400-e29b-41d4-a716-446655440000 has amount 1500000.
        User UUID: 6ba7b810-9dad-11d1-80b4-00c04fd430c8 spent 2000000.
        Order: 123e4567-e89b-12d3-a456-426614174000 total: $3,500,000
        """

        scaled_text, metadata = self.service.scale_answer_text(text, self.sample_glossary)

        # UUIDs should be preserved exactly
        assert "550e8400-e29b-41d4-a716-446655440000" in scaled_text
        assert "6ba7b810-9dad-11d1-80b4-00c04fd430c8" in scaled_text
        assert "123e4567-e89b-12d3-a456-426614174000" in scaled_text

        # Financial amounts should be scaled
        assert "1.50M" in scaled_text
        assert "2.00M" in scaled_text
        assert "$3.50M" in scaled_text

        # Verify UUIDs are in preserved values metadata
        preserved_values = metadata.get("preserved_uuid_values", [])
        assert "550e8400-e29b-41d4-a716-446655440000" in preserved_values
        assert "6ba7b810-9dad-11d1-80b4-00c04fd430c8" in preserved_values
        assert "123e4567-e89b-12d3-a456-426614174000" in preserved_values

    def test_uuid_vs_large_numbers_distinction(self):
        """Test that UUIDs are distinguished from large numbers that should be scaled"""
        text = """
        Valid UUID: 12345678-1234-5678-9012-123456789012
        Large number: 12345678901234567890
        Another UUID: f47ac10b-58cc-4372-a567-0e02b2c3d479
        Financial value: 1234567890
        """

        scaled_text, metadata = self.service.scale_answer_text(text, self.sample_glossary)

        # UUIDs should be preserved
        assert "12345678-1234-5678-9012-123456789012" in scaled_text
        assert "f47ac10b-58cc-4372-a567-0e02b2c3d479" in scaled_text

        # Large numbers should be scaled
        assert "1,234.57M" in scaled_text or "1234.57M" in scaled_text  # Financial value
        # Very large number might be scaled differently based on implementation

        # Check preserved UUIDs in metadata
        preserved_uuids = metadata.get("preserved_uuid_values", [])
        assert len(preserved_uuids) >= 2
        assert "12345678-1234-5678-9012-123456789012" in preserved_uuids
        assert "f47ac10b-58cc-4372-a567-0e02b2c3d479" in preserved_uuids


@pytest.mark.asyncio
class TestTextScalingIntegration:
    """Integration tests for TextScalingService with SummaryService"""

    def test_scaling_metadata_structure(self):
        """Test that scaling metadata has expected structure"""
        service = TextScalingService()
        text = "Revenue of $1,500,000 in 2023 Q1"
        glossary = [{"term": "Revenue", "businessType": ["Scale"], "value": "millions"}]

        scaled_text, metadata = service.scale_answer_text(text, glossary)

        # Check metadata structure
        assert "primary_scale" in metadata
        assert "scaled_values_count" in metadata
        assert "preserved_time_uuid_values" in metadata
        assert "scaled_financial_values" in metadata
        assert "auto_detected_scales" in metadata

        # Check metadata content
        assert isinstance(metadata["scaled_financial_values"], list)
        assert isinstance(metadata["preserved_time_uuid_values"], list)
        assert isinstance(metadata["auto_detected_scales"], list)
        assert isinstance(metadata["scaled_values_count"], int)
        assert metadata["scaled_values_count"] > 0
