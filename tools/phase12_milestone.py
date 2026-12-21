"""Independent branch milestone for the first 3.0 preview only."""

FIRST_RC = '3.0.0-rc.1'
RUNNERS = ('windows-2022','ubuntu-22.04')


def rc1_branches(coverage,candidate):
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
        metric = summary.get('branches') if isinstance(summary,dict) else None
        if not isinstance(metric,dict) or type(tests) is not int or tests<1:
            return False
        covered,total = metric.get('covered'),metric.get('total')
        if (type(covered) is not int or type(total) is not int or total<=0
                or covered>total or 10*covered<9*total):
            return False
        counts.append((tests,total))
    return counts[0]==counts[1]


def coverage_eligible(coverage,candidate,version):
    if version == FIRST_RC:
        return rc1_branches(coverage,candidate)
    return (isinstance(coverage,dict) and coverage.get('commit')==candidate
            and coverage.get('passed') is True)
