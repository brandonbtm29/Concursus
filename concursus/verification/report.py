"""Markdown report of a verification run."""
import datetime
import platform


def write_report(cases, path):
    import ngsolve
    from .. import __version__
    lines = ["# Concursus verification report", "",
             f"Concursus {__version__}, NGSolve {ngsolve.__version__}, Python {platform.python_version()}, "
             f"{platform.system()} {platform.machine()}, {datetime.date.today().isoformat()}.", "",
             f"{sum(c.ok for c in cases)} of {len(cases)} cases pass: "
             f"{sum(not k.identity for c in cases for k in c.checks)} comparisons with outside answers and "
             f"{sum(k.identity for c in cases for k in c.checks)} conservation identities (marked 'identity': "
             "they hold on any mesh, so they test the bookkeeping, not the accuracy). Each case solves a model through the "
             "public interface and compares numbers with a closed-form result or a published value. "
             "The tolerance is the allowed relative error.", "",
             "| Case | Physics | Result | Worst error / allowed | Time |", "|---|---|---|---|---|"]
    for c in cases:
        worst = max(c.checks, key=lambda k: k.error / k.tol if k.tol else 0, default=None)
        w = f"{worst.error:.1e} / {worst.tol:.0e}" if worst else "n/a"
        lines.append(f"| {c.name} | {', '.join(c.physics)} | {'pass' if c.ok else 'FAIL'} | {w} | {c.seconds:.1f} s |")
    lines.append("")
    for c in cases:
        lines += [f"## {c.name}: {c.title}", "", f"Reference ({c.kind}): {c.reference}", "",
                  *[f"- {x}" for x in c.sources], ""]
        if c.error:
            lines += [f"Error: {c.error}", ""]
        if c.checks:
            lines += ["| Quantity | Computed | Reference | Error | Allowed | |", "|---|---|---|---|---|---|"]
            lines += [f"| {k.label} | {k.got:.6g} | {k.ref:.6g} | {k.error:.1e} | {k.tol:.0e} | "
                      f"{'ok' if k.ok else 'FAIL'}{' (identity)' if k.identity else ''} |" for k in c.checks]
            lines.append("")
    with open(path, "w") as f:
        f.write("\n".join(lines))
