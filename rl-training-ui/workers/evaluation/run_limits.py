"""Observation stop rules, independent of physics and numerical dependencies."""


def ignore_episode_timeouts(cfg):
    """Remove the native episode clock cutoff, retaining physical failures.

    Other truncations, such as leaving the terrain, are not episode timeouts.
    The episode length, observations, events, physics and actuator cfg stay intact.
    """
    ignored = []
    for name, term in list(cfg.terminations.items()):
        func = term.func
        if (getattr(term, 'time_out', False) and
                getattr(func, '__module__', '') == 'mjlab.envs.mdp.terminations' and
                getattr(func, '__name__', '') == 'time_out'):
            ignored.append(name)
            del cfg.terminations[name]
    return ignored


def stop_reason(environment_done, control_step, control_dt, sim_seconds):
    if environment_done:
        return 'environment'
    if sim_seconds is not None and control_step * control_dt >= sim_seconds:
        return 'duration'
    return None
