"""CPU-only iteration timing from native profiler scalars, scoped to one run."""
import math
import time

# Fixed bands chosen from October 2026 native profiler logs in both workspaces
# and the archive (about 33,000 matched collection + learning measurements).
# They do not drift when a slow period persists or when another job is selected.
SLOW_SECONDS = 4.0
VERY_SLOW_SECONDS = 8.0


def finite(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def refresh_timing(timing, now=None):
    """Recheck freshness even when the underlying log snapshot is cached."""
    result = dict(timing or {})
    seconds = result.get('seconds_per_iteration')
    observed = result.get('observed_at')
    for key in ('baseline_seconds', 'ratio', 'slow_ratio', 'very_slow_ratio', 'sample_count'):
        result.pop(key, None)
    result.update(classification='fixed_intervals', slow_seconds=SLOW_SECONDS, very_slow_seconds=VERY_SLOW_SECONDS)
    result['age_seconds'] = max(0, (time.time() if now is None else now) - observed) if finite(observed) else None
    # Slow iterations can legitimately take over a minute. Silence alone is not
    # evidence of a slowdown: buffered or missing logs must remain neutral.
    limit = max(60, 3 * (seconds if finite(seconds) else 0))
    result['fresh'] = finite(seconds) and seconds > 0 and result['age_seconds'] is not None and result['age_seconds'] <= limit
    result['state'] = ('unavailable' if not finite(seconds) or seconds <= 0 else
                       'stale' if not result['fresh'] else
                       'very_slow' if seconds >= VERY_SLOW_SECONDS else
                       'slow' if seconds >= SLOW_SECONDS else 'normal')
    return result


def summarize_timing(samples, source='native_profiler', now=None):
    valid = [s for s in samples if finite(s.get('seconds')) and s['seconds'] > 0 and finite(s.get('wall_time'))]
    valid.sort(key=lambda s: (s['wall_time'], s.get('step', 0)))
    if not valid:
        return refresh_timing({'source': source, 'seconds_per_iteration': None}, now)
    latest = valid[-1]
    return refresh_timing({
        'source': source, 'seconds_per_iteration': latest['seconds'],
        'collection_seconds': latest.get('collection_seconds'), 'learning_seconds': latest.get('learning_seconds'),
        'step': latest.get('step'), 'observed_at': latest['wall_time'],
    }, now)


def timing_from_events(collection, learning, reward=(), now=None):
    # Pair by the actual iteration index; timestamps also exclude mismatched
    # records if a producer repeats an index without purging its old events.
    learn = {e.step: e for e in learning}
    samples = []
    for event in collection:
        other = learn.get(event.step)
        if other is None or not finite(event.value) or not finite(other.value):
            continue
        if event.value < 0 or other.value < 0 or abs(event.wall_time - other.wall_time) > 1:
            continue
        samples.append({'step': event.step, 'wall_time': max(event.wall_time, other.wall_time),
                        'seconds': event.value + other.value,
                        'collection_seconds': event.value, 'learning_seconds': other.value})
    if samples:
        return summarize_timing(samples, now=now)
    # Older logs without native timings expose only an interval average. Keep
    # that provenance visible instead of pretending it measured a single step.
    intervals = []
    for first, last in zip(reward, reward[1:]):
        steps = last.step - first.step
        elapsed = last.wall_time - first.wall_time
        if steps > 0 and elapsed > 0:
            intervals.append({'step': last.step, 'wall_time': last.wall_time, 'seconds': elapsed / steps})
    return summarize_timing(intervals, source='event_interval_mean', now=now)
