"""The JSON report. Same input, same bytes: sorted, and no timestamps."""

import json
from typing import Any

from mutov.merge import Counts, MergedFile, Result
from mutov.paths import Matches


def render(result: Result, matches: Matches) -> str:
    document = {
        "totals": _metrics(result.totals),
        "matching": {
            "matched": len(matches.pairs),
            "coverage_only": len(matches.coverage_only),
            "mutation_only": len(matches.mutation_only),
        },
        "warnings": result.warnings,
        "files": [_file(file) for file in result.files],
    }
    return json.dumps(document, indent=2) + "\n"


def _metrics(counts: Counts) -> dict[str, Any]:
    return {
        "line_coverage": counts.line_coverage,
        "mutation_score": counts.mutation_score,
        "covered_mutation_score": counts.covered_mutation_score,
        "covered_lines": counts.covered_lines,
        "coverable_lines": counts.coverable_lines,
        "covered_branches": counts.covered_branches,
        "branches": counts.branches,
        "detected": counts.detected,
        "undetected": counts.undetected,
        "survived": counts.survived,
        "line_states": {
            "uncovered": counts.uncovered,
            "weak": counts.weak,
            "verified": counts.verified,
            "unjudged": counts.unjudged,
        },
        "unmapped_mutants": counts.unmapped_mutants,
        "ignored_mutants": counts.ignored_mutants,
    }


def _file(file: MergedFile) -> dict[str, Any]:
    return {
        "path": file.path,
        "status": file.status.value,
        "metrics": _metrics(file.counts),
        "lines": [
            {"line": line.number, "hits": line.hits, "state": line.state.value}
            for line in file.lines
        ],
        "mutants": [
            {
                "id": mutant.id,
                "start_line": mutant.start_line,
                "end_line": mutant.end_line,
                "mutator": mutant.mutator,
                "replacement": mutant.replacement,
                "status": mutant.status.value,
                "description": mutant.description,
            }
            for mutant in file.mutants
        ],
    }
