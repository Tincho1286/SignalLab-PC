"""Entry points for the desktop and the headless commands."""

import sys


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    if args == ['--rf-host']:
        from .assets.driver_host import run_rf_host
        return run_rf_host()
    if args[:1] == ['project']:
        from .project_cli import main as project
        return project(args[1:])
    if args[:1] == ['dft']:
        from .dft_cli import main as dft
        return dft(args[1:])
    if args[:1] == ['experiment']:
        from .experimental_cli import main as experiment
        return experiment(args[1:])
    if args[:1] == ['dsp-pipeline']:
        from .dsp_pipeline_cli import main as pipeline
        return pipeline(args[1:])
    if args[:1] == ['dsp']:
        from .dsp_cli import main as dsp
        return dsp(args[1:])
    if args[:1] == ['probability']:
        from .probability_cli import main as probability
        return probability(args[1:])
    if args[:1] == ['statistics']:
        from .statistics_cli import main as statistics
        return statistics(args[1:])
    if args[:1] == ['stochastic']:
        from .stochastic_cli import main as stochastic
        return stochastic(args[1:])
    if args[:1] == ['communications']:
        from .communications_cli import main as communications
        return communications(args[1:])
    if args[:1] == ['rf']:
        from .rf_cli import main as rf
        return rf(args[1:])
    if args[:1] == ['fixed']:
        from .fixed_cli import main as fixed
        return fixed(args[1:])
    if args[:1] == ['embedded']:
        from .embedded_cli import main as embedded
        return embedded(args[1:])
    if args[:1] == ['state']:
        from .state_cli import main as state
        return state(args[1:])
    if args[:1] == ['matrix']:
        from .matrix_cli import main as matrix
        return matrix(args[1:])
    if args[:1] == ['ode']:
        from .ode_cli import main as ode
        return ode(args[1:])
    if args[:1] == ['numerical']:
        from .numerical_cli import main as numerical
        return numerical(args[1:])
    if args[:1] == ['realization']:
        from .realization_cli import main as realization
        return realization(args[1:])
    if args[:1] == ['loop']:
        from .loop_cli import main as loop
        return loop(args[1:])
    if args[:1] == ['transform-numeric']:
        from .transform_numeric_cli import main as transform_numeric
        return transform_numeric(args[1:])
    if len(args) == 3 and args[0] == '--symbolic-job':
        from .symbolic_process import worker
        return worker(args[1], args[2])
    if len(args) == 2 and args[0] == '--matlab-job':
        from .matlab_process import worker
        return worker(args[1])
    if len(args) == 2 and args[0] == '--self-check':
        from .self_check import run
        return run(args[1])
    if len(args) == 2 and args[0] in ('--self-check-updates', '--self-check-rc2-transition',
                                      '--self-check-rc3-transition', '--self-check-final-transition'):
        from .self_check import check_update_transport
        return check_update_transport(args[1], rc2_transition=args[0] == '--self-check-rc2-transition',
                                      rc3_transition=args[0] == '--self-check-rc3-transition',
                                      final_transition=args[0] == '--self-check-final-transition')
    if args[:1] == ['--install-linux']:
        from .linux_installer_ui import main as install
        return install(args[1:])
    from .desktop_startup import main as desktop
    return desktop()


if __name__ == '__main__':
    raise SystemExit(main())
