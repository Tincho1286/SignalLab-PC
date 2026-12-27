"""Per-platform release milestones for the first two 3.0 candidates."""

FIRST_RC = '3.0.0-rc.1'
SECOND_RC = '3.0.0-rc.2'
MILESTONES = {FIRST_RC: ('lines',), SECOND_RC: ('lines', 'branches')}
RUNNERS = ('windows-2022','ubuntu-22.04')


def meets_milestone(coverage,candidate,metrics):
    """Require matching verified suites and at least 9/10 on each OS."""
    if not isinstance(coverage,dict) or coverage.get('commit') != candidate:
        return False
    if any(coverage.get(key) is not True for key in
           ('same_suite','same_file_denominators','same_source_snapshot')):
        return False
    platforms = coverage.get('platforms')
    if not isinstance(platforms,dict) or set(platforms)!=set(RUNNERS):
        return False
    counts = []
    for runner in RUNNERS:
        row = platforms[runner]
        if not isinstance(row,dict) or 'error' in row:
            return False
        tests = row.get('suite_tests')
        summary = row.get('global')
        if not isinstance(summary,dict) or type(tests) is not int or tests<1:
            return False
        denominators = []
        for name in metrics:
            metric = summary.get(name)
            if not isinstance(metric, dict):
                return False
            covered,total = metric.get('covered'),metric.get('total')
            if (type(covered) is not int or type(total) is not int or total<=0
                    or covered>total or 10*covered<9*total):
                return False
            denominators.append(total)
        counts.append((tests,denominators))
    return counts[0]==counts[1]


def coverage_eligible(coverage,candidate,version):
    if version in MILESTONES:
        return meets_milestone(coverage,candidate,MILESTONES[version])
    return (isinstance(coverage,dict) and coverage.get('commit')==candidate
            and coverage.get('passed') is True)
