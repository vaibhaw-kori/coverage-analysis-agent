# Coverage Analysis Agent for Chip Verification

An AI-powered tool that analyzes functional coverage reports, identifies coverage holes, and generates intelligent test suggestions to accelerate coverage closure.

## Features

✅ **Coverage Report Parser** - Extracts structured data from coverage reports  
✅ **LLM-Powered Suggestions** - Uses Claude AI to generate actionable test scenarios  
✅ **Smart Prioritization** - Ranks suggestions by impact, difficulty, and dependencies  
✅ **Closure Prediction** - Estimates time to closure and identifies blocking bins  
✅ **Web UI** - Interactive interface for exploring coverage analysis  

## Installation

```bash
# Clone the repository
git clone <your-repo-url>
cd coverage-analysis-agent

# Create virtual environment
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt
```

## API Key Configuration

The tool uses the Anthropic Claude API for generating test suggestions.

**Option 1: Environment Variable**
```bash
export ANTHROPIC_API_KEY="your-api-key-here"
```

**Option 2: .env File**
Create a `.env` file in the project root:
```
ANTHROPIC_API_KEY=your-api-key-here
```

**Option 3: Command Line**
```bash
python coverage_agent.py report.txt --api-key your-api-key-here
```

Get your API key from: https://console.anthropic.com/

## Usage

### Command Line Interface

```bash
# Basic usage
python coverage_agent.py examples/dma_coverage.txt

# Specify output file
python coverage_agent.py examples/dma_coverage.txt -o results.json

# With API key
python coverage_agent.py examples/dma_coverage.txt --api-key sk-ant-...
```

### Web UI

```bash
python web_ui.py
```

Then open http://localhost:8000 in your browser.

## Input Format

The tool expects coverage reports in this format:

```
Functional Coverage Report
Design: dma_controller
Date: 2025-01-02
=======================================================
Covergroup: cg_transfer_size
Coverage: 75.00% (6/8 bins)
Coverpoint: cp_size
  bin small[0:255] hits: 1523 covered
  bin max[4096] hits: 0 UNCOVERED
-------------------------------------------------------
```

See `examples/dma_coverage.txt` for a complete example.

## Output Format

The tool generates a JSON file with:

```json
{
  "coverage_data": {
    "design": "dma_controller",
    "overall_coverage": 54.84,
    "uncovered_bins": [...],
    "cross_coverage": [...]
  },
  "suggestions": [
    {
      "target_bin": "cg_transfer_size.cp_burst_type.wrap",
      "priority_score": 0.833,
      "difficulty": "medium",
      "suggestion": "Create a test sequence...",
      "test_outline": ["step 1", "step 2"],
      "dependencies": ["AXI slave support"],
      "reasoning": "Wrap bursts are used for..."
    }
  ],
  "predictions": {
    "estimated_time_to_closure_days": 8.5,
    "closure_probability": 0.75,
    "blocking_bins": [...]
  }
}
```

## Architecture

### 1. CoverageParser
Parses text-based coverage reports using regex patterns to extract:
- Covergroups and coverpoints
- Bin hit counts and coverage status
- Cross-coverage combinations
- Overall coverage metrics

### 2. CoverageSuggestionGenerator
Uses Claude AI to generate test suggestions:
- Analyzes uncovered bins in context
- Considers what IS covered to understand patterns
- Generates specific, actionable test scenarios
- Provides reasoning and dependencies

### 3. PrioritizationEngine
Scores suggestions using the formula:
```
Priority Score = (Coverage Impact × 0.4) + 
                 (Inverse Difficulty × 0.3) + 
                 (Dependency Score × 0.3)
```

### 4. CoverageClosurePredictor
Estimates closure metrics:
- Time to 100% coverage
- Probability of closure
- Identifies potentially blocking bins

## Examples

### Example 1: DMA Controller
```bash
python coverage_agent.py examples/dma_coverage.txt
```

Output:
```
Design: dma_controller
Overall Coverage: 54.84%
Uncovered Bins: 11

Top 3 Suggestions:
1. cg_transfer_size.cp_burst_type.wrap
   Priority Score: 0.833
   Create a test sequence that configures wrap burst mode...
```

### Example 2: Custom Report
Create your own coverage report following the format, then:
```bash
python coverage_agent.py my_coverage.txt -o my_analysis.json
```

## Error Handling

The tool includes:
- ✅ Graceful API error handling with retries
- ✅ Rate limiting for API calls
- ✅ Validation of coverage report format
- ✅ Helpful error messages

## Performance

- **Parser**: Handles 100K+ bins efficiently
- **LLM Calls**: Batched and cached to minimize API usage
- **Rate Limiting**: Respects API limits (10 requests/sec)

## Extending the Tool

### Adding New Coverage Formats

Edit `CoverageParser._parse_covergroups()` to support your format:

```python
def _parse_custom_format(self, lines):
    # Your custom parsing logic
    pass
```

### Custom Prioritization

Modify weights in `PrioritizationEngine`:

```python
score = (
    coverage_impact * 0.5 +  # Increase impact weight
    inverse_difficulty * 0.3 +
    dependency_score * 0.2
)
```

### Learning from Feedback

Implement feedback collection:

```python
def update_suggestion_quality(self, suggestion_id, feedback):
    # Store feedback
    # Retrain prioritization weights
    pass
```

## Troubleshooting

**API Key Issues**
```
Error: API key not found
```
→ Set ANTHROPIC_API_KEY environment variable

**Parser Failures**
```
Error: Could not parse coverage report
```
→ Check report format matches expected structure

**Rate Limiting**
```
Error: Rate limit exceeded
```
→ Tool automatically retries with exponential backoff

## Design Considerations

### Handling Multi-Dimensional Cross-Coverage

For 3+ dimension cross-coverage:
1. Parse dimensions separately
2. Generate suggestions for each uncovered combination
3. Group related cross-bins
4. Prioritize by commonality

### Learning from Engineer Feedback

Future enhancement:
1. Store (suggestion, feedback) pairs
2. Train a lightweight ranking model
3. Adjust prioritization weights
4. A/B test suggestions

### Scaling to 100K+ Bins

Strategies implemented:
1. **Streaming parser** - Process line-by-line
2. **Batch API calls** - Group similar bins
3. **Caching** - Store LLM responses
4. **Sampling** - Focus on critical bins first

## Testing

Run tests with:
```bash
pytest tests/
```

## Contributing

Contributions welcome! Please:
1. Fork the repository
2. Create a feature branch
3. Add tests for new features
4. Submit a pull request

## Acknowledgments

- Anthropic Claude API for intelligent suggestions
- The chip verification community for domain knowledge
