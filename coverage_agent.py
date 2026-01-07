"""
Coverage Analysis Agent for Chip Verification
"""

import json
import sys
import os
import argparse
import asyncio
from pathlib import Path
from typing import Dict, List, Any, Optional
import re
from collections import defaultdict

# Load environment variables
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass


class CoverageParser:
    """Parses functional coverage reports and extracts structured data"""
    
    def __init__(self):
        self.data = {
            "design": "",
            "overall_coverage": 0.0,
            "covergroups": [],
            "uncovered_bins": [],
            "cross_coverage": []
        }
    
    def parse_report(self, report_text: str) -> Dict[str, Any]:
        """Parse coverage report text into structured format"""
        lines = report_text.strip().split('\n')
        
        # Extract design name
        for line in lines:
            if line.startswith("Design:"):
                self.data["design"] = line.split(":", 1)[1].strip()
                break
        
        # Extract overall coverage
        for line in lines:
            if "Overall Coverage:" in line:
                match = re.search(r'([\d.]+)%', line)
                if match:
                    self.data["overall_coverage"] = float(match.group(1))
        
        # Parse covergroups
        self._parse_covergroups(lines)
        
        # Parse cross coverage
        self._parse_cross_coverage(lines)
        
        return self.data
    
    def _parse_covergroups(self, lines: List[str]):
        """Parse individual covergroups and their bins"""
        i = 0
        while i < len(lines):
            line = lines[i].strip()
            
            if line.startswith("Covergroup:"):
                cg_name = line.split(":", 1)[1].strip()
                i += 1
                
                # Get coverage percentage
                if i < len(lines) and "Coverage:" in lines[i]:
                    cov_match = re.search(r'([\d.]+)%', lines[i])
                    cg_coverage = float(cov_match.group(1)) if cov_match else 0.0
                    i += 1
                else:
                    cg_coverage = 0.0
                
                covergroup = {
                    "name": cg_name,
                    "coverage": cg_coverage,
                    "coverpoints": []
                }
                
                # Parse coverpoints and bins
                current_cp = None
                while i < len(lines):
                    line = lines[i].strip()
                    
                    if line.startswith("---") or line.startswith("==="):
                        break
                    
                    if line.startswith("Coverpoint:"):
                        if current_cp:
                            covergroup["coverpoints"].append(current_cp)
                        cp_name = line.split(":", 1)[1].strip()
                        current_cp = {"name": cp_name, "bins": []}
                    
                    elif line.startswith("bin ") and current_cp:
                        self._parse_bin(line, current_cp, cg_name)
                    
                    i += 1
                
                if current_cp:
                    covergroup["coverpoints"].append(current_cp)
                
                self.data["covergroups"].append(covergroup)
            
            i += 1
    
    def _parse_bin(self, line: str, coverpoint: Dict, cg_name: str):
        """Parse a single bin line"""
        # Match patterns like: bin small[0:255] hits: 1523 covered
        match = re.match(r'bin\s+(\w+)(\[[\d:\]]+\])?\s+hits:\s+(\d+)\s+(covered|UNCOVERED)', line)
        
        if match:
            bin_name = match.group(1)
            bin_range = match.group(2) if match.group(2) else ""
            hits = int(match.group(3))
            is_covered = match.group(4) == "covered"
            
            bin_data = {
                "name": bin_name,
                "range": bin_range,
                "hits": hits,
                "covered": is_covered
            }
            
            coverpoint["bins"].append(bin_data)
            
            # Track uncovered bins
            if not is_covered:
                self.data["uncovered_bins"].append({
                    "covergroup": cg_name,
                    "coverpoint": coverpoint["name"],
                    "bin": f"{bin_name}{bin_range}"
                })
    
    def _parse_cross_coverage(self, lines: List[str]):
        """Parse cross-coverage sections"""
        i = 0
        while i < len(lines):
            line = lines[i].strip()
            
            if line.startswith("Cross Coverage:"):
                cross_name = line.split(":", 1)[1].strip()
                i += 1
                
                # Get coverage percentage
                cov_match = re.search(r'([\d.]+)%', lines[i]) if i < len(lines) else None
                cross_coverage = float(cov_match.group(1)) if cov_match else 0.0
                i += 1
                
                uncovered = []
                
                # Parse cross bins
                while i < len(lines):
                    line = lines[i].strip()
                    
                    if line.startswith("---") or line.startswith("==="):
                        break
                    
                    # Match patterns like: <small, wrap> hits: 0 UNCOVERED
                    if "UNCOVERED" in line:
                        match = re.match(r'(<[^>]+>)\s+hits:', line)
                        if match:
                            uncovered.append(match.group(1))
                    
                    i += 1
                
                self.data["cross_coverage"].append({
                    "name": cross_name,
                    "coverage": cross_coverage,
                    "uncovered": uncovered
                })
            
            i += 1


class ClaudeAPIClient:
    """Client for Anthropic Claude API with improved error handling"""
    
    def __init__(self, api_key: Optional[str] = None):
        self.api_key = api_key or os.getenv("ANTHROPIC_API_KEY")
        self.demo_mode = False
        self.api_unavailable = False
        
        if not self.api_key:
            print("\n⚠️  No API key found - Running in DEMO mode")
            print("   To use real AI suggestions:")
            print("   1. Get API key: https://console.anthropic.com/")
            print("   2. Add credits: https://console.anthropic.com/settings/billing")
            print("   3. Set key in .env file or environment variable\n")
            self.demo_mode = True
        
        self.base_url = "https://api.anthropic.com/v1/messages"
        self.model = "claude-sonnet-4-20250514"
        self.max_retries = 1  # Reduced retries to fail faster
    
    async def generate(self, prompt: str, max_tokens: int = 2000) -> str:
        """Generate completion from Claude"""
        # If already in demo mode or API unavailable, skip API call
        if self.demo_mode or self.api_unavailable:
            return self._generate_demo_response(prompt)
        
        try:
            import aiohttp
        except ImportError:
            print("\n⚠️  aiohttp not installed - using demo mode")
            self.demo_mode = True
            return self._generate_demo_response(prompt)
        
        headers = {
            "x-api-key": self.api_key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json"
        }
        
        payload = {
            "model": self.model,
            "max_tokens": max_tokens,
            "messages": [
                {"role": "user", "content": prompt}
            ]
        }
        
        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(
                    self.base_url,
                    headers=headers,
                    json=payload,
                    timeout=aiohttp.ClientTimeout(total=10)
                ) as response:
                    if response.status == 200:
                        data = await response.json()
                        return data["content"][0]["text"]
                    elif response.status == 400:
                        error_data = await response.json()
                        error_msg = error_data.get("error", {}).get("message", "")
                        
                        # Check if it's a credit/billing issue
                        if "credit" in error_msg.lower() or "billing" in error_msg.lower():
                            if not self.api_unavailable:
                                print(f"\n💳 API Credits Required")
                                print(f"   Your API key needs credits to generate real suggestions.")
                                print(f"   Add credits at: https://console.anthropic.com/settings/billing")
                                print(f"   Switching to DEMO mode for remaining suggestions...\n")
                                self.api_unavailable = True
                        
                        return self._generate_demo_response(prompt)
                    else:
                        self.api_unavailable = True
                        return self._generate_demo_response(prompt)
        
        except Exception as e:
            if not self.api_unavailable:
                print(f"\n⚠️  API connection issue - using demo mode")
                self.api_unavailable = True
            return self._generate_demo_response(prompt)
    
    def _generate_demo_response(self, prompt: str) -> str:
        """Generate demo response when API is unavailable"""
        # Extract bin name from prompt for better demo suggestions
        bin_match = re.search(r'- Bin: (.+)', prompt)
        bin_name = bin_match.group(1) if bin_match else "unknown_bin"
        
        return json.dumps({
            "target_bin": f"demo.{bin_name}",
            "priority": "medium",
            "difficulty": "medium",
            "suggestion": f"Demo suggestion for {bin_name}: Configure the DUT to exercise this specific coverage bin. Set up appropriate stimulus and verify the expected behavior occurs.",
            "test_outline": [
                "1. Configure DUT for the target scenario",
                "2. Apply appropriate stimulus sequence",
                "3. Monitor for expected behavior",
                "4. Verify coverage bin is hit"
            ],
            "dependencies": ["Basic testbench infrastructure"],
            "reasoning": "DEMO MODE: Set ANTHROPIC_API_KEY with credits for real AI-powered suggestions tailored to your design."
        })


class CoverageSuggestionGenerator:
    """Generates test suggestions using Claude API"""
    
    def __init__(self, api_key: Optional[str] = None):
        self.client = ClaudeAPIClient(api_key)
        self.cache = {}
    
    async def generate_suggestions(self, coverage_data: Dict[str, Any], max_suggestions: int = 10) -> List[Dict[str, Any]]:
        """Generate test suggestions for uncovered coverage bins"""
        suggestions = []
        
        # Limit to prevent excessive API calls
        uncovered_bins = coverage_data["uncovered_bins"][:max_suggestions]
        
        if not self.client.demo_mode and not self.client.api_unavailable:
            print(f"\n🤖 Generating AI suggestions for {len(uncovered_bins)} bins...")
        else:
            print(f"\n🎭 Generating demo suggestions for {len(uncovered_bins)} bins...")
        
        for i, uncovered in enumerate(uncovered_bins, 1):
            print(f"   [{i}/{len(uncovered_bins)}] {uncovered['bin']}...", end='', flush=True)
            
            cache_key = f"{uncovered['covergroup']}.{uncovered['coverpoint']}.{uncovered['bin']}"
            
            if cache_key in self.cache:
                suggestions.append(self.cache[cache_key])
                print(" ✓ (cached)")
            else:
                suggestion = await self._generate_bin_suggestion(uncovered, coverage_data)
                if suggestion:
                    suggestions.append(suggestion)
                    self.cache[cache_key] = suggestion
                    print(" ✓")
                else:
                    print(" ✗")
        
        # Generate cross-coverage suggestions
        for cross in coverage_data["cross_coverage"]:
            for uncovered_cross in cross["uncovered"][:3]:
                suggestion = await self._generate_cross_suggestion(
                    cross["name"], uncovered_cross, coverage_data
                )
                if suggestion:
                    suggestions.append(suggestion)
        
        return suggestions
    
    async def _generate_bin_suggestion(
        self, uncovered: Dict[str, str], coverage_data: Dict[str, Any]
    ) -> Optional[Dict[str, Any]]:
        """Generate suggestion for a single uncovered bin"""
        
        context = self._build_context(uncovered, coverage_data)
        
        prompt = f"""You are an expert chip verification engineer.

Design: {coverage_data['design']}
Current Coverage: {coverage_data['overall_coverage']}%

Uncovered Bin:
- Covergroup: {uncovered['covergroup']}
- Coverpoint: {uncovered['coverpoint']}
- Bin: {uncovered['bin']}

Context:
{context}

Generate a test scenario to cover this bin.

Respond ONLY with valid JSON:
{{
    "target_bin": "{uncovered['covergroup']}.{uncovered['coverpoint']}.{uncovered['bin']}",
    "priority": "high",
    "difficulty": "medium",
    "suggestion": "Detailed test scenario",
    "test_outline": ["step 1", "step 2"],
    "dependencies": ["dep 1"],
    "reasoning": "Why this works"
}}"""

        try:
            response = await self.client.generate(prompt, max_tokens=1500)
            
            # Clean response
            response = response.strip()
            if response.startswith("```json"):
                response = response[7:]
            if response.startswith("```"):
                response = response[3:]
            if response.endswith("```"):
                response = response[:-3]
            response = response.strip()
            
            suggestion = json.loads(response)
            return suggestion
            
        except json.JSONDecodeError:
            return None
        except Exception:
            return None
    
    async def _generate_cross_suggestion(
        self, cross_name: str, uncovered_cross: str, coverage_data: Dict[str, Any]
    ) -> Optional[Dict[str, Any]]:
        """Generate suggestion for uncovered cross-coverage"""
        
        prompt = f"""Expert verification engineer task.

Design: {coverage_data['design']}
Cross Coverage: {cross_name} - {uncovered_cross}

Generate test for this cross-coverage.

JSON only:
{{
    "target_bin": "{cross_name}.{uncovered_cross}",
    "priority": "medium",
    "difficulty": "medium",
    "suggestion": "Test scenario",
    "test_outline": ["step 1"],
    "dependencies": [],
    "reasoning": "Why"
}}"""

        try:
            response = await self.client.generate(prompt, max_tokens=1000)
            response = response.strip().replace("```json", "").replace("```", "").strip()
            suggestion = json.loads(response)
            return suggestion
        except Exception:
            return None
    
    def _build_context(self, uncovered: Dict[str, str], coverage_data: Dict[str, Any]) -> str:
        """Build context about what IS covered"""
        context_parts = []
        
        for cg in coverage_data["covergroups"]:
            if cg["name"] == uncovered["covergroup"]:
                context_parts.append(f"Covergroup '{cg['name']}': {cg['coverage']}% coverage")
                
                for cp in cg["coverpoints"]:
                    if cp["name"] == uncovered["coverpoint"]:
                        covered_bins = [b["name"] for b in cp["bins"] if b["covered"]]
                        if covered_bins:
                            context_parts.append(
                                f"Covered bins: {', '.join(covered_bins)}"
                            )
        
        return "\n".join(context_parts) if context_parts else "No context"


class PrioritizationEngine:
    """Prioritizes test suggestions"""
    
    def prioritize(self, suggestions: List[Dict[str, Any]], coverage_data: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Calculate priority scores and sort"""
        
        for suggestion in suggestions:
            score = self._calculate_priority_score(suggestion, coverage_data)
            suggestion["priority_score"] = score
        
        suggestions.sort(key=lambda x: x.get("priority_score", 0), reverse=True)
        return suggestions
    
    def _calculate_priority_score(self, suggestion: Dict[str, Any], coverage_data: Dict[str, Any]) -> float:
        """Priority Score = (Coverage Impact × 0.4) + (Inverse Difficulty × 0.3) + (Dependency Score × 0.3)"""
        
        coverage_impact = self._estimate_coverage_impact(coverage_data)
        
        difficulty_map = {"easy": 1.0, "medium": 0.5, "hard": 0.33}
        inverse_difficulty = difficulty_map.get(suggestion.get("difficulty", "medium"), 0.5)
        
        dependencies = suggestion.get("dependencies", [])
        dependency_score = 0.5 if dependencies else 1.0
        
        score = (
            coverage_impact * 0.4 +
            inverse_difficulty * 0.3 +
            dependency_score * 0.3
        )
        
        return round(score, 3)
    
    def _estimate_coverage_impact(self, coverage_data: Dict[str, Any]) -> float:
        """Estimate coverage improvement"""
        total_bins = len(coverage_data["uncovered_bins"])
        if total_bins == 0:
            return 1.0
        return min(1.0, 1.0 / total_bins * 10)


class CoverageClosurePredictor:
    """Predicts coverage closure metrics"""
    
    def predict(self, coverage_data: Dict[str, Any], suggestions: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Generate closure predictions"""
        
        current_coverage = coverage_data["overall_coverage"]
        uncovered_count = len(coverage_data["uncovered_bins"])
        
        if not suggestions:
            return {
                "current_coverage": current_coverage,
                "target_coverage": 100.0,
                "uncovered_bins_count": uncovered_count,
                "estimated_time_to_closure_days": 0,
                "closure_probability": 0.0,
                "blocking_bins": [],
                "recommendations": ["No suggestions generated"]
            }
        
        total_difficulty_score = sum(
            {"easy": 1, "medium": 2, "hard": 3}.get(s.get("difficulty", "medium"), 2)
            for s in suggestions
        )
        estimated_days = total_difficulty_score * 0.5
        
        has_dependencies = sum(1 for s in suggestions if s.get("dependencies"))
        closure_probability = max(0.3, 1.0 - (has_dependencies / len(suggestions) * 0.5))
        
        blocking_bins = [
            s["target_bin"]
            for s in suggestions
            if s.get("difficulty") == "hard" and s.get("dependencies")
        ]
        
        return {
            "current_coverage": current_coverage,
            "target_coverage": 100.0,
            "uncovered_bins_count": uncovered_count,
            "estimated_time_to_closure_days": round(estimated_days, 1),
            "closure_probability": round(closure_probability, 2),
            "blocking_bins": blocking_bins,
            "recommendations": [
                "Focus on high-priority suggestions first",
                f"Address {len(blocking_bins)} blocking bins" if blocking_bins else "No blocking bins detected",
                "Review suggestions in the web UI for detailed guidance"
            ]
        }


async def main():
    """Main entry point"""
    parser = argparse.ArgumentParser(
        description="Coverage Analysis Agent - AI-powered coverage closure assistant",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  %(prog)s examples/dma_coverage_report.txt
  %(prog)s my_coverage.txt -o results.json
  %(prog)s my_coverage.txt --api-key sk-ant-...

Note: Tool works in demo mode without API key or credits.
      Add API credits for real AI-powered suggestions.
        """
    )
    parser.add_argument("report_file", help="Path to coverage report file")
    parser.add_argument("--output", "-o", help="Output JSON file",
                       default="output/coverage_analysis.json")
    parser.add_argument("--api-key", help="Anthropic API key")
    parser.add_argument("--max-suggestions", type=int, default=10,
                       help="Maximum suggestions (default: 10)")
    
    args = parser.parse_args()
    
    # Check if report file exists
    report_path = Path(args.report_file)
    if not report_path.exists():
        print(f"❌ Error: File not found: {args.report_file}")
        print(f"\nTry: python coverage_agent.py examples/dma_coverage_report.txt")
        sys.exit(1)
    
    # Create output directory
    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    
    # Read coverage report
    report_text = report_path.read_text()
    
    print("\n" + "="*70)
    print("🔬 Coverage Analysis Agent")
    print("="*70)
    
    # Parse coverage report
    print("\n[1/4] 📝 Parsing coverage report...")
    parser_obj = CoverageParser()
    coverage_data = parser_obj.parse_report(report_text)
    
    print(f"  ✓ Design: {coverage_data['design']}")
    print(f"  ✓ Overall Coverage: {coverage_data['overall_coverage']}%")
    print(f"  ✓ Uncovered Bins: {len(coverage_data['uncovered_bins'])}")
    print(f"  ✓ Covergroups: {len(coverage_data['covergroups'])}")
    
    # Generate suggestions
    print("\n[2/4] 🤖 Generating test suggestions...")
    generator = CoverageSuggestionGenerator(api_key=args.api_key)
    suggestions = await generator.generate_suggestions(coverage_data, args.max_suggestions)
    print(f"  ✓ Generated {len(suggestions)} suggestions")
    
    # Prioritize suggestions
    print("\n[3/4] 📊 Prioritizing suggestions...")
    prioritizer = PrioritizationEngine()
    suggestions = prioritizer.prioritize(suggestions, coverage_data)
    print(f"  ✓ Prioritization complete")
    
    # Predict closure metrics
    print("\n[4/4] 🔮 Predicting closure...")
    predictor = CoverageClosurePredictor()
    predictions = predictor.predict(coverage_data, suggestions)
    print(f"  ✓ Estimated time: {predictions['estimated_time_to_closure_days']} days")
    print(f"  ✓ Closure probability: {predictions['closure_probability']*100:.0f}%")
    
    # Compile results
    results = {
        "coverage_data": coverage_data,
        "suggestions": suggestions,
        "predictions": predictions
    }
    
    # Save results
    output_path.write_text(json.dumps(results, indent=2))
    
    print(f"\n{'='*70}")
    print(f"✅ Analysis Complete!")
    print(f"{'='*70}")
    print(f"\n📄 Results: {output_path.absolute()}")
    
    # Display top suggestions
    if suggestions:
        print(f"\n💡 Top 3 Suggestions:\n")
        for i, s in enumerate(suggestions[:3], 1):
            print(f"{i}. {s.get('target_bin', 'Unknown')}")
            print(f"   Score: {s.get('priority_score', 0):.3f} | Difficulty: {s.get('difficulty', 'N/A')}")
            print(f"   {s.get('suggestion', '')[:100]}...")
            print()
    
    print(f"🌐 View Results:")
    print(f"   Open web/index.html and upload {output_path.name}")
    print()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n\n⚠️  Interrupted by user")
        sys.exit(1)
    except Exception as e:
        print(f"\n❌ Error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)