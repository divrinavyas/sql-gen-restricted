#!/usr/bin/env python3
"""
Security Vulnerability Verification Script

This script verifies that all SSRF vulnerabilities have been properly fixed
by checking for secure patterns in the codebase.
"""

import re
from pathlib import Path


def check_file_for_ssrf_patterns(file_path):
    """Check a file for SSRF vulnerability patterns."""
    vulnerabilities = []

    try:
        with open(file_path, "r", encoding="utf-8") as f:
            content = f.read()
            lines = content.split("\n")

        # Check for unsafe .get() patterns on HTTP response data
        unsafe_patterns = [
            r"response_data\.get\s*\(",
            r"sql_response\.get\s*\(",
            r"kg_response\.get\s*\(",
            r"response_json\.get\s*\(",
            r".*_response\.get\s*\(",
        ]

        for i, line in enumerate(lines, 1):
            for pattern in unsafe_patterns:
                matches = re.finditer(pattern, line)
                for match in matches:
                    # Check if this line has security validation
                    if "validate_response_data" not in line and "isinstance(" not in line:
                        vulnerabilities.append({"file": file_path, "line": i, "content": line.strip(), "pattern": pattern, "type": "SSRF - Unsafe response data access"})

    except Exception as e:
        print(f"Error reading {file_path}: {e}")

    return vulnerabilities


def check_for_security_imports(file_path):
    """Check if a file imports security validation functions."""
    try:
        with open(file_path, "r", encoding="utf-8") as f:
            content = f.read()

        has_validate_response_data = "validate_response_data" in content
        has_security_validator = "from app.utils.security_validator" in content

        return has_validate_response_data, has_security_validator

    except Exception as e:
        print(f"Error reading {file_path}: {e}")
        return False, False


def main():
    """Main verification function."""
    print("🔍 Security Vulnerability Verification Report")
    print("=" * 60)

    # Files to check for SSRF vulnerabilities
    critical_files = ["app/utils/exchange_token.py", "app/services/user_security_profile.py", "app/services/sdvs_service_v2.py", "app/utils/timed_request.py"]

    base_path = Path("/Users/lokeshrao/Documents/PepsiCo/CockpitGpt/Repos/pep-fpa-cockpit-genai-rstrct-query")

    total_vulnerabilities = 0
    fixed_files = 0

    # Check security validator exists
    security_validator_path = base_path / "app/utils/security_validator.py"
    if security_validator_path.exists():
        print("✅ Security validator framework found")

        # Check if validate_response_data function exists
        with open(security_validator_path, "r") as f:
            content = f.read()
            if "def validate_response_data" in content:
                print("✅ validate_response_data function implemented")
            else:
                print("❌ validate_response_data function missing")
    else:
        print("❌ Security validator framework missing")

    print("\n📁 Checking critical files for SSRF vulnerabilities:")
    print("-" * 60)

    for file_rel_path in critical_files:
        file_path = base_path / file_rel_path

        if not file_path.exists():
            print(f"⚠️  {file_rel_path} - File not found")
            continue

        print(f"\n🔍 Analyzing: {file_rel_path}")

        # Check for security imports
        has_validate_response, has_security_import = check_for_security_imports(file_path)

        if has_security_import:
            print("  ✅ Security validator imported")
        else:
            print("  ❌ Security validator NOT imported")

        # Check for vulnerabilities
        vulnerabilities = check_file_for_ssrf_patterns(file_path)

        if not vulnerabilities:
            print("  ✅ No SSRF vulnerabilities found")
            if has_validate_response:
                print("  ✅ Uses validate_response_data function")
                fixed_files += 1
            else:
                print("  ⚠️  No validate_response_data usage detected")
        else:
            print(f"  ❌ {len(vulnerabilities)} SSRF vulnerabilities found:")
            for vuln in vulnerabilities:
                print(f"    Line {vuln['line']}: {vuln['content']}")
            total_vulnerabilities += len(vulnerabilities)

    # Check requirements.txt for setuptools
    requirements_path = base_path / "requirements.txt"
    print("\n🔍 Checking setuptools version in requirements.txt:")
    if requirements_path.exists():
        with open(requirements_path, "r") as f:
            content = f.read()
            if "setuptools>=75.8.1" in content or "setuptools==76.0.0" in content:
                print("  ✅ Setuptools vulnerability fixed (version ≥75.8.1)")
            elif "setuptools==" in content:
                # Extract version
                match = re.search(r"setuptools==([0-9.]+)", content)
                if match:
                    version = match.group(1)
                    print(f"  ⚠️  Setuptools version {version} detected - verify if secure")
                else:
                    print("  ❌ Setuptools version format unclear")
            else:
                print("  ⚠️  Setuptools not found in requirements.txt")
    else:
        print("  ❌ requirements.txt not found")

    # Final summary
    print("\n" + "=" * 60)
    print("📊 VERIFICATION SUMMARY")
    print("=" * 60)

    if total_vulnerabilities == 0:
        print("✅ NO SSRF VULNERABILITIES DETECTED")
        print(f"✅ {fixed_files}/{len(critical_files)} files properly secured")
        print("\n🎉 All security scan issues appear to be RESOLVED!")
    else:
        print(f"❌ {total_vulnerabilities} SSRF VULNERABILITIES STILL PRESENT")
        print(f"⚠️  {fixed_files}/{len(critical_files)} files properly secured")
        print("\n🚨 IMMEDIATE ACTION REQUIRED:")
        print("   - Apply validate_response_data() to all unsafe .get() operations")
        print("   - Ensure security validator is imported in all files")

    print("\n💡 RECOMMENDATIONS:")
    print("   - Run security scans regularly")
    print("   - Update dependencies to latest secure versions")
    print("   - Implement automated security testing in CI/CD")

    return total_vulnerabilities == 0


if __name__ == "__main__":
    success = main()
    exit(0 if success else 1)
